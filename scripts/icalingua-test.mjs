// Browser exercise of real application and IPC. No connection to QQ.
import { chromium, webkit, devices } from '../web/node_modules/playwright/index.mjs'
import { strict as assert } from 'node:assert'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'

process.env.UI_TEST_ICALINGUA = '1'
const { ready, results, shutdown } = await import('./test-server.mjs')
const issues = []
let engine, page
try {
  const { port, code } = await ready
  const local = 'http://127.0.0.1:' + port
  for (const mobile of [false, true]) {
    const name = mobile ? 'iphone' : 'desktop'
    engine = mobile
      ? await webkit.launch()
      : await chromium.launch({
          executablePath:
            process.env.CHROMIUM || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
        })
    page = await engine.newPage({
      ...(mobile ? devices['iPhone 13'] : { viewport: { width: 1440, height: 960 } }),
      locale: 'zh-CN',
      reducedMotion: 'reduce',
    })
    page.setDefaultTimeout(10000)
    page.on('pageerror', (e) => issues.push(e.message))
    await page.route('**/*', (r) =>
      r
        .request()
        .url()
        .startsWith(local + '/')
        ? r.continue()
        : r.abort(),
    )
    const api = async (url, data, method = data ? 'POST' : 'GET') => {
      const response = await page.request.fetch(local + '/api' + url, {
        data,
        method,
        headers: { 'X-Caibao': '1' },
      })
      assert.equal(response.status(), 200, url + ' ' + (response.ok() ? '' : await response.text()))
      return response.json()
    }
    const go = async (path) => {
      await page.goto(local + '/#' + path)
      await page.locator('main h1').first().waitFor()
    }
    const button = (label, parent = page) => parent.getByRole('button', { name: label, exact: true })
    const shot = async (stage) => {
      await page.evaluate(async () => {
        await document.fonts.ready
        await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
      })
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
      assert.ok(overflow <= 1, stage + ' overflow ' + overflow)
      await page.screenshot({
        path: resolve(results, `ica-${name}-${stage}.png`),
        scale: 'css',
        animations: 'disabled',
      })
    }
    await api('/login', { name: 'admin', password: 'local-browser-check', ...(mobile ? {} : { code }) })
    await go(mobile ? '/accounts' : '/')
    await button('Icalingua++ 登录').click()
    const scan = page.locator('.ica-scan:visible')
    await scan.locator('#ica-account').waitFor()
    await shot('login')
    assert.equal(await button('账号密码', scan).count(), 0)
    await scan.locator('#ica-account').fill('22998877')
    await button('获取登录二维码', scan).click()
    await scan.getByText('ICA-NO-IMAGE').waitFor()
    await shot('failed')
    await button('检查登录环境', scan).click()
    await scan.getByText('解析失败', { exact: true }).waitFor()
    assert.doesNotMatch(await scan.innerText(), /22998877|never show|private|token=|base64/)
    await shot('diagnose')
    if (mobile) {
      await page.setViewportSize({ width: 320, height: 568 })
      await shot('diagnose-narrow')
      await page.setViewportSize({ width: 390, height: 844 })
    }
    await scan.locator('.el-dialog__headerbtn').click()
    await scan.waitFor({ state: 'hidden' })
    await button('Icalingua++ 登录').click()
    await scan.locator('#ica-account').waitFor()
    if (!mobile) {
      await scan.locator('#ica-account').fill('12345678')
      await button('获取登录二维码', scan).click()
      await scan.getByRole('img', { name: '个人 QQ 登录二维码' }).waitFor()
      await scan.getByText('个人 QQ 已连接').waitFor()
      await button('完成', scan).click()
      await scan.waitFor({ state: 'hidden' })
    } else {
      await scan.locator('.el-dialog__headerbtn').click()
    }
    const account = (await api('/accounts'))[0]
    assert.equal(account.protocol, 'icalingua')
    assert.equal(account.online, true)
    const modal = page.locator('.el-dialog.application-modal:visible')
    const drawer = page.locator('.el-drawer:visible').last()
    async function submit(kind, byNumber = false) {
      await button(byNumber ? '搜索并核对' : '预检名单', modal).click()
      if (byNumber) {
        await modal.getByText('本批重复', { exact: true }).waitFor()
        await modal
          .getByText(/按号测试/)
          .first()
          .waitFor()
      }
      await button('继续提交（2）', modal).click()
      if (kind === '入群') {
        const batch = page.getByRole('dialog', { name: '批量提交入群申请' })
        const send = button('确认提交（2）', batch)
        await send.waitFor()
        await batch.getByText('核对群号和验证消息', { exact: true }).waitFor()
        await batch.getByText(/此连接无法预读入群问题/).waitFor()
        await shot('groups')
        await send.click()
        await batch.getByText('已受理 2 个', { exact: true }).waitFor()
        await button('完成', batch).click()
        await batch.waitFor({ state: 'hidden' })
        return
      }
      const dialog = page.getByRole('dialog', { name: '确认提交' + kind + '申请' })
      const send = button('确认提交（2）', dialog)
      await send.waitFor()
      assert.ok(await send.isDisabled())
      await shot('friends')
      await dialog.locator('label.el-checkbox').click()
      await send.click()
      const progress = page.locator('.progress-dialog:visible')
      await progress.getByText('已受理 2 条', { exact: true }).waitFor()
      await button('完成', progress).click()
      await progress.waitFor({ state: 'hidden' })
      assert.equal(await button('去私聊').count(), 0)
    }
    await go('/requests?tab=groups')
    await button('批量申请加群').click()
    const group = mobile ? 99887771 : 99887761
    await modal.getByLabel('批量群号').fill([group, group + 1, group].join('\n'))
    await submit('入群')
    await go('/requests?tab=friends')
    await button('批量添加好友').click()
    await drawer.locator('.member-selector .el-select').click()
    await page
      .locator('.el-select-dropdown:visible .el-select-dropdown__item')
      .filter({ hasText: '本地测试群' })
      .first()
      .click()
    const member = (n) =>
      drawer
        .locator('.person')
        .filter({ has: page.getByRole('checkbox', { name: '选择成员 ' + n, exact: true }) })
    const number = mobile ? 34567892 : 34567890
    await member(number).locator('label').click()
    await member(number + 1)
      .locator('label')
      .click()
    await button('只看已选', drawer).click()
    await shot('members')
    await button('批量添加好友', drawer).click()
    await modal.getByLabel('批量验证消息').fill('你好 {昵称}，我们在 {群号}')
    await submit('好友')
    await drawer.waitFor({ state: 'hidden' })
    await button('按 QQ 号搜索').click()
    const outside = mobile ? 4123456790 : 4123456780
    await modal.getByLabel('好友 QQ 号').fill([outside, outside + 1, outside].join('\n'))
    await modal.getByLabel('批量验证消息').fill('你好 {昵称}')
    await submit('好友', true)
    const summary = await api('/requests/summary?aid=1')
    assert.equal(summary.submitted, mobile ? 12 : 6)
    assert.equal(summary.prepared, 0)
    await shot('waiting')
    if (mobile) {
      // Obsolete policy fields from 1.8.6 must not block independent submissions.
      await api(
        '/accounts/' + account.id,
        { qq: account.qq, policy: { ...account.policy, per_minute: 1, per_day: 1 } },
        'PUT',
      )
      await go('/requests?tab=groups')
      await button('批量申请加群').click()
      await modal.getByLabel('批量群号').fill('99887787\n99887788')
      await button('预检名单', modal).click()
      await button('仅保存（2）', modal).click()
      await button('查看待提交', modal).click()
      await page.locator('.strip label.el-checkbox').first().click()
      await button('提交所选').click()
      const confirm = page.getByRole('dialog', { name: '批量提交入群申请' })
      await button('暂不提交', confirm).click()
      await confirm.waitFor({ state: 'hidden' })
      assert.equal((await api('/requests/summary?aid=1')).prepared, 2)
      await button('继续核对').click()
      await button('确认提交（2）', confirm).click()
      await confirm.getByText('已受理 2 个', { exact: true }).waitFor()
      await button('完成', confirm).click()
      assert.equal((await api('/requests/summary?aid=1')).prepared, 0)
      console.log('保存、继续核对、旧版条数设置不再拦截、按号申请通过')
    }
    console.log(name, '登录、群号去重、群友选择、确认、逐项提交和等待核验通过')
    await engine.close()
    engine = null
  }
  assert.deepEqual(issues, [])
} catch (error) {
  if (page && !page.isClosed()) {
    await page.screenshot({ path: resolve(results, 'ica-error.png'), scale: 'css' })
    console.log((await page.locator('body').innerText()).slice(-470))
  }
  throw error
} finally {
  await engine?.close()
  await shutdown()
}
