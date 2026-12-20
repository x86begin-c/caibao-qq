import { chromium } from '../web/node_modules/playwright/index.mjs'
import { strict as assert } from 'node:assert'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { ready, results, shutdown } from './test-server.mjs'
let browser, page
const errors = []
try {
  const { port, code } = await ready
  const local = 'http://127.0.0.1:' + port
  const executablePath =
    process.env.CHROMIUM || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined)
  browser = await chromium.launch({ executablePath, headless: true })
  page = await browser.newPage({
    viewport: { width: 1440, height: 960 },
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
  })
  page.setDefaultTimeout(9500)
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (e) => {
    if (['error', 'warning'].includes(e.type()) && !/Failed to load resource/.test(e.text())) {
      console.log(e.type(), e.text().slice(0, 250))
      if (e.type() === 'error' || /undefined|is not|Cannot/.test(e.text()))
        errors.push(e.text().slice(0, 300))
    }
  })
  page.on('response', async (r) => {
    if (r.url().startsWith(local) && r.status() >= 400) {
      errors.push(r.status() + ' ' + r.url())
      console.error(r.status(), r.url(), (await r.text()).slice(0, 200))
    }
  })
  await page.route('**/*', (r) => (r.request().url().startsWith(local) ? r.continue() : r.abort()))
  const snap = async (name) => {
    await page.waitForTimeout(350)
    await page.screenshot({ path: resolve(results, name + '.png'), fullPage: true })
  }
  const button = (name, ctx = page) => ctx.getByRole('button', { name, exact: true }).first()
  const click = async (name, ctx = page) => button(name, ctx).click()
  const text = (value, ctx = page) => ctx.getByText(value, { exact: true }).first()
  const field = (label, ctx = page) =>
    ctx
      .locator('.el-form-item')
      .filter({ has: page.locator('label').filter({ hasText: label }) })
      .first()
  const nav = async (label) => {
    await page.locator('.sidebar nav a').filter({ hasText: label }).click()
    await page.locator('.heading h1').filter({ hasText: label }).waitFor()
  }
  const wait = (ms) => page.waitForTimeout(ms)
  const select = async (locator, option) => {
    await locator.locator('.el-select').first().click()
    await page.locator('.el-select-dropdown__item:visible').filter({ hasText: option }).first().click()
  }
  const pending = (path, method = 'POST') =>
    page.waitForResponse(
      (r) => r.url().endsWith('/api' + path) && r.request().method() === method && r.status() === 200,
    )
  const submit = async (name, path, method = 'POST', ctx = page) =>
    Promise.all([pending(path, method), click(name, ctx)])
  const d = page.locator('.el-drawer:visible').last()
  const dialog = page.locator('.el-dialog:visible').last()
  await page.goto(local)
  await page.locator('#code').waitFor()
  await snap('setup')
  await page.fill('#code', code)
  await page.fill('#user', 'admin')
  await page.fill('#password', 'browser-test-local')
  await page.locator('.enter').click()
  await page.locator('.dash').waitFor()
  await snap('dashboard')
  console.log('登录与运营概览')
  await click('扫码登录 QQ')
  await click('高级 · 手动配置', dialog)
  await d.getByPlaceholder('填写要登录的 QQ 号码').fill('12345678')
  await d.getByPlaceholder('用于区分不同团队或用途').fill('售前咨询')
  await d.getByPlaceholder('至少 16 位，需与协议端相同').fill('UI-integration-token')
  await submit('保存并获取地址', '/accounts')
  await text('在线', dialog).waitFor()
  await snap('connected')
  await page.keyboard.press('Escape')
  await wait(380)
  await nav('好友管理')
  await submit('同步好友', '/accounts/1/sync/user')
  await click('编辑')
  await d.getByRole('tab', { name: '联系授权' }).click()
  await select(field('联系状态', d), '已授权')
  await text('群发通知（立即 / 定时）', d).click()
  await d.locator('textarea').first().fill('浏览器集成测试使用的隔离授权')
  await submit('保存', '/accounts/1/contacts/1', 'PUT', d)
  await wait(460)
  await text('可群发', page.locator('.el-table')).waitFor()
  await snap('friends')
  console.log('账号握手、好友同步和联系授权')
  await nav('群组管理')
  await submit('同步群组', '/accounts/1/sync/group')
  await click('成员')
  await text('23456789', d).waitFor()
  await page.keyboard.press('Escape')
  await wait(400)
  await nav('消息模板')
  await click('新增消息模板')
  await field('模板名称', d).locator('input').fill('服务提醒')
  await d.locator('textarea').fill('已收到咨询，感谢您的联系。')
  await submit('保存', '/templates', 'POST', d)
  await wait(400)
  await click('创建任务')
  await field('任务名称', d).locator('input').waitFor()
  await d.locator('.pick .el-select').nth(1).click()
  await page.locator('.el-select-dropdown__item:visible').filter({ hasText: '23456789' }).first().click()
  await click('添加', d)
  await snap('task')
  await click('保存并执行', d)
  await submit('确认', '/jobs')
  await text('已完成', page.locator('.el-table')).waitFor()
  await click('记录', page.locator('.el-table'))
  await text('成功', d).waitFor()
  await page.keyboard.press('Escape')
  await wait(400)
  await nav('实时消息')
  await text('发送成功').waitFor()
  await snap('messages')
  console.log('群成员、模板、定时发送和回执')
  await nav('自动化工作流')
  await click('新建工作流')
  await page
    .locator('.flow-editor')
    .getByPlaceholder('工作流名称', { exact: true })
    .fill('人工审核后提醒')
  await page.locator('.palette button').filter({ hasText: '人工审批' }).click()
  await page.locator('.inspector textarea').first().fill('请先审核')
  await page.locator('.palette button').filter({ hasText: '通知管理员' }).click()
  await page.locator('.inspector textarea').first().fill('已审核')
  await snap('flow')
  await submit('保存工作流', '/jobs')
  await text('人工审核后提醒', page.locator('.el-table')).waitFor()
  await click('更多操作')
  const download = page.waitForEvent('download')
  await text('导出 JSON').click()
  const saved = await download
  const input = page.locator('input[type=file]').first()
  await input.setInputFiles(await saved.path())
  await page.locator('.flow-editor').waitFor()
  assert.equal(await page.locator('.flow-node').count(), 3)
  await click('退出编辑')
  console.log('节点连接、发布与导入导出')
  await nav('AI 智能客服')
  await field('模型名称').locator('input').fill('test-model')
  await submit('保存配置', '/accounts/1/ai', 'PUT')
  await nav('客户管理')
  await click('跟进')
  await dialog.locator('textarea').fill('需要回访')
  await submit('创建待办', '/accounts/1/tickets')
  await wait(380)
  await click('查看跟进待办')
  await text('需要回访', d).waitFor()
  await click('登记完成', d)
  await dialog.locator('textarea').fill('已完成回访')
  await submit('确认处理', '/tickets/1')
  await wait(440)
  await page.keyboard.press('Escape')
  await wait(350)
  await nav('知识库')
  await click('新增知识条目')
  await field('标题', d).locator('input').fill('售后政策')
  await d.locator('textarea').fill('售后请先提交订单信息。')
  await submit('保存', '/knowledge', 'POST', d)
  await wait(450)
  await click('检索测试')
  await dialog.locator('input').fill('售后政策')
  await click('检索', dialog)
  await dialog.getByText('售后请先提交订单信息。', { exact: false }).first().waitFor()
  await page.keyboard.press('Escape')
  await wait(440)
  await nav('网站接口')
  await submit('保存配置', '/accounts/1/site', 'PUT')
  await nav('数据统计')
  await snap('statistics')
  await nav('系统日志')
  await snap('logs')
  await nav('系统设置')
  await submit('立即备份', '/backups')
  await page.locator('.el-table__body').getByText('.db', { exact: false }).first().waitFor()
  console.log('AI 配置、客户跟进、知识检索、网站适配器、数据、日志和备份')
  await nav('群组管理')
  await click('成员')
  await text('34567890', d).waitFor()
  await click('添加好友', d)
  await dialog.locator('textarea').fill('同群咨询，愿意私聊请通过申请')
  await snap('add-friend')
  await submit('已在 QQ 提交', '/tickets/2/submitted', 'POST', dialog)
  await wait(440)
  await click('添加记录', d)
  await text('添加群好友', d).or(d.getByText('已在 QQ 提交，等待对方通过')).first().waitFor()
  await submit('同步核验', '/accounts/1/sync/user', 'POST', d)
  await d.locator('.text-link').filter({ hasText: '已处理' }).click()
  await click('登记私聊许可', d)
  await submit('确认', '/tickets/2/manual-consent')
  await text('好友 34567890').waitFor()
  await nav('好友管理')
  await click('发起群发')
  await dialog.getByText('可群发 1 个，已排除 1 个').waitFor()
  await click('选择全部匹配', dialog)
  await snap('audience')
  await click('确认选择（1）', dialog)
  await wait(420)
  await text('好友 23456789', d).waitFor()
  await click('取消', d)
  await wait(440)
  console.log('群成员申请、同步确认、人工私聊、群发范围检查')
  const pages = [
    ...(await page.locator('.sidebar nav a').evaluateAll((a) => a.map((x) => x.getAttribute('href')))),
  ]
  assert.equal(pages.length, 16)
  assert.ok(pages.includes('#/requests'))
  await nav('运营概览')
  await page.locator('.plot > svg').waitFor()
  await page.locator('.el-message:visible').first().waitFor({ state: 'hidden' })
  const captureOverview = async (name) => {
    await page.mouse.move(1, 1)
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({
      path: resolve(results, name + '.png'),
      animations: 'disabled',
      scale: 'css',
    })
  }
  await captureOverview('overview-desktop')
  await page.getByTitle('切换外观').click()
  await captureOverview('overview-night')
  await snap('dark')
  await page.getByTitle('切换外观').click()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('.mobile-tabs').waitFor()
  await captureOverview('overview-mobile')
  for (const href of pages) {
    await page.goto(local + '/' + href)
    await wait(290)
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    if (overflow > 2) errors.push('Mobile overflow ' + href + ': ' + overflow)
    if (!(await page.locator('main.page h1').count())) errors.push('Missing title: ' + href)
    if (['#/', '#/accounts', '#/friends', '#/workflows', '#/site', '#/settings'].includes(href))
      await snap('mobile-' + (href.slice(2) || 'home'))
  }
  await click('个人菜单')
  await text('退出登录').click()
  await page.locator('#user').waitFor()
  await page.fill('#user', 'admin')
  await page.fill('#password', 'browser-test-local')
  await page.locator('.enter').click()
  await page.locator('.workspace').waitFor()
  assert.deepEqual(errors, [])
  console.log('16 个页面、明暗主题、移动端布局、退出与重新登录通过')
} catch (e) {
  if (page) {
    console.error('Browser: ', page.url(), errors)
    await page.screenshot({ path: resolve(results, 'failure.png'), fullPage: true }).catch(() => {})
  }
  throw e
} finally {
  await browser?.close()
  await shutdown()
}
