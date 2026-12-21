<script setup lang="ts">
import { computed, ref, watch, onMounted, onUnmounted } from 'vue'
import {
  BellOff,
  Pin,
  Star,
  ContactRound,
  UsersRound,
  ClipboardList,
  Search,
  Settings2,
  Send,
  CalendarClock,
  SquarePen,
} from 'lucide-vue-next'
import { api, consents, stages, fmt, ok, copy, type Row } from '../state'
import { describe, kindName, uniqueLines, type Person, type ChatKind } from '../wechat'
import ChatFlags, { type ChatFlag } from './ChatFlags.vue'
import WeChatContact from './WeChatContact.vue'
import Pager from './Pager.vue'

const props = defineProps<{
  contacts: Person[]
  root: string
  kind?: ChatKind
  ready: boolean
  loading: boolean
  busy: boolean
  run: (path: string, data?: Row) => Promise<any>
}>()
const emit = defineEmits<{ reload: []; compose: [people: Person[], preset?: string] }>()
const query = ref(''),
  category = ref(''),
  consent = ref(''),
  filter = ref(''),
  page = ref(1)
const selected = ref<number[]>([])
const adding = ref(false),
  list = ref(''),
  saving = ref(false),
  bulk = ref(false),
  showFilters = ref(false)
const creatingGroup = ref(false)
const groupHint = ref('')
const groupNames = computed(() =>
  picked.value.filter((p) => !p.ambiguous && p.consent === 'allowed').map((p) => p.name),
)
function startGroup() {
  groupHint.value = ''
  creatingGroup.value = true
}
async function picker() {
  const res = await props.run('group-picker')
  groupHint.value = res.detail
}
const editor = ref<InstanceType<typeof WeChatContact>>()
const batchKey = ref('category'),
  value = ref(''),
  turnOn = ref(true)
const batchOptions: Record<string, string> = {
  category: '分组',
  tags: '标签',
  starred: '星标',
  pinned: '置顶',
  muted: '免打扰',
}
const clock = ref(Date.now() / 1000)
let timer = 0
onMounted(() => {
  timer = window.setInterval(() => {
    clock.value = Date.now() / 1000
  }, 15000)
})
onUnmounted(() => window.clearInterval(timer))
const title = computed(() => (props.kind ? kindName(props.kind) : '跟进'))
const names = computed(() => uniqueLines(list.value))
const rows = computed(() =>
  props.contacts.filter((p) => (props.kind ? p.kind === props.kind : p.follow_at > 0)),
)
const categories = computed(() => [...new Set(rows.value.map((p) => p.category).filter(Boolean))].sort())
function due(p: Person) {
  return p.follow_at > 0 && p.follow_at <= clock.value
}
const filtered = computed(() => {
  const term = query.value.trim().toLocaleLowerCase()
  const result = rows.value.filter(
    (p) =>
      (!term ||
        [p.name, p.alias, p.category, p.notes, ...p.tags].some((t) =>
          t.toLocaleLowerCase().includes(term),
        )) &&
      (!category.value || p.category === category.value) &&
      (!consent.value || p.consent === consent.value) &&
      (!filter.value ||
        (filter.value === 'star' && p.starred) ||
        (filter.value === 'due' && due(p)) ||
        (filter.value === 'manual' && !p.checked) ||
        (filter.value === 'ambiguous' && p.ambiguous)),
  )
  return props.kind ? result : result.sort((a, b) => a.follow_at - b.follow_at)
})
const visible = computed(() => filtered.value.slice((page.value - 1) * 30, page.value * 30))
const picks = computed(() => new Set(selected.value))
const picked = computed(() => filtered.value.filter((p) => picks.value.has(p.id)))
const all = computed(() => filtered.value.length > 0 && picked.value.length === filtered.value.length)
const invalid = computed(() => picked.value.filter((p) => p.consent !== 'allowed' || p.ambiguous).length)
const activeFilter = computed(() => !!(category.value || consent.value || filter.value || query.value))
watch([query, category, filter, consent], () => {
  page.value = 1
  selected.value = []
})
watch(filtered, (items) => {
  const ids = new Set(items.map((i) => i.id))
  selected.value = selected.value.filter((id) => ids.has(id))
  page.value = Math.min(page.value, Math.max(1, Math.ceil(items.length / 30)))
})
function reset() {
  query.value = ''
  category.value = ''
  filter.value = ''
  consent.value = ''
}
function pickAll() {
  selected.value = all.value ? [] : filtered.value.map((p) => p.id)
}
function selectPage() {
  selected.value = visible.value.map((p) => p.id)
}
function importList() {
  list.value = ''
  adding.value = true
}
async function upload() {
  if (!props.kind || !names.value.length || saving.value) return
  saving.value = true
  try {
    const res = await api(props.root + '/contacts', 'POST', { kind: props.kind, names: names.value })
    ok('新增 ' + res.added + ' 条，已保留 ' + (res.count - res.added) + ' 条已有记录')
    adding.value = false
    list.value = ''
    reset()
    emit('reload')
  } finally {
    saving.value = false
  }
}
async function organize(ids: number[], data: Row) {
  if (!ids.length || saving.value) return
  saving.value = true
  try {
    await api(props.root + '/organize', 'POST', { ids, ...data })
    if (bulk.value) {
      bulk.value = false
      selected.value = []
      ok('已整理 ' + ids.length + ' 条记录')
    }
    emit('reload')
  } finally {
    saving.value = false
  }
}
function change(p: Person, k: ChatFlag) {
  void organize([p.id], { [k]: !p[k] })
}
function batch() {
  batchKey.value = 'category'
  value.value = ''
  turnOn.value = true
  bulk.value = true
}
function applyBatch() {
  const k = batchKey.value
  const v =
    k === 'category'
      ? value.value.trim()
      : k === 'tags'
        ? uniqueLines(value.value.replace(/[，,]/g, '\n'))
        : turnOn.value
  void organize(
    picked.value.map((p) => p.id),
    { [k]: v },
  )
}
</script>

<template>
  <div class="toolbar">
    <div class="actions wx-find">
      <el-input
        v-model="query"
        clearable
        placeholder="搜索名称、分组、标签或备注"
        :prefix-icon="Search"
      />
      <el-button
        :icon="Settings2"
        :type="showFilters || activeFilter ? 'primary' : 'default'"
        plain
        @click="showFilters = !showFilters"
      >
        筛选
      </el-button>
    </div>
    <div class="actions wx-options">
      <el-button v-if="kind" :icon="ClipboardList" @click="importList">录入名单</el-button>
      <slot />
    </div>
  </div>
  <div v-if="showFilters || activeFilter" class="actions wx-filter">
    <el-select v-model="category" clearable placeholder="全部分组" filterable>
      <el-option v-for="name in categories" :key="name" :value="name" />
    </el-select>
    <el-select v-model="consent" clearable placeholder="联系状态">
      <el-option v-for="(v, k) in consents" :key="k" :value="k" :label="v" />
    </el-select>
    <el-select v-model="filter" clearable placeholder="更多条件">
      <el-option value="star" label="星标" />
      <el-option value="due" label="到期跟进" />
      <el-option value="manual" label="手工录入" />
      <el-option value="ambiguous" label="重名待核对" />
    </el-select>
    <button class="text-link" @click="reset">清空条件</button>
  </div>
  <div v-if="loading" class="pad"><el-skeleton :rows="3" animated /></div>
  <div v-else-if="!filtered.length" class="wx-empty">
    <component
      :is="!kind ? CalendarClock : kind === 'user' ? ContactRound : UsersRound"
      :size="36"
      :stroke-width="1.5"
    />
    <h3>{{ rows.length ? '没有符合条件的记录' : kind ? '还没有' + title + '记录' : '暂无跟进安排' }}</h3>
    <p>
      {{
        rows.length
          ? '可以清除筛选条件再试。'
          : kind
            ? '连接电脑后，可从微信同步名称。也可以先录入名单，整理分组和标签。'
            : '在好友或群聊的「资料」中设置跟进时间，到期的记录会排在前面。'
      }}
    </p>
    <el-button v-if="rows.length" @click="reset">查看全部</el-button>
  </div>
  <template v-else>
    <div class="wx-selection between">
      <div class="actions">
        <el-checkbox :model-value="all" :indeterminate="!!picked.length && !all" @change="pickAll">
          全选筛选结果（{{ filtered.length }}）
        </el-checkbox>
        <button v-if="filtered.length > 30" class="text-link" @click="selectPage">仅本页</button>
        <button v-if="picked.length" class="text-link" @click="selected = []">
          清空 {{ picked.length }} 项
        </button>
      </div>
      <div class="actions">
        <el-button v-if="kind === 'user'" :icon="UsersRound" @click="startGroup">发起群聊</el-button>
        <el-button :icon="SquarePen" :disabled="!picked.length || picked.length > 500" @click="batch">
          批量整理
        </el-button>
        <el-button
          type="primary"
          :icon="Send"
          :disabled="!picked.length || picked.length > 200"
          @click="emit('compose', picked)"
        >
          发起群发{{ picked.length ? ' · ' + picked.length : '' }}
        </el-button>
      </div>
    </div>
    <div v-if="picked.length > 200 || invalid" class="wx-warning">
      <span v-if="picked.length > 200">一次最多整理 500 项、创建 200 项消息，请缩小筛选范围。</span>
      <span v-if="invalid">{{ invalid }} 项未获授权或存在重名，执行时会重新核对并跳过。</span>
    </div>
    <article v-for="p in visible" :key="p.id" class="wx-person" :class="{ picked: picks.has(p.id) }">
      <label class="wx-label">
        <input v-model="selected" type="checkbox" :value="p.id" :aria-label="'选择 ' + p.name" />
        <span class="wx-avatar" :class="{ group: p.kind === 'group' }">
          <UsersRound v-if="p.kind === 'group'" :size="19" />
          <template v-else>{{ Array.from(describe(p))[0] }}</template>
        </span>
        <span class="column flex">
          <b>
            {{ describe(p) }}
            <Pin v-if="p.pinned" :size="13" />
            <Star v-if="p.starred" fill="currentColor" :size="13" />
            <BellOff v-if="p.muted" :size="13" />
          </b>
          <small>
            {{ p.alias ? p.name + ' · ' : ''
            }}{{ p.ambiguous ? '有重名' : p.checked ? '微信同步' : '手工录入'
            }}{{ !kind ? ' · ' + kindName(p.kind) : '' }}
          </small>
        </span>
      </label>
      <div class="wx-tags column">
        <span>{{ [p.category, ...p.tags].filter(Boolean).join(' · ') || '未分组' }}</span>
        <small :class="{ due: due(p) }">
          {{ stages[p.stage] }}{{ p.follow_at ? ' · ' + fmt(p.follow_at, true) + ' 跟进' : '' }}
        </small>
      </div>
      <div class="wx-state">
        <span :class="p.consent">{{ consents[p.consent] }}</span>
      </div>
      <div class="actions">
        <button class="text-link" @click="editor?.show(p)">资料</button>
        <button class="text-link" @click="editor?.show(p, 'chat')">
          {{ p.kind === 'group' ? '群成员' : '会话' }}
        </button>
        <button class="text-link" @click="emit('compose', [p])">消息</button>
        <ChatFlags :value="p" :busy="saving" @change="change(p, $event)" />
      </div>
    </article>
    <Pager v-model="page" :total="filtered.length" />
  </template>
  <el-dialog v-model="creatingGroup" title="发起微信群聊" width="515px" append-to-body>
    <div class="stack">
      <div class="note">
        请在电脑微信的「发起群聊」窗口选择并核对成员。财宝只准备名单和打开选人窗口，不会代选或邀请任何人。
      </div>
      <div v-if="!picked.length" class="hint">可以先返回好友列表勾选好友，也可以在微信里直接选人。</div>
      <p v-if="picked.length > groupNames.length" class="hint">
        {{ picked.length - groupNames.length }} 个重名或未授权的联系人已从参考名单排除。
      </p>
      <template v-if="groupNames.length">
        <div class="between">
          <b>参考名单 · {{ groupNames.length }} 人</b>
          <button class="text-link" @click="copy(groupNames.join('\n'))">复制名单</button>
        </div>
        <p class="note wx-plan">{{ groupNames.join('、') }}</p>
      </template>
      <p v-if="!ready || groupHint || busy" class="hint">
        {{
          groupHint ||
          (busy ? '请在电脑上确认打开选人窗口。' : '连接电脑并核对账号后可从此处打开选人窗口。')
        }}
      </p>
    </div>
    <template #footer>
      <el-button @click="creatingGroup = false">返回</el-button>
      <el-button type="primary" :disabled="!ready || busy" @click="picker">打开微信选人窗口</el-button>
    </template>
  </el-dialog>
  <WeChatContact
    ref="editor"
    :root="root"
    :ready="ready"
    :busy="busy"
    :run="run"
    @reload="emit('reload')"
    @compose="(people, text) => emit('compose', people, text)"
  />
  <el-dialog v-model="adding" append-to-body :title="'录入' + title + '名单'" width="500px">
    <div class="stack">
      <p class="hint">
        请按电脑微信中的完整会话名逐行录入，每行一个，最多 1000
        个。重名请先在微信中设置独立备注。仅登记在财宝中，不会发出申请。
      </p>
      <el-input v-model="list" type="textarea" :rows="8" placeholder="每行一个微信会话名" />
      <span class="muted">去重后 {{ names.length }} 项 · 新增记录默认待授权</span>
    </div>
    <template #footer>
      <el-button @click="adding = false">取消</el-button>
      <el-button
        type="primary"
        :disabled="!names.length || names.length > 1000"
        :loading="saving"
        @click="upload"
      >
        确认录入
      </el-button>
    </template>
  </el-dialog>
  <el-dialog v-model="bulk" append-to-body :title="'整理所选 ' + picked.length + ' 项'" width="425px">
    <div class="stack">
      <el-select v-model="batchKey" @change="value = ''">
        <el-option v-for="(label, key) in batchOptions" :label="label" :value="key" :key="key" />
      </el-select>
      <el-input
        v-if="batchKey === 'category' || batchKey === 'tags'"
        v-model="value"
        :maxlength="batchKey === 'category' ? 80 : 600"
        :placeholder="batchKey === 'category' ? '填写新分组' : '多个标签用逗号分隔'"
      />
      <el-switch v-else v-model="turnOn" active-text="开启" inactive-text="关闭" />
      <div class="note">
        仅更新财宝的{{ batchOptions[batchKey] }}。{{
          batchKey === 'category' || batchKey === 'tags' ? '原有内容将被替换，留空会清除。' : ''
        }}联系授权需要逐项登记。
      </div>
    </div>
    <template #footer>
      <el-button @click="bulk = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="applyBatch">保存设置</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.wx-plan {
  max-height: 220px;
  overflow: auto;
}
.wx-find {
  flex: 1 1 320px;
}
.wx-find .el-input {
  flex: 1;
  min-width: 145px;
  max-width: 360px;
}
.wx-filter {
  padding: 0 23px 16px;
}
.wx-empty {
  text-align: center;
  padding: 36px 22px 64px;
  color: var(--muted);
}
.wx-empty svg {
  color: var(--primary);
  margin-bottom: 13px;
}
.wx-empty p {
  font-size: 13px;
  margin: 9px auto 18px;
  max-width: 410px;
  line-height: 1.8;
}
.wx-selection,
.wx-person,
.wx-warning {
  padding: 12px 23px;
  background: var(--fog);
  border-top: 1px solid var(--line);
}
.wx-selection {
  flex-wrap: wrap;
}
.wx-warning,
.due {
  color: var(--amber);
  font-size: 12px;
}
.wx-person {
  display: grid;
  background: var(--card);
  grid-template-columns: minmax(180px, 1.45fr) minmax(120px, 1fr) minmax(80px, 0.42fr) auto;
  gap: 12px;
  align-items: center;
  font-size: 13px;
  overflow-wrap: anywhere;
}
.wx-person:hover,
.wx-person.picked {
  background: color-mix(in srgb, var(--pale) 45%, var(--card));
}
.wx-label {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  cursor: pointer;
}
.wx-label input {
  width: 15px;
  height: 15px;
  flex: none;
  accent-color: var(--primary);
}
.wx-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 35px;
  height: 35px;
  border-radius: 50%;
  background: var(--pale);
  color: var(--primary);
  font-weight: 600;
}
.wx-avatar.group {
  color: #12875d;
  background: color-mix(in srgb, #09c87e 13%, var(--card));
  border-radius: 11px;
}
.wx-label b {
  color: var(--ink);
  font-size: 14px;
}
.wx-label svg {
  vertical-align: middle;
  color: var(--primary);
}
.wx-label .group svg {
  color: inherit;
}
.wx-person small {
  color: var(--muted);
  font-size: 12px;
}
.wx-person .due {
  color: var(--amber);
}
.wx-person .actions {
  justify-content: flex-end;
  gap: 14px;
}
.wx-tags span {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.wx-state span {
  border-radius: 20px;
  font-size: 12px;
  padding: 4px 9px;
  color: var(--amber);
  background: color-mix(in srgb, currentColor 10%, transparent);
}
.wx-state .allowed {
  color: var(--good, #108061);
}
.wx-state .blocked,
.wx-state .unsubscribed {
  color: var(--danger, #c53d53);
}
@media (max-width: 950px) {
  .wx-person {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px 12px;
  }
  .wx-state {
    grid-column: 2;
    grid-row: 1;
    text-align: right;
  }
  .wx-tags {
    padding-left: 28px;
  }
}
@media (max-width: 700px) {
  .wx-options {
    width: 100%;
    gap: 6px;
  }
  .wx-options :deep(.el-button) {
    flex: 1;
    padding: 0 6px;
    font-size: 12px;
  }
  .wx-options :deep(.el-icon) {
    display: none;
  }
  .wx-selection,
  .wx-person,
  .wx-warning {
    padding: 11px 14px;
  }
  .wx-filter {
    padding: 0 14px 12px;
  }
  .wx-filter .el-select {
    width: calc(50% - 6px);
  }
  .wx-label {
    gap: 8px;
  }
  .wx-person .actions {
    gap: 11px;
  }
  .wx-tags {
    grid-column: 1/-1;
    flex-direction: row;
    gap: 12px;
    align-items: center;
    padding-left: 22px;
  }
  .wx-tags small {
    flex: none;
  }
  .wx-person .actions {
    grid-column: 1/-1;
    border-top: 1px dashed var(--line);
    padding-top: 5px;
    gap: 20px;
  }
}
</style>
