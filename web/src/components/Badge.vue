<script setup lang="ts">
import { tone, textStatus } from '../state'
defineProps<{ value?: string; label?: string; color?: string }>()
</script>
<template>
  <span class="badge" :class="color || tone(value || '')">
    <i />
    {{ label || textStatus(value || '') }}
  </span>
</template>
