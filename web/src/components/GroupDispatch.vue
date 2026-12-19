<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { CheckCircle2, CircleAlert, LoaderCircle, UsersRound, Send } from 'lucide-vue-next'
import { api, base, canWrite, selected, state, UnconfirmedOperation, type Row } from '../state'

type Entry = {
  id: number
  group: string
  name: string
  state: string
  body: string
  reason: string
  resume?: number
  option?: number
  question?: string
}
type Batch = {
  batch: string
  protocol: string
  qq: string
  phase: 'checking' | 'ready' | 'sending' | 'stopped' | 'done'
  stopped: boolean
  items: Entry[]
  error: string
}
const emit = defineEmits<{ finished: [] }>()
const visible = ref(false),
  busy = ref(false),
  batch = ref<Batch>(),
  error = ref('')
const answers = reactive<Record<number, string>>({})
const disabled = ref<number[]>([])
let aid = 0,
  generation = 0,
  timer = 0
const localSdk = computed(() => (batch.value?.protocol || selected.value?.protocol) === 'icalingua')
const entries = computed(() => batch.value?.items || [])
const phase = computed(() => batch.value?.phase)
const live = computed(() => phase.value === 'checking' || phase.value === 'sending')
const ready = computed(() => entries.value.filter((t) => t.state === 'ready'))
const chosen = computed(() => ready.value.filter((t) => !disabled.value.includes(t.id)))
const submitted = computed(
  () => entries.value.filter((t) => ['confirmed', 'submitted'].includes(t.state)).length,
)
const completed = computed(
  () => entries.value.filter((t) => !['checking', 'waiting', 'sending'].includes(t.state)).length,
)
const needsAnswer = (t: Entry) => t.option === 4 || t.option === 5
const tooLong = (s: string) => new TextEncoder().encode(s).length > 255
const pendingAnswers = computed(() =>
  chosen.value.filter((t) => needsAnswer(t) && (!answers[t.id]?.trim() || tooLong(answers[t.id]))),
)
function nextAnswer() {
  const target = pendingAnswers.value[0]
  if (!target) return
  const field = document.getElementById('answer-' + target.id)
  field?.focus()
  field?.scrollIntoView({ block: 'center', behavior: 'instant' })
}
const queued = computed(() => entries.value.find((t) => t.resume))
const invalid = computed(() =>
  chosen.value.some((t) =>
    needsAnswer(t) ? !answers[t.id]?.trim() || tooLong(answers[t.id]) : tooLong(t.body),
  ),
)
const labels: Record<string, string> = {
  waiting: '排队中',
  checking: '检查中',
  sending: '提交中',
  skipped: '已跳过',
  submitted: '已受理',
  confirmed: '已入群',
  failed: '未受理',
  uncertain: '待核实',
}
const modes: Record<number, string> = {
  0: '核对群号',
  1: '允许加入',
  2: '管理员审核',
  4: '回答问题',
  5: '回答问题并审核',
}
const headline = computed(() => {
  if (!batch.value) return error.value ? '未能检查群号' : '正在连接本机 QQ'
  if (phase.value === 'ready')
    return ready.value.length
      ? localSdk.value
        ? '核对群号和验证消息'
        : '核对入群要求'
      : '没有可提交的群'
  if (phase.value === 'checking') return localSdk.value ? '正在核对群号' : '正在核对群资料'
  if (phase.value === 'sending') return '正在提交入群申请'
  return phase.value === 'done' ? '批次处理完成' : '本批次已停止'
})
function toggle(t: Entry) {
  if (disabled.value.includes(t.id)) disabled.value = disabled.value.filter((id) => id !== t.id)
  else disabled.value.push(t.id)
}
function valid(n: number) {
  return n === generation && visible.value && state.aid === aid && canWrite.value
}
function clear() {
  generation++
  window.clearTimeout(timer)
  batch.value = undefined
  error.value = ''
  busy.value = false
  disabled.value = []
  for (const key of Object.keys(answers)) delete answers[Number(key)]
}
function dismiss() {
  if (!visible.value) return
  visible.value = false
  clear()
  emit('finished')
}
onBeforeUnmount(clear)
watch(
  () => [state.aid, state.user?.id],
  () => {
    if (visible.value) dismiss()
  },
)

async function update(action = '', body?: unknown) {
  if (busy.value) return
  const n = generation
  busy.value = true
  error.value = ''
  window.clearTimeout(timer)
  try {
    const value = await api<Batch | null>(
      base(aid) + '/requests/group-batch' + action,
      action ? 'POST' : 'GET',
      body,
      true,
    )
    if (!valid(n)) return
    if (
      !value ||
      value.qq !== selected.value?.qq ||
      (batch.value && value.batch !== batch.value.batch)
    ) {
      batch.value = undefined
      error.value = '批次已经过期或变更，请返回申请中心核对记录。'
      return
    }
    batch.value = value
    if (live.value) timer = window.setTimeout(() => update(), 900)
    else emit('finished')
  } catch (e: any) {
    if (!valid(n)) return
    // A lost POST reply is never an instruction to post again.
    if (action && e instanceof UnconfirmedOperation) {
      if (batch.value && action === '/send') batch.value.phase = 'sending'
      error.value = '正在核实后台状态，请勿重复提交。'
      timer = window.setTimeout(() => update(), 1000)
    } else error.value = e?.message || '连接中断，请查看批次状态。'
  } finally {
    if (valid(n)) busy.value = false
  }
}
function open(rows?: Row[]) {
  if (!canWrite.value || visible.value) return
  clear()
  aid = state.aid
  visible.value = true
  if (rows?.length) void update('/check', { ids: rows.map((t) => t.id) })
  else void update()
}
function send() {
  if (
    busy.value ||
    !chosen.value.length ||
    invalid.value ||
    !batch.value ||
    !selected.value?.online ||
    state.aid !== aid ||
    !canWrite.value
  )
    return
  void update('/send', {
    batch: batch.value.batch,
    confirmed: true,
    items: chosen.value.map((t) => ({
      id: t.id,
      answer: needsAnswer(t) ? answers[t.id].trim() : '',
    })),
  })
}
function stop() {
  if (batch.value) void update('/stop', { batch: batch.value.batch })
}
defineExpose({ open })
</script>
<template>
  <el-dialog
    append-to-body
    :model-value="visible"
    title="批量提交入群申请"
    width="540px"
    class="join-dispatch"
    :close-on-click-modal="false"
    destroy-on-close
    @close="dismiss"
  >
    <div class="dispatch stack">
      <div class="batch-status">
        <span class="group-icon">
          <LoaderCircle v-if="live" class="turn" :size="21" />
          <UsersRound v-else :size="21" />
        </span>
        <div class="flex">
          <h3>{{ headline }}</h3>
          <small>{{ localSdk ? 'Icalingua++' : '个人 QQ' }} {{ batch?.qq || selected?.qq }}</small>
        </div>
        <b v-if="batch" aria-live="polite">
          {{
            live
              ? completed + ' / ' + entries.length
              : phase === 'ready'
                ? '已选 ' + chosen.length + ' / ' + ready.length
                : '已受理 ' + submitted + ' 个'
          }}
        </b>
      </div>
      <el-progress
        v-if="live"
        :percentage="Math.round((completed * 100) / (entries.length || 1))"
        :show-text="false"
        :stroke-width="6"
        color="var(--primary)"
      />
      <p class="note amber" role="alert" v-if="error || batch?.error">{{ error || batch?.error }}</p>
      <button
        type="button"
        class="next-answer"
        v-if="phase === 'ready' && pendingAnswers.length"
        @click="nextAnswer"
      >
        <span>还有 {{ pendingAnswers.length }} 个入群答案待填或修改</span>
        <b>去填写</b>
      </button>
      <p v-if="queued?.resume" class="caption" role="status">
        已达每分钟限额，将在
        {{ new Date(queued.resume * 1000).toLocaleTimeString('zh-CN', { hour12: false }) }} 继续提交。
      </p>
      <div v-if="entries.length" class="targets">
        <section class="target" v-for="t in entries" :key="t.id">
          <div class="target-title">
            <el-checkbox
              v-if="phase === 'ready' && t.state === 'ready'"
              :model-value="!disabled.includes(t.id)"
              :disabled="busy"
              :aria-label="'选择群 ' + t.group"
              @change="toggle(t)"
            />
            <CheckCircle2
              v-else-if="['confirmed', 'submitted', 'ready'].includes(t.state)"
              :size="17"
              class="good"
            />
            <LoaderCircle
              v-else-if="['checking', 'sending'].includes(t.state)"
              class="turn"
              :size="17"
            />
            <CircleAlert
              v-else
              :size="17"
              :class="['uncertain', 'failed'].includes(t.state) ? 'warn' : 'muted'"
            />
            <div class="flex">
              <b class="break">{{ t.name || '群 ' + t.group }}</b>
              <small v-if="t.name">{{ t.group }}</small>
            </div>
            <span :class="['confirmed', 'submitted'].includes(t.state) ? 'good' : 'muted'">
              {{ t.state === 'ready' ? modes[t.option || 0] : labels[t.state] }}
            </span>
          </div>
          <div
            v-if="phase === 'ready' && t.state === 'ready' && !disabled.includes(t.id)"
            class="details"
          >
            <template v-if="needsAnswer(t)">
              <label class="break" :for="'answer-' + t.id">
                {{ t.question || '该群要求填写入群答案' }}
              </label>
              <el-input
                v-model="answers[t.id]"
                :id="'answer-' + t.id"
                placeholder="填写这一群的答案"
                :aria-label="'群 ' + t.group + ' 的入群答案'"
                maxlength="100"
                :disabled="busy"
              />
              <small v-if="answers[t.id] && tooLong(answers[t.id])" class="warn">
                答案超过 255 个 UTF-8 字节
              </small>
            </template>
            <p v-else class="break">
              {{ t.body || (t.option === 1 ? '允许直接加入' : '未填写验证消息') }}
            </p>
            <small v-if="!needsAnswer(t) && tooLong(t.body)" class="warn">
              原验证消息过长，请取消勾选后单独修改。
            </small>
          </div>
          <p class="details break" v-else-if="t.reason">{{ t.reason }}</p>
        </section>
      </div>
      <p v-if="phase === 'ready' && localSdk" class="caption">
        此连接无法预读入群问题。请核对群号和验证消息，QQ 拒绝时会停止。
      </p>
      <p v-if="phase === 'ready' && ready.length" class="caption">
        仅提交勾选的群，每分钟最多 {{ selected?.policy?.per_minute }} 条，每日最多
        {{ selected?.policy?.per_day }} 条。超出分钟额度会排队。拒绝、日限额或回执不明会停止后续申请。
      </p>
      <p v-else-if="live" class="caption">
        {{
          batch?.stopped
            ? '当前操作结束后停止。'
            : phase === 'sending'
              ? '财宝正在后台提交，可以关闭弹窗。请保持财宝和 QQ 在线。'
              : '正在检查名单，尚未提交任何申请。'
        }}
      </p>
      <p v-else-if="batch" class="caption">
        收到本人入群通知或同步群列表后，财宝才会标记为已入群。未提交的群号保留在申请中心。
      </p>
    </div>
    <template #footer>
      <div class="actions end">
        <el-button v-if="error" @click="update()" :loading="busy">查看后台状态</el-button>
        <el-button v-if="live" @click="stop" :disabled="busy || batch?.stopped">停止后续</el-button>
        <el-button @click="dismiss">
          {{ live ? '后台继续' : phase === 'ready' && ready.length ? '暂不提交' : '完成' }}
        </el-button>
        <el-button
          v-if="phase === 'ready' && ready.length"
          :icon="Send"
          type="primary"
          @click="send"
          :disabled="busy || !chosen.length || invalid || !selected?.online"
        >
          确认提交（{{ chosen.length }}）
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>
<style scoped>
.batch-status,
.target-title {
  display: flex;
  align-items: center;
  gap: 12px;
}
.batch-status h3 {
  font-size: 16px;
  color: var(--ink);
}
.batch-status b {
  color: var(--primary);
  font-size: 13px;
}
.group-icon {
  display: grid;
  place-items: center;
  background: var(--soft);
  color: var(--primary);
  height: 40px;
  width: 40px;
  border-radius: 12px;
}
.dispatch small {
  display: block;
  color: var(--muted);
  line-height: 1.55;
  margin-top: 3px;
}
.targets {
  max-height: min(46vh, 385px);
  overflow: auto;
  border: 1px solid var(--stroke);
  border-radius: 14px;
  overscroll-behavior: contain;
}
.target {
  padding: 13px 15px;
}
.target + .target {
  border-top: 1px solid var(--line);
}
.target-title b {
  color: var(--ink);
  font-size: 14px;
}
.target-title > span {
  font-size: 12px;
  max-width: 38%;
  text-align: right;
}
.target-title .el-checkbox {
  min-width: 38px;
  height: 40px;
  margin: 0 -10px;
  justify-content: center;
}
.next-answer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font: inherit;
  font-size: 13px;
  padding: 10px 12px;
  background: var(--soft);
  color: var(--primary);
  border-radius: 10px;
  border: none;
  width: 100%;
  min-height: 40px;
  cursor: pointer;
}
.target-title .el-checkbox :deep(.el-checkbox__inner::after) {
  top: 2px;
  left: 5px;
}
.details {
  color: var(--muted);
  margin: 7px 0 0 29px;
  line-height: 1.65;
  font-size: 13px;
}
.details label {
  display: block;
  color: var(--body);
  margin-bottom: 5px;
}
.caption {
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
}
.turn {
  color: var(--primary);
  animation: rotate 1s linear infinite;
}
@keyframes rotate {
  to {
    transform: rotate(360deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .turn {
    animation: none;
  }
}
@media (max-width: 430px) {
  .group-icon {
    display: none;
  }
  .target {
    padding: 11px;
  }
  .targets {
    max-height: 41dvh;
  }
  .batch-status h3 {
    font-size: 15px;
  }
  .target-title {
    gap: 8px;
  }
  .details {
    margin-left: 24px;
  }
  .actions {
    flex-wrap: wrap;
  }
}
</style>
