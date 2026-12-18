<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Plus,
  ArrowUpRight,
  ChevronRight,
  Radio,
  ContactRound,
  MessagesSquare,
  Send,
  Users,
  UserRoundPlus,
  Bot,
  CalendarDays,
  ListChecks,
  Server,
  Activity,
  Clock3,
  Layers3,
  MailCheck,
  RefreshCw,
} from 'lucide-vue-next'
import Trend from '../components/Trend.vue'
import {
  api,
  state,
  query,
  listen,
  fmt,
  tickets,
  canWrite,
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
  loading = ref(false)
let request = 0
async function load() {
  const id = ++request
  loading.value = true
  try {
    const [stats, logs] = await Promise.all([
      api('/stats' + query({ aid: scope.value || null, days: days.value })),
      api('/logs' + query({ aid: scope.value || null, size: 5 })),
    ])
    if (id === request) {
      d.value = stats
      recent.value = logs.items
    }
  } finally {
    if (id === request) loading.value = false
  }
}
listen(['messages', 'jobs', 'contacts', 'tickets', 'accounts', 'logs'], load)
watch([days, scope], load)
const today = computed(() => d.value?.trend.at(-1) || {})
const total = computed(() => (d.value ? d.value.success + d.value.failed : 0))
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
          desc: '共 ' + d.value.total + ' 个接入账号',
          icon: Radio,
          to: '/accounts',
          c: 'good',
        },
        {
          title: '好友总数',
          value: d.value.friends,
          desc: '今日新增 ' + d.value.new_friends + ' 人',
          icon: ContactRound,
          to: '/friends',
          c: 'blue',
        },
        {
          title: '群组总数',
          value: d.value.groups,
          desc: '已加入的群聊',
          icon: Users,
          to: '/groups',
          c: 'violet',
        },
        {
          title: '今日发送消息',
          value: today.value.sent,
          desc: 'AI 回复 ' + today.value.ai + ' 次',
          icon: Send,
          to: '/messages',
          c: 'warn',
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
const date = computed(() =>
  new Intl.DateTimeFormat('zh-CN', { dateStyle: 'full', timeZone: 'Asia/Shanghai' }).format(new Date()),
)
</script>
<template>
  <Heading :note="detail ? '查看消息趋势、任务结果与客户转化情况。' : date + '  ·  全部账号数据'">
    <template v-if="detail">
      <el-select v-model="scope" aria-label="统计范围">
        <el-option label="全部账号" :value="0" />
        <el-option v-for="a in state.accounts" :key="a.id" :label="acct(a.id)" :value="a.id" />
      </el-select>
      <el-button :icon="RefreshCw" :loading="loading" @click="load">刷新</el-button>
    </template>
    <template v-else>
      <el-button :icon="CalendarDays" @click="tickets()">
        待办中心
        <span v-if="state.pending">· {{ state.pending }}</span>
      </el-button>
      <el-button
        type="primary"
        :icon="Plus"
        v-if="canWrite && (state.aid || isAdmin)"
        @click="router.push(state.aid ? '/tasks?new=1' : '/accounts?new=1')"
      >
        {{ state.aid ? '新建任务' : '接入 QQ 账号' }}
      </el-button>
    </template>
  </Heading>
  <div v-if="d" class="dash stack">
    <div class="cards">
      <button v-for="c in cards" :key="c.title" class="panel kpi" @click="router.push(c.to)">
        <span class="between">
          <span>{{ c.title }}</span>
          <span class="tile" :class="c.c"><component :is="c.icon" :size="20" /></span>
        </span>
        <strong class="number">{{ c.value.toLocaleString() }}</strong>
        <div class="between">
          <small>{{ c.desc }}</small>
          <ArrowUpRight :size="15" />
        </div>
      </button>
    </div>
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
      <section class="panel">
        <div class="panel-title">
          <h3>{{ metric === '客户' ? '客户转化趋势' : '消息收发趋势' }}</h3>
          <div class="inline">
            <el-segmented v-model="metric" :options="['消息', '客户']" size="small" />
            <el-select v-model="days" size="small" style="width: 99px" aria-label="统计时间">
              <el-option v-for="n in [7, 14, 30, 90]" :key="n" :label="'近 ' + n + ' 天'" :value="n" />
            </el-select>
          </div>
        </div>
        <Trend :series="d.trend" :lines="lines[metric][0]" :names="lines[metric][1]" />
      </section>
      <section class="panel results">
        <div class="panel-title">
          <h3>任务执行情况</h3>
          <small>近 {{ days }} 天</small>
        </div>
        <div
          class="donut"
          :style="{
            background: total
              ? 'conic-gradient(var(--primary) ' + percent(d.success, total) + ',#ef9778 0)'
              : 'var(--line)',
          }"
        >
          <div>
            <strong>{{ percent(d.success, total) }}</strong>
            <small>任务成功率</small>
          </div>
        </div>
        <div class="result-grid">
          <div>
            <span>
              <i />
              执行成功
            </span>
            <h2>
              {{ d.success }}
              <small>次</small>
            </h2>
          </div>
          <div>
            <span>
              <i class="fail" />
              执行失败
            </span>
            <h2>
              {{ d.failed }}
              <small>次</small>
            </h2>
          </div>
          <div>
            <span>失败率</span>
            <h2>{{ percent(d.failed, total) }}</h2>
          </div>
        </div>
      </section>
    </div>
    <div v-if="!detail" class="panel more">
      <button
        v-for="(v, i) in more"
        :key="String(v[0])"
        @click="
          router.push(i === 0 ? '/messages' : i === 1 ? '/friends' : i === 2 && isAdmin ? '/ai' : '/crm')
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
          <router-link class="text-link" :to="detail ? '/crm' : '/logs'">
            查看全部
            <ChevronRight :size="15" />
          </router-link>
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
            <span>{{ areas[l.area] }}</span>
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
.dash {
  gap: 18px;
}
.cards {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px;
}
.kpi {
  text-align: left;
  padding: 16px 21px 17px;
  color: var(--body);
  transition: 0.2s;
}
.kpi:hover {
  border-color: color-mix(in srgb, var(--primary) 40%, var(--line));
  box-shadow: 0 6px 18px #124c570a;
  transform: translateY(-2px);
}
.kpi .tile {
  width: 36px;
  height: 36px;
}
.kpi strong {
  font-size: 32px;
  font-weight: 600;
  color: var(--ink);
  display: block;
  line-height: 1.3;
  margin: 0 0 9px;
  letter-spacing: -0.015em;
}
.kpi .between:last-child,
.updates small {
  color: var(--muted);
}
.major {
  display: grid;
  grid-template-columns: minmax(0, 1.9fr) minmax(314px, 1fr);
  gap: 18px;
}
.results {
  display: flex;
  flex-direction: column;
}
.donut {
  width: 151px;
  height: 151px;
  border-radius: 50%;
  margin: auto;
  display: grid;
  place-items: center;
  position: relative;
}
.donut div {
  background: var(--card);
  width: 125px;
  height: 125px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 1px;
}
.donut strong {
  font-size: 27px;
}
.donut small,
.result-grid span {
  font-size: 12px;
  color: var(--muted);
}
.result-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  text-align: center;
  padding: 0 10px;
  margin: 25px 0 24px;
}
.result-grid > div + div {
  border-left: 1px solid var(--line);
}
.result-grid i,
.level {
  width: 7px;
  height: 7px;
  display: inline-block;
  border-radius: 50%;
  background: var(--primary);
  margin-right: 3px;
}
.result-grid .fail,
.level.error {
  background: #ef9778;
}
.result-grid h2 {
  margin-top: 5px;
  font-size: 19px;
}
.result-grid small {
  color: var(--muted);
  font-weight: 400;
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
  .cards,
  .major,
  .dash {
    gap: 13px;
  }
  .kpi {
    padding: 14px 16px;
  }
  .more button {
    padding: 0 13px;
    gap: 5px;
  }
  .major {
    grid-template-columns: minmax(0, 1.6fr) minmax(284px, 1fr);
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
    gap: 15px 0;
  }
  .more button:nth-child(3) {
    border: 0;
  }
  .kpi strong {
    font-size: 28px;
  }
  .mini {
    padding: 13px;
  }
}
@media (max-width: 490px) {
  .kpi {
    padding: 12px 13px;
    font-size: 13px;
  }
  .kpi .tile {
    width: 31px;
    height: 31px;
  }
  .kpi small {
    font-size: 11px;
  }
  .kpi strong {
    margin-top: 2px;
  }
  .cards {
    gap: 10px;
  }
  .more button {
    font-size: 12px;
  }
  .mini .tile {
    width: 32px;
    height: 32px;
  }
  .updates {
    padding: 0 13px 16px;
  }
  .updates small {
    font-size: 10px;
  }
  .major .panel-title {
    gap: 8px;
  }
  .major h3 {
    font-size: 14px;
  }
}
</style>
