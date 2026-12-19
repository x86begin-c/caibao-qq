<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowUpRight,
  ChevronRight,
  Inbox,
  UsersRound,
  UserRoundPlus,
  Settings2,
  ClipboardCheck,
  ScanLine,
  MessageCircle,
  Send,
  RefreshCw,
  MousePointerClick,
  ContactRound,
  CircleUserRound,
  Layers3,
  FileText,
  Clock3,
  ChartNoAxesCombined,
} from 'lucide-vue-next'
import { api, canWrite, isAdmin, listen, selected, state, tickets, type Row } from '../state'

const router = useRouter()
const summary = ref<Row>(),
  error = ref(false)
const aid = state.aid
const outgoing = ref(false)
let id = 0
async function update() {
  if (!aid) return
  const call = ++id
  try {
    const result = await api('/requests/summary?aid=' + aid, 'GET', undefined, true)
    if (call === id) {
      summary.value = result
      error.value = false
    }
  } catch {
    if (call === id) error.value = true
  }
}
listen(['tickets', 'contacts'], update)
const tasks = computed(() => {
  const s = summary.value
  return [
    {
      name: '好友申请',
      to: '/requests?kind=friend_request',
      count: s?.friend_request,
      icon: ContactRound,
    },
    {
      name: '入群与邀请',
      to: '/requests?kind=group_request',
      count: s?.group_request,
      icon: UsersRound,
    },
    { name: '未读消息', to: '/messages?unread=1', count: state.unread?.count, icon: MessageCircle },
    s?.unknown
      ? { name: '审批待核实', to: '/requests?status=unknown', count: s.unknown, icon: ClipboardCheck }
      : {
          name: '待提交与验证',
          to:
            s?.add_friend && s.join_group
              ? ''
              : s?.join_group
                ? '/requests?tab=groups'
                : '/requests?tab=friends',
          count: s ? s.add_friend + s.join_group : undefined,
          icon: Clock3,
        },
  ]
})
const shortcuts = computed(() =>
  canWrite.value
    ? [
        {
          name: '批量加好友',
          icon: UserRoundPlus,
          to: '/requests?tab=friends&start=friends',
          color: 'teal',
        },
        { name: '批量加群', icon: UsersRound, to: '/requests?tab=groups&start=groups', color: 'iris' },
        { name: '群发通知', icon: Send, to: '/tasks?bulk=group', color: 'sky-blue' },
        isAdmin.value
          ? { name: '自动规则', icon: Settings2, to: '/requests?tab=rules', color: 'gold' }
          : { name: '消息模板', icon: FileText, to: '/templates', color: 'gold' },
      ]
    : [
        { name: '好友管理', icon: ContactRound, to: '/friends', color: 'teal' },
        { name: '群组管理', icon: UsersRound, to: '/groups', color: 'iris' },
        { name: '数据统计', icon: ChartNoAxesCombined, to: '/stats', color: 'sky-blue' },
        { name: '定时任务', icon: Clock3, to: '/tasks', color: 'gold' },
      ],
)
const steps = [
  { name: '手机扫码', icon: ScanLine, desc: '用手机 QQ 扫描登录二维码' },
  { name: '确认账号', icon: CircleUserRound, desc: '在手机上核对账号并确认登录' },
  { name: '同步通讯录', icon: RefreshCw, desc: '账号上线后，获取好友和群组列表' },
]
</script>
<template>
  <section v-if="!selected" class="panel setup-steps">
    <div class="panel-title">
      <h3>
        <Layers3 :size="18" />
        接入个人 QQ
      </h3>
      <button class="text-link" @click="router.push('/accounts')">
        账号管理
        <ChevronRight :size="15" />
      </button>
    </div>
    <div class="steps" v-if="isAdmin">
      <div v-for="(item, i) in steps" :key="item.name" class="step">
        <span><component :is="item.icon" :size="23" :stroke-width="1.75" /></span>
        <div>
          <b>{{ i + 1 }}. {{ item.name }}</b>
          <p>{{ item.desc }}</p>
        </div>
        <ChevronRight class="next" v-if="i < 2" :size="17" />
      </div>
    </div>
    <div class="step other" v-else>请联系管理员接入个人 QQ，接入后可在顶部切换账号。</div>
  </section>
  <div v-else class="major daily">
    <section class="panel inbox-panel">
      <div class="panel-title">
        <h3>
          <Inbox :size="18" />
          申请与消息
          <small>{{ selected.qq }}</small>
        </h3>
        <button v-if="error" class="text-link" @click="update">
          重试
          <RefreshCw :size="14" />
        </button>
        <button v-else class="text-link" @click="router.push('/requests')">
          申请中心
          <ChevronRight :size="15" />
        </button>
      </div>
      <div class="brief-list">
        <button
          v-for="item in tasks"
          :key="item.name"
          @click="item.to ? router.push(item.to) : (outgoing = true)"
        >
          <component :is="item.icon" :size="17" :stroke-width="1.75" />
          <span>{{ item.name }}</span>
          <b class="number" :class="{ has: item.count }">{{ item.count?.toLocaleString() ?? '—' }}</b>
          <ChevronRight :size="15" />
        </button>
      </div>
    </section>
    <section class="panel launch">
      <div class="panel-title">
        <h3>
          <MousePointerClick :size="18" />
          快捷操作
        </h3>
        <button class="text-link" @click="tickets()">
          全部待办
          <ArrowUpRight :size="15" />
        </button>
      </div>
      <div class="quick">
        <button
          v-for="item in shortcuts"
          :key="item.name"
          :class="item.color"
          @click="router.push(item.to)"
        >
          <span><component :is="item.icon" :size="17" :stroke-width="1.95" /></span>
          {{ item.name }}
        </button>
      </div>
    </section>
    <el-dialog v-model="outgoing" title="待提交与验证" width="380px" append-to-body>
      <div class="stack pending-options">
        <button class="row" @click="router.push('/requests?tab=friends')">
          <UserRoundPlus :size="18" />
          添加好友
          <b>{{ summary?.add_friend }} 条</b>
          <ChevronRight :size="16" />
        </button>
        <button class="row" @click="router.push('/requests?tab=groups')">
          <UsersRound :size="18" />
          申请加群
          <b>{{ summary?.join_group }} 条</b>
          <ChevronRight :size="16" />
        </button>
      </div>
    </el-dialog>
  </div>
</template>
<style scoped>
.pending-options button {
  padding: 14px;
  background: var(--fog);
  border-radius: 11px;
}
.pending-options button:hover {
  color: var(--primary);
  background: var(--soft);
}
.pending-options b {
  margin-left: auto;
}
.panel-title {
  padding: 17px 21px 12px;
  min-height: 52px;
  gap: 8px;
}
.panel-title h3 svg {
  color: var(--primary);
}
.panel-title small {
  border-left: 1px solid var(--stroke);
  padding-left: 10px;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.01em;
}
.panel-title .text-link {
  font-size: 13px;
  white-space: nowrap;
}
.brief-list,
.quick {
  display: grid;
  gap: 9px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  padding: 0 20px 18px;
}
.brief-list {
  gap: 0 28px;
  padding-bottom: 14px;
}
.brief-list button,
.quick button,
.step {
  display: flex;
  gap: 9px;
  align-items: center;
}
.brief-list button {
  font-size: 14px;
  color: var(--body);
  min-height: 49px;
  white-space: nowrap;
}
.brief-list button:nth-child(-n + 2) {
  border-bottom: 1px solid var(--line);
}
.brief-list svg {
  color: var(--muted);
  flex: none;
}
.brief-list svg:last-child {
  color: var(--faint);
}
.brief-list b {
  margin-left: auto;
  background: var(--fog);
  padding: 3px 9px;
  border-radius: 9px;
  font-size: 13px;
  line-height: 1.22;
  min-width: 29px;
  max-width: 90px;
  font-weight: 600;
  text-overflow: ellipsis;
  overflow: hidden;
  color: var(--muted);
}
.brief-list b.has {
  color: var(--primary);
  background: var(--soft);
}
.quick button {
  color: var(--ink);
  background: color-mix(in srgb, var(--tone) 7%, var(--card));
  border-radius: 10px;
  min-height: 43px;
  padding: 8px 15px;
  font-size: 13px;
  font-weight: 530;
}
.quick span {
  display: inline-grid;
  place-items: center;
  color: var(--tone);
}
.teal {
  --tone: var(--primary);
}
.iris {
  --tone: var(--violet);
}
.sky-blue {
  --tone: var(--blue);
}
.gold {
  --tone: var(--amber);
}
.steps {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 4px 22px 24px;
  gap: clamp(15px, 2vw, 35px);
}
.step {
  gap: 13px;
  font-size: 14px;
}
.step.other {
  padding: 0 22px 20px;
  color: var(--body);
}
.step span {
  color: var(--primary);
  background: var(--soft);
  width: 45px;
  aspect-ratio: 1;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 14px;
}
.step:nth-child(2) span {
  color: var(--blue);
  background: color-mix(in srgb, currentColor 9%, var(--card));
}
.step:nth-child(3) span {
  color: var(--violet);
  background: color-mix(in srgb, currentColor 9%, var(--card));
}
.step p {
  margin-top: 5px;
  line-height: 1.6;
  color: var(--muted);
  font-size: 13px;
}
.next {
  margin-left: auto;
  color: var(--faint);
  flex: none;
}
@media (hover: hover) {
  .brief-list button:hover,
  .brief-list button:hover svg {
    color: var(--primary);
  }
  .quick button:hover {
    background: color-mix(in srgb, var(--tone) 14%, var(--card));
    color: var(--tone);
  }
}
@media (max-width: 1160px) {
  .quick,
  .brief-list {
    padding-inline: 16px;
  }
  .quick button {
    padding-inline: 10px;
    gap: 7px;
  }
  .brief-list {
    column-gap: 17px;
  }
  .brief-list button {
    gap: 6px;
    font-size: 13px;
  }
  .panel-title {
    padding-inline: 16px;
  }
  .steps {
    gap: 18px;
  }
  .step {
    gap: 10px;
  }
  .next {
    display: none;
  }
}
@media (max-width: 820px) {
  .quick {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
  .steps {
    grid-template-columns: 1fr;
    gap: 16px;
    padding: 0 16px 19px;
  }
  .step p {
    margin-top: 1px;
  }
}
@media (max-width: 625px) {
  .panel-title h3 {
    gap: 7px;
    font-size: 15px;
  }
  .panel-title h3 svg {
    display: none;
  }
  .panel-title {
    min-height: 44px;
    padding: 13px 15px 8px;
  }
  .brief-list {
    padding: 0 14px 8px;
    column-gap: 15px;
  }
  .brief-list button {
    min-height: 44px;
  }
  .brief-list svg:last-child {
    display: none;
  }
  .brief-list b {
    font-size: 12px;
    min-width: 24px;
    padding: 3px 6px;
    max-width: 48px;
  }
  .panel-title .text-link {
    font-size: 12px;
  }
  .quick {
    gap: 2px;
    padding: 4px 6px 16px;
  }
  .quick button {
    background: none;
    flex-direction: column;
    padding: 0;
    gap: 7px;
    font-size: 12px;
  }
  .quick span {
    width: 40px;
    height: 40px;
    border-radius: 13px;
    background: color-mix(in srgb, var(--tone) 11%, var(--card));
  }
  .quick svg {
    width: 20px;
    height: 20px;
  }
  .step p {
    font-size: 12px;
  }
}
@media (max-width: 370px) {
  .brief-list button {
    font-size: 12px;
    gap: 4px;
  }
  .brief-list svg {
    display: none;
  }
  .panel-title small {
    font-size: 11px;
    padding-left: 6px;
  }
  .panel-title .text-link {
    gap: 1px;
  }
}
</style>
