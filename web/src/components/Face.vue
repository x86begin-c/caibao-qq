<script setup lang="ts">
import { avatar } from '../state'
import { computed, ref, watch } from 'vue'
const props = defineProps<{ qq: string; name?: string; group?: boolean; size?: number }>()
const failed = ref(false)
const hue = computed(() => Number(props.qq.slice(-2)) % 4)
const initial = computed(() => {
  const label = props.name?.trim()
  return props.qq &&
    (!label || label === props.qq || label === 'QQ ' + props.qq || label === '群 ' + props.qq)
    ? props.qq.slice(-2)
    : Array.from(label || 'Q')[0]
})
watch(
  () => props.qq,
  () => (failed.value = false),
)
</script>
<template>
  <div
    class="face"
    :class="{ group }"
    :data-hue="hue"
    aria-hidden="true"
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
    <span v-else>{{ initial }}</span>
  </div>
</template>

<style scoped>
.face {
  --tone: var(--blue);
  background: linear-gradient(
    140deg,
    color-mix(in srgb, var(--tone) 9%, var(--card)),
    color-mix(in srgb, var(--tone) 19%, var(--card))
  );
  color: var(--tone);
  border: 0;
}
.face[data-hue='1'] {
  --tone: var(--green);
}
.face[data-hue='2'] {
  --tone: var(--violet);
}
.face[data-hue='3'] {
  --tone: var(--amber);
}
.group {
  border-radius: 31%;
}
</style>
