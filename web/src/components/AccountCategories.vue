<script setup lang="ts">
import { computed, ref } from 'vue'
import { Folders, Search } from 'lucide-vue-next'
import { api, nameOf, ok, type Row } from '../state'

const props = defineProps<{ channel: 'qq' | 'wechat'; items: Row[] }>()
const emit = defineEmits<{ changed: [] }>()
const open = ref(false),
  saving = ref(false),
  term = ref(''),
  category = ref('')
const selection = ref<number[]>([])
const options = computed(() =>
  [...new Set<string>(props.items.map((a) => a.category).filter(Boolean))].sort(),
)
const matches = computed(() =>
  props.items.filter((a) =>
    [a.qq, nameOf(a), a.category || '未分类'].some((t) =>
      t?.toLowerCase().includes(term.value.trim().toLowerCase()),
    ),
  ),
)
const chosen = computed(() => new Set(selection.value))
const all = computed(
  () => matches.value.length > 0 && matches.value.every((i) => chosen.value.has(i.id)),
)
function show(item?: Row) {
  selection.value = item ? [item.id] : []
  category.value = item?.category || ''
  term.value = ''
  open.value = true
}
defineExpose({ show })
function pick() {
  const ids = new Set(matches.value.map((a) => a.id))
  selection.value = all.value
    ? selection.value.filter((id) => !ids.has(id))
    : [...new Set([...selection.value, ...ids])]
}
async function save() {
  if (!selection.value.length || saving.value) return
  saving.value = true
  try {
    const res = await api('/account-categories', 'PUT', {
      channel: props.channel,
      ids: selection.value,
      category: category.value.trim(),
    })
    open.value = false
    ok('已更新 ' + res.updated + ' 个账号的分类')
    emit('changed')
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <el-button :icon="Folders" @click="show()">账号分类</el-button>
  <el-dialog v-model="open" title="账号分类" width="500px" append-to-body>
    <div class="stack">
      <el-input v-model="term" :prefix-icon="Search" clearable placeholder="搜索账号、名称或分类" />
      <div class="between">
        <el-checkbox :model-value="all" @change="pick">全选筛选结果</el-checkbox>
        <button class="text-link" @click="selection = []">清空已选 {{ selection.length }} 项</button>
      </div>
      <div class="choices">
        <label v-for="item in matches" :key="item.id" class="row">
          <input type="checkbox" v-model="selection" :value="item.id" />
          <span class="flex">
            {{ nameOf(item) }}
            <small v-if="item.qq && nameOf(item) !== item.qq">{{ item.qq }}</small>
          </span>
          <small>{{ item.category || '未分类' }}</small>
        </label>
        <div v-if="!matches.length" class="pad hint">没有匹配的账号</div>
      </div>
      <div class="column">
        <label for="account-category">移到分类</label>
        <el-input
          id="account-category"
          v-model="category"
          maxlength="48"
          placeholder="填写新分类，留空移回未分类"
          clearable
        />
        <div v-if="options.length" class="actions">
          <button
            v-for="v in options"
            :key="v"
            class="choose"
            :aria-pressed="category === v"
            @click="category = v"
          >
            {{ v }}
          </button>
        </div>
      </div>
      <p class="hint">
        每个账号归入一个分类。需要改名时，选中原分类的所有账号，再输入新名称。分类调整不影响登录和任务。
      </p>
    </div>
    <template #footer>
      <el-button @click="open = false">取消</el-button>
      <el-button type="primary" :loading="saving" :disabled="!selection.length" @click="save">
        {{ category.trim() ? '保存分类' : '移回未分类' }} · {{ selection.length }}
      </el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.choices {
  border: 1px solid var(--line);
  border-radius: 11px;
  max-height: 34vh;
  overflow: auto;
}
.choices label {
  padding: 12px 14px;
  cursor: pointer;
  overflow-wrap: anywhere;
  font-size: 13px;
}
.choices label + label {
  border-top: 1px solid var(--line);
}
.choices label:hover {
  background: var(--fog);
}
input {
  width: 16px;
  height: 16px;
  accent-color: var(--primary);
}
small {
  color: var(--muted);
  font-size: 12px;
  max-width: 35%;
}
.choose {
  margin-top: 5px;
  padding: 6px 10px;
  border-radius: 8px;
  background: var(--fog);
  font-size: 12px;
  color: var(--body);
  overflow-wrap: anywhere;
}
.choose[aria-pressed='true'],
.choose:hover {
  color: var(--primary);
  background: var(--pale);
}
</style>
