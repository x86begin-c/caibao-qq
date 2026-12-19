<script setup lang="ts">
import { ContactRound, UsersRound, Send, Radio } from 'lucide-vue-next'
defineProps<{ kind: string }>()
const icons: Record<string, typeof Radio> = {
  online: Radio,
  friends: ContactRound,
  groups: UsersRound,
  sent: Send,
}
</script>
<template>
  <span class="metric-art" :class="kind" aria-hidden="true">
    <component :is="icons[kind]" :stroke-width="1.75" />
  </span>
</template>
<style scoped>
.metric-art {
  display: grid;
  place-items: center;
  aspect-ratio: 1;
  border-radius: 31%;
  color: var(--primary);
  background: color-mix(in srgb, currentColor 10%, var(--card));
}
.metric-art svg {
  width: 53%;
  height: 53%;
}
.friends {
  color: var(--blue);
}
.groups {
  color: var(--violet);
}
.sent {
  color: var(--amber);
}
</style>
