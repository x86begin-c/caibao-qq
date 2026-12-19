<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  BookOpenText,
  Bot,
  CalendarPlus,
  Check,
  LayoutGrid,
  PanelTop,
  SlidersHorizontal,
  UserRoundCheck,
  Workflow,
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
const defaults = computed(() =>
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
const catalog = computed(() => {
  const choices = [
    ...defaults.value,
    { name: '待办中心', icon: ClipboardCheck, to: 'tickets', color: 'teal' },
    { name: '数据统计', icon: ChartNoAxesCombined, to: '/stats', color: 'sky-blue' },
    { name: '客户管理', icon: UserRoundCheck, to: '/crm', color: 'iris' },
    { name: '消息模板', icon: FileText, to: '/templates', color: 'gold' },
    { name: '实时消息', icon: MessageCircle, to: '/messages', color: 'sky-blue' },
    { name: '知识库', icon: BookOpenText, to: '/knowledge', color: 'teal' },
    { name: '工作流', icon: Workflow, to: '/workflows', color: 'iris' },
    { name: '账号管理', icon: PanelTop, to: '/accounts', color: 'sky-blue' },
  ]
  if (canWrite.value)
    choices.push({ name: '新建任务', icon: CalendarPlus, to: '/tasks?new=1', color: 'gold' })
  if (isAdmin.value) choices.push({ name: 'AI 客服', icon: Bot, to: '/ai', color: 'iris' })
  return new Map(choices.map((c) => [c.to, c]))
})
const editing = ref(false)
const key = 'caibao.shortcuts.' + state.user?.id
const draft = ref<string[]>([])
function initial() {
  const saved = localStorage.getItem(key)?.split('|') || []
  if (saved.length === 4 && new Set(saved).size === 4 && saved.every((k) => catalog.value.has(k)))
    return saved
  return defaults.value.map((item) => item.to)
}
const saved = ref(initial())
const shortcuts = computed(() => saved.value.map((k) => catalog.value.get(k)!))
function pick(to: string) {
  if (draft.value.includes(to)) draft.value = draft.value.filter((v) => v !== to)
  else if (draft.value.length < 4) draft.value.push(to)
}
function save() {
  if (draft.value.length !== 4) return
  saved.value = draft.value.slice()
  localStorage.setItem(key, saved.value.join('|'))
  editing.value = false
}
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
    <button v-if="isAdmin" class="access-action" @click="router.push('/accounts')">
      <span>选择 QQ 接入方式</span>
      <ChevronRight :size="16" />
    </button>
  </section>
  <div v-else class="daily">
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
          <LayoutGrid :size="18" />
          快捷操作
        </h3>
        <button
          class="arrange text-link"
          @click="
            () => {
              draft = saved.slice()
              editing = true
            }
          "
          aria-label="自定义快捷操作"
        >
          <SlidersHorizontal :size="14" />
          自定义
        </button>
      </div>
      <div class="quick">
        <button
          v-for="item in shortcuts"
          :key="item.name"
          :class="item.color"
          @click="item.to === 'tickets' ? tickets() : router.push(item.to)"
        >
          <span><component :is="item.icon" :size="20" :stroke-width="1.95" /></span>
          {{ item.name }}
        </button>
      </div>
    </section>
    <el-dialog v-model="editing" title="自定义快捷操作" width="520px" append-to-body>
      <p class="hint">选择 4 个入口，按选择顺序排列。偏好保存在当前浏览器。</p>
      <div class="arrange-grid">
        <button
          v-for="item in catalog.values()"
          :key="item.to"
          :class="item.color"
          :aria-pressed="draft.includes(item.to)"
          :disabled="draft.length === 4 && !draft.includes(item.to)"
          @click="pick(item.to)"
        >
          <component :is="item.icon" :size="17" />
          {{ item.name }}
          <b v-if="draft.includes(item.to)">{{ draft.indexOf(item.to) + 1 }}</b>
        </button>
      </div>
      <template #footer>
        <button class="text-link" style="margin-right: auto" @click="draft = defaults.map((i) => i.to)">
          恢复默认
        </button>
        <el-button @click="editing = false">取消</el-button>
        <el-button type="primary" :icon="Check" :disabled="draft.length !== 4" @click="save">
          保存 ({{ draft.length }}/4)
        </el-button>
      </template>
    </el-dialog>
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
.daily {
  display: grid;
  gap: var(--grid-gap);
  grid-template-rows: minmax(200px, 1fr) auto;
  min-width: 0;
}
.panel-title {
  min-height: 48px;
  padding: 17px 21px 10px;
  gap: 6px;
}
.panel-title h3 {
  gap: 8px;
}
.panel-title h3 svg {
  color: var(--primary);
}
.panel-title .text-link {
  font-size: 12px;
  line-height: 24px;
}
.panel-title small {
  font-weight: 450;
  letter-spacing: 0.015em;
  padding-left: 10px;
  border-left: 1px solid var(--stroke);
  line-height: 1.25;
}
.inbox-panel,
.setup-steps {
  display: flex;
  flex-direction: column;
}
.brief-list {
  padding: 0 15px 12px;
  display: grid;
  flex: 1;
}
.brief-list button {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 5px 7px;
  border-radius: 8px;
  color: var(--body);
  font-size: 13px;
  white-space: nowrap;
  transition: background 0.15s;
}
.brief-list button:hover,
.quick button:hover {
  background: var(--fog);
  color: var(--primary);
}
.brief-list svg {
  color: var(--muted);
  flex: none;
}
.brief-list svg:last-child {
  color: var(--faint);
}
.brief-list b {
  background: var(--fog);
  font-size: 13px;
  color: var(--muted);
  line-height: 21px;
  padding-inline: 9px;
  min-width: 28px;
  font-weight: 600;
  border-radius: 8px;
  margin-left: auto;
}
.brief-list .has {
  background: var(--soft);
  color: var(--primary);
}
.arrange {
  color: var(--muted);
}
.quick {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  padding: 0 10px 13px;
  gap: 2px;
}
.quick button {
  font-size: 12px;
  color: var(--body);
  white-space: nowrap;
  display: grid;
  justify-items: center;
  gap: 7px;
  padding: 6px 0 4px;
  border-radius: 10px;
}
.quick span,
.step span {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  background: color-mix(in srgb, var(--tone) 11%, var(--card));
  color: var(--tone);
  border-radius: 13px;
  transition: transform 0.16s;
  flex-shrink: 0;
}
.quick button:hover span {
  transform: translateY(-2px);
}
.teal {
  --tone: var(--primary);
}
.sky-blue {
  --tone: var(--green);
}
.iris {
  --tone: var(--violet);
}
.gold {
  --tone: var(--amber);
}
.steps {
  display: grid;
  gap: 15px;
  flex: 1;
  padding: 10px 22px 18px;
}
.step {
  --tone: var(--primary);
  display: flex;
  gap: 13px;
  align-items: center;
}
.step b {
  font-size: 14px;
}
.step p {
  font-size: 12px;
  margin-top: 3px;
}
.step:nth-child(2) {
  --tone: var(--violet);
}
.step:nth-child(3) {
  --tone: var(--green);
}
.step .next {
  display: none;
}
.step.other {
  padding: 22px;
  color: var(--muted);
}
.access-action {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 46px;
  padding: 0 21px;
  color: var(--primary);
  font-weight: 550;
  background: var(--pale);
  font-size: 13px;
}
.access-action:hover {
  background: var(--soft);
}
.pending-options button {
  background: var(--fog);
  border-radius: 10px;
  padding: 17px;
}
.pending-options button:hover {
  background: var(--soft);
}
.pending-options button b {
  margin-left: auto;
}
.arrange-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-top: 18px;
}
.arrange-grid button {
  border: 1px solid var(--line);
  color: var(--body);
  height: 50px;
  display: flex;
  gap: 7px;
  align-items: center;
  padding: 0 11px;
  font-size: 13px;
  border-radius: 11px;
}
.arrange-grid button svg {
  color: var(--tone);
}
.arrange-grid button[aria-pressed='true'],
.arrange-grid button:enabled:hover {
  border-color: var(--el-color-primary-light-7);
  background: var(--pale);
  color: var(--primary);
}
.arrange-grid b {
  flex: none;
  margin-left: auto;
  background: var(--accent);
  color: white;
  border-radius: 50%;
  width: 17px;
  height: 17px;
  line-height: 17px;
  font-size: 11px;
}
@media (max-width: 1210px) and (min-width: 901px) {
  .panel-title {
    padding-inline: 16px;
  }
  .panel-title h3 svg {
    display: none;
  }
  .quick {
    padding-inline: 5px;
  }
  .brief-list {
    padding-inline: 10px;
  }
  .steps {
    padding-inline: 16px;
  }
}
@media (max-width: 900px) {
  .daily {
    grid-template-columns: 1.25fr 1fr;
    grid-template-rows: auto;
  }
  .inbox-panel {
    min-height: 149px;
  }
  .quick {
    padding-bottom: 15px;
  }
  .brief-list {
    grid-template-columns: 1fr 1fr;
    gap: 3px 9px;
  }
  .brief-list button {
    gap: 7px;
    padding-inline: 5px;
    min-height: 41px;
  }
  .brief-list b {
    font-size: 12px;
    min-width: 24px;
    padding-inline: 6px;
  }
  .brief-list svg:last-child {
    display: none;
  }
  .steps {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    padding-inline: 16px;
  }
}
@media (max-width: 720px) {
  .daily {
    grid-template-columns: 1fr;
  }
  .panel-title {
    padding: 14px 15px 8px;
    min-height: 43px;
  }
  .panel-title h3 {
    font-size: 15px;
  }
  .panel-title h3 svg {
    width: 16px;
  }
  .inbox-panel {
    min-height: 0;
  }
  .brief-list {
    padding: 0 12px 10px;
    gap: 1px 13px;
  }
  .brief-list button {
    min-height: 42px;
  }
  .quick {
    padding: 0 7px 10px;
  }
  .quick span {
    height: 37px;
    width: 37px;
  }
  .steps {
    grid-template-columns: 1fr;
    gap: 18px;
  }
  .access-action {
    padding-inline: 16px;
  }
  .arrange-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }
}
@media (max-width: 380px) {
  .brief-list button {
    font-size: 12px;
    gap: 4px;
  }
  .brief-list button svg {
    width: 15px;
  }
  .brief-list {
    gap: 0 6px;
    padding-inline: 8px;
  }
  .panel-title small {
    display: none;
  }
  .arrange-grid button {
    padding-inline: 6px;
  }
}
</style>
