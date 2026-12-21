<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import ChatFlags, { type ChatFlag } from './ChatFlags.vue'
import { useRouter } from 'vue-router'
import {
  ArrowDown,
  ArrowUpRight,
  CheckCheck,
  ChevronLeft,
  ChevronUp,
  Copy,
  FileText,
  History,
  Image,
  LockKeyhole,
  Send,
  ShieldCheck,
  RefreshCw,
} from 'lucide-vue-next'
import {
  api,
  base,
  canWrite,
  confirm,
  consents,
  copy,
  fmt,
  listen,
  ok,
  query,
  refreshUnread,
  selected,
  sources,
  stamp,
  state,
  warn,
  type Row,
} from '../state'
import { sendManual } from '../manualMessage'
import ReplyLibrary from './ReplyLibrary.vue'
import ImageInput from './ImageInput.vue'

const props = defineProps<{
  channel: { kind: 'group' | 'user'; target: string }
  draft: { body: string; image: string }
  paused: boolean
}>()
const emit = defineEmits<{ back: []; change: []; resume: [] }>()
const router = useRouter()
const { kind, target } = props.channel
const aid = state.aid
const uid = state.user?.id
const path = base(aid) + '/conversations/' + kind + '/' + target
type Meta = {
  flags: Record<ChatFlag, boolean>
  name: string
  blocked: string
  consent: string
  listed: boolean
  unread: number
  through: number
  read_through: number
}
const meta = ref<Meta>()
const savingFlag = ref(false)
async function flag(key: ChatFlag) {
  if (!meta.value || !alive() || savingFlag.value) return
  savingFlag.value = true
  try {
    const prefs = { ...meta.value.flags, [key]: !meta.value.flags[key] }
    const value = await api(path + '/preferences', 'PUT', prefs)
    if (!alive()) return
    meta.value.flags = value
    emit('change')
    void refreshUnread()
  } finally {
    savingFlag.value = false
  }
}
const history = ref<Row[]>([])
const loading = ref(false),
  busy = ref(false),
  marking = ref(false),
  failure = ref(false)
const more = ref(false),
  tail = ref<HTMLElement>(),
  jump = ref(false)
const templates = ref<Row[]>([])
const picker = ref<number>(),
  applying = ref(false)
const input = ref<HTMLTextAreaElement>()
let active = true,
  dirty = false
function alive() {
  return active && uid === state.user?.id && aid === state.aid
}
const blocked = computed(() =>
  state.offline
    ? '网络已断开，请先恢复连接'
    : failure.value
      ? '读取会话失败，请刷新后核对消息'
      : meta.value?.blocked || '',
)
function bottom() {
  const el = tail.value
  if (el) el.scrollTop = el.scrollHeight
  jump.value = false
}
function scroll() {
  const el = tail.value
  if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 40) jump.value = false
}
async function load(older = false) {
  if (loading.value) {
    if (!older) dirty = true
    return
  }
  loading.value = true
  try {
    const res = await api<Meta & { items: Row[]; more: boolean }>(
      path + query({ before: older ? history.value[0]?.id : undefined, size: 40 }),
      'GET',
      undefined,
      true,
    )
    if (!alive()) return
    const el = tail.value
    const top = el?.scrollTop || 0,
      height = el?.scrollHeight || 0
    const atTail = !history.value.length || height - top - (el?.clientHeight || 0) < 62
    if (older) {
      history.value = [...res.items, ...history.value]
      more.value = res.more
    } else {
      const last = history.value.at(-1)?.id || 0
      const previous = history.value
      const firstNew = res.items[0]?.id
      const gap = last && firstNew && firstNew > last && res.more
      const retained = last && firstNew && !gap ? previous.filter((m) => m.id < firstNew) : []
      if (!retained.length) more.value = res.more
      if (previous.length > 0 && !atTail && res.items.at(-1)?.id > last) jump.value = true
      const acknowledged = retained.map((item) =>
        item.unread && item.id <= res.read_through ? { ...item, unread: false } : item,
      )
      history.value = [...acknowledged, ...res.items]
      meta.value = res
      failure.value = false
    }
    await nextTick()
    if (older && tail.value) tail.value.scrollTop = top + (tail.value.scrollHeight - height)
    else if (atTail) bottom()
  } catch {
    if (alive()) failure.value = true
  } finally {
    loading.value = false
    if (dirty && alive()) {
      dirty = false
      void load()
    }
  }
}
listen(
  ['messages', 'reads', 'contacts', 'accounts'],
  () => {
    if (!props.paused) return load()
  },
  false,
)
watch(
  () => props.paused,
  (v) => {
    if (!v) load()
  },
)
onMounted(() => load())
onUnmounted(() => {
  active = false
})
async function mark() {
  const snapshot = meta.value
  if (!snapshot?.unread || marking.value || props.paused) return
  marking.value = true
  try {
    if (
      !(await confirm(
        `仅更新你在财宝内的阅读进度，标记此会话中的 ${snapshot.unread} 条未读消息。之后到达的消息仍会保留未读。`,
        '标记当前会话已读',
      ))
    )
      return
    if (!alive()) return
    await api(path + '/read', 'POST', { through: snapshot.through })
    if (!alive()) return
    await refreshUnread()
    await load()
    emit('change')
    ok('当前会话已标记为已读')
  } finally {
    marking.value = false
  }
}
async function fetchTemplates(show: boolean) {
  if (!show || applying.value) return
  templates.value = await api('/templates')
}
async function useTemplate(id: number) {
  if (!id || applying.value) return
  applying.value = true
  try {
    if (
      (props.draft.body || props.draft.image) &&
      !(await confirm('当前草稿将替换为模板内容。', '替换草稿'))
    )
      return
    if (!alive()) return
    const t = await api('/templates/' + id)
    if (!alive()) return
    props.draft.body = t.body
    props.draft.image = t.image || ''
    input.value?.focus()
  } finally {
    picker.value = undefined
    applying.value = false
  }
}
async function reply() {
  if (!alive() || busy.value || blocked.value || applying.value || props.paused || !canWrite.value)
    return
  const { body, image } = props.draft
  if (!body.trim() && !image) return warn('请填写消息内容或添加图片')
  busy.value = true
  try {
    const success = await sendManual(
      { kind, qq: target },
      body,
      image,
      () =>
        alive() &&
        !blocked.value &&
        !props.paused &&
        body === props.draft.body &&
        image === props.draft.image,
    )
    if (success && alive()) {
      if (props.draft.body === body && props.draft.image === image)
        props.draft.body = props.draft.image = ''
      await load()
      emit('change')
      bottom()
    }
  } finally {
    busy.value = false
  }
}
function openContact() {
  const path = kind === 'group' ? '/groups' : meta.value?.listed ? '/friends' : '/crm'
  router.push({ path, query: { q: target } })
}
const groupList = ref<Row[]>([])
const showingGroups = ref(false)
const groupSearch = ref('')
const groupMatches = computed(() =>
  groupList.value.filter((g) =>
    (g.name + ' ' + g.number).toLowerCase().includes(groupSearch.value.trim().toLowerCase()),
  ),
)
async function showGroups() {
  const data = await api<Row[]>(path + '/groups')
  if (!alive()) return
  groupSearch.value = ''
  groupList.value = data
  showingGroups.value = true
}
function openGroup(number: string) {
  showingGroups.value = false
  router.push({ path: '/messages', query: { talk: 'group/' + number, aid } })
}
function showFeed() {
  router.push({ path: '/messages', query: { kind, target } })
}
function shortcut(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter' && !event.isComposing) {
    event.preventDefault()
    reply()
  }
}
</script>
<template>
  <section class="room" aria-label="当前会话">
    <header class="room-head">
      <button class="icon-btn back" aria-label="返回会话列表" @click="emit('back')">
        <ChevronLeft />
      </button>
      <Face :name="meta?.name" :qq="target" :group="kind === 'group'" :size="36" />
      <div class="peer flex">
        <b class="clamp">{{ meta?.name || target }}</b>
        <button @click="copy(target)" :aria-label="'复制号码 ' + target">
          {{ kind === 'user' ? '私聊' : '群聊' }} {{ target }}
          <Copy :size="12" />
        </button>
      </div>
      <Badge v-if="meta" :value="meta.consent" :label="consents[meta.consent]" />
      <ChatFlags
        v-if="meta?.flags"
        :value="meta.flags"
        :busy="savingFlag"
        :groups="kind === 'user'"
        @groups="showGroups"
        @change="flag"
      />
      <button class="icon-btn" aria-label="查看会话流水" title="查看会话流水" @click="showFeed">
        <History />
      </button>
      <button
        v-if="meta?.unread"
        class="text-link mark-one"
        :disabled="marking || paused || state.offline"
        @click="mark"
        aria-label="标记当前会话已读"
      >
        <CheckCheck :size="17" />
        <span>标为已读</span>
      </button>
    </header>
    <el-dialog v-model="showingGroups" title="同群记录" width="500px" append-to-body>
      <div class="stack">
        <div class="note">
          根据当前账号保存的群消息，列出对方曾发言的群。对方目前是否仍在群内，请以 QQ 群成员列表为准。
        </div>
        <el-input v-if="groupList.length" v-model="groupSearch" clearable placeholder="搜索群名或群号" />
        <div v-if="groupMatches.length" class="common-list">
          <button v-for="g in groupMatches" :key="g.number" class="between" @click="openGroup(g.number)">
            <span class="column">
              <strong>{{ g.name }} · {{ g.number }}</strong>
              <small>最近发言 {{ fmt(g.last) }}{{ g.listed ? '' : ' · 当前群列表未收录' }}</small>
            </span>
            <ArrowUpRight :size="16" />
          </button>
        </div>
        <p v-else class="hint">当前没有匹配的同群记录。</p>
      </div>
    </el-dialog>
    <div class="transcript">
      <div class="chat-scroll" ref="tail" @scroll="scroll" tabindex="0" aria-label="聊天记录">
        <button v-if="more" class="earlier text-link" :disabled="loading" @click="load(true)">
          <ChevronUp :size="14" />
          查看更早的消息
        </button>
        <el-skeleton v-if="loading && !meta" animated :rows="4" class="pad" />
        <Empty v-if="!loading && !history.length && !failure" title="暂无聊天记录" />
        <template v-for="(m, i) in history" :key="m.id">
          <div v-if="!i || m.created - history[i - 1].created > 900" class="day">
            {{ fmt(m.created, true) }}
          </div>
          <article :class="{ out: m.direction === 'out' }">
            <Face
              :qq="m.direction === 'in' ? m.sender || m.target : selected?.qq || ''"
              :name="m.direction === 'in' ? m.name : '我'"
              :size="34"
            />
            <div class="speech">
              <div class="author">
                <span class="clamp">
                  {{ m.direction === 'in' ? m.name || m.sender : sources[m.source] || '我' }}
                </span>
                <small>{{ stamp(m.created) }}</small>
              </div>
              <div class="bubble break">
                <span v-if="m.image" class="attachment" title="历史记录只保存图片标记">
                  <Image :size="15" />
                  图片
                </span>
                {{
                  (m.member ? '@' + m.member + ' ' : '') + (m.body || (!m.image ? '[非文本消息]' : ''))
                }}
              </div>
              <div class="foot">
                <i v-if="m.unread" class="new-dot" aria-label="未读" title="未读" />
                <Badge :value="m.status" />
                <small v-if="m.remote_id" :title="'协议消息 ID ' + m.remote_id">
                  ID {{ m.remote_id }}
                </small>
                <button v-if="m.body" aria-label="复制消息内容" @click="copy(m.body)">
                  <Copy :size="13" />
                </button>
              </div>
              <small class="bad" v-if="m.detail">{{ m.detail }}</small>
            </div>
          </article>
        </template>
      </div>
      <button v-if="jump" class="jump text-link" @click="bottom">
        <ArrowDown :size="14" />
        新消息
      </button>
    </div>
    <div v-if="failure" class="room-alert">
      加载聊天记录失败
      <button class="text-link" @click="load()">
        <RefreshCw :size="14" />
        重试
      </button>
    </div>
    <div v-else-if="meta && (blocked || !canWrite || paused)" class="locked">
      <LockKeyhole :size="15" />
      <span class="flex">
        {{ paused ? '已暂停刷新，继续刷新后可回复。' : blocked || '只读成员可查看会话' }}
      </span>
      <button v-if="paused" class="text-link" @click="emit('resume')">恢复刷新</button>
      <button v-else-if="canWrite" class="text-link" @click="openContact">
        查看{{ kind === 'group' ? '群组' : '联系人' }}
        <ArrowUpRight :size="14" />
      </button>
    </div>
    <div v-else-if="meta && canWrite" class="reply-editor">
      <div class="compose-tools">
        <div class="template-picker">
          <FileText :size="15" />
          <el-select
            v-model="picker"
            aria-label="快捷回复模板"
            placeholder="使用模板"
            filterable
            :disabled="busy || applying"
            @visible-change="fetchTemplates"
            @change="useTemplate"
          >
            <el-option v-for="t in templates" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </div>
        <ReplyLibrary
          v-model="draft.body"
          :limit="4000"
          :aid="aid"
          :disabled="busy || applying || paused"
        />
        <ImageInput :key="kind + target" compact v-model="draft.image" />
        <button class="text-link contact" @click="openContact">
          <ShieldCheck :size="15" />
          联系授权
        </button>
      </div>
      <textarea
        ref="input"
        v-model="draft.body"
        maxlength="4000"
        aria-label="会话回复"
        :placeholder="kind === 'group' ? '输入群聊消息…' : '输入回复内容…'"
        :readonly="busy || applying"
        @keydown="shortcut"
      />
      <div class="send-row">
        <small>{{ draft.body.length }} / 4000</small>
        <small class="shortcut">Ctrl / ⌘ + Enter</small>
        <el-button
          type="primary"
          :icon="Send"
          :loading="busy"
          :disabled="applying || (!draft.body.trim() && !draft.image)"
          @click="reply"
        >
          发送{{ kind === 'group' ? '到群' : '回复' }}
        </el-button>
      </div>
    </div>
  </section>
</template>
<style scoped>
.common-list {
  overflow: auto;
  max-height: 45vh;
}
.common-list button {
  width: 100%;
  padding: 12px;
  border-bottom: 1px solid var(--line);
  color: var(--ink);
  text-align: left;
  overflow-wrap: anywhere;
}
.common-list small {
  color: var(--muted);
}
.common-list button:hover {
  color: var(--primary);
  background: var(--fog);
}
.room {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  overflow: hidden;
}
.room-head,
.foot,
.author,
.locked,
.room-alert,
.compose-tools,
.send-row,
.template-picker,
.attachment,
.peer button {
  display: flex;
  align-items: center;
  gap: 8px;
}
.room-head {
  height: 71px;
  flex: none;
  padding: 0 21px;
  gap: 12px;
  border-bottom: 1px solid var(--line);
}
.back {
  display: none;
}
.peer b {
  color: var(--ink);
  font-size: 15px;
}
.peer button {
  color: var(--muted);
  font-size: 12px;
  margin-top: 1px;
  gap: 6px;
}
.peer button:hover {
  color: var(--primary);
}
.mark-one {
  font-size: 12px;
}
.transcript {
  position: relative;
  min-height: 0;
  flex: 1;
  background: var(--fog);
}
.chat-scroll {
  position: absolute;
  inset: 0;
  padding: 12px 22px 7px;
  overflow: auto;
  overscroll-behavior: contain;
  overflow-anchor: none;
  scrollbar-width: thin;
}
.chat-scroll:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: -2px;
}
.earlier,
.jump {
  display: flex;
  margin: 0 auto;
  font-size: 12px;
  padding: 6px 13px;
  border-radius: 20px;
}
.jump {
  position: absolute;
  bottom: 14px;
  right: 22px;
  background: var(--card);
  box-shadow: var(--raised);
  border: 1px solid var(--line);
}
.day {
  font-size: 11px;
  margin: 9px 0 18px;
  color: var(--muted);
  text-align: center;
  font-variant-numeric: tabular-nums;
}
article {
  display: flex;
  gap: 10px;
  margin-bottom: 16px;
}
.speech {
  min-width: 0;
  max-width: min(76%, 630px);
  display: flex;
  flex-direction: column;
  align-items: start;
}
.author {
  max-width: 100%;
  font-size: 12px;
  line-height: 20px;
  color: var(--body);
  margin-bottom: 4px;
}
.author .clamp {
  font-weight: 550;
}
.author small,
.foot small {
  font-size: 11px;
  color: var(--muted);
}
.foot {
  min-height: 22px;
  gap: 7px;
  flex-wrap: wrap;
  margin-top: 4px;
}
.foot button {
  color: var(--muted);
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 7px;
}
.foot button:hover {
  color: var(--primary);
  background: var(--soft);
}
.foot :deep(.badge) {
  font-size: 11px;
  background: transparent;
  padding: 1px;
  height: 20px;
}
.foot :deep(.badge i) {
  display: none;
}
.new-dot {
  width: 6px;
  height: 6px;
  background: var(--accent);
  border-radius: 50%;
}
.bubble {
  padding: 10px 14px;
  border-radius: 4px 15px 15px;
  background: var(--card);
  border: 1px solid var(--line);
  color: var(--ink);
  box-shadow: 0 2px 4px #18326504;
  max-width: 100%;
  line-height: 1.65;
  font-size: 14px;
}
.attachment {
  display: inline-flex;
  gap: 5px;
  vertical-align: middle;
  margin-right: 4px;
  font-size: 13px;
}
.out {
  flex-direction: row-reverse;
}
.out .speech {
  align-items: flex-end;
}
.out .bubble {
  background: var(--active-fill);
  color: white;
  border-color: transparent;
  border-radius: 15px 4px 15px 15px;
  box-shadow: 0 3px 5px var(--accent-shadow);
}
.out .author,
.out .foot {
  flex-direction: row-reverse;
}
.foot .bad,
.speech small {
  overflow-wrap: anywhere;
}
.locked,
.room-alert {
  padding: 17px 22px;
  font-size: 13px;
  line-height: 1.6;
  border-top: 1px solid var(--line);
  gap: 10px;
  flex: none;
  color: var(--muted);
}
.room-alert {
  justify-content: space-between;
  color: var(--danger);
}
.locked svg {
  flex: none;
}
.locked .text-link {
  white-space: nowrap;
}
.reply-editor {
  border-top: 1px solid var(--line);
  background: var(--card);
  flex: none;
  padding: 8px 21px 14px;
}
.compose-tools {
  flex-wrap: wrap;
  gap: 5px 16px;
}
.compose-tools :deep(.thumb) {
  width: 46px;
  height: 37px;
}
.compose-tools :deep(.el-button) {
  color: var(--body);
  font-weight: 480;
  min-height: 32px;
}
.compose-tools :deep(.el-button:hover),
.template-picker:hover {
  color: var(--primary);
}
.contact {
  margin-left: auto;
  font-size: 12px;
  color: var(--muted);
}
.contact:hover {
  color: var(--primary);
}
.template-picker {
  gap: 4px;
}
.template-picker .el-select {
  width: 83px;
}
.template-picker :deep(.el-select__wrapper) {
  box-shadow: none;
  min-height: 34px;
  padding-inline: 2px;
}
.template-picker :deep(.el-select__placeholder) {
  color: var(--body);
  font-size: 13px;
}
.template-picker :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 2px var(--focus);
}
textarea {
  width: 100%;
  resize: none;
  display: block;
  min-height: clamp(54px, 7vh, 92px);
  background: transparent;
  padding: 4px 1px;
  line-height: 1.6;
  border: 0;
  outline: none;
  color: var(--ink);
  font-size: 14px;
}
textarea::placeholder {
  color: var(--faint);
}
.reply-editor:focus-within {
  border-color: var(--el-color-primary-light-5);
}
.send-row {
  justify-content: end;
  gap: 15px;
  margin-top: 3px;
}
.send-row small {
  font-size: 11px;
  color: var(--muted);
}
.send-row small:first-child {
  margin-right: auto;
}
.send-row .el-button {
  height: 34px;
}
@media (max-width: 800px) {
  .room {
    height: calc(100dvh - var(--bar) - 103px - var(--safe-t) - var(--safe-b));
    min-height: 360px;
  }
  .back {
    display: flex;
    flex: none;
    margin-left: -6px;
  }
  .room-head {
    padding-inline: 10px;
    gap: 8px;
    height: 61px;
  }
  .room-head :deep(.badge) {
    display: none;
  }
  .room-head .icon-btn,
  .mark-one {
    min-height: 42px;
    width: 34px;
    justify-content: center;
  }
  .mark-one span {
    display: none;
  }
  .chat-scroll {
    padding-inline: 13px;
  }
  article {
    gap: 8px;
  }
  .speech {
    max-width: 82%;
  }
  .bubble {
    font-size: 14px;
    padding: 9px 12px;
  }
  .foot button {
    width: 28px;
    height: 28px;
  }
  .locked,
  .room-alert {
    font-size: 12px;
    padding: 13px;
  }
  .reply-editor {
    padding: 5px 13px 12px;
  }
  .send-row .el-button {
    height: 38px;
  }
  .compose-tools {
    gap: 4px 10px;
  }
  .compose-tools :deep(.el-button) {
    min-height: 40px;
  }
  .compose-tools .contact {
    display: none;
  }
  textarea {
    font-size: 16px;
    min-height: 52px;
  }
  .shortcut {
    display: none;
  }
}
</style>
