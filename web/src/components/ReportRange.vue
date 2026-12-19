<script setup lang="ts">
import { computed, ref } from 'vue'
import { CalendarDays, ChevronDown } from 'lucide-vue-next'
import { dayString, periodLength } from '../reports'
const days = defineModel<number>('days', { required: true })
const end = defineModel<string>('end', { required: true })
const props = defineProps<{ now: number }>()
const chooser = ref(false)
const first = ref(''),
  last = ref('')
const today = computed(() => dayString(props.now))
const start = computed(() =>
  new Date(Date.parse(end.value || today.value) - (days.value - 1) * 86400000)
    .toISOString()
    .slice(0, 10),
)
const duration = computed(() => periodLength(first.value, last.value))
const problem = computed(() => {
  if (!last.value || !first.value) return '请选择开始和结束日期'
  if (
    first.value < '1971-01-01' ||
    last.value > today.value ||
    first.value.length !== 10 ||
    last.value.length !== 10
  )
    return '请选择 1971 年至今天的日期'
  if (!Number.isFinite(duration.value) || duration.value < 1) return '结束日期不能早于开始日期'
  return duration.value > 90 ? '一次最多查看 90 天' : ''
})
function preset(n: number) {
  if (n) {
    days.value = n
    end.value = ''
  } else {
    first.value = start.value
    last.value = end.value || today.value
    chooser.value = true
  }
}
function apply() {
  if (problem.value) return
  end.value = last.value
  days.value = duration.value
  chooser.value = false
}
</script>
<template>
  <el-dropdown trigger="click" @command="preset">
    <el-button aria-label="统计日期范围" :icon="CalendarDays" class="pick-period">
      {{ end ? start.slice(5) + ' 至 ' + end.slice(5) : '近 ' + days + ' 天' }}
      <ChevronDown :size="14" />
    </el-button>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item v-for="n in [7, 14, 30, 90]" :key="n" :command="n">
          近 {{ n }} 天
        </el-dropdown-item>
        <el-dropdown-item divided :command="0">自选日期</el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
  <el-dialog v-model="chooser" title="自选统计日期" width="428px" append-to-body>
    <form id="period" class="choose-days" @submit.prevent="apply">
      <label>
        开始日期
        <input type="date" v-model="first" required min="1971-01-01" :max="today" />
      </label>
      <label>
        结束日期
        <input type="date" v-model="last" required min="1971-01-01" :max="today" />
      </label>
    </form>
    <p class="hint" :class="{ bad: problem }" role="status">
      {{ problem || '共 ' + duration + ' 天，含首尾两天。按北京时间统计。' }}
    </p>
    <template #footer>
      <el-button @click="chooser = false">取消</el-button>
      <el-button type="primary" :disabled="!!problem" native-type="submit" form="period">
        应用日期
      </el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.choose-days {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}
.choose-days label {
  display: grid;
  gap: 7px;
  font-size: 13px;
  color: var(--body);
}
.choose-days input {
  width: 100%;
  min-width: 0;
  height: 42px;
  background: var(--card);
  border: 1px solid var(--stroke);
  border-radius: var(--control-radius);
  font-family: inherit;
  font-size: 14px;
  color: var(--ink);
  padding-inline: 10px;
}
.choose-days input:focus {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}
@media (max-width: 450px) {
  .choose-days {
    grid-template-columns: 1fr;
  }
  .choose-days input {
    font-size: 16px;
  }
}
</style>
