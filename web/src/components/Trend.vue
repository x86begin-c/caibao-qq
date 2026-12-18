<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import { ChartNoAxesCombined } from 'lucide-vue-next'
import { type Row } from '../state'
const props = defineProps<{ series: Row[]; lines: string[]; names: string[] }>()
const id = useId()
const hover = ref(-1)
const hidden = ref<number[]>([])
const colors = ['var(--primary)', 'var(--chart-second)', 'var(--chart-gold)']
const points = computed(() => props.lines.map((key) => props.series.map((row) => row[key] || 0)))
const visible = computed(() => props.lines.map((_, i) => i).filter((i) => !hidden.value.includes(i)))
const max = computed(() => Math.max(0, ...visible.value.flatMap((i) => points.value[i])))
const scale = computed(() => {
  const rough = Math.max(1, max.value / 4)
  const factor = 10 ** Math.floor(Math.log10(rough))
  return Math.ceil(rough / factor) * factor * 4
})
const last = computed(() => props.series.length - 1)
const x = (i: number) => (last.value > 0 ? (i * 100) / last.value : 50)
const y = (v: number) => 100 - (100 * v) / scale.value
// Cubic segments have horizontal tangents at observations and never overshoot either endpoint.
function path(arr: number[]) {
  return arr
    .map((v, i) => {
      const end = x(i) * 6 + ' ' + y(v) * 2
      if (!i) return 'M' + end
      const mid = (x(i - 1) + x(i)) * 3
      return 'C' + mid + ' ' + y(arr[i - 1]) * 2 + ' ' + mid + ' ' + y(v) * 2 + ' ' + end
    })
    .join(' ')
}
const labels = computed(() =>
  Array.from({ length: Math.min(props.series.length, 7) }, (_, i) =>
    Math.round((i * last.value) / Math.max(1, Math.min(last.value, 6))),
  ),
)
const position = computed(() => (hover.value < 0 ? last.value : hover.value))
const summary = computed(() =>
  [
    props.series[position.value]?.date,
    ...visible.value.map((i) => props.names[i] + points.value[i][position.value]),
  ].join('，'),
)
function move(e: PointerEvent) {
  const b = (e.currentTarget as HTMLElement).getBoundingClientRect()
  hover.value = Math.min(
    last.value,
    Math.max(0, Math.round(((e.clientX - b.left) / b.width) * last.value)),
  )
}
function key(e: KeyboardEvent) {
  const next: Record<string, number> = {
    ArrowLeft: position.value - 1,
    ArrowDown: position.value - 1,
    ArrowRight: position.value + 1,
    ArrowUp: position.value + 1,
    Home: 0,
    End: last.value,
  }
  if (e.key === 'Escape') hover.value = -1
  if (Object.hasOwn(next, e.key)) {
    e.preventDefault()
    hover.value = Math.min(last.value, Math.max(0, next[e.key]))
  }
}
function toggle(i: number) {
  if (hidden.value.includes(i)) hidden.value = hidden.value.filter((k) => k !== i)
  else if (visible.value.length === 1) hidden.value = []
  else hidden.value.push(i)
}
watch(
  () => props.lines,
  () => {
    hidden.value = []
    hover.value = -1
  },
)
watch(last, () => (hover.value = -1))
const ticks = [0, 1, 2, 3, 4]
function axis(v: number) {
  return v >= 10000
    ? (v / 10000).toLocaleString('zh-CN', { maximumFractionDigits: 2 }) + '万'
    : v.toLocaleString()
}
</script>
<template>
  <div class="graph">
    <div class="row legend" role="group" aria-label="显示趋势线">
      <button
        v-for="(name, i) in names"
        :key="name"
        :aria-pressed="visible.includes(i)"
        :title="
          visible.includes(i) ? (visible.length === 1 ? '显示全部趋势线' : '隐藏' + name) : '显示' + name
        "
        @click="toggle(i)"
      >
        <i :style="{ background: colors[i] }" />
        {{ name }}
      </button>
    </div>
    <div
      class="plot"
      role="slider"
      aria-label="按日查看趋势"
      tabindex="0"
      :aria-valuemin="0"
      :aria-valuemax="last"
      :aria-valuenow="position"
      :aria-valuetext="summary"
      @keydown="key"
      @focus="hover = position"
      @blur="hover = -1"
      @pointermove="move"
      @pointerdown="move"
      @pointercancel="hover = -1"
      @pointerleave="$event.pointerType === 'mouse' && (hover = -1)"
    >
      <div v-for="tick in ticks" :key="tick" class="gridline" :style="{ bottom: tick * 25 + '%' }">
        <small>{{ axis((tick * scale) / 4) }}</small>
      </div>
      <div class="x-labels">
        <span v-for="i in labels" :key="i" :style="{ left: x(i) + '%' }">{{ series[i]?.date }}</span>
      </div>
      <svg v-if="max" preserveAspectRatio="none" viewBox="0 0 600 200" aria-hidden="true">
        <defs>
          <linearGradient v-for="i in visible" :key="i" :id="id + '-area-' + i" x2="0" y2="1">
            <stop :stop-color="colors[i]" stop-opacity=".21" />
            <stop offset="1" :stop-color="colors[i]" stop-opacity=".008" />
          </linearGradient>
        </defs>
        <g v-for="i in visible" :key="i">
          <path :d="path(points[i]) + ' L600 200 H0 Z'" :fill="'url(#' + id + '-area-' + i + ')'" />
          <path
            :d="path(points[i])"
            fill="none"
            :stroke="colors[i]"
            stroke-linejoin="round"
            stroke-linecap="round"
            stroke-width="2.4"
            vector-effect="non-scaling-stroke"
          />
        </g>
      </svg>
      <div v-if="!max && hover < 0" class="no-series">
        <div class="art"><ChartNoAxesCombined :size="25" /></div>
        <span>{{ hidden.length ? '所选指标暂无数据' : '这段时间还没有记录' }}</span>
      </div>
      <div v-if="hover >= 0 && series[hover]" class="cross" :style="{ left: x(hover) + '%' }">
        <span
          v-for="i in visible"
          :key="i"
          :style="{ top: y(points[i][hover]) + '%', background: colors[i] }"
        />
        <div class="tip" :class="{ left: x(hover) > 50 }">
          <b>{{ series[hover].date }}</b>
          <div v-for="i in visible" :key="i" class="between">
            <span>
              <i :style="{ background: colors[i] }" />
              {{ names[i] }}
            </span>
            <b>{{ points[i][hover].toLocaleString() }}</b>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
<style scoped>
.graph {
  --chart-gold: #f29243;
  padding: 0 27px 44px;
}
.dark .graph {
  --chart-gold: #ffb573;
}
.legend {
  font-size: 12px;
  color: var(--body);
  margin: 0 0 15px;
  gap: 22px;
}
.legend button {
  height: 34px;
  display: flex;
  align-items: center;
  gap: 7px;
  transition: opacity 0.2s;
}
.legend button[aria-pressed='false'] {
  opacity: 0.55;
}
.legend button[aria-pressed='false'] i {
  filter: grayscale(1);
}
.legend button:hover {
  color: var(--primary);
}
.graph i {
  display: inline-block;
  width: 9px;
  height: 9px;
  border-radius: 50%;
}
.plot {
  position: relative;
  height: 195px;
  margin: 0 8px 0 37px;
  cursor: crosshair;
  touch-action: pan-y;
  outline-offset: 7px;
}
.plot:focus-visible {
  outline: 2px solid var(--primary);
}
.gridline {
  position: absolute;
  inset-inline: 0;
  border-top: 1px dashed var(--line);
}
.gridline:first-child {
  border-top-style: solid;
}
.gridline small {
  position: absolute;
  transform: translateY(-52%);
  right: calc(100% + 12px);
  font-size: 11px;
  color: var(--muted);
  white-space: nowrap;
}
.plot svg {
  width: 100%;
  height: 100%;
  position: absolute;
  overflow: visible;
}
.x-labels {
  position: absolute;
  top: 100%;
  left: 0;
  width: 100%;
  font-size: 11px;
  color: var(--muted);
}
.x-labels span {
  position: absolute;
  white-space: nowrap;
  top: 12px;
  transform: translateX(-50%);
}
.no-series {
  position: absolute;
  top: 48%;
  left: 50%;
  transform: translate(-50%, -50%);
  font-size: 13px;
  display: grid;
  justify-items: center;
  gap: 10px;
  background: radial-gradient(ellipse, var(--card) 41%, transparent 72%);
  padding: 12px 25px;
  color: var(--muted);
  white-space: nowrap;
}
.art {
  width: 45px;
  height: 43px;
  border-radius: 14px;
  background: linear-gradient(140deg, var(--pale), var(--soft));
  border: 1px solid var(--soft);
  display: grid;
  place-items: center;
  color: var(--primary);
  transform: rotate(-6deg);
}
.art svg {
  position: static;
  width: 24px;
  height: 24px;
  transform: rotate(6deg);
}
.cross {
  position: absolute;
  height: 100%;
  width: 1px;
  border-left: 1px dashed var(--muted);
  pointer-events: none;
}
.cross > span {
  position: absolute;
  transform: translate(-56%, -50%);
  width: 11px;
  height: 11px;
  border: 2px solid var(--card);
  border-radius: 50%;
}
.tip {
  position: absolute;
  top: 8px;
  left: 10px;
  min-width: 146px;
  background: var(--glass);
  border: 1px solid var(--line);
  padding: 10px 14px;
  box-shadow: var(--floating);
  border-radius: 13px;
  font-size: 12px;
  line-height: 2.1;
  font-variant-numeric: tabular-nums;
}
.tip i {
  margin-right: 6px;
}
.tip .between span {
  white-space: nowrap;
}
.tip.left {
  left: auto;
  right: 10px;
}
@media (max-width: 580px) {
  .graph {
    padding: 0 20px 40px;
  }
  .plot {
    height: 165px;
    margin-left: 29px;
  }
  .x-labels span:nth-child(even) {
    display: none;
  }
  .legend {
    gap: 14px;
    margin-bottom: 13px;
  }
  .legend button {
    gap: 5px;
  }
  .tip {
    min-width: 108px;
    font-size: 11px;
    padding: 6px 9px;
  }
  .gridline small {
    right: calc(100% + 8px);
    font-size: 10px;
  }
}
</style>
