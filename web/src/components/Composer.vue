<script setup lang="ts">
import { ref } from 'vue'
import { api, listen, type Row } from '../state'
import ImageInput from './ImageInput.vue'
const body = defineModel<string>('body', { required: true }),
  image = defineModel<string>('image', { required: true })
const templates = ref<Row[]>([]),
  pick = ref<number>()
listen(['templates'], async () => {
  templates.value = await api('/templates')
})
async function change(id: number) {
  if (!id) return
  const t = await api('/templates/' + id)
  body.value = t.body
  image.value = t.image
}
</script>
<template>
  <el-form-item label="使用模板">
    <el-select
      v-model="pick"
      @change="change"
      filterable
      clearable
      placeholder="可选，选择后复制模板内容"
    >
      <el-option v-for="t in templates" :key="t.id" :value="t.id" :label="t.name + ' · ' + t.kind" />
    </el-select>
  </el-form-item>
  <el-form-item label="消息内容">
    <el-input
      v-model="body"
      type="textarea"
      :rows="5"
      maxlength="4000"
      show-word-limit
      placeholder="输入文本、链接、商品介绍或活动内容"
    />
  </el-form-item>
  <el-form-item><ImageInput v-model="image" /></el-form-item>
</template>
