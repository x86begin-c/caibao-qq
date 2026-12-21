<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  BellOff,
  Pin,
  Star,
  Search,
  MessagesSquare,
  UsersRound,
  RefreshCw,
  ChevronDown,
} from 'lucide-vue-next'
import { api, base, query, listen, state, fmt, stamp } from '../state'
import { dayString } from '../reports'
import ConversationRoom from './ConversationRoom.vue'

type Channel = { kind: 'group' | 'user'; target: string }
type Preview = Channel & {
  name: string
  pinned: boolean
  starred: boolean
  muted: boolean
  unread: number
  last: number
  created: number
  direction: string
  preview: string
  image: boolean
  author: string
  status: string
}
const emit = defineEmits<{ resume: [] }>()
const props = defineProps<{ paused: boolean }>()
const route = useRoute(),
  router = useRouter()
const aid = state.aid
const q = ref(''),
  term = ref(''),
  filter = ref('全部')
const threads = ref<Preview[]>([])
const firstRoom = ref<Channel>()
const loading = ref(false),
  more = ref(false),
  failed = ref(false)
const drafts = reactive<Record<string, { body: string; image: string }>>({})
const media = window.matchMedia('(max-width: 800px)')
const narrow = ref(media.matches)
const resize = () => (narrow.value = media.matches)
let timer = 0,
  version = 0,
  dirty = false
onMounted(() => media.addEventListener('change', resize))
onUnmounted(() => {
  version++
  media.removeEventListener('change', resize)
  clearTimeout(timer)
})
const keyOf = (t: Channel) => t.kind + '/' + t.target
const current = computed<Channel | undefined>(() => {
  const who = String(route.query.talk || '').match(/^(user|group)\/([1-9][0-9]{3,15})$/)
  if (who && Number(route.query.aid) === aid) return { kind: who[1] as Channel['kind'], target: who[2] }
  return !narrow.value ? firstRoom.value : undefined
})
const selectedKey = computed(() => (current.value ? keyOf(current.value) : ''))
watch(
  selectedKey,
  (k) => {
    if (k) drafts[k] ??= { body: '', image: '' }
  },
  { immediate: true, flush: 'sync' },
)
function select(t: Channel) {
  const dest = { path: '/messages', query: { talk: keyOf(t), aid } }
  if (narrow.value && !route.query.talk) router.push(dest)
  else router.replace(dest)
}
function back() {
  router.replace('/messages')
}
function time(ts: number) {
  return dayString(ts) === dayString(Date.now() / 1000)
    ? stamp(ts).slice(0, 5)
    : fmt(ts, true).slice(0, 5)
}
function preview(item: Preview) {
  const prefix =
    item.direction === 'out' ? '我 · ' : item.kind === 'group' && item.author ? item.author + ' · ' : ''
  const receipt = ['failed', 'unknown'].includes(item.status)
    ? item.status === 'failed'
      ? '[发送失败] '
      : '[待核实] '
    : ''
  return (
    receipt +
    prefix +
    (item.image ? '[图片] ' : '') +
    (item.preview || (item.image ? '' : '[非文本消息]'))
  )
}
async function load(append = false) {
  const id = ++version
  loading.value = true
  try {
    const before = append ? threads.value.at(-1)?.last : undefined
    const kind = filter.value === '私聊' ? 'user' : filter.value === '群聊' ? 'group' : undefined
    let cursor = before
    const items: Preview[] = []
    let hasMore = false
    // Keep an operator's expanded list and the selected peer stable when newer
    // inbound messages move other conversations to the top.
    const needed = append ? 30 : Math.max(30, threads.value.length)
    do {
      const result = await api<{ items: Preview[]; more: boolean }>(
        base(aid) +
          '/conversations' +
          query({
            q: term.value,
            kind,
            starred: filter.value === '星标' || undefined,
            unread: filter.value === '未读' || undefined,
            before: cursor,
            size: Math.min(100, needed - items.length),
          }),
        'GET',
        undefined,
        true,
      )
      if (id !== version) return
      items.push(...result.items)
      cursor = result.items.at(-1)?.last
      hasMore = result.more
    } while (hasMore && cursor && items.length < needed)
    const merged = new Map<string, Preview>()
    if (append) for (const item of threads.value) merged.set(keyOf(item), item)
    for (const item of items) merged.set(keyOf(item), item)
    threads.value = [...merged.values()]
    if (!firstRoom.value && threads.value[0]) {
      const { kind, target } = threads.value[0]
      firstRoom.value = { kind, target }
    }
    more.value = hasMore
    failed.value = false
  } catch {
    if (id === version) failed.value = true
  } finally {
    if (id === version) {
      loading.value = false
      if (dirty) {
        dirty = false
        void load()
      }
    }
  }
}
function refresh() {
  if (props.paused) return
  if (loading.value) dirty = true
  else void load()
}
listen(['messages', 'contacts', 'reads'], refresh, false)
onMounted(() => load())
watch(
  () => props.paused,
  (v) => {
    if (!v) refresh()
  },
)
watch(q, (value) => {
  clearTimeout(timer)
  timer = window.setTimeout(() => (term.value = value.trim()), 220)
})
watch([term, filter], () => {
  threads.value = []
  firstRoom.value = undefined
  more.value = false
  void load()
})
</script>
<template>
  <div class="conversations" :class="{ chosen: current }">
    <div class="roster">
      <div class="filters">
        <el-input
          v-model="q"
          placeholder="搜索会话名称或号码"
          aria-label="搜索会话"
          :prefix-icon="Search"
          clearable
          maxlength="100"
        />
        <div role="group" aria-label="会话分类" class="thread-filters">
          <button
            v-for="item in ['全部', '私聊', '群聊', '未读', '星标']"
            :key="item"
            :aria-pressed="filter === item"
            @click="filter = item"
          >
            {{ item }}
          </button>
        </div>
      </div>
      <div class="thread-list" aria-label="会话列表">
        <div v-if="failed" class="note amber between" role="alert">
          列表加载失败
          <button class="text-link" @click="load()">
            <RefreshCw :size="15" />
            重试
          </button>
        </div>
        <button
          v-for="t in threads"
          :key="keyOf(t)"
          :aria-pressed="keyOf(t) === selectedKey"
          :class="{ thread: true }"
          @click="select(t)"
        >
          <Face :qq="t.target" :name="t.name" :group="t.kind === 'group'" :size="42" />
          <span class="thread-info">
            <span class="between">
              <b class="clamp">
                <Pin v-if="t.pinned" :size="13" class="pin-flag" aria-label="已置顶" />
                <Star
                  v-if="t.starred"
                  :size="13"
                  class="star-flag"
                  aria-label="已星标"
                  fill="currentColor"
                />
                <BellOff v-if="t.muted" :size="13" aria-label="已免打扰" />
                <UsersRound v-if="t.kind === 'group'" :size="14" />
                {{ t.name }}
              </b>
              <small>{{ time(t.created) }}</small>
            </span>
            <span class="between">
              <span v-if="drafts[keyOf(t)]?.body || drafts[keyOf(t)]?.image" class="clamp preview">
                <em>[草稿]</em>
                {{ drafts[keyOf(t)]?.body || '[图片]' }}
              </span>
              <span v-else class="clamp preview">{{ preview(t) }}</span>
              <b v-if="t.unread" class="count" :class="{ silent: t.muted }">
                {{ t.unread > 99 ? '99+' : t.unread }}
              </b>
            </span>
          </span>
        </button>
        <button v-if="more" class="text-link previous" :disabled="loading" @click="load(true)">
          加载更多会话
          <ChevronDown :size="14" />
        </button>
        <el-skeleton v-if="loading && !threads.length" class="pad" animated :rows="4" />
        <Empty
          v-else-if="!threads.length && !failed"
          :icon="MessagesSquare"
          :title="term ? '没有匹配的会话' : filter === '未读' ? '暂无未读会话' : '暂无会话'"
          :note="
            term || filter !== '全部'
              ? '调整关键词或分类后重试。'
              : '收到或发出消息后，会话将出现在这里。'
          "
        />
      </div>
    </div>
    <ConversationRoom
      v-if="current"
      :key="selectedKey"
      :channel="current"
      :paused="paused"
      :draft="drafts[selectedKey]"
      @back="back"
      @change="load()"
      @resume="emit('resume')"
    />
    <div v-else class="no-room">
      <Empty title="选择会话" note="私聊和群聊独立显示，阅读状态仅保存在财宝。" :icon="MessagesSquare" />
    </div>
  </div>
</template>
<style scoped>
.pin-flag {
  color: var(--primary);
}
.star-flag {
  color: #cb8600;
}
.count.silent {
  background: var(--muted);
}

.conversations {
  display: grid;
  grid-template-columns: clamp(277px, 23vw, 365px) minmax(0, 1fr);
  height: clamp(462px, calc(100dvh - var(--bar) - 175px), 1300px);
  overflow: hidden;
  color: var(--body);
}
.roster {
  min-height: 0;
  display: flex;
  flex-direction: column;
  border-right: 1px solid var(--line);
}
.filters {
  padding: 15px 16px 11px;
}
.filters :deep(.el-input__wrapper) {
  background: var(--fog);
  box-shadow: inset 0 0 0 1px var(--line);
}
.filters :deep(.el-input__wrapper.is-focus) {
  box-shadow: inset 0 0 0 1px var(--primary);
}
.thread-filters {
  margin-top: 12px;
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 5px;
}
.thread-filters button {
  height: 32px;
  font-size: 13px;
  color: var(--muted);
  border-radius: 9px;
}
.thread-filters button:hover {
  background: var(--fog);
}
.thread-filters button[aria-pressed='true'] {
  color: var(--primary);
  font-weight: 610;
  background: var(--soft);
}
.thread-list {
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
  padding: 0 10px 16px;
  scrollbar-width: thin;
}
.thread {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 14px 12px;
  border-radius: 12px;
  text-align: left;
  margin-bottom: 3px;
}
.thread[aria-pressed='true'] {
  background: var(--soft);
}
.thread[aria-pressed='false']:hover {
  background: var(--fog);
}
.thread:focus-visible {
  outline-offset: -2px;
}
.thread-info {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 5px;
  flex: 1;
  min-width: 0;
}
.thread b.clamp {
  font-weight: 590;
  color: var(--ink);
}
.thread b svg {
  color: var(--primary);
  vertical-align: -2px;
  margin-right: 5px;
}
.thread small {
  font-size: 11px;
  color: var(--muted);
  flex: none;
}
.preview {
  font-size: 13px;
  color: var(--muted);
}
.preview em {
  font-style: normal;
  color: var(--danger);
}
.count {
  min-width: 18px;
  border-radius: 13px;
  line-height: 18px;
  text-align: center;
  color: white;
  background: var(--accent);
  font-size: 11px;
  padding: 0 5px;
}
.previous {
  width: 100%;
  justify-content: center;
  padding: 11px;
}
.no-room {
  display: grid;
  place-items: center;
  background: var(--fog);
}
@media (max-width: 800px) {
  .conversations {
    display: block;
    height: auto;
  }
  .roster {
    border-right: 0;
  }
  .no-room,
  .chosen .roster {
    display: none;
  }
  .thread-list {
    overflow: visible;
  }
  .thread-filters button {
    height: 38px;
  }
  .thread {
    padding-inline: 9px;
  }
}
</style>
