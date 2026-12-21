<script setup lang="ts">
import { computed, ref, onUnmounted, watch, onMounted } from 'vue'
import {
  ListChecks,
  UserRoundPlus,
  RefreshCw,
  ClipboardCopy,
  ChevronRight,
  Pause,
  Play,
} from 'lucide-vue-next'
import { api, fmt, confirm, copy, listen, ok } from '../state'
import { jobLabels, renderText, kindName, type Summary, type Job, type Entry } from '../wechat'
import Pager from './Pager.vue'

const props = defineProps<{ root: string; ready: boolean; focus: number }>()
defineEmits<{ apply: [] }>()
const endpoint = props.root + '/tasks'
const page = ref(1),
  items = ref<Summary[]>([]),
  more = ref(false),
  loading = ref(true)
const job = ref<Job>(),
  shown = ref(false),
  busy = ref(false),
  failed = ref(false)
const term = ref(''),
  filter = ref(''),
  detailPage = ref(1)
const title = (op: Summary['action']) =>
  op === 'join' ? '手工加群清单' : op === 'apply' ? '好友申请' : '文字消息'
const count = (state: string) => job.value?.rows.filter((r) => r.state === state).length || 0
const idle = computed(() => ['draft', 'paused'].includes(job.value?.state || ''))
const canResume = computed(
  () => idle.value && !!count('waiting') && !count('working') && !count('uncertain') && props.ready,
)
const filtered = computed(() =>
  (job.value?.rows || [])
    .map((r, i) => ({ ...r, index: i }))
    .filter(
      (r) =>
        (!filter.value || r.state === filter.value) &&
        r.name.toLowerCase().includes(term.value.trim().toLowerCase()),
    ),
)
const clipped = computed(() => filtered.value.slice((detailPage.value - 1) * 15, detailPage.value * 15))
const states = computed(() => Array.from(new Set(job.value?.rows.map((r) => r.state))))
watch([filter, term], () => {
  detailPage.value = 1
})
watch(filtered, (rows) => {
  detailPage.value = Math.min(detailPage.value, Math.max(1, Math.ceil(rows.length / 15)))
})
let live = true,
  seq = 0,
  timer = 0,
  detailSeq = 0
async function fetchJob(id: number) {
  const n = ++detailSeq
  const data = await api<Job>(endpoint + '/' + id)
  if (!live || n !== detailSeq) return
  job.value = data
}
async function load() {
  const n = ++seq
  try {
    const data = await api<{ items: Summary[]; more: boolean }>(
      endpoint + '?page=' + page.value,
      'GET',
      undefined,
      true,
    )
    if (!live || n !== seq) return
    items.value = data.items
    more.value = data.more
    if (shown.value && job.value) await fetchJob(job.value.id)
    failed.value = false
  } catch {
    if (n === seq) failed.value = true
  } finally {
    if (n === seq) loading.value = false
  }
}
async function open(id: number) {
  if (!id) return
  term.value = ''
  filter.value = ''
  detailPage.value = 1
  job.value = undefined
  await fetchJob(id)
  if (live && job.value) shown.value = true
}
function turn(n: number) {
  page.value = n
  void load()
}
watch(
  () => props.focus,
  (id) => {
    if (id) {
      turn(1)
      void open(id)
    }
  },
)
listen(['wechat'], load, true, false)
onMounted(() => {
  void open(props.focus)
  timer = window.setInterval(() => {
    if (
      !document.hidden &&
      (job.value?.state === 'active' || items.value.some((t) => t.state === 'active'))
    )
      void load()
  }, 8000)
})
onUnmounted(() => {
  live = false
  seq++
  detailSeq++
  window.clearInterval(timer)
})
function close() {
  detailSeq++
  job.value = undefined
}
async function act(path: string, data: object, message: string, prompt = '') {
  const id = job.value?.id
  if (!id || busy.value) return
  busy.value = true
  try {
    if (prompt && !(await confirm(prompt))) return
    if (!live || job.value?.id !== id) return
    await api(endpoint + '/' + id + '/' + path, 'POST', data)
    ok(message)
    await load()
  } finally {
    busy.value = false
  }
}
function control(action: string) {
  const prompts: Record<string, string> = {
    resume:
      '已核对任务内容与联系授权？仅处理 ' +
      count('waiting') +
      ' 个待处理对象，任务按原定时间执行，过期则立即排队。每项需电脑确认。',
    cancel: '取消所有尚未开始的项目？已开始的操作仍需在电脑微信核实。',
  }
  void act(
    action,
    { confirmed: true },
    action === 'cancel' ? '已取消' : action === 'pause' ? '已暂停' : '已进入任务队列',
    prompts[action],
  )
}
function verify(row: Entry & { index: number }, success: boolean) {
  const text = success ? '已核实' : '未成功'
  void act(
    'verify/' + row.index,
    { outcome: success ? 'confirmed' : 'failed' },
    '已登记结果',
    '你已在微信中核对「' + row.name + '」的实际结果？将登记为「' + text + '」，该项不再自动处理。',
  )
}
function isPending(row: Entry) {
  return ['review', 'uncertain', 'manual'].includes(row.state) || (idle.value && row.state === 'waiting')
}
function counts(item: Summary) {
  return Object.entries(item.counts)
    .map(([k, n]) => jobLabels[k] + ' ' + n)
    .join(' · ')
}
</script>
<template>
  <div class="toolbar">
    <div class="column">
      <h3>微信任务</h3>
      <span class="hint">断线后暂停。手工处理的项目可在详情中逐项登记。</span>
    </div>
    <div class="actions">
      <el-button :icon="RefreshCw" @click="load">刷新</el-button>
      <el-button :icon="UserRoundPlus" type="primary" @click="$emit('apply')">添加好友</el-button>
    </div>
  </div>
  <div v-if="failed" class="pad"><div class="note amber">任务更新失败，请刷新后再核对。</div></div>
  <div v-else-if="!loading && !items.length" class="wx-empty">
    <ListChecks :size="32" />
    <h3>还没有微信任务</h3>
    <p>在好友或群聊勾选对象后写消息，也可以在这里发起微信好友申请。</p>
  </div>
  <button v-for="t in items" :key="t.id" class="wx-summary" @click="open(t.id)">
    <div class="column">
      <div class="actions">
        <b>#{{ t.id }} · {{ title(t.action) }} · {{ t.total }} 项</b>
        <span class="wx-status" :class="t.state">{{ jobLabels[t.state] }}</span>
      </div>
      <p>{{ t.action === 'join' ? '需邀请或扫码' : t.preview || '使用默认验证语' }}</p>
      <small>{{ counts(t) }}</small>
    </div>
    <div class="column wx-time">
      <span>
        {{ t.state === 'active' ? '下次处理' : '创建于' }}
        {{ fmt(t.state === 'active' ? t.next_at : t.created) }}
      </span>
      <small>{{ t.detail || '间隔 ' + t.interval + ' 秒' }}</small>
    </div>
    <ChevronRight :size="17" />
  </button>
  <div v-if="more || page > 1" class="pager">
    <span>第 {{ page }} 页</span>
    <div class="actions">
      <el-button :disabled="page <= 1" @click="turn(page - 1)">上一页</el-button>
      <el-button :disabled="!more" @click="turn(page + 1)">下一页</el-button>
    </div>
  </div>
  <el-dialog
    v-model="shown"
    width="690px"
    :title="job ? '任务 #' + job.id + ' · ' + title(job.action) : ''"
    append-to-body
    @closed="close"
  >
    <div v-if="job" class="stack wx-job">
      <div class="between">
        <div class="column">
          <strong>{{ jobLabels[job.state] }} · 共 {{ job.rows.length }} 项</strong>
          <small v-if="job.action === 'join'">手工清单 · {{ fmt(job.created) }}</small>
          <small v-else>
            间隔 {{ job.interval }} 秒 ·
            {{ job.state === 'active' ? '下次处理' : idle ? '原计划' : '创建于' }}
            {{ fmt(idle || job.state === 'active' ? job.next_at : job.created) }}
          </small>
        </div>
        <button class="icon-btn" aria-label="刷新详情" @click="load"><RefreshCw :size="16" /></button>
      </div>
      <div class="note" :class="{ amber: count('uncertain') || job.state === 'paused' }">
        {{ job.detail || '每项操作均需要电脑端确认。请在微信中核实实际结果。' }}
        <p v-if="count('uncertain')">请先逐项核实回执不明的记录，系统不会自动补发。</p>
        <p v-else-if="job.action !== 'join' && idle && !ready">
          可以手工处理并登记结果。自动排队需连接电脑并核对微信账号。
        </p>
        <p v-if="job.action !== 'join' && job.state === 'draft'">
          请先核对名单与授权。开始时将跳过未授权或重名的会话。
        </p>
      </div>
      <div class="actions wx-filter">
        <el-input v-model="term" placeholder="搜索对象" clearable />
        <el-select v-model="filter" placeholder="全部状态" clearable>
          <el-option v-for="s in states" :key="s" :value="s" :label="jobLabels[s]" />
        </el-select>
      </div>
      <div class="wx-entries">
        <article v-for="r in clipped" :key="r.index">
          <div class="between">
            <strong>
              {{ r.index + 1 }} · {{ job.action === 'apply' ? '申请' : kindName(r.kind) }} · {{ r.name }}
            </strong>
            <span class="wx-status" :class="r.state">{{ jobLabels[r.state] }}</span>
          </div>
          <p v-if="job.action !== 'join'">{{ renderText(job.body, r.name) || '使用默认验证语' }}</p>
          <small v-if="r.detail">{{ r.detail }} {{ r.at ? fmt(r.at, true) : '' }}</small>
          <div class="actions">
            <button v-if="job.body" class="text-link" @click="copy(renderText(job.body, r.name))">
              <ClipboardCopy :size="14" />
              复制正文
            </button>
            <button v-if="job.action === 'join'" class="text-link" @click="copy(r.name)">
              复制群名
            </button>
            <button v-if="job.action === 'apply'" class="text-link" @click="copy(r.name)">
              复制号码
            </button>
            <template v-if="isPending(r)">
              <el-button type="primary" link :disabled="busy" @click="verify(r, true)">
                {{ r.state === 'waiting' ? '已手动处理' : '核实成功' }}
              </el-button>
              <el-button link :disabled="busy" @click="verify(r, false)">登记未成功</el-button>
            </template>
          </div>
        </article>
        <p v-if="!filtered.length" class="pad hint">没有匹配的项目</p>
      </div>
      <Pager v-if="filtered.length > 15" v-model="detailPage" :total="filtered.length" :size="15" />
    </div>
    <template #footer>
      <div v-if="job" class="actions wx-foot">
        <el-button
          v-if="idle || job.state === 'active'"
          type="danger"
          link
          :disabled="busy"
          @click="control('cancel')"
        >
          取消任务
        </el-button>
        <span class="flex" />
        <el-button @click="shown = false">关闭</el-button>
        <el-button
          v-if="job.state === 'active'"
          :icon="Pause"
          :disabled="busy"
          @click="control('pause')"
        >
          暂停
        </el-button>
        <el-button
          v-if="job.action !== 'join' && idle"
          type="primary"
          :icon="Play"
          :disabled="!canResume || busy"
          @click="control('resume')"
        >
          {{ job.state === 'draft' ? '开始任务' : '手动继续' }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>
<style scoped>
.wx-empty {
  text-align: center;
  padding: 35px 20px 60px;
  color: var(--muted);
}
.wx-empty svg {
  margin-bottom: 10px;
  color: var(--primary);
}
.wx-empty p {
  margin-top: 10px;
  font-size: 13px;
  line-height: 1.7;
}
.wx-summary {
  padding: 18px 23px;
  display: grid;
  width: 100%;
  grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr) auto;
  align-items: center;
  gap: 14px;
  font-size: 13px;
  border-top: 1px solid var(--line);
  text-align: left;
  color: var(--body);
  overflow-wrap: anywhere;
}
.wx-summary:hover {
  background: var(--fog);
}
.wx-summary b {
  color: var(--ink);
  font-size: 14px;
}
.wx-time {
  text-align: right;
}
small,
.wx-time {
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
}
.wx-status {
  font-size: 12px;
  line-height: 1.5;
  padding: 3px 9px;
  border-radius: 16px;
  color: var(--muted);
  background: color-mix(in srgb, currentColor 10%, transparent);
  flex: none;
}
.active,
.working {
  color: var(--primary);
}
.paused,
.uncertain,
.review,
.manual,
.failed {
  color: var(--amber);
}
.confirmed {
  color: var(--good, #08835b);
}
.wx-job {
  gap: 13px;
  overflow-wrap: anywhere;
}
.wx-filter {
  flex-wrap: nowrap;
}
.wx-filter .el-input {
  flex: 1;
  min-width: 0;
}
.wx-entries {
  overflow: auto;
  max-height: 43vh;
  border: 1px solid var(--line);
  border-radius: 11px;
}
article {
  padding: 14px;
  font-size: 13px;
}
article + article {
  border-top: 1px solid var(--line);
}
article p {
  white-space: pre-wrap;
  line-height: 1.7;
  margin: 8px 0;
}
article .actions {
  margin-top: 8px;
  gap: 12px;
}
article .text-link {
  font-size: 12px;
  gap: 5px;
}
.wx-job :deep(.pager) {
  padding: 0;
}
@media (max-width: 670px) {
  .wx-summary {
    grid-template-columns: minmax(0, 1fr) auto;
    padding: 14px;
    gap: 8px;
  }
  .wx-time {
    grid-row: 2;
    grid-column: 1/-1;
    text-align: left;
    gap: 2px;
  }
  .wx-foot .el-button {
    padding: 0 8px;
  }
  .wx-foot :deep(.el-icon) {
    display: none;
  }
}
</style>
