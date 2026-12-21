<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  CalendarClock,
  ClipboardCopy,
  ExternalLink,
  MessagesSquare,
  UsersRound,
  Settings2,
  Send,
} from 'lucide-vue-next'
import { api, consents, stages, fmt, ok, confirm, copy, type Row } from '../state'
import { describe, kindName, uniqueLines, localTime, toSeconds, type Person } from '../wechat'
import Pager from './Pager.vue'

const props = defineProps<{
  root: string
  ready: boolean
  busy: boolean
  run: (path: string, data?: Row) => Promise<any>
}>()
const emit = defineEmits<{ reload: []; compose: [people: Person[], preset?: string] }>()
const visible = ref(false),
  saving = ref(false)
const person = ref<Person>(),
  view = ref<'edit' | 'chat'>('edit'),
  tags = ref(''),
  time = ref('')
const names = ref<string[]>(),
  history = ref<{ sender: string; text: string; type: string }[]>()
const query = ref(''),
  page = ref(1)
const endpoint = computed(() => 'contacts/' + person.value?.id)
const canUse = computed(() => props.ready && !props.busy && !person.value?.ambiguous)
const group = computed(() => person.value?.kind === 'group')
const relation = computed(() => (group.value ? '群成员' : '共同群聊'))
const actions = computed(() => [
  ['pin', '置顶'],
  ['unpin', '取消置顶'],
  ['mute', '开启免打扰'],
  ['unmute', '关闭免打扰'],
  ...(group.value
    ? []
    : [
        ['star', '设为星标'],
        ['unstar', '取消星标'],
      ]),
])
const matches = computed(() =>
  (names.value || []).filter((n) => n.toLowerCase().includes(query.value.trim().toLowerCase())),
)
const clipped = computed(() => matches.value.slice((page.value - 1) * 30, page.value * 30))
const details = computed(() =>
  person.value?.ambiguous
    ? '存在重名。请在微信中使用独立备注，再重新同步。'
    : !props.ready
      ? '连接 Windows 助手并核对微信账号后可用。'
      : props.busy
        ? '请查看电脑微信助手上的确认窗口。'
        : '下列操作会打开电脑微信，可能改变会话未读状态。本次读取的内容只在这里临时显示。',
)
let version = 0
function show(p: Person, tab: 'edit' | 'chat' = 'edit') {
  version++
  person.value = { ...p }
  view.value = tab
  tags.value = p.tags.join('，')
  time.value = localTime(p.follow_at)
  query.value = ''
  names.value = undefined
  history.value = undefined
  page.value = 1
  visible.value = true
}
defineExpose({ show })
function close() {
  version++
  history.value = undefined
  names.value = undefined
}
async function save() {
  const p = person.value
  if (saving.value || !p) return
  const { alias, category, stage, consent, proof, notes, starred, pinned, muted } = p
  const ticket = version
  saving.value = true
  try {
    await api(props.root + '/' + endpoint.value, 'PUT', {
      alias,
      category,
      stage,
      consent,
      proof,
      notes,
      starred,
      pinned,
      muted,
      follow_at: toSeconds(time.value),
      tags: uniqueLines(tags.value.replace(/[，,]/g, '\n')),
    })
    if (ticket === version) visible.value = false
    emit('reload')
    ok()
  } finally {
    saving.value = false
  }
}
async function operate(op: string) {
  const ticket = version
  if (!canUse.value) return
  const change = actions.value.find(([code]) => code === op)
  if (
    change &&
    !(await confirm(
      '在电脑微信中对「' +
        person.value?.name +
        '」执行「' +
        change[1] +
        '」？请在电脑上核对打开的会话。',
      '修改微信设置',
    ))
  )
    return
  if (ticket !== version) return
  const data = await props.run(endpoint.value + '/' + op)
  if (ticket !== version) return
  if (op === 'members' || op === 'common') {
    query.value = ''
    page.value = 1
    names.value = data.items
    history.value = undefined
  } else if (op === 'history') {
    history.value = data.items
    names.value = undefined
  } else ok(data.detail)
}
function reply() {
  if (!person.value) return
  visible.value = false
  emit('compose', [person.value])
}
</script>
<template>
  <el-dialog
    v-model="visible"
    width="660px"
    append-to-body
    :title="person ? kindName(person.kind) + ' · ' + describe(person) : ''"
    @close="close"
  >
    <div v-if="person" class="stack wx-card">
      <div class="between wx-nav">
        <el-radio-group v-model="view">
          <el-radio-button value="edit">资料与跟进</el-radio-button>
          <el-radio-button value="chat">{{ group ? '群成员与会话' : '微信会话' }}</el-radio-button>
        </el-radio-group>
        <span class="hint">
          {{ person.checked ? '上次同步 ' + fmt(person.checked, true) : '手工录入' }}
        </span>
      </div>
      <div v-if="view === 'edit'" class="form-grid wx-form">
        <div class="full note">
          微信会话名　
          <b>{{ person.name }}</b>
          <span v-if="person.ambiguous">· 有重名，暂缓操作</span>
          <br />
          这里编辑的资料只用于财宝，不会修改微信通讯录。
        </div>
        <label>
          财宝备注名
          <el-input v-model="person.alias" maxlength="100" :placeholder="person.name" />
        </label>
        <label>
          分组
          <el-input v-model="person.category" maxlength="80" placeholder="例如，售后服务" />
        </label>
        <label class="full">
          标签
          <el-input v-model="tags" placeholder="多个标签用逗号分隔" />
        </label>
        <label>
          联系状态
          <el-select v-model="person.consent" aria-label="联系状态">
            <el-option v-for="(v, k) in consents" :key="k" :label="v" :value="k" />
          </el-select>
        </label>
        <label>
          授权依据{{ person.consent === 'allowed' ? '（必填）' : '' }}
          <el-input v-model="person.proof" maxlength="300" placeholder="何时、通过什么方式同意" />
        </label>
        <label>
          客户阶段
          <el-select v-model="person.stage">
            <el-option v-for="(v, k) in stages" :key="k" :label="v" :value="k" />
          </el-select>
        </label>
        <label>
          下次跟进
          <el-input v-model="time" type="datetime-local" :prefix-icon="CalendarClock" clearable />
        </label>
        <label class="full">
          跟进记录
          <el-input
            v-model="person.notes"
            type="textarea"
            :rows="3"
            maxlength="2000"
            show-word-limit
            placeholder="记录沟通要点和下一步安排"
          />
        </label>
        <div class="actions full">
          <el-checkbox v-model="person.pinned">置顶</el-checkbox>
          <el-checkbox v-model="person.starred">星标</el-checkbox>
          <el-checkbox v-model="person.muted">免打扰</el-checkbox>
        </div>
      </div>
      <template v-else>
        <div class="note" :class="{ amber: !canUse }">{{ details }}</div>
        <div class="actions wx-control">
          <el-button
            :icon="UsersRound"
            :disabled="!canUse"
            @click="operate(group ? 'members' : 'common')"
          >
            查看{{ relation }}
          </el-button>
          <el-button :icon="MessagesSquare" :disabled="!canUse" @click="operate('history')">
            最近消息
          </el-button>
          <el-button :icon="ExternalLink" :disabled="!canUse" @click="operate('open')">
            打开会话
          </el-button>
          <el-dropdown trigger="click" :disabled="!canUse" @command="operate">
            <el-button :disabled="!canUse" :icon="Settings2">微信设置</el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item v-for="[op, label] in actions" :key="op" :command="op">
                  {{ label }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
        <template v-if="names">
          <div class="between wx-nav">
            <b>{{ relation }} · {{ names.length }}</b>
            <button class="text-link" :disabled="!matches.length" @click="copy(matches.join('\n'))">
              <ClipboardCopy :size="15" />
              复制筛选结果
            </button>
          </div>
          <el-input v-model="query" :placeholder="'搜索' + relation" clearable @input="page = 1" />
          <div v-if="matches.length" class="wx-list wx-names">
            <div v-for="(name, i) in clipped" :key="i">{{ name }}</div>
          </div>
          <p v-else class="hint">没有匹配的记录</p>
          <Pager v-model="page" :total="matches.length" />
          <p v-if="group" class="hint">群昵称可能重名。添加好友时，请使用对方提供的微信号或手机号。</p>
        </template>
        <div v-else-if="history" class="wx-list">
          <article v-for="(item, i) in history" :key="i">
            <small>{{ item.sender || '会话消息' }} · {{ item.type }}</small>
            <p>{{ item.text || '非文字消息' }}</p>
          </article>
          <p v-if="!history.length" class="hint">没有读到最近消息</p>
        </div>
      </template>
    </div>
    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
      <el-button
        v-if="view === 'edit'"
        type="primary"
        :loading="saving"
        :disabled="person?.consent === 'allowed' && !person.proof.trim()"
        @click="save"
      >
        保存资料
      </el-button>
      <el-button v-else type="primary" :icon="Send" @click="reply">写消息</el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.wx-card {
  overflow-wrap: anywhere;
}
.wx-form {
  row-gap: 14px;
}
.wx-form > label {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;
  font-size: 13px;
}
.wx-nav {
  flex-wrap: wrap;
}
.wx-list {
  max-height: 340px;
  overflow: auto;
}
.wx-names {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.wx-names div,
article {
  padding: 10px 13px;
  border-radius: 9px;
  background: var(--fog);
}
article + article {
  margin-top: 10px;
}
article p {
  margin-top: 4px;
  white-space: pre-wrap;
  line-height: 1.7;
}
article small {
  color: var(--muted);
}
@media (max-width: 620px) {
  .wx-form {
    grid-template-columns: 1fr;
  }
  .wx-control > * {
    flex: 1 1 42%;
  }
  .wx-control :deep(.el-button) {
    width: 100%;
    padding: 0 7px;
  }
  .wx-form .actions {
    gap: 0;
  }
}
</style>
