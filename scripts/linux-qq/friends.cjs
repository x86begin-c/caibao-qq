'use strict'

// Only the console owning this slot can offer the socket. No TCP listener, WebUI
// token, arbitrary method name or profile data is exposed to the browser.
const net = require('node:net')
const { createInterface } = require('node:readline')

const number = (v) => typeof v === 'string' && /^[1-9]\d{4,9}$/.test(v) && Number(v) <= 0xffffffff
const operation = (v) => typeof v === 'string' && /^[a-f0-9]{32}$/.test(v)

async function within(work, ms) {
  let timer
  try {
    return await Promise.race([
      work,
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error('timeout')), ms)
      }),
    ])
  } finally {
    clearTimeout(timer)
  }
}

function checkCode(item) {
  const code = typeof item === 'number' ? item : item?.result
  if (!Number.isSafeInteger(code)) return
  for (const v of [item?.errCode, item?.errorCode, code]) {
    if (v == null || v === 0) continue
    return Number.isSafeInteger(v) ? v : undefined
  }
  return 0
}

// Only use a UID if QQ actually disclosed it. A masked UID is not an identifier.
const visibleUid = (v) => (typeof v === 'string' && !v.includes('*') ? v : '')
const search = { sourceId: 1, sourceSubId: 3 }
const account = (uin, uid) => (uid ? { uin, uid } : { uin })

// QQNT carries int64 fields as decimal strings. Converting a UIN to a JS
// number before the native call can narrow it to a signed 32-bit integer.
async function identity(session, target) {
  const profile = session.getProfileService?.()
  if (typeof profile?.getUserDetailInfoByUin !== 'function') return { state: 'unsupported' }
  const response = await within(profile.getUserDetailInfoByUin(target), 5000)
  const code = checkCode(response)
  if (code !== 0) return { state: 'profile', code }
  const info = response?.detail
  if (String(info?.uin) !== target) return { state: 'mismatch' }
  return { state: 'ready', uid: visibleUid(info.uid) }
}

async function inspect(session, target) {
  const settings = session?.getAddBuddyService?.()
  const buddy = session?.getBuddyService?.()
  if (
    typeof settings?.getBuddySetting !== 'function' ||
    !buddy ||
    (typeof settings.addBuddy !== 'function' && typeof buddy.reqToAddFriends !== 'function')
  )
    return { state: 'unsupported' }
  const id = await identity(session, target)
  if (id.state !== 'ready') return id
  const targetInfo = account(target, id.uid)
  const response = await within(
    settings.getBuddySetting('Caibao', { targetInfo, ...search, version: 1 }, new Uint8Array()),
    10000,
  )
  const info = response?.rsp
  for (const part of [response, info]) {
    const code = checkCode(part)
    if (code !== 0) return { state: 'lookup', code }
  }
  const uid = visibleUid(info.targetInfo?.uid)
  if (String(info.targetInfo?.uin) !== target || (uid && id.uid && uid !== id.uid))
    return { state: 'mismatch' }
  const rule = info.querySetting
  if (rule === 99) return { state: 'closed' }
  if (rule === 2 || rule === 3 || info.question?.some((q) => String(q).trim()))
    return { state: 'question' }
  if (rule !== 0 && rule !== 1) return { state: 'rule' }
  return { state: 'ready', uid: id.uid || uid, rule, buddy, settings }
}

// Keep only evidence for this target and this attempt. Neither the request
// list nor a link supplied by a verification callback crosses the socket.
function observe(session, buddy, target, uid, since) {
  let outcome = 'unavailable'
  let changed
  const signal = new Promise((resolve) => (changed = resolve))
  const listener = {
    onAddBuddyNeedVerify() {
      outcome = 'verification'
      changed()
    },
    onBuddyReqChange(event) {
      if (outcome === 'verification' || !Array.isArray(event?.buddyReqs)) return
      if (outcome === 'unavailable') outcome = 'missing'
      for (const row of event.buddyReqs) {
        if (row?.isInitiator !== true) continue
        const time = Number(row.reqTime)
        if (!Number.isSafeInteger(time)) continue
        const seconds = time >= 1e12 ? Math.floor(time / 1000) : time
        if (seconds < since - 5 || seconds > since + 90) continue
        const other = visibleUid(row.friendUid)
        if (uid && other && uid !== other) continue
        let uin = row.friendUin
        if (!uin && other && !uid) {
          // Resolve only an outbound event in the time window from QQ's local contact cache.
          try {
            uin = session.getProfileService().getUinByUid('Caibao', [other]).get(other)
          } catch {
            uin = undefined
          }
        }
        if (uin && String(uin) !== '0') {
          if (String(uin) !== target) continue
        } else if (!uid || uid !== other) {
          if (outcome === 'missing') outcome = 'unavailable'
          continue
        }
        outcome = row.isDecide && !row.isAgreed && !row.isBuddy ? 'declined' : 'outgoing'
        break
      }
      changed()
    },
  }
  const handle = buddy.addKernelBuddyListener(listener)
  return {
    get verification() {
      return outcome === 'verification'
    },
    async read() {
      if (outcome === 'unavailable' || outcome === 'missing') {
        try {
          await within(Promise.all([buddy.getBuddyReq(), signal]), 3200)
        } catch {
          // A missing response is not evidence of delivery or failure.
        }
      }
      return outcome
    },
    close() {
      buddy.removeKernelBuddyListener(handle)
    },
  }
}

// Pick one method before dispatch. Never retry a write with another signature.
function apply(saved, modern) {
  const { target, uid, rule, comment, settings, buddy } = saved
  if (modern) {
    const name = new TextEncoder().encode(target)
    return settings.addBuddy(
      '1-3',
      {
        ...search,
        targetInfo: account(target, uid),
        addFriendSetting: rule,
        myAllowFlag: 1,
        answer: comment,
        name,
        name1: name,
        isContactFriend: false,
        remark: new Uint8Array(),
        myFriendGroupId: 0,
      },
      new Uint8Array(),
    )
  }
  return buddy.reqToAddFriends({
    buddyUin: target,
    ...(uid ? { buddyUid: uid } : {}),
    addFriendSetting: rule,
    defaultCatgory: 0,
    verifyInfo: comment,
    sourceID: search.sourceId,
    sourceSubID: search.sourceSubId,
  })
}

// On some cold starts QQ already has a quick-login account but NapCat's
// login-connected callback never runs. Only the paired console can request
// recovery, once per client process, and only for the exact opted-in account.
function recovery(getService) {
  let attempted = false
  return async ({ action, qq }) => {
    const service = getService()
    if (service.getMsfStatus() !== 1) return { state: 'unavailable' }
    if (action === 'refresh') return { state: service.getQRCodePicture() ? 'requested' : 'unavailable' }
    if (action !== 'restore' || attempted || !number(qq)) return { state: 'invalid' }
    const list = await within(service.getLoginList(), 4000)
    if (!list?.LocalLoginInfoList?.some((row) => row.isQuickLogin === true && String(row.uin) === qq))
      return { state: 'unavailable' }
    if (attempted || service.getMsfStatus() !== 1) return { state: 'changed' }
    attempted = true
    const result = await within(service.quickLoginWithUin(qq), 11000)
    return {
      state:
        String(result?.result) === '0' && !result?.loginErrorInfo?.errMsg ? 'requested' : 'unavailable',
    }
  }
}

function createHandler(current, recover) {
  let prepared
  let busy = false
  return async (packet) => {
    if (!operation(packet?.id)) return { state: 'invalid' }
    if (busy) return { state: 'busy' }
    const saved = prepared
    prepared = undefined
    busy = true
    let sending = false
    let watcher
    try {
      if (recover && (packet.action === 'restore' || packet.action === 'refresh'))
        return await recover(packet)
      const session = current()
      if (!session) return { state: 'offline' }
      if (packet.action === 'receipt') {
        const { qq, target, since } = packet
        if (
          !number(qq) ||
          !number(target) ||
          qq === target ||
          !Number.isSafeInteger(since) ||
          since <= 0
        )
          return { state: 'invalid' }
        const sessionId = session.getSessionId()
        const id = await identity(session, target)
        if (id.state !== 'ready') return id
        watcher = observe(session, session.getBuddyService(), target, id.uid, since)
        const state = await watcher.read()
        return { state: current()?.getSessionId() === sessionId ? state : 'changed' }
      }
      if (packet.action === 'inspect') {
        const { id, qq, target, comment } = packet
        if (
          !number(qq) ||
          !number(target) ||
          target === qq ||
          typeof comment !== 'string' ||
          comment.includes('\0') ||
          Buffer.byteLength(comment) > 255
        )
          return { state: 'invalid' }
        const { state, code, uid, rule, buddy, settings } = await inspect(session, target)
        if (state !== 'ready') return { state, code }
        // The native SDK returns a fresh JS wrapper on every access.
        const sessionId = session.getSessionId()
        prepared = {
          id,
          qq,
          target,
          comment,
          uid,
          rule,
          buddy,
          settings,
          sessionId,
          expires: Date.now() + 25000,
        }
        return { state, rule }
      }
      if (
        packet.action !== 'apply' ||
        packet.confirmed !== true ||
        !saved ||
        packet.id !== saved.id ||
        packet.qq !== saved.qq ||
        packet.target !== saved.target ||
        session.getSessionId() !== saved.sessionId ||
        Date.now() > saved.expires
      )
        return { state: 'changed' }
      const modern = typeof saved.settings.addBuddy === 'function'
      watcher = observe(session, saved.buddy, saved.target, saved.uid, Math.floor(Date.now() / 1000))
      sending = true
      const result = await within(apply(saved, modern), 14500)
      if (watcher.verification) return { state: 'verification' }
      const code = checkCode(result)
      if (code == null || current()?.getSessionId() !== saved.sessionId) return { state: 'uncertain' }
      if (code !== 0) return { state: 'rejected', code }
      if (String(result?.errMsg ?? '').trim() && !/^(ok|success|成功)$/i.test(result.errMsg))
        return { state: 'uncertain' }
      if (modern) {
        const ack = result?.rsp
        const inner = checkCode(ack)
        if (inner != null && inner !== 0) return { state: 'rejected', code: inner }
        const uid = visibleUid(ack?.targetInfo?.uid)
        if (
          inner !== 0 ||
          String(ack?.targetInfo?.uin) !== saved.target ||
          (uid && saved.uid && uid !== saved.uid) ||
          String(ack?.errorString ?? '').trim()
        )
          return { state: 'uncertain' }
      }
      const proof = await watcher.read()
      if (current()?.getSessionId() !== saved.sessionId) return { state: 'uncertain' }
      if (modern && (proof === 'missing' || proof === 'unavailable')) return { state: 'ack_only' }
      return { state: proof === 'outgoing' ? 'submitted' : proof }
    } catch {
      return { state: watcher?.verification ? 'verification' : sending ? 'uncertain' : 'lookup' }
    } finally {
      busy = false
      watcher?.close()
    }
  }
}

function connect(current, recover, path = '/run/caibao-slot/friends.sock') {
  const socket = net.createConnection({ path })
  socket.once('connect', () => {
    const handle = createHandler(current, recover)
    const lines = createInterface({ input: socket, terminal: false })
    lines.on('line', async (line) => {
      if (line.length > 4096) return socket.destroy()
      try {
        const request = JSON.parse(line)
        const result = await handle(request)
        if (!socket.destroyed) socket.write(JSON.stringify({ id: request.id, ...result }) + '\n')
      } catch {
        socket.destroy()
      }
    })
    socket.write('{"friends":1}\n')
  })
  socket.on('error', () => socket.destroy())
  socket.once('close', () => setTimeout(() => connect(current, recover, path), 2000).unref())
  return socket
}

module.exports = { createHandler, connect, recovery }
