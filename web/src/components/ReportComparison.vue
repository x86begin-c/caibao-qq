<script setup lang="ts">
import { computed } from 'vue'
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-vue-next'
import { labels, periodText, total, type Report, type Field } from '../reports'
const props = defineProps<{ report: Report }>()
const names: Field[] = ['sent', 'in', 'ai', 'joined', 'new', 'won', 'success', 'failed']
const rows = computed(() =>
  names.map((key) => {
    const current = total(props.report.trend, key)
    const previous = total(props.report.previous, key)
    const diff = current - previous
    const delta = previous
      ? Math.abs((diff / previous) * 100).toLocaleString('zh-CN', { maximumFractionDigits: 1 }) + '%'
      : current
        ? '+' + current.toLocaleString()
        : '持平'
    return { key, label: labels[key], current, previous, diff, delta }
  }),
)
</script>
<template>
  <div class="comparisons">
    <div class="dates row">
      <b>本期 {{ periodText(report.trend) }}</b>
      <span>上期 {{ periodText(report.previous) }}</span>
      <span>北京时间 · 含首尾日期</span>
    </div>
    <div class="comparison-grid">
      <section v-for="r in rows" :key="r.key" class="panel indicator">
        <span>{{ r.label }}</span>
        <strong class="number">{{ r.current.toLocaleString() }}</strong>
        <div class="compare-line">
          <small>上期 {{ r.previous.toLocaleString() }}</small>
          <span
            class="delta"
            :class="{ rise: r.diff > 0, fall: r.diff < 0, failure: r.key === 'failed' }"
          >
            <component
              :is="r.diff > 0 ? ArrowUpRight : r.diff < 0 ? ArrowDownRight : Minus"
              :size="14"
            />
            <span class="sr-only">{{ r.diff > 0 ? '上升' : r.diff < 0 ? '下降' : '' }}</span>
            {{ r.delta }}
          </span>
        </div>
      </section>
    </div>
  </div>
</template>
<style scoped>
.dates {
  gap: 6px 18px;
  flex-wrap: wrap;
  margin-bottom: 15px;
  font-size: 13px;
  color: var(--muted);
}
.dates b {
  color: var(--body);
  font-weight: 550;
}
.comparison-grid {
  display: grid;
  gap: var(--grid-gap);
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.indicator {
  padding: 17px 21px;
  display: flex;
  flex-direction: column;
  align-items: start;
  gap: 5px;
  color: var(--body);
  font-weight: 510;
}
.indicator strong {
  font-size: clamp(24px, 2vw, 32px);
  letter-spacing: -0.025em;
  color: var(--ink);
}
.compare-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px 10px;
  flex-wrap: wrap;
  width: 100%;
  color: var(--muted);
}
.delta {
  font-size: 12px;
  font-weight: 580;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 2px 6px;
  background: var(--fog);
  border-radius: 7px;
}
.delta.rise,
.delta.fall.failure {
  color: var(--green);
  background: var(--success-soft);
}
.delta.fall,
.delta.rise.failure {
  color: var(--danger);
  background: color-mix(in srgb, var(--danger) 9%, var(--card));
}
@media (max-width: 1140px) {
  .indicator {
    padding: 13px 15px;
  }
}
@media (max-width: 815px) {
  .comparison-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .dates {
    font-size: 12px;
    gap: 4px 14px;
  }
  .dates span:last-child {
    display: none;
  }
}
</style>
