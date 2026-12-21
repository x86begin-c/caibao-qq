<script setup lang="ts">
import { computed, ref } from 'vue'
import { ChevronDown } from 'lucide-vue-next'
import type { Row } from '../state'

const props = defineProps<{
  items: Row[]
  name: string
  title: (id: number) => string
  disabled: boolean
  placeholder: string
}>()
const ids = defineModel<number[]>({ required: true })
const open = ref(false),
  query = ref('')
const options = computed(() =>
  props.items.filter((i) => props.title(i.id).toLowerCase().includes(query.value.trim().toLowerCase())),
)
</script>
<template>
  <div class="multi">
    <button
      class="trigger between"
      :aria-label="name"
      :aria-expanded="open"
      :disabled="disabled"
      @click="open = !open"
    >
      <span class="clamp" :class="{ muted: !ids.length }">
        {{ ids.length ? title(ids[0]) : placeholder }}
      </span>
      <b v-if="ids.length > 1">共 {{ ids.length }} 个</b>
      <ChevronDown :size="15" />
    </button>
    <div v-if="open" class="multi-options" :aria-label="name + '列表'">
      <el-input v-if="items.length > 4" v-model="query" clearable placeholder="搜索账号或分类" />
      <div class="list">
        <label v-for="a in options" :key="a.id" class="row">
          <input v-model="ids" type="checkbox" :disabled="disabled" :value="a.id" />
          <span>{{ title(a.id) }}</span>
        </label>
        <p v-if="!options.length" class="hint">没有其他匹配账号</p>
      </div>
      <div class="between">
        <button class="text-link" :disabled="disabled" @click="ids = []">
          清空已选 {{ ids.length }} 项
        </button>
        <el-button size="small" @click="open = false">收起</el-button>
      </div>
    </div>
  </div>
</template>
<style scoped>
.multi {
  min-width: 0;
  width: 100%;
}
.trigger {
  border-radius: var(--el-border-radius-base);
  border: 1px solid var(--el-border-color);
  padding: 0 10px;
  min-height: var(--el-component-size, 34px);
  width: 100%;
  color: var(--body);
  font-size: 14px;
  gap: 7px;
  text-align: left;
}
.trigger[aria-expanded='true'] {
  border-color: var(--primary);
}
.trigger b {
  font-size: 12px;
  font-weight: 500;
  color: var(--primary);
}
.trigger svg,
.trigger b {
  flex: none;
}
.trigger svg {
  color: var(--muted);
}
.trigger span {
  min-width: 0;
  flex: 1;
}
.multi-options {
  border: 1px solid var(--line);
  border-radius: 9px;
  margin-top: 6px;
  padding: 9px 12px;
  background: var(--card);
}
.list {
  max-height: 180px;
  overflow: auto;
}
.list label {
  padding: 9px 0;
  cursor: pointer;
  overflow-wrap: anywhere;
}
.list input {
  accent-color: var(--primary);
  width: 16px;
  height: 16px;
  flex: none;
}
.multi-options .between {
  padding-top: 7px;
  border-top: 1px solid var(--line);
}
@media (max-width: 700px) {
  .trigger {
    min-height: 40px;
  }
}
</style>
