// Verify account classification and pending applications with local synthetic groups.
import { strict as assert } from 'node:assert'
import { resolve } from 'node:path'
import { chromium, webkit, devices } from '../web/node_modules/playwright/index.mjs'
process.env.UI_TEST_GROUP_IMPORT = '1'
const { ready, results, shutdown } = await import('./test-server.mjs')

async function test(mobile, origin, code) {
  const size = mobile ? 'mobile' : 'desktop'
  const browser = await (mobile ? webkit : chromium).launch({ headless: true })
  const page = await browser.newPage({
    ...(mobile ? devices['iPhone 13'] : { viewport: { width: 1440, height: 960 } }),
    locale: 'zh-CN',
    serviceWorkers: 'block',
    reducedMotion: 'reduce',
  })
  let phase = 'start'
  const errors = []
  const api = async (path, data) => {
    const response = await page.request.fetch(origin + '/api' + path, {
      method: data ? 'POST' : 'GET',
      data,
      headers: { 'X-Caibao': '1' },
    })
    assert.equal(response.status(), 200, path)
    return response.json()
  }
  const shot = async (name) => {
    await page.screenshot({
      path: resolve(results, 'import-' + size + '-' + name + '.png'),
      animations: 'disabled',
      scale: 'css',
    })
    assert.ok(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      name + ' overflow',
    )
  }
  const button = (name, scope = page) => scope.getByRole('button', { name, exact: true })
  const dialog = page.locator('.el-dialog:visible').last()
  page.on('pageerror', (e) => errors.push([phase, page.url().split('#')[1], e.message]))
  page.setDefaultTimeout(12000)
  await page.route('**/*', (route) =>
    route
      .request()
      .url()
      .startsWith(origin + '/')
      ? route.continue()
      : route.abort(),
  )
  try {
    const login = { name: 'admin', password: 'local-transfer-tests' }
    await api('/login', mobile ? login : { ...login, code })
    if (!mobile) {
      await api('/accounts', { qq: '12345678', label: '来源一', token: 'UI-integration-token' })
      for (let i = 0; i < 60 && !(await api('/accounts'))[0].online; i++) await page.waitForTimeout(100)
      await api('/accounts/1/sync/group', {})
    }
    const ids = []
    for (let i = 0; i < 2; i++) {
      const a = await api('/accounts', {
        qq: String((mobile ? 88990000 : 77990000) + i),
        label: size + '收件' + i,
        token: 'local-integration-' + size + i,
      })
      ids.push(a.id)
    }
    await page.goto(origin + '/#/accounts')
    await button('账号分类').click()
    await dialog.getByPlaceholder('搜索账号、名称或分类').fill(size)
    await dialog.getByText('全选筛选结果', { exact: true }).click()
    await dialog.getByPlaceholder('填写新分类，留空移回未分类').fill(size + '分店')
    await button('保存分类 · 2', dialog).click()
    await page
      .locator('.category-name')
      .filter({ hasText: size + '分店' })
      .first()
      .waitFor()
    await dialog.waitFor({ state: 'hidden' })
    await shot('category')
    phase = 'source selection'
    assert.equal((await api('/accounts')).filter((a) => a.category === size + '分店').length, 2)
    await button('跨账号导入群聊').click()
    await dialog
      .locator('.el-select')
      .filter({ has: page.getByLabel('目标分类') })
      .click()
    await page
      .locator('.el-select-dropdown__item:visible')
      .filter({ hasText: size + '分店' })
      .first()
      .click()
    phase = 'multiple selection'
    await button('加入目标', dialog).click()
    await dialog.getByPlaceholder('可留空，支持 {群号}').fill('希望加入 {群号}')
    await button('预览群聊', dialog).click()
    phase = 'preview'
    await dialog.getByText('跨页全选可导入项（35）').click()
    await dialog.getByText('已选 35 个群 · 共 70 条').waitFor()
    await dialog.getByPlaceholder('群名、群号或标签').fill('模拟群 32')
    assert.equal(await dialog.locator('.transfer-list article').count(), 1)
    assert.ok(await button('登记待提交', dialog).isDisabled())
    await dialog.getByPlaceholder('群名、群号或标签').fill('')
    phase = 'preview'
    await dialog.getByText('跨页全选可导入项（35）').click()
    await dialog.getByText('已选 35 个群 · 共 70 条').waitFor()
    await shot('preview')
    phase = 'register'
    await button('登记待提交', dialog).click()
    await button('确认', page.locator('.el-message-box')).click()
    await button('查看申请', dialog).first().waitFor()
    for (const id of ids) {
      const pending = await api('/accounts/' + id + '/requests?section=groups&status=pending&size=100')
      assert.equal(pending.total, 35)
      assert.ok(pending.items.every((t) => t.subtype === 'prepared' && t.body === '希望加入 ' + t.group))
    }
    phase = 'requests'
    await button('查看申请', dialog).first().click()
    await button('从其他账号导入群聊').click()
    await button('预览群聊', dialog).click()
    await dialog.getByText('来源 35 个群 · 0 个可导入').waitFor()
    assert.ok(await button('登记待提交', dialog).isDisabled())
    await button('关闭', dialog).click()
    phase = 'wx'
    const from = await api('/wechat', { name: size + '来源' })
    const to = await api('/wechat', { name: size + '目标' })
    await api('/wechat/' + from.id + '/contacts', { kind: 'group', names: ['班级甲', '班级乙'] })
    await api('/wechat/' + to.id + '/contacts', { kind: 'group', names: ['班级甲'] })
    await page.goto(origin + '/#/wechat')
    await button('跨账号导入群聊').click()
    const pick = async (label, value) => {
      await dialog
        .locator('.el-select')
        .filter({ has: page.getByLabel(label, { exact: true }) })
        .click()
      await page.locator('.el-select-dropdown__item:visible').filter({ hasText: value }).first().click()
      await dialog.locator('.note').first().click()
    }
    phase = 'wx multiple'
    await pick('来源账号', size + '来源')
    await button('目标账号', dialog).click()
    await dialog
      .locator('.multi-options label')
      .filter({ hasText: size + '目标' })
      .click()
    await button('收起', dialog).click()
    await button('预览群聊', dialog).click()
    await dialog.getByText('跨页全选可导入项（1）').click()
    phase = 'wx checklist'
    await button('保存加群清单', dialog).click()
    await button('确认', page.locator('.el-message-box')).click()
    await button('查看清单', dialog).click()
    await page
      .getByText(/手工加群清单 · 1 项/)
      .first()
      .click()
    await dialog.getByText(/班级乙/).waitFor()
    assert.equal(await button('开始任务', dialog).count(), 0)
    assert.deepEqual(errors, [])
    console.log(
      size,
      'account categories, filtered import, QQ duplicates and WeChat manual checklist passed',
    )
  } catch (e) {
    await page
      .screenshot({ path: resolve(results, 'import-' + size + '-failure.png'), scale: 'css' })
      .catch(() => {})
    console.error(size, errors.slice(-3))
    throw e
  } finally {
    await browser.close()
  }
}
try {
  const { port, code } = await ready
  for (const mobile of [false, true]) await test(mobile, 'http://127.0.0.1:' + port, code)
} finally {
  await shutdown()
}
