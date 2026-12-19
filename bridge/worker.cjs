'use strict'
const fs = require('node:fs')
const path = require('node:path')
const readline = require('node:readline')
const { dispatch, failure, normalize, valid, sdkName, sdkVersion } = require('./protocol.cjs')

// Only closed diagnostics leave the process. In particular never forward a
// verification URL, a password, a QR string from a log, or an SDK error body.
function diagnosis(e) {
  const s = String(e?.message || '')
  if (/不符|不一致/.test(s)) return 'mismatch'
  if (/过期|失效|超时|取消/.test(s)) return 'expired'
  if (/二维码/.test(s)) return 'qr_error'
  if (/验证|保护|设备锁/.test(s)) return 'verify'
  return 'login_error'
}

function attach(bot, write, onQr = () => {}) {
  let timer,
    ended = false,
    online = false
  const stopPolling = () => {
    clearInterval(timer)
    timer = undefined
  }
  function fail(reason) {
    if (ended) return
    ended = true
    stopPolling()
    write({ kind: 'error', reason })
  }
  function login() {
    try {
      bot.login()
    } catch {
      fail('login_error')
    }
  }
  bot.on('system.login.qrcode', ({ image }) => {
    stopPolling()
    onQr()
    if (ended || online) return
    if (
      !Buffer.isBuffer(image) ||
      image.length > 256 * 1024 ||
      image.subarray(0, 8).toString('hex') !== '89504e470d0a1a0a'
    )
      return fail('qr_error')
    write({ kind: 'qr', png: image.toString('base64') })
    // As in Icalingua++ LoginView.vue, poll only while this QR is current.
    const deadline = Date.now() + 120000
    timer = setInterval(() => {
      if (bot.isOnline()) return stopPolling()
      if (Date.now() >= deadline) return fail('expired')
      login()
    }, 5000)
  })
  bot.on('system.login.error', (e) => fail(diagnosis(e)))
  for (const method of ['slider', 'auth', 'device'])
    bot.on('system.login.' + method, () => fail('verify'))
  bot.on('system.offline', () => fail('offline'))
  bot.on('system.online', () => {
    stopPolling()
    if (ended || online) return
    const info = bot.getLoginInfo().data
    const v = bot.getVersionInfo().data
    if (info?.user_id !== bot.uin || !bot.isOnline()) return fail('mismatch')
    if (v?.app_name !== sdkName || v.app_version !== sdkVersion || v.protocol_version !== 'v11')
      return fail('version')
    online = true
    write({
      kind: 'online',
      qq: String(info.user_id),
      nickname: String(info.nickname || '').slice(0, 100),
      version: v.app_version,
      app: v.app_name,
      protocol: v.protocol_version,
    })
  })
  for (const type of ['notice', 'message', 'request'])
    bot.on(type, (data) => {
      if (ended || !online) return
      const event = normalize(data, bot.uin)
      if (event) write({ kind: 'event', event })
    })
  return {
    login,
    stop() {
      ended = true
      stopPolling()
      bot.terminate()
    },
    async request({ echo, action, params }) {
      if (ended || typeof echo !== 'string' || !/^[a-f0-9]{24}$/.test(echo)) return
      let response
      try {
        response = online ? await dispatch(bot, action, params) : failure(104)
      } catch {
        response = failure(100)
      }
      if (!ended) write({ kind: 'reply', echo, ...response })
    },
  }
}
function main() {
  process.umask(0o077)
  const raw = process.stdout.write.bind(process.stdout)
  const write = (packet) => raw(JSON.stringify(packet) + '\n')
  // Reserve stdout exclusively for framed IPC. Some SDK builds print QR art
  // directly even when logging is disabled.
  process.stdout.write = () => true
  const uin = Number(process.argv[2])
  if (!valid(uin)) return write({ kind: 'error', reason: 'number' })
  const sdk = require('oicq-icalingua-plus-plus')
  if (require('oicq-icalingua-plus-plus/package.json').version !== sdkVersion)
    return write({ kind: 'error', reason: 'version' })
  const folder = path.resolve('state')
  const bot = sdk.createClient(uin, {
    platform: 64,
    useNT: true,
    data_dir: folder,
    ignore_self: true,
    brief: true,
    log_level: 'off',
    reconn_interval: 0,
    kickoff: false,
    resend: false,
  })
  function clearQr() {
    fs.rmSync(path.join(folder, String(uin), 'qrcode.png'), { force: true })
  }
  const client = attach(bot, write, clearQr)
  const lines = readline.createInterface({ input: process.stdin, terminal: false, crlfDelay: Infinity })
  function finish() {
    clearQr()
    try {
      client.stop()
    } finally {
      process.exit(0)
    }
  }
  lines.on('line', (line) => {
    if (line.length > 12 * 1024 * 1024) return finish()
    let packet
    try {
      packet = JSON.parse(line)
    } catch {
      return finish()
    }
    if (packet?.kind === 'stop') return finish()
    if (packet?.kind === 'call') void client.request(packet)
  })
  lines.on('close', finish)
  process.once('SIGTERM', finish)
  process.stdout.on('error', finish)
  client.login()
}
function check() {
  const sdk = require('oicq-icalingua-plus-plus')
  const installed = require('oicq-icalingua-plus-plus/package.json').version
  if (installed !== sdkVersion || typeof sdk.createClient !== 'function') {
    throw Error('Invalid Icalingua++ runtime')
  }
  console.log('Node.js ' + process.version + ' / Icalingua++ OICQ ' + installed + ' OK')
}
if (require.main === module) {
  if (process.argv[2] === '--check') check()
  else main()
}
module.exports = { attach, diagnosis }
