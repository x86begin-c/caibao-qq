<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { UsersRound } from 'lucide-vue-next'
import {
  api,
  base,
  canWrite,
  fmt,
  nameOf,
  selected,
  state,
  UnconfirmedOperation,
  type Row,
} from '../state'

const props = defineProps<{ selection: Row[] }>()
const emit = defineEmits<{ created: [] }>()
const visible = ref(false),
  busy = ref(false),
  confirmed = ref(false)
const name = ref(''),
  error = ref('')
const members = ref<Row[]>([]),
  recent = ref<Row[]>([])
const preview = ref<Row>(),
  outcome = ref<Row>()
let aid = 0,
  generation = 0
const labels: Record<string, string> = { created: '已返回群号', uncertain: '待核实', failed: '未受理' }
const issue = computed(() => {
  if (!selected.value?.online) return '请先在账号管理登录当前个人 QQ。'
  if (!selected.value?.group_chats) return '当前连接未提供建群服务。请使用新版财宝托管 QQ 登录。'
  if (members.value.length < 2) return '请在好友列表中勾选至少两位好友，再点击「发起群聊」。'
  return ''
})
function valid(seq: number) {
  return seq === generation && visible.value && canWrite.value && aid === state.aid
}
function close() {
  visible.value = false
  generation++
  members.value = recent.value = []
  preview.value = outcome.value = undefined
  name.value = error.value = ''
  confirmed.value = busy.value = false
}
watch(() => [state.aid, state.user?.id], close)
function show() {
  if (!canWrite.value || visible.value) return
  close()
  aid = state.aid
  members.value = props.selection.map((c) => ({ id: c.id, qq: c.qq, name: nameOf(c) }))
  visible.value = true
  const seq = generation
  void api<Row[]>(base(aid) + '/group-chats', 'GET', undefined, true)
    .then((rows) => {
      if (valid(seq)) recent.value = rows
    })
    .catch(() => {})
}
async function submit() {
  if (busy.value || !valid(generation) || issue.value || !name.value.trim() || outcome.value) return
  const seq = generation
  const committing = !!preview.value
  if (committing && !confirmed.value) return
  busy.value = true
  error.value = ''
  try {
    if (!committing) {
      const data = await api(
        base(aid) + '/group-chats/check',
        'POST',
        {
          name: name.value.trim(),
          friends: members.value.map(({ id, qq }) => ({ id, qq })),
        },
        true,
      )
      if (!valid(seq)) return
      preview.value = data
      confirmed.value = false
    } else {
      const result = await api(
        base(aid) + '/group-chats/create',
        'POST',
        {
          preview: preview.value?.preview,
          confirmed: true,
        },
        true,
      )
      if (!valid(seq)) return
      outcome.value = result
      if (result.state === 'created') emit('created')
    }
  } catch (e: any) {
    if (!valid(seq)) return
    if (committing && e instanceof UnconfirmedOperation) {
      outcome.value = {
        state: 'uncertain',
        reason: '未收到建群回执，请在 QQ 或群组管理中核对，不会自动重试。',
      }
    } else {
      preview.value = undefined
      confirmed.value = false
      error.value = e.message || '核对失败，请同步好友后重试。'
    }
  } finally {
    if (valid(seq)) busy.value = false
  }
}
</script>
<template>
  <el-button :icon="UsersRound" @click="show">发起群聊</el-button>
  <el-dialog
    title="发起群聊"
    :model-value="visible"
    width="480px"
    append-to-body
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    :show-close="!busy"
    @close="close"
    destroy-on-close
  >
    <div class="stack">
      <p>发起账号 {{ selected?.qq }} · 邀请 {{ members.length }} 位好友</p>
      <template v-if="outcome">
        <b>{{ labels[outcome.state] }}{{ outcome.group ? ' · 群 ' + outcome.group : '' }}</b>
        <p role="status" class="note" :class="{ amber: outcome.state !== 'created' }">
          {{ outcome.reason }}
        </p>
      </template>
      <p v-else-if="issue" class="note amber">{{ issue }}</p>
      <template v-else>
        <b v-if="preview" class="break">群名 · {{ preview.name }}</b>
        <el-input
          v-else
          v-model="name"
          :disabled="busy"
          placeholder="输入新群名称"
          aria-label="新群名称"
          maxlength="30"
          show-word-limit
        />
        <div class="friends">
          <div v-for="c in preview?.members || members" :key="c.qq" class="member">
            <Face :qq="c.qq" :name="c.name" :size="30" />
            <span class="flex clamp">{{ c.name }}</span>
            <small>{{ c.qq }}</small>
          </div>
        </div>
        <p class="note">
          {{
            preview
              ? '确认后将创建一个新 QQ 群并邀请以上好友。好友是否入群以 QQ 为准。'
              : '下一步只核对好友关系。邀请仅适用于本次群聊，不会开通群发或自动回复。'
          }}
        </p>
        <el-checkbox v-if="preview" v-model="confirmed" :disabled="busy">
          以上好友均已同意本次群聊邀请
        </el-checkbox>
        <p v-if="error" class="note amber" role="alert">{{ error }}</p>
      </template>
      <details v-if="!preview && recent.length">
        <summary>最近建群记录</summary>
        <div v-for="row in recent" :key="row.id" class="member">
          <small>{{ fmt(row.created, true) }}</small>
          <span>{{ row.count }} 位</span>
          <b>{{ row.group ? '群 ' + row.group : labels[row.state] }}</b>
        </div>
      </details>
    </div>
    <template #footer>
      <el-button :disabled="busy" @click="close">{{ outcome ? '完成' : '返回' }}</el-button>
      <el-button
        v-if="!issue && !outcome"
        :loading="busy"
        type="primary"
        :disabled="!name.trim() || (preview && !confirmed)"
        @click="submit"
      >
        {{ preview ? '确认建群并邀请' : '核对邀请名单' }}
      </el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.friends {
  max-height: min(32vh, 280px);
  overflow: auto;
}
.member {
  display: flex;
  align-items: center;
  gap: 12px;
  border-bottom: 1px solid var(--line);
  padding: 8px 0;
}
.member small {
  color: var(--muted);
}
summary {
  cursor: pointer;
  color: var(--primary);
}
.el-checkbox {
  white-space: normal;
  height: auto;
}
</style>
