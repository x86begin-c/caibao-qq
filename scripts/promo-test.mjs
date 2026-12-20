// Use an isolated dashboard and intercept the external link before it leaves the browser.
import { chromium, devices, webkit } from '../web/node_modules/playwright/index.mjs'
import { strict as assert } from 'node:assert'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { ready, results, shutdown } from './test-server.mjs'

const site = 'https://www.aizc.club/'
const invite = 'https://qm.qq.com/q/ZAW9BD8Ewi'
const login = { name: 'admin', password: 'isolated-promo-check' }
const issues = []
let desktop, mobile
try {
  const { port, code } = await ready
  const local = 'http://127.0.0.1:' + port
  desktop = await chromium.launch({
    executablePath:
      process.env.CHROMIUM || (existsSync('/usr/bin/chromium') ? '/usr/bin/chromium' : undefined),
  })
  mobile = await webkit.launch({ executablePath: webkit.executablePath(), headless: true })
  for (const phone of [false, true]) {
    const page = await (phone ? mobile : desktop).newPage({
      ...(phone ? devices['iPhone 13'] : { viewport: { width: 1440, height: 960 } }),
      locale: 'zh-CN',
      timezoneId: 'Asia/Shanghai',
      reducedMotion: 'reduce',
      serviceWorkers: 'block',
    })
    page.setDefaultTimeout(10000)
    page.on('pageerror', (error) => issues.push(error.message))
    const external = []
    await page.context().route('**/*', async (route) => {
      const req = route.request()
      if (req.url().startsWith(local + '/')) return route.continue()
      external.push([req.url(), req.headers().referer])
      if ([site, invite].includes(req.url()))
        return route.fulfill({ contentType: 'text/plain', body: 'Link check' })
      return route.abort()
    })
    const promo = page.getByRole('complementary', { name: 'AI 代充', exact: true })
    const open = page.getByRole('button', { name: '展开 AI 代充', exact: true })
    const close = page.getByRole('button', { name: '收起悬浮窗' })
    const link = promo.getByRole('link', { name: /AIZC 官方 AI 代充/ })
    const trigger = page.getByRole('button', { name: 'QQ 反馈群' })
    const panel = page.getByRole('region', { name: '财宝QQ机器人反馈' })
    const feedback = panel.getByRole('link', { name: '加入反馈群' })
    const copy = panel.getByRole('button', { name: '复制反馈群链接' })
    const verifyLink = async (anchor, destination) => {
      assert.equal(await anchor.getAttribute('href'), destination)
      assert.equal(await anchor.getAttribute('target'), '_blank')
      assert.equal(await anchor.getAttribute('rel'), 'noopener noreferrer')
      assert.equal(await anchor.getAttribute('referrerpolicy'), 'no-referrer')
      const [popup] = await Promise.all([
        page.waitForEvent('popup'),
        phone ? anchor.tap() : anchor.click(),
      ])
      await popup.waitForLoadState()
      assert.equal(popup.url(), destination)
      assert.equal(await popup.evaluate(() => window.opener), null)
      assert.deepEqual(external.splice(0), [[destination, undefined]])
      await popup.close()
    }
    const paint = () =>
      page.evaluate(async () => {
        await document.fonts.ready
        await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
      })
    const snap = async (name) => {
      if (!phone) await page.mouse.move(1, 1)
      await paint()
      await page.screenshot({
        path: resolve(results, 'promo-' + name + '.png'),
        scale: 'css',
        animations: 'disabled',
      })
    }
    const inBounds = async () => {
      await paint()
      if (phone && !(await promo.isVisible())) {
        assert.ok(
          await open.evaluate((el) => {
            const nav = el.closest('nav').getBoundingClientRect()
            const box = el.getBoundingClientRect()
            const last = el.previousElementSibling.getBoundingClientRect()
            return (
              box.width >= 44 &&
              box.height >= 44 &&
              box.top >= nav.top &&
              box.bottom <= innerHeight &&
              box.left >= last.right - 1 &&
              box.right <= innerWidth
            )
          }),
          '手机端代充入口与其他操作重叠',
        )
        return
      }
      assert.ok(
        await promo.evaluate((el) => {
          const { top, bottom, left, right } = el.getBoundingClientRect()
          const nav = document.querySelector('.mobile-tabs').getBoundingClientRect()
          const bar = document.querySelector('.topbar').getBoundingClientRect()
          return (
            top >= bar.bottom &&
            bottom <= (nav.top || innerHeight) &&
            left >= 0 &&
            right <= innerWidth &&
            el.scrollWidth === el.clientWidth &&
            document.documentElement.scrollWidth <= innerWidth
          )
        }),
        '悬浮窗越界或遮挡导航 ' +
          JSON.stringify(
            await promo.evaluate((el) => ({
              top: el.getBoundingClientRect().top,
              bottom: el.getBoundingClientRect().bottom,
              left: el.getBoundingClientRect().left,
              right: el.getBoundingClientRect().right,
              nav: document.querySelector('.mobile-tabs').getBoundingClientRect().top,
              bar: document.querySelector('.topbar').getBoundingClientRect().bottom,
              widths: [innerWidth, document.documentElement.scrollWidth, el.scrollWidth, el.clientWidth],
            })),
          ),
      )
    }
    await page.goto(local)
    await page.locator('#user').waitFor()
    assert.equal(await page.locator('.promo-rail').count(), 0)
    assert.equal(await trigger.count(), 0)
    const auth = await page.request.post(local + '/api/login', {
      data: phone ? login : { ...login, code },
      headers: { 'X-Caibao': '1' },
    })
    assert.equal(auth.status(), 200)
    await page.reload()
    await page.locator('.dash .no-series').waitFor()
    if (phone) {
      await open.waitFor()
      await inBounds()
      await snap('phone-tab')
      await page.setViewportSize({ width: 390, height: 844 })
      await paint()
      await open.tap()
      await snap('phone-opening')
    }
    await link.waitFor()
    await inBounds()
    assert.ok((await link.innerText()).includes('官方 AI 代充'))
    await trigger.waitFor()
    assert.equal(await panel.count(), 0)
    assert.ok(!(await promo.innerText()).includes('反馈'))
    if (!phone) assert.ok((await promo.boundingBox()).x + 300 < (await trigger.boundingBox()).x)
    const checkGroup = async () => {
      await feedback.waitFor()
      await paint()
      const frame = await panel.boundingBox()
      const size = page.viewportSize()
      assert.ok(frame.x >= 0 && frame.x + frame.width <= size.width)
      assert.ok(frame.y > 0 && frame.y + frame.height <= size.height)
      assert.equal(await panel.getByRole('link').count(), 1)
      assert.ok(!(await panel.innerText()).includes('代充'))
      assert.ok(
        await trigger.evaluate((el) => {
          const box = el.getBoundingClientRect()
          const list = el.closest('.top-actions')
          return (
            box.right <= innerWidth &&
            list.getBoundingClientRect().left >=
              document.querySelector('.breadcrumb').getBoundingClientRect().right - 1 &&
            document.documentElement.scrollWidth <= innerWidth &&
            document
              .elementFromPoint(box.x + box.width / 2, box.y + box.height / 2)
              ?.closest('button') === el
          )
        }),
        '反馈群按钮遮挡顶部操作',
      )
    }
    assert.deepEqual(external, [])
    await snap(phone ? 'phone' : 'desktop')
    await page.getByTitle('切换外观').click()
    await page.locator('html.dark').waitFor()
    await snap(phone ? 'phone-dark' : 'desktop-dark')
    await page.getByTitle('切换外观').click()
    if (phone) {
      await verifyLink(link, site)
      await trigger.tap()
      await checkGroup()
      await link.waitFor({ state: 'hidden' })
      await snap('group-phone')
      await verifyLink(feedback, invite)
      await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', { value: undefined }))
      await copy.tap()
      const fallback = page.locator('.el-message-box:visible')
      await fallback.getByText('请手动复制').waitFor()
      await fallback.getByText(invite, { exact: true }).waitFor()
      await fallback.getByText('知道了').tap()
      await fallback.waitFor({ state: 'hidden' })
      if (!(await panel.isVisible())) await trigger.tap()
      for (const [width, height] of [
        [320, 568],
        [375, 667],
        [844, 390],
        [390, 844],
      ]) {
        await page.setViewportSize({ width, height })
        await checkGroup()
        await inBounds()
      }
      await open.tap()
      await panel.waitFor({ state: 'hidden' })
      await link.waitFor()
      await page.getByRole('navigation', { name: '快捷导航' }).getByText('好友').tap()
      await page.waitForURL('**/#/friends')
      await promo.waitFor({ state: 'hidden' })
      await open.waitFor()
      await page.getByRole('button', { name: '菜单', exact: true }).tap()
      await promo.waitFor({ state: 'hidden' })
      await page.getByRole('button', { name: '关闭菜单' }).tap()
      await open.waitFor()
      assert.deepEqual(external, [])
      console.log('WebKit 手机端反馈群和代充跳转、窄屏横屏、手动复制群链接和导航通过')
    } else {
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
      await open.waitFor()
      await inBounds()
      await page.evaluate(() => window.scrollTo(0, 0))
      await open.click()
      await link.waitFor()
      await page.context().grantPermissions(['clipboard-write', 'clipboard-read'], { origin: local })
      await trigger.press('Enter')
      await checkGroup()
      await link.waitFor()
      await snap('group-desktop')
      await copy.click()
      assert.equal(await page.evaluate(() => navigator.clipboard.readText()), invite)
      assert.deepEqual(external, [])
      await verifyLink(feedback, invite)
      await feedback.press('Escape')
      await panel.waitFor({ state: 'hidden' })
      assert.equal(await trigger.evaluate((el) => el === document.activeElement), true)
      await trigger.click()
      await checkGroup()
      await verifyLink(link, site)
      await panel.waitFor({ state: 'hidden' })
      await close.click()
      await open.waitFor()
      await page.reload()
      await open.waitFor()
      const drag = async (source, y) => {
        const box = await source.boundingBox()
        const x = box.x + box.width / 2
        await page.mouse.move(x, box.y + box.height / 2)
        await page.mouse.down()
        await page.mouse.move(x, y, { steps: 8 })
        await page.mouse.up()
        await inBounds()
      }
      await drag(open, 2)
      assert.ok((await open.boundingBox()).y < 110)
      await open.press('Enter')
      await link.waitFor()
      await drag(page.locator('.promo-handle'), 955)
      const lower = (await promo.boundingBox()).y
      assert.ok(lower > 650)
      await link.press('ArrowUp')
      await paint()
      const higher = (await promo.boundingBox()).y
      assert.ok(higher < lower - 40, '向上键未移动广告 ' + lower + ' -> ' + higher)
      await link.press('Escape')
      assert.equal(await open.evaluate((el) => el === document.activeElement), true)
      await open.click()
      await link.waitFor()
      await page.goto(local + '/#/groups')
      await open.waitFor()
      await page.getByRole('button', { name: '扫码登录个人 QQ' }).click()
      await page.locator('.qq-login:visible').waitFor()
      await promo.waitFor({ state: 'hidden' })
      await page.getByRole('button', { name: '取消' }).click()
      await open.waitFor()
      console.log('Chromium 复制、外链隔离、拖动、收起记忆、键盘操作和扫码弹窗通过')
    }
    await page.close()
  }
  assert.deepEqual(issues, [])
} finally {
  await desktop?.close()
  await mobile?.close()
  await shutdown()
}
