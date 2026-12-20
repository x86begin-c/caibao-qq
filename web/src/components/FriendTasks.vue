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
function close() {
  if (!visible.value) return
  visible.value = false
  stopPolling()
  emit('finished')
}
onBeforeUnmount(stopPolling)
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
    failed.value = false
  } catch {
    if (seq === generation) failed.value = true
  } finally {
    if (seq === generation && visible.value) {
      const t = data.value
      if (failed.value || !taskId.value || t?.state === 'active' || t?.counts?.running)
        timer = window.setTimeout(load, failed.value ? 5000 : taskId.value ? 1100 : 4000)
    }
  }
}
function open(id = 0) {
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
async function control(action: 'pause' | 'resume' | 'cancel') {
  const id = taskId.value
  if (!id || busy.value || failed.value || state.aid !== aid || !canManage.value) return
  if (
    action === 'cancel' &&
    !(await confirm('取消这项添加任务？未提交的号码将回到待提交列表，正在发送的申请会等待回执。'))
  )
    return
  if (id !== taskId.value || !visible.value || aid !== state.aid) return
  busy.value = true
  try {
    await api(base(aid) + '/friend-tasks/' + id + '/' + action, 'POST')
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
            {{ data.waiting_turn ? '排队中' : labels[data.state] }} · {{ processed(data) }} /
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
          <span v-else-if="data.state === 'active' && data.next_at && !data.counts.running">
            下次处理 {{ fmt(data.next_at / 1000) }}
          </span>
          <span v-else-if="data.state === 'active' && !data.counts.running">等待处理</span>
          <span v-if="data.counts.skipped">跳过 {{ data.counts.skipped }} 条</span>
        </div>
        <button v-if="data.counts.question" class="between note amber" @click="questions">
          <span>待答题 {{ data.counts.question }} 条 · 已跳过，查看待答题名单</span>
          <ChevronRight :size="16" />
        </button>
        <p
          v-if="
            data.detail &&
            data.state !== 'done' &&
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
                {{ t.waiting_turn ? '排队中' : labels[t.state] }}
              </span>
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
          <el-button v-else :disabled="busy || failed || !selected?.online" @click="control('resume')">
            继续任务
          </el-button>
        </template>
        <el-button type="primary" @click="close">
          {{ taskId && data?.state === 'active' ? '后台继续' : '完成' }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>
<style scoped>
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
