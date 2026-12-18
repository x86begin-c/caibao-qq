<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  ChevronRight,
  ChevronDown,
  PanelLeft,
  Sun,
  Moon,
  Bell,
  LogOut,
  Settings2,
  Radio,
  Menu,
  Plus,
  RefreshCw,
  LayoutDashboard,
  ContactRound,
  Users,
  MessagesSquare,
  Clock3,
  CheckCircle2,
  WifiOff,
} from 'lucide-vue-next'
import { sections } from './router'
import {
  api,
  boot,
  clearSession,
  state,
  selected,
  choose,
  isAdmin,
  roles,
  tickets,
  nameOf,
} from './state'
import Login from './Login.vue'
import Tickets from './components/Tickets.vue'
const route = useRoute(),
  router = useRouter()
const slim = ref(localStorage.sidebar === 'slim'),
  mobile = ref(false),
  failed = ref(false)
const noAccount = computed(
  () =>
    !state.aid &&
    ['/friends', '/groups', '/messages', '/crm', '/ai', '/site', '/workflows', '/tasks'].includes(
      route.path,
    ),
)
const online = computed(() => state.accounts.filter((a) => a.online).length)
const favorites = [
  { path: '/', icon: LayoutDashboard, label: '概览' },
  { path: '/friends', icon: ContactRound, label: '好友' },
  { path: '/groups', icon: Users, label: '群组' },
  { path: '/messages', icon: MessagesSquare, label: '消息' },
  { path: '/tasks', icon: Clock3, label: '任务' },
]
watch(
  () => state.dark,
  (v) => {
    localStorage.theme = v ? 'dark' : 'light'
    document.documentElement.classList.toggle('dark', v)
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
  <div v-else-if="!state.ready" class="splash"><img src="/mark.svg" width="48" alt="云桥" /></div>
  <Login v-else-if="!state.user" />
  <div v-else class="shell" :class="{ slim, mobile }">
    <div v-if="mobile" class="mobile-shade" @click="mobile = false" />
    <aside class="sidebar">
      <router-link to="/" class="wordmark">
        <img src="/mark.svg" />
        <strong>云桥</strong>
        <span>运营中心</span>
      </router-link>
      <nav>
        <div class="section" v-for="section in sections" :key="section.title">
          <div class="section-title">{{ section.title }}</div>
          <template v-for="item in section.items" :key="item.path">
            <router-link
              v-if="!('admin' in item && item.admin) || isAdmin"
              :to="item.path"
              class="nav-link"
              :title="item.label"
              @click="mobile = false"
            >
              <component :is="item.icon" :size="18" :stroke-width="1.85" />
              <span>{{ item.label }}</span>
              <i v-if="item.path === '/messages' && online" class="unread" />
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
    <div class="workspace">
      <header class="topbar">
        <div class="row breadcrumb">
          <button class="icon-btn desktop" aria-label="折叠菜单" @click="slim = !slim">
            <PanelLeft />
          </button>
          <button class="icon-btn handheld" aria-label="菜单" @click="mobile = true"><Menu /></button>
          <span class="muted desktop">{{ route.meta.section }}</span>
          <ChevronRight class="desktop" :size="14" />
          <b>{{ route.meta.title }}</b>
        </div>
        <div class="row top-actions">
          <el-dropdown
            trigger="click"
            @command="(v: number | 'create') => (v === 'create' ? router.push('/accounts') : choose(v))"
          >
            <button class="account-picker" aria-label="选择 QQ 账号">
              <i :class="{ on: selected?.online }" />
              <span>{{ selected ? nameOf(selected) : '未接入账号' }}</span>
              <small v-if="selected">{{ selected.online ? '在线' : '离线' }}</small>
              <ChevronDown :size="14" />
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item v-for="a in state.accounts" :key="a.id" :command="a.id">
                  <span>{{ nameOf(a) }} · {{ a.qq }} {{ a.online ? '在线' : '离线' }}</span>
                </el-dropdown-item>
                <el-dropdown-item command="create" :divided="!!state.accounts.length">
                  管理 QQ 账号
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <button class="icon-btn" title="切换外观" @click="state.dark = !state.dark">
            <Sun v-if="state.dark" />
            <Moon v-else />
          </button>
          <button class="icon-btn" title="待办中心" @click="tickets()">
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
              <span class="desktop">{{ state.user.name }}</span>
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
          <div class="panel blank">
            <Empty title="先接入一个 QQ 账号" note="账号接入后，可以在顶部切换不同账号的运营数据。">
              <el-button type="primary" :icon="Plus" @click="router.push('/accounts')">
                前往账号管理
              </el-button>
            </Empty>
          </div>
        </template>
        <router-view v-else v-slot="{ Component }">
          <component
            :is="Component"
            :key="route.path === '/accounts' ? 'accounts' : route.path + '-' + state.aid"
          />
        </router-view>
      </main>
    </div>
    <nav class="mobile-tabs" aria-label="快捷导航">
      <router-link v-for="item in favorites" :key="item.path" :to="item.path">
        <component :is="item.icon" :size="21" :stroke-width="1.9" />
        <span>{{ item.label }}</span>
      </router-link>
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
