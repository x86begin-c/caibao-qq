<script setup lang="ts">
import { computed } from 'vue'
import { ChevronRight } from 'lucide-vue-next'
const props = defineProps<{ days: number; success: number; failed: number }>()
defineEmits<{ tasks: [] }>()
const total = computed(() => props.success + props.failed)
const rate = computed(() => (total.value ? props.success / total.value : 0))
function asPercent(n: number) {
  return total.value ? (Math.round(n * 1000) / 10).toLocaleString() + '%' : '—'
}
</script>
<template>
  <section class="panel results">
    <div class="panel-title">
      <h3>任务执行情况</h3>
      <small>近 {{ days }} 天</small>
    </div>
    <div class="meter">
      <svg viewBox="0 0 236 143" aria-hidden="true">
        <defs>
          <linearGradient id="success" x1="0" x2=".8" y1=".1" y2=".7">
            <stop stop-color="var(--meter-start)" />
            <stop offset="1" stop-color="var(--meter-end)" />
          </linearGradient>
        </defs>
        <g fill="none" stroke-linecap="round">
          <path d="M22 118a96 96 0 1 1 192 0" stroke="var(--line)" stroke-width="15" />
          <path
            v-if="rate"
            d="M22 118a96 96 0 1 1 192 0"
            stroke="url(#success)"
            stroke-width="15"
            pathLength="100"
            :stroke-dasharray="rate * 100 + ' 101'"
          />
          <path
            v-if="failed"
            d="M214 118a96 96 0 1 0-192 0"
            stroke="#f29c75"
            stroke-width="15"
            pathLength="100"
            :stroke-dasharray="(1 - rate) * 100 + ' 101'"
          />
          <path
            v-for="i in 33"
            :key="i"
            stroke="var(--faint)"
            stroke-width="1.4"
            opacity=".54"
            :d="'M38 118h' + (i % 4 === 1 ? 6 : 3)"
            :transform="'rotate(' + ((i - 1) * 180) / 32 + ' 118 118)'"
          />
        </g>
      </svg>
      <div class="readout">
        <strong class="number">{{ asPercent(rate) }}</strong>
        <small>{{ total ? '任务成功率' : '暂无执行记录' }}</small>
      </div>
    </div>
    <div class="result-grid">
      <div>
        <span>
          <i />
          执行成功
        </span>
        <b>{{ success.toLocaleString() }}</b>
      </div>
      <div>
        <span>
          <i class="fail" />
          执行失败
        </span>
        <b>{{ failed.toLocaleString() }}</b>
      </div>
      <div>
        <span>失败率</span>
        <b>{{ asPercent(1 - rate) }}</b>
      </div>
    </div>
    <button class="task-link" @click="$emit('tasks')">
      <span>定时任务</span>
      <ChevronRight :size="15" />
    </button>
  </section>
</template>
<style scoped>
.results {
  display: flex;
  flex-direction: column;
}
.meter {
  width: 215px;
  max-width: 90%;
  position: relative;
  margin: auto;
  flex-shrink: 0;
}
.meter svg {
  width: 100%;
  display: block;
}
.readout {
  position: absolute;
  inset: 43% 0 0;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 2px;
}
.readout strong {
  font-size: 29px;
  letter-spacing: -0.04em;
}
.readout small,
.result-grid span {
  font-size: 12px;
  color: var(--muted);
}
.result-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  text-align: center;
  padding-inline: 10px;
  margin: 12px 0 16px;
}
.result-grid > div + div {
  border-left: 1px solid var(--line);
}
.result-grid i {
  width: 7px;
  height: 7px;
  display: inline-block;
  border-radius: 50%;
  background: var(--accent);
  margin-right: 6px;
  vertical-align: 1px;
}
.result-grid .fail {
  background: #f29c75;
}
.result-grid b {
  display: block;
  font-size: 19px;
  margin-top: 3px;
  font-variant-numeric: tabular-nums;
}
.task-link {
  display: flex;
  color: var(--primary);
  align-items: center;
  gap: 4px;
  justify-content: center;
  border-top: 1px solid var(--line);
  padding: 11px 0;
  font-size: 13px;
  font-weight: 550;
}
.task-link:hover {
  background: var(--pale);
}
</style>
