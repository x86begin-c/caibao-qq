<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api, base, canWrite, isAdmin, ok, prepareBroadcast, state, warn, type Row } from '../state'
const router = useRouter()
const emit = defineEmits<{ changed: [] }>()
const open = ref(false),
  busy = ref(false),
  registering = ref(false)
const rows = ref<Row[]>([]),
  proof = ref(''),
  confirmed = ref(false)
const ready = computed(() => rows.value.filter((c) => c.state === 'ready'))
const pending = computed(() => rows.value.filter((c) => ['unknown', 'scope'].includes(c.state)))
const labels: Record<string, string> = {
  self: '本人',
  removed: '已不是好友',
  blocked: '拒绝联系',
  unsubscribed: '已退订',
  unknown: '待授权',
  scope: '未授权群发',
  ready: '可群发',
}
let aid = state.aid
let request = 0
watch(
  () => state.aid,
  () => {
    request++
    open.value = false
    rows.value = []
    busy.value = false
  },
)
function refs(list: Row[]) {
  return list.map(({ id, qq }) => ({ id, qq }))
}
async function preview(list: Row[]) {
  return api<Row[]>(base(aid) + '/friends/broadcast-preview', 'POST', { friends: refs(list) })
}
async function show(list: Row[]) {
  if (busy.value || !canWrite.value) return
  const seq = ++request
  aid = state.aid
  busy.value = true
  try {
    const result = await preview(list)
    if (seq !== request || aid !== state.aid) return
    rows.value = result
    proof.value = ''
    confirmed.value = registering.value = false
    open.value = true
  } finally {
    if (seq === request) busy.value = false
  }
}
async function grant() {
  if (
    busy.value ||
    !pending.value.length ||
    !proof.value.trim() ||
    !confirmed.value ||
    !isAdmin.value ||
    aid !== state.aid
  )
    return
  const seq = request
  busy.value = true
  try {
    const result = await api(base(aid) + '/friends/broadcast-grant', 'POST', {
      friends: refs(pending.value),
      confirmed: confirmed.value,
      proof: proof.value.trim(),
    })
    if (seq !== request || aid !== state.aid) return
    ok('已登记 ' + result.changed + ' 位好友的群发授权，尚未发送消息')
    emit('changed')
    registering.value = confirmed.value = false
    proof.value = ''
    const updated = await preview(rows.value)
    if (seq === request) rows.value = updated
  } catch {
    if (seq === request) open.value = false
  } finally {
    if (seq === request) busy.value = false
  }
}
async function compose() {
  if (busy.value || !ready.value.length || !canWrite.value || aid !== state.aid) return
  const seq = request
  busy.value = true
  try {
    const updated = await preview(rows.value)
    if (seq !== request || aid !== state.aid) return
    const changed = updated.some(
      (c, i) => c.id !== rows.value[i]?.id || c.state !== rows.value[i]?.state,
    )
    rows.value = updated
    if (changed) return warn('名单有变化，请重新核对收件人')
    prepareBroadcast(aid, ready.value)
    open.value = false
    await router.push('/tasks?bulk=selected')
  } finally {
    if (seq === request) busy.value = false
  }
}
defineExpose({ show })
</script>
<template>
  <el-dialog
    title="核对好友群发"
    v-model="open"
    width="490px"
    append-to-body
    destroy-on-close
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    :show-close="!busy"
  >
    <div class="stack">
      <b>
        已选 {{ rows.length }} 位 · 可群发 {{ ready.length }} 位 · 跳过
        {{ rows.length - ready.length }} 位
      </b>
      <div class="recipients">
        <div v-for="c in rows" :key="c.id" class="recipient">
          <Face :qq="c.qq" :name="c.name" :size="32" />
          <div class="flex">
            <b class="clamp">{{ c.name }}</b>
            <small>{{ c.qq }}</small>
          </div>
          <el-tag :type="c.state === 'ready' ? 'success' : 'info'" size="small">
            {{ labels[c.state] }}
          </el-tag>
        </div>
      </div>
      <p class="note" v-if="pending.length && !registering">
        好友关系和人工私聊许可不含群发通知。{{
          isAdmin ? '仅对明确同意接收群发通知的人登记授权。' : '请管理员核对并登记授权。'
        }}
      </p>
      <template v-if="isAdmin && pending.length">
        <el-button v-if="!registering" plain type="primary" @click="registering = true">
          登记群发授权（{{ pending.length }}）
        </el-button>
        <template v-else>
          <b>登记以下 {{ pending.length }} 位好友的群发许可</b>
          <p class="names">{{ pending.map((c) => c.name + '（' + c.qq + '）').join('、') }}</p>
          <el-input
            v-model="proof"
            type="textarea"
            :rows="2"
            maxlength="460"
            placeholder="记录同意时间、渠道及授权范围"
          />
          <el-checkbox v-model="confirmed">上述好友均已同意接收群发通知（立即 / 定时）</el-checkbox>
        </template>
      </template>
    </div>
    <template #footer>
      <el-button :disabled="busy" @click="registering ? (registering = false) : (open = false)">
        返回
      </el-button>
      <el-button
        v-if="registering"
        type="primary"
        :disabled="!confirmed || !proof.trim()"
        :loading="busy"
        @click="grant"
      >
        确认登记
      </el-button>
      <el-button v-else type="primary" :disabled="!ready.length" :loading="busy" @click="compose">
        写消息（{{ ready.length }}）
      </el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.recipients,
.names {
  max-height: min(32vh, 280px);
  overflow: auto;
  overflow-wrap: anywhere;
}
.recipient {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
}
.recipient small {
  display: block;
  color: var(--muted);
  margin-top: 3px;
}
.names {
  font-size: 13px;
  line-height: 1.6;
  max-height: 90px;
}
.el-checkbox {
  height: auto;
  white-space: normal;
}
.el-checkbox :deep(.el-checkbox__label) {
  line-height: 1.6;
}
</style>
