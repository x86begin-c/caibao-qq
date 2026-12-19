<script setup lang="ts">
import { computed, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { CalendarRange, ChevronLeft, ChevronRight, RefreshCw, Clock3, RotateCcw } from 'lucide-vue-next'
import { api, state, stamp, query, listen, type Row } from '../state'
import { dayString } from '../reports'

type Planned = { id: number; at: number; repeat: boolean }
type Day = { date: string; items: Planned[] }
const props = defineProps<{ kind: 'send' | 'flow'; rows: Row[] }>()
const picked = defineModel<Day>()
const emit = defineEmits<{ filter: [] }>()
const aid = state.aid
const failed = ref(false),
  busy = ref(false)
const week = ref(0),
  days = ref<Day[]>([]),
  today = ref('')
const title = computed(() => (props.kind === 'flow' ? '工作流' : '任务'))
const names = computed(() => new Map(props.rows.map((j) => [j.id, j.name])))
const next = computed(() => days.value.find((day) => day.items.length))
let seq = 0,
  timer = 0,
  again = false
async function reload() {
  const call = ++seq
  busy.value = true
  try {
    const data = await api<{ ts: number; days: Day[] }>(
      '/schedule/week' + query({ week: week.value, aid, kind: props.kind }),
      'GET',
      undefined,
      true,
    )
    if (call !== seq || state.aid !== aid) return
    failed.value = false
    days.value = data.days
    today.value = dayString(data.ts)
    if (picked.value) picked.value = days.value.find((d) => d.date === picked.value?.date)
  } catch {
    if (call === seq) failed.value = true
  } finally {
    if (call === seq) {
      busy.value = false
      if (again) {
        again = false
        void reload()
      }
    }
  }
}
function refresh() {
  if (busy.value) again = true
  else void reload()
}
function select(day: Day) {
  if (picked.value?.date === day.date) picked.value = undefined
  else {
    picked.value = day
    emit('filter')
  }
}
function dow(date: string) {
  return '周' + '日一二三四五六'[new Date(date).getUTCDay()]
}
function focus() {
  if (!document.hidden) refresh()
}
listen(['jobs'], refresh)
watch(week, () => {
  picked.value = undefined
  days.value = []
  void reload()
})
onMounted(() => {
  timer = window.setInterval(focus, 60000)
  document.addEventListener('visibilitychange', focus)
})
onBeforeUnmount(() => {
  seq++
  clearInterval(timer)
  document.removeEventListener('visibilitychange', focus)
})
</script>
<template>
  <section class="panel schedule-week" aria-label="执行日历" :aria-busy="busy">
    <div class="cal-head between">
      <div class="row">
        <h3>
          <CalendarRange :size="18" />
          执行日历
        </h3>
        <small v-if="days.length">{{ days[0].date.slice(0, 7).replace('-', ' 年 ') }} 月</small>
      </div>
      <div class="row range">
        <button @click="week = 0" :disabled="week === 0" class="reset">
          <RotateCcw :size="13" />
          回到今天
        </button>
        <button aria-label="前七天" :disabled="week === 0" @click="week--"><ChevronLeft /></button>
        <button aria-label="后七天" :disabled="week === 4" @click="week++"><ChevronRight /></button>
      </div>
    </div>
    <div v-if="failed" class="between note amber">
      排期暂时无法更新
      <button class="text-link" @click="reload">
        <RefreshCw :size="14" />
        重试
      </button>
    </div>
    <el-skeleton :rows="1" animated v-else-if="!days.length" />
    <template v-else>
      <div class="days">
        <button
          v-for="day in days"
          :key="day.date"
          class="day"
          :class="{ today: day.date === today, booked: day.items.length }"
          :aria-label="day.date + '，' + day.items.length + ' 个' + title"
          :aria-pressed="picked?.date === day.date"
          @click="select(day)"
        >
          <span>{{ day.date === today ? '今天' : dow(day.date) }}</span>
          <b>
            {{ day.date.slice(8) === '01' ? Number(day.date.slice(5, 7)) + '/1' : day.date.slice(8) }}
          </b>
          <small v-if="day.items.length">
            {{ day.items.length }}
            <em>项</em>
          </small>
          <small v-else>—</small>
        </button>
      </div>
      <div class="cal-bottom">
        <span class="row result" v-if="picked" aria-live="polite">
          <Clock3 :size="15" />
          {{ picked.date.slice(5) }} · {{ picked.items.length }} 个{{ title }}
          <button class="text-link" @click="picked = undefined">清除日期</button>
        </span>
        <span class="row result" v-else-if="next">
          <Clock3 :size="15" />
          最早执行
          <b>
            {{ next.date === today ? '今天' : next.date.slice(5) }}
            {{ stamp(next.items[0].at).slice(0, 5) }}
          </b>
          <span class="clamp">{{ names.get(next.items[0].id) || '#' + next.items[0].id }}</span>
        </span>
        <span class="row result" v-else>
          <Clock3 :size="15" />
          这七天暂无待执行的定时{{ title }}
        </span>
        <small>北京时间 · 同一{{ title }}每天计 1 项</small>
      </div>
    </template>
  </section>
</template>
<style scoped>
.schedule-week {
  padding: 17px 22px 15px;
  margin-bottom: var(--grid-gap);
}
.cal-head {
  margin-bottom: 14px;
}
.cal-head > .row {
  gap: 13px;
}
.cal-head .range {
  gap: 6px;
}
.cal-head h3 {
  display: flex;
  gap: 8px;
  align-items: center;
}
.cal-head h3 svg,
.result svg {
  color: var(--primary);
}
.cal-head small,
.cal-bottom small {
  color: var(--muted);
  font-size: 12px;
}
.range button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 31px;
  min-width: 31px;
  color: var(--body);
  border: 1px solid var(--line);
  border-radius: 8px;
}
.range .reset {
  padding: 0 10px;
  font-size: 12px;
  margin-right: 3px;
}
.range button:not(.reset) svg {
  width: 16px;
  height: 16px;
}
.range button:hover:not(:disabled) {
  background: var(--pale);
  color: var(--primary);
}
.range button:disabled {
  opacity: 0.5;
  cursor: default;
}
.days {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 9px;
}
.day {
  background: var(--fog);
  border-radius: 12px;
  padding: 12px 16px;
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 4px;
  color: var(--muted);
  align-items: center;
  justify-items: start;
  border: 1px solid transparent;
  transition:
    background-color 0.18s,
    border-color 0.18s;
}
.day span {
  grid-column: 1/-1;
  font-size: 13px;
}
.day b {
  font-size: 23px;
  line-height: 1.3;
  letter-spacing: -0.035em;
  color: var(--ink);
}
.day small {
  font-size: 12px;
  color: var(--faint);
  justify-self: end;
}
.day small em {
  font-style: normal;
}
.day.booked small {
  background: var(--card);
  padding: 2px 7px;
  color: var(--primary);
  font-weight: 600;
  border-radius: 7px;
}
.day.today {
  background: var(--soft);
  border-color: var(--el-color-primary-light-8);
}
.day.today span,
.day.today b {
  color: var(--primary);
}
.day:hover {
  border-color: var(--el-color-primary-light-7);
}
.day[aria-pressed='true'] {
  color: white;
  background: linear-gradient(125deg, color-mix(in srgb, var(--accent) 88%, white), var(--accent) 66%);
  box-shadow: 0 4px 11px var(--accent-shadow);
  border-color: var(--accent);
}
.day[aria-pressed='true'] span,
.day[aria-pressed='true'] b,
.day[aria-pressed='true'] small {
  color: inherit;
}
.day[aria-pressed='true'] small {
  background: #ffffff2b;
}
.cal-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 9px;
  margin-top: 13px;
  color: var(--body);
  font-size: 13px;
}
.result {
  gap: 7px;
  min-width: 0;
  white-space: nowrap;
}
.cal-bottom small,
.result svg,
.result b {
  flex: none;
}
.result b {
  color: var(--ink);
  font-weight: 560;
}
.result .text-link {
  margin-left: 6px;
  font-size: 12px;
}
@media (max-width: 1240px) {
  .day {
    padding: 11px 10px;
  }
  .day small em {
    display: none;
  }
}
@media (max-width: 1050px) {
  .day {
    padding-inline: 7px;
  }
  .day b {
    font-size: 20px;
  }
}
@media (max-width: 800px) {
  .day {
    display: flex;
    flex-direction: column;
    gap: 3px;
    padding: 9px 0;
  }
  .day small {
    height: 18px;
    line-height: 16px;
    max-width: 100%;
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
  }
  .days {
    gap: 4px;
  }
}
@media (max-width: 720px) {
  .schedule-week {
    padding: 12px;
  }
  .cal-head {
    margin-bottom: 10px;
  }
  .cal-head h3 {
    font-size: 15px;
    gap: 6px;
  }
  .cal-head small,
  .cal-bottom > small {
    display: none;
  }
  .cal-head .range {
    gap: 4px;
  }
  .range button {
    min-width: 34px;
    height: 34px;
  }
  .day {
    border-radius: 9px;
  }
  .day span {
    font-size: 12px;
  }
  .day b {
    font-size: 17px;
  }
  .day small {
    font-size: 11px;
  }
  .cal-bottom {
    margin-top: 9px;
    font-size: 12px;
  }
}
@media (max-width: 370px) {
  .range .reset {
    padding: 0 6px;
  }
  .range .reset svg {
    display: none;
  }
  .day b {
    font-size: 15px;
  }
}
</style>
