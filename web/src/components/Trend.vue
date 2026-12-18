<script setup lang="ts">
import { computed, ref } from 'vue'
import { type Row } from '../state'
const props = defineProps<{ series: Row[]; lines: string[]; names: string[] }>()
const hover = ref(-1)
const colors = ['var(--primary)', 'var(--blue)', 'var(--violet)']
const points = computed(() => props.lines.map((key) => props.series.map((row) => row[key] || 0)))
const max = computed(() => Math.max(...points.value.flat(), 0))
const scale = computed(() => Math.max(4, Math.ceil(max.value / 4) * 4))
const x = (i: number) => (i * 100) / (props.series.length - 1)
const y = (v: number) => 100 - (100 * v) / scale.value
const path = (arr: number[]) => arr.map((v, i) => (i ? 'L' : 'M') + x(i) * 6 + ' ' + y(v) * 2).join(' ')
const labels = computed(() =>
  Array.from({ length: 7 }, (_, i) => Math.round((i * (props.series.length - 1)) / 6)),
)
function move(e: MouseEvent) {
  const b = (e.currentTarget as HTMLElement).getBoundingClientRect()
  hover.value = Math.min(
    props.series.length - 1,
    Math.max(0, Math.round(((e.clientX - b.left) / b.width) * (props.series.length - 1))),
  )
}
</script>
<template>
  <div class="graph">
    <div class="row legend">
      <span v-for="(n, i) in names" :key="n">
        <i :style="{ background: colors[i] }" />
        {{ n }}
      </span>
    </div>
    <div class="plot" @mousemove="move" @mouseleave="hover = -1">
      <div
        v-for="tick in [0, 1, 2, 3, 4]"
        :key="tick"
        class="gridline"
        :style="{ bottom: tick * 25 + '%' }"
      >
        <small>{{ (tick * scale) / 4 }}</small>
      </div>
      <div class="x-labels">
        <span v-for="i in labels" :key="i">{{ series[i]?.date }}</span>
      </div>
      <svg preserveAspectRatio="none" viewBox="0 0 600 200">
        <defs>
          <linearGradient id="trend-a" x2="0" y2="1">
            <stop stop-color="var(--primary)" stop-opacity=".16" />
            <stop offset="1" stop-color="var(--primary)" stop-opacity=".01" />
          </linearGradient>
        </defs>
        <path :d="path(points[0]) + ' L600 200 L0 200 Z'" fill="url(#trend-a)" />
        <path
          v-for="(line, idx) in points"
          :key="idx"
          :d="path(line)"
          fill="none"
          :stroke="colors[idx]"
          stroke-linejoin="round"
          stroke-linecap="round"
          stroke-width="2.3"
          vector-effect="non-scaling-stroke"
        />
      </svg>
      <div v-if="!max && hover < 0" class="no-series">该时段暂无数据</div>
      <div v-if="hover >= 0 && series[hover]" class="cross" :style="{ left: x(hover) + '%' }">
        <span
          v-for="(line, i) in points"
          :key="i"
          :style="{ top: y(line[hover]) + '%', background: colors[i] }"
        />
        <div class="tip" :class="{ left: x(hover) > 52 }">
          <b>{{ series[hover].date }}</b>
          <div v-for="(n, i) in names" :key="n" class="between">
            <span>
              <i :style="{ background: colors[i] }" />
              {{ n }}
            </span>
            <b>{{ points[i][hover] }}</b>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
<style scoped>
.graph {
  padding: 0 25px 42px;
}
.legend {
  font-size: 12px;
  color: var(--body);
  margin-bottom: 25px;
  gap: 19px;
}
.graph i {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 3px;
  margin-right: 6px;
}
.plot {
  position: relative;
  height: 200px;
  margin: 0 9px 0 35px;
  cursor: crosshair;
}
.gridline {
  position: absolute;
  left: 0;
  right: 0;
  border-top: 1px dashed var(--line);
}
.gridline small {
  position: absolute;
  transform: translateY(-52%);
  right: calc(100% + 12px);
  font-size: 11px;
  color: var(--muted);
}
.plot svg {
  width: 100%;
  height: 100%;
  position: absolute;
  overflow: visible;
}
.x-labels {
  position: absolute;
  bottom: -26px;
  left: -13px;
  right: -13px;
  font-size: 11px;
  color: var(--muted);
  display: flex;
  justify-content: space-between;
}
.no-series {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  font-size: 13px;
  background: var(--card);
  padding: 4px 9px;
  color: var(--muted);
  white-space: nowrap;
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
  transform: translate(-50%, -50%);
  width: 11px;
  height: 11px;
  border: 2px solid var(--card);
  border-radius: 50%;
}
.tip {
  position: absolute;
  top: 10px;
  left: 10px;
  width: 145px;
  background: var(--card);
  border: 1px solid var(--line);
  padding: 11px 13px;
  box-shadow: 0 4px 20px #12233d14;
  border-radius: 9px;
  font-size: 12px;
  line-height: 2.1;
}
.tip.left {
  left: auto;
  right: 10px;
}
@media (max-width: 580px) {
  .graph {
    padding: 0 18px 42px;
  }
  .plot {
    height: 165px;
    margin-left: 22px;
  }
  .x-labels span:nth-child(even) {
    display: none;
  }
  .legend {
    gap: 10px;
  }
  .tip {
    width: 115px;
    padding: 6px;
  }
}
</style>
