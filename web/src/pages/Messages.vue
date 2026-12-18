<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  api,
  base,
  listen,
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
  Pause,
  Play,
  MessageSquare,
  ArrowDownLeft,
  ArrowUpRight,
  ChevronLeft,
  Radio,
} from 'lucide-vue-next'
import Targets from '../components/Targets.vue'
import Composer from '../components/Composer.vue'
const router = useRouter(),
  route = useRoute()
const q = ref(''),
  status = ref(''),
  source = ref(''),
  page = ref(1),
  data = ref<Row>({ items: [], total: 0 }),
  paused = ref(false),
  busy = ref(false)
const compose = ref(false),
  targets = ref<Target[]>([]),
  body = ref(''),
  image = ref('')
let seq = 0
async function load() {
  const s = ++seq
  const d = await api(
    '/messages' +
      query({
        aid: state.aid,
        kind: route.query.kind,
        target: route.query.target,
        q: q.value,
        page: page.value,
        status: status.value,
        source: source.value,
        size: 30,
      }),
  )
  if (seq === s) data.value = d
}
function filter() {
  page.value = 1
  load()
}
listen(['messages'], () => {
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
  const t = targets.value[0]
  if (!t || (!body.value.trim() && !image.value)) return warn('请选定接收对象并填写内容')
  if (
    !(await confirm(
      '将通过 QQ ' +
        selected.value?.qq +
        ' 发送给 ' +
        (t.kind === 'group' ? '群 ' : '好友 ') +
        t.qq +
        (t.member ? ' @' + t.member : '') +
        '。请确认已获得授权。',
      '确认立即发送',
    ))
  )
    return
  busy.value = true
  try {
    const result = await api(base() + '/send', 'POST', {
      target: t,
      body: body.value,
      image: image.value,
    })
    ok('收到发送回执 · ' + result.message_id)
    compose.value = false
    load()
  } finally {
    busy.value = false
  }
}
if (route.query.member && canWrite.value) start()
function togglePause() {
  paused.value = !paused.value
  if (!paused.value) load()
}
</script>
<template>
  <Heading note="监控消息收发、查看协议回执和处理人工咨询。">
    <el-button :icon="Headset" @click="tickets('human')">人工客服</el-button>
    <el-button :icon="Send" v-if="canWrite" type="primary" @click="start()">立即发送</el-button>
  </Heading>
  <section class="panel">
    <div v-if="route.query.target" class="between pad">
      <button class="text-link" @click="router.push('/messages')">
        <ChevronLeft :size="16" />
        全部消息
      </button>
      <h4>{{ route.query.kind === 'group' ? '群聊' : '好友' }} {{ route.query.target }}</h4>
    </div>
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
        <el-select v-model="source" placeholder="全部来源" clearable>
          <el-option v-for="(v, k) in sources" :key="k" :label="v" :value="k" />
        </el-select>
        <el-select v-model="status" placeholder="全部状态" clearable>
          <el-option label="已接收" value="received" />
          <el-option label="已发送" value="sent" />
          <el-option label="发送失败" value="failed" />
          <el-option label="待核实" value="unknown" />
        </el-select>
        <el-button @click="filter">查询</el-button>
      </div>
      <button class="text-link" @click="togglePause">
        <component :is="paused ? Play : Pause" :size="15" />
        {{ paused ? '继续刷新' : '暂停刷新' }}
      </button>
    </div>
    <div class="feed-info">
      <Radio :size="15" />
      {{ paused ? '刷新已暂停，系统仍在接收消息' : state.live ? '实时刷新中' : '等待实时连接' }} ·
      {{ selected?.qq }} {{ selected?.online ? '在线' : '离线' }}
      <span>最新消息在前</span>
    </div>
    <Empty
      v-if="!data.total"
      title="没有匹配的消息"
      :icon="MessageSquare"
      note="账号接入后，收到和发送的消息会出现在这里。"
    />
    <article v-for="m in data.items" :key="m.id">
      <Face :qq="m.sender || m.target" :name="m.name" :size="38" />
      <div class="flex stack">
        <div class="between">
          <div class="inline">
            <b>{{ m.direction === 'in' ? m.name || m.sender : '我' }}</b>
            <span v-if="m.direction === 'in'">{{ m.sender }}</span>
            <component
              :is="m.direction === 'in' ? ArrowDownLeft : ArrowUpRight"
              :size="16"
              class="green"
            />
            <button
              class="text-link"
              @click="router.push({ path: '/messages', query: { kind: m.kind, target: m.target } })"
            >
              {{ m.kind === 'group' ? '群' : '私聊' }} {{ m.target }}
              {{ m.member ? '@' + m.member : '' }}
            </button>
          </div>
          <small>{{ fmt(m.created) }}</small>
        </div>
        <div class="break msg">
          {{ m.image ? '[图片] ' : '' }}{{ m.body || (!m.image ? '[非文本消息]' : '') }}
        </div>
        <div class="inline">
          <Badge :value="m.status" />
          <small>{{ sources[m.source] }} {{ m.remote_id ? '· ID ' + m.remote_id : '' }}</small>
          <span class="danger">{{ m.detail }}</span>
          <el-button v-if="canWrite" link type="primary" @click="start(m)">回复</el-button>
        </div>
      </div>
    </article>
    <Pager v-model="page" :total="data.total" />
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
</template>
<style scoped>
.feed-info {
  display: flex;
  align-items: center;
  padding: 10px 22px;
  background: var(--fog);
  border-block: 1px solid var(--line);
  gap: 9px;
  color: var(--muted);
  font-size: 12px;
}
.feed-info svg {
  color: var(--primary);
}
.feed-info span {
  margin-left: auto;
}
article {
  display: flex;
  gap: 14px;
  padding: 19px 22px;
  border-bottom: 1px solid var(--line);
  font-size: 13px;
  color: var(--muted);
}
article .stack {
  gap: 8px;
}
article .between {
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 5px;
}
article b {
  color: var(--ink);
}
article .el-button {
  margin-left: auto;
}
.msg {
  color: var(--ink);
  font-size: 14px;
}
@media (max-width: 580px) {
  article {
    padding: 16px 14px;
    gap: 10px;
  }
  .feed-info {
    padding: 9px 13px;
  }
  .feed-info span {
    display: none;
  }
}
</style>
