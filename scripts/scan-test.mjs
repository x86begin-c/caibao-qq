// Whole path through two local HTTP servers with an isolated WebUI and Universal WS peer.
import { chromium, webkit, devices } from '../web/node_modules/playwright/index.mjs'
import { strict as assert } from 'node:assert'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'

process.env.UI_TEST_QR = '1'
const { ready, results, shutdown } = await import('./test-server.mjs')
let desktop, mobile, pc, phone
const errors = []
try {
  const { port, code, login } = await ready
  const local = 'http://127.0.0.1:' + port
  const key = 'browser-test-WebUI'
  const account = { name: 'admin', password: 'isolated-scan-browser-test' }
  desktop = await chromium.launch({
    executablePath:
      process.env.CHROMIUM || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
    headless: true,
  })
  mobile = await webkit.launch({ executablePath: webkit.executablePath(), headless: true })
  pc = await desktop.newPage({ viewport: { width: 1366, height: 850 }, locale: 'zh-CN' })
  phone = await mobile.newPage({ ...devices['iPhone 13'], locale: 'zh-CN' })
  const button = (page, name) => page.getByRole('button', { name, exact: true })
  const dialog = (page) => page.locator('.qq-login:visible')
  const snap = async (page, name) => {
    await page.waitForTimeout(330)
    await page.evaluate(() => document.fonts.ready)
    const layout = await page.evaluate(() => {
      const dialog = document.querySelector('.qq-login')
      const body = dialog?.querySelector('.el-dialog__body')
      return {
        page: document.documentElement.scrollWidth <= innerWidth + 1,
        panel:
          !dialog ||
          (dialog.getBoundingClientRect().left >= -1 &&
            dialog.getBoundingClientRect().right <= innerWidth + 1),
        body: !body || body.scrollWidth <= body.clientWidth + 1,
      }
    })
    assert.deepEqual(
      layout,
      { page: true, panel: true, body: true },
      name + ' ' + JSON.stringify(layout),
    )
    await page.screenshot({
      path: resolve(results, 'scan-' + name + '.png'),
      scale: 'css',
      animations: 'disabled',
    })
  }
  async function api(page, path, data) {
    const response = await page.request.fetch(local + '/api/' + path, {
      method: data ? 'POST' : 'GET',
      data,
      headers: { 'X-Caibao': '1' },
    })
    assert.equal(response.status(), 200, path)
    return response.json()
  }
  for (const page of [pc, phone]) {
    page.setDefaultTimeout(14000)
    page.on('pageerror', (e) => errors.push(e.message))
    page.on('request', (r) => {
      if (r.url().includes(key) || r.url().includes('txz.qq.com') || r.url().startsWith(login + '/'))
        errors.push('sensitive request outside application')
    })
    page.on('response', async (r) => {
      if (!r.url().startsWith(local + '/api/')) return
      if (r.status() >= 400) errors.push(r.status() + ' ' + r.url().split('?')[0])
      if (!r.url().includes('/napcat/')) return
      if (r.headers()['cache-control'] !== 'no-store') errors.push('missing no-store')
      const body = await r.text().catch(() => '')
      if (body.includes(key) || body.includes('test-only-credential') || body.includes('Bearer '))
        errors.push('sensitive response')
    })
    await page.route('**/*', (r) =>
      r
        .request()
        .url()
        .startsWith(local + '/')
        ? r.continue()
        : r.abort(),
    )
  }
  await api(pc, 'login', { ...account, code })
  await pc.goto(local)
  const instancePath = '**/api/napcat/instances'
  const dockerDefault = async (route) => {
    const response = await route.fetch()
    const instances = await response.json()
    instances[0].address = 'host.docker.internal:6099'
    await route.fulfill({ response, json: instances })
  }
  await pc.route(instancePath, dockerDefault)
  await button(pc, '扫码登录 QQ').click()
  await dialog(pc).getByText('服务器扫码未启用').waitFor()
  assert.equal(await dialog(pc).locator('input').count(), 0)
  await snap(pc, 'server-setup')
  await pc.setViewportSize({ width: 320, height: 568 })
  await snap(pc, 'server-setup-narrow')
  await pc.setViewportSize({ width: 1366, height: 850 })
  await button(pc, '连接已有的 NapCat').click()
  await dialog(pc).locator('#webui-address').waitFor()
  await button(dialog(pc), '取消').click()
  await dialog(pc).waitFor({ state: 'hidden' })
  await button(pc, '扫码登录个人 QQ').click()
  await dialog(pc).getByText('服务器扫码未启用').waitFor()
  await pc.unroute(instancePath, dockerDefault)
  await button(pc, '已启用，重新检测').click()
  await dialog(pc).getByText('首次连接 NapCat', { exact: true }).waitFor()
  assert.equal(await dialog(pc).getByText('OneBot 访问令牌').count(), 0)
  assert.equal(await dialog(pc).locator('input[type=password]').count(), 1)
  await snap(pc, 'setup')
  await dialog(pc).locator('summary').click()
  await snap(pc, 'instructions')
  await dialog(pc).locator('summary').click()
  await pc.locator('#webui-address').fill('WebUi User Panel Url: ' + login + '/webui?token=' + key)
  await dialog(pc).locator('.el-checkbox').click()
  await button(pc, '连接并获取二维码').click()
  await pc.locator('#webui-otp').fill('084261')
  await button(pc, '验证并继续').click()
  await dialog(pc).locator('.qr svg').waitFor()
  await snap(pc, 'qr-desktop')
  const before = await dialog(pc).locator('.qr svg').innerHTML()
  assert.equal((await api(pc, 'accounts')).length, 0)
  const stop = pc.waitForResponse((r) => r.url().endsWith('/napcat/cancel'))
  await button(dialog(pc), '取消').click()
  await stop
  await dialog(pc).waitFor({ state: 'hidden' })
  await snap(pc, 'empty')
  assert.equal((await api(pc, 'napcat/instances'))[0].saved, true)
  console.log('首次配对、TOTP、渲染二维码、取消不新增账号、加密记住授权通过')

  await api(phone, 'login', account)
  await phone.goto(local + '/#/accounts')
  await button(phone, '扫码登录个人 QQ').click()
  await phone.locator('#webui-otp').fill('084261')
  await button(phone, '验证并继续').click()
  await dialog(phone).locator('.qr svg').waitFor()
  await dialog(phone).locator('.phone-tip').waitFor()
  await snap(phone, 'qr-iphone')
  await phone.setViewportSize({ width: 320, height: 568 })
  await snap(phone, 'qr-narrow')
  await phone.setViewportSize({ width: 390, height: 844 })
  // Hold one automatic status response while the user asks to refresh.
  let releasePoll
  const held = new Promise((resolve) => {
    releasePoll = resolve
  })
  let sawPoll,
    heldStatus = false
  const underway = new Promise((resolve) => {
    sawPoll = resolve
  })
  let refreshes = 0
  phone.on('request', (request) => {
    if (request.url().endsWith('/api/napcat/refresh')) refreshes++
  })
  await phone.route(
    '**/api/napcat/status?*',
    async (route) => {
      heldStatus = true
      sawPoll()
      await held
      await route.continue()
    },
    { times: 1 },
  )
  await Promise.race([underway, phone.waitForTimeout(5000)])
  try {
    assert.ok(heldStatus, 'automatic status poll reached')
    await button(phone, '刷新二维码').click()
  } finally {
    releasePoll()
  }
  await phone.waitForFunction((old) => {
    const svg = document.querySelector('.qq-login .qr svg')
    return svg && svg.innerHTML !== old
  }, before)
  assert.equal(refreshes, 1)
  await dialog(phone).getByText('已扫码，等待 QQ 确认').waitFor()
  assert.equal(await dialog(phone).locator('.qr svg').count(), 0)
  await snap(phone, 'scanned')
  await button(phone, '确认接入').waitFor()
  await dialog(phone).getByText('QQ 12345678', { exact: true }).waitFor()
  await snap(phone, 'confirm')
  assert.equal((await api(pc, 'accounts')).length, 0)
  await button(phone, '确认接入').click()
  await dialog(phone).getByText('个人 QQ 已连接').waitFor()
  await snap(phone, 'connected')
  await button(phone, '同步好友和群组').click()
  await dialog(phone).getByText('已同步 1 位好友和 1 个群组').waitFor()
  await button(phone, '完成').click()
  await dialog(phone).waitFor({ state: 'hidden' })
  assert.equal((await api(pc, 'accounts'))[0].personal_verified, true)
  await pc.getByText('个人 QQ · 已核验').waitFor()
  await snap(pc, 'account')
  await snap(phone, 'account-iphone')
  await button(pc, '账号配置').click()
  await pc.locator('.el-drawer:visible').waitFor()
  assert.equal(await pc.locator('.el-drawer:visible input[type=password]').count(), 0)
  await button(pc, '取消').click()
  await pc.locator('.el-drawer:visible').waitFor({ state: 'hidden' })
  await button(pc, '登录管理').click()
  await pc.locator('#webui-otp').fill('084261')
  await button(pc, '验证并继续').click()
  await button(pc, '确认接入').waitFor()
  await button(pc, '忘记管理授权').click()
  await button(pc.locator('.el-message-box:visible'), '确认').click()
  await pc.locator('#webui-address').waitFor()
  assert.equal((await api(pc, 'napcat/instances'))[0].saved, false)
  assert.equal((await api(pc, 'accounts'))[0].online, true)
  assert.equal((await api(pc, 'messages')).total, 0)
  for (const page of [pc, phone]) {
    const storage = await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))
    assert.ok(
      !storage.includes(key) &&
        !storage.includes('txz.qq.com') &&
        !storage.includes('test-only-credential'),
    )
  }
  assert.deepEqual(errors, [])
  console.log(
    '桌面与 iPhone WebKit、刷新、扫码、核对号码、自动写入、反向握手、同步好友群组、忘记授权通过',
  )
} catch (e) {
  for (const [page, name] of [
    [pc, 'pc'],
    [phone, 'phone'],
  ]) {
    if (!page) continue
    console.error(
      name,
      (
        await page
          .locator('body')
          .innerText()
          .catch(() => '')
      ).slice(-250),
    )
    await page
      .screenshot({ path: resolve(results, 'scan-failure-' + name + '.png'), scale: 'css' })
      .catch(() => {})
  }
  console.error(errors)
  throw e
} finally {
  await mobile?.close()
  await desktop?.close()
  await shutdown()
}
