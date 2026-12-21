import { computed, reactive, onMounted, onUnmounted, watch } from 'vue'
import { ElMessage, ElMessageBox, ElNotification } from 'element-plus'

export type Row = Record<string, any>
export type Target = { kind: 'user' | 'group'; qq: string; member?: string }
export const palettes = [
  { key: 'bay', label: '海湾蓝', color: '#3364ee' },
  { key: 'tide', label: '深海青', color: '#08776f' },
  { key: 'iris', label: '暮紫', color: '#7855ca' },
  { key: 'pine', label: '松绿', color: '#197966' },
]
export const state = reactive({
  user: null as Row | null,
  setup: false,
  ready: false,
  live: false,
  offline: !navigator.onLine,
  dark:
    localStorage.themeMode === 'system'
      ? matchMedia('(prefers-color-scheme: dark)').matches
      : localStorage.theme === 'dark',
  autoTheme: localStorage.themeMode === 'system',
  compact: localStorage.spacing === 'compact',
  palette: palettes.find((p) => p.key === localStorage.palette)?.key || 'bay',
  accounts: [] as Row[],
  aid: Number(localStorage.aid) || 0,
  pending: 0,
  unread: null as { count: number; through: number; last: number; attention?: number } | null,
  drawer: '',
  ticketKind: '',
  confirmation: '',
  events: {} as Record<string, number>,
  disconnected: false,
})
export const selected = computed(() => state.accounts.find((a) => a.id === state.aid))
export function directFriends(account?: Row) {
  return account?.protocol === 'icalingua' || account?.friend_applications === 'napcat'
}
export const isAdmin = computed(() => state.user?.role === 'admin')
export const canWrite = computed(() => !!state.user && state.user.role !== 'viewer')
export const roles: Row = { admin: '管理员', operator: '运营人员', viewer: '只读成员' }
export const stages: Row = {
  lead: '线索',
  interested: '有意向',
  following: '跟进中',
  won: '已成交',
  lost: '未转化',
}
export const consents: Row = {
  unknown: '待授权',
  allowed: '已授权',
  blocked: '拒绝联系',
  unsubscribed: '已退订',
}
export const statusNames: Row = {
  active: '运行中',
  running: '执行中',
  waiting: '待审核',
  paused: '已暂停',
  done: '已完成',
  cancelled: '已取消',
  sent: '发送成功',
  received: '已接收',
  sending: '发送中',
  failed: '失败',
  unknown: '待核实',
  pending: '待处理',
  success: '成功',
  rejected: '已拒绝',
  approved: '已处理',
  processing: '处理中',
}
export const triggers: Row = {
  schedule: '定时触发',
  friend_request: '收到好友申请',
  private: '收到好友消息',
  group: '收到群消息',
  join: '新成员入群',
  keyword: '关键词命中',
  webhook: '收到网站回调',
}
export const modes: Row = {
  now: '立即执行',
  once: '指定时间',
  daily: '每天',
  weekly: '每周',
  monthly: '每月',
  cron: 'Cron 表达式',
}
export const areas: Row = {
  audit: '操作审计',
  auth: '登录验证',
  system: '系统',
  connection: '账号连接',
  sync: '同步',
  consent: '授权',
  delivery: '发送',
  event: '事件',
  website: '网站',
  review: '审核',
  job: '任务',
  ai: 'AI 客服',
}
export const ticketTypes: Row = {
  add_friend: '添加群好友',
  join_group: '申请加群',
  friend_request: '好友申请',
  group_request: '加群请求',
  human: '转人工',
  invite: '邀请客户',
  favorite: '收藏与加群',
  follow: '跟进',
  notify: '管理员通知',
  review: '工作流审批',
}
export const sources: Row = {
  qq: 'QQ',
  job: '定时任务',
  manual: '人工',
  ai: 'AI 客服',
  flow: '工作流',
  welcome: '欢迎语',
}
export const ops: Row = {
  product: '商品查询',
  price: '商品价格',
  stock: '库存查询',
  order: '订单状态',
  consult: '客户咨询',
  custom: '自定义操作',
}
export function textStatus(v: string) {
  return statusNames[v] || consents[v] || stages[v] || v
}
export function tone(v: string) {
  return ['won', 'sent', 'success', 'received', 'online', 'allowed', 'done', 'approved'].includes(v)
    ? 'good'
    : ['blocked', 'unsubscribed', 'failed', 'error', 'rejected'].includes(v)
      ? 'bad'
      : ['paused', 'pending', 'warning', 'waiting', 'unknown'].includes(v)
        ? 'warn'
        : ['active', 'following', 'interested', 'running'].includes(v)
          ? 'blue'
          : 'neutral'
}
export function fmt(ts?: number, short = false) {
  if (!ts) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    ...(short ? {} : { year: 'numeric' }),
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: short ? undefined : '2-digit',
    hour12: false,
  }).format(ts * 1000)
}
export function stamp(ts?: number) {
  return ts
    ? new Intl.DateTimeFormat('zh-CN', {
        timeZone: 'Asia/Shanghai',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
      }).format(ts * 1000)
    : '—'
}
export function nameOf(a?: Row) {
  return a?.label || a?.nickname || a?.alias || a?.name || a?.qq || '未命名'
}
export function acct(id: number) {
  const a = state.accounts.find((a) => a.id === id)
  return a ? nameOf(a) : '全部账号'
}
export function avatar(qq: string, group = false) {
  return group
    ? 'https://p.qlogo.cn/gh/' + qq + '/' + qq + '/100/'
    : 'https://q1.qlogo.cn/g?b=qq&nk=' + qq + '&s=100'
}
// Hand off one selection within this tab only. Never put recipients in navigation history.
let broadcastDraft: { aid: number; targets: Target[] } | undefined
export function prepareBroadcast(aid: number, friends: Row[]) {
  broadcastDraft = { aid, targets: friends.map(({ qq }) => ({ kind: 'user', qq })) }
}
export function takeBroadcast() {
  const draft = broadcastDraft
  broadcastDraft = undefined
  if (draft?.aid === state.aid) return draft.targets
}
export function choose(aid: number) {
  if (aid !== state.aid) broadcastDraft = undefined
  state.aid = aid
  localStorage.aid = aid
}
export function base(aid = state.aid) {
  return '/accounts/' + aid
}
export function query(params: Row) {
  const q = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') q.set(k, String(v))
  })
  return '?' + q
}
let confirmationTimer = 0
export function ok(text = '已保存') {
  if (!window.matchMedia('(pointer: coarse), (max-width: 720px)').matches) {
    ElMessage.success(text)
    return
  }
  // Show one non-blocking confirmation when several steps are completed in succession.
  clearTimeout(confirmationTimer)
  state.confirmation = text
  confirmationTimer = window.setTimeout(() => (state.confirmation = ''), 2400)
}
export function warn(text: string) {
  ElMessage.warning(text)
}
export async function confirm(text: string, title = '确认操作') {
  return ElMessageBox.confirm(text, title, {
    confirmButtonText: '确认',
    cancelButtonText: '取消',
    type: 'warning',
    distinguishCancelAndClose: true,
  })
    .then(() => true)
    .catch(() => false)
}
// A response from before a network change does not establish that the new link works.
let networkGeneration = 0
let networkPaused = false
export class UnconfirmedOperation extends Error {}
export async function api<T = any>(path: string, method = 'GET', data?: any, quiet = false): Promise<T> {
  const generation = networkGeneration
  try {
    const file = data instanceof Blob
    const res = await fetch('/api' + path, {
      method,
      headers: { 'X-Caibao': '1', ...(data && !file ? { 'Content-Type': 'application/json' } : {}) },
      body: file ? data : data === undefined ? undefined : JSON.stringify(data),
      credentials: 'same-origin',
    })
    if (res.status === 401 && path != '/login') clearSession()
    if (!networkPaused && generation === networkGeneration) state.offline = false
    const json = await res.json().catch(() => {
      if (res.ok) throw new UnconfirmedOperation('未收到有效的后台响应，请先核对登录和操作记录')
      return null
    })
    if (!res.ok) {
      const message = json?.detail || '请求失败 · HTTP ' + res.status
      if (method !== 'GET' && (res.status >= 500 || res.status === 408))
        throw new UnconfirmedOperation(message)
      throw new Error(message)
    }
    return json
  } catch (e: any) {
    const network = e instanceof TypeError
    if (network && !navigator.onLine) state.offline = true
    const error = network
      ? new UnconfirmedOperation(
          method === 'GET'
            ? '网络连接中断，请检查后台服务'
            : '连接中断，操作结果未知。请先核对记录，避免重复提交',
        )
      : e
    if (!quiet)
      ElMessage.error({
        message: error.message,
        grouping: true,
      })
    throw error
  }
}
export async function loadAccounts() {
  state.accounts = await api('/accounts')
  if (!selected.value) choose(state.accounts[0]?.id || 0)
}
export async function refreshPending() {
  const d = await api('/tickets?status=pending&size=1', 'GET', undefined, true)
  state.pending = d.total
}
let readRequest = 0
export async function refreshUnread() {
  const request = ++readRequest
  if (!selected.value || !state.user) return
  const data = await api(base() + '/unread', 'GET', undefined, true)
  if (request === readRequest) state.unread = data
}
watch(
  [() => selected.value?.id, () => state.user?.id],
  () => {
    state.unread = null
    refreshUnread().catch(() => {})
  },
  { flush: 'sync' },
)
let ws: WebSocket | undefined
let lastLive = 0
let connectingAt = 0
let timer = 0
let liveTimer = 0
const lastAlert = new Map<string, number>()
let pendingTopics = new Set<string>()
function flush() {
  const topics = [...pendingTopics]
  pendingTopics.clear()
  liveTimer = 0
  if (!state.user) return
  topics.forEach((k) => (state.events[k] = (state.events[k] || 0) + 1))
  if (topics.includes('messages') || topics.includes('reads')) refreshUnread().catch(() => {})
  if (topics.includes('accounts')) loadAccounts().catch(() => {})
  if (topics.includes('tickets')) refreshPending().catch(() => {})
}
function connect() {
  if (networkPaused) return
  if (!state.user || ws?.readyState === WebSocket.OPEN || ws?.readyState === WebSocket.CONNECTING) return
  connectingAt = Date.now()
  const socket = new WebSocket(location.origin.replace(/^http/, 'ws') + '/api/live')
  ws = socket
  socket.onopen = () => {
    if (ws !== socket || !state.user) return
    lastLive = Date.now()
    state.live = true
    state.offline = false
    if (state.disconnected) {
      state.disconnected = false
      pendingTopics = new Set([
        'accounts',
        'contacts',
        'logs',
        'jobs',
        'messages',
        'tickets',
        'templates',
        'knowledge',
        'sessions',
      ])
      flush()
    }
  }
  socket.onmessage = (ev) => {
    if (ws !== socket || !state.user) return
    lastLive = Date.now()
    state.live = true
    state.offline = false
    const { topic, account, area, level, message } = JSON.parse(ev.data)
    if (topic === 'alert') {
      const key = String(account) + area
      if (Date.now() - (lastAlert.get(key) || 0) > 5000) {
        lastAlert.set(key, Date.now())
        ElNotification({
          type: level,
          title:
            (area === 'follow' ? '跟进提醒' : areas[area] || '系统提醒') +
            ' · ' +
            (account ? acct(account) : '控制台'),
          message,
          duration: 6500,
        })
      }
      return
    }
    if (topic !== 'ping') {
      pendingTopics.add(topic)
      if (!liveTimer) liveTimer = window.setTimeout(flush, 300)
    }
  }
  socket.onclose = (e) => {
    if (ws !== socket) return
    state.live = false
    state.disconnected = true
    if (!state.user) return
    if (e.code === 1008) {
      api('/session')
        .then((s) => {
          if (!s.user) clearSession()
        })
        .catch(() => {})
    }
    timer = window.setTimeout(connect, 3500)
  }
}
// iOS may suspend timers and sockets while the operator switches to QQ.
let resumedAt = 0
async function resume() {
  if (document.hidden || networkPaused || !state.user || Date.now() - resumedAt < 600) return
  resumedAt = Date.now()
  const id = state.user.id
  const generation = networkGeneration
  try {
    const current = await api('/session', 'GET', undefined, true)
    if (state.user?.id !== id || generation !== networkGeneration) return
    if (!current.user || current.user.id !== id || current.user.role !== state.user.role) {
      clearSession()
      return
    }
    // Safari may report both pageshow and online for one resume. Keep the in-flight handshake.
    if (ws?.readyState === WebSocket.CONNECTING && Date.now() - connectingAt < 10000) return
    if (!ws || ws.readyState !== WebSocket.OPEN || Date.now() - lastLive > 40000) {
      const old = ws
      ws = undefined
      old?.close()
      state.disconnected = true
      state.live = false
      clearTimeout(timer)
      connect()
    } else {
      state.live = true
      for (const topic of ['contacts', 'accounts', 'messages', 'jobs', 'tickets', 'logs', 'sessions'])
        pendingTopics.add(topic)
      flush()
    }
  } catch {
    if (generation !== networkGeneration || state.user?.id !== id) return
    state.live = false
    if (!ws) {
      clearTimeout(timer)
      timer = window.setTimeout(connect, 3500)
    }
  }
}
function foreground() {
  // iOS can skip the online event while the page is suspended in the background.
  if (!document.hidden && navigator.onLine && networkPaused) {
    networkPaused = false
    resumedAt = 0
  }
  resume()
}
document.addEventListener('visibilitychange', foreground)
window.addEventListener('offline', () => {
  networkGeneration++
  networkPaused = true
  state.live = false
  state.offline = true
  state.disconnected = true
  lastLive = 0
  connectingAt = 0
  clearTimeout(timer)
  clearTimeout(liveTimer)
  liveTimer = 0
  pendingTopics.clear()
  const previous = ws
  ws = undefined
  previous?.close()
})
window.addEventListener('online', () => {
  networkPaused = false
  resumedAt = 0
  resume()
})
window.addEventListener('pageshow', (e) => {
  if (e.persisted) foreground()
})
export function clearSession() {
  broadcastDraft = undefined
  clearTimeout(confirmationTimer)
  state.confirmation = ''
  state.user = null
  state.live = false
  state.accounts = []
  state.pending = 0
  state.drawer = ''
  clearTimeout(timer)
  clearTimeout(liveTimer)
  liveTimer = 0
  pendingTopics.clear()
  lastAlert.clear()
  const prev = ws
  ws = undefined
  prev?.close()
}
export async function boot() {
  const data = await api('/session')
  state.user = data.user
  state.setup = data.setup
  if (state.user) {
    await Promise.all([loadAccounts(), refreshPending()])
    if (!ws) connect()
  }
  state.ready = true
}
export function listen(topics: string[], fn: () => any, immediate = true, account = true) {
  const refresh = () => Promise.resolve(fn()).catch(() => {})
  if (immediate) onMounted(refresh)
  watch(() => [...(account ? [state.aid] : []), ...topics.map((k) => state.events[k] || 0)], refresh)
}
export function tickets(kind = '') {
  state.ticketKind = kind
  state.drawer = 'tickets'
}
export function randomKey() {
  return Array.from(crypto.getRandomValues(new Uint8Array(24)), (b) =>
    b.toString(16).padStart(2, '0'),
  ).join('')
}
export async function copy(value: string) {
  try {
    await navigator.clipboard.writeText(value)
    ok('已复制')
  } catch {
    await ElMessageBox.alert(value, '请手动复制', { confirmButtonText: '知道了' })
  }
}
export function download(name: string, content: string, type = 'application/json') {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
export function fileText(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  return file
}
export function printableSchedule(s: Row) {
  if (s.mode === 'once') return fmt(s.at)
  if (s.mode === 'cron') return s.cron
  const extra =
    s.mode === 'weekly' ? '一二三四五六日'[s.weekday] : s.mode === 'monthly' ? s.day + ' 日' : ''
  return modes[s.mode] + extra + (s.mode === 'now' ? '' : ' ' + s.time)
}
export function clone<T>(data: T): T {
  return JSON.parse(JSON.stringify(data))
}

export function compactScreen() {
  const media = window.matchMedia('(max-width: 700px)')
  const view = reactive({ small: media.matches })
  function update() {
    view.small = media.matches
  }
  onMounted(() => media.addEventListener('change', update))
  onUnmounted(() => media.removeEventListener('change', update))
  return computed(() => view.small)
}
