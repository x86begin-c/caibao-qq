'use strict'
const { spawn } = require('node:child_process')
const path = require('node:path')

// Only an explicit local Windows login starts the helper. Its private pipe is
// separate from the JSON transport to FastAPI. No password in arguments, URLs,
// environment, diagnostic text, RPCs or files.
function prompt(qq, python, signal) {
  if (process.platform !== 'win32' || !path.isAbsolute(python)) throw Error('Unavailable')
  return new Promise((resolve, reject) => {
    const file = path.join(__dirname, '..', 'scripts', 'windows_login.py')
    const helper = spawn(python, ['-I', '-B', '-X', 'utf8', file, String(qq)], {
      windowsHide: true,
      stdio: ['pipe', 'pipe', 'ignore'],
      signal,
      timeout: 130000,
    })
    const secret = Buffer.alloc(16)
    let length = 0
    function discard() {
      secret.fill(0)
      reject(Error('Local prompt unavailable'))
    }
    helper.once('error', discard)
    helper.stdin.on('error', discard)
    helper.stdout.on('error', discard)
    helper.stdout.on('data', (data) => {
      length += data.length
      if (length <= secret.length && !signal.aborted) data.copy(secret, length - data.length)
      data.fill(0)
    })
    helper.once('close', (code) => {
      if (!signal.aborted && code === 0 && length === secret.length) return resolve(secret)
      if (code === 2 && length === 0) return resolve(null)
      discard()
    })
    // Leave stdin open. The dialog closes if its owner exits unexpectedly.
    helper.stdin.write(Buffer.from([1]))
  })
}

// Only display a QQ-issued NT device challenge. No raw URL, phone, device
// metadata or callback is exported. Do not resolve redirects or call the URL.
function deviceImage(value) {
  if (typeof value !== 'string' || value.length > 1500 || !/^[\x21-\x7e]+$/.test(value)) return
  if (!value.startsWith('https://ti.qq.com/safe/') || value.includes('\\')) return
  const url = new URL(value)
  if (
    url.origin !== 'https://ti.qq.com' ||
    !url.pathname.startsWith('/safe/') ||
    url.hash ||
    url.searchParams.getAll('is_nt').length !== 1 ||
    url.searchParams.get('is_nt') !== '1'
  )
    return
  const QRCode = require('qrcode-terminal/vendor/QRCode')
  const level = require('qrcode-terminal/vendor/QRCode/QRErrorCorrectLevel')
  const { PNG } = require('pngjs')
  const qr = new QRCode(-1, level.M)
  qr.addData(value)
  qr.make()
  const size = qr.getModuleCount()
  const scale = 4
  const width = (size + 8) * scale
  const image = new PNG({ width, height: width })
  image.data.fill(255)
  for (let y = 0; y < size; y++)
    for (let x = 0; x < size; x++) {
      if (!qr.isDark(y, x)) continue
      for (let dy = 0; dy < scale; dy++)
        for (let dx = 0; dx < scale; dx++) {
          const index = ((scale * (y + 4) + dy) * width + scale * (x + 4) + dx) * 4
          image.data.fill(0, index, index + 3)
        }
    }
  return PNG.sync.write(image)
}

module.exports = { prompt, deviceImage }
