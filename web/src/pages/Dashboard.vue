<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowUpRight,
  ArrowRight,
  ChevronRight,
  MessagesSquare,
  UserRoundPlus,
  Bot,
  ListChecks,
  Server,
  Activity,
  Clock3,
  Layers3,
  MailCheck,
  RefreshCw,
  Download,
  AlertCircle,
  ArrowDownToLine,
  CircleAlert,
  Table2,
  Info,
  CheckCircle2,
  Radio,
  FileText,
  ReceiptText,
} from 'lucide-vue-next'
import OverviewHero from '../components/OverviewHero.vue'
import OverviewActions from '../components/OverviewActions.vue'
import TaskMeter from '../components/TaskMeter.vue'
import MetricIcon from '../components/MetricIcon.vue'
import Trend from '../components/Trend.vue'
import ExecutionHistory from '../components/ExecutionHistory.vue'
import ReportTable from '../components/ReportTable.vue'
import { charts, labels, percent, dayString, saveDailyReport, type Report } from '../reports'
import {
  choose,
  api,
  state,
  query,
  listen,
  fmt,
  tickets,
  isAdmin,
  acct,
  areas,
  type Row,
  stamp,
} from '../state'
const ReportRange = defineAsyncComponent(() => import('../components/ReportRange.vue'))
const ReportComparison = defineAsyncComponent(() => import('../components/ReportComparison.vue'))
const router = useRouter()
const route = useRoute()
const detail = route.path === '/stats'
const preference = 'caibao.overview.current.' + state.user?.id
const days = ref(7),
  end = ref(''),
  metric = ref('消息')
const scope = ref(detail ? state.aid : localStorage.getItem(preference) ? state.aid : 0)
const d = ref<Report>()
const recent = ref<Row[]>([])
const loading = ref(false),
  failed = ref(false),
  logFailure = ref(false)
const table = ref(false)
const drawer = ref(false)
const drill = ref({ since: 0, until: 0, filter: '' })
const now = ref(Math.floor(Date.now() / 1000))
const range = computed(() => ({
  aid: scope.value || null,
  days: days.value,
  end: end.value || undefined,
  compare: detail,
}))
const chart = computed(() => charts[metric.value])
const today = computed(() => d.value?.trend.at(-1))
let request = 0,
  logRequest = 0,
  timer = 0,
  again = false
async function load() {
  const id = ++request
  loading.value = true
  try {
    const data = await api<Report>('/stats' + query(range.value), 'GET', undefined, true)
    if (id === request) {
      d.value = data
      failed.value = false
      now.value = data.ts
    }
  } catch {
    if (id === request) failed.value = true
  } finally {
    if (id === request) {
      loading.value = false
      if (again) {
        again = false
        void load()
      }
    }
  }
}
async function logs() {
  if (detail) return
  const id = ++logRequest
  try {
    const { items } = await api(
      '/logs' + query({ aid: scope.value || null, size: 5 }),
      'GET',
      undefined,
      true,
    )
    if (id === logRequest) {
      recent.value = items
      logFailure.value = false
    }
  } catch {
    if (id === logRequest) logFailure.value = true
  }
}
function refresh() {
  // Coalesce bursts instead of letting a busy socket invalidate every in-flight request.
  if (loading.value) again = true
  else void load()
}
listen(['messages', 'jobs', 'contacts', 'tickets', 'accounts'], refresh)
listen(['logs'], logs)
watch([scope, days, end], () => {
  d.value = undefined
  failed.value = false
  table.value = drawer.value = false
  again = false
  void load()
})
watch(scope, (v) => {
  if (!detail) {
    if (v) localStorage.setItem(preference, '1')
    else localStorage.removeItem(preference)
    recent.value = []
    void logs()
  }
})
onMounted(() => {
  if (!detail) return
  let date = dayString(Math.floor(Date.now() / 1000))
  timer = window.setInterval(() => {
    const next = dayString(Math.floor(Date.now() / 1000))
    if (next !== date) {
      date = next
      refresh()
    }
  }, 30000)
})
onUnmounted(() => {
  clearInterval(timer)
  request++
  logRequest++
})
function visit(path: string) {
  if (detail && scope.value && state.aid !== scope.value) choose(scope.value)
  router.push(path)
}
function records(filter = '', day?: string) {
  if (!d.value) return
  const since = day ? Date.parse(day + 'T00:00:00+08:00') / 1000 : d.value.since
  drill.value = { filter, since, until: day ? since + 86400 : d.value.until }
  drawer.value = true
}
function save() {
  if (!failed.value && d.value) saveDailyReport(d.value, scope.value)
}
const cards = computed(() => {
  const r = d.value,
    t = today.value
  if (!r || !t) return []
  return [
    {
      title: '在线 QQ 账号',
      value: r.online,
      before: '已接入',
      number: r.total,
      after: '个账号',
      kind: 'online',
      to: '/accounts',
    },
    {
      title: '好友总数',
      value: r.friends,
      before: '今日新增',
      number: r.new_friends,
      after: '人',
      kind: 'friends',
      to: '/friends',
    },
    {
      title: '群组总数',
      value: r.groups,
      before: '群成员',
      number: r.group_members,
      after: '人次',
      kind: 'groups',
      to: '/groups',
    },
    {
      title: '今日发送消息',
      value: t.sent,
      before: 'AI 回复',
      number: t.ai,
      after: '次',
      kind: 'sent',
      to: '/messages',
    },
  ]
})
const more = computed(() => {
  const r = d.value,
    t = today.value
  if (!r || !t) return []
  return [
    {
      title: '今日咨询人数',
      value: t.consult.toLocaleString(),
      icon: MessagesSquare,
      color: 'blue',
      to: '/messages',
    },
    {
      title: '今日新增好友',
      value: r.new_friends.toLocaleString(),
      icon: UserRoundPlus,
      color: 'good',
      to: '/friends',
    },
    {
      title: 'AI 回复次数',
      value: t.ai.toLocaleString(),
      icon: Bot,
      color: 'violet',
      to: isAdmin.value ? '/ai' : '/stats',
    },
    { title: '客户转化率', value: percent(r.won, r.leads), icon: MailCheck, color: 'warn', to: '/crm' },
  ]
})
const activityIcons: Record<string, typeof FileText> = {
  connection: Radio,
  system: Server,
  delivery: ArrowUpRight,
  sync: RefreshCw,
  job: Clock3,
  auth: CheckCircle2,
  audit: ReceiptText,
  ai: Bot,
}
</script>
<template>
  <Heading
    v-if="detail"
    class="report-heading"
    note="按北京时间统计消息、任务与客户变化，支持对比上一周期。"
  >
    <el-select v-model="scope" aria-label="统计范围">
      <el-option label="全部账号" :value="0" />
      <el-option v-for="a in state.accounts" :key="a.id" :label="acct(a.id)" :value="a.id" />
    </el-select>
    <ReportRange v-model:days="days" v-model:end="end" :now="now" />
    <el-button :icon="RefreshCw" :loading="loading" @click="refresh">刷新</el-button>
    <el-button type="primary" :icon="Download" :disabled="!d || failed" @click="save">
      导出报表
    </el-button>
  </Heading>
  <OverviewHero v-else v-model="scope" @midnight="refresh" />
  <div v-if="failed" class="note amber between retry" role="alert">
    {{ d ? '更新失败，当前显示上次加载的结果。' : '加载数据失败，请检查网络。' }}
    <el-button :icon="RefreshCw" :loading="loading" @click="refresh">重新加载</el-button>
  </div>
  <div v-else-if="!d" class="cards waiting" role="status" aria-label="正在加载运营数据">
    <el-skeleton class="panel" v-for="i in 4" :key="i" animated :rows="2" />
  </div>
  <div v-if="d" class="dash" :class="{ detail }">
    <ReportComparison v-if="detail" :report="d" />
    <div class="cards" v-else>
      <button v-for="c in cards" :key="c.title" class="panel kpi" :class="c.kind" @click="visit(c.to)">
        <span class="metric-title">
          {{ c.title }}
          <ArrowUpRight :size="14" />
        </span>
        <strong class="number" :class="{ long: String(c.value).length > 5 }">
          {{ c.value.toLocaleString() }}
        </strong>
        <small>
          {{ c.before }}
          <b>{{ c.number.toLocaleString() }}</b>
          {{ c.after }}
        </small>
        <MetricIcon :kind="c.kind" />
      </button>
    </div>
    <div v-if="!detail && d.failed" class="notice">
      <div>
        <AlertCircle :size="17" />
        <span>
          近 {{ days }} 天有
          <b>{{ d.failed.toLocaleString() }}</b>
          次任务执行失败
        </span>
      </div>
      <button @click="records('failed')">
        查看原因
        <ArrowRight :size="15" />
      </button>
    </div>
    <div class="major priority">
      <section class="panel trend-panel">
        <div class="panel-title">
          <h3>{{ chart.title }}</h3>
          <div class="inline">
            <el-segmented
              v-model="metric"
              :options="Object.keys(charts)"
              size="small"
              aria-label="趋势指标"
            />
            <el-select
              v-if="!detail"
              v-model="days"
              size="small"
              class="days-picker"
              aria-label="统计时间"
            >
              <el-option v-for="n in [7, 14, 30, 90]" :key="n" :label="'近 ' + n + ' 天'" :value="n" />
            </el-select>
          </div>
        </div>
        <Trend :series="d.trend" :lines="chart.fields" :names="chart.fields.map((k) => labels[k])" />
        <div class="graph-actions">
          <small>
            <i :class="{ online: state.live && !failed }" />
            {{ state.live && !failed ? '更新于' : '数据截至' }} {{ stamp(d.ts) }}
            <span class="zone">· 北京时间</span>
          </small>
          <div>
            <button class="text-link" @click="table = true" v-if="!detail">
              <Table2 :size="15" />
              每日明细
            </button>
            <button class="text-link" @click="save" :disabled="failed" v-if="!detail">
              <ArrowDownToLine :size="15" />
              导出
            </button>
            <button class="text-link" @click="records()" v-if="detail">
              执行记录
              <ChevronRight :size="15" />
            </button>
          </div>
        </div>
      </section>
      <TaskMeter
        v-if="detail"
        :days="days"
        :fixed="!!end"
        :success="d.success"
        :failed="d.failed"
        @records="records"
      />
      <OverviewActions v-else />
    </div>
    <ReportTable
      v-if="detail"
      :report="d"
      :scope="scope"
      :disabled="failed"
      @runs="(day, f) => records(f, day)"
    />
    <div v-else class="major">
      <section class="panel recent">
        <div class="panel-title">
          <h3>最近动态</h3>
          <button class="text-link" @click="visit('/logs' + query({ aid: scope || null }))">
            全部日志
            <ChevronRight :size="15" />
          </button>
        </div>
        <div v-if="logFailure" class="note amber between">
          日志加载失败
          <button class="text-link" @click="logs">重试</button>
        </div>
        <div class="updates" v-else>
          <div v-for="l in recent" :key="l.id" class="row">
            <span class="event-icon" :class="l.level">
              <component
                :is="l.level === 'error' ? CircleAlert : activityIcons[l.area] || FileText"
                :size="16"
              />
            </span>
            <b>{{ areas[l.area] || l.area }}</b>
            <span class="flex clamp" :title="l.body">{{ l.body }}</span>
            <small>{{ fmt(l.created, true) }}</small>
          </div>
          <Empty v-if="!recent.length" title="暂无动态" />
        </div>
      </section>
      <TaskMeter :days="days" :success="d.success" :failed="d.failed" @records="records" />
    </div>
    <div v-if="!detail" class="panel more">
      <button v-for="v in more" :key="v.title" @click="visit(v.to)">
        <component :is="v.icon" :class="v.color" :size="18" />
        <span>{{ v.title }}</span>
        <b>{{ v.value }}</b>
      </button>
    </div>
    <div class="major">
      <section class="panel">
        <div class="panel-title">
          <h3>
            客户转化概况
            <small>当前</small>
          </h3>
          <button class="text-link" @click="visit('/crm')">
            客户管理
            <ChevronRight :size="15" />
          </button>
        </div>
        <div class="pad stack funnel">
          <div
            v-for="v in [
              { name: '客户总数', n: d.leads },
              { name: '已授权客户', n: d.allowed },
              { name: '已成交客户', n: d.won },
            ]"
            :key="v.name"
          >
            <div class="between">
              <span>{{ v.name }}</span>
              <b>{{ v.n.toLocaleString() }}</b>
            </div>
            <el-progress
              :percentage="d.leads ? (v.n / d.leads) * 100 : 0"
              :show-text="false"
              :stroke-width="7"
              color="var(--primary)"
            />
          </div>
          <p class="hint">
            <Info :size="14" />
            {{
              d.leads
                ? '已成交客户占全部客户的 ' + percent(d.won, d.leads) + '，授权与成交独立统计。'
                : '新增客户后，系统会按成交人数计算转化率。'
            }}
          </p>
        </div>
      </section>
      <section class="panel">
        <div class="panel-title">
          <h3>系统运行状态</h3>
          <Badge
            :value="d.scheduler && state.live && !failed ? 'online' : 'warning'"
            :label="d.scheduler && state.live && !failed ? '正常' : '需检查'"
          />
        </div>
        <div class="health">
          <div class="between">
            <span>
              <Server />
              数据库
            </span>
            <b>{{ d.database === 'sqlite' ? 'SQLite' : 'PostgreSQL' }}</b>
          </div>
          <div class="between">
            <span>
              <Activity />
              实时连接
            </span>
            <b :class="{ good: state.live }">{{ state.live ? '已连接' : '正在重连' }}</b>
          </div>
          <div class="between">
            <span>
              <Clock3 />
              任务调度器
            </span>
            <b>{{ d.scheduler ? '运行中' : '停止' }}</b>
          </div>
          <div class="between">
            <span>
              <Layers3 />
              生效中的任务
            </span>
            <b>{{ d.active }}</b>
          </div>
          <div class="between">
            <span>
              <ListChecks />
              到期跟进
            </span>
            <button class="text-link" @click="tickets('follow')">{{ d.due }} 项待办</button>
          </div>
        </div>
      </section>
    </div>
    <el-dialog
      v-model="table"
      width="1180px"
      title="运营报表"
      class="day-detail"
      destroy-on-close
      append-to-body
    >
      <ReportTable :report="d" :scope="scope" :disabled="failed" @runs="(day, f) => records(f, day)" />
    </el-dialog>
    <ExecutionHistory
      v-model="drawer"
      :aid="scope || undefined"
      :since="drill.since"
      :until="drill.until"
      :filter="drill.filter"
    />
  </div>
</template>
<style scoped>
.dash {
  display: grid;
  gap: var(--grid-gap);
  grid-template-columns: minmax(0, 1fr);
}
.cards,
.major,
.more {
  display: grid;
  gap: var(--grid-gap);
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.major {
  grid-template-columns: minmax(0, 1.98fr) minmax(315px, 1fr);
}
.waiting > * {
  padding: 18px 24px;
}
.retry {
  margin-bottom: 16px;
}
.kpi {
  position: relative;
  text-align: left;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: start;
  padding: 17px clamp(17px, 1.48vw, 26px);
  min-height: 126px;
  transition:
    box-shadow 0.2s,
    border-color 0.2s,
    transform 0.2s;
}
.kpi > *:not(.metric-art) {
  position: relative;
  z-index: 1;
}
.metric-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 510;
  color: var(--body);
}
.metric-title svg {
  opacity: 0;
  transform: translate(-3px, 3px);
  transition:
    transform 0.2s,
    opacity 0.2s;
}
.kpi strong {
  font-size: clamp(28px, 2.25vw, 40px);
  font-weight: 690;
  letter-spacing: -0.038em;
  line-height: 1.28;
  margin: 4px 0;
}
.kpi strong.long {
  font-size: clamp(23px, 1.85vw, 32px);
}
.kpi small {
  color: var(--muted);
  font-size: 12px;
}
.kpi small b {
  color: var(--body);
  font-size: 12px;
  font-weight: 570;
  margin: 0 1px;
}
.metric-art {
  width: clamp(55px, 5vw, 85px);
  position: absolute;
  right: 7%;
  top: 50%;
  transform: translateY(-50%);
  transition: transform 0.28s;
}
@media (hover: hover) {
  .kpi:hover {
    box-shadow: var(--raised);
    border-color: var(--el-color-primary-light-8);
    transform: translateY(-2px);
  }
  .kpi:hover .metric-art {
    transform: translateY(-54%) rotate(-4deg);
  }
  .kpi:hover .metric-title {
    color: var(--primary);
  }
  .kpi:hover .metric-title svg {
    transform: none;
    opacity: 1;
  }
}
.notice,
.notice div,
.notice button,
.graph-actions,
.graph-actions small,
.graph-actions > div,
.health span,
.funnel p {
  display: flex;
  align-items: center;
  gap: 8px;
}
.notice {
  background: color-mix(in srgb, var(--amber) 7%, var(--card));
  color: var(--amber);
  border: 1px solid color-mix(in srgb, var(--amber) 18%, var(--card));
  justify-content: space-between;
  padding: 3px 16px;
  border-radius: 12px;
  font-size: 13px;
}
.notice button {
  min-height: 36px;
  font-weight: 600;
  flex: none;
}
.notice button:hover {
  text-decoration: underline;
}
.trend-panel {
  display: flex;
  flex-direction: column;
  min-height: 353px;
}
.trend-panel .panel-title {
  padding-bottom: 12px;
}
.trend-panel :deep(.el-segmented) {
  --el-segmented-item-selected-color: var(--primary);
  --el-segmented-item-selected-bg-color: var(--card);
  --el-segmented-bg-color: var(--fog);
  padding: 3px;
  height: 31px;
  border-radius: 9px;
}
.trend-panel :deep(.el-segmented__item-selected) {
  box-shadow: 0 1px 4px #14233f15;
  border: 1px solid var(--line);
  border-radius: 7px;
}
.trend-panel :deep(.el-segmented__item) {
  padding: 0 12px;
  font-size: 12px;
  font-weight: 530;
}
.days-picker {
  width: 97px;
}
.days-picker :deep(.el-select__wrapper) {
  border-radius: 8px;
  height: 30px;
  font-size: 12px;
}
.graph-actions {
  padding: 10px 23px 14px;
  justify-content: space-between;
  color: var(--muted);
  font-size: 12px;
}
.graph-actions small {
  gap: 6px;
  font-size: 11px;
}
.graph-actions i {
  display: inline-block;
  width: 6px;
  height: 6px;
  background: var(--faint);
  border-radius: 50%;
}
.graph-actions i.online {
  background: var(--green);
}
.graph-actions > div {
  gap: 18px;
}
.graph-actions .text-link {
  font-size: 12px;
  color: var(--body);
  min-height: 26px;
}
.graph-actions .text-link:hover {
  color: var(--primary);
}
.recent .panel-title {
  padding-bottom: 11px;
  min-height: 50px;
}
.updates {
  padding: 0 23px 13px;
}
.updates .row {
  gap: 11px;
  font-size: 13px;
  color: var(--body);
  height: 43px;
}
.updates .row + .row {
  border-top: 1px solid color-mix(in srgb, var(--line) 72%, transparent);
}
.updates b {
  min-width: 64px;
  font-weight: 540;
  color: var(--ink);
}
.updates small {
  font-size: 12px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.event-icon {
  color: var(--primary);
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  background: var(--pale);
  border-radius: 9px;
}
.event-icon.warning {
  background: color-mix(in srgb, var(--amber) 10%, var(--card));
  color: var(--amber);
}
.event-icon.error {
  background: color-mix(in srgb, var(--danger) 10%, var(--card));
  color: var(--danger);
}
.more {
  gap: 0;
  padding-block: 16px;
}
.more button {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--body);
  font-size: 13px;
  padding: 0 22px;
  min-height: 34px;
}
.more button + button {
  border-left: 1px solid var(--line);
}
.more button:hover {
  color: var(--primary);
}
.more button b {
  font-size: 19px;
  color: var(--ink);
  margin-left: auto;
}
.funnel {
  gap: 14px;
}
.funnel .between {
  margin-bottom: 6px;
  font-size: 13px;
}
.funnel p svg {
  flex: none;
}
.health {
  font-size: 13px;
  display: grid;
  gap: 15px;
  padding: 1px 23px 24px;
}
.health span {
  color: var(--body);
  gap: 11px;
}
.health svg {
  color: var(--muted);
  height: 16px;
  width: 16px;
}
.health b {
  font-weight: 570;
}
@media (max-width: 1260px) {
  .kpi {
    padding-inline: 17px;
  }
  .metric-art {
    width: 57px;
    right: 6%;
  }
  .kpi:has(.long) .metric-art {
    opacity: 0.25;
  }
  .major {
    grid-template-columns: minmax(0, 1fr) minmax(293px, 33%);
  }
  .more button {
    padding-inline: 16px;
    gap: 8px;
  }
  .trend-panel .panel-title {
    padding-inline: 19px;
  }
  .trend-panel :deep(.el-segmented__item) {
    padding-inline: 9px;
  }
}
@media (max-width: 1100px) {
  .major {
    grid-template-columns: minmax(0, 1fr) 280px;
  }
  .kpi {
    min-height: 116px;
    padding: 14px 15px;
  }
  .metric-title {
    font-size: 13px;
  }
  .metric-art {
    width: 46px;
    top: 48%;
  }
  .metric-title svg {
    display: none;
  }
  .graph-actions {
    padding-inline: 16px;
  }
  .graph-actions > div {
    gap: 12px;
  }
  .zone {
    display: none;
  }
  .days-picker {
    width: 89px;
  }
  .trend-panel .panel-title {
    padding: 16px;
    gap: 5px;
  }
  .trend-panel :deep(.el-segmented__item) {
    padding-inline: 7px;
  }
  .more button {
    font-size: 12px;
  }
  .more button b {
    font-size: 16px;
  }
}
@media (max-width: 900px) {
  .major {
    grid-template-columns: 1fr;
  }
  .priority :deep(.daily) {
    order: -1;
  }
  .trend-panel {
    min-height: 355px;
  }
  .trend-panel :deep(.el-segmented__item) {
    padding-inline: 12px;
  }
  .more {
    grid-template-columns: 1fr 1fr;
    row-gap: 10px;
  }
  .more button:nth-child(3) {
    border: 0;
  }
}
@media (max-width: 720px) {
  .cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .kpi {
    min-height: 105px;
    padding: 12px 14px;
  }
  .kpi strong {
    font-size: 25px;
    margin: 3px 0;
  }
  .kpi strong.long {
    font-size: 22px;
  }
  .kpi small,
  .kpi small b {
    font-size: 11px;
  }
  .metric-art {
    width: clamp(40px, 12vw, 60px);
  }
  .trend-panel {
    min-height: 332px;
  }
  .trend-panel .panel-title {
    padding: 15px 15px 13px;
    min-height: 60px;
    gap: 9px;
  }
  .trend-panel .inline {
    gap: 7px;
  }
  .trend-panel :deep(.el-segmented__item) {
    padding-inline: 7px;
  }
  .graph-actions {
    padding-top: 2px;
    padding-bottom: 8px;
  }
  .graph-actions .text-link {
    min-height: 36px;
  }
  .updates {
    padding: 0 15px 12px;
  }
  .updates .row {
    display: grid;
    grid-template-columns: auto 1fr auto;
    gap: 2px 9px;
    height: auto;
    padding: 10px 0;
  }
  .updates .event-icon {
    grid-row: span 2;
    height: 32px;
    width: 32px;
  }
  .updates span.flex {
    grid-column: 2/4;
    grid-row: 2;
    font-size: 12px;
  }
  .updates small {
    font-size: 11px;
  }
  .health {
    padding: 0 16px 20px;
  }
  .more {
    padding-block: 10px;
    row-gap: 4px;
  }
  .more button {
    padding-inline: 12px;
    gap: 6px;
  }
  .more button svg {
    width: 16px;
    flex-shrink: 0;
  }
  .notice {
    padding-inline: 11px;
    font-size: 12px;
  }
  .notice button,
  .notice div {
    gap: 5px;
  }
  .notice button {
    min-height: 40px;
  }
}
@media (max-width: 450px) {
  .trend-panel .panel-title h3 {
    font-size: 15px;
  }
  .trend-panel .panel-title .inline {
    gap: 4px;
  }
  .trend-panel :deep(.el-segmented__item) {
    padding-inline: 6px;
  }
  .days-picker {
    width: 85px;
  }
  .days-picker :deep(.el-select__wrapper) {
    padding-inline: 8px;
  }
}
@media (max-width: 380px) {
  .kpi {
    padding-inline: 11px;
  }
  .metric-art {
    width: 37px;
  }
  .kpi strong {
    font-size: 23px;
  }
  .metric-title {
    font-size: 12px;
  }
  .kpi small,
  .kpi small b {
    font-size: 10px;
  }
  .more button svg {
    display: none;
  }
  .graph-actions {
    padding-inline: 12px;
  }
  .graph-actions small {
    font-size: 10px;
  }
  .trend-panel .panel-title {
    gap: 8px;
  }
  .trend-panel :deep(.el-segmented__item) {
    padding-inline: 9px;
  }
  .trend-panel .panel-title .inline {
    flex: auto;
    justify-content: space-between;
  }
}
.report-heading :deep(.el-select) {
  width: 154px;
}
@media (max-width: 740px) {
  .report-heading :deep(.actions) {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    width: 100%;
  }
  .report-heading :deep(.el-select),
  .report-heading :deep(.pick-period) {
    width: 100%;
  }
  .report-heading :deep(.pick-period) {
    padding: 0 5px;
  }
}
@media (max-width: 420px) {
  .report-heading :deep(.pick-period .el-icon) {
    display: none;
  }
  .report-heading :deep(.pick-period span) {
    margin: 0;
    font-size: 12px;
  }
}
</style>
