// Loopback web app, in-memory desktop peer, isolated database. No native WeChat.
import assert from 'node:assert/strict'
import { resolve } from 'node:path'
import { chromium, webkit, devices } from '../web/node_modules/playwright/index.mjs'
import { ready, results, shutdown } from './test-server.mjs'

function simulate(origin, code, events, errors) {
  const ws = new WebSocket(origin.replace('http:', 'ws:') + '/api/wechat/link')
  const send = (value) => ws.send(JSON.stringify(value))
  const status = { state: 'ready', client: '4.2.1.11', sdk: '1.9.8' }
  const shared = {
    friends: ['测试小林', '同名', '同名', '测试小夏'],
    groups: ['项目讨论'],
    history: [{ sender: '测试小林', text: '收到，谢谢', type: '文字' }],
    members: ['群成员甲', '群成员乙'],
    common: ['共同读书群'],
    inbox: [{ name: '测试小林', time: '上午', preview: '会话预览' }],
    requests: [{ text: '示例申请' }],
  }
  let queued
  ws.onopen = () => send({ v: 1, code })
  ws.onerror = () => errors.push('desktop connection error')
  ws.onmessage = ({ data }) => {
    try {
      const value = JSON.parse(data)
      if (value.accepted) return send(status)
      const { op, params, ref, go } = value
      if (go !== undefined) {
        assert.equal(ref, queued.ref)
        assert.equal(go, true)
        events.push(queued)
        send({ ref, data: shared[queued.op] ?? 'review' })
        queued = undefined
      } else if (op === 'identify') send({ ref, data: 'b'.repeat(64) })
      else if (op === 'probe') send({ ref, data: status })
      else {
        assert.ok(['apply', 'picker', 'send', ...Object.keys(shared)].includes(op))
        assert.ok(!queued)
        queued = { ref, op, params }
        send({ ref, prepared: true })
      }
    } catch (e) {
      errors.push(String(e))
      ws.close()
    }
  }
  return ws
}

async function run(mobile, origin, code) {
  const browser = await (mobile ? webkit : chromium).launch({ headless: true })
  const size = mobile ? 'mobile' : 'desktop'
  let socket
  const events = [],
    errors = []
  const page = await browser.newPage({
    ...(mobile ? devices['iPhone 13'] : { viewport: { width: 1440, height: 960 } }),
    locale: 'zh-CN',
    serviceWorkers: 'block',
    reducedMotion: 'reduce',
  })
  const shot = async (name) => {
    await page.screenshot({
      path: resolve(results, 'wechat-' + size + '-' + name + '.png'),
      animations: 'disabled',
      scale: 'css',
    })
    assert.ok(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      name + ' overflow',
    )
  }
  const button = (name, scope = page) => scope.getByRole('button', { name, exact: true })
  const text = (name, scope = page) => scope.getByText(name, { exact: true })
  const modal = page.locator('.el-dialog:visible').last()
  const tab = (name) => page.locator('.wx-tabs button').filter({ hasText: name }).click()
  const person = (name) => page.locator('.wx-person').filter({ hasText: name }).first()
  const api = async (path, data) => {
    const res = await page.request.fetch(origin + '/api' + path, {
      method: data ? 'POST' : 'GET',
      headers: { 'X-Caibao': '1' },
      data,
    })
    assert.equal(res.status(), 200, path)
    return res.json()
  }
  page.on('pageerror', (e) => errors.push(e.message))
  page.setDefaultTimeout(9500)
  await page.route('**/*', (route) =>
    route
      .request()
      .url()
      .startsWith(origin + '/')
      ? route.continue()
      : route.abort(),
  )
  try {
    const login = { name: 'admin', password: 'local-wechat-check' }
    await api('/login', mobile ? login : { ...login, code })
    if (!mobile) {
      await api('/templates', { name: '文字问候', body: '欢迎 {昵称}' })
      await api('/knowledge', { title: '营业时间', content: '周一至周五开放' })
    }
    await page.goto(origin + '/#/wechat')
    if (!mobile) {
      await button('创建微信工作区').waitFor()
      await shot('intro')
      await button('创建微信工作区').click()
    } else await button('新建工作区').click()
    await modal.getByPlaceholder('例如，门店客服').fill(size + ' 店铺')
    await button('创建工作区', modal).click()
    await text('未连接微信助手').waitFor()
    const root = '/wechat/' + (await api('/wechat')).find((s) => s.name === size + ' 店铺').id
    await button('录入名单').click()
    await modal
      .locator('textarea')
      .fill(Array.from({ length: 36 }, (_, i) => '离线样本' + String(i + 1).padStart(2, '0')).join('\n'))
    await button('确认录入', modal).click()
    await page.getByText('全选筛选结果（36）').click()
    await button('发起群发 · 36').click()
    await modal.locator('textarea').fill('你好 {昵称}')
    assert.ok(await button('加入任务', modal).isDisabled())
    await button('存草稿', modal).click()
    await text('草稿 · 共 36 项').waitFor()
    await button('已手动处理', modal).first().click()
    await button('确认', page.locator('.el-message-box')).click()
    await text('已核实', modal).first().waitFor()
    await button('关闭', modal).click()
    await tab('好友')
    await button('连接电脑').click()
    const response = page.waitForResponse((r) => r.url().endsWith('/api' + root + '/pair'))
    await button('生成配对信息', modal).click()
    socket = simulate(origin, (await (await response).json()).code, events, errors)
    await button('核对微信账号').click()
    await text('账号已核对').waitFor()
    await button('同步好友').click()
    await page.getByText(/本次读取 3 个名称/).waitFor()
    await page.getByPlaceholder('搜索名称、分组、标签或备注').fill('测试')
    const lin = person('测试小林')
    await button('资料', lin).click()
    await modal.locator('.el-select').first().click()
    await page.locator('.el-select-dropdown__item:visible').filter({ hasText: '已授权' }).first().click()
    await modal.getByPlaceholder('何时、通过什么方式同意').fill('测试数据，仅限模拟')
    await modal.getByPlaceholder('例如，售后服务').fill('已登记')
    await modal.getByText('星标', { exact: true }).click()
    await button('保存资料', modal).click()
    await text('已登记', lin).waitFor()
    await modal.waitFor({ state: 'hidden' })
    await shot('contacts')
    await button('发起群聊').click()
    await button('打开微信选人窗口', modal).click()
    await modal.getByText(/财宝没有发出邀请/).waitFor()
    await button('返回', modal).click()
    await modal.waitFor({ state: 'hidden' })
    await button('会话', lin).click()
    await button('查看共同群聊', modal).click()
    await text('共同读书群', modal).waitFor()
    await button('最近消息', modal).click()
    await text('收到，谢谢', modal).waitFor()
    await button('写消息', modal).click()
    const composer = page.locator('.el-dialog:visible').filter({ has: page.locator('.wx-compose') })
    await composer.locator('.el-select').first().click()
    await page
      .locator('.el-select-dropdown__item:visible')
      .filter({ hasText: '文字问候' })
      .first()
      .click()
    await button('知识库', composer).click()
    await button('插入正文', page).click()
    await page.locator('.wx-approved:visible').click()
    await shot('compose')
    await button('加入任务', composer).click()
    await text('待核实', modal).first().waitFor()
    assert.deepEqual(
      events.filter((e) => e.op === 'send').map((e) => e.params),
      [{ kind: 'user', name: '测试小林', body: '欢迎 测试小林\n周一至周五开放' }],
    )
    await button('核实成功', modal).click()
    await button('确认', page.locator('.el-message-box')).click()
    await text('已核实', modal).waitFor()
    await button('关闭', modal).click()
    await tab('群聊')
    await button('同步群聊').click()
    await button('群成员', person('项目讨论')).click()
    await button('查看群成员', modal).click()
    await text('群成员甲', modal).waitFor()
    await button('关闭', modal).click()
    await tab('最近会话')
    await button('读取最近会话').click()
    await text('会话预览').waitFor()
    await tab('新的朋友')
    await button('读取好友申请').click()
    await text('示例申请').waitFor()
    await button('添加好友').click()
    await modal.locator('textarea').first().fill('SampleUser01')
    await modal.locator('textarea').last().fill('申请示例')
    await page.locator('.wx-approved:visible').click()
    await button('加入任务', composer).click()
    await text('待核实', modal).first().waitFor()
    assert.equal(events.filter((e) => e.op === 'apply').length, 1)
    await shot('jobs')
    await button('关闭', modal).click()
    await button('断开').click()
    await button('确认', page.locator('.el-message-box')).click()
    await text('未连接微信助手').waitFor()
    assert.deepEqual(errors, [])
    console.log(size, 'passed, synthetic operations', events.map((e) => e.op).join(','))
  } catch (e) {
    await page
      .screenshot({ path: resolve(results, 'wechat-' + size + '-failure.png'), scale: 'css' })
      .catch(() => {})
    console.error(size, errors.slice(-3))
    throw e
  } finally {
    socket?.close()
    await browser.close()
  }
}
try {
  const { port, code } = await ready
  for (const mobile of [false, true]) await run(mobile, 'http://127.0.0.1:' + port, code)
} finally {
  await shutdown()
}
