<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowRight, ArrowRightLeft, RefreshCw, Search, CheckCheck } from 'lucide-vue-next'
import { api, confirm, nameOf, ok, warn, type Row } from '../state'
import AccountMultiSelect from './AccountMultiSelect.vue'
import Pager from './Pager.vue'

type Candidate = {
  key: string
  number: string
  name: string
  alias: string
  category: string
  tags: string[]
  members: number
  available: number[]
  reasons: Record<string, string>
  excluded: number[]
}
type Output = { id: number; count: number }
const props = defineProps<{ channel: 'qq' | 'wechat'; accounts: Row[] }>()
const emit = defineEmits<{ visit: [id: number]; saved: [] }>()
const qq = computed(() => props.channel === 'qq')
const open = ref(false),
  busy = ref(false),
  source = ref<number>(),
  targets = ref<number[]>([]),
  exclude = ref<number[]>([]),
  history = ref(false)
const message = ref(''),
  category = ref(''),
  q = ref(''),
  status = ref('available'),
  groupCategory = ref(''),
  page = ref(1)
const members = ref(0),
  selected = ref<string[]>([]),
  items = ref<Candidate[]>([]),
  stamp = ref(''),
  results = ref<Output[]>([])
const accountMap = computed(() => new Map(props.accounts.map((a) => [a.id, a])))
const categories = computed(() =>
  [...new Set<string>(props.accounts.map((a) => a.category).filter(Boolean))].sort(),
)
const others = computed(() => props.accounts.filter((a) => a.id !== source.value))
const options = computed(() => others.value.filter((a) => !exclude.value.includes(a.id)))
const excluding = computed(() => others.value.filter((a) => !targets.value.includes(a.id)))
const departments = computed(() =>
  [...new Set(items.value.map((a) => a.category).filter(Boolean))].sort(),
)
const reason: Record<string, string> = {
  joined: '已加入',
  pending: '已登记',
  applied: '已申请或待核实',
  previous: '有历史申请',
  blocked: '拒绝联系或退订',
  excluded: '被其他账号过滤',
  invalid: '群号无效',
  long: '验证消息过长',
  duplicate: '群名重复',
  listed: '已有同名群',
  recorded: '已手工登记',
}
const statusOptions = computed(() => [
  { key: 'available', label: '可导入' },
  { key: 'all', label: '全部群聊' },
  { key: 'skipped', label: '全部跳过' },
  { key: 'partial', label: '部分可导入' },
  ...[...new Set(items.value.flatMap((row) => Object.values(row.reasons)))].map((key) => ({
    key,
    label: reason[key],
  })),
])
function label(account?: Row) {
  if (!account) return '账号已变化'
  const name = nameOf(account)
  return (
    (account.category ? '[' + account.category + '] ' : '') +
    name +
    (account.qq && account.qq !== name ? ' · ' + account.qq : '')
  )
}
const title = (id: number) => label(accountMap.value.get(id))
const filtered = computed(() => {
  const term = q.value.trim().toLowerCase()
  return items.value.filter((row) => {
    const n = row.available.length
    const filter = status.value
    return (
      (!term ||
        [row.name, row.alias, row.number, ...row.tags].some((t) => t.toLowerCase().includes(term))) &&
      (!groupCategory.value || row.category === groupCategory.value) &&
      (!members.value || row.members >= members.value) &&
      (filter === 'all' ||
        (filter === 'available' && n > 0) ||
        (filter === 'skipped' && !n) ||
        (filter === 'partial' && n > 0 && n < targets.value.length) ||
        Object.values(row.reasons).includes(filter))
    )
  })
})
const usable = computed(() => filtered.value.filter((r) => r.available.length))
const current = computed(() => filtered.value.slice((page.value - 1) * 30, page.value * 30))
const checked = computed(() => new Set(selected.value))
const chosen = computed(() => usable.value.filter((r) => checked.value.has(r.key)))
const all = computed(() => usable.value.length > 0 && chosen.value.length === usable.value.length)
const opportunities = computed(() => items.value.filter((i) => i.available.length).length)
const totals = computed(() =>
  targets.value.map((id) => ({
    id,
    count: chosen.value.filter((r) => r.available.includes(id)).length,
  })),
)
const count = computed(() => totals.value.reduce((n, t) => n + t.count, 0))
const config = computed(() => ({
  channel: props.channel,
  source: source.value,
  targets: targets.value,
  exclude: exclude.value,
  history: history.value,
  verification: message.value.trim(),
}))
function reset() {
  stamp.value = ''
  items.value = []
  selected.value = []
  page.value = 1
}
watch([source, targets, exclude, history, message], reset, { deep: true })
watch([q, status, members, groupCategory], () => {
  selected.value = []
  page.value = 1
})
function show(from?: number, to?: number) {
  reset()
  source.value = from || props.accounts.find((a) => a.id !== to)?.id
  targets.value = to ? [to] : []
  exclude.value = []
  results.value = []
  history.value = false
  category.value = ''
  message.value = ''
  open.value = true
}
defineExpose({ show })
function sourceChanged() {
  targets.value = targets.value.filter((id) => id !== source.value)
  exclude.value = exclude.value.filter((id) => id !== source.value)
}
function selectCategory() {
  if (!category.value) return
  targets.value = [
    ...new Set([
      ...targets.value,
      ...options.value.filter((a) => a.category === category.value).map((a) => a.id),
    ]),
  ]
}
function selectAll() {
  selected.value = all.value ? [] : usable.value.map((r) => r.key)
}
function visit(id: number) {
  open.value = false
  emit('visit', id)
}
async function sync() {
  if (busy.value) return
  const ids = [source.value, ...targets.value, ...exclude.value].filter(
    (id): id is number => !!id && !!accountMap.value.get(id)?.online,
  )
  if (!ids.length) return warn('所选账号都离线，请上线后同步，或先预览现有名单。')
  if (
    !(await confirm(
      '更新 ' + ids.length + ' 个在线账号的群列表。离线账号仍使用上次同步结果。',
      '同步所选账号',
    ))
  )
    return
  reset()
  busy.value = true
  try {
    let failed = 0
    for (const id of ids) {
      try {
        await api('/accounts/' + id + '/sync/group', 'POST', {}, true)
      } catch {
        failed++
      }
    }
    if (failed) warn(failed + ' 个账号同步未完成，请先检查连接和群列表')
    else ok('已同步 ' + ids.length + ' 个在线账号')
  } finally {
    busy.value = false
  }
}
async function preview() {
  if (busy.value || !source.value || !targets.value.length) return
  busy.value = true
  try {
    const data = await api<{ items: Candidate[]; snapshot: string }>(
      '/group-import/preview',
      'POST',
      config.value,
    )
    selected.value = []
    q.value = ''
    members.value = 0
    groupCategory.value = ''
    items.value = data.items
    status.value = opportunities.value ? 'available' : 'all'
    stamp.value = data.snapshot
    page.value = 1
  } finally {
    busy.value = false
  }
}
async function save() {
  if (!count.value || busy.value) return
  const body = {
    ...config.value,
    keys: chosen.value.map((r) => r.key),
    snapshot: stamp.value,
    confirmed: true,
  }
  const summary =
    '将 ' +
    chosen.value.length +
    ' 个群登记到 ' +
    totals.value.filter((t) => t.count).length +
    ' 个目标账号，共 ' +
    count.value +
    ' 条。'
  busy.value = true
  try {
    if (
      !(await confirm(
        summary +
          (qq.value
            ? '仅创建待提交记录，实际申请还要在目标账号确认。'
            : '仅创建微信手工加群清单，需群邀请或二维码。'),
        '确认导入群聊',
      ))
    )
      return
    const data = await api<{ targets: Output[] }>('/group-import/register', 'POST', body)
    results.value = data.targets
    emit('saved')
  } catch {
    reset()
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <el-dialog
    v-model="open"
    title="跨账号导入群聊"
    append-to-body
    width="805px"
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    :show-close="!busy"
  >
    <div v-if="results.length" class="stack">
      <div class="note green">
        {{
          qq
            ? '已登记到各账号的申请中心。请逐个切换目标账号，核对群要求后提交。'
            : '已保存加群清单。请在目标微信中接受邀请或扫码，入群后在任务列表核实。'
        }}
      </div>
      <div v-for="result in results" :key="result.id" class="between transfer-done">
        <div class="column">
          <strong>{{ title(result.id) }}</strong>
          <small>{{ result.count }} 个群待处理</small>
        </div>
        <el-button :icon="ArrowRight" @click="visit(result.id)">
          {{ qq ? '查看申请' : '查看清单' }}
        </el-button>
      </div>
    </div>
    <div v-else-if="accounts.length < 2" class="note">
      请先{{ qq ? '接入两个 QQ 账号' : '创建两个微信工作区' }}，再选择来源和目标。
    </div>
    <div v-else class="stack transfer">
      <div class="note">
        {{
          qq
            ? '来源使用已同步的在群名单。每个目标跳过已加入、待提交、待核实和拒绝联系的群。'
            : '微信按可见群名比对，重名或目标已有同名记录时跳过。生成手工清单后，仍需在微信中接受邀请或扫码。'
        }}
      </div>
      <div class="form-grid transfer-setup">
        <label class="column">
          从哪个账号导入
          <el-select
            v-model="source"
            aria-label="来源账号"
            filterable
            :disabled="busy"
            @change="sourceChanged"
          >
            <el-option v-for="a in accounts" :key="a.id" :label="label(a)" :value="a.id" />
          </el-select>
        </label>
        <div class="column">
          目标账号 · 可多选
          <AccountMultiSelect
            v-model="targets"
            name="目标账号"
            :items="options"
            :title="title"
            :disabled="busy"
            placeholder="选择接收群名单的账号"
          />
        </div>
        <div v-if="categories.length" class="actions full">
          <el-select
            v-model="category"
            filterable
            clearable
            aria-label="目标分类"
            placeholder="按账号分类选择"
            :disabled="busy"
          >
            <el-option v-for="name in categories" :key="name" :value="name" />
          </el-select>
          <button class="text-link" :disabled="!category || busy" @click="selectCategory">
            加入目标
          </button>
        </div>
        <div class="column" :class="{ full: !qq }">
          再过滤这些账号已有或申请中的群
          <AccountMultiSelect
            v-model="exclude"
            name="排除账号"
            :items="excluding"
            :title="title"
            :disabled="busy"
            placeholder="可选，排除其他账号的群聊"
          />
        </div>
        <label v-if="qq" class="column">
          入群验证语
          <el-input
            v-model="message"
            :disabled="busy"
            maxlength="100"
            placeholder="可留空，支持 {群号}"
          />
        </label>
        <div class="actions full">
          <button
            class="text-link"
            :disabled="!excluding.length || busy"
            @click="exclude = excluding.map((a) => a.id)"
          >
            排除其余所有账号的群
          </button>
          <el-checkbox v-if="qq" v-model="history" :disabled="busy">也排除有历史申请的群</el-checkbox>
        </div>
      </div>
      <div class="between transfer-action">
        <div class="actions">
          <el-button v-if="qq" :disabled="busy || !source" :icon="RefreshCw" @click="sync">
            同步在线账号群聊
          </el-button>
          <el-button
            :icon="ArrowRightLeft"
            :type="stamp ? 'default' : 'primary'"
            :disabled="busy || !targets.length || !source"
            @click="preview"
          >
            {{ stamp ? '重新预览' : '预览群聊' }}
          </el-button>
        </div>
        <small>
          {{
            stamp
              ? '来源 ' + items.length + ' 个群 · ' + opportunities + ' 个可导入'
              : '将分别为每个目标账号查重'
          }}
        </small>
      </div>
      <div v-if="stamp && !items.length" class="note amber">
        来源没有可用的群聊。请先同步来源账号的群列表。
      </div>
      <template v-if="stamp && items.length">
        <div class="transfer-filter">
          <el-input
            v-model="q"
            clearable
            :prefix-icon="Search"
            :placeholder="qq ? '群名、群号或标签' : '群名或标签'"
          />
          <el-select v-model="status" aria-label="导入状态">
            <el-option v-for="s in statusOptions" :key="s.key" :label="s.label" :value="s.key" />
          </el-select>
          <el-select v-model="groupCategory" clearable filterable placeholder="全部分组">
            <el-option v-for="s in departments" :value="s" :key="s" />
          </el-select>
          <el-input-number
            v-if="qq"
            v-model="members"
            aria-label="最少群人数"
            :min="0"
            :precision="0"
            controls-position="right"
          >
            <template #prefix>人数 ≥</template>
          </el-input-number>
        </div>
        <div class="between transfer-action">
          <el-checkbox
            :model-value="all"
            :indeterminate="!!chosen.length && !all"
            :disabled="!usable.length"
            @change="selectAll"
          >
            跨页全选可导入项（{{ usable.length }}）
          </el-checkbox>
          <small>当前 {{ filtered.length }} 个群 · 修改筛选会清空选择</small>
        </div>
        <div class="transfer-list">
          <article v-for="r in current" :key="r.key" :class="{ chosen: checked.has(r.key) }">
            <label class="row">
              <input
                v-model="selected"
                type="checkbox"
                :disabled="!r.available.length"
                :aria-label="'选择群 ' + (r.number || r.name)"
                :value="r.key"
              />
              <span class="column flex">
                <b>{{ r.alias || r.name || r.number }}</b>
                <small>
                  {{
                    [r.number, qq && r.members ? r.members + ' 人' : '', r.category, ...r.tags]
                      .filter(Boolean)
                      .join(' · ')
                  }}
                </small>
              </span>
              <span class="verdict">
                {{ r.available.length ? '可导入 ' + r.available.length + ' 个账号' : '已过滤' }}
              </span>
            </label>
            <div v-if="Object.keys(r.reasons).length" class="transfer-detail">
              <span v-for="id in targets.filter((id) => r.reasons[id])" :key="id">
                {{ title(id) }} · {{ reason[r.reasons[id]] }}
              </span>
              <span v-if="r.excluded.length">已排除 {{ r.excluded.map(title).join('、') }} 的群</span>
            </div>
          </article>
          <div v-if="!current.length" class="pad hint">没有符合条件的群聊，请调整筛选。</div>
        </div>
        <Pager v-if="filtered.length > 30" v-model="page" :total="filtered.length" :size="30" />
        <div class="actions">
          <small v-for="t in totals" :key="t.id">{{ title(t.id) }} · {{ t.count }} 个群</small>
        </div>
      </template>
    </div>
    <template #footer>
      <div class="actions">
        <b v-if="!results.length && count">已选 {{ chosen.length }} 个群 · 共 {{ count }} 条</b>
        <span class="flex" />
        <el-button :disabled="busy" @click="open = false">
          {{ results.length ? '完成' : '关闭' }}
        </el-button>
        <el-button
          v-if="!results.length && stamp"
          type="primary"
          :disabled="!count || busy"
          :icon="CheckCheck"
          @click="save"
        >
          {{ qq ? '登记待提交' : '保存加群清单' }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>
<style scoped>
.transfer {
  gap: 13px;
  font-size: 13px;
  overflow-wrap: anywhere;
}
.transfer-setup {
  row-gap: 13px;
}
.transfer-action {
  flex-wrap: wrap;
  gap: 6px;
}
.transfer-filter {
  display: grid;
  grid-template-columns: 1.45fr 1fr 1fr 1fr;
  gap: 8px;
  border-top: 1px solid var(--line);
  padding-top: 14px;
}
.transfer-filter .el-input-number {
  width: 100%;
}
.transfer-list {
  max-height: 300px;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: 11px;
}
article {
  padding: 12px 15px;
}
article + article {
  border-top: 1px solid var(--line);
}
article.chosen {
  background: var(--pale);
}
article label {
  cursor: pointer;
}
article input {
  accent-color: var(--primary);
  width: 16px;
  height: 16px;
  flex: none;
}
.verdict {
  color: var(--primary);
  font-size: 12px;
}
.transfer-detail {
  display: flex;
  flex-wrap: wrap;
  margin: 7px 0 0 26px;
  font-size: 12px;
  color: var(--amber);
  gap: 6px 15px;
}
small {
  font-size: 12px;
  line-height: 1.7;
  color: var(--muted);
}
.transfer :deep(.pager) {
  padding: 0;
}
.transfer-done {
  border: 1px solid var(--line);
  padding: 14px 16px;
  border-radius: 9px;
  overflow-wrap: anywhere;
}
@media (max-width: 640px) {
  .transfer-setup {
    grid-template-columns: 1fr;
  }
  .transfer-filter .el-input {
    grid-column: 1/-1;
  }
  .transfer-filter .el-input-number {
    grid-column: 1/-1;
  }
  .transfer-filter {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  }
  .transfer-action .el-button {
    font-size: 12px;
    padding: 0 8px;
  }
  .transfer-action :deep(.el-icon) {
    display: none;
  }
  .transfer-list {
    max-height: 35vh;
  }
  .transfer-done {
    flex-wrap: wrap;
  }
  .actions b {
    flex-basis: 100%;
    text-align: left;
  }
}
</style>
