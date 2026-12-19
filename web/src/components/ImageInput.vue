<script setup lang="ts">
import { ref } from 'vue'
import { ElLoading } from 'element-plus'
import { ImagePlus, Trash2 } from 'lucide-vue-next'
import { fileText, warn, confirm } from '../state'
defineProps<{ compact?: boolean }>()
const value = defineModel<string>({ default: '' })
const input = ref<HTMLInputElement>()
const limit = 2 * 1024 * 1024

function dataURL(file: Blob) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as string)
    reader.onabort = reader.onerror = () => reject(new Error('读取图片失败，请重新选择'))
    reader.readAsDataURL(file)
  })
}

// Keep photo decoding and resizing on the user's device. Never upload the original for conversion.
async function convert(file: File) {
  const img = new Image()
  const url = URL.createObjectURL(file)
  const canvas = document.createElement('canvas')
  try {
    function load(src: string) {
      return new Promise<void>((resolve, reject) => {
        img.onload = () => resolve()
        img.onerror = () => reject(new Error('无法解码图片'))
        img.src = src
      })
    }
    try {
      await load(url)
    } catch {
      // Safari can deny a file-backed blob URL after app switching. Retry as local inline data.
      try {
        await load(await dataURL(file))
      } catch {
        throw new Error('浏览器无法读取这张照片，请先在本机导出为 JPEG 或 PNG')
      }
    }
    if (!img.naturalWidth || !img.naturalHeight) throw new Error('图片没有可用尺寸')
    const scale = Math.min(1, 1920 / Math.max(img.naturalWidth, img.naturalHeight))
    canvas.width = Math.max(1, Math.round(img.naturalWidth * scale))
    canvas.height = Math.max(1, Math.round(img.naturalHeight * scale))
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('浏览器不支持图片转换，请先压缩到 2 MB 以内')
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
    for (const quality of [0.88, 0.74, 0.58, 0.42]) {
      const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', quality))
      if (blob && blob.size > 0 && blob.size <= limit && blob.type === 'image/jpeg') return dataURL(blob)
    }
    throw new Error('图片压缩后仍超过 2 MB，请选择尺寸更小的照片')
  } finally {
    URL.revokeObjectURL(url)
    canvas.width = canvas.height = 0
  }
}

async function read(e: Event) {
  const file = fileText(e)
  if (!file) return
  const heic =
    ['image/heic', 'image/heif'].includes(file.type) || (!file.type && /\.hei[cf]$/i.test(file.name))
  if (!heic && !['image/jpeg', 'image/png', 'image/webp', 'image/gif'].includes(file.type))
    return warn('请选择 PNG、JPEG、WebP、GIF 或本机可读取的 HEIC 照片')
  if (file.size === 0 || file.size > 30 * 1024 * 1024) return warn('请选择非空且不超过 30 MB 的图片')
  if (file.size > limit && file.type === 'image/gif') return warn('GIF 动图需先压缩到 2 MB 以内')
  const resize = heic || file.size > limit
  if (
    resize &&
    !(await confirm(
      '是否将照片在本机转成 2 MB 以内的 JPEG？最长边保留到 1920 像素，透明处转白，动画仅保留静态画面。原图不变。',
      '转换照片',
    ))
  )
    return
  const loading = ElLoading.service({ lock: true, text: resize ? '正在本机转换照片…' : '正在读取图片…' })
  try {
    value.value = await (resize ? convert(file) : dataURL(file))
  } catch (err) {
    warn(err instanceof Error ? err.message : '读取图片失败')
  } finally {
    loading.close()
  }
}
</script>
<template>
  <div class="inline">
    <input
      type="file"
      ref="input"
      hidden
      @change="read"
      accept="image/png,image/jpeg,image/gif,image/webp,image/heic,image/heif,.heic,.heif"
    />
    <img v-if="value" :src="value" alt="待发送图片" class="thumb" />
    <el-button
      :icon="ImagePlus"
      :link="compact"
      :aria-label="value ? '更换图片' : '上传图片'"
      @click="input?.click()"
    >
      {{ value ? '更换' : compact ? '图片' : '上传图片' }}
    </el-button>
    <el-button v-if="value" :link="compact" :icon="Trash2" @click="value = ''" title="移除图片" />
    <span class="hint" v-if="!compact && !value">发送上限 2 MB，大图可在本机压缩</span>
  </div>
</template>
<style scoped>
.thumb {
  height: 74px;
  width: 86px;
  object-fit: contain;
  border: 1px solid var(--line);
  border-radius: 9px;
}
</style>
