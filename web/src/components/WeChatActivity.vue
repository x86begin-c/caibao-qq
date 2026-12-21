<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import {
  BellOff,
  MessageCircle,
  Star,
  Search,
  UserRoundPlus,
  RefreshCw,
  UserCheck,
  Pin,
} from 'lucide-vue-next'
import { consents, type Row } from '../state'
import { describe, type Person } from '../wechat'
import Pager from './Pager.vue'

const props = defineProps<{
  contacts: Person[]
  mode: string
  ready: boolean
  busy: boolean
  run: (path: string, data?: Row) => Promise<any>
}>()
defineEmits<{ compose: [people: Person[], preset?: string]; apply: [] }>()
const inbox = computed(() => props.mode === 'inbox')
const items = ref<Row[]>(),
  term = ref(''),
  page = ref(1),
  star = ref(false),
  excludeMuted = ref(false)
const lookup = computed(() => {
  const map = new Map<string, Person | null>()
  for (const person of props.contacts) {
    map.set(person.name, person.ambiguous || map.has(person.name) ? null : person)
  }
  return map
})
const matches = computed(() => {
  const q = term.value.trim().toLowerCase()
  return (items.value || [])
    .map((entry, i) => ({ entry, i, contact: lookup.value.get(entry.name) }))
    .filter(
      ({ entry, contact }) =>
        (!star.value || contact?.starred) &&
        (!excludeMuted.value || !contact?.muted) &&
        (!q ||
          [entry.name, entry.text, entry.preview, contact?.alias].some((field) =>
            field?.toLowerCase().includes(q),
          )),
    )
    .sort((a, b) => Number(!!b.contact?.pinned) - Number(!!a.contact?.pinned))
})
const clipped = computed(() => matches.value.slice((page.value - 1) * 25, page.value * 25))
let live = true
onUnmounted(() => {
  live = false
  items.value = undefined
})
function reset() {
  items.value = undefined
  term.value = ''
  star.value = false
  excludeMuted.value = false
  page.value = 1
}
async function read() {
  const d = await props.run('read/' + props.mode)
  if (live) {
    page.value = 1
    items.value = d.items
  }
}
</script>
<template>
  <div class="toolbar">
    <div class="column">
      <h3>{{ inbox ? '最近会话' : '新的朋友' }}</h3>
      <span class="hint">
        {{
          inbox
            ? '按需读取会话预览，仅唯一匹配的记录可写消息。'
            : '查看新朋友申请，请到微信里逐条核对和处理。'
        }}
      </span>
    </div>
    <div class="actions">
      <el-button v-if="!inbox" :icon="UserRoundPlus" @click="$emit('apply')">添加好友</el-button>
      <el-button :icon="RefreshCw" type="primary" :disabled="!ready || busy" @click="read">
        {{ items ? '重新读取' : inbox ? '读取最近会话' : '读取好友申请' }}
      </el-button>
    </div>
  </div>
  <div v-if="!items" class="wx-wait">
    <component :is="inbox ? MessageCircle : UserCheck" :size="34" />
    <h3>{{ ready ? '等待你确认读取' : '请先连接微信助手并核对账号' }}</h3>
    <p>仅在你主动读取时显示。切换栏目后清空本页数据。{{ !inbox ? '不自动通过或清除好友申请。' : '' }}</p>
  </div>
  <template v-else>
    <div class="actions wx-find">
      <el-input
        v-model="term"
        :prefix-icon="Search"
        clearable
        :placeholder="inbox ? '搜索名称或预览' : '搜索申请'"
        @input="page = 1"
      />
      <template v-if="inbox">
        <el-checkbox v-model="star" @change="page = 1">只看星标</el-checkbox>
        <el-checkbox v-model="excludeMuted" @change="page = 1">隐藏免打扰</el-checkbox>
      </template>
      <button class="text-link" @click="reset">清空本页</button>
    </div>
    <div v-if="!clipped.length" class="pad hint">
      {{ items.length ? '没有匹配的记录' : '本次没有读到记录' }}
    </div>
    <article v-for="{ entry, i, contact } in clipped" :key="i" class="between">
      <div v-if="inbox" class="column flex">
        <b>
          {{ contact ? describe(contact) : entry.name }}
          <Pin v-if="contact?.pinned" :size="13" />
          <Star v-if="contact?.starred" :size="13" />
          <BellOff v-if="contact?.muted" :size="13" />
        </b>
        <p>{{ entry.preview || '没有文字预览' }}</p>
        <small>
          {{ entry.time }} ·
          {{
            contact === null
              ? '有重名，请到微信核对'
              : contact
                ? consents[contact.consent]
                : '尚未匹配通讯录'
          }}
        </small>
      </div>
      <p v-else>{{ entry.text }}</p>
      <el-button v-if="contact" link type="primary" @click="$emit('compose', [contact])">
        写消息
      </el-button>
    </article>
    <Pager v-model="page" :total="matches.length" :size="25" />
  </template>
</template>
<style scoped>
.wx-wait {
  text-align: center;
  color: var(--muted);
  padding: 30px 20px 55px;
}
.wx-wait svg {
  color: var(--primary);
  margin-bottom: 10px;
}
.wx-wait p {
  font-size: 13px;
  margin-top: 10px;
  line-height: 1.8;
}
.wx-find {
  padding: 0 21px 14px;
}
.wx-find .el-input {
  width: 230px;
  max-width: 100%;
}
article {
  border-top: 1px solid var(--line);
  padding: 15px 23px;
  overflow-wrap: anywhere;
  font-size: 13px;
}
article b {
  color: var(--ink);
  font-size: 14px;
}
article small {
  font-size: 12px;
  color: var(--muted);
}
article p {
  white-space: pre-wrap;
  line-height: 1.7;
}
@media (max-width: 600px) {
  .wx-find {
    padding: 0 14px 12px;
  }
  .wx-find .el-input {
    width: 100%;
  }
  article {
    padding: 14px;
  }
}
</style>
