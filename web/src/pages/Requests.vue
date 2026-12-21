<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  Copy,
  Inbox,
  ListChecks,
  RefreshCw,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  UserRoundPlus,
  UsersRound,
  X,
  Clock3,
  MessageCircle,
  ChevronRight,
} from 'lucide-vue-next'
import {
  api,
  base,
  canWrite,
  choose,
  confirm,
  copy,
  fmt,
  isAdmin,
  listen,
  nameOf,
  ok,
  query,
  selected,
  directFriends,
  state,
  UnconfirmedOperation,
  warn,
  type Row,
} from '../state'
import GroupImport from '../components/GroupImport.vue'
import GroupFriends from '../components/GroupFriends.vue'
import FriendTasks from '../components/FriendTasks.vue'
import QQProfileLink from '../components/QQProfileLink.vue'
import RequestBatch from '../components/RequestBatch.vue'
import RequestRules from '../components/RequestRules.vue'
import BatchProgress from '../components/BatchProgress.vue'
import SubmitRequests from '../components/SubmitRequests.vue'
const transfer = ref<InstanceType<typeof GroupImport>>()
function visitImported(id: number) {
  choose(id)
  navigate('groups')
  if (id === aid) void load()
}
const submit = ref<InstanceType<typeof SubmitRequests>>()
const tasks = ref<InstanceType<typeof FriendTasks>>()
const router = useRouter(),
  route = useRoute()
const aid = state.aid,
  location = base(aid),
  endpoint = location + '/requests'
const members = ref<InstanceType<typeof GroupFriends>>(),
  batch = ref<InstanceType<typeof RequestBatch>>(),
  progress = ref<InstanceType<typeof BatchProgress>>()
const q = ref(''),
  term = ref(''),
  page = ref(1),
  busy = ref(false),
  failed = ref(false),
  loading = ref(false)
const list = ref<Row>({ items: [], total: 0 }),
  summary = ref<Row>({})
const selection = ref<Row[]>([])
let waitTimer = 0
const showFilters = ref(false)
const tab = computed(() =>
  ['groups', 'friends', ...(isAdmin.value ? ['rules'] : [])].includes(String(route.query.tab))
    ? String(route.query.tab)
    : 'review',
)
const review = computed(() => tab.value === 'review')
const friends = computed(() => tab.value === 'friends')
const tabs = computed(() => [
  {
    key: 'review',
    title: '收到的申请',
    icon: Inbox,
    count: (summary.value.friend_request || 0) + (summary.value.group_request || 0),
  },
  { key: 'friends', title: '添加好友', icon: UserRoundPlus, count: summary.value.add_friend },
  { key: 'groups', title: '申请加群', icon: UsersRound, count: summary.value.join_group },
  ...(isAdmin.value ? [{ key: 'rules', title: '自动规则', icon: SlidersHorizontal, count: 0 }] : []),
])
const states = computed<Row>(() =>
  review.value
    ? { pending: '待审核', unknown: '待核实', approved: '已通过', rejected: '已拒绝' }
    : {
        pending: '未完成',
        prepared: '待提交',
        ...(friends.value ? { question: '待答题', queued: '任务中' } : {}),
        ...(tab.value === 'groups' ? { manual: '待手工处理' } : {}),
        submitted: '待验证',
        uncertain: '待核实',
        failed: '提交失败',
        approved: '已核验',
        rejected: '已停止',
      },
)
const status = computed(() =>
  Object.hasOwn(states.value, String(route.query.status)) ? String(route.query.status) : 'pending',
)
const kind = computed(() =>
  review.value && ['friend_request', 'group_request'].includes(String(route.query.kind))
    ? String(route.query.kind)
    : '',
)
const filtered = computed(() => Boolean(kind.value || status.value !== 'pending'))
const filterHint = computed(() =>
  [
    kind.value === 'friend_request' ? '好友申请' : kind.value ? '入群申请' : '',
    states.value[status.value],
  ]
    .filter(Boolean)
    .join(' · '),
)
const nativeGroups = computed(
  () => tab.value === 'groups' && ['napcat', 'icalingua'].includes(selected.value?.group_applications),
)
const activeBatch = ref('')
const direct = computed(
  () => !review.value && (friends.value ? directFriends(selected.value) : nativeGroups.value),
)
const limit = computed(() => (direct.value ? (friends.value ? 10000 : 100) : 50))
const searching = ref(false)
const bulk = computed(
  () =>
    canWrite.value &&
    !searching.value &&
    (review.value
      ? status.value === 'pending'
      : direct.value && ['pending', 'prepared', 'manual'].includes(status.value)),
)
function selectable(t: Row) {
  return review.value
    ? t.reviewable
    : direct.value && t.status === 'pending' && t.subtype === 'prepared' && !t.blocked && !t.queued
}
const visibleRequests = computed<Row[]>(() => list.value.items.filter(selectable))
function submitted() {
  selection.value = []
  void load()
}
const allChecked = computed(
  () => !!visibleRequests.value.length && visibleRequests.value.every((t) => isChecked(t.id)),
)
const blocked = computed(() => selection.value.some((t) => t.blocked))
const prepared = computed<Row[]>(() =>
  list.value.items.filter(
    (t: Row) =>
      t.status === 'pending' &&
      !t.blocked &&
      !t.queued &&
      (t.subtype === 'question' || (!direct.value && t.subtype === 'prepared')),
  ),
)
const invited = ref<Row>()
const focus = ref<Row>(),
  reconciled = ref<Row>(),
  note = ref(''),
  decision = ref(true)
let sequence = 0,
  mounted = true,
  searchTimer = 0
onBeforeUnmount(() => {
  mounted = false
  sequence++
  clearTimeout(waitTimer)
  clearTimeout(searchTimer)
})
function valid() {
  return mounted && state.aid === aid && !!state.user
}
function navigate(key: string, filter?: string, value?: string) {
  if (busy.value) return
  const query: Record<string, string> = { tab: key }
  if (filter) {
    query.status = status.value
    if (kind.value) query.kind = kind.value
    query[filter] = value || ''
  }
  router.replace({ path: '/requests', query })
}
async function load() {
  if (!valid()) return
  const id = ++sequence
  loading.value = true
  try {
    const [d, s, batchState] = await Promise.all([
      tab.value === 'rules'
        ? Promise.resolve({ total: 0, items: [] })
        : api(
            endpoint +
              query({
                section: tab.value,
                q: term.value,
                status: status.value,
                kind: kind.value,
                page: page.value,
              }),
          ),
      api('/requests/summary' + query({ aid })),
      nativeGroups.value && canWrite.value
        ? api(endpoint + '/group-batch', 'GET', undefined, true).catch(() => null)
        : null,
    ])
    if (id !== sequence || !valid()) return
    failed.value = false
    summary.value = s
    clearTimeout(waitTimer)
    if (s.friend_wait?.until && !s.friend_wait.manual)
      waitTimer = window.setTimeout(
        load,
        Math.max(1000, s.friend_wait.until - s.friend_wait.server_ms + 500),
      )
    activeBatch.value = batchState?.phase || ''
    if (page.value > 1 && !d.items.length) {
      page.value = Math.max(1, Math.ceil(d.total / 20))
      return
    }
    list.value = d
    if (!busy.value)
      selection.value = selection.value.filter(
        (r) => !d.items.some((i: Row) => i.id === r.id && !selectable(i)),
      )
    if (focus.value && !prepared.value.some((t) => t.id === focus.value?.id)) focus.value = undefined
  } catch {
    if (id === sequence) failed.value = true
  } finally {
    if (id === sequence) loading.value = false
  }
}
listen(['tickets', 'contacts'], () => {
  if (!busy.value) return load()
})
function reset() {
  clearTimeout(searchTimer)
  searching.value = false
  term.value = q.value = ''
  page.value = 1
  selection.value = []
  focus.value = undefined
  list.value = { items: [], total: 0 }
  load()
}
watch(
  () => route.fullPath,
  () => {
    if (route.path === '/requests') reset()
  },
)
watch(page, load)
function search(immediate = false) {
  clearTimeout(searchTimer)
  searching.value = true
  selection.value = []
  searchTimer = window.setTimeout(
    () => {
      term.value = q.value.trim()
      list.value = { items: [], total: 0 }
      searching.value = false
      if (page.value !== 1) page.value = 1
      else load()
    },
    immediate ? 0 : 300,
  )
}
function isChecked(id: number) {
  return selection.value.some((t) => t.id === id)
}
function toggle(t: Row) {
  if (!selectable(t) || busy.value) return
  if (isChecked(t.id)) selection.value = selection.value.filter((i) => i.id !== t.id)
  else if (selection.value.length < limit.value) selection.value.push(t)
  else warn('每批最多 ' + limit.value + ' 条，请先处理当前选择')
}
function flip() {
  const others = selection.value.filter((t) => !visibleRequests.value.some((v) => v.id === t.id))
  if (allChecked.value) selection.value = others
  else if (others.length + visibleRequests.value.length <= limit.value)
    selection.value = others.concat(visibleRequests.value)
  else warn('每批最多 ' + limit.value + ' 条，请先处理当前选择')
}
async function pickAllFriends() {
  if (!friends.value || !bulk.value || busy.value || !valid()) return
  const url = route.fullPath
  const filter = term.value
  const found = new Map<number, Row>()
  busy.value = true
  try {
    let total = 0
    for (let n = 1; ; n++) {
      const data = await api(
        endpoint + query({ section: 'friends', status: 'prepared', q: filter, page: n, size: 100 }),
      )
      if (!valid() || url !== route.fullPath || filter !== term.value || !bulk.value) return
      if (n === 1) total = data.total
      if (data.total !== total || total > limit.value)
        return warn('名单已变化或过长，请刷新后缩小筛选范围')
      for (const row of data.items) found.set(row.id, row)
      if (n * 100 >= total) break
    }
    if (found.size !== total) return warn('名单在选择时有变化，请刷新后再试')
    selection.value = [...found.values()].filter(selectable)
    if (!selection.value.length) warn('没有符合条件的待提交好友')
  } finally {
    busy.value = false
  }
}
function title(t: Row) {
  return t.kind === 'join_group' ? t.group_name || '群 ' + t.group : t.name || 'QQ ' + t.qq
}
function itemLabel(t: Row) {
  return t.kind === 'group_request'
    ? t.subtype === 'invite'
      ? '邀请本人入群'
      : '入群申请'
    : t.kind === 'friend_request'
      ? '好友申请'
      : t.kind === 'join_group'
        ? '申请加群'
        : t.group
          ? '群好友'
          : '按号添加'
}
function label(t: Row) {
  if (t.queued) return '任务中'
  if (t.status === 'pending')
    return review.value
      ? '待审核'
      : t.subtype === 'sending'
        ? '提交中'
        : states.value[t.subtype] || '待提交'
  return states.value[t.status] || '处理中'
}
async function approve(yes: boolean, one?: Row) {
  const rows = one ? [one] : selection.value.slice()
  if (busy.value || !rows.length || !valid()) return
  const action = yes ? '通过' : '拒绝'
  const group = rows.filter((i) => i.kind === 'group_request').length
  const description = one
    ? title(one) + (one.group ? ' · 群 ' + one.group : '')
    : '好友申请 ' + (rows.length - group) + ' 条，入群申请 ' + group + ' 条'
  if (
    !(await confirm(
      '将由 QQ ' +
        selected.value?.qq +
        ' ' +
        action +
        '以下申请。' +
        description +
        '。' +
        (yes ? '通过申请不会开通消息授权。' : '拒绝后无法在这里撤销。'),
      action + ' ' + rows.length + ' 条申请',
    ))
  )
    return
  if (!valid()) return
  busy.value = true
  try {
    await progress.value?.run(
      action + '申请',
      rows,
      (t) => title(t) + ' · ' + itemLabel(t),
      async (t) => {
        const result = await api(
          endpoint + '/review',
          'POST',
          { ids: [t.id], approve: yes, note: '' },
          true,
        )
        const row = result.items[0]
        if (!row || row.state === 'unknown')
          throw new UnconfirmedOperation(row?.reason || '未收到审批结果，请先核实')
        if (!['approved', 'rejected'].includes(row.state)) throw Error(row.reason)
        return 'QQ 已返回成功回执'
      },
    )
    selection.value = []
  } finally {
    busy.value = false
    load()
  }
}
async function invitation(approve: boolean) {
  const t = invited.value
  if (!t || busy.value || !valid()) return
  const action = approve ? '加入群聊' : '拒绝邀请'
  if (
    !(await confirm(
      `QQ ${selected.value?.qq} 将${approve ? '加入群 ' + t.group : '拒绝加入群 ' + t.group}，邀请人 QQ ${t.qq}。`,
      action,
    )) ||
    !valid()
  )
    return
  busy.value = true
  try {
    await api('/tickets/' + t.id, 'POST', { approve, note: '人工审核入群邀请' })
    ok(approve ? 'QQ 已确认接受邀请' : 'QQ 已确认拒绝邀请')
  } finally {
    invited.value = undefined
    busy.value = false
    load()
  }
}
async function sync() {
  if (busy.value || !valid()) return
  busy.value = true
  try {
    const data = await api(location + '/sync/' + (friends.value ? 'user' : 'group'), 'POST')
    ok('名单已同步，本次核验 ' + data.confirmed + ' 条')
  } finally {
    busy.value = false
    load()
  }
}
const receipts = ref<Record<number, string>>({})
async function receipt(t: Row) {
  if (!valid() || busy.value || !canWrite.value) return
  busy.value = true
  try {
    const result = await api(endpoint + '/' + t.id + '/friend-receipt', 'POST')
    if (!valid() || result.id !== t.id) return
    receipts.value[t.id] = result.reason
    if (result.state === 'outgoing') ok(result.reason)
    else warn(result.reason)
    await load()
  } finally {
    busy.value = false
  }
}
const rechecking = ref<Row>()
const retryMessage = ref('')
function openRecheck(row: Row) {
  retryMessage.value = row.body
  rechecking.value = row
}
async function recheck() {
  const old = rechecking.value
  if (!old || busy.value || !valid() || old.account !== state.aid) return
  busy.value = true
  try {
    const row = await api(base() + '/requests/group-batch/recheck', 'POST', {
      id: old.id,
      group: old.group,
      verification: retryMessage.value.trim(),
    })
    rechecking.value = undefined
    if (valid() && old.account === state.aid) {
      submitted()
      submit.value?.open([row])
    }
  } finally {
    busy.value = false
  }
}
async function checkQuestion(t: Row) {
  if (!valid() || busy.value || t.account !== aid) return
  busy.value = true
  try {
    const r = await api(endpoint + '/' + t.id + '/friend-check', 'POST')
    if (!valid()) return
    if (r.code === 'friend_question') return warn('对方仍要求答题，请在 QQ 作答')
    if (![0, 1].includes(r.rule)) return warn(r.reason || '未能核对验证方式')
    focus.value = undefined
    ok('对方已无需答题，记录已回到待提交列表')
    await load()
  } finally {
    busy.value = false
  }
}
async function handoff(t: Row, action: 'submitted' | 'cancel' | 'consent', next = false) {
  if (!valid() || busy.value) return
  const msg =
    action === 'submitted'
      ? '请确认已在 QQ 提交 ' + (t.qq || t.group) + ' 的申请。此处只登记进度。'
      : action === 'consent'
        ? '请确认对方已经单独同意人工私聊。群发和自动回复保持关闭。'
        : '将停止跟进这条申请。已在 QQ 提交的请求无法从这里撤回。'
  if (!(await confirm(msg)) || !valid()) return
  busy.value = true
  try {
    const url = '/tickets/' + t.id
    if (action === 'cancel') await api(url, 'POST', { approve: false, note: '停止跟进' })
    else await api(url + (action === 'consent' ? '/manual-consent' : '/submitted'), 'POST')
    ok(
      action === 'submitted'
        ? '已登记提交，等待 QQ 核验'
        : action === 'consent'
          ? '已登记人工私聊许可'
          : '已停止跟进',
    )
    focus.value = undefined
    if (action === 'consent') {
      chat(t)
      return
    }
    await load()
    if (next && valid()) focus.value = prepared.value.find((r) => r.id !== t.id)
  } finally {
    busy.value = false
  }
}
function chat(t: Row) {
  choose(t.account)
  router.push({ path: '/messages', query: { target: t.qq, kind: 'user' } })
}
function showReconcile(t: Row) {
  note.value = ''
  decision.value = true
  reconciled.value = t
}
async function reconcile() {
  const t = reconciled.value
  if (!valid() || busy.value || !t || !note.value.trim()) return
  busy.value = true
  try {
    await api(endpoint + '/' + t.id + '/reconcile', 'POST', {
      approve: decision.value,
      note: note.value,
    })
    reconciled.value = undefined
    ok('已记录 QQ 核实结果')
  } finally {
    busy.value = false
    load()
  }
}
function startGroups() {
  if (nativeGroups.value && ['checking', 'sending'].includes(activeBatch.value)) {
    submit.value?.resumeGroups()
    return
  }
  if (tab.value !== 'groups' || status.value !== 'pending') navigate('groups')
  batch.value?.show()
}
function startBulk() {
  const task = Number(route.query.task)
  if (friends.value && Number.isSafeInteger(task) && task > 0) tasks.value?.open(task)
  if (route.query.start === 'import') transfer.value?.show(undefined, aid)
  if (route.query.start === 'groups') batch.value?.show()
  if (route.query.start === 'friends') members.value?.show(undefined, true)
  if (route.query.start) navigate(tab.value)
}
onMounted(() => {
  if (canWrite.value) startBulk()
})
watch(
  () => [route.query.start, route.query.task],
  () => {
    if (route.path === '/requests' && canWrite.value) startBulk()
  },
  { flush: 'post' },
)
function viewRules() {
  navigate('rules')
}
</script>

<template>
  <Heading
    class="request-heading"
    :class="{ actionsOnly: canWrite }"
    :note="'当前账号 · ' + nameOf(selected) + '  ' + (selected?.qq || '')"
  >
    <template v-if="canWrite">
      <el-button :icon="UsersRound" :disabled="busy" @click="startGroups">
        {{ selected?.group_applications === 'manual' ? '批量登记群号' : '批量申请加群' }}
      </el-button>
      <el-button
        type="primary"
        :icon="UserRoundPlus"
        :disabled="busy"
        @click="members?.show(undefined, true)"
      >
        批量添加好友
      </el-button>
    </template>
  </Heading>
  <nav class="inbox-tabs" aria-label="申请类型">
    <button
      v-for="t in tabs"
      :key="t.key"
      :aria-current="t.key === tab ? 'page' : undefined"
      :disabled="busy"
      @click="navigate(t.key)"
    >
      <component :is="t.icon" :size="17" />
      <span>{{ t.title }}</span>
      <small v-if="t.count">{{ t.count > 99 ? '99+' : t.count }}</small>
    </button>
  </nav>
  <div v-if="failed" class="note amber between failure" role="alert">
    加载失败，请核对网络后重试。
    <el-button :icon="RefreshCw" @click="load">重试</el-button>
  </div>
  <RequestRules :aid="aid" v-if="tab === 'rules' && isAdmin" />
  <template v-else>
    <div class="inbox-strip" v-if="!review">
      <span class="strip-icon"><ListChecks :size="22" /></span>
      <div class="flex">
        <b v-if="nativeGroups">
          {{ selected?.protocol === 'icalingua' ? 'Icalingua++' : '个人 QQ' }} · 批量申请入群
        </b>
        <b v-else-if="direct">
          {{ selected?.protocol === 'icalingua' ? 'Icalingua++' : 'NapCat' }} ·
          {{ friends ? '批量添加好友' : '申请入群' }}
        </b>
        <b v-else>{{ friends ? 'NapCat · 按 QQ 号或群成员查找' : '仅连接了 OneBot，当前可登记群号' }}</b>
        <p v-if="nativeGroups">
          勾选群号并确认后，财宝会在后台逐条提交。收到入群通知或同步群名单后自动核验。
        </p>
        <p v-else-if="friends && direct && selected?.protocol === 'napcat'">
          可搜索 QQ 号或选择群友，无需同群。勾选并确认后由服务器 QQ
          逐条提交。“待核实”表示尚未证实发出。点“核对发送记录”只查询，不会重发。送达情况以对方的“新朋友”为准。
        </p>
        <p v-else-if="friends && !direct">
          搜号无需同群。当前实例未接入直接申请，请在 QQ 客户端发送。想在财宝批量添加好友，请选择
          Icalingua++ 登录。
        </p>
        <p v-else-if="!direct && !friends">
          用财宝扫码配对个人 QQ 后，可勾选已有群号并直接提交。无需重新录入。
        </p>
        <p v-else>
          {{ direct ? '勾选待提交记录，确认后逐条发送。等待' : '登记后等待'
          }}{{ friends ? '新增好友' : '本人入群' }}通知，也可主动同步核验。{{
            friends ? '好友通过后仍需单独确认私聊许可。' : ''
          }}
        </p>
      </div>
      <div class="actions" v-if="canWrite">
        <el-button v-if="friends" :icon="UserRoundPlus" type="primary" @click="batch?.showNumbers()">
          按 QQ 号搜索
        </el-button>
        <el-button
          v-if="!direct && !friends && isAdmin"
          type="primary"
          @click="router.push('/accounts?new=1')"
        >
          扫码配对
        </el-button>
        <el-button
          v-if="canWrite && tab === 'groups'"
          :disabled="busy"
          @click="transfer?.show(undefined, aid)"
        >
          从其他账号导入群聊
        </el-button>
        <el-button v-if="nativeGroups && activeBatch" :icon="ListChecks" @click="submit?.resumeGroups()">
          {{
            ['checking', 'sending'].includes(activeBatch)
              ? '查看进度'
              : activeBatch === 'ready'
                ? '继续核对'
                : '最近批次'
          }}
        </el-button>
        <el-button v-if="friends && canWrite" :icon="ListChecks" @click="tasks?.open()">
          添加任务
        </el-button>
        <el-button :icon="RefreshCw" :loading="busy" @click="sync">同步核验</el-button>
        <el-button
          v-if="prepared.length && !direct"
          type="primary"
          :icon="ArrowRight"
          @click="focus = prepared[0]"
        >
          逐项处理
        </el-button>
      </div>
    </div>
    <button
      v-if="review && summary.unknown && status !== 'unknown'"
      class="between note amber failure"
      @click="navigate('review', 'status', 'unknown')"
    >
      <span>{{ summary.unknown }} 条审批未收到确定回执，请在 QQ 核实</span>
      <ChevronRight :size="16" />
    </button>
    <button
      v-if="friends && canWrite && summary.friend_wait"
      class="between note amber failure"
      @click="tasks?.open(summary.friend_wait.manual || summary.friend_wait.active || 0)"
    >
      <span v-if="summary.friend_wait.manual">
        添加任务 #{{ summary.friend_wait.manual }} 累计 3 次收到 170，已暂停 · 手动重试
      </span>
      <span v-else>
        QQ 返回 170，等待 2 小时 · {{ fmt(summary.friend_wait.until / 1000) }}
        {{ summary.friend_wait.active ? '起按原名单继续' : '等待结束' }}
      </span>
      <ChevronRight :size="16" />
    </button>
    <button
      v-if="friends && summary.question && status !== 'question'"
      class="between note amber failure"
      @click="navigate('friends', 'status', 'question')"
    >
      <span>待答题 {{ summary.question }} 人 · 已跳过，查看名单</span>
      <ChevronRight :size="16" />
    </button>
    <div v-if="friends && status === 'question'" class="note amber failure">
      这些好友需要回答验证问题，申请尚未发出。在 QQ 作答后可回来登记提交或同步核验。
    </div>
    <button
      v-if="tab === 'groups' && summary.manual_groups && status !== 'manual'"
      class="between note amber failure"
      @click="navigate('groups', 'status', 'manual')"
    >
      <span>待手工处理 {{ summary.manual_groups }} 个群 · 查看问题与失败原因</span>
      <ChevronRight :size="16" />
    </button>
    <div v-if="tab === 'groups' && status === 'manual'" class="note amber failure">
      逐群核对，填写答案后再确认。已受理和回执不明的申请请先同步核验。
    </div>
    <section class="panel request-board">
      <div class="toolbar" :class="{ expanded: showFilters }">
        <div class="actions">
          <el-input
            v-model="q"
            clearable
            class="inbox-search"
            :prefix-icon="Search"
            placeholder="搜索名称、QQ、群号或验证语"
            aria-label="搜索申请"
            @input="search()"
            @keyup.enter="search(true)"
          />
          <button
            class="filter-switch"
            :class="{ active: filtered || showFilters }"
            :aria-expanded="showFilters"
            @click="showFilters = !showFilters"
            aria-label="切换申请筛选"
          >
            <SlidersHorizontal :size="17" />
            <span>筛选</span>
          </button>
          <el-select
            v-if="review"
            aria-label="申请来源"
            :model-value="kind"
            placeholder="所有类型"
            @change="(v: string) => navigate('review', 'kind', v)"
          >
            <el-option value="" label="所有类型" />
            <el-option value="friend_request" label="好友申请" />
            <el-option value="group_request" label="入群申请" />
          </el-select>
          <el-select
            aria-label="申请进度"
            :model-value="status"
            @change="(v: string) => navigate(tab, 'status', v)"
          >
            <el-option v-for="(s, k) in states" :key="k" :value="k" :label="s" />
          </el-select>
        </div>
        <div class="row">
          <button class="text-link filter-reset" v-if="filtered" @click="navigate(tab)">
            {{ filterHint }}
            <X :size="13" />
          </button>
          <small class="muted">共 {{ list.total }} 条</small>
          <el-button text :icon="RefreshCw" :loading="loading" aria-label="刷新申请" @click="load" />
        </div>
      </div>
      <div
        v-if="bulk && (visibleRequests.length || selection.length || (friends && list.total > 20))"
        class="strip between"
        :class="{ choosing: selection.length }"
      >
        <div class="row">
          <el-checkbox
            :model-value="allChecked"
            :indeterminate="!allChecked && visibleRequests.some((t) => isChecked(t.id))"
            :disabled="!visibleRequests.length || busy"
            @change="flip"
          >
            {{ direct ? '本页可提交' : '本页可审核' }}
          </el-checkbox>
          <button v-if="friends" class="text-link" :disabled="busy" @click="pickAllFriends">
            跨页全选
          </button>
          <span>
            已选
            <b>{{ selection.length }}</b>
            <template v-if="!friends">/ {{ limit }}</template>
          </span>
          <button v-if="selection.length" class="text-link" @click="selection = []">清空</button>
        </div>
        <div class="actions">
          <button v-if="selection.length" class="text-link selected-num" @click="selection = []">
            已选 {{ selection.length }}
            <X :size="14" />
          </button>
          <el-button
            v-if="direct"
            size="small"
            type="primary"
            :disabled="!selection.length || busy || !selected?.online"
            :icon="Check"
            @click="submit?.open(selection)"
          >
            提交所选
          </el-button>
          <template v-else>
            <el-button
              size="small"
              :disabled="!selection.length || busy"
              :icon="X"
              @click="approve(false)"
            >
              批量拒绝
            </el-button>
            <el-button
              size="small"
              type="primary"
              :disabled="!selection.length || blocked || busy"
              :icon="Check"
              @click="approve(true)"
            >
              批量通过
            </el-button>
          </template>
        </div>
      </div>
      <p v-if="blocked" class="blocked warn">已选名单包含拒绝联系或退订的申请人，请先取消勾选。</p>
      <el-skeleton v-if="loading && !list.items.length" animated :rows="4" class="pad" />
      <Empty
        v-else-if="!list.total && !failed"
        :icon="review ? Inbox : friends ? UserRoundPlus : UsersRound"
        :title="
          term
            ? '没有匹配的申请'
            : review && status === 'pending'
              ? '申请已处理完毕'
              : '暂无' + states[status] + '记录'
        "
        :note="
          term
            ? '换个关键词或清除筛选。'
            : review
              ? '好友申请与入群申请会随 QQ 事件实时更新。'
              : '只有 QQ 通知和同步名单可以确认通过。'
        "
      >
        <el-button
          v-if="term"
          @click="
            () => {
              q = ''
              search(true)
            }
          "
        >
          清除搜索
        </el-button>
        <el-button v-else-if="review && isAdmin" :icon="SlidersHorizontal" @click="viewRules">
          设置自动规则
        </el-button>
        <el-button
          v-else-if="!review && canWrite"
          @click="friends ? members?.show(undefined, true) : batch?.show()"
        >
          {{ friends ? '从群内选择成员' : '导入群号' }}
        </el-button>
      </Empty>
      <article v-for="t in list.items" :key="t.id" :class="{ picked: isChecked(t.id) }">
        <el-checkbox
          v-if="bulk"
          :model-value="isChecked(t.id)"
          :disabled="!selectable(t) || busy"
          :aria-label="'选择申请 ' + t.id"
          @change="toggle(t)"
        />
        <Face :qq="t.qq || t.group" :name="title(t)" :group="!t.qq" :size="40" />
        <div class="flex details">
          <div class="inline">
            <b class="clamp">{{ title(t) }}</b>
            <span class="kind" v-if="review">{{ itemLabel(t) }}</span>
            <Badge :value="t.status" :label="label(t)" />
            <span v-if="t.blocked" class="danger">已拒绝联系</span>
          </div>
          <div class="inline muted byline">
            <span v-if="t.name">QQ {{ t.qq }}</span>
            <span v-if="t.kind === 'add_friend' && !t.group">按 QQ 号添加</span>
            <span v-if="t.group && (t.qq || t.group_name)">
              {{ t.group_name || '群' }} {{ t.group }}
            </span>
            <span>
              <Clock3 :size="12" />
              {{ fmt(t.created, true) }}
            </span>
          </div>
          <p v-if="t.body" class="break reason">{{ t.body }}</p>
          <p class="break outcome" v-if="t.result || t.handled">
            {{ t.actor }} {{ t.result }} {{ t.handled ? fmt(t.handled, true) : '' }}
          </p>
          <p
            v-if="t.status === 'pending' && receipts[t.id] && receipts[t.id] !== t.result"
            class="break outcome"
          >
            {{ receipts[t.id] }}
          </p>
        </div>
        <div v-if="canWrite" class="actions">
          <template v-if="t.status === 'pending'">
            <template v-if="review">
              <template v-if="t.reviewable">
                <el-button :disabled="busy" @click="approve(false, t)">拒绝</el-button>
                <el-button :disabled="busy || t.blocked" type="primary" @click="approve(true, t)">
                  通过
                </el-button>
              </template>
              <el-button
                v-else-if="t.kind === 'group_request' && t.subtype === 'invite'"
                :icon="ArrowUpRight"
                :disabled="busy"
                @click="invited = t"
              >
                单独审核
              </el-button>
              <span v-else class="muted">请在 QQ 核实</span>
            </template>
            <template v-else>
              <el-button
                link
                :disabled="busy || t.queued || t.subtype === 'sending'"
                @click="handoff(t, 'cancel')"
              >
                停止跟进
              </el-button>
              <el-button :icon="Copy" @click="copy(t.qq || t.group)">
                {{ friends ? '复制 QQ' : '复制群号' }}
              </el-button>
              <el-button
                v-if="
                  friends &&
                  selected?.friend_applications === 'napcat' &&
                  ['submitted', 'uncertain'].includes(t.subtype)
                "
                :disabled="busy || !selected?.online"
                @click="receipt(t)"
              >
                核对发送记录
              </el-button>
              <el-button
                v-if="nativeGroups && t.subtype === 'failed'"
                type="primary"
                :disabled="t.blocked || busy || !selected?.online"
                @click="openRecheck(t)"
              >
                手工重新申请
              </el-button>
              <el-button v-else-if="t.queued" :disabled="busy" @click="tasks?.open()">
                查看任务
              </el-button>
              <el-button
                v-else-if="friends && t.subtype === 'question'"
                type="primary"
                :disabled="busy || t.blocked"
                @click="focus = t"
              >
                去 QQ 作答
              </el-button>
              <el-button
                v-else-if="direct && t.subtype === 'prepared'"
                type="primary"
                :disabled="t.blocked || busy || !selected?.online"
                @click="submit?.open([t])"
              >
                {{ nativeGroups && t.result ? '手工核对' : '提交申请' }}
              </el-button>
              <el-button
                v-else-if="t.subtype === 'prepared'"
                :disabled="busy || t.blocked"
                type="primary"
                @click="focus = t"
              >
                去处理
              </el-button>
            </template>
          </template>
          <template v-if="friends && t.status === 'approved'">
            <el-button v-if="t.can_chat" type="primary" :icon="MessageCircle" @click="chat(t)">
              去私聊
            </el-button>
            <el-button
              v-else-if="isAdmin && t.listed && t.consent === 'unknown'"
              :icon="ShieldCheck"
              @click="handoff(t, 'consent')"
            >
              登记私聊许可
            </el-button>
          </template>
          <el-button v-if="t.status === 'unknown'" @click="showReconcile(t)">核实结果</el-button>
        </div>
      </article>
      <Pager v-model="page" :total="list.total" :size="20" />
    </section>
  </template>
  <el-dialog
    :model-value="!!rechecking"
    title="手工重新申请"
    width="450px"
    :close-on-click-modal="false"
    @close="rechecking = undefined"
    append-to-body
  >
    <div class="stack" v-if="rechecking">
      <b>群 {{ rechecking.group }}</b>
      <p class="break">{{ rechecking.result }}</p>
      <el-input v-model="retryMessage" type="textarea" maxlength="100" placeholder="验证消息" />
      <p class="note">将保留原失败记录并新建待提交申请。下一步重新核对群要求，填写答案后另行确认。</p>
    </div>
    <template #footer>
      <el-button @click="rechecking = undefined" :disabled="busy">取消</el-button>
      <el-button type="primary" :loading="busy" @click="recheck">重新核对要求</el-button>
    </template>
  </el-dialog>
  <GroupFriends v-if="canWrite" ref="members" />
  <FriendTasks v-if="canWrite" ref="tasks" @finished="submitted" />
  <GroupImport
    v-if="canWrite"
    ref="transfer"
    channel="qq"
    :accounts="state.accounts"
    @visit="visitImported"
    @saved="load"
  />
  <RequestBatch v-if="canWrite" ref="batch" @saved="load" @finished="submitted" />
  <SubmitRequests v-if="canWrite" ref="submit" @finished="submitted" />
  <BatchProgress ref="progress" />
  <el-dialog
    :model-value="!!invited"
    @close="invited = undefined"
    title="审核入群邀请"
    width="440px"
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    :show-close="!busy"
    append-to-body
  >
    <div class="stack" v-if="invited">
      <h3>{{ invited.group_name || '群聊' }} {{ invited.group }}</h3>
      <p>邀请人 QQ {{ invited.qq }} · 接收账号 {{ selected?.qq }}</p>
      <p class="hand-text break" v-if="invited.body">{{ invited.body }}</p>
      <p class="note" v-if="!invited.blocked">同意后，当前 QQ 将加入该群。群发和自动化仍需单独设置。</p>
      <p class="note amber" v-else>邀请人或群组已拒绝联系，不能接受邀请。</p>
    </div>
    <template #footer>
      <div class="actions end">
        <el-button :disabled="busy" @click="invited = undefined">稍后</el-button>
        <el-button :disabled="busy" @click="invitation(false)">拒绝邀请</el-button>
        <el-button type="primary" :loading="busy" :disabled="invited?.blocked" @click="invitation(true)">
          同意入群
        </el-button>
      </div>
    </template>
  </el-dialog>
  <el-dialog
    :model-value="!!focus"
    @close="focus = undefined"
    title="在 QQ 提交申请"
    width="460px"
    :close-on-click-modal="false"
    append-to-body
  >
    <div class="stack" v-if="focus">
      <div class="between">
        <div class="flex">
          <b class="clamp">{{ title(focus) }}</b>
          <p v-if="focus.qq">{{ focus.group ? '来自群 ' + focus.group : '按 QQ 号添加' }}</p>
        </div>
        <el-button :icon="Copy" @click="copy(focus.qq || focus.group)">
          复制{{ focus.qq ? ' QQ 号' : '群号' }}
        </el-button>
      </div>
      <div v-if="focus.body" class="hand-text">
        <div class="between">
          <b>验证消息</b>
          <el-button link :icon="Copy" @click="copy(focus.body)">复制</el-button>
        </div>
        <p class="break">{{ focus.body }}</p>
      </div>
      <div class="note">
        <div v-if="focus.qq">
          <QQProfileLink :qq="focus.qq" />
          <p>核对手机 QQ 登录账号，打开名片后手动发起申请。如果没有打开，可复制号码搜索。</p>
        </div>
        <span v-if="focus.subtype === 'question'">
          对方要求回答验证问题，请在 QQ 作答。财宝没有向此人发送申请。
        </span>
        <span v-else>当前协议不支持主动发送申请。请在 QQ</span>
        {{
          focus.qq
            ? focus.group
              ? '打开来源群，查找成员 ' + focus.qq + ' 的名片，点“加好友”。'
              : '搜索 QQ 号 ' + focus.qq + '，核对昵称后点“加好友”。'
            : '搜索群号 ' + focus.group + '，点“申请加群”。'
        }}若对方不允许添加，请停止跟进。
      </div>
    </div>
    <template #footer>
      <div class="actions end" v-if="focus">
        <el-button :disabled="busy" @click="focus = undefined">稍后</el-button>
        <el-button
          v-if="focus.subtype === 'question' && selected?.friend_applications === 'napcat'"
          :disabled="busy || !selected?.online"
          @click="checkQuestion(focus)"
        >
          复查要求
        </el-button>
        <el-button
          type="primary"
          :icon="ArrowRight"
          :loading="busy"
          @click="handoff(focus, 'submitted', true)"
        >
          已在 QQ 提交{{ prepared.length > 1 ? '，下一条' : '' }}
        </el-button>
      </div>
    </template>
  </el-dialog>
  <el-dialog
    :model-value="!!reconciled"
    @close="reconciled = undefined"
    title="人工核实结果"
    width="420px"
    append-to-body
  >
    <div class="stack">
      <p>请在 QQ 中确认实际结果。这里只做记录，不会再次提交审批。</p>
      <el-radio-group v-model="decision">
        <el-radio :value="true">已通过</el-radio>
        <el-radio :value="false">已拒绝</el-radio>
      </el-radio-group>
      <el-input type="textarea" v-model="note" maxlength="500" placeholder="填写核实依据（必填）" />
    </div>
    <template #footer>
      <el-button @click="reconciled = undefined">取消</el-button>
      <el-button type="primary" :disabled="!note.trim()" :loading="busy" @click="reconcile">
        保存结果
      </el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.filter-switch,
.selected-num,
.filter-reset {
  display: none;
}
.inbox-tabs {
  display: flex;
  gap: 28px;
  border-bottom: 1px solid var(--stroke);
  margin-bottom: 20px;
  overflow: auto;
  scrollbar-width: none;
}
.inbox-tabs button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  position: relative;
  white-space: nowrap;
  font-size: 14px;
  font-weight: 550;
  color: var(--body);
  padding: 8px 3px 14px;
}
.inbox-tabs button[aria-current],
.inbox-tabs button:hover {
  color: var(--primary);
}
.inbox-tabs button[aria-current]:after {
  content: '';
  position: absolute;
  bottom: 0;
  border-radius: 3px 3px 0 0;
  height: 3px;
  background: currentColor;
  left: 3px;
  right: 3px;
}
.inbox-tabs small {
  font-size: 11px;
  background: var(--soft);
  color: var(--primary);
  font-weight: 650;
  border-radius: 8px;
  padding: 0 6px;
}
.inbox-strip {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 16px;
  flex-wrap: wrap;
  background: var(--soft);
  border: 1px solid var(--el-color-primary-light-8);
  padding: 17px 21px;
  border-radius: var(--radius);
  color: var(--ink);
}
.inbox-strip p,
.byline,
.outcome {
  font-size: 12px;
  margin-top: 5px;
  color: var(--body);
}
.inbox-strip .flex {
  min-width: min(275px, 100%);
}
.strip-icon {
  color: var(--primary);
  display: grid;
  place-items: center;
  background: var(--card);
  width: 43px;
  height: 43px;
  border-radius: 14px;
}
.failure {
  width: 100%;
  margin-bottom: 16px;
}
.inbox-search {
  width: clamp(235px, 25vw, 390px);
}
.toolbar .el-select {
  width: 120px;
}
.strip {
  padding: 12px 22px;
  background: var(--fog);
  border-block: 1px solid var(--line);
  color: var(--body);
  font-size: 13px;
  flex-wrap: wrap;
  gap: 8px;
}
.blocked {
  padding: 12px 22px;
  font-size: 13px;
}
article {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 20px 22px;
}
article + article {
  border-top: 1px solid var(--line);
}
article .actions {
  align-self: center;
}
.picked {
  background: var(--pale);
}
.kind {
  font-size: 12px;
  color: var(--muted);
}
.byline,
.outcome {
  color: var(--muted);
}
.byline span {
  display: flex;
  align-items: center;
  gap: 4px;
}
.reason {
  font-size: 13px;
  color: var(--body);
  margin-top: 6px;
}
.hand-text {
  padding: 14px 18px;
  background: var(--fog);
  border-radius: 12px;
}
.hand-text p {
  margin-top: 8px;
  color: var(--body);
}
@media (max-width: 860px) {
  .inbox-strip .flex {
    min-width: 200px;
  }
  article {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: 12px;
  }
  article:has(> .el-checkbox) {
    grid-template-columns: auto auto minmax(0, 1fr);
  }
  article .actions {
    grid-column: 1/-1;
    justify-content: flex-end;
  }
  article .actions:empty {
    display: none;
  }
  .inbox-tabs {
    gap: 20px;
  }
  .inbox-tabs button {
    font-size: 13px;
    gap: 6px;
  }
  .strip .el-button {
    height: 34px;
  }
}
@media (max-width: 660px) {
  .inbox-tabs {
    gap: 4px;
    justify-content: space-between;
    margin-bottom: 13px;
  }
  .inbox-tabs button {
    gap: 2px;
    font-size: 13px;
  }
  .inbox-tabs svg,
  .strip-icon {
    display: none;
  }
  .inbox-tabs small {
    padding: 0 3px;
    line-height: 16px;
  }
  .inbox-strip {
    padding: 13px;
    gap: 13px;
  }
  .request-heading {
    margin-bottom: 10px;
  }
  .request-heading.actionsOnly :deep(> div:first-child) {
    position: absolute;
    clip-path: inset(50%);
    width: 1px;
    height: 1px;
    overflow: hidden;
    white-space: nowrap;
  }
  .request-heading :deep(.actions) {
    width: 100%;
  }
  .request-heading :deep(.el-button) {
    flex: 1;
    height: 41px;
  }
  .toolbar {
    padding: 12px 14px;
    gap: 7px;
  }
  .toolbar .actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    width: 100%;
    gap: 9px;
  }
  .toolbar .actions .inbox-search {
    width: 100%;
    min-width: 0;
  }
  .toolbar .inbox-search :deep(input::placeholder) {
    font-size: 13px;
  }
  .toolbar .el-select {
    min-width: 0;
    width: 100%;
    grid-column: 1/-1;
  }
  .toolbar.expanded .actions {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
  }
  .toolbar.expanded .actions .inbox-search {
    grid-column: 1/3;
  }
  .toolbar.expanded .el-select:nth-last-child(2) {
    grid-column: 1;
  }
  .toolbar.expanded .el-select + .el-select {
    grid-column: 2/-1;
  }
  .toolbar:not(.expanded) .el-select,
  .toolbar:not(.expanded) .row:not(:has(.filter-reset)) {
    display: none;
  }
  .toolbar .row {
    margin: 0;
    width: 100%;
    justify-content: flex-end;
  }
  .filter-reset {
    display: inline-flex;
    margin-right: auto;
    font-size: 12px;
  }
  .filter-switch {
    min-height: 39px;
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    color: var(--body);
    padding-inline: 5px;
  }
  .filter-switch.active {
    color: var(--primary);
  }
  .strip .actions {
    display: none;
  }
  .strip.choosing .actions {
    position: fixed;
    z-index: 8;
    left: 0;
    right: 0;
    bottom: calc(64px + var(--safe-b));
    display: flex;
    background: var(--card);
    border-top: 1px solid var(--line);
    box-shadow: 0 -4px 20px #152e550d;
    padding: 9px 14px;
    justify-content: flex-end;
    gap: 7px;
  }
  .strip.choosing .selected-num {
    display: flex;
    align-items: center;
    min-height: 36px;
    margin-right: auto;
    gap: 3px;
  }
  .strip.choosing .el-button {
    height: 38px;
    padding-inline: 12px;
  }
  .request-board:has(.choosing) {
    margin-bottom: 64px;
  }
  .strip {
    padding: 4px 14px;
  }
  .strip .actions {
    margin-left: auto;
  }
  article {
    padding: 16px 14px;
    gap: 10px;
  }
  .details .inline {
    gap: 4px 7px;
  }
  .inbox-strip .actions {
    width: 100%;
  }
  .inbox-strip .el-button {
    flex: 1;
  }
  article .actions .el-button {
    font-size: 13px;
  }
}
@media (max-width: 370px) {
  .strip.choosing .el-button {
    padding-inline: 7px;
  }
  .filter-switch span {
    display: none;
  }
  .inbox-tabs button {
    font-size: 12px;
  }
  .inbox-tabs small {
    display: none;
  }
}
</style>
