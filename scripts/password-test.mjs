// Only the detached test process supplies a synthetic native outcome.
// Neither the browser nor this test uses a QQ password or contacts QQ.
import { chromium } from '../web/node_modules/playwright/index.mjs'
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'

process.env.UI_TEST_ICALINGUA = '1'
process.env.UI_TEST_LOCAL_LOGIN = '1'
const { ready, results, shutdown } = await import('./test-server.mjs')
let engine, page
try {
  const { port, code } = await ready
  const origin = 'http://127.0.0.1:' + port
  engine = await chromium.launch({
    executablePath:
      process.env.CHROMIUM || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
  })
  const large = { width: 1440, height: 950 }
  page = await engine.newPage({ viewport: large, locale: 'zh-CN', reducedMotion: 'reduce' })
  page.setDefaultTimeout(10000)
  const errors = [],
    requests = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.route('**/*', (route) => {
    const request = route.request()
    if (!request.url().startsWith(origin + '/')) return route.abort()
    const path = new URL(request.url()).pathname
    if (path.startsWith('/api/icalingua/') && request.method() === 'POST') {
      requests.push([path, request.postDataJSON()])
    }
    return route.continue()
  })
  const resp = await page.request.post(origin + '/api/login', {
    headers: { 'X-Caibao': '1' },
    data: { name: 'admin', password: 'local-browser-check', code },
  })
  assert.equal(resp.status(), 200)
  const login = page.locator('.ica-scan:visible')
  const button = (name, parent = login) => parent.getByRole('button', { name, exact: true })
  const qq = login.locator('#ica-account')
  const wait = (name) => login.getByText(name, { exact: true }).waitFor()
  const open = async () => {
    await button('Icalingua++ 登录', page).click()
    await button('账号密码').waitFor()
  }
  const close = async () => {
    await login.locator('.el-dialog__headerbtn').click()
    await login.waitFor({ state: 'hidden' })
  }
  async function screenshot(stage) {
    assert.equal(await login.locator('input[type=password]').count(), 0)
    assert.ok(await login.evaluate((el) => el.scrollWidth <= el.clientWidth + 1))
    await login.screenshot({
      path: resolve(results, 'password-' + stage + '.png'),
      animations: 'disabled',
    })
  }
  await page.goto(origin + '/#/accounts?new=icalingua')
  await button('账号密码').waitFor()
  await qq.fill('22998877')
  await button('获取登录二维码').click()
  await wait('ICA-NO-IMAGE')
  await screenshot('no-qr')
  await button('检查登录环境').click()
  await button('重新检查').waitFor()
  assert.equal(await login.getByText('正常', { exact: true }).count(), 3)
  await screenshot('checked')
  await page.setViewportSize({ width: 320, height: 568 })
  await screenshot('narrow')
  await page.setViewportSize(large)
  await close()
  await open()
  await button('账号密码').click()
  assert.ok(await button('打开本机密码窗口').isDisabled())
  await qq.fill('11998877')
  await screenshot('local')
  await button('打开本机密码窗口').click()
  await wait('请在 Windows 窗口输入 QQ 密码')
  await screenshot('prompt')
  await button('取消').click()
  await login.waitFor({ state: 'hidden' })
  const starts = () => requests.filter(([path]) => path.endsWith('/start'))
  const cancelled = () => requests.filter(([path]) => path.endsWith('/cancel'))
  // An interrupted page sends the same cancellation via a keepalive request.
  await open()
  await qq.fill('11998877')
  await button('账号密码').click()
  const status = page.waitForResponse((res) => res.url().includes('/api/icalingua/status?') && res.ok())
  await button('打开本机密码窗口').click()
  await status
  const before = cancelled().length
  const abandoned = page.waitForRequest((req) => req.url().endsWith('/api/icalingua/cancel'))
  await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pagehide')))
  await abandoned
  await login.waitFor({ state: 'hidden' })
  assert.equal(cancelled().length, before + 1)
  await open()
  await button('账号密码').click()
  await qq.fill('33998877')
  await button('打开本机密码窗口').click()
  await login.getByText(/本机密码窗口已取消/).waitFor()
  assert.equal(await qq.inputValue(), '33998877')
  await qq.fill('44998877')
  await button('打开本机密码窗口').click()
  await wait('请核对账号和密码')
  await screenshot('error')
  await button('返回登录').click()
  await qq.fill('55998877')
  await button('打开本机密码窗口').click()
  await wait('请在官方 QQ 中处理')
  assert.equal(await button('用 NapCat 扫码').count(), 0)
  await button('知道了').click()
  await login.waitFor({ state: 'hidden' })
  await page.getByTitle('切换外观').click()
  await open()
  await qq.fill('22998877')
  await button('获取登录二维码').click()
  await button('用账号密码登录').waitFor()
  await screenshot('no-qr-dark')
  await button('用账号密码登录').click()
  await login.getByRole('img', { name: 'QQ 设备验证二维码' }).waitFor()
  await screenshot('device')
  assert.equal(starts().at(-1)[1].qq, '22998877')
  assert.equal(starts().at(-1)[1].method, 'password')
  assert.equal((await (await page.request.get(origin + '/api/accounts')).json()).length, 0)
  await button('已验证，继续登录').click()
  await wait('个人 QQ 已连接')
  await button('完成').click()
  await login.waitFor({ state: 'hidden' })
  const rows = await (await page.request.get(origin + '/api/accounts')).json()
  assert.equal(rows.length, 1)
  assert.equal(rows[0].protocol, 'icalingua')
  assert.ok(rows[0].online)
  for (const [path, body] of requests) {
    assert.deepEqual(
      Object.keys(body).sort(),
      path.endsWith('/start')
        ? ['fresh', 'method', 'qq', 'replace']
        : path.endsWith('/diagnose')
          ? []
          : ['scan'],
    )
  }
  assert.deepEqual(errors, [])
  console.log('Windows 登录选择、本机取消、页面离开、失败、设备验证与一次性继续、窄屏和深色模式通过')
} catch (e) {
  await page?.screenshot({ path: resolve(results, 'password-failure.png') }).catch(() => {})
  throw e
} finally {
  await engine?.close()
  await shutdown()
}
