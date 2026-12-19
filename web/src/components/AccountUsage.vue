<script setup lang="ts">
import { computed } from 'vue'
import {
  ArrowUpRight,
  ChartNoAxesCombined,
  Clock3,
  ContactRound,
  Gauge,
  RefreshCw,
  UsersRound,
} from 'lucide-vue-next'
import { stamp, type Row } from '../state'
const props = defineProps<{ account: Row; usage?: Row; updated?: number; failed: boolean }>()
defineEmits<{ visit: [path: string]; retry: [] }>()
const totals = computed(() => [
  { title: '好友', icon: ContactRound, value: props.usage?.friends, path: '/friends' },
  { title: '群组', icon: UsersRound, value: props.usage?.groups, path: '/groups' },
  { title: '生效中任务', icon: Clock3, value: props.usage?.active, path: '/tasks' },
])
const limits = computed(() => [
  { name: '最近 60 秒', amount: props.usage?.minute, ceiling: props.account.policy.per_minute },
  { name: '今日已用', amount: props.usage?.day, ceiling: props.account.policy.per_day },
])
</script>
<template>
  <div class="usage">
    <div class="between title">
      <h3>
        <Gauge :size="18" />
        账号用量
      </h3>
      <button class="text-link" @click="$emit('visit', '/stats')">
        <ChartNoAxesCombined :size="15" />
        数据统计
      </button>
    </div>
    <div v-if="failed" class="note amber between">
      <span>用量暂时无法更新</span>
      <button class="text-link" @click="$emit('retry')">
        <RefreshCw :size="15" />
        重试
      </button>
    </div>
    <div class="totals">
      <button v-for="i in totals" :key="i.path" @click="$emit('visit', i.path)">
        <span>
          <component :is="i.icon" :size="15" />
          {{ i.title }}
        </span>
        <b>
          {{ i.value?.toLocaleString() ?? '—' }}
          <ArrowUpRight :size="14" />
        </b>
      </button>
    </div>
    <div class="between limit">
      <b>发送限额</b>
      <small v-if="updated">{{ stamp(updated) }} 更新</small>
    </div>
    <div class="limit-grid">
      <div v-for="v in limits" :key="v.name">
        <div class="between">
          <span>{{ v.name }}</span>
          <span class="cap">
            <b :class="{ bad: v.amount >= v.ceiling }">{{ v.amount ?? '—' }}</b>
            / {{ v.ceiling }} 条
          </span>
        </div>
        <el-progress
          v-if="usage && v.ceiling"
          :stroke-width="6"
          :percentage="Math.min(100, (v.amount / v.ceiling) * 100)"
          :show-text="false"
          :color="
            v.amount >= v.ceiling
              ? 'var(--danger)'
              : v.amount >= 0.85 * v.ceiling
                ? 'var(--amber)'
                : 'var(--meter-start)'
          "
        />
      </div>
    </div>
    <small>按北京时间 0 点重置日限额。发送中、成功和待核实的消息均占用额度。</small>
    <button
      v-if="usage?.unknown"
      class="unknown"
      @click="$emit('visit', '/messages?feed=1&status=unknown')"
    >
      今日有 {{ usage.unknown }} 条回执待核实
      <ArrowUpRight :size="14" />
    </button>
  </div>
</template>
<style scoped>
.usage {
  padding: 20px 23px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 17px;
}
.title h3,
.title button,
.totals span,
.totals b,
.unknown {
  display: flex;
  gap: 6px;
  align-items: center;
}
.title h3 svg {
  color: var(--primary);
}
.title button {
  font-size: 12px;
}
.totals {
  display: grid;
  grid-template-columns: 1fr 1fr 1.13fr;
  background: var(--fog);
  border-radius: 12px;
  padding: 16px 0;
}
.totals button {
  display: grid;
  gap: 5px;
  justify-content: center;
}
.totals span {
  color: var(--body);
  font-size: 13px;
  white-space: nowrap;
}
.totals span svg {
  color: var(--muted);
}
.totals b {
  font-size: 22px;
  letter-spacing: -0.035em;
  line-height: 1.2;
}
.totals b svg {
  opacity: 0;
}
.totals button:hover b svg {
  opacity: 1;
}
.totals button:hover b {
  color: var(--primary);
}
.totals button + button {
  border-left: 1px solid var(--stroke);
}
.limit {
  margin-top: 2px;
}
.limit-grid {
  display: grid;
  gap: 17px;
}
.limit-grid .between {
  font-size: 13px;
  color: var(--body);
  margin-bottom: 8px;
}
.cap,
small {
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.cap b:not(.bad) {
  color: var(--ink);
}
.unknown {
  color: var(--amber);
  font-size: 13px;
}
@media (max-width: 720px) {
  .usage {
    padding: 17px 16px;
  }
  .totals span {
    font-size: 12px;
  }
  .totals b {
    font-size: 20px;
  }
}
@media (max-width: 365px) {
  .totals span svg {
    display: none;
  }
}
</style>
