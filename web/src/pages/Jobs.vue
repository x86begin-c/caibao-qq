<script setup lang="ts">
import { ref, computed, onMounted, watch, defineAsyncComponent } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  compactScreen,
  api,
  query,
  listen,
  fmt,
  stamp,
  ok,
  warn,
  state,
  canWrite,
  isAdmin,
  confirm,
  takeBroadcast,
  printableSchedule,
  fileText,
  download,
  triggers,
  tickets,
  type Row,
} from '../state'
import {
  Plus,
  Upload,
  Search,
  UsersRound,
  Clock3,
  Workflow,
  MoreHorizontal,
  History,
  CalendarClock,
  ListChecks,
} from 'lucide-vue-next'
import Composer from '../components/Composer.vue'
import Targets from '../components/Targets.vue'
import Audience from '../components/Audience.vue'
import ExecutionHistory from '../components/ExecutionHistory.vue'
import FlowPresets from '../components/FlowPresets.vue'
import JobCalendar from '../components/JobCalendar.vue'
import Timing from '../components/Timing.vue'
const FlowEditor = defineAsyncComponent(() => import('../components/FlowEditor.vue'))
const compact = compactScreen()
const bulk = ref<'user' | 'group' | 'selected'>()
const router = useRouter(),
  route = useRoute(),
  flow = route.path === '/workflows'
const allow = computed(() => (flow ? isAdmin.value : canWrite.value))
const items = ref<Row[]>([]),
  status = ref(''),
  q = ref(''),
  upload = ref<HTMLInputElement>()
const edit = ref(false),
  saving = ref(false),
  id = ref(0),
  form = ref<Row>({}),
  logId = ref(0),
  drawer = ref(false),
  focused = ref(Number(route.query.job) || 0)
const mode = flow ? 'flow' : 'send',
  label = flow ? '工作流' : '任务'
const day = ref<{ date: string; items: { id: number; at: number; repeat: boolean }[] }>()
const plan = computed(() => new Map(day.value?.items.map((item) => [item.id, item])))
const showCalendar = computed(
  () => !flow || day.value || items.value.some((i) => i.trigger === 'schedule' && i.state === 'active'),
)
function filterDay() {
  status.value = ''
  q.value = ''
  clearFocus()
}
const visible = computed(() => {
  const matches = items.value.filter(
    (j) =>
      (!focused.value || j.id === focused.value) &&
      (!day.value || (j.state === 'active' && plan.value.has(j.id))) &&
      (!status.value || status.value === j.state) &&
      j.name.toLowerCase().includes(q.value.trim().toLowerCase()),
  )
  return day.value
    ? matches.sort((a, b) => plan.value.get(a.id)!.at - plan.value.get(b.id)!.at)
    : matches
})
function nextLabel(j: Row, short = false) {
  if (day.value) {
    const entry = plan.value.get(j.id)
    return entry ? stamp(entry.at) + (entry.repeat ? ' 起 · 多次' : '') : '—'
  }
  return j.state !== 'active'
    ? '—'
    : j.trigger !== 'schedule'
      ? '等待事件'
      : j.next_at
        ? fmt(j.next_at, short)
        : '等待本轮结束'
}
function timing() {
  return { mode: 'now', at: null, time: '09:00', weekday: 0, day: 1, cron: '' }
}
async function load() {
  items.value = await api('/jobs' + query({ aid: state.aid, kind: mode }))
}
listen(['jobs', 'tickets'], load)
function viewLogs(j?: Row) {
  logId.value = j?.id || 0
  drawer.value = true
}
function sanitize(d: Row) {
  return {
    name: d.name,
    kind: mode,
    trigger: d.trigger,
    account: state.aid,
    schedule: d.schedule,
    payload: d.payload,
  }
}
async function show(j?: Row, duplicate = false, initial?: 'user' | 'group' | 'selected') {
  bulk.value = initial
  id.value = j && !duplicate ? j.id : 0
  if (j) {
    const d = await api('/jobs/' + j.id)
    form.value = sanitize(d)
    if (duplicate) {
      form.value.name += ' 副本'
      if (d.schedule.mode === 'once') form.value.schedule.at = null
    }
  } else {
    form.value = {
      name: '',
      kind: mode,
      trigger: flow ? 'private' : 'schedule',
      account: state.aid,
      schedule: timing(),
      payload: flow
        ? { nodes: [{ id: 'start', type: 'start', x: 0, y: 0 }], edges: [], keyword: '', target: null }
        : { targets: [], body: '', image: '' },
    }
  }
  if (initial === 'selected') {
    const targets = takeBroadcast()
    if (!targets?.length || flow) return warn('所选名单已失效，请返回好友管理重新勾选')
    form.value.payload.targets = targets
    form.value.name = '好友群发 · ' + targets.length + ' 人'
  } else if (!j && !flow && route.query.template) {
    const t = await api('/templates/' + route.query.template)
    form.value.name = t.name
    form.value.payload.body = t.body
    form.value.payload.image = t.image
  }
  edit.value = true
}
async function save(data: Row) {
  if (!data.name.trim()) return warn('请填写名称')
  if (!flow && (!data.payload.targets.length || (!data.payload.body.trim() && !data.payload.image)))
    return warn('请选择发送对象并填写消息内容')
  const count = data.payload.targets?.length || 0
  const immediate = data.trigger === 'schedule' && data.schedule.mode === 'now'
  if (
    (immediate || count > 1) &&
    !(await confirm(
      (count > 1 ? '将向 ' + count + ' 个对象逐条群发。' : '') +
        (immediate ? '保存后将立即开始执行。' : '保存后将按计划执行。') +
        '请确认账号、发送对象和内容。',
      immediate ? '确认立即执行' : '确认群发计划',
    ))
  )
    return
  saving.value = true
  try {
    const j = await api('/jobs' + (id.value ? '/' + id.value : ''), id.value ? 'PUT' : 'POST', data)
    edit.value = false
    ok(j.state === 'paused' ? '已保存，任务仍为暂停状态' : '已保存并启用')
    load()
  } finally {
    saving.value = false
  }
}
async function control(j: Row, action: string) {
  if (
    action === 'cancel' &&
    !(await confirm('取消后无法恢复，待审核的执行也将结束。已提交的发送请求无法撤回。'))
  )
    return
  if (action === 'resume' && !(await confirm('恢复后将按计划执行，已过期的单次任务可能立即执行。')))
    return
  await api('/jobs/' + j.id + '/' + action, 'POST')
  ok('状态已更新')
  load()
}
async function command(j: Row, cmd: string) {
  if (cmd === 'edit' || cmd === 'copy') return show(j, cmd === 'copy')
  if (cmd === 'export') {
    const d = sanitize(await api('/jobs/' + j.id))
    download(
      'workflow-' + j.id + '.json',
      JSON.stringify(
        { version: 1, name: d.name, trigger: d.trigger, schedule: d.schedule, payload: d.payload },
        null,
        2,
      ),
    )
  } else await control(j, cmd)
}
async function importFlow(e: Event) {
  const f = fileText(e)
  if (!f) return
  if (f.size > 12_000_000) return warn('文件最大 12 MB')
  let d
  try {
    d = JSON.parse(await f.text())
  } catch {
    return warn('无法读取 JSON 文件')
  }
  if (d?.version !== 1) return warn('不支持的工作流文件版本')
  loadDraft(await api('/flows/validate', 'POST', sanitize(d)))
}
function loadDraft(checked: Row) {
  if (!flow || !allow.value || checked.account !== state.aid || edit.value) return
  id.value = 0
  form.value = checked
  edit.value = true
  ok('已载入，请核对目标及各节点后保存')
}
const jobPath = route.path
onMounted(openJob)
watch(() => route.fullPath, openJob, { flush: 'post' })
async function openJob() {
  if (
    route.path === jobPath &&
    (route.query.new || route.query.template || route.query.bulk) &&
    allow.value
  ) {
    await show(
      undefined,
      false,
      route.query.bulk === 'selected'
        ? 'selected'
        : route.query.bulk === 'group'
          ? 'group'
          : route.query.bulk === 'user'
            ? 'user'
            : undefined,
    )
    if (route.path === jobPath) router.replace(route.path)
  }
}
function clearFocus() {
  focused.value = 0
  if (route.query.job) router.replace(route.path)
}
function clearFilters() {
  day.value = undefined
  clearFocus()
  q.value = ''
  status.value = ''
}
</script>
<template>
  <Heading
    :note="
      flow ? '通过触发器、条件和动作编排账号的自动运营流程。' : '按北京时间管理单次和循环发送计划。'
    "
  >
    <el-button v-if="flow" :icon="ListChecks" @click="tickets('review')">人工审批</el-button>
    <template v-if="flow && allow">
      <input ref="upload" hidden type="file" accept=".json,application/json" @change="importFlow" />
      <el-button :icon="Upload" @click="upload?.click()">导入</el-button>
    </template>
    <el-button v-if="!flow && allow" :icon="UsersRound" @click="show(undefined, false, 'user')">
      新建群发
    </el-button>
    <el-button v-if="allow" type="primary" :icon="Plus" @click="show()">新建{{ label }}</el-button>
  </Heading>
  <FlowPresets v-if="flow && allow" @open="loadDraft" />
  <JobCalendar v-if="showCalendar" v-model="day" :kind="mode" :rows="items" @filter="filterDay" />
  <section class="panel">
    <div class="toolbar">
      <div class="actions">
        <el-input v-model="q" :prefix-icon="Search" :placeholder="'搜索' + label + '名称'" clearable />
        <el-select
          v-model="status"
          clearable
          placeholder="全部状态"
          aria-label="任务状态"
          @change="day = undefined"
        >
          <el-option label="运行中" value="active" />
          <el-option label="已暂停" value="paused" />
          <el-option label="已取消" value="cancelled" />
          <el-option label="已完成" value="done" />
          <el-option label="失败" value="failed" />
        </el-select>
      </div>
      <button class="text-link" @click="viewLogs()">
        <History :size="16" />
        账号执行记录
      </button>
    </div>
    <div v-if="focused" class="note between job-focus">
      <span>已定位到{{ label }} #{{ focused }}</span>
      <button class="text-link" @click="clearFocus">查看全部{{ label }}</button>
    </div>
    <Empty
      v-if="!visible.length"
      :icon="flow ? Workflow : Clock3"
      :title="(q || status || focused || day ? '没有匹配的' : '暂无') + label"
      :note="
        q || status || focused || day
          ? day
            ? '当天没有符合条件的排期。'
            : '更改名称或清除状态筛选。'
          : flow
            ? '选择触发条件并连接第一个动作。'
            : '选择已授权对象和消息内容，安排发送时间。'
      "
    >
      <el-button v-if="q || status || focused || day" @click="clearFilters">清除筛选</el-button>
    </Empty>
    <template v-else-if="compact">
      <article class="narrow-row" v-for="j in visible" :key="j.id">
        <div class="between">
          <div class="cell-person">
            <span class="tile" :class="flow ? 'violet' : 'good'">
              <component :is="flow ? Workflow : CalendarClock" :size="18" />
            </span>
            <div class="flex">
              <b class="clamp">{{ j.name }}</b>
              <p>#{{ j.id }} · {{ j.count }} {{ flow ? '个节点' : '个对象' }}</p>
              <p v-if="!flow && (j.success || j.failed)">
                累计成功 {{ j.success }} · 失败 {{ j.failed }}
              </p>
            </div>
          </div>
          <Badge :value="j.state" />
        </div>
        <div class="about">
          {{ j.trigger === 'schedule' ? printableSchedule(j.schedule) : triggers[j.trigger] }}
          <span v-if="j.next_at && j.state === 'active'">
            · {{ day ? '当日' : '下次' }} {{ nextLabel(j, true) }}
          </span>
          <p class="danger" v-if="j.detail">{{ j.detail }}</p>
        </div>
        <div class="actions">
          <el-button link type="primary" @click="viewLogs(j)">记录</el-button>
          <el-button
            v-if="allow && ['active', 'paused'].includes(j.state)"
            link
            type="primary"
            @click="control(j, j.state === 'active' ? 'pause' : 'resume')"
          >
            {{ j.state === 'active' ? '暂停' : '恢复' }}
          </el-button>
          <el-dropdown v-if="allow" trigger="click" @command="(c: string) => command(j, c)">
            <button aria-label="更多操作" class="icon-btn"><MoreHorizontal /></button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="edit" v-if="['active', 'paused'].includes(j.state)">
                  编辑{{ label }}
                </el-dropdown-item>
                <el-dropdown-item command="copy">复制为新{{ label }}</el-dropdown-item>
                <el-dropdown-item command="export" v-if="flow">导出 JSON</el-dropdown-item>
                <el-dropdown-item v-if="['active', 'paused'].includes(j.state)" command="cancel" divided>
                  <span class="danger">取消{{ label }}</span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </article>
    </template>
    <el-table v-else :data="visible">
      <el-table-column :label="label + '名称'" min-width="200">
        <template #default="{ row: j }">
          <div class="cell-person">
            <span class="tile" :class="flow ? 'violet' : 'good'">
              <component :is="flow ? Workflow : CalendarClock" :size="18" />
            </span>
            <div class="flex">
              <b class="clamp" :title="j.name">{{ j.name }}</b>
              <p>#{{ j.id }} · {{ j.count }} {{ flow ? '个节点' : '个对象' }}</p>
              <p v-if="!flow && (j.success || j.failed)">
                累计成功 {{ j.success }} · 失败 {{ j.failed }}
              </p>
            </div>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="108">
        <template #default="{ row: j }"><Badge :value="j.state" /></template>
      </el-table-column>
      <el-table-column label="触发规则" min-width="142">
        <template #default="{ row: j }">
          {{ j.trigger === 'schedule' ? printableSchedule(j.schedule) : triggers[j.trigger] }}
        </template>
      </el-table-column>
      <el-table-column :label="day ? day.date.slice(5) + ' 执行时间' : '下次执行'" min-width="163">
        <template #default="{ row: j }">{{ nextLabel(j) }}</template>
      </el-table-column>
      <el-table-column label="最近异常" min-width="132" show-overflow-tooltip>
        <template #default="{ row: j }">
          <span :class="{ danger: j.detail }">{{ j.detail || '—' }}</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" :width="allow ? 179 : 100" fixed="right">
        <template #default="{ row: j }">
          <div class="actions">
            <el-button link type="primary" @click="viewLogs(j)">记录</el-button>
            <el-button
              v-if="allow && ['active', 'paused'].includes(j.state)"
              link
              type="primary"
              @click="control(j, j.state === 'active' ? 'pause' : 'resume')"
            >
              {{ j.state === 'active' ? '暂停' : '恢复' }}
            </el-button>
            <el-dropdown v-if="allow" trigger="click" @command="(c: string) => command(j, c)">
              <button aria-label="更多操作" class="icon-btn"><MoreHorizontal /></button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="edit" v-if="['active', 'paused'].includes(j.state)">
                    编辑{{ label }}
                  </el-dropdown-item>
                  <el-dropdown-item command="copy">复制为新{{ label }}</el-dropdown-item>
                  <el-dropdown-item command="export" v-if="flow">导出 JSON</el-dropdown-item>
                  <el-dropdown-item
                    v-if="['active', 'paused'].includes(j.state)"
                    command="cancel"
                    divided
                  >
                    <span class="danger">取消{{ label }}</span>
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </template>
      </el-table-column>
    </el-table>
  </section>
  <div class="note" style="margin-top: 16px">
    {{
      flow
        ? '事件触发后会执行所有匹配的工作流，已匹配时不再触发默认 AI 回复。人工审核在待办中心处理。'
        : '任务按名单顺序执行。暂停后会保存剩余进度，恢复时从未发送的对象继续。取消不会撤回已提交的消息。'
    }}
  </div>
  <FlowEditor v-if="flow && edit" :initial="form" :saving="saving" @close="edit = false" @save="save" />
  <el-drawer
    v-if="!flow"
    v-model="edit"
    :title="id ? '编辑任务' : bulk ? '新建群发' : '新建任务'"
    size="590px"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form v-if="form.payload" label-position="top" class="job-form">
      <div class="job-section">
        <span>1</span>
        任务与对象
      </div>
      <el-form-item label="任务名称" required>
        <el-input v-model="form.name" maxlength="100" placeholder="输入便于识别的名称" />
      </el-form-item>
      <el-form-item label="接收对象" required>
        <Audience v-model="form.payload.targets" :initial="bulk === 'selected' ? undefined : bulk" />
        <Targets v-model="form.payload.targets" auto scope="job" />
      </el-form-item>
      <div class="job-section">
        <span>2</span>
        消息内容
      </div>
      <Composer v-model:body="form.payload.body" v-model:image="form.payload.image" />
      <div class="job-section">
        <span>3</span>
        执行时间
      </div>
      <Timing v-model="form.schedule" />
    </el-form>
    <template #footer>
      <el-button @click="edit = false">取消</el-button>
      <el-button type="primary" @click="save(form)" :loading="saving">
        {{
          form.schedule?.mode === 'now'
            ? form.payload?.targets?.length > 1
              ? '确认群发'
              : '保存并执行'
            : '保存任务'
        }}
      </el-button>
    </template>
  </el-drawer>
  <ExecutionHistory v-model="drawer" :aid="state.aid" :kind="mode" :jid="logId || undefined" />
</template>
<style scoped>
.job-focus {
  margin: 0 20px 16px;
}
.job-section {
  display: flex;
  align-items: center;
  gap: 9px;
  font-weight: 650;
  font-size: 15px;
  margin: 20px 0 17px;
  border-top: 1px solid var(--line);
  padding-top: 19px;
}
.job-section:first-child {
  margin-top: 0;
  border: 0;
  padding-top: 0;
}
.job-section span {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 8px;
  background: var(--soft);
  color: var(--primary);
  font-size: 12px;
}
@media (max-width: 720px) {
  .job-section {
    margin: 16px 0 13px;
    padding-top: 16px;
  }
  .toolbar .actions {
    flex-wrap: nowrap;
  }
  .toolbar .actions .el-input {
    flex: 1;
  }
  .toolbar .actions .el-select {
    flex: none;
    width: 112px;
  }
}
</style>
