<script setup lang="ts">
import { computed, ref, onMounted, watch } from 'vue'
import { Search, UsersRound, CheckCheck, Trash2 } from 'lucide-vue-next'
import { api, base, query, warn, stages, clone, type Target, type Row } from '../state'
const targets = defineModel<Target[]>({ required: true })
const props = defineProps<{ initial?: 'user' | 'group' }>()
const open = ref(false),
  loading = ref(false),
  adding = ref(false),
  picks = ref<Target[]>([])
const kind = ref<'user' | 'group'>('user'),
  q = ref(''),
  category = ref(''),
  tag = ref(''),
  stage = ref(''),
  page = ref(1)
const empty = () => ({ items: [], total: 0, excluded: 0, tags: [], categories: [] })
const data = ref<Row>(empty())
let seq = 0
function params(size = 15) {
  return query({
    kind: kind.value,
    q: q.value.trim(),
    category: category.value,
    tag: tag.value,
    stage: stage.value,
    page: size === 15 ? page.value : 1,
    size,
  })
}
async function load() {
  const id = ++seq
  loading.value = true
  try {
    const result = await api(base() + '/audience' + params())
    if (id === seq) data.value = result
  } finally {
    if (id === seq) loading.value = false
  }
}
function reset() {
  q.value = ''
  category.value = ''
  stage.value = ''
  tag.value = ''
  page.value = 1
  data.value = empty()
}
function show(k: 'user' | 'group' = 'user') {
  picks.value = clone(targets.value)
  kind.value = k
  reset()
  open.value = true
  load()
}
function filter() {
  page.value = 1
  load()
}
watch(page, () => {
  if (open.value) load()
})
function selected(t: Row) {
  return picks.value.some((p) => p.kind === t.kind && p.qq === t.qq && !p.member)
}
function mark(t: Row, active: boolean) {
  if (active) {
    if (selected(t)) return
    if (picks.value.length === 100) return warn('每次群发最多 100 个对象')
    picks.value.push({ kind: t.kind, qq: t.qq })
  } else picks.value = picks.value.filter((p) => !(p.kind === t.kind && p.qq === t.qq && !p.member))
}
const allOnPage = computed(() => data.value.items.length > 0 && data.value.items.every(selected))
const numGroups = computed(() => picks.value.filter((t) => t.kind === 'group').length)
function many(rows: Row[], value = true) {
  const required = rows.filter((t) => !selected(t)).length
  if (value && required + picks.value.length > 100) return warn('所选对象超过 100 个，请缩小筛选范围')
  rows.forEach((t) => mark(t, value))
}
async function selectAll() {
  adding.value = true
  const id = seq
  try {
    const result = await api(base() + '/audience' + params(100))
    if (id !== seq) return
    if (result.total > 100) return warn('符合条件的对象超过 100 个，请缩小范围')
    many(result.items)
  } finally {
    adding.value = false
  }
}
function confirm() {
  if (!picks.value.length) return warn('请至少勾选一位好友或一个群')
  targets.value = clone(picks.value)
  open.value = false
}
onMounted(() => {
  if (props.initial) show(props.initial)
})
function changeKind() {
  reset()
  load()
}
</script>
<template>
  <div class="bulk">
    <el-button :icon="UsersRound" plain type="primary" @click="show()">按分组群发</el-button>
    <span class="muted">已选择 {{ targets.length }} / 100</span>
    <el-dialog
      v-model="open"
      title="选择群发对象"
      width="710px"
      :close-on-click-modal="false"
      append-to-body
      destroy-on-close
      class="audience"
    >
      <div class="stack">
        <div class="between">
          <el-radio-group v-model="kind" @change="changeKind">
            <el-radio-button value="user">好友</el-radio-button>
            <el-radio-button value="group">群聊</el-radio-button>
          </el-radio-group>
          <el-button :icon="Trash2" link @click="picks = []" :disabled="!picks.length">
            清空已选
          </el-button>
        </div>
        <div class="filter" :class="{ groups: kind === 'group' }">
          <el-input
            v-model="q"
            clearable
            placeholder="名称或 QQ 号"
            :prefix-icon="Search"
            @clear="filter"
            @keyup.enter="filter"
          />
          <el-select v-model="category" filterable clearable placeholder="全部分组" @change="filter">
            <el-option v-for="c in data.categories" :key="c" :label="c" :value="c" />
          </el-select>
          <el-select v-model="tag" clearable filterable placeholder="全部标签" @change="filter">
            <el-option v-for="c in data.tags" :key="c" :label="c" :value="c" />
          </el-select>
          <el-select
            v-if="kind === 'user'"
            v-model="stage"
            clearable
            placeholder="全部阶段"
            @change="filter"
          >
            <el-option v-for="(v, k) in stages" :key="k" :label="v" :value="k" />
          </el-select>
          <el-button @click="filter">查询</el-button>
        </div>
        <div class="between">
          <small>可群发 {{ data.total }} 个，已排除 {{ data.excluded }} 个</small>
          <div class="inline">
            <el-button
              link
              type="primary"
              :disabled="loading || !data.items.length"
              @click="many(data.items, !allOnPage)"
            >
              {{ allOnPage ? '取消本页' : '选择本页' }}
            </el-button>
            <el-button
              link
              type="primary"
              :icon="CheckCheck"
              :disabled="loading || !data.total || data.total > 100"
              :loading="adding"
              @click="selectAll"
            >
              选择全部匹配
            </el-button>
          </div>
        </div>
        <div class="list" v-loading="loading">
          <label
            v-for="r in data.items"
            :key="r.kind + r.qq"
            class="row choice"
            :class="{ picked: selected(r) }"
          >
            <input
              type="checkbox"
              :checked="selected(r)"
              @change="(e: Event) => mark(r, (e.target as HTMLInputElement).checked)"
            />
            <Face :qq="r.qq" :group="r.kind === 'group'" :name="r.name" :size="32" />
            <div class="flex">
              <b class="clamp">{{ r.name }}</b>
              <small>{{ r.qq }}</small>
            </div>
            <span class="clamp">
              {{ r.category || '未分组' }}{{ r.tags.length ? ' · ' + r.tags.join('、') : '' }}
            </span>
          </label>
          <Empty
            v-if="!data.items.length"
            title="没有匹配的群发对象"
            :note="
              kind === 'user'
                ? '在好友管理中勾选好友，点击「发起群发」核对授权。本人、拒收和退订联系人会被排除。'
                : '请先同步群聊，并在联系授权中开启群发通知与群自动化。'
            "
          />
        </div>
        <Pager v-model="page" :total="data.total" :size="15" />
        <div class="note">
          好友和群聊可跨页混选，单次最多 100
          个对象。仅显示已授权群发通知的对象，保存和发送前会复核权限与退订状态。群成员不会自动进入私聊名单。
        </div>
      </div>
      <template #footer>
        <div class="between summary">
          <b>好友 {{ picks.length - numGroups }} · 群聊 {{ numGroups }}</b>
          <div class="row">
            <el-button @click="open = false">返回</el-button>
            <el-button type="primary" :disabled="!picks.length || adding" @click="confirm">
              确认选择（{{ picks.length }}）
            </el-button>
          </div>
        </div>
      </template>
    </el-dialog>
  </div>
</template>
<style scoped>
.bulk {
  width: 100%;
  font-size: 12px;
}
.bulk > span {
  margin-left: 10px;
}
.summary {
  width: 100%;
  font-size: 13px;
}
.filter {
  display: grid;
  grid-template-columns: 1.25fr 1fr 1fr 1fr auto;
  gap: 8px;
}
.list {
  max-height: min(310px, 40vh);
  min-height: 95px;
  overflow: auto;
  border-block: 1px solid var(--line);
}
.choice {
  padding: 10px;
  font-size: 13px;
  border-bottom: 1px solid var(--line);
  cursor: pointer;
}
.choice:hover {
  background: var(--soft);
}
.choice input {
  accent-color: var(--accent);
  width: 16px;
  height: 16px;
}
.choice small {
  display: block;
}
.choice span.clamp {
  max-width: 40%;
  font-size: 12px;
  color: var(--muted);
}
@media (max-width: 660px) {
  .filter {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .stack {
    gap: 10px;
  }
  .summary {
    font-size: 12px;
  }
  .summary .row {
    gap: 6px;
    margin-left: auto;
  }
  .list {
    min-height: 64px;
  }
  .between .el-button.is-link {
    min-height: 34px;
  }
  .pager {
    padding: 5px;
  }
  .between {
    gap: 8px;
    flex-wrap: wrap;
  }
  .choice span.clamp {
    max-width: 30%;
  }
}

.choice input {
  flex-shrink: 0;
}
.choice.picked {
  background: var(--pale);
}
.choice:last-child {
  border-bottom: 0;
}
.choice small {
  color: var(--muted);
}
.list {
  border: 1px solid var(--line);
  border-radius: 12px;
}
@media (min-width: 661px) {
  .filter.groups {
    grid-template-columns: 1.35fr 1fr 1fr auto;
  }
}
@media (max-width: 660px) {
  .filter .el-button:last-child:nth-child(odd) {
    grid-column: 1/-1;
  }
  .note {
    font-size: 12px;
    padding: 9px 12px;
  }
  .list .choice {
    padding: 10px 7px;
    gap: 7px;
  }
  .summary .row .el-button {
    padding-inline: 11px;
  }
}
</style>
