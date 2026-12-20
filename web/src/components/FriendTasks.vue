<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, ChevronRight, Clock3, RefreshCw } from 'lucide-vue-next'
import { api, base, confirm, fmt, isAdmin, selected, state, type Row } from '../state'

const emit = defineEmits<{ finished: [] }>()
const visible = ref(false),
  busy = ref(false),
  failed = ref(false)
const data = ref<Row>(),
  taskId = ref(0),
  page = ref(1)
const router = useRouter()
const review = ref<{ detail: string; until: number }>()
const clock = ref(Date.now())
let clockTimer = 0
let offset = 0

function syncClock(now: number) {
  offset = (now || Date.now()) - Date.now()
  clock.value = Date.now() + offset
  if (!clockTimer) clockTimer = window.setInterval(() => (clock.value = Date.now() + offset), 1000)
}
function waiting(t: Row) {
  return t.cooldown_until > clock.value && ['paused', 'active'].includes(t.state)
}
function countdown(t: Row) {
  const s = Math.max(0, Math.ceil((t.cooldown_until - clock.value) / 1000))
  return [Math.floor(s / 3600), Math.floor((s % 3600) / 60), s % 60]
    .map((v) => String(v).padStart(2, '0'))
    .join(':')
}
function stateLabel(t: Row) {
  if (t.manual_retry) return '待手动重试'
  if (t.state === 'active' && waiting(t)) return '等待中'
  return t.waiting_turn ? '排队中' : labels[t.state]
}
let generation = 0,
  timer = 0,
  aid = 0
const labels: Record<string, string> = {
  active: '进行中',
  paused: '已暂停',
  cancelled: '已取消',
  done: '处理完成',
  stopped: '已停止',
  waiting: '待处理',
  running: '提交中',
  question: '待答题',
  skipped: '已跳过',
  confirmed: '已核验',
  submitted: '已受理',
  uncertain: '待核实',
  failed: '未受理',
}
function processed(t: Row) {
  const skipped = ['stopped', 'cancelled'].includes(t.state) ? t.counts.skipped || 0 : 0
  return t.total - (t.counts.waiting || 0) - (t.counts.running || 0) - skipped
}
function accepted(t: Row) {
  return (t.counts.submitted || 0) + (t.counts.confirmed || 0)
}
function interval(t: Row) {
  return !t.minimum
    ? '立即逐条'
    : t.minimum === t.maximum
      ? '固定间隔 ' + t.minimum + ' 秒'
      : '随机间隔 ' + t.minimum + '～' + t.maximum + ' 秒'
}
const canManage = computed(() => data.value && (isAdmin.value || data.value.actor === state.user?.name))
function stopPolling() {
  generation++
  clearTimeout(timer)
}
function dispose() {
  stopPolling()
  window.clearInterval(clockTimer)
  clockTimer = 0
}
function close() {
  if (!visible.value) return
  visible.value = false
  dispose()
  emit('finished')
}
onBeforeUnmount(dispose)
watch(() => [state.aid, state.user?.id], close)
async function load() {
  stopPolling()
  if (!visible.value || aid !== state.aid) return
  const seq = generation
  const path = base(aid) + '/friend-tasks' + (taskId.value ? '/' + taskId.value : '')
  try {
    const result = await api(path + '?page=' + page.value, 'GET', undefined, true)
    if (seq !== generation) return
    data.value = result
    syncClock(result.server_ms || result.items?.[0]?.server_ms)
    failed.value = false
  } catch {
    if (seq === generation) failed.value = true
  } finally {
    if (seq === generation && visible.value) {
      const t = data.value
      if (
        failed.value ||
        !taskId.value ||
        t?.state === 'active' ||
        t?.counts?.running ||
        t?.manual_retry
      ) {
        const delay =
          t?.manual_retry || (t && waiting(t) && t.cooldown_until - clock.value > 12000) ? 10000 : 1100
        timer = window.setTimeout(load, failed.value ? 5000 : taskId.value ? delay : 4000)
      }
    }
  }
}
function open(id = 0) {
  review.value = undefined
  aid = state.aid
  taskId.value = id
  page.value = 1
  data.value = undefined
  failed.value = false
  visible.value = true
  void load()
}
function changePage(n: number) {
  page.value = n
  void load()
}
async function checkLevel() {
  const id = taskId.value,
    account = aid,
    t = data.value
  if (!id || !t?.check_level || busy.value || failed.value || account !== state.aid || !canManage.value)
    return
  const seq = generation
  review.value = undefined
  busy.value = true
  try {
    const result = await api(
      base(account) + '/friend-tasks/' + id + '/check-level',
      'POST',
      { remaining: t.restore_count ?? t.counts.waiting },
      true,
    )
    if (seq === generation && visible.value) {
      review.value = { detail: result.detail, until: clock.value + result.valid_seconds * 1000 }
    }
  } catch (error: any) {
    if (seq === generation && visible.value) {
      review.value = { detail: error?.message || '检查失败，未发送申请。', until: 0 }
    }
  } finally {
    busy.value = false
  }
}
async function control(
  action: 'pause' | 'resume' | 'cancel' | 'retry' | 'restore-170' | 'restore-level',
) {
  const id = taskId.value
  if (!id || busy.value || failed.value || state.aid !== aid || !canManage.value) return
  if (
    action === 'cancel' &&
    !(await confirm('取消这项添加任务？未提交的号码将回到待提交列表，正在发送的申请会等待回执。'))
  )
    return
  const t = data.value
  if (!t) return
  if (action === 'restore-level' && t.check_level && (review.value?.until || 0) <= clock.value) return
  if (action === 'retry') {
    const when = waiting(t) ? '最早在 ' + fmt(t.cooldown_until / 1000) + ' 继续。' : ''
    if (
      !(await confirm(
        '已核对原 QQ 状态，确认重置本轮计数并处理剩余 ' +
          t.counts.waiting +
          ' 人？' +
          when +
          '已拒绝和已提交的申请均不重发。',
        '手动重试剩余名单',
      ))
    )
      return
  }
  if (
    action === 'restore-level' &&
    !(await confirm(
      '确认原名单中剩余 ' +
        t.restore_count +
        ' 人仍同意接收申请？原 QQ 将重新核对群身份和 QQ 等级，只处理未发送且符合条件的成员。保留原 170 计数、验证消息和间隔。',
      '恢复等级核验',
    ))
  )
    return
  if (
    action === 'restore-170' &&
    !(await confirm(
      '确认原名单中剩余 ' +
        t.restore_count +
        ' 人仍同意接收申请？按原 QQ、验证消息和间隔恢复，首次 170 计入累计次数。已满 2 小时会立即继续。',
      '恢复旧版任务',
    ))
  )
    return
  if (id !== taskId.value || !visible.value || aid !== state.aid || busy.value) return
  busy.value = true
  try {
    const body = action.startsWith('restore-')
      ? { confirmed: true, remaining: t.restore_count }
      : undefined
    if (action === 'restore-level' || action === 'resume' || action === 'cancel')
      review.value = undefined
    await api(base(aid) + '/friend-tasks/' + id + '/' + action, 'POST', body)
  } finally {
    busy.value = false
    if (visible.value) void load()
  }
}
function questions() {
  close()
  void router.push('/requests?tab=friends&status=question')
}
defineExpose({ open })
</script>
<template>
  <el-dialog
    append-to-body
    :model-value="visible"
    @close="close"
    :close-on-click-modal="false"
    :title="taskId ? '提交好友申请' : '添加任务'"
    width="570px"
    :class="taskId ? 'progress-dialog' : 'friend-task-list'"
    destroy-on-close
  >
    <div class="stack">
      <div class="between">
        <button v-if="taskId" class="text-link" type="button" @click="open()">
          <ArrowLeft :size="14" />
          添加任务
        </button>
        <span v-else class="muted">QQ {{ selected?.qq }} · 按创建顺序执行</span>
        <el-button :icon="RefreshCw" aria-label="刷新添加任务" link @click="load">刷新</el-button>
      </div>
      <p v-if="failed" class="note amber">暂时未取得最新进度。重新连接后将自动核对，请勿重复创建。</p>
      <div v-if="!data && !failed" v-loading="true" style="min-height: 90px"></div>
      <template v-if="data && taskId">
        <div class="between">
          <b>
            {{ stateLabel(data) }} · {{ processed(data) }} /
            {{ data.total }}
          </b>
          <span class="good">已受理 {{ accepted(data) }} 条</span>
        </div>
        <el-progress
          :percentage="Math.round((100 * processed(data)) / (data.total || 1))"
          :show-text="false"
          :stroke-width="6"
          color="var(--accent)"
        />
        <div class="task-meta">
          <span>#{{ data.id }} · {{ interval(data) }}</span>
          <span v-if="data.waiting_turn">等待前一项添加任务结束</span>
          <span v-else-if="data.state === 'active' && waiting(data)">等待计时结束</span>
          <span v-else-if="data.state === 'active' && data.next_at && !data.counts.running">
            下次处理 {{ fmt(data.next_at / 1000) }}
          </span>
          <span v-else-if="data.state === 'active' && !data.counts.running">等待处理</span>
          <span v-if="data.counts.failed">未受理 {{ data.counts.failed }} 条</span>
          <span v-if="data.counts.skipped">跳过 {{ data.counts.skipped }} 条</span>
          <span v-if="data.hits_170 && !data.manual_retry && !waiting(data)">
            本轮累计收到 170 {{ data.hits_170 }} / 3 次
          </span>
          <span v-if="data.protocol === 'napcat' && data.total > 1">
            遇到 170 · {{ data.on_170 === 'cancel' ? '自动取消' : '等待 2 小时' }}
          </span>
        </div>
        <div v-if="data.manual_retry || waiting(data)" class="note amber wait-notice">
          <div class="between">
            <b v-if="data.manual_retry">累计 3 次收到 170，已暂停</b>
            <b v-else>QQ 返回 170，等待 2 小时</b>
            <span v-if="waiting(data)" class="countdown" aria-label="剩余等待时间">
              {{ countdown(data) }}
            </span>
          </div>
          <p v-if="data.manual_retry">
            等待结束也不会自动发送。核对原 QQ 后，点「手动重试」继续剩余 {{ data.counts.waiting }} 人。
          </p>
          <p v-else-if="data.state === 'paused'">已手动暂停，等待结束后仍要手动继续。</p>
          <p v-else-if="data.waiting_turn">同一账号的任务正在等待。到期后按原顺序处理。</p>
          <p v-else>到期后原 QQ 自动从下一人继续，剩余 {{ data.counts.waiting }} 人。</p>
          <p v-if="waiting(data)">最早继续时间 {{ fmt(data.cooldown_until / 1000) }}（北京时间）</p>
          <p>
            <template v-if="!data.manual_retry && data.hits_170">
              本轮累计 {{ data.hits_170 }} / 3 次，达到 3 次将暂停。
            </template>
            已拒绝的申请不会重发。
          </p>
        </div>
        <div v-else-if="data.check_level && canManage" class="note amber wait-notice">
          <template v-if="data.state === 'paused'">
            <b>连续 3 人资料查询失败（1200），已暂停</b>
            <p>
              剩余 {{ data.counts.waiting }} 人。可先检查下一人的 QQ 等级，不会发送申请或增加 170
              次数。只有点击「继续任务」后才会继续。
            </p>
          </template>
          <template v-else>
            <b>QQ 资料查询异常，任务已停止</b>
            <p>
              尚有 {{ data.restore_count }} 人未提交。先检查原 QQ 和中断处的群成员，不会发送申请或改变
              170 计数。
            </p>
          </template>
          <div class="between">
            <el-button
              size="small"
              :loading="busy && !review"
              :disabled="busy || failed || !selected?.online"
              @click="checkLevel"
            >
              只检查资料
            </el-button>
            <span v-if="review?.until && data.state === 'stopped'">
              {{ review.until > clock ? '检查通过，3 分钟内可确认恢复' : '检查已过期，请重新检查' }}
            </span>
          </div>
          <p v-if="review" role="status">{{ review.detail }}</p>
        </div>
        <div
          v-else-if="data.restore_level && data.restore_count && canManage"
          class="note amber wait-notice"
        >
          <b>旧版任务在核对 QQ 等级时停止</b>
          <p>
            尚有 {{ data.restore_count }} 人未提交。资料查询返回 1200，未发送好友申请，未增加 170 次数。
          </p>
          <p>恢复后重新核对原名单。等级未确认或不符合要求的成员会跳过。</p>
        </div>
        <div v-else-if="data.restore_count && canManage" class="note amber wait-notice">
          <b>旧版任务在 QQ 返回 170 后停止</b>
          <p>
            尚有 {{ data.restore_count }} 人未提交。恢复后从原触发时间计算，最早
            {{ fmt(data.restore_until / 1000) }} 继续。
          </p>
        </div>
        <button v-if="data.counts.question" class="between note amber" @click="questions">
          <span>待答题 {{ data.counts.question }} 条 · 已跳过，查看待答题名单</span>
          <ChevronRight :size="16" />
        </button>
        <p
          v-if="
            data.detail &&
            !data.manual_retry &&
            !data.restore_count &&
            !(data.check_level && canManage) &&
            !data.items.some((i: Row) => i.reason === data?.detail)
          "
          class="note amber break"
        >
          {{ data.detail }}
        </p>
        <div class="task-rows" :key="page">
          <div class="task-entry" v-for="i in data.items" :key="i.id">
            <div class="between">
              <b class="break">{{ i.name ? i.name + ' · ' : '' }}QQ {{ i.qq }}</b>
              <span
                :class="
                  ['submitted', 'confirmed'].includes(i.state)
                    ? 'good'
                    : ['failed', 'question', 'uncertain'].includes(i.state)
                      ? 'warn'
                      : 'muted'
                "
              >
                {{ labels[i.state] }}
              </span>
            </div>
            <p v-if="i.reason" class="break">{{ i.reason }}</p>
          </div>
        </div>
        <Pager
          v-if="data.total > 50"
          :model-value="page"
          :size="50"
          :total="data.total"
          @update:model-value="changePage"
        />
        <p class="muted">
          <template v-if="data.state === 'active'">关闭页面后任务继续。</template>
          受理仅表示已提交，请以好友通知或同步名单为准。
        </p>
      </template>
      <template v-else-if="data">
        <Empty v-if="!data.total" title="暂无添加任务" />
        <div v-else class="task-rows">
          <button v-for="t in data.items" class="task-entry job" :key="t.id" @click="open(t.id)">
            <span class="between">
              <b>#{{ t.id }} · {{ interval(t) }}</b>
              <span :class="t.state === 'done' ? 'good' : t.state === 'active' ? 'active' : 'warn'">
                {{ stateLabel(t) }}
              </span>
            </span>
            <span v-if="t.manual_retry" class="task-meta wait-summary">
              已累计 3 次收到 170，等待手动重试
            </span>
            <span v-else-if="waiting(t)" class="task-meta wait-summary">
              QQ 返回 170 · 还需等待 {{ countdown(t) }}
            </span>
            <span class="task-meta">
              <span>
                {{ processed(t) }} / {{ t.total }} · 已受理 {{ accepted(t) }} · 待答题
                {{ t.counts.question || 0 }}
              </span>
              <span>
                <Clock3 :size="12" />
                {{ fmt(t.created, true) }}
              </span>
            </span>
          </button>
        </div>
        <Pager
          v-if="data.total > 20"
          :model-value="page"
          :size="20"
          :total="data.total"
          @update:model-value="changePage"
        />
      </template>
    </div>
    <template #footer>
      <div class="actions end">
        <template v-if="taskId && data && canManage && ['active', 'paused'].includes(data.state)">
          <el-button :disabled="busy || failed" @click="control('cancel')">取消任务</el-button>
          <el-button v-if="data.state === 'active'" :disabled="busy || failed" @click="control('pause')">
            暂停
          </el-button>
          <el-button
            v-else-if="data.manual_retry"
            :disabled="busy || failed || !selected?.online"
            @click="control('retry')"
          >
            手动重试
          </el-button>
          <el-button v-else :disabled="busy || failed || !selected?.online" @click="control('resume')">
            继续任务
          </el-button>
        </template>
        <el-button
          v-if="taskId && data?.restore_count && canManage"
          :disabled="
            busy || failed || !selected?.online || (data.check_level && (review?.until || 0) <= clock)
          "
          @click="control(data.restore_level || data.check_level ? 'restore-level' : 'restore-170')"
        >
          {{ data.restore_level || data.check_level ? '恢复等级核验' : '按原时间恢复' }}
        </el-button>
        <el-button type="primary" @click="close">
          {{ taskId && data?.state === 'active' ? '后台继续' : '完成' }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>
<style scoped>
.wait-notice {
  display: grid;
  gap: 5px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}
.wait-notice .between {
  flex-wrap: wrap;
  gap: 4px;
}
.countdown {
  font-variant-numeric: tabular-nums;
  font-size: 16px;
  font-weight: 700;
}
.task-rows {
  max-height: min(41vh, 410px);
  overflow-y: auto;
  overscroll-behavior: contain;
}
.task-entry {
  padding: 12px 4px;
  font-size: 13px;
}
.task-entry + .task-entry {
  border-top: 1px solid var(--line);
}
.task-entry .between > span {
  flex-shrink: 0;
}
.task-entry p,
.task-meta {
  color: var(--muted);
  font-size: 12px;
  margin-top: 4px;
}
.task-meta {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px 10px;
}
.task-meta.wait-summary {
  color: var(--warn, #b45309);
}
.job {
  width: 100%;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
  border: 0;
}
.job:hover {
  background: var(--pale);
}
.text-link,
.task-meta span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.active {
  color: var(--primary);
}
@media (max-width: 480px) {
  .actions {
    flex-wrap: wrap;
    gap: 6px;
  }
  .actions :deep(.el-button) {
    padding: 0 10px;
    margin: 0;
  }
  .task-rows {
    max-height: 34vh;
  }
}
</style>
