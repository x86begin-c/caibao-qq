<script setup lang="ts">
import { computed, ref, watch, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  api,
  base,
  listen,
  refreshUnread,
  query,
  ok,
  warn,
  fmt,
  state,
  canWrite,
  tickets,
  sources,
  selected,
  confirm,
  type Target,
  type Row,
} from '../state'
import {
  Send,
  Search,
  Headset,
  CheckCheck,
  Pause,
  Play,
  MessageSquare,
  MessagesSquare,
  ArrowDownLeft,
  ArrowUpRight,
  ChevronLeft,
  Radio,
  Reply,
  CirclePause,
  WifiOff,
} from 'lucide-vue-next'
import ConversationInbox from '../components/ConversationInbox.vue'
import { sendManual } from '../manualMessage'
import Targets from '../components/Targets.vue'
import Composer from '../components/Composer.vue'
const router = useRouter(),
  route = useRoute()
const q = ref(''),
  status = ref(route.query.status === 'unknown' ? 'unknown' : ''),
  source = ref(''),
  page = ref(1),
  data = ref<Row>({ items: [], total: 0 }),
  paused = ref(false),
  busy = ref(false)
const compose = ref(false),
  targets = ref<Target[]>([]),
  body = ref(''),
  image = ref('')
const aid = state.aid
let active = true
onUnmounted(() => {
  active = false
})
const conversations = computed(
  () => !onlyUnread.value && !route.query.target && route.query.feed !== '1',
)
const onlyUnread = computed(() => route.query.unread === '1')
const marking = ref(false)
function view(unread: boolean) {
  status.value = ''
  source.value = ''
  q.value = ''
  router.replace({ path: '/messages', query: unread ? { unread: '1' } : { feed: '1' } })
}
async function mark() {
  const snapshot = state.unread
  if (!snapshot?.count || marking.value || paused.value) return
  const uid = state.user?.id,
    qq = selected.value?.qq
  marking.value = true
  try {
    if (
      !(await confirm(
        `仅为当前登录用户标记 QQ ${qq} 的 ${snapshot.count} 条未读消息（含全部会话）。新到消息仍保留未读，QQ 客户端不受影响。`,
        '全部标为已读',
      ))
    )
      return
    if (state.aid !== aid || state.user?.id !== uid || route.path !== '/messages') return
    await api(base(aid) + '/read', 'POST', { through: snapshot.through })
    await refreshUnread()
    if (state.aid === aid) {
      ok('已更新阅读进度')
      filter()
    }
  } finally {
    marking.value = false
  }
}
let seq = 0
async function load() {
  const s = ++seq
  if (conversations.value) return
  const d = await api(
    '/messages' +
      query({
        aid: state.aid,
        kind: route.query.kind,
        target: route.query.target,
        q: q.value,
        page: page.value,
        status: onlyUnread.value ? undefined : status.value,
        unread: onlyUnread.value || undefined,
        source: source.value,
        size: 30,
      }),
  )
  if (seq === s) {
    if (page.value > 1 && !d.items.length) page.value = Math.max(1, Math.ceil(d.total / 30))
    else data.value = d
  }
}
function filter() {
  if (page.value === 1) load()
  else page.value = 1
}
listen(['messages', 'reads'], () => {
  if (!paused.value) load()
})
watch(page, load)
watch([source, status, () => route.fullPath], filter)
function start(m?: Row) {
  const a = m
    ? { kind: m.kind, qq: m.target, member: '' }
    : route.query.target
      ? {
          kind: route.query.kind as any,
          qq: String(route.query.target),
          member: String(route.query.member || ''),
        }
      : null
  targets.value = a ? [a] : []
  body.value = ''
  image.value = ''
  compose.value = true
}
async function send() {
  if (busy.value) return
  const t = targets.value[0]
  if (!t) return warn('请选定接收对象')
  const text = body.value,
    photo = image.value
  busy.value = true
  try {
    if (
      await sendManual(
        t,
        text,
        photo,
        () =>
          active &&
          compose.value &&
          targets.value[0] === t &&
          body.value === text &&
          image.value === photo,
      )
    ) {
      compose.value = false
      if (active) load()
    }
  } finally {
    busy.value = false
  }
}
if (route.query.member && canWrite.value) start()
function togglePause() {
  paused.value = !paused.value
  if (!paused.value) load()
}
function clearFilters() {
  q.value = ''
  source.value = ''
  status.value = ''
  filter()
}
</script>
<template>
  <div
    :class="{ 'room-open': conversations && route.query.talk && Number(route.query.aid) === aid }"
    class="message-page"
  >
    <Heading note="按会话处理咨询，或在全部消息中筛选发送记录与协议回执。">
      <el-button :icon="Headset" @click="tickets('human')">人工客服</el-button>
      <el-button :icon="Send" v-if="canWrite" type="primary" @click="start()">立即发送</el-button>
    </Heading>
    <section class="panel">
      <div v-if="route.query.target" class="between conversation">
        <button class="text-link" @click="router.push('/messages')">
          <ChevronLeft :size="16" />
          全部消息
        </button>
        <h4>{{ route.query.kind === 'group' ? '群聊' : '好友' }} {{ route.query.target }}</h4>
      </div>
      <div v-if="!route.query.target" :class="{ 'inbox-controls': conversations }">
        <div class="message-tabs">
          <button class="rooms-tab" :aria-pressed="conversations" @click="router.replace('/messages')">
            <MessagesSquare :size="16" />
            会话
          </button>
          <button :aria-pressed="!onlyUnread && !conversations" @click="view(false)">全部消息</button>
          <button :aria-pressed="onlyUnread" @click="view(true)">
            仅看未读
            <span v-if="state.unread">{{ state.unread.count }}</span>
          </button>
          <button
            v-if="state.unread?.count"
            class="text-link mark"
            :disabled="marking || paused || state.offline"
            @click="mark"
          >
            <CheckCheck :size="16" />
            全部标为已读
          </button>
        </div>
        <div v-if="conversations" class="feed-info compact-live">
          <div class="connection">
            <span :class="paused || !state.live ? 'warn' : 'good'">
              <component :is="paused ? CirclePause : state.live ? Radio : WifiOff" :size="15" />
              {{ paused ? '已暂停刷新' : state.live ? '实时刷新中' : '正在重连' }}
            </span>
            <span>{{ selected?.qq }} {{ selected?.online ? '在线' : '离线' }}</span>
          </div>
          <button class="text-link" @click="togglePause">
            <component :is="paused ? Play : Pause" :size="14" />
            {{ paused ? '继续刷新' : '暂停刷新' }}
          </button>
        </div>
      </div>
      <ConversationInbox v-if="conversations" :paused="paused" @resume="togglePause" />
      <template v-else>
        <div class="toolbar">
          <div class="actions">
            <el-input
              v-model="q"
              placeholder="搜索消息内容、名称或号码"
              :prefix-icon="Search"
              clearable
              @keyup.enter="filter"
              @clear="filter"
            />
            <el-select v-if="!onlyUnread" v-model="source" placeholder="全部来源" clearable>
              <el-option v-for="(v, k) in sources" :key="k" :label="v" :value="k" />
            </el-select>
            <el-select v-if="!onlyUnread" v-model="status" placeholder="全部状态" clearable>
              <el-option label="已接收" value="received" />
              <el-option label="已发送" value="sent" />
              <el-option label="发送失败" value="failed" />
              <el-option label="待核实" value="unknown" />
            </el-select>
            <el-button @click="filter">查询</el-button>
          </div>
        </div>
        <div class="feed-info">
          <div class="connection" role="status">
            <span :class="paused || !state.live ? 'warn' : 'good'">
              <component :is="paused ? CirclePause : state.live ? Radio : WifiOff" :size="16" />
              {{ paused ? '已暂停刷新' : state.live ? '实时刷新中' : '正在重连' }}
            </span>
            <span>{{ selected?.qq }} {{ selected?.online ? '在线' : '离线' }}</span>
            <span class="extra">{{ paused ? '仅暂停页面刷新' : '最新消息在前' }}</span>
          </div>
          <button class="text-link" @click="togglePause">
            <component :is="paused ? Play : Pause" :size="14" />
            {{ paused ? '继续刷新' : '暂停刷新' }}
          </button>
        </div>
        <Empty
          v-if="!data.total"
          :title="q || status || source ? '没有匹配的消息' : onlyUnread ? '暂无未读消息' : '暂无消息'"
          :icon="MessageSquare"
          :note="
            q || status || source
              ? '更改关键词或清除来源和状态筛选。'
              : onlyUnread
                ? '新收到的好友消息和群消息会显示在这里。'
                : '这个账号的收发记录和协议回执会显示在这里。'
          "
        >
          <el-button v-if="q || status || source" @click="clearFilters">清除筛选</el-button>
        </Empty>
        <article v-for="m in data.items" :key="m.id" :class="{ outgoing: m.direction === 'out' }">
          <Face
            :qq="m.direction === 'in' ? m.sender || m.target : selected?.qq || ''"
            :name="m.direction === 'in' ? m.name : '我'"
            :size="39"
          />
          <div class="flex stack">
            <div class="between">
              <div class="inline who">
                <i class="new-dot" v-if="m.unread" aria-label="未读" title="未读"></i>
                <b class="clamp">{{ m.direction === 'in' ? m.name || m.sender : '我' }}</b>
                <span v-if="m.direction === 'in'">{{ m.sender }}</span>
                <component
                  :is="m.direction === 'in' ? ArrowDownLeft : ArrowUpRight"
                  :size="16"
                  :class="m.direction === 'in' ? 'green' : 'blue'"
                />
                <button
                  class="text-link"
                  @click="router.push({ path: '/messages', query: { kind: m.kind, target: m.target } })"
                >
                  {{ m.kind === 'group' ? '群' : '私聊' }} {{ m.target }}
                  {{ m.member ? '@' + m.member : '' }}
                </button>
              </div>
              <small class="number">{{ fmt(m.created) }}</small>
            </div>
            <div class="break msg">
              {{ (m.image ? '[图片] ' : '') + (m.body || (!m.image ? '[非文本消息]' : '')) }}
            </div>
            <div class="inline">
              <Badge :value="m.status" />
              <small>{{ sources[m.source] }} {{ m.remote_id ? '· ID ' + m.remote_id : '' }}</small>
              <span class="danger">{{ m.detail }}</span>
              <el-button v-if="canWrite" link type="primary" :icon="Reply" @click="start(m)">
                回复
              </el-button>
            </div>
          </div>
        </article>
        <Pager v-model="page" :total="data.total" />
      </template>
    </section>
    <el-drawer
      v-model="compose"
      destroy-on-close
      size="550px"
      title="发送消息"
      :close-on-click-modal="false"
    >
      <el-form label-position="top">
        <el-form-item label="接收对象" required>
          <Targets v-model="targets" single scope="manual" />
        </el-form-item>
        <Composer v-model:body="body" v-model:image="image" />
        <div class="note">
          发送前再次核验授权、名单、限额及重复内容。回执表示协议端已接受消息，不代表对方已读。
        </div>
      </el-form>
      <template #footer>
        <el-button @click="compose = false">取消</el-button>
        <el-button :icon="Send" type="primary" :loading="busy" @click="send">立即发送</el-button>
      </template>
    </el-drawer>
  </div>
</template>
<style scoped>
.rooms-tab {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.room-open :deep(.heading) {
  transition: none;
}
@media (max-width: 800px) {
  .room-open :deep(.heading),
  .room-open .message-tabs,
  .room-open .feed-info.compact-live {
    display: none;
  }
  .room-open {
    margin-bottom: -22px;
  }
}
@media (max-width: 435px) {
  .rooms-tab svg {
    display: none;
  }
}
@media (max-width: 365px) {
  .message-tabs .mark {
    margin-left: 0;
  }
}
.message-tabs {
  display: flex;
  gap: 22px;
  align-items: center;
  flex-wrap: wrap;
  padding: 0 22px;
  border-bottom: 1px solid var(--line);
}
.message-tabs button[aria-pressed] {
  min-height: 50px;
  color: var(--muted);
  font-weight: 540;
  border-bottom: 2px solid transparent;
}
.message-tabs button[aria-pressed='true'] {
  color: var(--primary);
  border-color: currentColor;
}
.message-tabs span {
  display: inline-block;
  padding: 2px 6px;
  margin-left: 2px;
  font-size: 12px;
  background: var(--soft);
  border-radius: 7px;
  color: var(--primary);
}
.mark {
  margin-left: auto;
  min-height: 36px;
  font-size: 13px;
}
.mark:disabled {
  opacity: 0.6;
  cursor: default;
}
.new-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  background: var(--primary);
  border-radius: 50%;
}
@media (max-width: 540px) {
  .message-tabs {
    gap: 0 11px;
    padding: 0 13px;
    font-size: 13px;
  }
  .mark {
    font-size: 12px;
  }
  .message-tabs span {
    margin: 0;
    padding: 2px 4px;
  }
}
@media (max-width: 365px) {
  .mark svg {
    display: none;
  }
  .message-tabs {
    padding-inline: 10px;
    gap: 0 8px;
  }
}

.toolbar .actions {
  width: 100%;
}
.toolbar .el-input {
  width: clamp(255px, 30vw, 410px);
}
.conversation {
  background: var(--pale);
  padding: 15px 22px;
  flex-wrap: wrap;
}
.feed-info,
.connection,
.connection span {
  display: flex;
  align-items: center;
}
.feed-info {
  padding: 9px 22px;
  background: var(--fog);
  border-block: 1px solid var(--line);
  justify-content: space-between;
  color: var(--muted);
  font-size: 12px;
  flex-wrap: wrap;
  gap: 8px;
}
.feed-info .text-link {
  min-height: 27px;
}
.connection {
  flex-wrap: wrap;
  gap: 13px;
}
.connection span {
  gap: 7px;
  line-height: 1.2;
}
.connection span + span {
  border-left: 1px solid var(--stroke);
  padding-left: 13px;
}
article {
  display: flex;
  gap: 15px;
  padding: 21px 23px 17px;
  border-bottom: 1px solid var(--line);
  color: var(--muted);
  font-size: 13px;
}
article:last-of-type {
  border-bottom: 0;
}
article .stack {
  gap: 9px;
}
article .between {
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 6px;
}
article b {
  color: var(--ink);
  font-size: 14px;
}
.who {
  max-width: 100%;
  gap: 8px;
}
.who b {
  max-width: min(300px, 47vw);
}
.who .text-link {
  color: var(--body);
}
.who .text-link:hover {
  color: var(--primary);
}
.msg {
  padding: 10px 14px;
  border-radius: 4px 15px 15px 15px;
  background: var(--fog);
  color: var(--ink);
  font-size: 14px;
  width: fit-content;
  max-width: 92%;
  line-height: 1.8;
}
.outgoing .msg {
  background: var(--pale);
}
article .danger {
  overflow-wrap: anywhere;
}
article .el-button {
  margin-left: auto;
}
@media (max-width: 720px) {
  .toolbar .actions {
    display: grid;
    grid-template-columns: 1fr 1fr auto;
  }
  .toolbar .el-input {
    grid-column: 1/-1;
    width: 100%;
  }
  .toolbar .el-select {
    width: 100%;
    min-width: 0;
  }
  .feed-info {
    padding: 6px 14px;
    gap: 3px;
    font-size: 11px;
  }
  .connection {
    gap: 7px;
  }
  .connection span {
    gap: 4px;
  }
  .connection span + span {
    padding-left: 7px;
  }
  .connection .extra {
    display: none;
  }
  .feed-info .text-link {
    min-height: 36px;
    font-size: 12px;
  }
  .conversation {
    padding: 12px 15px;
  }
  article {
    padding: 16px 14px 12px;
    gap: 11px;
  }
  .msg {
    max-width: 100%;
    padding: 9px 11px;
  }
  .who {
    gap: 5px;
  }
  article .inline:last-child {
    gap: 6px;
  }
  article .el-button {
    min-height: 34px;
  }
}
@media (min-width: 801px) {
  .inbox-controls {
    display: flex;
    align-items: center;
    justify-content: space-between;
    border-bottom: 1px solid var(--line);
  }
  .inbox-controls .message-tabs {
    border-bottom: 0;
    flex: 1;
  }
  .inbox-controls .mark {
    border-left: 1px solid var(--line);
    border-radius: 0;
    padding-left: 18px;
    min-height: 20px;
    order: 2;
  }
  .inbox-controls .compact-live {
    gap: 15px;
    background: none;
    border: 0;
    padding: 0 22px;
    order: 1;
  }
  .inbox-controls .compact-live button {
    font-size: 13px;
  }
}
@media (min-width: 801px) and (max-width: 1200px) {
  .inbox-controls .compact-live .connection span + span {
    display: none;
  }
  .inbox-controls .message-tabs {
    gap: 15px;
    padding-right: 8px;
  }
  .inbox-controls .compact-live {
    padding-left: 8px;
  }
}
</style>
