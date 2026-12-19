<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  CircleAlert,
  ChevronRight,
  Workflow,
  History,
  RefreshCw,
  CircleDot,
} from 'lucide-vue-next'
import { acct, api, choose, fmt, query, state, statusNames, tickets, type Row } from '../state'
import { dayString } from '../reports'

const props = defineProps<{
  aid?: number
  jid?: number
  kind?: 'flow' | 'send'
  since?: number
  until?: number
  filter?: string
}>()
const open = defineModel<boolean>({ required: true })
const router = useRouter()
const limit = 15
const page = ref(1),
  status = ref(''),
  error = ref(false),
  busy = ref(false)
const items = ref<Row[]>([]),
  count = ref(0)
const states = ['success', 'failed', 'waiting', 'running', 'paused', 'rejected', 'cancelled']
const span = computed(() => {
  if (!props.since || !props.until) return '全部日期'
  const day = dayString(props.since),
    end = dayString(props.until - 1)
  return day === end ? day : day + ' 至 ' + end
})
const params = computed(() =>
  query({
    aid: props.aid || null,
    jid: props.jid || null,
    kind: props.kind,
    since: props.since,
    until: props.until,
    state: status.value,
    page: page.value,
    size: limit,
  }),
)
let version = 0
async function refresh(clear = false) {
  const id = ++version
  if (!open.value) return
  error.value = false
  if (clear) items.value = []
  busy.value = true
  try {
    const result = await api<{ items: Row[]; total: number }>(
      '/runs' + params.value,
      'GET',
      undefined,
      true,
    )
    if (version !== id || !open.value) return
    count.value = result.total
    if (page.value > 1 && !result.items.length) {
      page.value = Math.max(1, Math.ceil(count.value / limit))
      return
    }
    items.value = result.items
  } catch {
    if (id === version) error.value = true
  } finally {
    if (id === version) busy.value = false
  }
}
watch(open, (v) => {
  if (v) {
    page.value = 1
    status.value = props.filter || ''
    count.value = 0
    items.value = []
  } else {
    version++
    items.value = []
  }
})
watch(status, () => (page.value = 1), { flush: 'sync' })
watch([open, params], () => refresh(true))
watch(
  () => state.events.jobs,
  () => {
    if (open.value && !busy.value) refresh()
  },
)
function find(r: Row) {
  open.value = false
  choose(r.account)
  router.push({ path: r.kind === 'flow' ? '/workflows' : '/tasks', query: { job: String(r.job_id) } })
}
function review() {
  open.value = false
  tickets('review')
}
</script>
<template>
  <el-drawer
    v-model="open"
    title="执行记录"
    size="574px"
    append-to-body
    destroy-on-close
    class="history-panel"
  >
    <div class="record-filter">
      <div class="row">
        <span class="tile"><History :size="20" /></span>
        <div class="flex">
          <b class="clamp">{{ aid ? acct(aid) : '全部账号' }}{{ jid ? ' · #' + jid : '' }}</b>
          <small>{{ span }}</small>
        </div>
        <button class="icon-btn" aria-label="刷新执行记录" :disabled="busy" @click="refresh()">
          <RefreshCw :class="{ 'is-loading': busy }" />
        </button>
      </div>
      <div class="between">
        <el-select v-model="status" aria-label="执行状态" placeholder="所有执行状态" clearable>
          <el-option v-for="v in states" :key="v" :value="v" :label="statusNames[v]" />
        </el-select>
        <span class="hint">
          {{ kind === 'flow' ? '工作流' : kind === 'send' ? '定时任务' : '定时任务与工作流' }}
        </span>
      </div>
    </div>
    <div aria-live="polite">
      <div v-if="error" class="note amber between" role="alert">
        执行记录加载失败
        <button class="text-link" @click="refresh(true)">重新加载</button>
      </div>
      <el-skeleton v-else-if="busy && !items.length" animated :rows="6" class="pad" />
      <Empty
        v-else-if="!items.length"
        title="暂无执行记录"
        :note="status ? '当前筛选条件下没有记录。' : '触发后可在此查看逐步结果和失败原因。'"
      >
        <el-button v-if="status" @click="status = ''">清除筛选</el-button>
      </Empty>
      <div class="record-list">
        <article v-for="r in items" :key="r.id" class="record panel">
          <div class="row">
            <component
              :is="r.kind === 'flow' ? Workflow : CalendarClock"
              :size="18"
              :class="r.kind === 'flow' ? 'violet' : 'blue'"
            />
            <b class="clamp flex" :title="r.name">{{ r.name || '任务 #' + r.job_id }}</b>
            <Badge :value="r.state" />
          </div>
          <p class="hint">
            {{ fmt(r.created) }} · 执行 #{{ r.id }} · {{ r.kind === 'flow' ? '节点' : '发送' }}成功
            {{ r.success }} · 失败 {{ r.failed }}
          </p>
          <details v-if="r.trace?.length" :open="r.state === 'failed'">
            <summary>执行过程 · {{ r.trace.length }} 步</summary>
            <div v-for="(s, i) in r.trace" :key="i" class="step row">
              <component
                :is="s.ok === false ? CircleAlert : s.ok ? CheckCircle2 : CircleDot"
                :size="15"
                :class="s.ok === false ? 'bad' : s.ok ? 'green' : 'neutral'"
              />
              <small :title="fmt(s.at)">{{ fmt(s.at, true) }}</small>
              <span class="flex break">{{ s.text }}</span>
            </div>
          </details>
          <div class="between record-bottom" v-if="!kind || r.state === 'waiting'">
            <small class="clamp">{{ acct(r.account) }}</small>
            <button v-if="r.state === 'waiting'" class="text-link" @click="review">
              前往审核
              <ChevronRight :size="15" />
            </button>
            <button v-else-if="!kind && r.account" class="text-link" @click="find(r)">
              定位{{ r.kind === 'flow' ? '工作流' : '任务' }}
              <ArrowUpRight :size="15" />
            </button>
          </div>
        </article>
      </div>
    </div>
    <template #footer v-if="count && !error">
      <Pager v-model="page" :total="count" :size="limit" />
    </template>
  </el-drawer>
</template>
<style scoped>
.record-filter {
  display: grid;
  gap: 16px;
  margin-bottom: 18px;
}
.record-filter .el-select {
  width: min(54%, 184px);
}
.record-filter .hint {
  white-space: nowrap;
}
small {
  color: var(--muted);
}
.record-list {
  display: grid;
  gap: 14px;
}
.record {
  padding: 17px 18px;
  border-radius: 13px;
}
.record p {
  margin-top: 8px;
}
.record details {
  background: var(--fog);
  border-radius: 10px;
  margin-top: 13px;
  padding: 8px 12px;
  color: var(--body);
}
.record summary {
  cursor: pointer;
  font-size: 13px;
  line-height: 26px;
}
.record summary::marker {
  color: var(--muted);
}
.step {
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  padding: 5px 0;
}
.step svg {
  flex: none;
  margin-top: 4px;
}
.step small {
  margin-top: 2px;
}
.record-bottom {
  padding-top: 12px;
  gap: 6px;
}
.record-bottom button {
  flex: none;
}
.history-panel :deep(.pager) {
  padding: 0;
  width: 100%;
  border: 0;
}
@media (max-width: 570px) {
  .record {
    padding: 14px;
  }
  .step {
    flex-wrap: wrap;
    column-gap: 6px;
    row-gap: 0;
  }
  .step .flex {
    flex-basis: 100%;
    padding-left: 21px;
  }
  .record-bottom button {
    min-height: 36px;
  }
}
</style>
