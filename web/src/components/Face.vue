<script setup lang="ts">
import { avatar } from '../state'
import { ref, watch } from 'vue'
const props = defineProps<{ qq: string; name?: string; group?: boolean; size?: number }>()
const failed = ref(false)
watch(
  () => props.qq,
  () => (failed.value = false),
)
</script>
<template>
  <div
    class="face"
    :style="{
      width: (size || 36) + 'px',
      height: (size || 36) + 'px',
      fontSize: (size || 36) * 0.39 + 'px',
    }"
  >
    <img
      v-if="!failed && qq"
      loading="lazy"
      referrerpolicy="no-referrer"
      :src="avatar(qq, group)"
      @error="failed = true"
      alt=""
    />
    <span v-else>{{ (name || qq || 'Q').slice(0, 1) }}</span>
  </div>
</template>
