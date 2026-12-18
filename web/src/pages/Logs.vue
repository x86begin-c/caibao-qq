<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Search, RefreshCw, ScrollText } from 'lucide-vue-next'
import { compactScreen, api, query, listen, state, acct, areas, fmt, type Row } from '../state'
const compact = compactScreen()
const route = useRoute()
const aid = ref(Number(route.query.aid) || 0),
  q = ref(''),
  area = ref(String(route.query.area || '')),
  level = ref(''),
  page = ref(1)
const res = ref<Row>({ items: [], total: 0 }),
  live = ref(true)
const levels: Row = { info: '信息', warning: '警告', error: '错误' }
let seq = 0
async function load() {
  const n = ++seq
  const d = await api(
    '/logs' +
      query({
        aid: aid.value || undefined,
        q: q.value,
        area: area.value,
        level: level.value,
        page: page.value,
        size: 30,
      }),
  )
  if (n === seq) res.value = d
}
function filter() {
  page.value = 1
  load()
}
watch(page, load)
watch([aid, area, level], filter)
listen(
  ['logs'],
  () => {
    if (live.value) load()
  },
  true,
  false,
)
</script>
<template>
  <Heading note="跟踪连接状态、任务异常、审批和后台操作。">
    <div class="inline">
      <span class="hint">自动刷新</span>
      <el-switch v-model="live" aria-label="自动刷新日志" @change="(v: boolean) => v && load()" />
    </div>
    <el-button :icon="RefreshCw" @click="load">刷新</el-button>
  </Heading>
  <section class="panel">
    <div class="toolbar">
      <div class="actions">
        <el-input
          v-model="q"
          :prefix-icon="Search"
          placeholder="搜索日志或操作者"
          clearable
          @clear="filter"
          @keyup.enter="filter"
        />
        <el-select v-model="aid" aria-label="账号筛选">
          <el-option label="全部账号" :value="0" />
          <el-option v-for="a in state.accounts" :key="a.id" :label="acct(a.id)" :value="a.id" />
        </el-select>
        <el-select v-model="area" clearable placeholder="全部模块">
          <el-option v-for="(v, k) in areas" :key="k" :value="k" :label="v" />
        </el-select>
        <el-select v-model="level" clearable placeholder="全部级别">
          <el-option v-for="(v, k) in levels" :key="k" :value="k" :label="v" />
        </el-select>
        <el-button @click="filter">查询</el-button>
      </div>
    </div>
    <template v-if="compact && res.items.length">
      <article class="narrow-row" v-for="r in res.items" :key="r.id">
        <div class="between">
          <div class="inline">
            <Badge :value="r.level" :label="levels[r.level]" />
            <b>{{ areas[r.area] }}</b>
          </div>
          <small>{{ fmt(r.created, true) }}</small>
        </div>
        <div class="about">{{ r.body }}</div>
        <p class="hint">{{ r.actor }} {{ r.account ? ' · ' + acct(r.account) : '' }}</p>
      </article>
    </template>
    <el-table v-else :data="res.items">
      <el-table-column label="时间（北京）" width="179">
        <template #default="{ row }">
          <span class="number">{{ fmt(row.created) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="级别" width="92">
        <template #default="{ row }">
          <Badge
            :value="row.level"
            :label="levels[row.level]"
            :color="row.level === 'info' ? 'blue' : ''"
          />
        </template>
      </el-table-column>
      <el-table-column label="模块" width="110">
        <template #default="{ row }">{{ areas[row.area] }}</template>
      </el-table-column>
      <el-table-column label="账号" width="110" show-overflow-tooltip>
        <template #default="{ row }">{{ row.account ? acct(row.account) : '—' }}</template>
      </el-table-column>
      <el-table-column label="操作者" width="108" prop="actor" show-overflow-tooltip />
      <el-table-column label="事件详情" min-width="260">
        <template #default="{ row }">
          <div class="break">{{ row.body }}</div>
        </template>
      </el-table-column>
      <template #empty><Empty title="暂无匹配的日志" :icon="ScrollText" /></template>
    </el-table>
    <Pager v-model="page" :total="res.total" />
  </section>
</template>
