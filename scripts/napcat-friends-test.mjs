// A private app fixture, OneBot peer and local SDK double. No external requests.
import { strict as assert } from 'node:assert'
import { resolve } from 'node:path'
import { chromium, webkit, devices } from '../web/node_modules/playwright/index.mjs'

process.env.UI_TEST_REQUESTS = '1'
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
      const before = (await api('/requests/summary?aid=1')).submitted || 0
      await page.goto(origin + '/#/requests?tab=friends')
      const button = (name, parent = page) => parent.getByRole('button', { name, exact: true })
      await page.getByText('NapCat · 批量添加好友', { exact: true }).waitFor()
      await button('按 QQ 号搜索').click()
      const modal = page.locator('.el-dialog.application-modal:visible')
      const first = mobile ? 4123456720 : 4123456710
      await modal.getByLabel('好友 QQ 号').fill([first, first + 1, first].join('\n'))
      await modal.getByLabel('批量验证消息').fill('你好 {昵称}')
      await button('搜索并核对', modal).click()
      await button('继续提交（2）', modal).click()
      const confirm = page.getByRole('dialog', { name: '确认提交好友申请' })
      const send = button('确认提交（2）', confirm)
      await send.waitFor()
      assert.ok(await send.isDisabled())
      await button('检查要求', confirm).first().click()
      await confirm.getByText('需要对方通过验证').waitFor()
      assert.equal((await api('/requests/summary?aid=1')).submitted || 0, before)
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
      await page.screenshot({
        path: resolve(results, 'napcat-friends-' + (mobile ? 'mobile' : 'desktop') + '.png'),
      })
      await confirm.locator('label.el-checkbox').click()
      await send.click()
      const progress = page.locator('.progress-dialog:visible')
      await progress.getByText('已受理 2 条', { exact: true }).waitFor()
      await button('完成', progress).click()
      assert.equal((await api('/requests/summary?aid=1')).submitted, before + 2)
      const receipt = page.waitForResponse((r) => r.url().endsWith('/friend-receipt'))
      await button('核对发送记录').first().click()
      const response = await receipt
      assert.equal(response.status(), 200)
      assert.equal((await response.json()).state, 'outgoing')
      await page
        .locator('article .outcome')
        .filter({ hasText: 'QQ 发送端已查到本次申请' })
        .first()
        .waitFor()
      await button('按 QQ 号搜索').click()
      await modal.getByLabel('好友 QQ 号').fill(String(first + 2))
      await modal.getByLabel('批量验证消息').fill('')
      await button('搜索并核对', modal).click()
      await modal.getByText(/本批验证消息为空/).waitFor()
      await button('继续提交（1）', modal).click()
      await button('检查要求', confirm).click()
      await confirm.getByText(/财宝不会代填/).waitFor()
      await confirm.locator('label.el-checkbox').click()
      await button('确认提交（1）', confirm).click()
      await progress.getByText(/未能核实对应号码/).waitFor()
      await button('完成', progress).click()
      const row = page.locator('article').filter({ hasText: String(first + 2) })
      await row.getByText('待核实', { exact: true }).waitFor()
      await button('核对发送记录', row).click()
      await row
        .getByText(/未查到本次申请的外发记录/)
        .first()
        .waitFor()
      await page.reload()
      await row.getByText(/未查到本次申请的外发记录/).waitFor()
      assert.ok((await button('提交申请', row).count()) === 0)
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
      assert.equal((await api('/requests/summary?aid=1')).submitted, before + 2)
      assert.deepEqual(errors, [])
      console.log(mobile ? '手机' : '桌面', '托管 NapCat 按 QQ 号查找、核对要求、确认和提交通过')
    } finally {
      await browser.close()
    }
  }
} finally {
  await shutdown()
}
