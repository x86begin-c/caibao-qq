'use strict'
const fs = require('node:fs')
const net = require('node:net')
const path = require('node:path')
const { randomUUID } = require('node:crypto')
const readline = require('node:readline')
const { prompt, deviceImage } = require('./windows-login.cjs')
const { dispatch, failure, normalize, valid, sdkName, sdkVersion } = require('./protocol.cjs')

// Only closed diagnostics leave the process. In particular never forward a
// verification URL, a password, a QR string from a log, or an SDK error body.
// SDK 1.26.34 uses this built-in endpoint when auto_server is disabled.
const defaultHost = 'msfwifi.3g.qq.com'
const defaultPort = 8080
function cause(value) {
  const s = (typeof value === 'string' ? value : String(value?.code || value?.message || '')).slice(
    0,
    512,
  )
  if (s === 'Invalid Icalingua++ runtime') return 'version'
  if (/\[qsign\]|签名(失败|服务)/i.test(s)) return 'protocol'
  if (/\b(ENOSPC|EDQUOT)\b/.test(s)) return 'disk_full'
  if (/\b(ENAMETOOLONG|ENOTDIR|EISDIR|EROFS|EBUSY|ENOENT)\b/.test(s)) return 'storage'
  if (/\b(EACCES|EPERM)\b/.test(s)) return /connect|socket/i.test(s) ? 'network' : 'storage'
  if (/\b(ENOTFOUND|EAI_AGAIN|EAI_FAIL)\b/.test(s)) return 'dns'
  if (/\b(ETIMEDOUT|ESOCKETTIMEDOUT|(?:packet|package|connect|request) timeout)\b/i.test(s))
    return 'network_timeout'
  if (/\b(ECONNRESET|ECONNREFUSED|ECONNABORTED|EHOSTUNREACH|ENETUNREACH|ENETDOWN|EPIPE)\b/.test(s))
    return 'network'
  if (s === '获取二维码失败，请重试。') return 'no_image'
  return ''
}

function diagnosis(e, hint = '') {
  const s = String(e?.message || '')
  // Public SDK error codes (lib/ntlogin/index.js). Never expose the raw text.
  if (e?.code === 140022013) return 'credentials'
  if (e?.code === 140022004) return 'update'
  if ([140022005, 140022007, 150022021, 150022030, 237].includes(e?.code)) return 'protected'
  if ([140022008, 140022010, 140022011].includes(e?.code)) return 'verify'
  if (/不符|不一致/.test(s)) return 'mismatch'
  if (/验证|保护|设备锁/.test(s)) return 'verify'
  if (/过期|失效|扫码设备取消|二维码超时/.test(s)) return 'expired'
  // The SDK wraps every fetch exception in the same -1 event, immediately
  // after reporting the actual error to its logger. Never persist that text.
  if (e?.code === -1 && /获取二维码失败/.test(s)) return hint || 'qr_error'
  const known = cause(s)
  if (known) return known
  if (/二维码/.test(s)) return 'qr_error'
  return 'login_error'
}

function attach(bot, write, onQr = () => {}, askPassword = null) {
  const promptControl = new AbortController()
  let step = 'new'
  let timer,
    ended = false,
    online = false,
    hint = '',
    usedDefault = false
  // One SDK client per process, with SDK logging disabled. Only keep
  // allowlisted categories for the current event, never the diagnostic text.
  if (bot.logger) {
    bot.logger.error = (message) => {
      if (online || ended) return
      const code = cause(message)
      if (!code) return
      hint = code
      setImmediate(() => {
        if (hint === code) hint = ''
      })
    }
    bot.logger.mark = (message) => {
      if (typeof message === 'string' && message.startsWith('connecting to '))
        usedDefault = message === `connecting to ${defaultHost}:${defaultPort}`
    }
  }
  const stopPolling = () => {
    clearInterval(timer)
    timer = undefined
  }
  function releasePassword() {
    if (!askPassword) return
    promptControl.abort()
    if (Buffer.isBuffer(bot.password_md5)) {
      bot.password_md5.fill(0)
      bot.password_md5 = undefined
    }
  }
  function fail(reason) {
    if (ended) return
    ended = true
    releasePassword()
    stopPolling()
    write({ kind: 'error', reason, ...(usedDefault ? { usedDefault: true } : {}) })
  }
  async function localLogin() {
    if (step !== 'new' || ended) return
    step = 'prompt'
    let digest
    try {
      digest = await askPassword(promptControl.signal)
      if (ended) return
      if (digest === null) return fail('cancelled')
      if (!Buffer.isBuffer(digest) || digest.length !== 16) return fail('window')
      step = 'submitted'
      write({ kind: 'authenticating' })
      // Client.login makes a synchronous copy before connecting.
      bot.login(digest)
    } catch (error) {
      fail(step === 'prompt' ? 'window' : cause(error) || 'login_error')
    } finally {
      if (Buffer.isBuffer(digest)) digest.fill(0)
    }
  }
  function login() {
    if (ended || online) return
    if (askPassword) return localLogin()
    try {
      bot.login()
    } catch (error) {
      fail(cause(error) || 'login_error')
    }
  }
  bot.on('system.login.qrcode', ({ image } = {}) => {
    stopPolling()
    try {
      onQr()
    } catch (error) {
      return fail(cause(error) || 'storage')
    }
    if (ended || online) return
    if (askPassword) return fail('login_error')
    if (
      !Buffer.isBuffer(image) ||
      image.length > 256 * 1024 ||
      image.subarray(0, 8).toString('hex') !== '89504e470d0a1a0a'
    )
      return fail('image_invalid')
    write({ kind: 'qr', png: image.toString('base64') })
    // As in Icalingua++ LoginView.vue, poll only while this QR is current.
    const deadline = Date.now() + 120000
    timer = setInterval(() => {
      if (bot.isOnline()) return stopPolling()
      if (Date.now() >= deadline) return fail('expired')
      login()
    }, 5000)
  })
  bot.on('system.login.error', (e) => fail(diagnosis(e, hint)))
  bot.on('system.offline.network', () =>
    fail(online ? 'offline' : ['dns', 'network_timeout'].includes(hint) ? hint : 'network'),
  )
  bot.on('system.login.slider', () => fail(askPassword ? 'slider' : 'verify'))
  bot.on('system.login.auth', () => fail('verify'))
  bot.on('system.login.device', (event) => {
    if (ended || online) return
    if (!askPassword || step !== 'submitted') return fail('verify')
    try {
      const png = deviceImage(event?.url)
      if (!png) return fail('verify')
      step = 'device'
      write({ kind: 'device', png: png.toString('base64') })
    } catch {
      fail('verify')
    }
  })
  bot.on('system.offline', () => fail('offline'))
  bot.on('system.online', () => {
    stopPolling()
    if (ended || online) return
    if (askPassword && !['submitted', 'continued'].includes(step)) return fail('verify')
    const info = bot.getLoginInfo().data
    const v = bot.getVersionInfo().data
    if (info?.user_id !== bot.uin || !bot.isOnline()) return fail('mismatch')
    if (v?.app_name !== sdkName || v.app_version !== sdkVersion || v.protocol_version !== 'v11')
      return fail('version')
    online = true
    releasePassword()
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
    continueDevice() {
      // Same in-memory client as Icalingua++ reLoginAfterNtVerify. Never
      // handle a second challenge, repeat a password or assume success.
      if (step !== 'device' || ended || online || !askPassword) return
      step = 'continued'
      try {
        bot.login()
      } catch (error) {
        fail(cause(error) || 'login_error')
      }
    },
    stop() {
      ended = true
      releasePassword()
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
// A private write/delete check. It never reads or overwrites an existing
// device file and tests the same tree the SDK uses to save qrcode.png.
function writable(folder) {
  fs.mkdirSync(folder, { recursive: true, mode: 0o700 })
  const probe = path.join(folder, '.cb-' + randomUUID().slice(0, 8))
  fs.writeFileSync(probe, 'ok', { flag: 'wx', mode: 0o600 })
  fs.unlinkSync(probe)
}
function networkCheck(connect = net.createConnection) {
  return new Promise((resolve) => {
    const socket = connect({ host: defaultHost, port: defaultPort })
    const timer = setTimeout(() => done('network_timeout'), 4000)
    function done(result) {
      clearTimeout(timer)
      socket.destroy()
      resolve(result)
    }
    socket.once('connect', () => done('ok'))
    socket.once('error', (err) => {
      const code = cause(err)
      done(['dns', 'network_timeout'].includes(code) ? code : 'network')
    })
  })
}
function main() {
  process.umask(0o077)
  const raw = process.stdout.write.bind(process.stdout)
  const write = (packet) => raw(JSON.stringify(packet) + '\n')
  // Reserve stdout exclusively for framed IPC. Some SDK builds print QR art
  // directly even when logging is disabled.
  process.stdout.write = () => true
  if (process.argv[2] === '--diagnose') {
    const report = { kind: 'diagnostic', sdk: 'ok', storage: 'ok' }
    try {
      check()
    } catch {
      report.sdk = 'version'
    }
    try {
      writable(path.resolve('state', 'check'))
    } catch (e) {
      report.storage = cause(e) === 'disk_full' ? 'disk_full' : 'storage'
    }
    networkCheck().then((network) => write({ ...report, network }))
    return
  }
  const uin = Number(process.argv[2])
  if (!valid(uin)) return write({ kind: 'error', reason: 'number' })
  const folder = path.resolve('state')
  let bot
  try {
    writable(path.join(folder, String(uin)))
  } catch (e) {
    return write({ kind: 'error', reason: cause(e) === 'disk_full' ? 'disk_full' : 'storage' })
  }
  try {
    const sdk = check()
    bot = sdk.createClient(uin, {
      auto_server: process.argv[3] !== '--default-server',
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
  } catch (e) {
    return write({ kind: 'error', reason: cause(e) || 'runtime' })
  }
  function clearQr() {
    fs.rmSync(path.join(folder, String(uin), 'qrcode.png'), { force: true })
  }
  const askPassword =
    process.argv[3] === '--windows-login' ? (signal) => prompt(uin, process.argv[4], signal) : null
  const client = attach(bot, write, clearQr, askPassword)
  const lines = readline.createInterface({ input: process.stdin, terminal: false, crlfDelay: Infinity })
  function finish() {
    try {
      clearQr()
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
    if (packet?.kind === 'continue_device') client.continueDevice()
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
  return sdk
}
if (require.main === module) {
  if (process.argv[2] === '--check') {
    check()
    require('qrcode-terminal/vendor/QRCode')
    require('qrcode-terminal/vendor/QRCode/QRErrorCorrectLevel')
    require('pngjs')
    console.log('Node.js ' + process.version + ' / Icalingua++ OICQ ' + sdkVersion + ' OK')
  } else main()
}
module.exports = { attach, diagnosis, networkCheck, writable }
