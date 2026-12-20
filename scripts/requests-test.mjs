// Isolated HTTP, database and OneBot round trips. No external QQ traffic.
import { chromium, webkit, devices } from '../web/node_modules/playwright/index.mjs'
import { strict as assert } from 'node:assert'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
process.env.UI_TEST_REQUESTS = '1'
process.env.UI_TEST_MESSAGES = '1'
const { ready, results, shutdown } = await import('./test-server.mjs')
const issues = []
let browser, mobile, current
try {
  const { port, code } = await ready
  const local = 'http://127.0.0.1:' + port
  const credentials = { name: 'admin', password: 'local-requests-qa' }
  browser = await chromium.launch({
    executablePath:
      process.env.CHROMIUM || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
  })
  const intercept = async (page) => {
    page.on('pageerror', (e) => issues.push(e.message))
    page.setDefaultTimeout(9000)
    await page.route('**/*', (r) =>
      r
        .request()
        .url()
        .startsWith(local + '/')
        ? r.continue()
        : r.abort(),
    )
  }
  const desktop = await browser.newPage({
    viewport: { width: 1440, height: 950 },
    locale: 'zh-CN',
    reducedMotion: 'reduce',
  })
  await intercept(desktop)
  current = desktop
  const api = async (path, data, method = data ? 'POST' : 'GET', page = desktop) => {
    const response = await page.request.fetch(local + '/api' + path, {
      data,
      method,
      headers: { 'X-Caibao': '1' },
    })
    assert.equal(response.status(), 200, path + ' ' + (response.ok() ? '' : await response.text()))
    return response.json()
  }
  const button = (name, parent = current) => parent.getByRole('button', { name, exact: true })
  const go = async (path) => {
    await current.goto(local + '/#' + path)
    await current.locator('main h1').first().waitFor()
  }
  const confirm = async () => button('确认', current.locator('.el-message-box:visible')).click()
  const complete = async (success = 1) => {
    const progress = current.locator('.progress-dialog:visible')
    await button('完成', progress).waitFor()
    await progress.getByText('成功 ' + success + ' 条', { exact: true }).waitFor()
    await button('完成', progress).click()
    await progress.waitFor({ state: 'hidden' })
  }
  const checkActionLayout = async () => {
    const layout = await current.locator('.daily').evaluate((el) => {
      const info = el.querySelector('.inbox-panel').getBoundingClientRect()
      const quick = el.querySelector('.launch').getBoundingClientRect()
      if (innerWidth > 720 && innerWidth <= 900)
        return Math.abs(info.y - quick.y) < 1 && quick.x - info.right >= 10
      const stacked = quick.y - info.bottom >= 10 && Math.abs(quick.x - info.x) < 1
      if (innerWidth <= 720) return stacked
      const trend = document.querySelector('.trend-panel').getBoundingClientRect()
      return (
        stacked &&
        info.x - trend.right >= 10 &&
        Math.abs(info.y - trend.y) < 1 &&
        Math.abs(quick.bottom - trend.bottom) < 1
      )
    })
    assert.ok(layout, '检查申请概览与快捷操作的列宽和间距')
  }
  const shot = async (name) => {
    await current.evaluate(async () => {
      await document.fonts.ready
      await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
    })
    const scroll = await current.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    assert.ok(scroll <= 1, name + ' overflow ' + scroll)
    await current.screenshot({
      path: resolve(results, 'requests-' + name + '.png'),
      scale: 'css',
      animations: 'disabled',
    })
  }
  const waitUntil = async (predicate) => {
    for (let i = 0; i < 100; i++) {
      if (await predicate()) return
      await current.waitForTimeout(80)
    }
    throw Error('Timed out ' + String(predicate))
  }
  const summary = () => api('/requests/summary?aid=1')
  const inbox = () => current.locator('.request-board')
  const modal = () => current.locator('.el-dialog.application-modal:visible')
  const drawer = () => current.locator('.el-drawer:visible').last()
  await api('/login', { ...credentials, code })
  await api('/accounts', { qq: '12345678', label: '社群运营', token: 'UI-integration-token' })
  await waitUntil(async () => (await api('/accounts'))[0]?.online)
  await api('/accounts/1/sync/user', {})
  await api('/accounts/1/sync/group', {})
  await waitUntil(
    async () => (await summary()).group_request === 2 && (await api('/accounts/1/unread')).count === 1,
  )
  await go('/')
  await desktop.locator('.brief-list .has').first().waitFor()
  await desktop.setViewportSize({ width: 1440, height: 1100 })
  await desktop.locator('.sidebar .unread-count').filter({ hasText: /^1$/ }).waitFor()
  await checkActionLayout()
  await shot('home')
  await desktop.setViewportSize({ width: 850, height: 1024 })
  await desktop.waitForFunction(
    () => getComputedStyle(document.querySelector('.daily')).gridTemplateColumns.split(' ').length === 2,
  )
  await checkActionLayout()
  await desktop.setViewportSize({ width: 1440, height: 1100 })
  await desktop.getByTitle('切换外观').click()
  await checkActionLayout()
  await shot('night')
  await desktop.getByTitle('切换外观').click()
  await desktop.setViewportSize({ width: 1440, height: 950 })
  await desktop.locator('.brief-list button').filter({ hasText: '未读消息' }).click()
  await desktop.locator('article .new-dot').waitFor()
  await button('全部标为已读').click()
  await confirm()
  await desktop.getByText('暂无未读消息', { exact: true }).waitFor()
  assert.equal((await api('/accounts/1/unread')).count, 0)
  await button('全部消息').click()
  await desktop.locator('article').getByText('活动的报名时间是哪天？').waitFor()
  console.log('当前 QQ 的未读数、消息筛选和已读位置通过')
  await go('/requests')
  const list = inbox().locator('article')
  await list.nth(3).waitFor()
  assert.equal(await list.count(), 4)
  assert.equal(await list.locator('input[type=checkbox]:disabled').count(), 1)
  await shot('inbox')
  await inbox().getByText('本页可审核').click()
  assert.equal(await list.locator('input[type=checkbox]:checked').count(), 3)
  // A gateway timeout leaves the decision uncertain. Do not run the next two.
  await desktop.route('**/requests/review', (route) => route.fulfill({ status: 504, body: '' }), {
    times: 1,
  })
  await button('批量通过').click()
  await confirm()
  const interrupted = desktop.locator('.progress-dialog:visible')
  await interrupted.getByText('请求失败 · HTTP 504').waitFor()
  await interrupted.getByText(/已跳过 2 条/).waitFor()
  await complete(0)
  assert.equal((await summary()).friend_request, 2)
  assert.equal((await summary()).group_request, 2)
  await inbox().getByText('本页可审核').click()
  // Hold the first dispatch until the operator has stopped the rest.
  let resumeApproval
  const approvalGate = new Promise((resolve) => {
    resumeApproval = resolve
  })
  await desktop.route(
    '**/requests/review',
    async (route) => {
      await approvalGate
      await route.continue()
    },
    { times: 1 },
  )
  await button('批量通过').click()
  await desktop.getByText('通过 3 条申请', { exact: true }).waitFor()
  await confirm()
  try {
    await button('停止后续处理').click()
  } finally {
    resumeApproval()
  }
  await complete(1)
  await waitUntil(async () => (await summary()).friend_request === 1)
  await list.nth(3).waitFor({ state: 'hidden' })
  await inbox().getByText('本页可审核').click()
  await button('批量通过').click()
  await confirm()
  await complete(2)
  await list.nth(1).waitFor({ state: 'hidden' })
  assert.equal(await list.count(), 1)
  await button('单独审核').click()
  const invite = desktop.getByRole('dialog', { name: '审核入群邀请' })
  await invite.getByText(/43454563/).waitFor()
  await button('稍后', invite).click()
  await invite.waitFor({ state: 'hidden' })
  assert.equal((await summary()).group_request, 1)
  assert.equal((await summary()).friend_request, 0)
  console.log('批量审批、网关超时防重、停止后续处理和排除入群邀请通过')
  await button('批量登记群号').click()
  await modal()
    .locator('input[type=file]')
    .setInputFiles({
      name: '错误列.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from('群号,备注\r\n12345679,33884455'),
    })
  await desktop.getByText(/请只保留群号一列/).waitFor()
  assert.equal(await modal().getByLabel('批量群号').inputValue(), '')
  await modal()
    .locator('input[type=file]')
    .setInputFiles({
      name: '群聊.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from('\uFEFF"群号"\r\n"12345679"\r\n"12345679"\r\n"66778899"\r\n错误'),
    })
  await modal().getByText('群聊.csv').waitFor()
  await modal().getByLabel('批量验证消息').fill('申请加入 {群号}')
  await button('预检名单', modal()).click()
  await modal().getByText('可登记 1 条').waitFor()
  await modal().getByText('申请加入 12345679').waitFor()
  assert.equal((await summary()).join_group, 0)
  await modal().getByText('本批重复').waitFor()
  await modal().getByText('号码格式不正确').waitFor()
  await modal().getByText('已加入群聊').waitFor()
  await shot('preview')
  const commit = desktop.waitForRequest('**/requests/prepare')
  await button('加入待提交（1）', modal()).click()
  assert.deepEqual((await commit).postDataJSON().numbers, ['12345679'])
  await modal().getByText('已登记 1 条').waitFor()
  await modal().getByText('本批重复').waitFor()
  await button('查看待提交', modal()).click()
  await inbox().getByText('群 12345679', { exact: true }).waitFor()
  assert.equal((await summary()).prepared, 1)
  await button('逐项处理').click()
  await button('已在 QQ 提交', desktop.locator('.el-dialog:visible').last()).click()
  await confirm()
  await waitUntil(async () => (await summary()).submitted === 1)
  await desktop.locator('.el-dialog:visible').waitFor({ state: 'hidden' })
  await go('/requests?tab=groups')
  await inbox().getByText('待验证', { exact: true }).waitFor()
  await button('停止跟进').click()
  await confirm()
  await waitUntil(async () => (await summary()).join_group === 0)
  console.log('单列 CSV、批量预检、去重、按预检名单登记、交接和停止跟进通过')
  await go('/')
  await button('批量加好友').click()
  await drawer().getByText('批量选择群成员').waitFor()
  const syncGroups = desktop.waitForResponse(
    (r) => r.url().endsWith('/sync/group') && r.status() === 200,
  )
  await button('同步群列表', drawer()).click()
  await syncGroups
  await drawer().locator('.member-selector .el-select').click()
  await desktop
    .locator('.el-select-dropdown:visible .el-select-dropdown__item')
    .filter({ hasText: '测试群' })
    .first()
    .click()
  const person = (num) =>
    drawer()
      .locator('.person')
      .filter({ has: desktop.getByRole('checkbox', { name: '选择成员 ' + num, exact: true }) })
  await person(34567890).waitFor()
  assert.equal(await person(23456789).locator('input').isDisabled(), true)
  await person(34567890).locator('label').click()
  await drawer().locator('.pager .btn-next').click()
  await person(34567918).locator('label').click()
  await button('只看已选', drawer()).click()
  await waitUntil(async () => (await drawer().locator('.person').count()) === 2)
  await shot('members')
  await button('批量添加好友', drawer()).click()
  await modal().getByLabel('批量验证消息').fill('你好 {昵称}，我们在 {群号}')
  await button('预检名单', modal()).click()
  await modal().getByText('你好 群成员甲，我们在 66778899').waitFor()
  await shot('friends-preview')
  await button('加入待提交（2）', modal()).click()
  await button('查看待提交', modal()).click()
  await list.nth(1).waitFor()
  assert.equal((await summary()).prepared, 2)
  await button('逐项处理').click()
  await button('已在 QQ 提交，下一条').waitFor()
  await shot('handoff')
  await button('已在 QQ 提交，下一条').click()
  await confirm()
  await button('已在 QQ 提交').waitFor()
  await button('稍后').click()
  assert.equal((await summary()).submitted, 1)
  assert.equal((await summary()).prepared, 1)
  assert.equal(await button('去私聊').count(), 0)
  console.log('跨页多选、跳过已有好友、模板替换、逐条处理和私聊权限通过')
  await button('按 QQ 号搜索').click()
  await modal().getByLabel('好友 QQ 号').fill('4123456700\n4123456700')
  await button('搜索并核对', modal()).click()
  const eligible = modal().locator('.item').filter({ has: current.locator('.good') })
  await eligible.getByText('按号查找测试', { exact: true }).waitFor()
  await modal().getByText('本批重复', { exact: true }).waitFor()
  const card = modal().getByRole('link', { name: '打开 QQ 名片' })
  const profile = new URL(await card.getAttribute('href'))
  assert.equal(profile.searchParams.get('uin'), '4123456700')
  assert.equal(profile.searchParams.get('card_type'), 'person')
  assert.equal(
    await modal()
      .getByText(/继续提交/)
      .count(),
    0,
  )
  await button('修改', modal()).click()
  await button('取消', modal()).click()
  assert.equal((await summary()).submitted, 1)
  assert.equal((await summary()).prepared, 1)
  console.log('NapCat 无同群搜号、打开名片入口和只读预览通过')
  await go('/requests?tab=rules')
  const friend = desktop.locator('.rule-layout section').first()
  await friend.locator('.el-select').click()
  await desktop.getByRole('option', { name: '完整匹配' }).click()
  await friend.getByPlaceholder('多项用逗号分隔，匹配任意一项').fill('读书会，社群咨询')
  await friend.getByPlaceholder('含任意排除词时改为人工审核').fill('推广')
  const example = friend.getByPlaceholder('输入一段申请验证语')
  await example.fill('推广读书会')
  await button('试算').click()
  await friend.getByText(/命中排除词/).waitFor()
  await example.fill('读书会')
  await button('试算').click()
  await friend.getByText(/完整验证语匹配/).waitFor()
  await button('保存好友规则').click()
  await waitUntil(async () => (await api('/accounts/1/friend-rule')).rule.friend_mode === 'exact')
  const group = (await api('/accounts/1/contacts?kind=group')).items[0]
  await api(
    '/accounts/1/contacts/' + group.id,
    {
      kind: 'group',
      qq: group.qq,
      consent: 'allowed',
      proof: '测试环境内的群管理员同意',
      policy: { automation: true },
    },
    'PUT',
  )
  await desktop.reload()
  const rules = desktop.locator('.rule-layout section').last()
  await rules.locator('.el-select').click()
  await desktop
    .getByRole('option', { name: /测试群/ })
    .first()
    .click()
  await rules.locator('h3').click()
  await rules.getByPlaceholder(/包含任意关键词/).fill('社群成员')
  await rules.getByText('应用到所选群（1）').click()
  await confirm()
  await complete()
  const policy = async () => (await api('/accounts/1/contacts?kind=group')).items[0].policy
  assert.equal((await policy()).auto_approve, true)
  await rules.getByText('群好友口令', { exact: true }).click()
  await rules
    .locator('.el-form-item')
    .filter({ hasText: '群成员主动添加口令' })
    .locator('input')
    .fill('添加好友')
  await rules.getByText('应用到所选群（1）').click()
  await confirm()
  await complete()
  assert.equal((await policy()).friend_trigger, '添加好友')
  assert.equal((await policy()).auto_approve, true)
  await shot('rules')
  console.log('自动通过规则、验证语试算、批量设置入群规则和群好友口令通过')
  mobile = await webkit.launch({ executablePath: webkit.executablePath(), headless: true })
  const phone = await mobile.newPage({
    ...devices['iPhone 13'],
    locale: 'zh-CN',
    reducedMotion: 'reduce',
  })
  current = phone
  await intercept(phone)
  await api('/login', credentials, 'POST', phone)
  await go('/')
  await phone.locator('.brief-list').waitFor()
  assert.equal(await phone.locator('.mobile-tabs .unread-count').count(), 0)
  await checkActionLayout()
  await shot('phone')
  await button('批量加群').tap()
  await modal().getByLabel('批量群号').fill('99887766，99887766 66778899')
  await button('预检名单', modal()).tap()
  await modal().getByText('可登记 1 条').waitFor()
  await shot('phone-preview')
  await button('加入待提交（1）', modal()).tap()
  await button('查看待提交', modal()).tap()
  await inbox().getByText('群 99887766', { exact: true }).waitFor()
  await shot('phone-list')
  await go('/')
  await phone
    .locator('.brief-list button')
    .filter({ hasText: '待提交与验证' })
    .filter({ hasText: '3' })
    .tap()
  const grouped = phone.getByRole('dialog', { name: '待提交与验证' })
  await grouped.locator('button').filter({ hasText: '申请加群' }).tap()
  await inbox().getByText('群 99887766', { exact: true }).waitFor()
  await button('切换申请筛选').tap()
  await phone.locator('.request-board .el-select').first().waitFor()
  await button('切换申请筛选').tap()
  await phone.locator('.request-board .el-select').first().waitFor({ state: 'hidden' })
  for (const width of [320, 375, 430, 768]) {
    await phone.setViewportSize({ width, height: width === 320 ? 568 : 844 })
    await shot('mobile-' + width)
    await button('自动规则', phone.locator('.inbox-tabs')).tap()
    await phone.locator('.rule-layout .el-select').first().waitFor()
    await shot('rules-' + width)
    await button('收到的申请 1', phone.locator('.inbox-tabs'))
      .or(phone.locator('.inbox-tabs button').first())
      .first()
      .tap()
    await inbox().locator('article').first().waitFor()
    await shot('inbox-' + width)
  }
  console.log('WebKit 手机端批量导入与待提交列表、四种宽度通过')
  assert.deepEqual(issues, [])
} catch (e) {
  if (current && !current.isClosed()) {
    await current
      .screenshot({ path: resolve(results, 'requests-error.png'), scale: 'css' })
      .catch(() => {})
    console.log((await current.locator('body').innerText()).slice(-460))
  }
  throw e
} finally {
  await browser?.close()
  await mobile?.close()
  await shutdown()
}
