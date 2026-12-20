<script setup lang="ts">
import { computed, ref } from 'vue'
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
import FriendTasks from './FriendTasks.vue'
import GroupDispatch from './GroupDispatch.vue'
const nativeGroups = ref<InstanceType<typeof GroupDispatch>>()
const emit = defineEmits<{ finished: [] }>()
const tasks = ref<InstanceType<typeof FriendTasks>>()
const on170 = ref<'wait' | 'cancel'>('wait')
const timing = ref<'now' | 'fixed' | 'random'>('now')
const fixed = ref(60),
  shortest = ref(1),
  longest = ref(60)
const bounds = computed(() =>
  timing.value === 'now'
    ? [0, 0]
    : timing.value === 'fixed'
      ? [fixed.value, fixed.value]
      : [shortest.value, longest.value],
)
const invalidTime = computed(
  () =>
    timing.value !== 'now' &&
    (bounds.value.some((n) => !Number.isInteger(n) || n < 1 || n > 86400) ||
      bounds.value[0] > bounds.value[1]),
)
const visible = ref(false),
  accepted = ref(false),
  working = ref(false)
const reviewPage = ref(1)
const rows = ref<Row[]>([])
const remaining = computed(() => rows.value.filter((r) => !r.question))
const unavailable = computed(
  () => !remaining.value.length || invalidTime.value || rows.value.some((r) => r.checkFailed),
)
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
    if (result.id !== row.id) throw new Error('名单已变更，请重新核对')
    row.question = result.code === 'friend_question'
    row.requirement = row.question
      ? '需在 QQ 作答，已从本次名单跳过'
      : result.reason || (result.rule === 0 ? '允许直接添加' : '需要对方通过验证')
    row.noGreeting = result.rule === 1 && !row.body?.trim()
    row.checkFailed = !row.question && ![0, 1].includes(result.rule)
    accepted.value = false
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
  reviewPage.value = 1
  rows.value = items.map((t) => ({ ...t }))
  accepted.value = false
  timing.value = 'now'
  on170.value = 'wait'
  fixed.value = longest.value = 60
  shortest.value = 1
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
    unavailable.value
  )
    return
  if (!directFriends(selected.value) || !selected.value?.online)
    return warn('请先连接支持提交申请的 QQ 账号')
  working.value = true
  const source = aid
  try {
    const [minimum, maximum] = bounds.value
    const task = await api(base(aid) + '/friend-tasks', 'POST', {
      ids: remaining.value.map((t) => t.id),
      minimum,
      maximum,
      on_170: on170.value,
      confirmed: true,
    })
    if (source !== state.aid) return
    visible.value = false
    tasks.value?.open(task.id)
  } catch (e) {
    if (e instanceof UnconfirmedOperation && source === state.aid) {
      visible.value = false
      warn('未取得创建回执，请先核对添加任务，勿重复提交。')
      tasks.value?.open()
    }
  } finally {
    working.value = false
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
    :show-close="!working"
    :close-on-press-escape="!working"
    title="确认提交好友申请"
  >
    <div class="stack">
      <div class="between">
        <b>QQ {{ selected?.qq }}</b>
        <span class="muted">共 {{ rows.length }} 条</span>
      </div>
      <div class="review-list" :key="reviewPage">
        <div v-for="r in rows.slice((reviewPage - 1) * 50, reviewPage * 50)" :key="r.id">
          <div class="between">
            <b class="clamp">{{ label(r) }}</b>
            <small class="muted">{{ r.group ? '来自群 ' + r.group : '按 QQ 号添加' }}</small>
          </div>
          <p class="break">{{ r.body || '未填写验证消息' }}</p>
          <div v-if="selected?.friend_applications === 'napcat'" class="between">
            <small class="break" :class="r.checkFailed || r.question ? 'warn' : 'muted'">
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
      <Pager v-if="rows.length > 50" v-model="reviewPage" :size="50" :total="rows.length" />
      <div class="timing" v-if="rows.length > 1">
        <div class="between">
          <b>添加间隔</b>
          <small class="muted">轮到任务且等待期结束后处理首人</small>
        </div>
        <el-radio-group v-model="timing" aria-label="添加间隔" :disabled="working">
          <el-radio-button value="now">立即逐条</el-radio-button>
          <el-radio-button value="fixed">固定间隔</el-radio-button>
          <el-radio-button value="random">随机间隔</el-radio-button>
        </el-radio-group>
        <div class="delay-fields" v-if="timing === 'fixed'">
          <span>每隔</span>
          <el-input-number
            v-model="fixed"
            :precision="0"
            :min="1"
            :max="86400"
            :value-on-clear="60"
            aria-label="固定秒数"
            controls-position="right"
          />
          <span>秒添加一人</span>
        </div>
        <div class="delay-fields" v-else-if="timing === 'random'">
          <el-input-number
            v-model="shortest"
            :precision="0"
            :min="1"
            :max="86400"
            :value-on-clear="1"
            aria-label="最短秒数"
            controls-position="right"
          />
          <span>至</span>
          <el-input-number
            v-model="longest"
            :precision="0"
            :min="1"
            :max="86400"
            :value-on-clear="60"
            aria-label="最长秒数"
            controls-position="right"
          />
          <span>秒</span>
        </div>
        <small class="warn" v-if="invalidTime">请填写有效秒数，最短间隔不得超过最长间隔。</small>
      </div>
      <div v-if="remaining.length > 1 && selected?.friend_applications === 'napcat'" class="timing">
        <b>QQ 返回 170 时</b>
        <el-radio-group
          v-model="on170"
          aria-label="遇到 170 时的处理方式"
          :disabled="working"
          @change="accepted = false"
        >
          <el-radio-button value="wait">等待 2 小时</el-radio-button>
          <el-radio-button value="cancel">自动取消</el-radio-button>
        </el-radio-group>
        <small class="muted" v-if="on170 === 'wait'">
          前两次各等 2 小时，原 QQ 从下一人继续。累计第 3 次暂停，需手动重试。已拒绝的申请不会重发。
        </small>
        <small class="muted" v-else>
          第一次收到 170 就取消剩余任务，未提交的成员保留在申请中心。同一账号仍需等待 2 小时。
        </small>
      </div>
      <p class="note amber" v-if="rows.length > remaining.length">
        {{ rows.length - remaining.length }} 人需在 QQ 作答，已列入「待答题」。本次仅处理其余
        {{ remaining.length }} 人。
      </p>
      <div class="terms">
        <ShieldCheck :size="17" />
        <span>
          确认后由服务器处理，关闭网页仍会继续。好友答题只跳过该人。安全验证、其他拒绝、断线或回执不明时停止。已发送的申请无法撤回。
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
        <el-button :disabled="working" @click="visible = false">暂不提交</el-button>
        <el-button
          type="primary"
          :icon="Send"
          @click="send"
          :disabled="!accepted || !selected?.online || checking || working || unavailable"
        >
          确认提交（{{ remaining.length }}）
        </el-button>
      </div>
    </template>
  </el-dialog>
  <FriendTasks ref="tasks" @finished="emit('finished')" />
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
.review-list .between {
  gap: 8px;
}
.review-list .between > :deep(.el-button) {
  flex-shrink: 0;
}
.timing {
  display: grid;
  gap: 9px;
  background: var(--pale);
  border-radius: 12px;
  padding: 12px;
}
.timing small {
  line-height: 1.6;
}
.timing .el-radio-group {
  display: flex;
  flex-wrap: nowrap;
}
.timing .el-radio-button {
  flex: 1;
  min-width: 0;
}
.timing :deep(.el-radio-button__inner) {
  width: 100%;
  padding-inline: 6px;
}
.delay-fields {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.delay-fields .el-input-number {
  width: 105px;
  min-width: 0;
  flex-shrink: 1;
}
.delay-fields span {
  flex-shrink: 0;
}
@media (max-width: 440px) {
  .timing {
    padding: 9px;
  }
  .timing :deep(.el-radio-button__inner) {
    font-size: 12px;
    padding-inline: 3px;
  }
  .review-list {
    max-height: 25vh;
  }
  .delay-fields {
    gap: 5px;
  }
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
