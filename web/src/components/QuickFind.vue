<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowDown, ArrowUp, CornerDownLeft, Search, X } from 'lucide-vue-next'
import { routes } from '../router'
import { isAdmin } from '../state'

const keywords: Record<string, string> = {
  '/': '首页 仪表盘 工作台',
  '/accounts': '个人 QQ 账号 接入 扫码登录 二维码 NapCat 令牌 连接 登录',
  '/friends': '群发 好友申请 联系授权 退订',
  '/groups': '群友 群成员 加群 添加好友 添加群好友 群发 入群审核',
  '/requests':
    '自动好友 加好友 批量申请加群 进群审核 批量选择好友 自动审批 自动规则 群好友口令 群申请 验证消息',
  '/messages': '私聊 会话 消息 发送 回执',
  '/templates': '图文 素材',
  '/tasks': '计划 群发 日程 发送',
  '/workflows': '流程 编排 触发 条件',
  '/ai': '模型 人设 自动回复 大模型',
  '/crm': 'CRM 跟进 转化 标签 客户',
  '/knowledge': '问答 文档 检索',
  '/site': '网站 API Webhook',
  '/stats': '报表 趋势 分析 图表',
  '/logs': '审计 记录',
  '/settings': '设备 安全 用户 权限 备份 外观 主题配色 深色模式 深海青 海湾蓝 暮紫 松绿',
}
const router = useRouter()
const open = ref(false),
  term = ref(''),
  index = ref(0),
  input = ref<HTMLInputElement>(),
  list = ref<HTMLElement>()
const modifier = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'
const matches = computed(() => {
  const q = term.value.trim().toLowerCase()
  return routes.filter(
    (r) =>
      (!r.meta.admin || isAdmin.value) &&
      [r.label, r.path.slice(1), keywords[r.path]].some((k) => k?.toLowerCase().includes(q)),
  )
})
function toItem(i: number) {
  const item = matches.value[i]
  if (!item) return
  open.value = false
  router.push(item.path)
}
function move(delta: number) {
  const len = matches.value.length
  if (!len) return
  index.value = (index.value + delta + len) % len
  list.value?.children[index.value]?.scrollIntoView({ block: 'nearest' })
}
function shortcut(event: KeyboardEvent) {
  if (
    event.isComposing ||
    event.key.toLowerCase() !== 'k' ||
    !(event.metaKey || event.ctrlKey) ||
    event.altKey
  )
    return
  // A shortcut must never discard an open editor or interrupt a confirmation.
  if (
    !open.value &&
    (document.querySelector('.flow-editor') ||
      Array.from(document.querySelectorAll<HTMLElement>('.el-overlay,.el-popper[role="dialog"]')).some(
        (el) => el.offsetWidth,
      ))
  )
    return
  event.preventDefault()
  open.value = !open.value
}
watch(open, (v) => {
  if (v) term.value = ''
})
watch(matches, () => {
  index.value = 0
  nextTick(() => list.value?.scrollTo({ top: 0 }))
})
onMounted(() => document.addEventListener('keydown', shortcut))
onUnmounted(() => document.removeEventListener('keydown', shortcut))
</script>
<template>
  <button
    class="find"
    title="搜索功能"
    @click="open = true"
    aria-label="搜索功能"
    aria-keyshortcuts="Control+k Meta+k"
  >
    <Search :size="16" />
    <span>搜索功能</span>
    <kbd>{{ modifier }} K</kbd>
  </button>
  <el-dialog
    v-model="open"
    class="quick-find"
    width="510px"
    top="14vh"
    aria-label="搜索功能"
    :show-close="false"
    append-to-body
    destroy-on-close
    @opened="input?.focus()"
  >
    <template #header>
      <div class="row">
        <Search :size="20" class="muted" />
        <input
          ref="input"
          v-model="term"
          role="combobox"
          aria-label="搜索功能或页面"
          aria-controls="page-options"
          :aria-activedescendant="matches.length ? 'page-' + index : undefined"
          aria-expanded="true"
          placeholder="搜索功能或页面"
          autocomplete="off"
          @keydown.down.prevent="move(1)"
          @keydown.up.prevent="move(-1)"
          @keydown.enter.prevent="!$event.isComposing && toItem(index)"
        />
        <button type="button" class="icon-btn" aria-label="关闭搜索" @click="open = false"><X /></button>
      </div>
    </template>
    <div ref="list" class="matches" id="page-options" role="listbox" aria-label="功能列表">
      <button
        v-for="(item, i) in matches"
        :id="'page-' + i"
        :key="item.path"
        role="option"
        tabindex="-1"
        :aria-selected="index === i"
        @click="toItem(i)"
        @mousemove="index = i"
      >
        <component :is="item.icon" :size="18" />
        {{ item.label }}
        <small>{{ item.meta.section }}</small>
        <CornerDownLeft :size="15" />
      </button>
    </div>
    <Empty
      v-if="!matches.length"
      :icon="Search"
      title="没有匹配的功能"
      note="换个词试试，例如「群发」或「备份」"
    />
    <template #footer>
      <small class="row muted">
        <ArrowUp :size="14" />
        <ArrowDown :size="14" />
        选择
      </small>
      <small class="row muted">
        <CornerDownLeft :size="14" />
        打开
      </small>
      <small class="row muted">Esc 关闭</small>
    </template>
  </el-dialog>
</template>
<style scoped>
.find {
  display: flex;
  align-items: center;
  gap: 9px;
  height: 35px;
  color: var(--muted);
  padding: 0 10px 0 13px;
  width: clamp(165px, 15vw, 248px);
  background: var(--fog);
  border: 1px solid var(--line);
  border-radius: 11px;
  font-size: 13px;
  transition: border-color 0.2s;
  margin-right: 7px;
}
.find:hover {
  border-color: var(--el-color-primary-light-7);
  color: var(--primary);
}
.find kbd {
  font:
    500 11px/1.6 Inter,
    sans-serif;
  margin-left: auto;
  border-radius: 5px;
  background: var(--card);
  border: 1px solid var(--line);
  padding: 0 6px;
}
:global(.quick-find.el-dialog) {
  --el-dialog-padding-primary: 15px;
}
:global(.quick-find .el-dialog__header) {
  border-bottom: 1px solid var(--line);
  padding: 0 3px 12px;
}
input {
  border: 0;
  outline: 0;
  background: none;
  font-size: 16px;
  color: var(--ink);
  flex: 1;
}
.matches {
  max-height: min(422px, 52vh);
  overflow-y: auto;
  padding: 9px 0;
}
.matches button {
  display: flex;
  gap: 14px;
  align-items: center;
  width: 100%;
  height: 45px;
  padding: 0 14px;
  border-radius: 10px;
  color: var(--body);
}
.matches button small {
  margin-left: auto;
  color: var(--muted);
}
.matches button[aria-selected='true'] {
  background: var(--soft);
  color: var(--primary);
  font-weight: 600;
}
.matches button[aria-selected='false'] svg:last-child {
  opacity: 0;
}
.quick-find small.row {
  gap: 4px;
}
:global(.quick-find .el-dialog__footer) {
  border-top: 1px solid var(--line);
  padding-top: 12px;
  gap: 16px;
}
@media (max-width: 1160px) {
  .find {
    width: 36px;
    padding: 0;
    justify-content: center;
    background: none;
    border: 0;
    margin-right: 0;
  }
  .find svg {
    width: 18px;
    height: 18px;
  }
  .find span,
  .find kbd {
    display: none;
  }
}
@media (max-width: 720px) {
  .find {
    display: none;
  }
}
</style>
