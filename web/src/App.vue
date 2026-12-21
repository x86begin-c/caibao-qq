<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  ChevronRight,
  ChevronDown,
  PanelLeft,
  Search,
  X,
  PanelLeftOpen,
  Bell,
  LogOut,
  Settings2,
  Radio,
  Menu,
  RefreshCw,
  LayoutDashboard,
  ContactRound,
  Users,
  MessagesSquare,
  Clock3,
  CheckCircle2,
  Gem,
  WifiOff,
} from 'lucide-vue-next'
import { sections } from './router'
import { api, boot, clearSession, state, isAdmin, roles, tickets } from './state'
import Login from './Login.vue'
import ConnectionGuide from './components/ConnectionGuide.vue'
import Brand from './components/Brand.vue'
import Appearance from './components/Appearance.vue'
import AccountPicker from './components/AccountPicker.vue'
import QuickFind from './components/QuickFind.vue'
import Tickets from './components/Tickets.vue'
import PromoFloat from './components/PromoFloat.vue'
import FeedbackGroup from './components/FeedbackGroup.vue'
const quickFind = ref<InstanceType<typeof QuickFind>>()
const promo = ref<InstanceType<typeof PromoFloat>>()
const route = useRoute(),
  router = useRouter()
const slim = ref(localStorage.sidebar === 'slim'),
  mobile = ref(false),
  failed = ref(false)
const noAccount = computed(
  () =>
    !state.aid &&
    [
      '/friends',
      '/groups',
      '/requests',
      '/messages',
      '/crm',
      '/ai',
      '/site',
      '/workflows',
      '/tasks',
    ].includes(route.path),
)
const menuButton = ref<HTMLButtonElement>(),
  closeButton = ref<HTMLButtonElement>()
const desktop = window.matchMedia('(min-width: 981px)')
const small = ref(!desktop.matches)
function viewport() {
  small.value = !desktop.matches
  if (!small.value) mobile.value = false
}
function closeMenu() {
  mobile.value = false
  nextTick(() => menuButton.value?.focus())
}
watch(mobile, (v) => {
  document.body.classList.toggle('menu-open', v)
  if (v) nextTick(() => closeButton.value?.focus())
})
watch(
  () => state.user,
  (user) => {
    if (!user) mobile.value = false
  },
)
onMounted(() => desktop.addEventListener('change', viewport))
onUnmounted(() => desktop.removeEventListener('change', viewport))
const unread = computed(() => {
  const count = state.unread?.attention ?? state.unread?.count ?? 0
  return count > 99 ? '99+' : count
})
const favorites = [
  { path: '/', icon: LayoutDashboard, label: '概览' },
  { path: '/friends', icon: ContactRound, label: '好友' },
  { path: '/groups', icon: Users, label: '群组' },
  { path: '/messages', icon: MessagesSquare, label: '消息' },
  { path: '/tasks', icon: Clock3, label: '任务' },
]
watch(
  [() => state.dark, () => state.palette],
  ([dark, palette]) => {
    localStorage.theme = dark ? 'dark' : 'light'
    localStorage.palette = palette
    const root = document.documentElement
    root.classList.toggle('dark', dark)
    root.dataset.tone = palette
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', getComputedStyle(root).getPropertyValue('--card').trim())
  },
  { immediate: true },
)
const theme = matchMedia('(prefers-color-scheme: dark)')
function syncTheme() {
  if (state.autoTheme) state.dark = theme.matches
}
onMounted(() => theme.addEventListener('change', syncTheme))
onUnmounted(() => theme.removeEventListener('change', syncTheme))
watch(
  () => state.autoTheme,
  (v) => {
    localStorage.themeMode = v ? 'system' : 'manual'
    syncTheme()
  },
)
watch(
  () => state.compact,
  (v) => {
    const mode = v ? 'compact' : 'comfortable'
    document.documentElement.dataset.spacing = mode
    localStorage.spacing = mode
  },
  { immediate: true },
)
watch(slim, (v) => (localStorage.sidebar = v ? 'slim' : 'full'))
watch(
  () => route.fullPath,
  () => {
    mobile.value = false
  },
)
async function start() {
  failed.value = false
  try {
    await boot()
  } catch {
    failed.value = true
  }
}
async function exit() {
  await api('/logout', 'POST')
  clearSession()
  router.push('/')
}
onMounted(start)
</script>
<template>
  <div v-if="failed" class="splash">
    <Empty title="连接服务失败" note="请确认后台正在运行">
      <el-button @click="start" :icon="RefreshCw">重试</el-button>
    </Empty>
  </div>
  <div v-else-if="!state.ready" class="splash"><img src="/mark.svg" width="48" alt="财宝" /></div>
  <Login v-else-if="!state.user" />
  <div v-else class="shell" :class="{ slim, mobile }" @keydown.esc="mobile && closeMenu()">
    <div v-if="mobile" class="mobile-shade" @click="closeMenu" />
    <aside class="sidebar" id="main-sidebar" :inert="small && !mobile">
      <div class="side-head">
        <router-link to="/" class="brand" aria-label="财宝 QQ 运营中心" @click="mobile = false">
          <Brand />
        </router-link>
        <button class="icon-btn handheld" ref="closeButton" aria-label="关闭菜单" @click="closeMenu">
          <X />
        </button>
      </div>
      <button
        class="mobile-search"
        @click="
          () => {
            mobile = false
            nextTick(() => quickFind?.show())
          }
        "
      >
        <Search :size="17" />
        搜索功能或页面
      </button>
      <nav aria-label="主导航">
        <div class="section" v-for="section in sections" :key="section.title">
          <div class="section-title">{{ section.title }}</div>
          <template v-for="item in section.items" :key="item.path">
            <router-link
              v-if="!('admin' in item && item.admin) || isAdmin"
              :to="item.path"
              class="nav-link"
              :title="item.label"
              :aria-label="item.label"
              @click="mobile = false"
            >
              <component :is="item.icon" :size="18" :stroke-width="1.85" />
              <span>{{ item.label }}</span>
              <span v-if="item.path === '/messages' && unread" class="unread-count">{{ unread }}</span>
            </router-link>
          </template>
        </div>
      </nav>
      <div class="service" :title="state.live ? '实时服务已连接' : '正在重连'">
        <i :class="{ off: !state.live }" />
        <span>{{ state.live ? '实时服务已连接' : '正在重连…' }}</span>
        <Radio :size="16" />
      </div>
    </aside>
    <div class="workspace" :inert="mobile">
      <header class="topbar">
        <div class="row breadcrumb">
          <button
            class="icon-btn desktop"
            :aria-label="slim ? '展开菜单' : '折叠菜单'"
            aria-controls="main-sidebar"
            :aria-expanded="!slim"
            @click="slim = !slim"
          >
            <PanelLeftOpen v-if="slim" />
            <PanelLeft v-else />
          </button>
          <button
            ref="menuButton"
            class="icon-btn handheld"
            aria-label="菜单"
            aria-controls="main-sidebar"
            :aria-expanded="mobile"
            @click="mobile = true"
          >
            <Menu />
          </button>
          <span class="muted desktop">{{ route.meta.section }}</span>
          <ChevronRight class="desktop" :size="14" />
          <b>{{ route.meta.title }}</b>
        </div>
        <div class="row top-actions">
          <QuickFind ref="quickFind" />
          <AccountPicker v-if="route.path !== '/wechat'" />
          <router-link v-else class="text-link" to="/accounts">返回 QQ</router-link>
          <Appearance />
          <FeedbackGroup @open="promo?.dismissFloating()" />
          <button
            class="icon-btn"
            title="待办中心"
            :aria-label="state.pending ? '待办中心，' + state.pending + ' 项待办' : '打开待办中心'"
            @click="tickets()"
          >
            <Bell />
            <sup v-if="state.pending">{{ state.pending > 99 ? '99+' : state.pending }}</sup>
          </button>
          <div class="split" />
          <el-dropdown
            trigger="click"
            @command="(v: string) => (v === 'exit' ? exit() : router.push('/settings'))"
          >
            <button class="profile" aria-label="个人菜单">
              <span class="initial">{{ state.user.name.slice(0, 1).toUpperCase() }}</span>
              <span class="desktop profile-name">
                {{ state.user.name }}
                <small>{{ roles[state.user.role] }}</small>
              </span>
              <ChevronDown class="desktop" :size="14" />
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item disabled>{{ roles[state.user.role] }}</el-dropdown-item>
                <el-dropdown-item command="settings" :icon="Settings2">系统设置</el-dropdown-item>
                <el-dropdown-item command="exit" :icon="LogOut">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>
      <div class="offline-banner" role="alert" v-if="state.offline">
        <WifiOff :size="18" />
        网络已断开，数据可能过时。恢复后请先核对发送记录。
      </div>
      <main class="page">
        <div class="panel" v-if="route.meta.admin && !isAdmin">
          <Empty title="此页面仅对管理员开放" />
        </div>
        <template v-else-if="noAccount">
          <Heading />
          <ConnectionGuide />
        </template>
        <router-view v-else v-slot="{ Component }">
          <component
            :is="Component"
            :key="
              ['/accounts', '/wechat'].includes(route.path) ? route.path : route.path + '-' + state.aid
            "
          />
        </router-view>
      </main>
      <PromoFloat ref="promo" :small="small || slim" />
    </div>
    <nav class="mobile-tabs" aria-label="快捷导航" :inert="mobile">
      <router-link v-for="item in favorites" :key="item.path" :to="item.path" :aria-label="item.label">
        <i>
          <component :is="item.icon" :size="21" :stroke-width="1.9" />
          <b v-if="item.path === '/messages' && unread" class="unread-count">{{ unread }}</b>
        </i>
        <span>{{ item.label }}</span>
      </router-link>
      <button
        class="mobile-gem"
        aria-label="展开 AI 代充"
        :aria-expanded="promo?.expanded || false"
        @click="promo?.toggle($event)"
      >
        <i><Gem :size="21" :stroke-width="1.9" /></i>
        <span>AI 代充</span>
      </button>
    </nav>
    <Tickets />
  </div>
  <Teleport to="body">
    <div class="touch-feedback" role="status" aria-live="polite">
      <Transition name="el-fade-in">
        <span v-if="state.confirmation">
          <CheckCircle2 :size="17" />
          {{ state.confirmation }}
        </span>
      </Transition>
    </div>
  </Teleport>
</template>
