<script setup lang="ts">
const page = defineModel<number>({ required: true })
defineProps<{ total: number; size?: number }>()
</script>
<template>
  <div v-if="total" class="pager">
    <span>共 {{ total }} 条记录</span>
    <el-pagination
      v-model:current-page="page"
      size="small"
      background
      :total="total"
      :page-size="size || 30"
      :pager-count="5"
      layout="prev,pager,next"
    />
  </div>
</template>
