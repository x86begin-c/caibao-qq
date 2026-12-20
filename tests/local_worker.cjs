// Isolated test process, injected by the test harness only. No QQ SDK or network.
'use strict'
const { EventEmitter } = require('node:events')
const rl = require('node:readline')
const { attach } = require('../bridge/worker.cjs')
const { sdkName, sdkVersion } = require('../bridge/protocol.cjs')
const id = Number(process.argv[2]),
  mode = process.argv[3] || 'ok'
const output = (o) => process.stdout.write(JSON.stringify(o) + '\n')
const ok = (data = null) => ({ status: 'ok', retcode: 0, data })
const gid = 66778899
const members = Array.from({ length: 28 }, (_, i) => ({
  group_id: gid,
  user_id: 34567890 + i,
  nickname: '测试群友 ' + (i + 1),
  role: 'member',
}))
const friends = new Map()
const groups = new Map([[gid, { group_id: gid, group_name: '本地测试群', member_count: 28 }]])
const bot = Object.assign(new EventEmitter(), {
  uin: id,
  logger: {},
  login(input) {
    if (mode.startsWith('local-')) {
      if (mode === 'local-device' && input)
        return this.emit('system.login.device', {
          url: 'https://ti.qq.com/safe/verify?test=private&is_nt=1',
          phone: 'private',
        })
      if (mode === 'local-error')
        return this.emit('system.login.error', { code: 140022013, message: 'private' })
      if (mode === 'local-verify') return this.emit('system.login.slider', { url: 'private' })
      if (mode === 'local-network') return this.emit('system.offline.network')
      return this.emit('system.online')
    }
    if (mode === 'silent') return
    if (mode === 'diagnose' || mode === 'diagnose-ok')
      return output({
        kind: 'diagnostic',
        sdk: 'ok',
        storage: 'ok',
        network: mode === 'diagnose' ? 'dns' : 'ok',
        private: 'never show',
      })
    if (mode === 'malicious')
      return output({ kind: 'error', reason: 'other private info', extra: 'sensitive' })
    if (mode === 'invalid') return output({ kind: 'qr', png: '%%%bad' })
    if (mode === 'already-default') this.logger.mark('connecting to msfwifi.3g.qq.com:8080')
    if (['transport', 'already-default', 'denied', 'blocked', 'storage'].includes(mode)) {
      this.logger.error(
        mode === 'denied'
          ? '获取二维码失败，请重试。'
          : mode === 'storage'
            ? 'EACCES, private path'
            : mode === 'blocked'
              ? '[qsign] private details'
              : 'package timeout',
      )
      return this.emit('system.login.error', { message: '获取二维码失败，请重试。', code: -1 })
    }
    if (mode !== 'resume')
      this.emit('system.login.qrcode', {
        image: Buffer.from(
          'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
          'base64',
        ),
      })
    if (mode === 'wait') return
    if (mode === 'after-qr') return this.emit('system.offline.network', { message: 'private' })
    setTimeout(
      () => {
        if (mode === 'verify') this.emit('system.login.device', { url: 'https://invalid.test/private' })
        else this.emit('system.online')
      },
      mode === 'browser' ? 2300 : 110,
    )
  },
  isOnline: () => true,
  terminate() {},
  getLoginInfo: () =>
    ok({ user_id: ['wrong', 'local-wrong'].includes(mode) ? id + 1 : id, nickname: '本地测试' }),
  getVersionInfo: () => ok({ app_name: sdkName, app_version: sdkVersion, protocol_version: 'v11' }),
  reloadFriendList: () => ok(),
  reloadGroupList: () => ok(),
  getGroupList: () => ok(groups),
  getFriendList: () => ok(friends),
  getStrangerInfo: (uid) => ok({ user_id: uid, nickname: '按号测试 ' + uid, area: 'private' }),
  getGroupMemberList: () => ok(new Map(members.map((m) => [m.user_id, m]))),
  getGroupMemberInfo: (group, uid) => ok(members.find((m) => m.user_id === uid && m.group_id === group)),
  addFriend(group, uid, comment) {
    if (group !== 0 && (group !== gid || !members.find((m) => m.user_id === uid)))
      return { retcode: 102, status: 'failed', error: { code: 3 } }
    if (mode === 'notice') {
      friends.set(uid, { user_id: uid, nickname: '测试好友' })
      this.emit('notice', {
        self_id: id,
        user_id: uid,
        post_type: 'notice',
        notice_type: 'friend',
        sub_type: 'increase',
      })
    }
    return submit(comment)
  },
  addGroup(group, comment) {
    if (mode === 'notice') groups.set(group, { group_id: group, group_name: '新群' })
    return submit(comment)
  },
  sendPrivateMsg: () => ok({ message_id: 'private-id' }),
  sendGroupMsg: () => ok({ message_id: 'group-id' }),
})
function submit(comment) {
  if (mode === 'disconnect') process.exit(0)
  if (mode === 'delay') return new Promise((resolve) => setTimeout(() => resolve(ok()), 330))
  if (mode === 'timeout') return { status: 'failed', retcode: 103 }
  if (mode === 'reject') return { status: 'failed', retcode: 102, error: { code: 9, message: 'secret' } }
  return ok()
}
async function localPrompt() {
  if (mode === 'local-wait') return new Promise(() => {})
  if (mode === 'local-cancel') return null
  if (mode === 'local-window') throw Error('private')
  return Buffer.alloc(16, 23)
}
const client = attach(bot, output, undefined, mode.startsWith('local-') ? localPrompt : null)
const io = rl.createInterface({ input: process.stdin, terminal: false })
io.on('line', (s) => {
  const packet = JSON.parse(s)
  if (packet.kind === 'stop') process.exit(0)
  if (packet.kind === 'continue_device') return client.continueDevice()
  void client.request(packet)
})
io.on('close', () => process.exit(0))
client.login()
