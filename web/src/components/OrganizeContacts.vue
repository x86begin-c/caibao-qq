<script setup lang="ts">
import { ref, computed } from 'vue'
import { Tags, X, ShieldCheck } from 'lucide-vue-next'
import { api, base, canWrite, nameOf, ok, state, warn, type Row } from '../state'

const props = defineProps<{ kind: 'group' | 'user'; crm: boolean; label: string; rows: Row[] }>()
const emit = defineEmits<{ done: [] }>()
const enabled = defineModel<boolean>('enabled', { required: true })
const chosen = defineModel<Row[]>({ required: true })
const dialog = ref(false),
  busy = ref(false)
const mode = ref('keep'),
  category = ref(''),
  add = ref(''),
  remove = ref<string[]>([])
const aid = state.aid
const tags = computed<string[]>(() => [...new Set<string>(chosen.value.flatMap((c) => c.tags))])
const additions = computed(() => [
  ...new Set(
    add.value
      .split(/[,\n，]/)
      .map((t) => t.trim())
      .filter(Boolean),
  ),
])
const inPage = computed(() => props.rows.filter((c) => chosen.value.some((x) => x.id === c.id)))
const allPage = computed(() => !!props.rows.length && inPage.value.length === props.rows.length)
const conflict = computed(() => additions.value.some((t) => remove.value.includes(t)))
const valid = computed(
  () =>
    chosen.value.length &&
    !conflict.value &&
    !(mode.value === 'set' && !category.value.trim()) &&
    (mode.value !== 'keep' || additions.value.length || remove.value.length),
)
function togglePage() {
  const prior = chosen.value.filter((v) => !props.rows.some((c) => v.id === c.id))
  if (allPage.value) chosen.value = prior
  else if (prior.length + props.rows.length > 200) warn('单次最多整理 200 条，请减少选择')
  else chosen.value = [...prior, ...props.rows]
}
function clear() {
  enabled.value = false
  chosen.value = []
}
function open() {
  mode.value = 'keep'
  category.value = add.value = ''
  remove.value = []
  dialog.value = true
}
async function save() {
  if (!valid.value || busy.value || state.aid !== aid || !canWrite.value) return
  busy.value = true
  try {
    const result = await api(base(aid) + '/contacts/organize', 'POST', {
      ids: chosen.value.map((c) => c.id),
      kind: props.kind,
      listed: !props.crm,
      add: additions.value,
      remove: remove.value,
      category: mode.value === 'keep' ? null : mode.value === 'clear' ? '' : category.value.trim(),
    })
    dialog.value = false
    clear()
    ok('已更新 ' + result.changed + ' 条' + props.label + '记录')
    emit('done')
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div class="batch-toolbar">
    <el-checkbox
      :disabled="!rows.length"
      :model-value="allPage"
      :indeterminate="!!inPage.length && !allPage"
      @change="togglePage"
    >
      本页全选
    </el-checkbox>
    <span class="number">已选 {{ chosen.length }} / 200</span>
    <div class="inline">
      <button class="text-link" @click="clear">退出选择</button>
      <el-button type="primary" :icon="Tags" :disabled="!chosen.length" @click="open">
        整理分组和标签
      </el-button>
    </div>
  </div>
  <el-dialog
    title="批量整理"
    width="540px"
    v-model="dialog"
    append-to-body
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    :show-close="!busy"
  >
    <div class="stack organize">
      <details>
        <summary>已选 {{ chosen.length }} 条{{ label }}记录，包含其他页面的选择</summary>
        <div class="chips">
          <button
            v-for="c in chosen"
            :key="c.id"
            :disabled="busy"
            :aria-label="'移除 ' + c.qq"
            @click="chosen = chosen.filter((x) => x.id !== c.id)"
          >
            <span class="clamp">{{ nameOf(c) }} · {{ c.qq }}</span>
            <X :size="14" />
          </button>
        </div>
      </details>
      <el-form label-position="top" :disabled="busy">
        <el-form-item label="分组">
          <el-radio-group v-model="mode" aria-label="批量设置分组">
            <el-radio-button value="keep">保持原分组</el-radio-button>
            <el-radio-button value="set">指定分组</el-radio-button>
            <el-radio-button value="clear">移出分组</el-radio-button>
          </el-radio-group>
          <el-input
            v-if="mode === 'set'"
            v-model="category"
            style="margin-top: 10px"
            placeholder="输入新的分组名称"
            maxlength="500"
          />
        </el-form-item>
        <el-form-item label="添加标签">
          <el-input v-model="add" placeholder="多个标签用逗号分隔" maxlength="3231" />
          <span v-if="additions.length" class="hint">
            共 {{ additions.length }} 个标签，已有标签自动跳过。
          </span>
        </el-form-item>
        <el-form-item v-if="tags.length" label="移除标签">
          <el-select
            v-model="remove"
            multiple
            filterable
            collapse-tags
            collapse-tags-tooltip
            placeholder="选择需要移除的标签"
          >
            <el-option v-for="t in tags" :key="t" :value="t" :label="t" />
          </el-select>
        </el-form-item>
        <p class="bad" v-if="conflict">同一标签不能同时添加和移除。</p>
      </el-form>
      <div class="note">
        <ShieldCheck :size="16" />
        仅调整分组和标签，联系授权、退订状态和发送权限保持不变。
      </div>
    </div>
    <template #footer>
      <el-button @click="dialog = false" :disabled="busy">取消</el-button>
      <el-button type="primary" :disabled="!valid" :loading="busy" @click="save">
        确认整理 {{ chosen.length }} 条
      </el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.batch-toolbar {
  display: flex;
  align-items: center;
  gap: 10px 20px;
  flex-wrap: wrap;
  padding: 12px 22px;
  background: var(--pale);
  border-block: 1px solid var(--line);
  font-size: 13px;
  color: var(--body);
}
.batch-toolbar .inline {
  margin-left: auto;
  gap: 15px;
}
details {
  border-radius: 11px;
  background: var(--fog);
  padding: 12px 15px;
  font-size: 13px;
  color: var(--body);
}
summary {
  cursor: pointer;
}
.chips {
  display: flex;
  gap: 7px;
  flex-wrap: wrap;
  margin-top: 10px;
  max-height: 155px;
  overflow-y: auto;
}
.chips button {
  display: flex;
  align-items: center;
  gap: 4px;
  background: var(--card);
  border-radius: 7px;
  max-width: 100%;
  font-size: 12px;
  padding: 6px 8px;
}
.chips button:hover {
  color: var(--danger);
}
.organize .note {
  display: flex;
  gap: 8px;
}
.organize .note svg {
  color: var(--primary);
  flex: none;
  margin-top: 4px;
}
.organize :deep(.el-form-item:last-of-type) {
  margin-bottom: 0;
}
@media (max-width: 650px) {
  .batch-toolbar {
    padding: 10px 14px;
    gap: 8px 15px;
  }
  .batch-toolbar .inline {
    width: 100%;
    justify-content: space-between;
  }
  .organize :deep(.el-radio-button__inner) {
    padding: 10px;
    font-size: 12px;
  }
}
@media (max-width: 360px) {
  .organize :deep(.el-radio-button__inner) {
    padding: 9px 6px;
  }
}
</style>
