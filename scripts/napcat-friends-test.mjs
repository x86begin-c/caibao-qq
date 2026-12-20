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
      // Individual questions are skipped without sending and stay visible after reload.
      const mode = mobile ? '手机' : '桌面'
      const shot = async (name) => {
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
        await page.screenshot({
          scale: 'css',
          path: resolve(
            results,
            'friend-tasks-' + name + '-' + (mobile ? 'mobile' : 'desktop') + '.png',
          ),
        })
      }
      await button('按 QQ 号搜索').click()
      await modal.getByLabel('好友 QQ 号').fill([first + 3, first + 4, first + 5].join('\n'))
      await button('搜索并核对', modal).click()
      await button('继续提交（3）', modal).click()
      await confirm.getByText('随机间隔', { exact: true }).click()
      const minimum = confirm.getByLabel('最短秒数'),
        maximum = confirm.getByLabel('最长秒数')
      assert.equal(await minimum.inputValue(), '1')
      assert.equal(await maximum.inputValue(), '60')
      await minimum.fill('61')
      await minimum.press('Tab')
      await confirm.getByText(/最短间隔不得超过最长间隔/).waitFor()
      await minimum.fill('1')
      await maximum.fill('1')
      await maximum.press('Tab')
      await confirm.locator('label.el-checkbox').click()
      await button('确认提交（3）', confirm).click()
      await progress.getByText('已受理 2 条', { exact: true }).waitFor()
      const questions = progress.getByText(/待答题 1 条 · 已跳过/)
      await questions.waitFor()
      await shot('question')
      await questions.click()
      await page.waitForURL(/status=question/)
      await page.reload()
      const questionRow = page.locator('article').filter({ hasText: String(first + 4) })
      await button('去 QQ 作答', questionRow).waitFor()
      assert.equal((await api('/requests/summary?aid=1')).submitted, before + 4)
      console.log(mode, '按人跳过验证题并保留待答题记录通过')
      await button('批量添加好友').click()
      const drawer = page.locator('.el-drawer:visible').last()
      await drawer.getByText('批量选择群成员').waitFor()
      const syncGroups = page.waitForResponse(
        (r) => r.url().endsWith('/sync/group') && r.status() === 200,
      )
      await button('同步群列表', drawer).click()
      await syncGroups
      await drawer.locator('.member-selector .el-select').click()
      await page
        .locator('.el-select-dropdown:visible .el-select-dropdown__item')
        .filter({ hasText: '测试群' })
        .first()
        .click()
      await drawer.getByPlaceholder('搜索昵称、群名片或 QQ').fill(mode + '群友')
      await drawer.getByText('跨页全选（115）', { exact: true }).click()
      const count = drawer.locator('.bottom-summary b')
      await count.getByText('115', { exact: true }).waitFor()
      await drawer.getByText('排除群主和管理员', { exact: true }).click()
      await count.getByText('113', { exact: true }).waitFor()
      await drawer.getByText('QQ 等级至少', { exact: true }).click()
      await count.getByText('106', { exact: true }).waitFor()
      await button('补查等级（6）', drawer).click()
      await drawer.getByText('已补查 6 人，取得 5 人的 QQ 等级', { exact: true }).waitFor()
      await count.getByText('106', { exact: true }).waitFor()
      await drawer.getByText('跨页全选（111）', { exact: true }).click()
      await count.getByText('111', { exact: true }).waitFor()
      await drawer.getByText(/1 人未返回 QQ 等级，已排除/).waitFor()
      await drawer.locator('.pager .btn-next').click()
      assert.equal(await drawer.locator('.person input:checked').count(), 25)
      await drawer.getByText('全选本页', { exact: true }).click()
      await count.getByText('86', { exact: true }).waitFor()
      await drawer.getByText('跨页全选（111）', { exact: true }).click()
      await count.getByText('111', { exact: true }).waitFor()
      await shot('filters')
      await button('批量添加好友', drawer).click()
      await modal.getByLabel('批量验证消息').fill('你好 {昵称}')
      await button('预检名单', modal).click()
      await modal.locator('.pager .btn-next').click()
      await modal.getByText(mode + '群友 54', { exact: true }).waitFor()
      await button('继续提交（111）', modal).click()
      await confirm.locator('.pager .btn-next').click()
      await confirm.getByText(mode + '群友 54 · QQ', { exact: false }).waitFor()
      await confirm.locator('.pager .btn-prev').click()
      await confirm.getByText('固定间隔', { exact: true }).click()
      assert.equal(await confirm.getByLabel('固定秒数').inputValue(), '60')
      await confirm.locator('label.el-checkbox').click()
      await shot('fixed')
      await button('确认提交（111）', confirm).click()
      await progress.getByText('已受理 1 条', { exact: true }).waitFor()
      await progress.getByText(/下次处理/).waitFor()
      await button('后台继续', progress).click()
      await page.reload()
      await button('添加任务').click()
      const list = page.getByRole('dialog', { name: '添加任务', exact: true })
      await list
        .getByText(/固定间隔 60 秒/)
        .first()
        .click()
      await button('暂停', progress).click()
      await button('继续任务', progress).waitFor()
      await shot('paused')
      await button('继续任务', progress).click()
      await button('暂停', progress).waitFor()
      await button('取消任务', progress).click()
      await button('确认', page.locator('.el-message-box:visible')).click()
      await progress.getByText(/已取消 · 1 \/ 111/).waitFor()
      await button('完成', progress).click()
      await page.goto(origin + '/#/requests?tab=friends&status=prepared')
      await page.reload()
      await page.getByPlaceholder('搜索名称、QQ、群号或验证语').fill(mode + '群友')
      await page
        .locator('article')
        .filter({ hasText: mode + '群友' })
        .first()
        .waitFor()
      await button('跨页全选').click()
      await button('提交所选').click()
      await button('确认提交（110）', confirm).waitFor()
      await button('暂不提交', confirm).click()
      assert.equal((await api('/requests/summary?aid=1')).submitted, before + 5)
      console.log(mode, '115 人跨页筛选、111 人定时任务、暂停继续、取消后 110 人返回待提交通过')
      assert.deepEqual(errors, [])
      console.log(mobile ? '手机' : '桌面', '托管 NapCat 按 QQ 号查找、核对要求、确认和提交通过')
    } finally {
      await browser.close()
    }
  }
} finally {
  await shutdown()
}
