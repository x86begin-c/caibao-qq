<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { routes } from '../router'
defineProps<{ title?: string; note?: string }>()
const route = useRoute()
const icon = computed(() => routes.find((r) => r.path === route.path)?.icon)
</script>
<template>
  <div class="heading">
    <div class="row page-intro">
      <div class="page-icon" v-if="icon" aria-hidden="true">
        <component :is="icon" :size="24" :stroke-width="1.85" />
      </div>
      <div>
        <h1 :class="{ duplicate: !title }">{{ title || route.meta.title }}</h1>
        <p v-if="note">{{ note }}</p>
      </div>
    </div>
    <div class="actions"><slot /></div>
  </div>
</template>
<style scoped>
.page-intro {
  gap: 15px;
}
.page-intro h1 {
  font-size: 23px;
  letter-spacing: -0.018em;
  line-height: 1.4;
}
.page-intro p {
  margin-top: 3px;
}
.page-icon {
  display: grid;
  place-items: center;
  height: 49px;
  width: 49px;
  flex: none;
  color: var(--primary);
  background: linear-gradient(142deg, var(--card), var(--soft));
  box-shadow:
    0 3px 8px -4px var(--accent-shadow),
    inset 0 0 0 1px var(--card);
  border: 1px solid color-mix(in srgb, var(--primary) 11%, var(--line));
  border-radius: 15px;
}
.page-icon svg {
  fill: color-mix(in srgb, var(--primary) 8%, transparent);
}
@media (min-width: 1050px) {
  .heading {
    flex-wrap: nowrap;
  }
  .heading > .actions {
    flex-shrink: 0;
    max-width: 63%;
    justify-content: flex-end;
  }
}
@media (max-width: 720px) {
  .page-icon {
    display: none;
  }
  .page-intro h1.duplicate {
    position: absolute;
    clip-path: inset(50%);
    height: 1px;
    width: 1px;
    white-space: nowrap;
    overflow: hidden;
  }
  .page-intro p {
    margin: 0;
  }
  .heading {
    gap: 11px;
    margin-bottom: 14px;
  }
}
</style>
