<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import { Plus } from 'lucide-vue-next'
import { api, base, query, nameOf, warn, selected, type Row, type Target } from '../state'
const list = defineModel<Target[]>({ required: true })
const props = defineProps<{ single?: boolean; auto?: boolean; scope?: string; optional?: boolean }>()
const kind = ref<'user' | 'group'>('user'),
  draft = ref(''),
  member = ref(''),
  options = ref<Row[]>([]),
  busy = ref(false)
let seq = 0
async function load(q = '') {
  const s = ++seq
  busy.value = true
  try {
    const data = await api(
      base() + '/contacts' + query({ kind: kind.value, listed: true, consent: 'allowed', q, size: 100 }),
    )
    if (s === seq)
      options.value = data.items.filter(
        (c: Row) =>
          (props.scope !== 'job' || kind.value !== 'user' || c.qq !== selected.value?.qq) &&
          (!props.auto || kind.value !== 'group' || c.policy.automation) &&
          (!props.scope || (c.policy.scopes || ['manual']).includes(props.scope)),
      )
  } finally {
    if (s === seq) busy.value = false
  }
}
function add() {
  if (!props.single && list.value.length >= 100) return warn('每个任务最多选择 100 个对象')
  if (!draft.value) return warn('请选择已授权的对象')
  const t = { kind: kind.value, qq: draft.value, member: kind.value === 'group' ? member.value : '' }
  if (list.value.some((x) => x.kind === t.kind && x.qq === t.qq && (x.member || '') === t.member))
    return warn('已在列表中')
  list.value = props.single ? [t] : [...list.value, t]
  draft.value = ''
  member.value = ''
  load()
}
watch(kind, () => {
  draft.value = ''
  member.value = ''
  load()
})
onMounted(() => load())
</script>
<template>
  <div class="stack pick">
    <div class="inline" v-if="list.length">
      <el-tag v-for="(t, i) in list" :key="i" closable @close="list = list.filter((_, j) => i !== j)">
        {{ t.kind === 'group' ? '群' : '好友' }} {{ t.qq }}{{ t.member ? ' @' + t.member : '' }}
      </el-tag>
    </div>
    <template v-if="!single || !list.length">
      <div class="row">
        <el-select v-model="kind" style="width: 95px; flex-shrink: 0" aria-label="对象类型">
          <el-option label="好友" value="user" />
          <el-option label="群聊" value="group" />
        </el-select>
        <el-select
          v-model="draft"
          filterable
          remote
          clearable
          reserve-keyword
          :remote-method="load"
          :loading="busy"
          placeholder="搜索已授权对象"
          no-data-text="没有符合条件的授权对象"
          @change="
            (v: string) => {
              if (single && kind === 'user' && v) add()
            }
          "
        >
          <el-option v-for="c in options" :label="nameOf(c) + ' · ' + c.qq" :value="c.qq" :key="c.id" />
        </el-select>
        <el-button v-if="!single || kind === 'group'" :icon="Plus" @click="add">
          {{ single ? '选定' : '添加' }}
        </el-button>
      </div>
      <el-input
        v-if="kind === 'group'"
        v-model.trim="member"
        placeholder="群内 @ 指定成员 QQ（可选，请先填写再选定）"
        maxlength="16"
      />
    </template>
    <small class="muted">
      {{ optional ? '可留空。' : '' }}只列出已授权{{ auto ? '且允许自动化的' : '' }}对象，群内 @
      还需要成员单独授权。
    </small>
  </div>
</template>
<style scoped>
.pick {
  gap: 9px;
  line-height: 1.55;
  width: 100%;
}
.el-tag {
  max-width: 100%;
  height: auto;
  min-height: 26px;
  white-space: normal;
  overflow-wrap: anywhere;
}
</style>
