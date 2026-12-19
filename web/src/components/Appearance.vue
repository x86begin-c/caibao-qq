<script setup lang="ts">
import { Sun, Moon } from 'lucide-vue-next'
import { state } from '../state'
</script>
<template>
  <button
    class="appearance"
    title="切换外观"
    aria-label="切换外观"
    type="button"
    role="switch"
    :aria-checked="state.dark"
    @click="
      () => {
        state.autoTheme = false
        state.dark = !state.dark
      }
    "
  >
    <Sun :size="16" aria-hidden="true" />
    <Moon :size="15" aria-hidden="true" />
  </button>
</template>
<style scoped>
.appearance {
  display: flex;
  align-items: center;
  justify-content: space-around;
  flex-shrink: 0;
  position: relative;
  isolation: isolate;
  width: 68px;
  height: 34px;
  background: var(--fog);
  border: 1px solid var(--line);
  border-radius: 30px;
  color: var(--muted);
}
.appearance::before {
  content: '';
  position: absolute;
  z-index: -1;
  top: 3px;
  left: 3px;
  width: 27px;
  height: 26px;
  border-radius: 22px;
  background: var(--card);
  box-shadow: 0 1px 5px #14275324;
  transition: transform 0.22s ease;
}
.appearance[aria-checked='true']::before {
  transform: translateX(33px);
  background: var(--soft);
}
.appearance[aria-checked='false'] svg:first-child,
.appearance[aria-checked='true'] svg:last-child {
  color: var(--primary);
}
.appearance:hover {
  border-color: var(--faint);
}
@media (max-width: 720px) {
  .top-actions .appearance {
    width: 38px;
    height: 40px;
    border: 0;
    background: transparent;
    color: var(--body);
  }
  .top-actions .appearance::before,
  .top-actions .appearance[aria-checked='true'] svg:last-child,
  .top-actions .appearance[aria-checked='false'] svg:first-child {
    display: none;
  }
  .top-actions .appearance svg {
    width: 19px;
    height: 19px;
  }
}
</style>
