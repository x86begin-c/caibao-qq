<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowDown, ArrowUp, ArrowUpDown, Download } from 'lucide-vue-next'
import { labels, fields, percent, saveDailyReport, type Report, type Field } from '../reports'
const props = defineProps<{ report: Report; scope: number; disabled?: boolean }>()
const emit = defineEmits<{ runs: [day: string, filter: string] }>()
type Key = 'day' | Field
const sortBy = ref<Key>('day'),
  ascending = ref(false)
function sort(key: Key) {
  ascending.value = sortBy.value === key ? !ascending.value : false
  sortBy.value = key
}
const sorted = computed(() =>
  [...props.report.trend].sort((a, b) => {
    const key = sortBy.value
    const diff = key === 'day' ? a.day.localeCompare(b.day) : a[key] - b[key]
    return (ascending.value ? diff : -diff) || b.day.localeCompare(a.day)
  }),
)
const columns: Key[] = ['day', ...fields]
</script>
<template>
  <section class="panel report-table">
    <div class="panel-title">
      <h3>
        每日明细
        <small>共 {{ report.trend.length }} 天</small>
      </h3>
      <button class="text-link" @click="saveDailyReport(report, scope)" :disabled="disabled">
        <Download :size="15" />
        导出 CSV
      </button>
    </div>
    <div class="table-scroll" tabindex="0" aria-label="每日明细表，可横向滚动" role="region">
      <table>
        <thead>
          <tr>
            <th
              v-for="key in columns"
              :key="key"
              :aria-sort="key === sortBy ? (ascending ? 'ascending' : 'descending') : 'none'"
              scope="col"
            >
              <button @click="sort(key)">
                {{ key === 'day' ? '日期' : labels[key] }}
                <component
                  :is="sortBy !== key ? ArrowUpDown : ascending ? ArrowUp : ArrowDown"
                  :size="13"
                />
              </button>
            </th>
            <th scope="col">任务成功率</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in sorted" :key="row.day">
            <th scope="row">{{ row.day }}</th>
            <td v-for="field in fields" :key="field">
              <button
                v-if="(field === 'success' || field === 'failed') && row[field]"
                class="inspect"
                :class="{ bad: field === 'failed' }"
                :aria-label="row.day + ' ' + labels[field] + ' ' + row[field] + ' 次'"
                @click="emit('runs', row.day, field)"
              >
                {{ row[field].toLocaleString() }}
              </button>
              <span v-else :class="{ muted: !row[field] }">{{ row[field].toLocaleString() }}</span>
            </td>
            <td>{{ percent(row.success, row.success + row.failed) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="hint definitions">
      <p>咨询人数按每天发来消息的 QQ 号去重。成交客户按最近一次进入成交阶段的日期统计。</p>
      <p>
        点击成功或失败的次数查看对应记录。成功率只计入已成功或失败的执行。CSV
        包含当前所选日期及可用的上期汇总，不含聊天内容。
      </p>
    </div>
  </section>
</template>
<style scoped>
.table-scroll {
  max-height: 460px;
  overflow: auto;
  overscroll-behavior-x: contain;
}
table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  text-align: right;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  color: var(--body);
  white-space: nowrap;
}
th,
td {
  padding: 0 13px;
  border-bottom: 1px solid var(--line);
  height: 47px;
  background: var(--card);
}
th {
  font-weight: 520;
}
th:first-child {
  position: sticky;
  left: 0;
  text-align: left;
  padding-left: 22px;
  box-shadow: 1px 0 var(--line);
}
thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  font-size: 12px;
  background: var(--fog);
}
thead th:first-child {
  z-index: 2;
}
th button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 42px;
}
th[aria-sort]:not([aria-sort='none']) button,
th button:hover {
  color: var(--primary);
}
th:last-child,
td:last-child {
  padding-right: 22px;
}
tbody tr:hover > * {
  background: var(--pale);
}
.inspect {
  color: var(--primary);
  font-weight: 580;
  padding-left: 8px;
  min-width: 34px;
  min-height: 40px;
  text-align: right;
}
.inspect.bad {
  color: var(--danger);
}
.inspect:hover {
  text-decoration: underline;
}
.definitions {
  padding: 15px 22px;
  display: grid;
  gap: 3px;
}
@media (max-width: 720px) {
  th:first-child {
    padding-left: 14px;
  }
  th,
  td {
    padding-inline: 10px;
    font-size: 12px;
  }
  .definitions {
    padding-inline: 15px;
  }
}
</style>
