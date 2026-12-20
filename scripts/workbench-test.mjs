// Real application requests to the isolated SQLite and loopback protocol peer.
import { chromium, webkit, devices } from '../web/node_modules/playwright/index.mjs'
import { strict as assert } from 'node:assert'
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { createServer } from 'node:http'

process.env.TRUSTED_OUTBOUND_HOSTS = '127.0.0.1'
process.env.UI_TEST_MESSAGES = '1'
process.env.UI_TEST_REQUESTS = '1'
process.env.UI_TEST_REPORTS = '1'
const { ready, results, shutdown } = await import('./test-server.mjs')
const errors = []
let browser, desktop, mobile, phone, page, model
try {
  const { port, code } = await ready
  const local = 'http://127.0.0.1:' + port
  const check = async (p) => {
    p.setDefaultTimeout(8800)
    p.on('pageerror', (e) => errors.push(e.message))
    p.on('console', (m) => {
      if (
        m.type() === 'error' &&
        !/Failed to load resource|ERR_FAILED|access control checks/.test(m.text())
      )
        errors.push(m.text().slice(0, 180))
    })
    p.on('response', (r) => {
      if (r.url().startsWith(local + '/api') && r.status() >= 400)
        errors.push(r.url() + ' ' + r.status())
    })
    await p.route('**/*', (r) =>
      r
        .request()
        .url()
        .startsWith(local + '/') ||
      r
        .request()
        .url()
        .startsWith('blob:' + local + '/')
        ? r.continue()
        : r.abort(),
    )
  }
  browser = await chromium.launch({
    executablePath:
      process.env.CHROMIUM || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
  })
  desktop = page = await browser.newPage({
    viewport: { width: 1440, height: 1080 },
    timezoneId: 'Asia/Shanghai',
    locale: 'zh-CN',
    reducedMotion: 'reduce',
  })
  await check(page)
  const api = async (path, method = 'GET', data) => {
    const r = await page.request.fetch(local + '/api' + path, {
      method,
      data,
      headers: { 'X-Caibao': '1' },
    })
    assert.equal(r.status(), 200, path + ' ' + (r.status() !== 200 ? await r.text() : ''))
    return r.json()
  }
  const go = async (path) => {
    await page.goto(local + '/#' + path)
    await page.waitForFunction(() =>
      document.querySelector('main.page h1')?.textContent?.includes(document.title.split(' · ')[0]),
    )
  }
  const snap = async (name) => {
    await page.waitForTimeout(280)
    await page.evaluate(() => document.fonts.ready)
    assert.ok(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      name + ' horizontal overflow',
    )
    await page.screenshot({
      path: resolve(results, 'workbench-' + name + '.png'),
      scale: 'css',
      animations: 'disabled',
    })
  }
  const btn = (name, scope = page) => scope.getByRole('button', { name, exact: true })
  const dialog = () => page.locator('.el-dialog:visible').last()
  const confirm = async () => btn('确认', page.locator('.el-message-box:visible')).click()
  const waitFor = async (predicate) => {
    for (let count = 0; count < 70; count++) {
      if (await predicate()) return
      await page.waitForTimeout(125)
    }
    throw Error(String(predicate))
  }
  const user = { name: 'admin', password: 'local-workbench-check' }
  await api('/login', 'POST', { ...user, code })
  await api('/accounts', 'POST', { label: '社群运营', token: 'UI-integration-token', qq: '12345678' })
  await waitFor(async () => (await api('/accounts'))[0].online)
  await api('/accounts/1/sync/user', 'POST')
  await api('/accounts/1/sync/group', 'POST')
  await waitFor(async () => (await api('/accounts/1/unread')).count === 6)
  const stats = await api('/stats')
  await go('/')
  await page.locator('.brief-list .has').first().waitFor()
  assert.equal(
    (await page.locator('.kpi strong').allTextContents()).join(','),
    [stats.online, stats.friends, stats.groups, stats.trend.at(-1).sent].join(','),
  )
  await snap('overview')
  await page.getByTitle('切换外观').click()
  await snap('overview-dark')
  await page.getByTitle('切换外观').click()
  await btn('切换概览统计范围').click()
  await page.locator('.el-dropdown-menu__item:visible').filter({ hasText: '当前账号' }).click()
  await page.locator('.dash').waitFor()
  await page.reload()
  await btn('切换概览统计范围').filter({ hasText: '当前账号' }).waitFor()
  await btn('自定义快捷操作').click()
  await dialog().locator('.arrange-grid button').filter({ hasText: '自动规则' }).click()
  await dialog().locator('.arrange-grid button').filter({ hasText: '工作流' }).click()
  await dialog().getByRole('button', { name: /保存/ }).click()
  await page.reload()
  await btn('工作流', page.locator('.quick')).waitFor()
  await btn('自定义快捷操作').click()
  await btn('恢复默认', dialog()).click()
  await dialog().getByRole('button', { name: /保存/ }).click()
  await btn('自动规则', page.locator('.quick')).waitFor()
  console.log('概览按账号切换、角色快捷入口保存与恢复、真实统计图检查通过')
  const history = () => page.locator('.history-panel:visible')
  await btn('查看原因').click()
  await history().getByText('发送超出限额').waitFor()
  assert.equal(await history().locator('.record').count(), stats.failed)
  await snap('drilldown')
  await btn('定位任务', history()).click()
  await page.locator('.job-focus').waitFor()
  await page
    .locator('.el-table__body .el-table__row')
    .filter({ hasText: '周末活动报名提醒' })
    .first()
    .waitFor()
  assert.equal(await page.locator('.el-table__body .el-table__row').count(), 1)
  await btn('查看全部任务').click()
  await btn('账号执行记录').click()
  await history().locator('.record').first().waitFor()
  assert.equal(await history().getByText('入群欢迎', { exact: true }).count(), 0)
  await page.keyboard.press('Escape')
  await history().waitFor({ state: 'hidden' })
  await go('/stats')
  await page.locator('.indicator').first().waitFor()
  await snap('report')
  const [download] = await Promise.all([page.waitForEvent('download'), btn('导出报表').click()])
  const csv = readFileSync(await download.path(), 'utf8')
  assert.ok(csv.startsWith('\ufeff周期,日期（北京时间）'))
  assert.equal(csv.trimEnd().split('\r\n').length, 15)
  assert.ok(!csv.includes('23456789') && !csv.includes('林小夏'))
  const sent = csv
    .trimEnd()
    .split('\r\n')
    .slice(1, 8)
    .map((line) => Number(line.split(',')[2]))
  assert.deepEqual(
    sent,
    stats.trend.map((day) => day.sent),
  )
  await btn('统计日期范围').click()
  await page.locator('.el-dropdown-menu__item:visible').filter({ hasText: '自选日期' }).click()
  const inputs = dialog().locator('input[type=date]')
  await inputs.nth(0).fill('2024-01-01')
  await inputs.nth(1).fill('2024-05-01')
  assert.ok(await btn('应用日期', dialog()).isDisabled())
  await inputs.nth(0).fill('2024-02-29')
  await inputs.nth(1).fill('2024-03-01')
  await btn('应用日期', dialog()).click()
  await page.locator('tbody').getByText('2024-02-29', { exact: true }).waitFor()
  assert.equal(await page.locator('.report-table tbody tr').count(), 2)
  await btn('日期', page.locator('.report-table')).click()
  assert.equal(await page.locator('.report-table tbody th').first().textContent(), '2024-02-29')
  await go('/')
  await btn('每日明细').click()
  await dialog().locator('button.inspect.bad').first().click()
  await history().getByText('发送超出限额').waitFor()
  await page.keyboard.press('Escape')
  await history().waitFor({ state: 'hidden' })
  await page.keyboard.press('Escape')
  await page.locator('.el-dialog:visible').waitFor({ state: 'hidden' })
  console.log('历史日期、CSV 与数据库、明细排序、失败原因和任务定位通过')

  const jump = async (terms) => {
    await page.keyboard.press('Control+k')
    const field = page.getByRole('combobox', { name: '搜索功能或页面' })
    await field.fill(terms)
    const found = page.locator('.matches .jump')
    await found.first().waitFor()
    await field.press('Enter')
    await field.waitFor({ state: 'hidden' })
  }
  await go('/tasks')
  const days = () => page.locator('.schedule-week .day')
  await days().nth(1).waitFor()
  await snap('calendar')
  await days().nth(1).click()
  await waitFor(async () => (await page.locator('.el-table__body .el-table__row').count()) === 3)
  await page
    .locator('.el-table__row')
    .filter({ hasText: '书单更新' })
    .getByText(/09:00:00 起 · 多次/)
    .waitFor()
  await btn('后七天').click()
  await days().first().click()
  await waitFor(async () => (await page.locator('.el-table__body .el-table__row').count()) === 2)
  await btn('回到今天').click()
  await waitFor(async () => (await page.locator('.el-table__body .el-table__row').count()) === 5)
  await jump('新建 任务')
  const drawer = page.locator('.el-drawer:visible')
  await drawer.getByText('新建任务', { exact: true }).waitFor()
  await drawer.locator('.timing .el-select').click()
  await page.locator('.el-select-dropdown__item:visible').filter({ hasText: '每天' }).click()
  await btn('预览未来 5 次执行', drawer).click()
  await drawer.locator('.occurrences span').nth(4).waitFor()
  console.log('执行日历按日期过滤、翻页和周期预览通过')
  await page.keyboard.press('Escape')
  await drawer.waitFor({ state: 'hidden' })
  await jump('批量加群')
  await dialog().getByText('批量登记群号', { exact: true }).waitFor()
  await page.keyboard.press('Escape')
  await page.locator('.el-dialog:visible').waitFor({ state: 'hidden' })
  await jump('批量申请加群')
  await dialog().getByText('批量登记群号', { exact: true }).waitFor()
  await page.keyboard.press('Escape')
  await page.locator('.el-dialog:visible').waitFor({ state: 'hidden' })
  await go('/accounts')
  const usage = await api('/account-usage')
  const used = usage.accounts['1']
  await page
    .locator('.usage .activity b')
    .last()
    .filter({ hasText: String(used.day) })
    .waitFor()
  assert.equal(await page.locator('.usage .totals b').first().innerText(), String(used.friends))
  assert.equal(await page.getByText('发送限额').count(), 0)
  await page.getByText('Icalingua++ · 批量添加好友', { exact: true }).waitFor()
  await snap('accounts')
  await page.locator('.usage .totals button').first().click()
  await page.locator('.directory .el-table__row').first().waitFor()
  await btn('批量整理').click()
  const table = page.locator('.directory .el-table__body')
  const row = () => table.locator('.el-table__row').first()
  await row().locator('.el-checkbox').click()
  const selected = await row().textContent()
  await page.locator('.pager .btn-next').click()
  await waitFor(async () => (await row().textContent()) !== selected)
  await row().locator('.el-checkbox').click()
  await page.locator('.batch-toolbar').scrollIntoViewIfNeeded()
  await page.locator('.number').filter({ hasText: '已选 2 / 200' }).waitFor()
  await snap('select')
  await btn('整理分组和标签').click()
  await dialog().getByText('指定分组', { exact: true }).click()
  await dialog().getByPlaceholder('输入新的分组名称').fill('秋季读书会')
  await dialog().getByPlaceholder('多个标签用逗号分隔').fill('书友，科幻,书友')
  await snap('organize')
  await btn('确认整理 2 条').click()
  await page.locator('.batch-toolbar').waitFor({ state: 'hidden' })
  const organized = await api(
    '/accounts/1/contacts?kind=user&listed=true&category=' + encodeURIComponent('秋季读书会'),
  )
  assert.equal(organized.total, 2)
  assert.ok(
    organized.items.every(
      (c) =>
        c.tags.includes('书友') &&
        c.tags.includes('科幻') &&
        c.tags.filter((t) => t === '书友').length === 1,
    ),
  )
  await go('/settings')
  const toggle = (name) => page.getByRole('switch', { name, exact: true })
  const flip = (name) =>
    page
      .locator('.el-switch')
      .filter({ has: toggle(name) })
      .locator('.el-switch__core')
      .click()
  await flip('紧凑列表')
  await flip('跟随系统深浅色')
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.locator('html.dark[data-spacing=compact]').waitFor()
  await page.reload()
  await page.locator('html.dark[data-spacing=compact] .swatches').waitFor()
  await flip('紧凑列表')
  await page.getByTitle('切换外观').click()
  assert.equal(await toggle('跟随系统深浅色').getAttribute('aria-checked'), 'false')
  console.log('快捷命令、账号用量、跨页批量整理、系统主题和紧凑列表通过')

  await go('/workflows')
  const jobsBefore = await api('/jobs?aid=1&kind=flow')
  await btn('使用模板 · 订单审核与分流').waitFor()
  await snap('presets')
  await btn('使用模板 · 订单审核与分流').click()
  await page.locator('.flow-node').nth(4).waitFor()
  const graphNodes = page.locator('.flow-node')
  const beforeNode = page.locator('.vue-flow__node').first()
  const origin = await beforeNode.evaluate((n) => n.style.transform)
  await btn('自动排列').click()
  await waitFor(async () => (await beforeNode.evaluate((n) => n.style.transform)) !== origin)
  await btn('撤销').click()
  await waitFor(async () => (await beforeNode.evaluate((n) => n.style.transform)) === origin)
  await btn('重做').click()
  await waitFor(async () => (await beforeNode.evaluate((n) => n.style.transform)) !== origin)
  await page.locator('.palette button').filter({ hasText: '通知管理员' }).click()
  await graphNodes.nth(5).waitFor()
  await page.locator('.inspector textarea').first().fill('人工检查')
  await page.locator('.inspector button').filter({ hasText: '移除' }).click()
  await waitFor(async () => (await graphNodes.count()) === 5)
  await page.keyboard.press('Control+z')
  await page.locator('.flow-node').filter({ hasText: '人工检查' }).waitFor()
  await page.keyboard.press('Control+Shift+z')
  await waitFor(async () => (await graphNodes.count()) === 5)
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith('/flows/validate') && r.status() === 200),
    btn('检查结构').click(),
  ])
  await page
    .locator('.touch-feedback span,.el-message')
    .filter({ hasText: '流程结构检查通过' })
    .first()
    .waitFor()
  await page
    .locator('.touch-feedback span,.el-message')
    .filter({ hasText: '流程结构检查通过' })
    .first()
    .waitFor({ state: 'hidden' })
  await snap('flow')
  await btn('退出编辑').click()
  assert.deepEqual(await api('/jobs?aid=1&kind=flow'), jobsBefore)
  console.log('内置流程打开和退出不发布任务检查通过')
  const calls = []
  model = createServer(async (req, res) => {
    if (req.url !== '/v1/chat/completions' || req.method !== 'POST') {
      res.writeHead(404)
      res.end()
      return
    }
    let body = ''
    for await (const chunk of req) body += chunk
    calls.push(JSON.parse(body))
    res.writeHead(200, { 'Content-Type': 'application/json' })
    res.end(
      JSON.stringify({
        choices: [{ message: { content: calls.length === 1 ? '图书馆二楼。' : '周六下午两点开始。' } }],
      }),
    )
  })
  await new Promise((resolve) => model.listen(0, '127.0.0.1', resolve))
  const address = 'http://127.0.0.1:' + model.address().port + '/v1'
  await api('/knowledge', 'POST', {
    title: '周末读书会',
    category: '活动',
    content: '活动在图书馆二楼举行，周六下午两点开始。',
    account: 1,
  })
  await go('/ai')
  const ask = page.getByPlaceholder('输入需要检查的咨询内容')
  const inspect = btn('检查规则')
  await ask.fill('我想申请退款')
  await inspect.click()
  await page.locator('.inspection').getByText('命中转人工规则').waitFor()
  await ask.fill('周末读书会在哪里举行')
  await inspect.click()
  await page.locator('.inspection summary').filter({ hasText: '周末读书会' }).click()
  await page
    .locator('.inspection')
    .getByText(/图书馆二楼/)
    .waitFor()
  await snap('inspector')
  assert.equal(calls.length, 0)
  await page.getByPlaceholder('服务商提供的模型 ID').fill('local-contract')
  assert.ok(await inspect.isDisabled())
  await page.getByPlaceholder('兼容 OpenAI 的基础地址').fill(address)
  await btn('保存配置').click()
  await page.locator('.ai-identity strong').filter({ hasText: 'local-contract' }).waitFor()
  await page.locator('.unsaved').waitFor({ state: 'hidden' })
  await btn('多轮试答').click()
  const prompt = page.getByPlaceholder('输入测试问题')
  const beforeTrial = (await api('/messages?aid=1')).total
  await prompt.fill('周末读书会在哪里举行')
  await btn('测试回复').click()
  await page.locator('.trial-chat').getByText('图书馆二楼。').waitFor()
  await prompt.fill('几点开始')
  await btn('测试回复').click()
  await page.locator('.trial-chat').getByText('周六下午两点开始。').waitFor()
  assert.equal(calls.length, 2)
  assert.equal(calls[1].messages.at(-2).content, '图书馆二楼。')
  assert.equal((await api('/messages?aid=1')).total, beforeTrial)
  await btn('清空对话').click()
  await page.locator('.trial-chat').waitFor({ state: 'hidden' })
  console.log('本地知识和转人工预检、两轮兼容模型试答和不落入消息记录通过')

  await go('/messages')
  const thread = (name) => page.locator('.thread').filter({ hasText: name }).first()
  const editor = () => page.getByRole('textbox', { name: '会话回复' })
  const chat = () => page.locator('.room')
  await editor().waitFor()
  await snap('inbox')
  await editor().fill('这里保留本次草稿')
  await thread('城市读书会').click()
  await chat().locator('.locked').waitFor()
  assert.equal(await editor().count(), 0)
  const older = btn('查看更早的消息')
  await older.waitFor()
  const count = await chat().locator('article').count()
  await older.click()
  await waitFor(async () => (await chat().locator('article').count()) > count)
  await thread('林小夏').click()
  assert.equal(await editor().inputValue(), '这里保留本次草稿')
  await btn('标记当前会话已读').click()
  await confirm()
  await waitFor(async () => (await api('/accounts/1/unread')).count === 3)
  await waitFor(async () => (await chat().locator('.new-dot').count()) === 0)
  await waitFor(async () => (await page.locator('.thread .count').count()) === 3)
  await btn('暂停刷新').click()
  await chat()
    .getByText(/已暂停刷新/)
    .waitFor()
  await btn('继续刷新').click()
  await editor().fill('')
  await page.locator('.template-picker .el-select').click()
  await page.locator('.el-select-dropdown__item:visible').filter({ hasText: '报名提醒' }).first().click()
  await waitFor(async () => (await editor().inputValue()).startsWith('周六下午'))
  const before = (await api('/messages?aid=1')).total
  await editor().press('Control+Enter')
  await btn('取消', page.locator('.el-message-box')).click()
  assert.equal((await api('/messages?aid=1')).total, before)
  await btn('发送回复').click()
  await confirm()
  await chat().locator('article.out').getByText('周六下午两点签到，请提前十分钟到场。').waitFor()
  assert.equal((await api('/messages?aid=1')).total, before + 1)
  await page.getByPlaceholder('搜索会话名称或号码').fill('城市')
  await waitFor(async () => (await page.locator('.thread').count()) === 1)
  await thread('城市').waitFor()
  await page.getByPlaceholder('搜索会话名称或号码').fill('')
  await thread('林小夏').click()
  await api('/accounts/1/contacts/1', 'PUT', {
    kind: 'user',
    qq: '23456789',
    alias: '林小夏',
    consent: 'unsubscribed',
    proof: '会话验收退订',
  })
  await chat().locator('.locked').getByText(/退订/).waitFor()
  assert.equal(await editor().count(), 0)
  await btn('查看联系人').click()
  await page.locator('.el-table__row').first().waitFor()
  assert.equal(await page.locator('.el-table__row').count(), 1)
  console.log('会话分页、临时草稿、按会话已读、真实模板、发送确认和退订检查通过')
  mobile = await webkit.launch()
  phone = page = await mobile.newPage({
    ...devices['iPhone 13'],
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
    reducedMotion: 'reduce',
  })
  await check(phone)
  await api('/login', 'POST', user)
  await go('/messages')
  await thread('林小夏').waitFor()
  await snap('inbox-phone')
  await thread('林小夏').tap()
  await chat().locator('.locked').getByText(/退订/).waitFor()
  await snap('room-phone')
  await btn('返回会话列表').tap()
  await thread('城市读书会').tap()
  await chat().locator('article').last().waitFor()
  const bottom = await btn('查看群组').boundingBox()
  assert.ok(
    bottom.y + bottom.height < (await page.locator('.mobile-tabs').boundingBox()).y + 1,
    '手机底部导航遮挡会话操作',
  )
  await go('/stats')
  await page.locator('.indicator').first().waitFor()
  await snap('report-phone')
  await go('/')
  await page.locator('.brief-list').waitFor()
  await snap('overview-phone')
  await go('/tasks')
  await days().nth(1).tap()
  await waitFor(async () => (await page.locator('.narrow-row').count()) === 3)
  await snap('calendar-phone')
  await go('/groups')
  await page.locator('.narrow-row').first().waitFor()
  await snap('groups-phone')
  await btn('更多', page.locator('.shortcuts')).tap()
  await page.locator('.el-dropdown-menu__item:visible').filter({ hasText: '收藏群号' }).waitFor()
  await page.keyboard.press('Escape')
  await btn('批量整理').tap()
  await page.locator('.narrow-row .el-checkbox').first().tap()
  await page.locator('.batch-toolbar .number').filter({ hasText: '已选 1 / 200' }).waitFor()
  await btn('整理分组和标签').tap()
  await dialog().locator('summary').tap()
  await snap('organize-phone')
  await btn('取消', dialog()).tap()
  await api('/accounts', 'POST', { label: '线下活动', token: 'Another-test-peer-token', qq: '99887766' })
  await waitFor(async () => (await api('/accounts')).length === 2)
  await btn('选择 QQ 账号').tap()
  const finder = page.getByLabel('搜索 QQ 账号', { exact: true })
  await finder.fill('9988')
  await snap('account-switch')
  await page.locator('.identity').filter({ hasText: '线下活动' }).tap()
  await page.locator('.account-picker').filter({ hasText: '线下活动' }).waitFor()
  await page.locator('.batch-toolbar').waitFor({ state: 'hidden' })
  await btn('选择 QQ 账号').tap()
  await finder.fill('社群')
  await finder.press('Enter')
  await page.locator('.account-picker').filter({ hasText: '社群运营' }).waitFor()
  await btn('菜单').tap()
  await btn('搜索功能或页面').tap()
  await page.getByRole('combobox', { name: '搜索功能或页面' }).fill('NapCat')
  await page.locator('.jump').filter({ hasText: '扫码登录 · NapCat' }).waitFor()
  await btn('关闭搜索').tap()
  console.log('手机联系人菜单、选择隔离、账号搜索和快捷操作通过')
  assert.deepEqual(errors, [])
  console.log('iPhone 会话前进返回、统计页、工作台状态通过')
} catch (error) {
  console.error(errors)
  await page?.screenshot({ path: resolve(results, 'workbench-error.png') }).catch(() => {})
  throw error
} finally {
  model?.close()
  await mobile?.close()
  await browser?.close()
  await shutdown()
}
