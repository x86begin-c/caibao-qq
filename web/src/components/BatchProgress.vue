<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { Check, Minus, AlertCircle, LoaderCircle } from 'lucide-vue-next'
import { state, UnconfirmedOperation, type Row } from '../state'
type Result = {
  state: 'success' | 'failed' | 'unknown' | 'skipped' | 'pending' | 'running'
  label: string
  detail: string
}
const visible = ref(false),
  working = ref(false),
  title = ref(''),
  entries = ref<Result[]>([])
let stop = false
const stopped = ref(false)
const strict = ref(false)
const done = computed(
  () => entries.value.filter((v) => !['pending', 'running'].includes(v.state)).length,
)
const waiting = computed(() => entries.value.some((v) => v.state === 'pending'))
const skipped = computed(() => entries.value.filter((v) => v.state === 'skipped').length)
const uncertain = computed(() => entries.value.some((v) => v.state === 'unknown'))
const successes = computed(() => entries.value.filter((v) => v.state === 'success').length)
async function run(
  action: string,
  rows: Row[],
  label: (x: Row) => string,
  fn: (x: Row) => Promise<string>,
  stopOnFailure = false,
) {
  if (working.value) return
  const aid = state.aid
  const user = state.user?.id
  strict.value = stopOnFailure
  title.value = action
  visible.value = true
  const records = rows.map((x) => ({ ...x }))
  entries.value = records.map((v) => ({ label: label(v), state: 'pending', detail: '等待处理' }))
  stop = false
  stopped.value = false
  working.value = true
  try {
    for (const [index, x] of records.entries()) {
      const item = entries.value[index]
      if (stop || aid !== state.aid || user !== state.user?.id || state.offline) {
        stopped.value = true
        item.state = 'skipped'
        item.detail = '已停止，未提交'
        continue
      }
      item.state = 'running'
      item.detail = '处理中'
      try {
        item.detail = await fn(x)
        item.state = 'success'
      } catch (e: any) {
        if (stopOnFailure) {
          stop = true
          stopped.value = true
        }
        item.state = 'failed'
        item.detail = e?.message || '操作失败'
        if (
          e instanceof UnconfirmedOperation ||
          /未收到|中断|待核实|未知|超时|离线|未在线|请先在 QQ 核实/.test(item.detail)
        ) {
          item.state = 'unknown'
          stop = true
          stopped.value = true
        }
      }
    }
  } finally {
    working.value = false
  }
}
function cancel() {
  if (!waiting.value) return
  stop = true
  stopped.value = true
}
onBeforeUnmount(() => {
  stop = true
})
defineExpose({ run })
</script>
<template>
  <el-dialog
    v-model="visible"
    append-to-body
    width="490px"
    :title="title"
    :close-on-click-modal="false"
    :close-on-press-escape="!working"
    :show-close="!working"
    class="progress-dialog"
  >
    <div class="stack">
      <div class="between">
        <b>
          {{ working ? '正在处理' : stopped ? '已停止' : '处理完成' }} · {{ done }} /
          {{ entries.length }}
        </b>
        <span class="good">{{ strict ? '已受理' : '成功' }} {{ successes }} 条</span>
      </div>
      <el-progress
        :percentage="Math.round((100 * done) / (entries.length || 1))"
        :show-text="false"
        :stroke-width="6"
        color="var(--accent)"
      />
      <div class="progress-entries">
        <div class="entry" v-for="(e, i) in entries" :key="i">
          <Check v-if="e.state === 'success'" :size="18" class="good" />
          <AlertCircle v-else-if="['failed', 'unknown'].includes(e.state)" :size="17" class="warn" />
          <LoaderCircle v-else-if="e.state === 'running'" :size="16" class="active" />
          <Minus v-else :size="16" class="muted" />
          <div class="flex">
            <b class="clamp">{{ e.label }}</b>
            <p class="break">{{ e.detail }}</p>
          </div>
        </div>
      </div>
      <p v-if="strict" class="muted">以 QQ 通知或同步名单核实最终结果。尚未提交的申请保留在申请中心。</p>
      <div v-if="stopped" class="note amber">
        <template v-if="working">正在等待当前项的回执，后续项目不再提交。</template>
        <template v-else>
          已跳过 {{ skipped }} 条。
          <span v-if="uncertain">有操作未收到确定回执，请先核实结果。</span>
        </template>
      </div>
    </div>
    <template #footer>
      <el-button v-if="working" :disabled="stopped || !waiting" @click="cancel">
        {{ waiting ? '停止后续处理' : '等待回执' }}
      </el-button>
      <el-button v-else type="primary" @click="visible = false">完成</el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.progress-entries {
  max-height: 40vh;
  overflow: auto;
}
.entry {
  display: flex;
  gap: 12px;
  font-size: 13px;
  padding: 12px 4px;
}
.entry + .entry {
  border-top: 1px solid var(--line);
}
.entry p {
  font-size: 12px;
  margin-top: 2px;
}
.entry svg {
  flex: none;
  margin-top: 2px;
}
.active {
  color: var(--primary);
  animation: rotate 1s linear infinite;
}
@keyframes rotate {
  to {
    transform: rotate(1turn);
  }
}
</style>
