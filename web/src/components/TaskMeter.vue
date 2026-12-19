<script setup lang="ts">
import { computed, useId } from 'vue'
import { ChevronRight } from 'lucide-vue-next'
import { percent } from '../reports'
const props = defineProps<{ success: number; failed: number; days: number; fixed?: boolean }>()
defineEmits<{ records: [state: string] }>()
const total = computed(() => props.success + props.failed)
const share = computed(() => (total.value ? (100 * props.success) / total.value : 0))
const id = useId()
</script>
<template>
  <section class="panel results">
    <div class="panel-title">
      <h3>任务执行情况</h3>
      <small>{{ fixed ? '所选 ' + days + ' 天' : '近 ' + days + ' 天' }}</small>
    </div>
    <div class="performance">
      <div class="meter">
        <svg viewBox="0 0 128 128" aria-hidden="true">
          <defs>
            <linearGradient :id="id + 'rate'" x2=".75" y2=".9">
              <stop stop-color="var(--meter-start)" />
              <stop offset="1" stop-color="var(--meter-end)" />
            </linearGradient>
          </defs>
          <g fill="none" stroke-width="11.5" transform="rotate(-90 64 64)">
            <circle cx="64" cy="64" r="55" :stroke="failed ? 'var(--failure)' : 'var(--line)'" />
            <circle
              v-if="share"
              cx="64"
              cy="64"
              r="55"
              pathLength="100"
              :stroke-dasharray="share + ' 100'"
              :stroke="'url(#' + id + 'rate)'"
            />
            <circle
              v-if="success && failed && share > 1 && share < 99"
              cx="64"
              cy="64"
              r="55"
              pathLength="100"
              :stroke-dasharray="'.6 ' + (share - 0.6) + ' .6 100'"
              stroke-dashoffset=".3"
              stroke-width="12.5"
              stroke="var(--card)"
            />
          </g>
        </svg>
        <div class="readout">
          <b>{{ percent(success, total) }}</b>
          <small>{{ total ? '成功率' : '暂无记录' }}</small>
        </div>
      </div>
      <div class="outcomes">
        <button @click="$emit('records', 'success')">
          <i />
          执行成功
          <b>{{ success.toLocaleString() }}</b>
        </button>
        <button @click="$emit('records', 'failed')">
          <i />
          执行失败
          <b>{{ failed.toLocaleString() }}</b>
        </button>
        <div>
          失败率
          <b>{{ percent(failed, total) }}</b>
        </div>
      </div>
    </div>
    <button class="history-link" @click="$emit('records', '')">
      查看执行记录
      <ChevronRight :size="15" />
    </button>
  </section>
</template>
<style scoped>
.results {
  --failure: #ff9376;
  display: flex;
  flex-direction: column;
}
.results .panel-title {
  padding-bottom: 12px;
}
.performance {
  display: flex;
  align-items: center;
  justify-content: space-around;
  flex: 1;
  gap: 8%;
  padding: 5px 8% 20px;
}
.meter {
  width: min(43%, 148px);
  position: relative;
  display: grid;
  flex-shrink: 0;
}
.meter svg {
  width: 100%;
}
.readout {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
}
.readout b {
  font-size: clamp(18px, 1.56vw, 27px);
  letter-spacing: -0.035em;
}
.readout small {
  color: var(--muted);
}
.outcomes {
  display: grid;
  flex: 1;
  gap: 4px;
  max-width: 185px;
}
.outcomes > * {
  min-height: 34px;
  display: flex;
  align-items: center;
  gap: 8px;
  white-space: nowrap;
  color: var(--body);
  font-size: 13px;
}
.outcomes button:hover {
  color: var(--primary);
}
.outcomes b {
  margin-left: auto;
  font-size: 15px;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.outcomes i {
  width: 8px;
  height: 8px;
  background: var(--meter-start);
  border-radius: 50%;
}
.outcomes button:nth-child(2) i {
  background: var(--failure);
}
.outcomes div {
  border-top: 1px dashed var(--stroke);
  margin-top: 2px;
  padding-top: 6px;
}
.history-link {
  border-top: 1px solid var(--line);
  display: flex;
  align-items: center;
  justify-content: center;
  height: 45px;
  font-size: 13px;
  color: var(--primary);
  gap: 4px;
}
.history-link:hover {
  background: var(--pale);
}
@media (max-width: 1220px) {
  .performance {
    padding-inline: 6%;
    gap: 6%;
  }
  .outcomes b {
    font-size: 14px;
  }
}
@media (max-width: 900px) {
  .performance {
    padding: 12px 7% 16px;
  }
  .outcomes > * {
    min-height: 40px;
  }
}
</style>
