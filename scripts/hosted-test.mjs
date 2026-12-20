// A private HTTP and WS peer simulates the phone. The site never sees a pairing key.
import { chromium, webkit, devices } from '../web/node_modules/playwright/index.mjs'
import { strict as assert } from 'node:assert'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'

process.env.UI_TEST_QR = '1'
process.env.UI_TEST_HOSTED = '1'
const windows = process.argv.includes('--windows')
process.env.UI_TEST_WINDOWS = windows ? '1' : '0'
process.env.UI_TEST_ICALINGUA = '1'
const { ready, results, shutdown } = await import('./test-server.mjs')
let desktop, mobile, pc, phone
const errors = []
try {
  const { port, code, login } = await ready
  const local = 'http://127.0.0.1:' + port
  const user = { name: 'admin', password: 'isolated-server-browser-test' }
  desktop = await chromium.launch({
    executablePath:
      process.env.CHROMIUM || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
    headless: true,
  })
  mobile = await webkit.launch({ executablePath: webkit.executablePath(), headless: true })
  pc = await desktop.newPage({ viewport: { width: 1366, height: 850 }, locale: 'zh-CN' })
  phone = await mobile.newPage({ ...devices['iPhone 13'], locale: 'zh-CN' })
  const dialog = (page) => page.locator('.qq-login:visible')
  const button = (page, name) => page.getByRole('button', { name, exact: true })
  async function snap(page, name) {
    await page.waitForTimeout(350)
    await page.evaluate(() => document.fonts.ready)
    const fits = await page.evaluate(() => {
      const body = document.querySelector('.qq-login .el-dialog__body')
      return (
        document.documentElement.scrollWidth <= innerWidth + 1 &&
        body &&
        body.scrollWidth <= body.clientWidth + 1
      )
    })
    assert.ok(fits, name + ' width')
    await page.screenshot({
      path: resolve(results, (windows ? 'windows-' : 'hosted-') + name + '.png'),
      scale: 'css',
      animations: 'disabled',
    })
  }
  async function api(page, path, data) {
    const r = await page.request.fetch(local + '/api/' + path, {
      method: data ? 'POST' : 'GET',
      data,
      headers: { 'X-Caibao': '1' },
    })
    assert.equal(r.status(), 200, path)
    return r.json()
  }
  const state = async () => (await pc.request.get(login + '/test-result')).json()
  for (const page of [phone, pc]) {
    page.setDefaultTimeout(16000)
    page.on('pageerror', (e) => errors.push(e.message))
    page.on('request', (r) => {
      // Account and group rows use public profile photo URLs after pairing.
      // The isolated browser blocks the image below. Any other destination fails the test.
      if (
        !r.url().startsWith(local + '/') &&
        !(
          r.resourceType() === 'image' &&
          (/^https:\/\/q1\.qlogo\.cn\/g\?b=qq&nk=(12345678|23456789|22334455|33445566)&s=100$/.test(
            r.url(),
          ) ||
            /^https:\/\/p\.qlogo\.cn\/gh\/(2233445[5-8])\/\1\/100\/$/.test(r.url()))
        )
      )
        errors.push('unexpected ' + r.resourceType() + ' origin: ' + new URL(r.url()).origin)
    })
    page.on('response', async (r) => {
      if (!r.url().startsWith(local + '/api/')) return
      if (r.status() >= 400) errors.push(r.status() + ' ' + r.url().split('?')[0])
      if (!r.url().includes('/napcat/')) return
      if (r.headers()['cache-control'] !== 'no-store') errors.push('missing no-store')
      const text = await r.text().catch(() => '')
      if (
        text.includes('test-only-credential') ||
        text.includes('Bearer ') ||
        text.includes('webui-key') ||
        text.includes('ws://console')
      )
        errors.push('private connection details')
    })
    await page.route('**/*', (r) =>
      r
        .request()
        .url()
        .startsWith(local + '/')
        ? r.continue()
        : r.abort(),
    )
    await api(page, 'login', page === phone ? { ...user, code } : user)
    const direct = windows && page === pc
    await page.goto(local + (direct ? '/#/accounts?new=1' : ''))
    if (windows && page === phone) {
      await button(page, 'Icalingua++ 登录').click()
      const ica = page.locator('.ica-scan:visible')
      await ica.locator('#ica-account').fill('12345678')
      await button(ica, '获取登录二维码').click()
      await ica.getByText('ICA-NETWORK-TIMEOUT').waitFor()
      await ica.getByText('已自动改用 QQ 默认地址尝试一次。').waitFor()
      await button(ica, '用 NapCat 扫码').click()
      await dialog(page).getByText('请在 Windows 窗口确认').waitFor()
      await snap(page, 'prepare-windows')
      assert.doesNotMatch(await dialog(page).innerText(), /token|管理链接|WebUi/i)
      const simulate = async (answer) =>
        (await page.request.post(login + '/simulate-windows-confirmation/' + answer)).json()
      assert.deepEqual(await simulate('no'), { requests: 1 })
      await dialog(page).getByText('已取消本机安装').waitFor()
      await button(dialog(page), '重新准备').click()
      await dialog(page).getByText('请在 Windows 窗口确认').waitFor()
      assert.deepEqual(await simulate('yes'), { requests: 2 })
      await dialog(page).getByText('下载组件 · 67%').waitFor()
      await dialog(page).getByText('已从 30% 继续').waitFor()
      await dialog(page).getByText('79.7 / 118.4 MiB').waitFor()
      await dialog(page).getByText('640.0 KiB/s').waitFor()
      await snap(page, 'installing')
      await button(dialog(page), '后台下载').click()
      await dialog(page).waitFor({ state: 'hidden' })
      await button(page, '扫码登录个人 QQ').click()
      await dialog(page).getByText('已从 30% 继续').waitFor()
      await page.setViewportSize({ width: 320, height: 568 })
      await snap(page, 'installing-narrow')
      await page.setViewportSize({ width: 390, height: 844 })
      assert.equal(await page.locator('.el-notification:visible').count(), 0)
      // A phone or browser can be backgrounded during the Windows dialog.
      await page.evaluate(() => {
        Object.defineProperty(document, 'hidden', { configurable: true, value: true })
        document.dispatchEvent(new Event('visibilitychange'))
      })
      assert.deepEqual(await simulate('installed'), { requests: 2 })
      await page.evaluate(() => {
        delete document.hidden
        document.dispatchEvent(new Event('visibilitychange'))
      })
    } else if (!windows && page === phone) {
      await button(page, 'Icalingua++ 登录').click()
      const ica = page.locator('.ica-scan:visible')
      await ica.locator('#ica-account').fill('12345678')
      await button(ica, '获取登录二维码').click()
      await ica.getByText('服务器扫码已启用').waitFor()
      await button(ica, '用服务器扫码').click()
    } else if (!direct) await button(page, '扫码登录 QQ').click()
    await dialog(page).locator('.qr svg').waitFor()
    const body = await dialog(page).innerText()
    assert.ok(body.includes(windows ? '个人 QQ 运行在本机' : '个人 QQ 运行在服务器'))
    if (windows) assert.doesNotMatch(body, /服务器登录/)
    assert.match(body, /NapCat 支持搜号与查找群友，新版服务器可直接提交/)
    assert.match(body, /批量添加好友，请选择 Icalingua\+\+ 登录/)
    assert.doesNotMatch(body, /NapCat 管理|管理链接|OneBot|WebUI|管理授权|令牌|密码/)
    assert.equal(await dialog(page).locator('input:not([type=checkbox])').count(), 0)
    await snap(page, page === phone ? 'iphone' : 'desktop')
    if (page === phone) {
      await dialog(page).locator('.phone-tip').waitFor()
      await page.setViewportSize({ width: 320, height: 568 })
      await snap(page, 'narrow')
      await page.setViewportSize({ width: 390, height: 844 })
      const cancelled = page.waitForResponse((r) => r.url().endsWith('/napcat/cancel'))
      await button(dialog(page), '取消').click()
      await cancelled
      await dialog(page).waitFor({ state: 'hidden' })
    }
  }
  assert.deepEqual(await state(), { auto: '', connections: 0 })
  assert.equal((await api(pc, 'accounts')).length, 0)
  // Only the test runner may reach this endpoint. No further UI interaction before connection.
  assert.ok((await pc.request.post(login + '/simulate-phone-confirmation')).ok())
  await dialog(pc).getByText('已扫码，等待 QQ 确认').waitFor()
  assert.equal(await dialog(pc).locator('.qr svg').count(), 0)
  await dialog(pc)
    .getByText(windows ? '下次启动财宝时将尝试恢复登录' : '服务器重启后将尝试恢复登录')
    .waitFor()
  await snap(pc, 'connected')
  assert.deepEqual(await state(), { auto: '12345678', connections: 1 })
  await button(pc, '完成').click()
  await dialog(pc).waitFor({ state: 'hidden' })
  await pc.close()
  await phone.goto(local + '/#/accounts')
  await phone.reload()
  await phone.getByText('个人 QQ · 已核验').waitFor()
  const rows = await api(phone, 'accounts')
  assert.equal(rows.length, 1)
  assert.ok(rows[0].personal_verified && rows[0].online)
  await button(phone, '登录管理').click()
  await button(phone, '确认接入').waitFor()
  await dialog(phone).getByText('QQ 12345678', { exact: true }).waitFor()
  await snap(phone, 'existing')
  await dialog(phone).locator('.el-checkbox').click()
  await button(phone, '确认接入').click()
  await dialog(phone).getByText('已关闭重启后自动恢复').waitFor()
  assert.deepEqual(await (await phone.request.get(login + '/test-result')).json(), {
    auto: '',
    connections: 1,
  })
  await button(phone, '完成').click()
  await dialog(phone).waitFor({ state: 'hidden' })
  await button(phone, '登录管理').click()
  await button(phone, '确认接入').waitFor()
  assert.equal(await dialog(phone).getByRole('checkbox').isChecked(), false)
  await button(dialog(phone), '取消').click()
  await dialog(phone).waitFor({ state: 'hidden' })
  assert.equal((await api(phone, 'messages')).total, 0)
  assert.equal(rows[0].group_applications, 'napcat')
  const writes = async () => (await phone.request.get(login + '/test-applications')).json()
  const groupPage = local + '/#/requests?tab=groups'
  await phone.goto(groupPage)
  const modal = phone.locator('.el-dialog.application-modal:visible')
  const review = phone.getByRole('dialog', { name: '批量提交入群申请' })
  await button(phone, '批量申请加群').tap()
  await modal.getByLabel('批量群号').fill('22334455\n22334456\n22334457\n22334458\n22334455')
  await button(modal, '预检名单').tap()
  await button(modal, '检查入群要求（4）').tap()
  await review.getByText('核对入群要求', { exact: true }).waitFor()
  await review.getByText('该群人数已满', { exact: true }).waitFor()
  assert.ok(await button(review, '确认提交（3）').isDisabled())
  assert.deepEqual(await writes(), [])
  await button(review, '待答群留到手工处理').tap()
  assert.ok(await button(review, '确认提交（2）').isEnabled())
  const manual = local + '/#/requests?tab=groups&status=manual'
  await button(review, '暂不提交').tap()
  await review.waitFor({ state: 'hidden' })
  await phone.goto(manual)
  await phone.reload()
  await phone.getByText(/需填写入群答案 · 最近在读哪一本书/).waitFor()
  assert.equal(await button(phone, '手工核对').count(), 2)
  assert.deepEqual(await writes(), [])
  await phone.goto(groupPage)
  await button(phone, '继续核对').tap()
  await review.getByLabel('群 22334456 的入群答案').fill('小王子')
  await review
    .getByText('同城摄影交流', { exact: true })
    .locator('xpath=ancestor::section')
    .locator('label.el-checkbox')
    .tap()
  const send = button(review, '确认提交（2）')
  assert.ok(await send.isEnabled())
  assert.equal(await review.getByText('已在 QQ 提交').count(), 0)
  assert.ok(
    await review.evaluate(
      (el) =>
        el.scrollWidth <= el.clientWidth + 1 && document.documentElement.scrollWidth <= innerWidth + 1,
    ),
  )
  await review.locator('.targets').evaluate((el) => {
    el.scrollTop = 0
  })
  await phone.screenshot({
    path: resolve(results, (windows ? 'windows' : 'hosted') + '-group-review.png'),
    scale: 'css',
    animations: 'disabled',
  })
  await send.tap()
  await button(review, '后台继续').tap()
  await review.waitFor({ state: 'hidden' })
  await phone.goto('about:blank')
  for (let i = 0; i < 70 && (await writes()).length < 2; i++) await phone.waitForTimeout(150)
  assert.deepEqual(await writes(), [
    { group: '22334455', message: '' },
    { group: '22334456', message: '小王子' },
  ])
  await phone.goto(groupPage)
  await button(phone, '最近批次').tap()
  await review.getByText('已受理 2 个', { exact: true }).waitFor()
  await phone.screenshot({
    path: resolve(results, (windows ? 'windows' : 'hosted') + '-group-result.png'),
    scale: 'css',
    animations: 'disabled',
  })
  await button(review, '完成').tap()
  await review.waitFor({ state: 'hidden' })
  const records = async () =>
    (await api(phone, 'accounts/' + rows[0].id + '/requests?section=groups&status=pending')).items
  const pending = await records()
  assert.equal(pending.filter((t) => t.subtype === 'prepared').length, 2)
  assert.equal(pending.filter((t) => t.subtype === 'submitted').length, 2)
  // Simulate an operator returning to a saved list after upgrading.
  await phone
    .locator('.application-list, .request-list, main')
    .first()
    .getByText('本页可提交', { exact: true })
    .first()
    .tap()
  await button(phone, '提交所选').tap()
  await button(review, '确认提交（1）').waitFor()
  assert.deepEqual(
    (await writes()).map((w) => w.group),
    ['22334455', '22334456'],
  )
  await button(review, '确认提交（1）').tap()
  await review.getByText('已受理 1 个', { exact: true }).waitFor()
  assert.deepEqual(
    (await writes()).map((w) => w.group),
    ['22334455', '22334456', '22334458'],
  )
  if (windows) {
    const account = 'accounts/' + rows[0].id
    await api(phone, account + '/sync/user', {})
    const receipts = await writes()
    await phone.goto(local + '/#/friends')
    await phone.getByLabel('选择 23456789', { exact: true }).tap()
    await phone.getByLabel('选择 22334455', { exact: true }).tap()
    await button(phone, '发起群聊').tap()
    const create = phone.getByRole('dialog', { name: '发起群聊' })
    await create.getByLabel('新群名称').fill('读书讨论')
    await button(create, '核对邀请名单').tap()
    const confirm = button(create, '确认建群并邀请')
    await confirm.waitFor()
    assert.ok(await confirm.isDisabled())
    assert.deepEqual(await writes(), receipts)
    await create.locator('label.el-checkbox').tap()
    assert.ok(await phone.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
    await phone.screenshot({ path: resolve(results, 'chat-confirm.png'), scale: 'css' })
    await confirm.tap()
    await create.getByText(/已返回群号.*22336688/).waitFor()
    assert.deepEqual(await writes(), [...receipts, { created: '读书讨论', count: 2 }])
    assert.equal((await api(phone, 'messages')).total, 0)
    assert.equal((await api(phone, account + '/group-chats'))[0].state, 'created')
    console.log('手机两位好友发起群聊、独立授权、返回群号、无额外私聊通过')
  }
  console.log('手机批量入群检查、逐群答案、跳过满群、关闭页面后后台执行、旧名单续提、回执分级通过')
  assert.deepEqual(errors, [])
  console.log(
    (windows ? 'Windows 本机' : '服务器') +
      '模式通过桌面、iPhone WebKit、扫码免填表、自动连接、关闭网页后仍在线、原账号确认、恢复开关测试',
  )
} catch (e) {
  for (const page of [pc, phone]) {
    if (!page || page.isClosed()) continue
    console.error(
      (
        await page
          .locator('body')
          .innerText()
          .catch(() => '')
      ).slice(-280),
    )
    await page
      .screenshot({
        path: resolve(results, page === pc ? 'hosted-pc-error.png' : 'hosted-phone-error.png'),
        scale: 'css',
      })
      .catch(() => {})
  }
  console.error(errors)
  throw e
} finally {
  await mobile?.close()
  await desktop?.close()
  await shutdown()
}
