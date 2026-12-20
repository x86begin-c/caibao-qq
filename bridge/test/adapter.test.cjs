'use strict'
const { test } = require('node:test')
const assert = require('node:assert/strict')
const { EventEmitter } = require('node:events')
const { mkdtempSync, rmSync } = require('node:fs')
const { tmpdir } = require('node:os')
const { join } = require('node:path')
const { dispatch, normalize, sdkName, sdkVersion } = require('../protocol.cjs')
const { attach } = require('../worker.cjs')
const ok = (data = null) => ({ status: 'ok', retcode: 0, data })
const uin = 12345678,
  uid = 22345678,
  gid = 33456789

test('SDK resolves the pinned adapters and can read both buffered and streamed images', async () => {
  const fromClient = require('node:module').createRequire(require.resolve(sdkName))
  const pins = require('../package.json').overrides[sdkName]
  for (const [name, version] of Object.entries(pins)) {
    assert.equal(fromClient(name + '/package.json').version, version, name)
  }
  const client = fromClient('axios').create()
  assert.equal(typeof client.post, 'function')
  assert.equal(typeof fromClient('ws').Server, 'function')
  const probe = fromClient('probe-image-size')
  const { PNG } = fromClient('pngjs')
  const png = PNG.sync.write(new PNG({ width: 12, height: 9 }))
  const stream = require('node:stream').Readable.from([png.subarray(0, 8), png.subarray(8)])
  for (const info of [probe.sync(png), await probe(stream, true)]) {
    assert.equal(info.width, 12)
    assert.equal(info.height, 9)
    assert.equal(info.type, 'png')
  }
})

test('pinned public SDK constructs an offline client and reports the expected ABI', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'caibao-offline-'))
  try {
    const sdk = require('oicq-icalingua-plus-plus')
    const bot = sdk.createClient(uin, {
      data_dir: folder,
      platform: 64,
      log_level: 'off',
      reconn_interval: 0,
      useNT: true,
    })
    for (const name of [
      'addFriend',
      'addGroup',
      'getGroupMemberInfo',
      'getStrangerInfo',
      'getGroupMemberList',
      'getLoginInfo',
      'getVersionInfo',
      'reloadFriendList',
      'reloadGroupList',
      'getFriendList',
      'getGroupList',
      'sendPrivateMsg',
      'sendGroupMsg',
      'setGroupAddRequest',
      'setFriendAddRequest',
      'login',
      'terminate',
    ])
      assert.equal(typeof bot[name], 'function', name)
    assert.deepEqual((await dispatch(bot, 'get_version_info')).data, {
      app_name: sdkName,
      app_version: sdkVersion,
      protocol_version: 'v11',
    })
    assert.equal((await dispatch(bot, 'get_login_info')).data.user_id, uin)
    assert.deepEqual((await dispatch(bot, 'get_status')).data, { online: false })
    assert.equal((await dispatch(bot, 'add_group', { group_id: gid, comment: '' })).retcode, 104)
    bot.terminate()
  } finally {
    rmSync(folder, { recursive: true, force: true })
  }
})
test('outgoing and incoming requests remain distinct, preserving exact argument positions', async () => {
  const calls = []
  const bot = { uin, isOnline: () => true }
  for (const key of ['addFriend', 'addGroup', 'setFriendAddRequest', 'setGroupAddRequest'])
    bot[key] = (...args) => {
      calls.push([key, ...args])
      return ok()
    }
  const p = {
    user_id: uid,
    group_id: gid,
    comment: '备注',
    flag: 'local',
    sub_type: 'add',
    approve: false,
    reason: '已核对',
  }
  for (const op of ['add_friend', 'add_group', 'set_friend_add_request', 'set_group_add_request'])
    assert.deepEqual(await dispatch(bot, op, p), ok())
  assert.deepEqual(calls, [
    ['addFriend', gid, uid, '备注'],
    ['addGroup', gid, '备注'],
    ['setFriendAddRequest', 'local', false, ''],
    ['setGroupAddRequest', 'local', false, '已核对'],
  ])
  for (const input of [
    { user_id: uid },
    { ...p, user_id: uin },
    { ...p, group_id: 0 },
    { ...p, comment: '甲'.repeat(86) },
  ])
    assert.equal((await dispatch(bot, 'add_friend', input)).retcode, 400)
  assert.equal((await dispatch(bot, 'arbitrary', {})).retcode, 404)
  assert.equal(calls.length, 4)
})
test('rejects unknown replies, strips error bodies and does not retry', async () => {
  let calls = 0
  const bot = {
    isOnline: () => true,
    addGroup() {
      calls++
      return { retcode: 102, status: 'failed', error: { code: 7, message: 'private' } }
    },
  }
  assert.deepEqual(await dispatch(bot, 'add_group', { group_id: gid, comment: '' }), {
    retcode: 102,
    status: 'failed',
    code: 7,
  })
  assert.equal(calls, 1)
  bot.addGroup = () => null
  assert.equal((await dispatch(bot, 'add_group', { group_id: gid, comment: '' })).retcode, 100)
})
test('lists refresh from the SDK before the local map is read, guards against stale cache', async () => {
  const bot = {
    isOnline: () => true,
    reloadGroupList: () => ok(),
    getGroupList: () => ok(new Map([[gid, { group_id: gid, group_name: '测试群', secret: 'hidden' }]])),
  }
  assert.deepEqual((await dispatch(bot, 'get_group_list')).data, [
    { group_id: gid, group_name: '测试群', member_count: 0 },
  ])
  bot.reloadGroupList = () => ({ retcode: 103, status: 'failed' })
  assert.equal((await dispatch(bot, 'get_group_list')).retcode, 103)
})
test('normalization handles relationship notices and safely limits event contents', () => {
  const common = { post_type: 'notice', self_id: uin, user_id: uid, sub_type: 'increase' }
  assert.equal(normalize({ ...common, notice_type: 'friend' }, uin).notice_type, 'friend_add')
  assert.equal(
    normalize({ ...common, notice_type: 'group', group_id: gid }, uin).notice_type,
    'group_increase',
  )
  assert.equal(normalize(common, uid), undefined)
  const e = normalize(
    {
      ...common,
      post_type: 'message',
      message_type: 'private',
      message_id: 'AQ1',
      message: [
        { type: 'text', data: { text: '你好' } },
        { type: 'image', data: { file: 'private' } },
      ],
    },
    uin,
  )
  assert.equal(e.message[0].data.text, '你好')
  assert.deepEqual(e.message[1].data, {})
})
test('QR image remains session scoped and supplementary challenges stop the flow', () => {
  const responses = []
  const bot = Object.assign(new EventEmitter(), {
    uin,
    login() {},
    terminate() {},
    isOnline: () => false,
  })
  const client = attach(bot, (s) => responses.push(s))
  bot.emit('system.login.qrcode', { image: Buffer.from('89504e470d0a1a0a', 'hex') })
  bot.emit('system.login.slider', { url: 'https://invalid.test/secret' })
  bot.emit('system.login.error', { message: 'secret' })
  client.stop()
  assert.deepEqual(
    responses.map((s) => s.kind),
    ['qr', 'error'],
  )
  assert.equal(responses[1].reason, 'verify')
  assert(!JSON.stringify(responses).includes('secret'))
})

test('the SDK relationship cache blocks stale selections before adding', async () => {
  const bot = {
    uin,
    fl: new Map([[32109876, {}]]),
    gl: new Map([[gid, {}]]),
    isOnline: () => true,
  }
  for (const action of ['add_friend', 'add_group']) {
    const reply = await dispatch(bot, action, { group_id: gid, user_id: 32109876, comment: '' })
    assert.equal(reply.retcode, 409)
  }
})

test('the installed SDK masks a timeout with a generic QR error, but IPC keeps a safe code', () => {
  const folder = mkdtempSync(join(tmpdir(), 'caibao-qr-'))
  try {
    const sdk = require('oicq-icalingua-plus-plus')
    const bot = sdk.createClient(uin, {
      data_dir: folder,
      platform: 64,
      useNT: true,
      log_level: 'off',
      reconn_interval: 0,
      auto_server: false,
    })
    assert.equal(bot.config.auto_server, false)
    const responses = []
    const handler = attach(bot, (obj) => responses.push(obj))
    // Same two public logger / event calls as SDK 1.26.34, without invoking login().
    bot.logger.mark('connecting to msfwifi.3g.qq.com:8080')
    bot.logger.error('package timeout')
    bot.em('system.login.error', { code: -1, message: '获取二维码失败，请重试。' })
    handler.stop()
    assert.deepEqual(responses, [{ kind: 'error', reason: 'network_timeout', usedDefault: true }])
  } finally {
    rmSync(folder, { recursive: true, force: true })
  }
})
test('redacts nested SDK failures and never reuses a stale diagnostic', async () => {
  for (const [message, reason] of [
    ['getaddrinfo ENOTFOUND sensitive.example', 'dns'],
    ['connect ECONNREFUSED sensitive.example', 'network'],
    ['EACCES: permission denied, open private-file', 'storage'],
    ['ENOSPC: no space left', 'disk_full'],
    ['获取二维码失败，请重试。', 'no_image'],
    ['[qsign] raw message', 'protocol'],
    ['unclassified private error', 'qr_error'],
    ['stale ETIMEDOUT', 'qr_error'],
  ]) {
    const bot = Object.assign(new EventEmitter(), { logger: {}, terminate() {} })
    const responses = []
    const client = attach(bot, (packet) => responses.push(packet))
    bot.logger.error(message)
    if (message.startsWith('stale')) await new Promise((resolve) => setImmediate(resolve))
    bot.emit('system.login.error', { code: -1, message: '获取二维码失败，请重试。' })
    bot.emit('system.offline.network', { message: 'sensitive' })
    client.stop()
    assert.deepEqual(responses, [{ kind: 'error', reason }])
  }
})
test('QR diagnostic only opens the fixed TCP endpoint and writes no network data', async () => {
  const { networkCheck, writable } = require('../worker.cjs')
  const { readFileSync, writeFileSync, readdirSync } = require('node:fs')
  for (const [result, expected] of [
    ['ENOTFOUND', 'dns'],
    ['ECONNRESET', 'network'],
    ['ETIMEDOUT', 'network_timeout'],
    ['connect', 'ok'],
  ]) {
    let closes = 0
    const state = await networkCheck((options) => {
      assert.deepEqual(options, { host: 'msfwifi.3g.qq.com', port: 8080 })
      const socket = Object.assign(new EventEmitter(), {
        destroy() {
          closes++
        },
      })
      process.nextTick(() =>
        result === 'connect' ? socket.emit('connect') : socket.emit('error', { code: result }),
      )
      return socket
    })
    assert.equal(state, expected)
    assert.equal(closes, 1)
  }
  const folder = mkdtempSync(join(tmpdir(), 'caibao-write-'))
  try {
    const prior = join(folder, 'device.json')
    writeFileSync(prior, 'unchanged')
    writable(folder)
    assert.equal(readFileSync(prior, 'utf8'), 'unchanged')
    assert.deepEqual(readdirSync(folder), ['device.json'])
  } finally {
    rmSync(folder, { recursive: true, force: true })
  }
})

test('direct friend lookup projects a matching profile and uses an explicit number source', async () => {
  const calls = []
  const bot = {
    uin,
    isOnline: () => true,
    getStrangerInfo(id, fresh) {
      assert.equal(fresh, true)
      return ok({ user_id: id, nickname: '测试昵称', private: 'unused' })
    },
    addFriend(...args) {
      calls.push(args)
      return ok()
    },
  }
  const params = { user_id: uid, comment: '你好' }
  const info = await dispatch(bot, 'get_stranger_info', params)
  assert.deepEqual(info, ok({ user_id: uid, nickname: '测试昵称' }))
  bot.getStrangerInfo = () => ok({ user_id: uid + 1, nickname: '其他用户' })
  assert.equal((await dispatch(bot, 'get_stranger_info', params)).retcode, 404)
  for (const extra of [
    {},
    { group_id: 0 },
    { by_number: 'yes' },
    { by_number: true, group_id: gid },
    { by_number: true, user_id: uin },
  ]) {
    assert.equal((await dispatch(bot, 'add_friend', { ...params, ...extra })).retcode, 400)
  }
  assert.equal((await dispatch(bot, 'add_group', { ...params, by_number: true })).retcode, 400)
  assert.deepEqual(calls, [])
  assert.deepEqual(await dispatch(bot, 'add_friend', { ...params, by_number: true }), ok())
  assert.deepEqual(calls, [[0, uid, '你好']])
})
