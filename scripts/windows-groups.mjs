// Local Windows and Linux QQ host. Both the normal login/OneBot entry and the native
// group client run inside the launcher-owned Node process. No public socket,
// changes to third-party files, plugin registration or QQ credentials.
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { createInterface } from 'node:readline'
import { processGroup } from './napcat-groups.mjs'

const localRequire = createRequire(import.meta.url)
const idPattern = /^[a-f0-9]{32}$/
const number = /^[1-9]\d{3,15}$/

// The QQ SDK reports the result of these read operations via listeners.
// Keep just one pair of listeners per client and ignore unrelated events.
function listener(service, register, eventName, decode) {
  let receive
  const callbacks = new Proxy(Object.create(null), {
    get(_, name) {
      if (name === 'then' || typeof name !== 'string') return undefined
      if (name !== eventName) return () => {}
      return (...args) => receive?.(args)
    },
  })
  const id = service[register](callbacks)
  const read = async (call, target) => {
    if (receive) throw new Error('read busy')
    let timer
    try {
      const event = new Promise((done) => {
        receive = (args) => {
          const result = decode(args, target)
          if (result !== undefined) done(result)
        }
      })
      const reply = Promise.resolve()
        .then(call)
        .then((res) => {
          if (res?.result != null && res.result !== 0) throw new Error('read failed')
          return event
        })
      return await Promise.race([
        reply,
        new Promise((_, fail) => {
          timer = setTimeout(() => fail(new Error('read timeout')), 5500)
        }),
      ])
    } finally {
      clearTimeout(timer)
      receive = undefined
    }
  }
  read.close = () => {
    const remove = register.replace(/^add/, 'remove')
    try {
      if (id != null) service[remove]?.(id)
    } catch {
      // The old session may already have closed.
    }
  }
  return read
}

export function nativeServices(session) {
  const service = session?.getGroupService?.()
  const search = session?.getSearchService?.()
  if (
    typeof service?.getGroupList !== 'function' ||
    typeof service.reqToJoinGroup !== 'function' ||
    typeof service.addKernelGroupListener !== 'function' ||
    typeof search?.searchGroup !== 'function' ||
    typeof search.addKernelSearchListener !== 'function'
  )
    return undefined
  const groups = listener(service, 'addKernelGroupListener', 'onGroupListUpdate', (args) => {
    // onGroupListUpdate(updateType, groupList)
    return Array.isArray(args[1]) ? args[1] : Array.isArray(args[0]) ? args[0] : undefined
  })
  const find = listener(search, 'addKernelSearchListener', 'onSearchGroupResult', ([result], group) => {
    if (result?.keyWord && String(result.keyWord) !== group) return
    if (!Array.isArray(result?.groupInfos) || result.errorCode || result.errorode) return
    const match = result.groupInfos.find((g) => String(g?.groupCode) === group)
    if (match) return match
    if (result.isEnd && String(result.keyWord) === group) return null
  })
  const api = {
    getGroups: () => groups(() => service.getGroupList(false)),
    searchGroup: (group) =>
      find(
        () =>
          search.searchGroup({
            keyWords: group,
            groupNum: 25,
            exactSearch: false,
            penetrate: '',
          }),
        group,
      ),
  }
  return {
    service,
    api,
    close() {
      groups.close()
      find.close()
    },
  }
}

// Resolve only exact, existing friends through the signed-in QQ client. Native
// identifiers stay here. Sending a private message is never a side effect.
const creations = new Map()
export async function processChat({ session, active, authorize }, packet, submit) {
  const { qq, name, members, operation } = packet
  if (!active(qq)) return { state: 'account' }
  if (
    typeof name !== 'string' ||
    !name.trim() ||
    [...name].length > 30 ||
    /[\x00-\x1f\x7f]/.test(name) ||
    !Array.isArray(members) ||
    members.length < 2 ||
    members.length > 100 ||
    members.some((m) => typeof m !== 'string' || !number.test(m) || m === qq) ||
    new Set(members).size !== members.length ||
    (submit &&
      (packet.confirmed !== true || typeof operation !== 'string' || !idPattern.test(operation)))
  )
    return { state: 'invalid' }
  const service = session?.getGroupService?.()
  const profile = session?.getProfileService?.()
  const buddy = session?.getBuddyService?.()
  if (
    typeof service?.createGroupWithMembers !== 'function' ||
    typeof profile?.getUidByUin !== 'function' ||
    typeof profile?.getUinByUid !== 'function' ||
    typeof buddy?.isBuddy !== 'function'
  )
    return { state: 'unsupported' }
  function resolveMembers() {
    const map = profile.getUidByUin('Caibao', members)
    const ids = members.map((m) => map?.get(m))
    if (
      new Set(ids).size !== members.length ||
      ids.some(
        (uid) => typeof uid !== 'string' || !uid || uid.includes('*') || buddy.isBuddy(uid) !== true,
      )
    )
      return
    const reverse = profile.getUinByUid('Caibao', ids)
    if (ids.some((uid, i) => String(reverse?.get(uid)) !== members[i])) return
    return ids
  }
  const ids = resolveMembers()
  if (!ids) return { state: 'changed' }
  if (!submit) return { state: 'ready' }
  if (!(await authorize(qq, undefined, operation, { name, members })) || !active(qq))
    return { state: 'account' }
  if (JSON.stringify(ids) !== JSON.stringify(resolveMembers())) return { state: 'changed' }
  const now = Date.now()
  for (const [key, until] of creations) if (until <= now) creations.delete(key)
  if (creations.has(operation)) return { state: 'uncertain' }
  if (creations.size >= 4096) return { state: 'busy' }
  creations.set(operation, now + 3600000)
  let timer
  try {
    const reply = await Promise.race([
      service.createGroupWithMembers(name, ids),
      new Promise((resolve) => {
        timer = setTimeout(() => resolve(null), 15000)
      }),
    ])
    if (!active(qq) || !Number.isSafeInteger(reply?.errCode)) return { state: 'uncertain' }
    if (reply.errCode !== 0) return { state: 'rejected', code: reply.errCode }
    const result = reply.result
    const group = String(result?.groupCode ?? '')
    if (!number.test(group) || String(result?.ownerUin) !== qq) return { state: 'uncertain' }
    return { state: 'created', group }
  } catch {
    return { state: 'uncertain' }
  } finally {
    clearTimeout(timer)
  }
}

export function serveGroups(openSession, input = process.stdin, output = process.stdout) {
  const lines = createInterface({ input, crlfDelay: Infinity, terminal: false })
  let handle, activeId, pending, sessionKey
  const write = (id, frame) => output.write('\n\x1eCBG1:' + JSON.stringify({ id, ...frame }) + '\n')
  function authorize(qq, group, operation, chat) {
    // Ask the parent to revalidate the session, QQ and exact ticket after search.
    return new Promise((done) => {
      const timer = setTimeout(() => {
        pending = undefined
        done(false)
      }, 6500)
      pending = (frame) => {
        clearTimeout(timer)
        pending = undefined
        done(
          frame?.approved === true &&
            frame.qq === qq &&
            frame.group === group &&
            frame.operation === operation &&
            (!chat ||
              (frame.name === chat.name &&
                JSON.stringify(frame.members) === JSON.stringify(chat.members))),
        )
      }
      write(activeId, { stage: 'verify', qq, group, operation, ...chat })
    })
  }
  async function execute(id, action, identity, packet) {
    let result
    try {
      if (!number.test(identity) || typeof identity !== 'string' || packet?.qq !== identity)
        result = { state: 'account' }
      else {
        const session = openSession()
        const key = session?.getSessionId?.() ?? session
        if (key !== sessionKey) {
          handle?.close()
          handle = undefined
          sessionKey = key
        }
        function active(qq) {
          if (qq !== identity || activeId !== id) return false
          const current = openSession()
          return (current?.getSessionId?.() ?? current) === key
        }
        if (action === 'check_chat' || action === 'create_chat') {
          result = await processChat({ session, active, authorize }, packet, action === 'create_chat')
        } else {
          result = await processGroup(
            { active, services: () => (handle ??= nativeServices(session)), authorize },
            packet,
            action === 'apply',
          )
        }
      }
    } catch {
      result = { state: 'unavailable' }
    }
    if (activeId === id) {
      activeId = undefined
      write(id, { stage: 'result', data: { version: 1, qq: identity, group: packet?.group, ...result } })
    }
  }
  lines.on('line', (line) => {
    if (line.length > 16384) return
    let frame
    try {
      frame = JSON.parse(line)
    } catch {
      return
    }
    if (typeof frame?.id !== 'string' || !idPattern.test(frame.id)) return
    if (frame.action === 'verify') {
      if (frame.id === activeId) pending?.(frame)
      return
    }
    if (!['inspect', 'apply', 'check_chat', 'create_chat'].includes(frame.action)) return
    if (activeId) {
      write(frame.id, {
        stage: 'result',
        data: { version: 1, qq: frame.identity, group: frame.packet?.group, state: 'busy' },
      })
      return
    }
    activeId = frame.id
    void execute(activeId, frame.action, frame.identity, frame.packet)
  })
  lines.once('close', () => {
    activeId = undefined
    pending?.(null)
    handle?.close()
  })
  return lines
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const root = process.cwd()
  // The launcher's verified Windows Node distribution supplies this entry.
  // Its single-process option lets the client SDK use the same signed-in QQ
  // instance. This host never starts a second login or reads session files.
  process.env.NAPCAT_DISABLE_MULTI_PROCESS = '1'
  localRequire(resolve(root, 'index.js'))
  serveGroups(() => {
    const sdk = localRequire(resolve(root, 'wrapper.node'))
    return sdk.NodeIQQNTWrapperSession.getNTWrapperSession('nt_1')
  })
}
