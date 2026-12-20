// Regression checks for visual preferences, shortcuts and small screens, all in a fresh test database.
import { chromium } from '../web/node_modules/playwright/index.mjs'
import { strict as assert } from 'node:assert'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { ready, results, shutdown } from './test-server.mjs'

let browser, page
try {
  const { port, code } = await ready
  const local = 'http://127.0.0.1:' + port
  browser = await chromium.launch({
    executablePath:
      process.env.CHROMIUM || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
    headless: true,
  })
  page = await browser.newPage({
    viewport: { width: 1440, height: 940 },
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
    reducedMotion: 'reduce',
  })
  page.setDefaultTimeout(12000)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('response', (r) => {
    if (r.url().startsWith(local + '/') && r.status() >= 400) errors.push(r.status() + ' ' + r.url())
  })
  await page.route('**/*', (r) =>
    r
      .request()
      .url()
      .startsWith(local + '/')
      ? r.continue()
      : r.abort(),
  )
  const api = async (path, data) => {
    const r = await page.request.fetch(local + '/api' + path, {
      method: data ? 'POST' : 'GET',
      data,
      headers: { 'X-Caibao': '1' },
    })
    assert.equal(r.status(), 200, path)
    return r.json()
  }
  const snap = async (name) => {
    await page.mouse.move(1, 1)
    await page.waitForTimeout(240)
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({ path: resolve(results, 'theme-' + name + '.png'), animations: 'disabled' })
  }
  const go = async (path) => {
    await page.goto(local + '/#' + path)
    await page.waitForFunction((target) => {
      const heading = document.querySelector('main.page h1')?.textContent
      return location.hash === '#' + target && heading?.includes(document.title.split(' · ')[0])
    }, path)
    assert.ok((await page.title()).includes('财宝 QQ 运营中心'))
  }
  const button = (name, context = page) => context.getByRole('button', { name, exact: true })
  const theme = () => page.getByTitle('切换外观').click()
  const layout = async (width, height) => {
    await page.setViewportSize({ width, height })
    // On narrow screens the desktop column must disappear on the first frame, even
    // when reduced motion is requested and the page was just 1920 pixels wide.
    if (width <= 980) {
      const offset = await page.evaluate(() => {
        const workspace = document.querySelector('.workspace')
        return workspace ? workspace.getBoundingClientRect().left : 0
      })
      assert.equal(offset, 0, page.url() + ' @' + width + ' 仍预留桌面侧栏')
    }
    // Inspect the rest of the controls after the media query and Vue's next paint.
    await page.evaluate(async () => {
      await document.fonts.ready
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
    })
    const problems = await page.evaluate(() => {
      const defects = []
      if (document.documentElement.scrollWidth > innerWidth + 1) defects.push('水平溢出')
      const title = document.querySelector('.topbar .breadcrumb b')
      const controls = document.querySelector('.top-actions')
      if (
        title &&
        controls &&
        innerWidth > 720 &&
        title.getBoundingClientRect().left + title.scrollWidth > controls.getBoundingClientRect().left
      )
        defects.push('顶部操作遮挡标题')
      for (const item of document.querySelectorAll(
        '.topbar button,.sky button,.heading .el-button,.kpi,.mobile-tabs a',
      )) {
        const bounds = item.getBoundingClientRect()
        if (bounds.width && (bounds.right > innerWidth + 1 || bounds.left < -1 || bounds.width < 26))
          defects.push(item.innerText || item.getAttribute('aria-label'))
      }
      return defects
    })
    assert.deepEqual(problems, [], page.url() + ' @' + width + ' ' + problems.join(','))
  }
  await page.goto(local)
  await page.locator('#code').waitFor()
  assert.equal(
    (await (await page.request.get(local + '/manifest.webmanifest')).json()).short_name,
    '财宝',
  )
  await snap('setup')
  await theme()
  await snap('setup-dark')
  await theme()
  await layout(390, 844)
  await snap('setup-phone')
  await layout(1440, 940)
  await api('/login', { name: 'console-administrator', password: 'test-dashboard-login', code })
  await page.reload()
  await page.locator('.dash').waitFor()
  assert.deepEqual(await page.locator('.kpi strong').allTextContents(), ['0', '0', '0', '0'])
  await page.locator('.no-series').waitFor()
  await snap('overview-empty')
  await button('折叠菜单').click()
  await page.locator('.shell.slim').waitFor()
  await page.reload()
  await button('展开菜单').click()
  await page.keyboard.press('Control+k')
  const query = page.getByRole('combobox', { name: '搜索功能或页面' })
  await query.waitFor()
  await page.waitForFunction(
    () => document.activeElement?.getAttribute('aria-label') === '搜索功能或页面',
  )
  await query.fill('群发')
  assert.ok((await page.getByRole('option').count()) >= 2)
  await query.press('ArrowDown')
  assert.equal(await query.getAttribute('aria-activedescendant'), 'page-1')
  await query.fill('添加群好友')
  await page.getByRole('option').filter({ hasText: '群组管理' }).waitFor()
  await query.fill('配色')
  await page.getByRole('option').filter({ hasText: '系统设置' }).waitFor()
  await query.fill('备份')
  await query.press('Enter')
  await page.waitForURL('**/#/settings')
  const tones = { tide: '深海青', bay: '海湾蓝', iris: '暮紫', pine: '松绿' }
  const colors = new Set()
  const loginColors = new Set()
  for (const [tone, label] of Object.entries(tones)) {
    await go('/settings')
    await button(label).click()
    await page.reload()
    await page.locator('html[data-tone="' + tone + '"] .swatches').waitFor()
    assert.equal(await button(label).getAttribute('aria-pressed'), 'true')
    await go('/')
    await page.locator('.dash').waitFor()
    colors.add(
      await page
        .locator('.sky .el-button--primary')
        .evaluate((el) => getComputedStyle(el).backgroundColor),
    )
    loginColors.add(
      await page
        .locator('.sky .seascape')
        .evaluate((el) => getComputedStyle(el).getPropertyValue('--sky')),
    )
    await snap(tone)
    await theme()
    await page.reload()
    await page.locator('html.dark .dash').waitFor()
    await snap(tone + '-dark')
    await theme()
  }
  assert.equal(colors.size, Object.keys(tones).length)
  assert.equal(loginColors.size, Object.keys(tones).length)
  console.log('品牌、首次登录、快捷搜索、折叠菜单、四种配色与明暗偏好持久化通过')
  await go('/settings')
  await button('海湾蓝').click()
  await go('/')
  await page.locator('.graph .legend button').first().click()
  assert.equal(await page.locator('.graph .legend button').first().getAttribute('aria-pressed'), 'false')
  await page.locator('.plot').focus()
  await page.keyboard.press('Home')
  assert.equal(await page.locator('.plot').getAttribute('aria-valuenow'), '0')
  await page.keyboard.press('ArrowRight')
  assert.equal(await page.locator('.plot').getAttribute('aria-valuenow'), '1')
  await page.keyboard.press('Escape')
  await page.locator('.tip').waitFor({ state: 'hidden' })
  await page.locator('.el-segmented').getByText('客户', { exact: true }).click()
  await page.getByText('客户转化趋势', { exact: true }).waitFor()
  await page.locator('.days-picker').click()
  await page.locator('.el-select-dropdown__item:visible').filter({ hasText: '近 30 天' }).click()
  await page.locator('.plot[aria-valuemax="29"]').waitFor()
  await go('/groups')
  await button('扫码登录个人 QQ').click()
  await page.locator('.qq-login:visible').waitFor()
  await page.keyboard.press('Control+k')
  assert.equal(await query.count(), 0)
  await button('取消').click()
  await page.locator('.qq-login:visible').waitFor({ state: 'hidden' })
  await api('/accounts', {
    qq: '12345678',
    token: 'UI-integration-token',
    label: '运营中心长账号别名布局检查',
  })
  for (let i = 0; i < 60; i++) {
    if ((await api('/accounts'))[0].online) break
    await page.waitForTimeout(120)
  }
  await api('/accounts/1/sync/user', {})
  await api('/accounts/1/sync/group', {})
  await go('/')
  await page.reload()
  await page.locator('.dash').waitFor()
  assert.deepEqual(await page.locator('.kpi strong').allTextContents(), ['1', '1', '1', '0'])
  await snap('home')
  await theme()
  await snap('home-night')
  await theme()
  await button('发起群发').click()
  const audience = page.locator('.audience:visible')
  await audience.waitFor()
  await button('返回', audience).click()
  await button('取消', page.locator('.el-drawer:visible')).click()
  await go('/')
  await button('添加群好友').click()
  await page.getByText('群成员 · 添加群好友', { exact: true }).waitFor()
  await page.keyboard.press('Escape')
  await page.locator('.el-drawer:visible').waitFor({ state: 'hidden' })
  await button('筛选').click()
  await page.locator('.filters .el-select').first().click()
  await page.locator('.el-select-dropdown__item:visible').filter({ hasText: '已退订' }).first().click()
  await page.getByText('没有匹配的群组', { exact: true }).waitFor()
  await button('清除筛选').click()
  await page.getByText('测试群', { exact: true }).first().waitFor()
  assert.equal((await api('/messages')).total, 0)
  console.log('图表键盘及日期筛选、首页直达群发及群好友、名单筛选与重置通过')
  await go('/workflows')
  for (const width of [981, 1091, 1151, 1161, 1211, 1280, 1366]) await layout(width, 900)
  for (const [width, height] of [
    [320, 640],
    [375, 667],
    [390, 844],
    [430, 932],
    [768, 1024],
    [1024, 768],
    [1280, 720],
    [1920, 1080],
  ]) {
    for (const path of ['/', '/groups', '/crm', '/settings', '/stats']) {
      await go(path)
      await layout(width, height)
      if (width === 390 && ['/', '/groups', '/settings'].includes(path))
        await snap('small-' + (path.slice(1) || 'home'))
    }
  }
  await layout(390, 844)
  await go('/tasks')
  await page.getByText('暂无任务', { exact: true }).waitFor()
  assert.equal(await page.locator('main .el-table').count(), 0)
  await go('/crm')
  const exportLink = page.locator('a[download][href$="/customers.csv"]')
  await exportLink.waitFor()
  const [file] = await Promise.all([page.waitForEvent('download'), exportLink.click()])
  assert.ok(file.suggestedFilename().endsWith('.csv'))
  assert.equal(await file.failure(), null)
  await go('/settings')
  await page.locator('.member').getByText('当前用户', { exact: true }).waitFor()
  assert.equal(await page.locator('main .el-table').count(), 0)
  await button('菜单').click()
  await page.locator('.mobile .nav-link').first().waitFor()
  await page.keyboard.press('Escape')
  await page.locator('.shell.mobile').waitFor({ state: 'detached' })
  await layout(1440, 940)
  console.log('八种视口、窄屏空列表、CSV 下载、触控菜单和成员权限布局通过')
  const viewer = { name: 'review-only', role: 'viewer', password: 'test-viewer-only' }
  await api('/users', viewer)
  await api('/logout', {})
  await api('/login', { name: viewer.name, password: viewer.password })
  await page.reload()
  await page.locator('.profile').getByText(viewer.name).waitFor()
  await page.locator('.sidebar .nav-link[href="#/"]').click()
  await page.locator('.dash').waitFor()
  assert.equal(await page.locator('.sidebar .nav-link').count(), 14)
  await page.locator('.sidebar .nav-link[href="#/requests"]').waitFor()
  assert.equal(await button('发起群发').count(), 0)
  await button('搜索功能').click()
  await query.fill('模型')
  assert.equal(await page.getByRole('option').count(), 0)
  await page.keyboard.press('Escape')
  assert.deepEqual(errors, [])
  console.log('只读角色和搜索权限检查通过')
} catch (e) {
  await page?.screenshot({ path: resolve(results, 'theme-error.png') }).catch(() => {})
  throw e
} finally {
  await browser?.close()
  await shutdown()
}
