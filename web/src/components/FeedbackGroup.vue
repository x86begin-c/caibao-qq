<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ArrowUpRight, Copy, MessageCircleMore, MessagesSquare, X } from 'lucide-vue-next'
import { copy } from '../state'

const invite = 'https://qm.qq.com/q/ZAW9BD8Ewi'
const emit = defineEmits<{ open: [] }>()
const route = useRoute()
const root = ref<HTMLElement>()
const trigger = ref<HTMLButtonElement>()
const expanded = ref(false)

function dismiss() {
  expanded.value = false
  trigger.value?.focus({ preventScroll: true })
}

watch(
  () => route.fullPath,
  () => (expanded.value = false),
)
watch(expanded, (shown, _, cleanup) => {
  if (!shown) return
  emit('open')
  function outside(event: Event) {
    if (!root.value?.contains(event.target as Node)) expanded.value = false
  }
  document.addEventListener('pointerdown', outside, true)
  document.addEventListener('focusin', outside)
  cleanup(() => {
    document.removeEventListener('pointerdown', outside, true)
    document.removeEventListener('focusin', outside)
  })
})
</script>

<template>
  <div ref="root" class="feedback-group" @keydown.esc="expanded && dismiss()">
    <button
      ref="trigger"
      type="button"
      class="feedback-trigger"
      aria-label="QQ 反馈群"
      title="财宝QQ机器人反馈"
      :aria-expanded="expanded"
      :aria-controls="expanded ? 'feedback-panel' : undefined"
      @click="expanded = !expanded"
    >
      <MessageCircleMore :size="17" aria-hidden="true" />
      <span>
        反馈
        <span class="group-suffix">群</span>
      </span>
    </button>
    <section v-if="expanded" id="feedback-panel" class="feedback-panel" aria-labelledby="feedback-name">
      <div class="feedback-heading">
        <span class="group-icon"><MessagesSquare :size="21" aria-hidden="true" /></span>
        <div>
          <h3 id="feedback-name">财宝QQ机器人反馈</h3>
          <p>发截图前请遮住账号和二维码</p>
        </div>
        <button type="button" class="dismiss" aria-label="收起反馈群" @click="dismiss">
          <X :size="16" aria-hidden="true" />
        </button>
      </div>
      <div class="group-actions">
        <a :href="invite" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">
          加入反馈群
          <ArrowUpRight :size="16" aria-hidden="true" />
        </a>
        <button type="button" aria-label="复制反馈群链接" @click="copy(invite)">
          <Copy :size="14" aria-hidden="true" />
          复制链接
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.feedback-group {
  position: relative;
  flex: none;
  --tint: color-mix(in srgb, var(--green) 9%, var(--card));
}
.feedback-trigger,
.dismiss,
.group-icon,
.group-actions > * {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: none;
}
.feedback-trigger {
  height: 35px;
  padding: 0 11px;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
  border-radius: 11px;
  background: var(--tint);
  color: var(--green);
}
.feedback-trigger > span {
  display: inline-flex;
}
.feedback-trigger[aria-expanded='true'],
.feedback-trigger:hover {
  background: color-mix(in srgb, var(--green) 16%, var(--card));
}
.feedback-panel {
  position: absolute;
  z-index: 1;
  top: calc(100% + 12px);
  right: 0;
  width: min(308px, calc(100vw - 24px - var(--safe-l) - var(--safe-r)));
  padding: 16px;
  border-radius: 16px;
  background: var(--card);
  border: 1px solid var(--line);
  box-shadow: var(--floating);
  color: var(--ink);
  text-align: left;
}
.feedback-heading {
  display: flex;
  align-items: center;
  gap: 10px;
}
.group-icon {
  color: var(--green);
  background: var(--tint);
  width: 40px;
  height: 40px;
  border-radius: 13px;
}
h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 650;
}
p {
  margin: 3px 0 0;
  color: var(--muted);
  font-size: 12px;
}
.dismiss {
  margin: -8px -8px 0 auto;
  align-self: flex-start;
  width: 32px;
  height: 32px;
  color: var(--body);
  border-radius: 9px;
}
.group-actions {
  margin-top: 15px;
  display: flex;
  gap: 9px;
}
.group-actions > * {
  height: 40px;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 600;
  gap: 6px;
}
.group-actions a {
  flex: 1;
  background: #077960;
  color: white;
  text-decoration: none;
}
.group-actions a:hover {
  background: #056650;
}
.group-actions button {
  padding-inline: 14px;
  border: 1px solid var(--stroke);
  color: var(--body);
}
.group-actions button:hover,
.dismiss:hover {
  background: var(--fog);
}
@media (max-width: 720px) {
  .feedback-group {
    position: static;
  }
  .feedback-panel {
    right: max(12px, var(--safe-r));
    top: calc(100% + 7px);
  }
  .group-actions > * {
    height: 44px;
  }
}
@media (max-width: 540px) {
  .feedback-group .feedback-trigger {
    height: 40px;
    width: clamp(36px, 10vw, 42px);
    padding: 0;
    gap: 0;
    background: transparent;
    font-size: 12px;
  }
  .feedback-trigger > span {
    padding: 5px;
    background: var(--tint);
    border-radius: 8px;
  }
  .feedback-trigger[aria-expanded='true'] > span {
    background: color-mix(in srgb, var(--green) 17%, var(--card));
  }
  .feedback-trigger svg,
  .group-suffix {
    display: none;
  }
}
</style>
