<script setup lang="ts">
import { Inbox, Sparkle } from 'lucide-vue-next'
defineProps<{ title?: string; note?: string; icon?: any }>()
</script>
<template>
  <div class="empty">
    <div class="empty-figure" aria-hidden="true">
      <span><component :is="icon || Inbox" :size="29" :stroke-width="1.7" /></span>
      <Sparkle :size="14" class="spark" />
    </div>
    <b>{{ title || '暂无记录' }}</b>
    <p v-if="note">{{ note }}</p>
    <slot />
  </div>
</template>
<style scoped>
.empty {
  width: 100%;
  min-height: 216px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 7px;
  padding: 30px 18px;
  text-align: center;
  white-space: normal;
}
.empty-figure {
  position: relative;
  isolation: isolate;
  width: 121px;
  height: 75px;
  display: grid;
  place-items: center;
  margin-bottom: 7px;
  background: radial-gradient(ellipse, var(--soft), transparent 71%);
}
.empty-figure::before,
.empty-figure::after {
  content: '';
  position: absolute;
  z-index: -1;
}
.empty-figure::before {
  inset: 18px 8px;
  border: 1px solid var(--el-color-primary-light-8);
  border-radius: 50%;
  transform: rotate(-21deg);
}
.empty-figure::after {
  height: 6px;
  width: 6px;
  left: 14px;
  bottom: 18px;
  border-radius: 50%;
  background: var(--el-color-primary-light-5);
  box-shadow: 75px -21px var(--el-color-primary-light-8);
}
.empty-figure span {
  width: 52px;
  height: 55px;
  display: grid;
  place-items: center;
  transform: rotate(-8deg);
  border-radius: 17px;
  color: var(--primary);
  background: linear-gradient(135deg, var(--card), var(--pale));
  border: 1px solid var(--el-color-primary-light-8);
  box-shadow:
    0 5px 14px -6px var(--el-color-primary-light-7),
    6px 5px 0 -1px var(--soft);
}
.spark {
  position: absolute;
  right: 17px;
  top: 9px;
  color: #ebb15e;
  fill: #ffd382;
}
.empty b {
  color: var(--ink);
  font-size: 15px;
  font-weight: 600;
  line-height: 1.55;
}
.empty p {
  font-size: 13px;
  line-height: 1.7;
  max-width: 38em;
  overflow-wrap: anywhere;
}
.empty :deep(.el-button) {
  margin-top: 10px;
}
@media (max-width: 720px) {
  .empty {
    min-height: 196px;
    padding: 22px 16px;
  }
  .empty p {
    font-size: 12px;
  }
}
</style>
