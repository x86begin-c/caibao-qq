// A private app fixture, OneBot peer and local SDK double. No external requests.
import { strict as assert } from 'node:assert'
import { resolve } from 'node:path'
import { chromium, webkit, devices } from '../web/node_modules/playwright/index.mjs'

process.env.UI_TEST_FRIEND_ACTIONS = '1'
process.env.UI_TEST_NAPCAT_FRIENDS = '1'
const { ready, results, shutdown } = await import('./test-server.mjs')
const login = { name: 'admin', password: 'local-request-check' }
try {
  const { port, code } = await ready
  const origin = 'http://127.0.0.1:' + port
  for (const mobile of [false, true]) {
    const browser = await (mobile ? webkit : chromium).launch({ headless: true })
    try {
      const page = await browser.newPage({
        ...(mobile ? devices['iPhone 13'] : { viewport: { width: 1400, height: 900 } }),
        locale: 'zh-CN',
        reducedMotion: 'reduce',
      })
      const api = async (path, data) => {
        const response = await page.request.fetch(origin + '/api' + path, {
          method: data ? 'POST' : 'GET',
          data,
          headers: { 'X-Caibao': '1' },
        })
        assert.equal(response.status(), 200, path)
        return response.json()
      }
      const errors = []
      page.on('pageerror', (e) => errors.push(e.message))
      await page.route('**/*', (route) =>
        route
          .request()
          .url()
          .startsWith(origin + '/')
          ? route.continue()
          : route.abort(),
      )
      page.setDefaultTimeout(10000)
      await api('/login', mobile ? login : { ...login, code })
      if (!mobile) {
        await api('/accounts', { qq: '12345678', label: '测试', token: 'UI-integration-token' })
        for (let i = 0; i < 50 && !(await api('/accounts'))[0].online; i++)
          await page.waitForTimeout(100)
      }
      assert.equal((await api('/accounts'))[0].friend_applications, 'napcat')
      const button = (name, parent = page) => parent.getByRole('button', { name, exact: true })
      const friend = (qq) => page.getByLabel('选择 ' + qq, { exact: true })
      const directory = origin + '/#/friends'
      if (!mobile) await api('/accounts/1/sync/user', {})
      const sent = async () => (await api('/messages?aid=1')).items
      const count = (await sent()).length
      await page.goto(directory)
      await friend(12345678).waitFor()
      assert.ok(await friend(12345678).isDisabled())
      for (const qq of [23456789, 22334455]) await friend(qq).click()
      await button('批量发消息').click()
      const review = page.getByRole('dialog', { name: '核对好友群发' })
      if (!mobile) {
        assert.ok(await button('写消息（0）', review).isDisabled())
        await button('登记群发授权（2）', review).click()
        const grant = button('确认登记', review)
        assert.ok(await grant.isDisabled())
        await review.getByPlaceholder('记录同意时间、渠道及授权范围').fill('测试表单勾选授权')
        assert.ok(await grant.isDisabled())
        await review.locator('label.el-checkbox').click()
        await grant.click()
      }
      const compose = button('写消息（2）', review)
      await compose.waitFor()
      assert.equal((await sent()).length, count)
      assert.equal(await review.getByText('33445566').count(), 0)
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
      await page.screenshot({
        path: resolve(results, (mobile ? 'phone' : 'desktop') + '-broadcast.png'),
        scale: 'css',
      })
      await compose.click()
      const draft = page.locator('.el-drawer:visible')
      await draft.getByText('好友 22334455', { exact: true }).waitFor()
      await draft.getByText('好友 23456789', { exact: true }).waitFor()
      assert.equal(await draft.getByText('好友 33445566').count(), 0)
      assert.ok(!page.url().includes('22334455'))
      await draft
        .locator('textarea')
        .first()
        .fill(mobile ? '手机测试通知' : '桌面测试通知')
      await button('确认群发', draft).click()
      const final = page.locator('.el-message-box:visible')
      await final.getByText(/将向 2 个对象逐条群发/).waitFor()
      assert.equal((await sent()).length, count)
      await button('确认', final).click()
      for (let i = 0; i < 100 && (await sent()).length < count + 2; i++) await page.waitForTimeout(100)
      const messages = (await sent()).slice(0, 2)
      assert.equal((await sent()).length, count + 2)
      assert.deepEqual(messages.map((m) => m.target).sort(), ['22334455', '23456789'])
      assert.ok(messages.every((m) => m.status === 'sent'))
      assert.deepEqual(errors, [])
      console.log(mobile ? '手机' : '桌面', '勾选、群发授权、二次确认和精确收件人通过')
    } finally {
      await browser.close()
    }
  }
} finally {
  await shutdown()
}
