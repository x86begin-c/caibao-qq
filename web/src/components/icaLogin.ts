import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, choose, loadAccounts, state, type Row } from '../state'

type Phase =
  'form' | 'preparing' | 'prompt' | 'authenticating' | 'device' | 'qr' | 'connected' | 'failed'
type Method = 'qr' | 'password'

export function useIcaLogin(onNapcat: (account?: Row, expected?: string) => void) {
  const visible = ref(false)
  const phase = ref<Phase>('form')
  const method = ref<Method>('qr')
  const localPassword = ref(false)
  const qq = ref(''),
    locked = ref(false),
    adopted = ref(false)
  const image = ref(''),
    remaining = ref(0),
    error = ref(''),
    reason = ref(''),
    direct = ref(false),
    windowsSetup = ref(false),
    serverScan = ref(false)
  const account = computed(() => state.accounts.find((a) => a.qq === qq.value))
  const replace = computed(() => Boolean(account.value && account.value.protocol !== 'icalingua'))
  const valid = computed(() => /^[1-9]\d{4,9}$/.test(qq.value) && Number(qq.value) <= 4294967295)
  const allowed = computed(
    () => valid.value && !account.value?.online && (!replace.value || adopted.value),
  )
  const guarded = computed(() => ['verify', 'protected', 'slider'].includes(reason.value))
  const canSwitch = computed(
    () => !account.value?.online && !guarded.value && !['mismatch', 'expired'].includes(reason.value),
  )
  const offerPassword = computed(
    () =>
      localPassword.value &&
      method.value === 'qr' &&
      allowed.value &&
      ['no_image', 'qr_error', 'image_invalid'].includes(reason.value),
  )
  let release: Promise<unknown> = Promise.resolve()
  let scan = '',
    generation = 0,
    timer = 0,
    handoff = false

  function cancel(token: string) {
    if (token) release = api('/icalingua/cancel', 'POST', { scan: token }, true).catch(() => {})
  }
  function clear() {
    ++generation
    clearTimeout(timer)
    cancel(scan)
    scan = image.value = error.value = ''
    remaining.value = 0
  }
  function close() {
    clear()
    visible.value = false
  }
  // Browser shutdown may interrupt a normal fetch. The server additionally
  // reaps abandoned local prompts when their owner stops checking status.
  function hide() {
    if (!visible.value || method.value !== 'password' || phase.value === 'connected') return
    if (scan) {
      void fetch('/api/icalingua/cancel', {
        method: 'POST',
        headers: { 'X-Caibao': '1', 'Content-Type': 'application/json' },
        body: JSON.stringify({ scan }),
        credentials: 'same-origin',
        keepalive: true,
      }).catch(() => {})
      scan = ''
    }
    close()
  }
  onMounted(() => window.addEventListener('pagehide', hide))
  onBeforeUnmount(() => {
    window.removeEventListener('pagehide', hide)
    clear()
  })
  function napcat() {
    handoff = true
    close()
  }
  async function afterClose() {
    if (!handoff) return
    handoff = false
    const current = generation
    await release
    if (current === generation) onNapcat(account.value, valid.value ? qq.value : '')
  }
  function form(mode: Method = 'qr') {
    clear()
    method.value = mode
    phase.value = 'form'
    reason.value = ''
  }
  async function open(a?: Row) {
    handoff = false
    form()
    direct.value = windowsSetup.value = serverScan.value = localPassword.value = false
    locked.value = !!a
    qq.value = a?.qq || ''
    adopted.value = false
    visible.value = true
    const current = generation
    // Fail closed, while leaving ordinary QR login available.
    const options = await api('/icalingua/options', 'GET', undefined, true).catch(() => null)
    if (current === generation) localPassword.value = options?.local_password === true
  }
  async function begin(mode: Method, fresh = false) {
    if (!allowed.value || (mode === 'password' && !localPassword.value)) return
    clear()
    const current = generation
    method.value = mode
    phase.value = mode === 'password' ? 'prompt' : 'preparing'
    reason.value = ''
    direct.value = false
    try {
      await release
      if (current !== generation) return
      const result = await api(
        '/icalingua/start',
        'POST',
        { qq: qq.value, replace: replace.value, fresh: fresh || locked.value, method: mode },
        true,
      )
      if (current !== generation) return cancel(result.scan)
      windowsSetup.value = !!result.windows_setup
      serverScan.value = result.server_scan === true
      localPassword.value = result.local_password === true
      scan = result.scan
      await poll(current)
    } catch (e: any) {
      fail(current, e.message)
    }
  }
  function imageFailed() {
    if (!visible.value || !['qr', 'device'].includes(phase.value) || !image.value) return
    if (phase.value === 'device') {
      reason.value = 'verify'
      return fail(generation, '设备验证图片无法显示，请在官方 QQ 内检查账号状态。')
    }
    reason.value = 'image_invalid'
    fail(generation, '二维码图片无法显示，请重新获取或使用 NapCat。')
  }
  function fail(current: number, message: string) {
    if (current !== generation) return
    clear()
    phase.value = reason.value === 'cancelled' ? 'form' : 'failed'
    error.value = message
  }
  async function continueDevice() {
    if (phase.value !== 'device' || !scan) return
    clearTimeout(timer)
    const current = ++generation
    phase.value = 'authenticating'
    image.value = ''
    try {
      await api('/icalingua/continue-device', 'POST', { scan }, true)
      if (current === generation) await poll(current)
    } catch (e: any) {
      if (current !== generation) return
      reason.value = 'verify'
      fail(current, e.message)
    }
  }
  async function poll(current: number) {
    try {
      const value = await api(
        '/icalingua/status?scan=' + encodeURIComponent(scan),
        'GET',
        undefined,
        true,
      )
      if (current !== generation) return
      if (value.qq !== qq.value) {
        reason.value = 'mismatch'
        return fail(current, '账号校验失败，请重新登录。')
      }
      direct.value = value.route === 'default'
      if (value.phase === 'failed') {
        reason.value = value.reason || ''
        return fail(current, value.error)
      }
      phase.value = value.phase
      image.value = value.image || ''
      remaining.value = value.remaining || 0
      if (value.phase === 'connected') {
        clearTimeout(timer)
        await loadAccounts()
        if (current === generation && state.accounts.some((a) => a.id === value.account))
          choose(value.account)
        return
      }
      timer = window.setTimeout(() => poll(current), 1200)
    } catch (e: any) {
      fail(current, e.message)
    }
  }
  return {
    visible,
    phase,
    method,
    localPassword,
    qq,
    locked,
    adopted,
    image,
    remaining,
    error,
    reason,
    direct,
    windowsSetup,
    serverScan,
    account,
    replace,
    valid,
    allowed,
    guarded,
    canSwitch,
    offerPassword,
    close,
    napcat,
    afterClose,
    form,
    open,
    begin,
    imageFailed,
    continueDevice,
  }
}
