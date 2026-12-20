<script setup lang="ts">
import { ref } from 'vue'
import { Send, ShieldCheck } from 'lucide-vue-next'
import {
  api,
  base,
  canWrite,
  directFriends,
  selected,
  state,
  UnconfirmedOperation,
  warn,
  type Row,
} from '../state'
import BatchProgress from './BatchProgress.vue'
import GroupDispatch from './GroupDispatch.vue'
const nativeGroups = ref<InstanceType<typeof GroupDispatch>>()
const emit = defineEmits<{ finished: [] }>()
const progress = ref<InstanceType<typeof BatchProgress>>()
const visible = ref(false),
  accepted = ref(false),
  working = ref(false)
const rows = ref<Row[]>([])
const label = (row: Row) => (row.name ? row.name + ' · QQ ' + row.qq : 'QQ ' + row.qq)
const checking = ref(false)
let aid = 0
async function inspect(row: Row) {
  if (checking.value || working.value || aid !== state.aid || !canWrite.value) return
  checking.value = true
  try {
    const result = await api(
      base(aid) + '/requests/' + row.id + '/friend-check',
      'POST',
      undefined,
      true,
    )
    row.requirement = result.rule === 0 ? '允许直接添加' : '需要对方通过验证'
    row.noGreeting = result.rule === 1 && !row.body?.trim()
    row.checkFailed = false
  } catch (error) {
    row.requirement = error instanceof Error ? error.message : '核对失败，未发送'
    row.noGreeting = false
    row.checkFailed = true
  } finally {
    checking.value = false
  }
}
function open(items: Row[]) {
  if (
    ['napcat', 'icalingua'].includes(selected.value?.group_applications) &&
    items.length &&
    items.every((t) => t.kind === 'join_group')
  ) {
    nativeGroups.value?.open(items)
    return
  }
  if (
    !items.length ||
    !items.every((t) => t.kind === 'add_friend') ||
    working.value ||
    !directFriends(selected.value)
  )
    return
  aid = state.aid
  rows.value = items.map((t) => ({ ...t }))
  accepted.value = false
  visible.value = true
}
defineExpose({ open, resumeGroups: () => nativeGroups.value?.open() })
async function send() {
  if (
    !accepted.value ||
    checking.value ||
    working.value ||
    aid !== state.aid ||
    !canWrite.value ||
    rows.value.some((r) => r.checkFailed)
  )
    return
  if (!directFriends(selected.value) || !selected.value?.online)
    return warn('请先连接支持提交申请的 QQ 账号')
  visible.value = false
  working.value = true
  try {
    await progress.value?.run(
      '提交好友申请',
      rows.value,
      label,
      async (t) => {
        const response = await api(
          base(aid) + '/requests/submit',
          'POST',
          { ids: [t.id], confirmed: true },
          true,
        )
        const r = response.items?.[0]
        if (!r || r.id !== t.id || r.state === 'uncertain')
          throw new UnconfirmedOperation(r?.reason || '未收到申请回执')
        if (!['confirmed', 'submitted'].includes(r.state)) throw new Error(r.reason || '申请未提交')
        return r.reason
      },
      true,
    )
  } finally {
    working.value = false
    emit('finished')
  }
}
</script>
<template>
  <el-dialog
    append-to-body
    v-model="visible"
    width="490px"
    destroy-on-close
    :close-on-click-modal="false"
    title="确认提交好友申请"
  >
    <div class="stack">
      <div class="between">
        <b>QQ {{ selected?.qq }}</b>
        <span class="muted">共 {{ rows.length }} 条</span>
      </div>
      <div class="review-list">
        <div v-for="r in rows" :key="r.id">
          <div class="between">
            <b class="clamp">{{ label(r) }}</b>
            <small class="muted">{{ r.group ? '来自群 ' + r.group : '按 QQ 号添加' }}</small>
          </div>
          <p class="break">{{ r.body || '未填写验证消息' }}</p>
          <div v-if="selected?.friend_applications === 'napcat'" class="between">
            <small :class="r.checkFailed ? 'note amber' : 'muted'">
              {{ r.requirement || '检查要求只查询，不会发送申请' }}
            </small>
            <el-button
              link
              type="primary"
              :disabled="checking || working || !selected?.online"
              @click="inspect(r)"
            >
              检查要求
            </el-button>
          </div>
          <p v-if="r.noGreeting" class="note amber">
            验证消息为空。对方需要确认，建议说明来意，财宝不会代填。
          </p>
        </div>
      </div>
      <div class="terms">
        <ShieldCheck :size="17" />
        <span>
          逐条提交，遇到拒绝、断线或回执不明会停止。发出后无法从财宝撤回。QQ 有外发记录也需对方确认收到。
        </span>
      </div>
      <el-checkbox v-model="accepted" class="consent">
        已核对名单，所选联系人同意接收好友申请
      </el-checkbox>
      <p v-if="!selected?.online" class="note amber">账号离线，请先在账号管理中重新连接。</p>
      <p v-if="rows.some((r) => r.checkFailed)" class="note amber">
        名单中有未通过检查的号码。请重新检查或返回列表取消勾选该项。
      </p>
    </div>
    <template #footer>
      <div class="actions end">
        <el-button @click="visible = false">暂不提交</el-button>
        <el-button
          type="primary"
          :icon="Send"
          @click="send"
          :disabled="
            !accepted || !selected?.online || checking || working || rows.some((r) => r.checkFailed)
          "
        >
          确认提交（{{ rows.length }}）
        </el-button>
      </div>
    </template>
  </el-dialog>
  <BatchProgress ref="progress" />
  <GroupDispatch ref="nativeGroups" @finished="emit('finished')" />
</template>
<style scoped>
.review-list {
  max-height: min(32vh, 300px);
  overflow: auto;
  background: var(--pale);
  border-radius: 12px;
  padding: 0 14px;
}
.review-list > div {
  padding: 11px 0;
}
.review-list > div + div {
  border-top: 1px solid var(--line);
}
.review-list p,
.terms {
  font-size: 13px;
  color: var(--muted);
  line-height: 1.7;
}
.review-list p {
  margin-top: 4px;
}
.review-list small {
  white-space: nowrap;
}
.terms {
  display: flex;
  gap: 9px;
}
.terms svg {
  margin-top: 3px;
  flex: none;
  color: var(--accent);
}
.consent {
  height: auto;
  white-space: normal;
}
.consent :deep(.el-checkbox__label) {
  line-height: 1.6;
  white-space: normal;
}
</style>
