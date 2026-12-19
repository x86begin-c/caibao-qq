<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowUpRight,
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
} from 'lucide-vue-next'
import OverviewHero from '../components/OverviewHero.vue'
import OverviewActions from '../components/OverviewActions.vue'
import TaskMeter from '../components/TaskMeter.vue'
import MetricIcon from '../components/MetricIcon.vue'
import Trend from '../components/Trend.vue'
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
} from '../state'
const router = useRouter(),
  route = useRoute()
const detail = route.path === '/stats'
const days = ref(7),
  metric = ref('消息'),
  scope = ref(detail ? state.aid : 0),
  d = ref<Row>(),
  recent = ref<Row[]>([]),
  loading = ref(false),
  failed = ref(false)
let request = 0
async function load() {
  const id = ++request
  loading.value = true
  try {
    const [stats, logs] = await Promise.all([
      api('/stats' + query({ aid: scope.value || null, days: days.value })),
      detail
        ? Promise.resolve({ items: [] })
        : api('/logs' + query({ aid: scope.value || null, size: 5 })),
    ])
    if (id === request) {
      d.value = stats
      recent.value = logs.items
      failed.value = false
    }
  } catch {
    if (id === request) failed.value = true
  } finally {
    if (id === request) loading.value = false
  }
}
listen(['messages', 'jobs', 'contacts', 'tickets', 'accounts', 'logs'], load)
watch([days, scope], load)
const today = computed(() => d.value?.trend.at(-1) || {})
function visit(target: string) {
  if (detail && scope.value && scope.value !== state.aid) choose(scope.value)
  router.push(target)
}
function percent(n: number, t: number) {
  return t ? Math.round((n * 1000) / t) / 10 + '%' : '—'
}
const cards = computed(() =>
  !d.value
    ? []
    : [
        {
          title: '在线 QQ 账号',
          value: d.value.online,
          desc: '已接入 ' + d.value.total + ' 个账号',
          kind: 'online',
          to: '/accounts',
        },
        {
          title: '好友总数',
          value: d.value.friends,
          desc: '今日新增 ' + d.value.new_friends + ' 人',
          kind: 'friends',
          to: '/friends',
        },
        {
          title: '群组总数',
          value: d.value.groups,
          desc: '已加入群聊',
          kind: 'groups',
          to: '/groups',
        },
        {
          title: '今日发送消息',
          value: today.value.sent,
          desc: 'AI 回复 ' + today.value.ai + ' 次',
          kind: 'sent',
          to: '/messages',
        },
      ],
)
const more = computed(() =>
  !d.value
    ? []
    : [
        ['今日咨询人数', today.value.consult, MessagesSquare, 'blue'],
        ['今日新增好友', d.value.new_friends, UserRoundPlus, 'good'],
        ['AI 回复次数', today.value.ai, Bot, 'violet'],
        ['客户转化率', percent(d.value.won, d.value.leads), MailCheck, 'warn'],
      ],
)
const lines: Row = {
  消息: [
    ['sent', 'in', 'ai'],
    ['发送消息', '接收消息', 'AI 回复'],
  ],
  客户: [
    ['new', 'won', 'consult'],
    ['新增客户', '成交客户', '咨询人数'],
  ],
}
</script>
<template>
  <Heading v-if="detail" note="按账号和日期查看消息、任务和客户转化。">
    <el-select v-model="scope" aria-label="统计范围">
      <el-option label="全部账号" :value="0" />
      <el-option v-for="a in state.accounts" :key="a.id" :label="acct(a.id)" :value="a.id" />
    </el-select>
    <el-button :icon="RefreshCw" :loading="loading" @click="load">刷新</el-button>
  </Heading>
  <OverviewHero v-else @midnight="load" />
  <div v-if="failed" class="note amber between retry" role="alert">
    {{ d ? '数据更新失败，当前显示上一次的结果。' : '加载数据失败，请检查网络。' }}
    <el-button :icon="RefreshCw" :loading="loading" @click="load">重新加载</el-button>
  </div>
  <div v-else-if="!d" class="cards waiting" role="status" aria-label="正在加载运营数据">
    <el-skeleton class="panel" v-for="i in 4" :key="i" animated :rows="2" />
  </div>
  <div v-if="d" class="dash stack">
    <div class="cards">
      <button v-for="c in cards" :key="c.title" class="panel kpi" @click="visit(c.to)">
        <span class="metric-title">
          {{ c.title }}
          <ArrowUpRight :size="14" />
        </span>
        <strong class="number" :class="{ long: String(c.value).length > 5 }">
          {{ c.value.toLocaleString() }}
        </strong>
        <small>{{ c.desc }}</small>
        <MetricIcon :kind="c.kind" />
      </button>
    </div>
    <OverviewActions v-if="!detail" />
    <div class="cards" v-if="detail">
      <div v-for="v in more" :key="String(v[0])" class="panel mini row">
        <span class="tile" :class="v[3]"><component :is="v[2]" :size="19" /></span>
        <div>
          <p>{{ v[0] }}</p>
          <strong>{{ v[1] }}</strong>
        </div>
      </div>
    </div>
    <div class="major">
      <section class="panel trend-panel">
        <div class="panel-title">
          <h3>{{ metric === '客户' ? '客户转化趋势' : '消息收发趋势' }}</h3>
          <div class="inline">
            <el-segmented v-model="metric" :options="['消息', '客户']" size="small" />
            <el-select v-model="days" size="small" class="days-picker" aria-label="统计时间">
              <el-option v-for="n in [7, 14, 30, 90]" :key="n" :label="'近 ' + n + ' 天'" :value="n" />
            </el-select>
          </div>
        </div>
        <Trend :series="d.trend" :lines="lines[metric][0]" :names="lines[metric][1]" />
      </section>
      <TaskMeter :days="days" :success="d.success" :failed="d.failed" @tasks="visit('/tasks')" />
    </div>
    <div v-if="!detail" class="panel more">
      <button
        v-for="(v, i) in more"
        :key="String(v[0])"
        @click="
          router.push(
            i === 0
              ? '/messages'
              : i === 1
                ? '/friends'
                : i === 2
                  ? isAdmin
                    ? '/ai'
                    : '/stats'
                  : '/crm',
          )
        "
      >
        <component :is="v[2]" :class="v[3]" :size="19" />
        <span>{{ v[0] }}</span>
        <b>{{ v[1] }}</b>
      </button>
    </div>
    <div class="major">
      <section class="panel">
        <div class="panel-title">
          <h3>{{ detail ? '转化概况' : '最近动态' }}</h3>
          <button class="text-link" @click="visit(detail ? '/crm' : '/logs')">
            查看全部
            <ChevronRight :size="15" />
          </button>
        </div>
        <div v-if="detail" class="pad stack">
          <div
            v-for="v in [
              ['客户总数', d.leads],
              ['已授权客户', d.allowed],
              ['已成交客户', d.won],
            ]"
            :key="v[0]"
          >
            <div class="between">
              <span>{{ v[0] }}</span>
              <b>{{ v[1] }}</b>
            </div>
            <el-progress
              :percentage="d.leads ? (v[1] / d.leads) * 100 : 0"
              :show-text="false"
              :stroke-width="10"
              color="var(--primary)"
            />
          </div>
          <p class="hint">转化率按当前已成交客户占比计算。趋势按客户最近一次进入成交阶段的日期统计。</p>
        </div>
        <div class="updates" v-else>
          <div class="row" v-for="l in recent" :key="l.id">
            <span class="level" :class="l.level"></span>
            <span>{{ areas[l.area] || l.area }}</span>
            <span class="flex clamp" :title="l.body">{{ l.body }}</span>
            <small>{{ fmt(l.created, true) }}</small>
          </div>
          <Empty v-if="!recent.length" title="暂无动态" />
        </div>
      </section>
      <section class="panel">
        <div class="panel-title">
          <h3>系统运行状态</h3>
          <Badge
            :value="d.scheduler && state.live ? 'online' : 'warning'"
            :label="d.scheduler && state.live ? '正常' : '需检查'"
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
            <b>{{ state.live ? '已连接' : '正在重连' }}</b>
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
  </div>
</template>
<style scoped>
.retry {
  margin-bottom: 16px;
}
.waiting .panel {
  padding: 20px;
}
.cards {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space, 18px);
}
.dash {
  --space: 18px;
  gap: var(--space);
}
.kpi {
  padding: 17px 21px 16px;
  text-align: left;
  position: relative;
  isolation: isolate;
  transition:
    border-color 0.2s,
    box-shadow 0.2s,
    transform 0.2s;
}
.metric-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 540;
  color: var(--body);
}
.metric-title svg {
  opacity: 0;
  transition: opacity 0.18s;
}
.kpi strong {
  display: block;
  margin: 4px 0 5px;
  line-height: 1.27;
  font-size: 34px;
  font-weight: 670;
  color: var(--ink);
  letter-spacing: -0.045em;
  overflow-wrap: anywhere;
}
.kpi strong.long {
  font-size: clamp(22px, 1.8vw, 32px);
}
.kpi small,
.updates small {
  color: var(--muted);
}
.kpi .metric-art {
  position: absolute;
  top: 50%;
  right: 7.5%;
  width: clamp(40px, 3.45vw, 52px);
  transform: translateY(-50%);
  transition: transform 0.24s;
  z-index: -1;
}
.kpi:has(.long) .metric-art {
  opacity: 0.12;
}
@media (hover: hover) {
  .kpi:hover {
    box-shadow: var(--raised);
    transform: translateY(-2px);
    border-color: var(--el-color-primary-light-8);
  }
  .kpi:hover .metric-title {
    color: var(--primary);
  }
  .kpi:hover .metric-title svg {
    opacity: 1;
  }
  .kpi:hover .metric-art {
    transform: translateY(-53%) scale(1.05);
  }
}
.kpi:active {
  transform: scale(0.986);
}
.major {
  display: grid;
  grid-template-columns: minmax(0, 1.93fr) minmax(320px, 1fr);
  gap: var(--space);
}
.trend-panel .panel-title {
  padding-block: 18px 12px;
}
.trend-panel .inline {
  flex-wrap: nowrap;
}
.days-picker {
  width: 101px;
}
.trend-panel :deep(.el-segmented__item-label) {
  padding: 0 5px;
}
.trend-panel :deep(.el-select__wrapper) {
  border-radius: 9px;
}
.level {
  width: 7px;
  height: 7px;
  display: inline-block;
  border-radius: 50%;
  background: var(--accent);
  margin-right: 3px;
}
.level.error {
  background: var(--danger);
}
.more {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  padding: 19px 0;
}
.more button {
  padding: 0 22px;
  display: flex;
  align-items: center;
  gap: 9px;
  font-size: 13px;
  color: var(--body);
}
.more button + button {
  border-left: 1px solid var(--line);
}
.more button:hover {
  color: var(--primary);
}
.more b {
  font-size: 19px;
  margin-left: auto;
  color: var(--ink);
}
.mini {
  padding: 16px 20px;
  font-size: 13px;
}
.mini strong {
  font-size: 21px;
}
.health,
.updates {
  padding: 0 22px 16px;
  color: var(--body);
  font-size: 13px;
}
.health .between,
.updates .row {
  min-height: 39px;
}
.health span {
  display: flex;
  align-items: center;
  gap: 9px;
}
.health :deep(svg) {
  width: 16px;
  color: var(--muted);
}
.health b {
  font-weight: 500;
}
.updates .flex {
  color: var(--muted);
  padding-left: 7px;
}
.updates .row + .row {
  border-top: 1px solid var(--line);
}
.level.warning {
  background: var(--amber);
}
.el-progress {
  margin-top: 6px;
}

@media (max-width: 1160px) {
  .dash {
    --space: 13px;
  }
  .kpi {
    padding: 16px;
  }
  .kpi .metric-art {
    right: 5%;
    width: 44px;
  }
  .kpi strong {
    font-size: 30px;
  }
  .more button {
    padding-inline: 13px;
    gap: 6px;
  }
  .major {
    grid-template-columns: minmax(0, 1.75fr) minmax(281px, 1fr);
  }
  .trend-panel .inline {
    gap: 6px;
  }
  .mini {
    padding: 14px;
    gap: 8px;
  }
}
@media (max-width: 820px) {
  .major {
    grid-template-columns: 1fr;
  }
  .cards,
  .more {
    grid-template-columns: 1fr 1fr;
  }
  .more {
    gap: 16px 0;
  }
  .more button:nth-child(3) {
    border: 0;
  }
  .mini {
    padding: 13px;
  }
  .kpi .metric-art {
    width: 43px;
    right: 7%;
  }
}
@media (max-width: 540px) {
  .kpi {
    padding: 13px 14px;
  }
  .kpi .metric-art {
    width: 34px;
    right: 6%;
    top: 47%;
  }
  .metric-title {
    font-size: 13px;
  }
  .kpi small {
    font-size: 11px;
  }
  .kpi strong {
    font-size: 27px;
    margin: 3px 0;
  }
  .kpi strong.long {
    font-size: 21px;
  }
  .kpi:has(.long) .metric-art {
    opacity: 0.07;
  }
  .more button {
    font-size: 12px;
  }
  .mini .tile {
    width: 32px;
    height: 32px;
  }
  .updates {
    padding: 0 14px 15px;
  }
  .updates small {
    font-size: 10px;
  }
  .major .panel-title {
    gap: 8px;
  }
  .major h3 {
    font-size: 15px;
  }
  .dash {
    --space: 12px;
  }
  .days-picker {
    width: 94px;
  }
  .trend-panel .panel-title {
    padding-block: 14px;
  }
  .trend-panel :deep(.el-segmented__item-label) {
    padding: 0 2px;
  }
}
@media (max-width: 390px) {
  .kpi {
    padding: 12px;
  }
  .kpi .metric-art {
    width: 32px;
  }
  .cards {
    gap: 10px;
  }
  .more button {
    gap: 5px;
    padding-inline: 10px;
  }
  .more b {
    font-size: 17px;
  }
  .updates .row {
    gap: 6px;
    font-size: 12px;
  }
  .trend-panel .inline {
    gap: 4px;
  }
  .trend-panel .panel-title {
    padding-inline: 12px;
  }
  .days-picker {
    width: 85px;
  }
  .major h3 {
    font-size: 14px;
  }
}
@media (max-width: 355px) {
  .kpi .metric-art {
    top: 51%;
    right: 9px;
    width: 28px;
  }
  .kpi small {
    font-size: 10.5px;
  }
}
</style>
