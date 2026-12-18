<script setup lang="ts">
import { Inbox } from 'lucide-vue-next'
defineProps<{ title?: string; note?: string; icon?: any }>()
</script>
<template>
  <div class="empty">
    <div class="empty-figure"><component :is="icon || Inbox" :size="27" :stroke-width="1.6" /></div>
    <b>{{ title || '暂无记录' }}</b>
    <p v-if="note">{{ note }}</p>
    <slot />
  </div>
</template>
