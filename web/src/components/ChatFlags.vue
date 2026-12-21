<script setup lang="ts">
import { BellOff, MoreHorizontal, Pin, Star } from 'lucide-vue-next'

export type ChatFlag = 'pinned' | 'starred' | 'muted'
defineProps<{
  value: { pinned: boolean; starred: boolean; muted: boolean }
  busy?: boolean
  groups?: boolean
}>()
const emit = defineEmits<{ change: [key: ChatFlag]; groups: [] }>()
function choose(key: ChatFlag | 'groups') {
  if (key === 'groups') emit('groups')
  else emit('change', key)
}
const options = [
  { key: 'pinned', icon: Pin, label: '置顶会话', undo: '取消置顶' },
  { key: 'starred', icon: Star, label: '添加星标', undo: '取消星标' },
  { key: 'muted', icon: BellOff, label: '消息免打扰', undo: '恢复消息提醒' },
] as const
</script>
<template>
  <el-dropdown trigger="click" :disabled="busy" placement="bottom-end" @command="choose">
    <button class="icon-btn" aria-label="会话偏好" title="会话偏好" :disabled="busy">
      <MoreHorizontal :size="18" />
    </button>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item v-for="item in options" :key="item.key" :icon="item.icon" :command="item.key">
          {{ value[item.key] ? item.undo : item.label }}
        </el-dropdown-item>
        <el-dropdown-item v-if="groups" command="groups" divided>查看同群记录</el-dropdown-item>
        <el-dropdown-item disabled divided>仅对我的财宝界面生效</el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</template>
