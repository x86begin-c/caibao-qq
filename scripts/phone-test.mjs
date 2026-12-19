import { chromium, webkit, devices } from '../web/node_modules/playwright/index.mjs'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { strict as assert } from 'node:assert'
import { ready, results, shutdown } from './test-server.mjs'

let desktop, mobile, phone, pc
const errors = []
try {
  const { port, code } = await ready
  const local = 'http://127.0.0.1:' + port
  desktop = await chromium.launch({
    executablePath:
      process.env.CHROMIUM || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
    headless: true,
  })
  mobile = await webkit.launch({ executablePath: webkit.executablePath(), headless: true })
  pc = await desktop.newPage({
    locale: 'zh-CN',
    viewport: { width: 1366, height: 820 },
    timezoneId: 'Asia/Shanghai',
  })
  phone = await mobile.newPage({
    ...devices['iPhone 13'],
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
    deviceScaleFactor: 2,
  })
  for (const page of [pc, phone]) {
    page.setDefaultTimeout(13000)
    page.on('console', (e) => {
      if (e.type() === 'error' || e.type() === 'warning') {
        if (!e.text().includes('Failed to load resource'))
          console.warn('Console', e.text().slice(0, 150))
      }
    })
    page.on('pageerror', (e) => {
      console.log('Page error', e.message)
      errors.push(e.message)
    })
    page.on('response', (r) => {
      if (r.url().startsWith(local) && r.status() >= 400 && r.url() !== local + '/')
        errors.push(r.status() + ' ' + r.url())
    })
    await page.route('**/*', (route) => {
      const url = route.request().url()
      return url.startsWith(local + '/') ||
        url.startsWith('blob:' + local + '/') ||
        url.startsWith('data:image/')
        ? route.continue()
        : route.abort()
    })
  }
  const wait = (ms) => phone.waitForTimeout(ms)
  const sn = async (name, page = phone) => {
    await wait(380)
    await page.screenshot({ path: resolve(results, 'phone-' + name + '.png'), scale: 'css' })
  }
  const api = async (path, method = 'GET', data) => {
    const r = await pc.request.fetch(local + '/api' + path, {
      method,
      data,
      headers: { 'X-Caibao': '1' },
    })
    assert.equal(r.status(), 200, path)
    return r.json()
  }
  const login = { name: 'console-owner', password: 'isolated-mobile-setup' }
  await api('/login', 'POST', { ...login, code })
  await api('/accounts', 'POST', { qq: '12345678', token: 'UI-integration-token', label: '售前咨询' })
  for (let i = 0; i < 60; i++) {
    if ((await api('/accounts'))[0].online) break
    await wait(120)
  }
  assert.equal((await api('/accounts'))[0].online, true)
  await api('/accounts/1/sync/user', 'POST')
  await api('/accounts/1/sync/group', 'POST')
  await api('/accounts/1/contacts/1', 'PUT', {
    kind: 'user',
    qq: '23456789',
    proof: '测试授权',
    consent: 'allowed',
    policy: { scopes: ['manual', 'job'] },
  })
  await pc.goto(local + '/#/settings')
  await pc.locator('.device summary').click()
  const address = pc.locator('.device input')
  await address.fill('https://example.org/?token=private')
  assert.equal(await pc.locator('.qr').count(), 0)
  await address.fill('https://ops.example.org')
  await pc.locator('.qr svg').waitFor()
  await sn('access', pc)
  const manifest = await pc.request.get(local + '/manifest.webmanifest')
  assert.equal(manifest.status(), 200)
  assert.match(manifest.headers()['content-type'], /manifest\+json/)
  assert.equal((await manifest.json()).display, 'standalone')
  for (const image of (await manifest.json()).icons) {
    const r = await pc.request.get(local + image.src)
    assert.equal(r.status(), 200)
    assert.match(r.headers()['content-type'], /image\/png/)
  }
  await pc.waitForFunction(async () => Boolean((await navigator.serviceWorker.ready).active))
  await pc.reload()
  await pc.waitForFunction(() => !!navigator.serviceWorker.controller)
  assert.deepEqual(await pc.evaluate(() => caches.keys()), [])
  await pc.locator('.sidebar .nav-link').filter({ hasText: '实时消息' }).click()
  await pc.locator('.feed-info').waitFor()
  console.log('Chromium 桌面控制台、安装清单、图标、网址二维码、Service Worker 检查通过')
  await phone.goto(local)
  await phone.locator('#user').waitFor()
  await sn('login')
  assert.equal(
    await phone.locator('link[rel="apple-touch-icon"]').getAttribute('href'),
    '/icons/app-180.png',
  )
  assert.ok(
    parseFloat(await phone.locator('#user').evaluate((el) => getComputedStyle(el).fontSize)) >= 16,
  )
  await phone.fill('#user', login.name)
  await phone.fill('#password', login.password)
  await phone.locator('.enter').tap()
  await phone.locator('.dash').waitFor()
  await sn('home')
  const links = phone.locator('.mobile-tabs a')
  assert.equal(await links.count(), 5)
  const tab = async (text) => links.filter({ hasText: text }).tap()
  const btn = (name, ctx = phone) => ctx.getByRole('button', { name, exact: true }).first()
  const drawer = phone.locator('.el-drawer:visible').last()
  const dialog = phone.locator('.el-dialog:visible').last()
  await tab('群组')
  await btn('成员').tap()
  await btn('添加好友', drawer).tap()
  await sn('member')
  await dialog.locator('textarea').fill('希望沟通同群事项')
  await btn('已在 QQ 提交', dialog).tap()
  await btn('等待对方通过', drawer).waitFor()
  await wait(420)
  await btn('添加记录', drawer).tap()
  await btn('同步核验', drawer).tap()
  await drawer.locator('.text-link').filter({ hasText: '已处理' }).tap()
  await btn('登记私聊许可', drawer).tap()
  await btn('确认', phone.locator('.el-message-box')).tap()
  await phone.getByText('好友 34567890', { exact: true }).waitFor()
  await tab('好友')
  await btn('发起群发').tap()
  await dialog.getByText('可群发 1 个，已排除 1 个').waitFor()
  await btn('选择全部匹配', dialog).tap()
  await sn('group-send')
  const confirmBulk = await btn('确认选择（1）', dialog).boundingBox()
  assert.ok(confirmBulk && confirmBulk.y + confirmBulk.height <= phone.viewportSize().height)
  await btn('确认选择（1）', dialog).tap()
  await wait(400)
  await drawer.getByPlaceholder('输入便于识别的名称').fill('手机通知')
  await drawer.locator('textarea').first().fill('移动端回执测试')
  // A high-entropy test pattern exercises local conversion without reading any device photos.
  const originalBytes = await drawer
    .locator('input[type=file]')
    .first()
    .evaluate(async (el) => {
      const canvas = document.createElement('canvas')
      canvas.width = 2048
      canvas.height = 512
      const ctx = canvas.getContext('2d')
      const pixels = ctx.createImageData(canvas.width, canvas.height)
      for (let i = 0; i < pixels.data.length; i += 65536)
        crypto.getRandomValues(pixels.data.subarray(i, i + 65536))
      for (let i = 3; i < pixels.data.length; i += 4) pixels.data[i] = 255
      ctx.putImageData(pixels, 0, 0)
      const png = await new Promise((done) => canvas.toBlob(done, 'image/png'))
      const input = new DataTransfer()
      input.items.add(new File([png], 'test.png', { type: 'image/png' }))
      el.files = input.files
      el.dispatchEvent(new Event('change', { bubbles: true }))
      return png.size
    })
  assert.ok(originalBytes > 2 * 1024 * 1024)
  await phone.locator('.el-message-box').getByText('转换照片', { exact: true }).waitFor()
  await drawer
    .locator('input[type=file]')
    .first()
    .evaluate((e) => e.parentElement.scrollIntoView({ block: 'center' }))
  await wait(330)
  await btn('确认', phone.locator('.el-message-box')).tap()
  const photo = drawer.getByAltText('待发送图片')
  const imageError = phone.locator('.el-message--warning')
  await photo.or(imageError).first().waitFor()
  if (await imageError.count()) throw Error('Photo: ' + (await imageError.first().innerText()))
  assert.ok(
    await photo.evaluate(async (img) => {
      await img.decode()
      return (
        img.naturalWidth === 1920 &&
        img.naturalHeight === 480 &&
        img.src.startsWith('data:image/jpeg;base64,') &&
        atob(img.src.split(',')[1]).length <= 2097152
      )
    }),
  )
  console.log('iPhone 本机大图转 JPEG 与发送前预览通过')
  await btn('保存并执行', drawer).tap()
  await btn('确认', phone.locator('.el-message-box')).tap()
  await phone.locator('.narrow-row').getByText('已完成', { exact: true }).waitFor()
  const delivered = pc.locator('.room article.out').filter({ hasText: '移动端回执测试' })
  await delivered.locator('.attachment').waitFor()
  await delivered.getByText('发送成功', { exact: true }).waitFor()
  await pc.locator('.thread').filter({ hasText: '[图片] 移动端回执测试' }).waitFor()
  await pc.getByRole('button', { name: '全部消息', exact: true }).click()
  await pc.getByText('[图片] 移动端回执测试', { exact: true }).waitFor()
  await sn('jobs')
  console.log(
    'WebKit',
    mobile.version(),
    'iPhone 触控登录、群好友、同步、私聊许可、群发与双端实时同步通过',
  )
  await phone.getByRole('button', { name: '菜单', exact: true }).tap()
  await phone.locator('.sidebar .nav-link').filter({ hasText: '自动化工作流' }).tap()
  await btn('新建工作流').tap()
  await phone.locator('.palette button').filter({ hasText: '人工审批' }).tap()
  await sn('flow')
  await btn('退出编辑').tap()
  for (const [width, height] of [
    [375, 667],
    [430, 932],
    [844, 390],
  ]) {
    await phone.setViewportSize({ width, height })
    for (const path of ['/', '/groups', '/tasks', '/settings', '/messages']) {
      await phone.goto(local + '/#' + path)
      await phone.waitForTimeout(320)
      const overflow = await phone.evaluate(() => document.documentElement.scrollWidth - innerWidth)
      if (overflow > 2) errors.push(path + ' overflow at ' + width + ': ' + overflow)
    }
  }
  await phone.setViewportSize({ width: 390, height: 844 })
  await phone.goto(local + '/#/settings')
  await phone.locator('.session-line').first().waitFor()
  await phone.getByRole('button', { name: '立即备份' }).waitFor()
  await phone.waitForLoadState('networkidle')
  // A real session reply can arrive after iOS has already announced a lost connection.
  await phone.route(
    '**/api/session',
    async (route) => {
      const response = await route.fetch()
      await phone.evaluate(() => window.dispatchEvent(new Event('offline')))
      await route.fulfill({ response })
    },
    { times: 1 },
  )
  await Promise.all([
    phone.waitForResponse((r) => r.url().endsWith('/api/session') && r.status() === 200),
    phone.evaluate(() => window.dispatchEvent(new Event('online'))),
  ])
  await wait(350)
  assert.ok(
    await phone.locator('.offline-banner').isVisible(),
    'Stale replies must not clear offline status',
  )
  await phone.context().setOffline(true)
  await phone.evaluate(() => window.dispatchEvent(new Event('offline')))
  await phone.locator('.offline-banner').waitFor()
  await wait(300)
  assert.ok(await phone.locator('.offline-banner').isVisible())
  let reconnects = 0
  const onReconnect = (socket) => {
    if (socket.url().endsWith('/api/live')) reconnects++
  }
  phone.on('websocket', onReconnect)
  await phone.context().setOffline(false)
  await phone.evaluate(() => {
    window.dispatchEvent(new Event('online'))
    window.dispatchEvent(new Event('online'))
  })
  await phone.locator('.offline-banner').waitFor({ state: 'hidden' })
  await phone.locator('.service').getByText('实时服务已连接').waitFor({ state: 'attached' })
  phone.off('websocket', onReconnect)
  assert.ok(reconnects <= 1, 'Duplicate online events must not start parallel WebSocket handshakes')
  assert.equal((await api('/messages')).total, 1)
  await pc.context().setOffline(true)
  await pc.reload()
  await pc.getByText('暂时无法连接财宝').waitFor()
  await pc.context().setOffline(false)
  await pc.getByRole('link', { name: '重新连接' }).click()
  await pc.locator('.dash').waitFor()
  assert.deepEqual(await pc.evaluate(() => caches.keys()), [])
  assert.equal((await api('/messages')).total, 1)
  await pc.locator('.sidebar .nav-link').filter({ hasText: '系统设置' }).click()
  const phoneSession = pc.locator('.session-line').filter({ hasText: 'iPhone' })
  await phoneSession.getByRole('button', { name: '退出设备' }).click()
  await pc.locator('.el-message-box').getByRole('button', { name: '确认', exact: true }).click()
  await phone.locator('#user').waitFor()
  await phoneSession.waitFor({ state: 'detached' })
  assert.equal((await api('/sessions')).length, 1)
  assert.equal((await api('/session')).user.name, login.name)
  console.log('电脑端撤销手机登录、手机退回登录页、电脑保持登录通过')
  assert.deepEqual(errors, [])
  console.log('iPhone 横竖屏、工作流、电脑离线提示、恢复联网无重复发送通过')
} catch (e) {
  if (pc) {
    console.error(
      'Desktop',
      pc.url(),
      (
        await pc
          .locator('body')
          .innerText()
          .catch(() => '')
      ).slice(-400),
    )
    await pc.screenshot({ path: resolve(results, 'desktop-failure.png'), scale: 'css' }).catch(() => {})
  }
  if (phone)
    await phone.screenshot({ path: resolve(results, 'phone-failure.png'), scale: 'css' }).catch(() => {})
  console.error(errors)
  throw e
} finally {
  await mobile?.close()
  await desktop?.close()
  await shutdown()
}
