import { createRouter, createWebHashHistory } from 'vue-router'
import {
  LayoutDashboard,
  Inbox,
  Users,
  MessagesSquare,
  MessageCircleMore,
  ContactRound,
  PanelsTopLeft,
  Clock3,
  Workflow,
  Bot,
  BookOpenText,
  PlugZap,
  ChartNoAxesCombined,
  ScrollText,
  Settings2,
  UserRoundCog,
  MessageCircle as WeChatIcon,
} from 'lucide-vue-next'
const dash = () => import('./pages/Dashboard.vue')
const people = () => import('./pages/People.vue')
const jobs = () => import('./pages/Jobs.vue')
const config = () => import('./pages/Integration.vue')
const library = () => import('./pages/Library.vue')
export const sections = [
  {
    title: '工作台',
    items: [
      { path: '/', label: '运营概览', icon: LayoutDashboard, component: dash },
      {
        path: '/accounts',
        label: 'QQ 账号管理',
        icon: UserRoundCog,
        component: () => import('./pages/Accounts.vue'),
      },
      {
        path: '/wechat',
        label: '微信工作台',
        icon: WeChatIcon,
        admin: true,
        component: () => import('./pages/WeChat.vue'),
      },
      { path: '/friends', label: '好友管理', icon: ContactRound, component: people },
      { path: '/groups', label: '群组管理', icon: Users, component: people },
      {
        path: '/requests',
        label: '申请中心',
        icon: Inbox,
        component: () => import('./pages/Requests.vue'),
      },
      {
        path: '/messages',
        label: '实时消息',
        icon: MessagesSquare,
        component: () => import('./pages/Messages.vue'),
      },
    ],
  },
  {
    title: '运营工具',
    items: [
      { path: '/templates', label: '消息模板', icon: PanelsTopLeft, component: library },
      { path: '/tasks', label: '定时任务', icon: Clock3, component: jobs },
      { path: '/workflows', label: '自动化工作流', icon: Workflow, component: jobs },
      { path: '/ai', label: 'AI 智能客服', icon: Bot, component: config, admin: true },
      { path: '/crm', label: '客户管理', icon: MessageCircleMore, component: people },
      { path: '/knowledge', label: '知识库', icon: BookOpenText, component: library },
      { path: '/site', label: '网站接口', icon: PlugZap, component: config, admin: true },
    ],
  },
  {
    title: '管理',
    items: [
      { path: '/stats', label: '数据统计', icon: ChartNoAxesCombined, component: dash },
      {
        path: '/logs',
        label: '系统日志',
        icon: ScrollText,
        component: () => import('./pages/Logs.vue'),
      },
      {
        path: '/settings',
        label: '系统设置',
        icon: Settings2,
        component: () => import('./pages/Settings.vue'),
      },
    ],
  },
]
export const routes = sections.flatMap((s) =>
  s.items.map((i) => ({
    ...i,
    meta: { title: i.label, section: s.title, admin: 'admin' in i && i.admin },
  })),
)
export const router = createRouter({
  history: createWebHashHistory(),
  routes: [...routes, { path: '/:pathMatch(.*)*', redirect: '/' }],
  scrollBehavior() {
    return { top: 0 }
  },
})
router.afterEach((r) => {
  document.title = String(r.meta.title) + ' · 财宝 QQ 运营中心'
})
