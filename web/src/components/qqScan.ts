import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, choose, confirm, loadAccounts, type Row } from '../state'

type Phase =
  | 'loading'
  | 'booting'
  | 'localSetup'
  | 'installing'
  | 'serverSetup'
  | 'setup'
  | 'otp'
  | 'preparing'
  | 'qr'
  | 'expired'
  | 'scanned'
  | 'offline'
  | 'confirm'
  | 'connecting'
  | 'connected'
  | 'failed'

type Instance = {
  id: string
  address: string
  saved: boolean
  managed: boolean
  preferred: boolean
  server?: boolean
  windows?: boolean
  component?: string
  issue?: string
  needs_install?: boolean
  setup_progress?: number | null
  setup_download?: { received: number; size: number; resumed: number; speed: number } | null
  setup_state?: 'available' | 'preparing' | 'confirming' | 'installing' | 'declined' | 'failed'
  bound_qq?: string
}

export function useQQScan() {
  const visible = ref(false)
  const phase = ref<Phase>('loading')
  const instances = ref<Instance[]>([])
  const source = ref('')
  const active = computed(() => instances.value.find((s) => s.id === source.value))
  const access = ref('')
  const code = ref('')
  const remember = ref(false)
  const resume = ref(true)
  const retention = ref('')
  const busy = ref(false)
  const error = ref('')
  const late = ref(false)
  const personal = ref<Row>({})
  const qr = ref('')
  const version = ref('')
  const target = ref<Row>()
  const expected = ref('')
  const synced = ref('')
  const step = computed(() =>
    phase.value === 'connected' ? 3 : ['confirm', 'connecting'].includes(phase.value) ? 2 : 1,
  )
  let generation = 0
  let scan = ''
  let next = 0
  let timeout = 0
  let began = 0
  let bootStarted = 0
  let displayedQR = false
  let queuedRefresh = 0
  let checkingSetup = 0

  function cancel(id: string) {
    if (id) void api('/napcat/cancel', 'POST', { scan: id }, true).catch(() => {})
  }
  function clear() {
    generation++
    window.clearTimeout(next)
    window.clearTimeout(timeout)
    cancel(scan)
    scan = ''
    access.value = code.value = qr.value = error.value = version.value = synced.value = ''
    remember.value = busy.value = late.value = false
    resume.value = true
    retention.value = ''
    displayedQR = false
    queuedRefresh = 0
    bootStarted = 0
    personal.value = {}
    began = 0
  }
  function close() {
    clear()
    visible.value = false
  }
  function fail(message: string) {
    clear()
    phase.value = 'failed'
    error.value = message
  }
  function instanceList() {
    const account = target.value
    return api<Instance[]>(
      '/napcat/instances' + (account ? '?account=' + account.id : ''),
      'GET',
      undefined,
      true,
    )
  }
  async function open(account?: Row, expectedQQ = '') {
    clear()
    visible.value = true
    target.value = account
    expected.value = expectedQQ || account?.qq || ''
    instances.value = []
    source.value = ''
    phase.value = 'loading'
    const run = generation
    try {
      const list = await instanceList()
      if (generation !== run) return
      instances.value = list
      const initial =
        list.find((s) => s.preferred) ||
        list.find((s) => expected.value && s.bound_qq === expected.value) ||
        list.find((s) => s.server && !s.bound_qq) ||
        list[0]
      if (!initial) return fail('未配置可用的 NapCat 实例。')
      await select(initial.id)
    } catch (e: any) {
      if (generation === run) fail(e.message)
    }
  }
  async function checkWindows(run: number): Promise<void> {
    if (run !== generation || document.hidden || checkingSetup === run) return
    window.clearTimeout(next)
    checkingSetup = run
    try {
      const list = await instanceList()
      if (run !== generation || document.hidden) return
      instances.value = list
      if (!active.value?.windows) return fail('本机登录环境已变更，请重新打开扫码登录。')
      if (!active.value.needs_install) return select(source.value)
      if (['declined', 'failed'].includes(active.value.setup_state || '')) {
        phase.value = 'localSetup'
        return
      }
      next = window.setTimeout(() => checkWindows(run), 1200)
    } catch (e: any) {
      if (run === generation) fail(e.message)
    } finally {
      if (checkingSetup === run) checkingSetup = 0
    }
  }
  async function prepareWindows() {
    const run = generation
    phase.value = 'installing'
    try {
      // Reopening the modal follows an in-flight install without requesting it again.
      if (['preparing', 'confirming', 'installing'].includes(active.value?.setup_state || '')) {
        await checkWindows(run)
        return
      }
      // The browser passes no URL, file or secret. Windows owns all approvals.
      const status = await api('/napcat/windows-setup', 'POST', {}, true)
      if (run !== generation || !active.value) return
      active.value.setup_state = status.state
      next = window.setTimeout(() => checkWindows(run), 800)
    } catch (e: any) {
      if (run === generation) fail(e.message)
    }
  }
  async function select(id: string) {
    clear()
    source.value = id
    if (active.value?.windows && active.value.needs_install && active.value.setup_state)
      return prepareWindows()
    if (active.value?.windows && active.value.issue) {
      phase.value = 'localSetup'
      return
    }
    if (
      !active.value?.server &&
      !active.value?.managed &&
      !active.value?.saved &&
      active.value?.address === 'host.docker.internal:6099'
    ) {
      phase.value = 'serverSetup'
      return
    }
    phase.value = 'setup'
    if (active.value?.saved || active.value?.managed) await start()
  }
  async function forget() {
    const previous = active.value
    if (!previous?.saved || busy.value) return
    if (
      !(await confirm(
        '将移除财宝记住的 NapCat 管理授权。当前 QQ 登录和已有消息连接会保留。',
        '忘记此授权',
      ))
    )
      return
    clear()
    const run = generation
    busy.value = true
    try {
      await api('/napcat/forget', 'POST', { source: previous.id }, true)
      if (generation !== run) return
      previous.saved = false
      phase.value = 'setup'
    } catch (e: any) {
      if (generation === run) fail(e.message)
    } finally {
      if (generation === run) busy.value = false
    }
  }
  async function start() {
    if (busy.value || !active.value) return
    const run = generation
    busy.value = true
    error.value = ''
    const authorized = active.value.saved || active.value.managed
    if (authorized && phase.value !== 'otp' && phase.value !== 'booting') phase.value = 'loading'
    try {
      const data = await api(
        '/napcat/start',
        'POST',
        {
          source: source.value,
          access: access.value.trim(),
          code: code.value,
          remember: remember.value,
          account: target.value?.id,
          expected_qq: expected.value || undefined,
        },
        true,
      )
      if (generation !== run) return cancel(data.scan)
      if (data.phase === 'booting') {
        bootStarted ||= Date.now()
        if (Date.now() - bootStarted > 90000)
          return fail(
            active.value?.windows
              ? '本机 QQ 尚未就绪。请检查个人 QQ 运行环境和本机端口。'
              : '服务器上的 QQ 尚未就绪，请检查登录服务的运行状态。',
          )
        phase.value = 'booting'
        next = window.setTimeout(() => start(), 3500)
        return
      }
      if (data.phase === 'otp') {
        phase.value = 'otp'
        return
      }
      if (remember.value && access.value) active.value.saved = true
      access.value = code.value = ''
      scan = data.scan
      version.value = data.version
      began = Date.now()
      phase.value = 'preparing'
      timeout = window.setTimeout(() => {
        if (generation === run) fail('本次登录窗口已超时，请重新打开并核对 QQ 登录状态。')
      }, data.ttl * 1000)
      void poll()
    } catch (e: any) {
      if (generation !== run) return
      code.value = ''
      if (authorized && phase.value !== 'otp') fail(e.message)
      else error.value = e.message
    } finally {
      if (generation === run) busy.value = false
    }
  }
  async function update(data: Row) {
    if (phase.value !== data.phase) began = Date.now()
    late.value = Date.now() - began > 18000
    phase.value = data.phase
    qr.value = document.hidden || data.phase !== 'qr' ? '' : data.qr
    if (qr.value) displayedQR = true
    if (['expired', 'offline'].includes(data.phase)) displayedQR = false
    if (data.qq) personal.value = data
    if (data.phase === 'confirm' && typeof data.resume === 'boolean' && !displayedQR)
      resume.value = data.resume
    if (data.phase === 'confirm' && data.auto_connect && displayedQR && !document.hidden) {
      busy.value = false
      return bind()
    }
    if (data.phase === 'connected') {
      window.clearTimeout(timeout)
      if (active.value?.server) {
        const run = generation
        busy.value = true
        try {
          const result = await api('/napcat/retention', 'POST', { scan, enabled: resume.value }, true)
          if (run !== generation) return
          retention.value = result.enabled
            ? active.value?.windows
              ? '下次启动财宝时将尝试恢复登录'
              : '服务器重启后将尝试恢复登录'
            : '已关闭重启后自动恢复'
        } catch (e: any) {
          if (run !== generation) return
          error.value = 'QQ 已连接，未确认重启后恢复设置。' + e.message
        } finally {
          if (run === generation) busy.value = false
        }
      }
      cancel(scan)
      scan = ''
      choose(data.account)
      void loadAccounts()
    } else if (!['expired', 'confirm'].includes(data.phase) && !document.hidden) {
      next = window.setTimeout(() => poll(), data.phase === 'connecting' ? 1100 : 2000)
    }
  }
  let polling = 0
  async function poll(refresh = false) {
    const run = generation
    if (!scan) return
    if (polling === run) {
      // The user may press refresh during a slow status request. Coalesce
      // clicks and recheck the result so an accepted scan is never reset.
      if (refresh && !busy.value) queuedRefresh = run
      return
    }
    window.clearTimeout(next)
    polling = run
    if (refresh) {
      busy.value = true
      qr.value = ''
      phase.value = 'preparing'
    }
    const ticket = scan
    try {
      const result = refresh
        ? await api('/napcat/refresh', 'POST', { scan: ticket }, true)
        : await api('/napcat/status?scan=' + encodeURIComponent(ticket), 'GET', undefined, true)
      if (generation === run && scan === ticket) await update(result)
    } catch (e: any) {
      if (generation === run && scan === ticket) fail(e.message)
    } finally {
      if (polling === run) polling = 0
      if (refresh && generation === run) busy.value = false
      if (queuedRefresh === run) {
        queuedRefresh = 0
        if (
          run === generation &&
          ticket === scan &&
          !document.hidden &&
          ['qr', 'preparing', 'expired', 'offline'].includes(phase.value)
        )
          void poll(true)
      }
    }
  }
  async function bind() {
    if (busy.value || !scan || phase.value !== 'confirm') return
    busy.value = true
    phase.value = 'connecting'
    began = Date.now()
    error.value = ''
    const run = generation
    try {
      const result = await api(
        '/napcat/bind',
        'POST',
        { scan, qq: personal.value.qq, migrate: personal.value.migration === true },
        true,
      )
      if (generation !== run) return
      await update(result)
      if (result.phase === 'connecting') void loadAccounts()
    } catch (e: any) {
      if (generation === run) fail(e.message)
    } finally {
      if (generation === run) busy.value = false
    }
  }
  async function sync() {
    const run = generation
    const id = personal.value.account
    if (!id || busy.value || synced.value) return
    busy.value = true
    error.value = ''
    try {
      const people = await api('/accounts/' + id + '/sync/user', 'POST', undefined, true)
      if (run !== generation) return
      const groups = await api('/accounts/' + id + '/sync/group', 'POST', undefined, true)
      if (run === generation)
        synced.value = '已同步 ' + people.count + ' 位好友和 ' + groups.count + ' 个群组'
    } catch (e: any) {
      if (run === generation) error.value = e.message
    } finally {
      if (run === generation) busy.value = false
    }
  }
  function visibility() {
    if (document.hidden) {
      qr.value = ''
      window.clearTimeout(next)
    } else if (visible.value && phase.value === 'installing') {
      void checkWindows(generation)
    } else if (visible.value && phase.value === 'booting' && !busy.value) {
      void start()
    } else if (scan && !busy.value && !['confirm', 'expired'].includes(phase.value)) {
      void poll()
    }
  }
  onMounted(() => document.addEventListener('visibilitychange', visibility))
  onBeforeUnmount(() => {
    document.removeEventListener('visibilitychange', visibility)
    clear()
  })
  return {
    visible,
    phase,
    active,
    instances,
    source,
    access,
    code,
    remember,
    resume,
    retention,
    busy,
    error,
    late,
    personal,
    qr,
    version,
    target,
    expected,
    synced,
    step,
    close,
    open,
    select,
    forget,
    start,
    poll,
    bind,
    sync,
  }
}
