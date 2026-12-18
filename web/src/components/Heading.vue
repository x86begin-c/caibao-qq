<script setup lang="ts">
import { useRoute } from 'vue-router'
defineProps<{ title?: string; note?: string }>()
const route = useRoute()
</script>
<template>
  <div class="heading">
    <div>
      <h1>{{ title || route.meta.title }}</h1>
      <p v-if="note">{{ note }}</p>
    </div>
    <div class="actions"><slot /></div>
  </div>
</template>
