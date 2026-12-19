'use strict'
const { test } = require('node:test')
const assert = require('node:assert/strict')
const { EventEmitter } = require('node:events')
const { mkdtempSync, readdirSync, rmSync } = require('node:fs')
const { tmpdir } = require('node:os')
const { join } = require('node:path')
const { PNG } = require('pngjs')
const { attach, diagnosis } = require('../worker.cjs')
const { deviceImage } = require('../windows-login.cjs')
const SDK = require('oicq-icalingua-plus-plus')
const url = 'https://ti.qq.com/safe/verify?fixture=local&is_nt=1'
const protectedValue = 'local fixture text'

test('real SDK accepts the one-use 16 byte form and keeps the copy only until login ends', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'caibao-prompt-'))
  try {
    const bot = SDK.createClient(12345678, {
      data_dir: folder,
      platform: 64,
      useNT: true,
      log_level: 'off',
      reconn_interval: 0,
    })
    // Run Client.login itself but never let the SDK connect to QQ.
    let calls = 0
    bot._connect = () => {
      calls++
    }
    const input = Buffer.alloc(16, 23)
    const messages = []
    const client = attach(
      bot,
      (x) => messages.push(x),
      undefined,
      async () => input,
    )
    await client.login()
    await client.login()
    assert.equal(calls, 1)
    assert.deepEqual(input, Buffer.alloc(16))
    const sdkCopy = bot.password_md5
    assert.deepEqual(sdkCopy, Buffer.alloc(16, 23))
    bot.em('system.login.device', { url, phone: protectedValue })
    assert.equal(messages[1].kind, 'device')
    assert.deepEqual(Object.keys(messages[1]), ['kind', 'png'])
    assert.ok(!JSON.stringify(messages).includes(url))
    assert.ok(!JSON.stringify(messages).includes(protectedValue))
    assert.equal(calls, 1)
    client.continueDevice()
    client.continueDevice()
    assert.equal(calls, 2)
    bot.isOnline = () => true
    bot.em('system.online')
    assert.equal(messages[2].kind, 'online')
    assert.deepEqual(sdkCopy, Buffer.alloc(16))
    assert.equal(bot.password_md5, undefined)
    client.stop()
    assert.ok(!readdirSync(folder, { recursive: true }).some((x) => x.endsWith('.png')))
  } finally {
    rmSync(folder, { recursive: true, force: true })
  }
})

test('device verification QR represents only an allowlisted HTTPS NT challenge', () => {
  const readQr = require('node:module').createRequire(require.resolve('oicq-icalingua-plus-plus'))(
    'jsqr',
  )
  const png = PNG.sync.read(deviceImage(url))
  assert.equal(readQr(new Uint8ClampedArray(png.data), png.width, png.height)?.data, url)
  for (const invalid of [
    undefined,
    '',
    'https://example.com/safe/verify?is_nt=1',
    'https://ti.qq.com@outside.invalid/safe/check?is_nt=1',
    'https://ti.qq.com.invalid/safe/verify?is_nt=1',
    'https://ti.qq.com/safe/../elsewhere?is_nt=1',
    'https://ti.qq.com/safe/verify?is_nt=1&is_nt=0',
    'https://ti.qq.com/safe/verify?is_nt=0',
    'https://ti.qq.com/safe/verify?x=is_nt=1',
    'https://ti.qq.com/safe/verify?is_nt=1#private',
    'https://ti.qq.com/safe/verify?is_nt=1\n',
    'http://ti.qq.com/safe/verify?is_nt=1',
    url + '&tooLong=' + 'z'.repeat(1501),
  ])
    assert.equal(deviceImage(invalid), undefined)
})

test('an interrupted local prompt cannot trigger a late login or a fallback QR', async () => {
  let calls = 0
  const packets = []
  const bot = Object.assign(new EventEmitter(), {
    login() {
      calls++
    },
    terminate() {},
  })
  let resolved, signal
  const client = attach(
    bot,
    (p) => packets.push(p),
    undefined,
    (s) => {
      signal = s
      return new Promise((r) => {
        resolved = r
      })
    },
  )
  const task = client.login()
  client.continueDevice()
  client.stop()
  assert.equal(signal.aborted, true)
  const stale = Buffer.alloc(16, 24)
  resolved(stale)
  await task
  assert.deepEqual(stale, Buffer.alloc(16))
  assert.equal(calls, 0)
  assert.deepEqual(packets, [])
})

test('unsupported verification or invalid input ends safely without retrying or revealing details', async () => {
  for (const [mode, expected] of [
    ['cancel', 'cancelled'],
    ['throw', 'window'],
    ['short', 'window'],
    ['slider', 'slider'],
    ['auth', 'verify'],
    ['device', 'verify'],
    ['repeat', 'verify'],
    ['error', 'credentials'],
    ['qrcode', 'login_error'],
  ]) {
    const packets = []
    let calls = 0
    const bot = Object.assign(new EventEmitter(), {
      login(input) {
        calls++
        if (input) this.password_md5 = Buffer.from(input)
      },
      terminate() {},
    })
    const client = attach(
      bot,
      (p) => packets.push(p),
      undefined,
      async () => {
        if (mode === 'cancel') return null
        if (mode === 'throw') throw Error(protectedValue)
        if (mode === 'short') return Buffer.alloc(15)
        return Buffer.alloc(16, 22)
      },
    )
    await client.login()
    if (mode === 'repeat') {
      bot.emit('system.login.device', { url })
      client.continueDevice()
      bot.emit('system.login.device', { url })
    } else
      bot.emit('system.login.' + mode, {
        url: 'https://outside.invalid/private',
        code: 140022013,
        message: protectedValue,
      })
    await client.login()
    client.continueDevice()
    client.stop()
    assert.deepEqual(packets.at(-1), { kind: 'error', reason: expected })
    assert.equal(calls, mode === 'repeat' ? 2 : ['cancel', 'throw', 'short'].includes(mode) ? 0 : 1)
    assert.equal(bot.password_md5, undefined)
    assert.doesNotMatch(JSON.stringify(packets), /local fixture text|outside\.invalid|private/)
  }
  assert.equal(diagnosis({ code: 140022004 }), 'update')
  assert.equal(diagnosis({ code: 140022007 }), 'protected')
  assert.equal(diagnosis({ code: 140022010 }), 'verify')
})
