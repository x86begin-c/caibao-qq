<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { CalendarClock } from 'lucide-vue-next'
import { api, fmt, modes, type Row } from '../state'
const s = defineModel<Row>({ required: true })
const next = ref<number[]>([])
const loading = ref(false)
let revision = 0
const at = computed({
  get: () => (s.value.at ? new Date(s.value.at * 1000) : null),
  set: (v: Date | null) => (s.value.at = v ? Math.floor(v.getTime() / 1000) : null),
})
async function preview() {
  const request = ++revision
  loading.value = true
  try {
    const response = await api('/schedule/preview', 'POST', s.value)
    if (request === revision) next.value = response.occurrences
  } finally {
    if (request === revision) loading.value = false
  }
}
watch(
  s,
  () => {
    revision++
    next.value = []
    loading.value = false
  },
  { deep: true },
)
</script>
<template>
  <div class="timing">
    <el-form-item label="执行频率">
      <el-select v-model="s.mode">
        <el-option v-for="(v, k) in modes" :key="k" :label="v" :value="k" />
      </el-select>
    </el-form-item>
    <el-form-item v-if="s.mode === 'once'" label="执行时间（本地时间）">
      <el-date-picker v-model="at" type="datetime" placeholder="选择日期时间" />
    </el-form-item>
    <el-form-item v-if="s.mode === 'weekly'" label="每周">
      <el-select v-model="s.weekday">
        <el-option v-for="(d, i) in '一二三四五六日'" :key="i" :value="i" :label="'周' + d" />
      </el-select>
    </el-form-item>
    <el-form-item v-if="s.mode === 'monthly'" label="每月几日">
      <el-input-number v-model="s.day" :min="1" :max="31" />
      <div class="hint">遇到当月不存在的日期会跳过。</div>
    </el-form-item>
    <el-form-item v-if="['weekly', 'daily', 'monthly'].includes(s.mode)" label="执行时间（北京时间）">
      <el-time-picker v-model="s.time" value-format="HH:mm" format="HH:mm" :clearable="false" />
    </el-form-item>
    <el-form-item v-if="s.mode === 'cron'" label="Cron 表达式">
      <el-input v-model="s.cron" placeholder="0 9 * * mon-fri" />
      <p class="hint">五段式，分、时、日、月、周。北京时间，周一为 0。</p>
    </el-form-item>
    <div class="inline" v-if="s.mode !== 'now'">
      <el-button link type="primary" :icon="CalendarClock" :loading="loading" @click="preview">
        {{ s.mode === 'once' ? '预览下次执行' : '预览未来 5 次执行' }}
      </el-button>
      <small v-if="next.length" class="muted">北京时间</small>
    </div>
    <div v-if="next.length" class="occurrences" aria-live="polite">
      <span v-for="(ts, i) in next" :key="ts">
        <i>{{ i + 1 }}</i>
        {{ fmt(ts) }}
      </span>
    </div>
  </div>
</template>
<style scoped>
.occurrences {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(182px, 100%), 1fr));
  gap: 10px;
  margin-top: 10px;
  padding: 13px;
  background: var(--pale);
  border: 1px solid var(--line);
  border-radius: 12px;
}
.occurrences span {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--body);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.occurrences i {
  font-style: normal;
  color: var(--primary);
  background: var(--soft);
  border-radius: 6px;
  display: grid;
  place-items: center;
  width: 21px;
  height: 21px;
  font-size: 11px;
  font-weight: 630;
}
</style>
