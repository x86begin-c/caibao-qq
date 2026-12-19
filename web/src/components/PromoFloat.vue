<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ArrowUpRight, Copy, GripHorizontal, MessageCircleMore, X } from 'lucide-vue-next'
import { copy } from '../state'

const props = defineProps<{ small: boolean }>()
const route = useRoute()
const feedbackQQ = '3582966805'
const preference = 'caibao.promo.collapsed'
const compactHeight = window.matchMedia('(max-height: 889px)')
const expanded = ref(
  !compactHeight.matches && !props.small && route.path === '/' && !localStorage.getItem(preference),
)
function roomForMenu() {
  if (compactHeight.matches && docked.value) expanded.value = false
}
const docked = ref(true)
const opener = ref<HTMLButtonElement>()
const website = ref<HTMLAnchorElement>()
const panel = ref<HTMLElement>()

// A ratio keeps the control clear of the header and tab bar, even after rotation.
const position = ref(1)
let drag: { id: number; y: number; start: number; travel: number } | undefined
let moved = false

function start(event: PointerEvent) {
  if (!event.isPrimary || event.button !== 0) return
  const el = panel.value!
  const travel = el.parentElement!.clientHeight - el.offsetHeight
  moved = false
  drag = { id: event.pointerId, y: event.clientY, start: position.value, travel }
  const handle = event.currentTarget as HTMLElement
  handle.setPointerCapture(event.pointerId)
}

function place(value: number) {
  docked.value = false
  position.value = Math.min(1, Math.max(0, value))
}

function move(event: PointerEvent) {
  if (!drag || event.pointerId !== drag.id || drag.travel <= 0) return
  const delta = event.clientY - drag.y
  if (!moved && Math.abs(delta) < 5) return
  moved = true
  place(drag.start + delta / drag.travel)
}

let mobileTrigger: HTMLButtonElement | undefined
function toggle(event: MouseEvent) {
  mobileTrigger = event.currentTarget as HTMLButtonElement
  moved = false
  if (expanded.value) close()
  else open(event)
}
defineExpose({ toggle, expanded })
async function open(event: MouseEvent) {
  if (moved && event.detail) return
  window.removeEventListener('scroll', tuck)
  expanded.value = true
  await nextTick()
  website.value?.focus({ preventScroll: true })
}

async function close() {
  if (!expanded.value) return
  expanded.value = false
  localStorage.setItem(preference, '1')
  await nextTick()
  const trigger = opener.value?.offsetWidth ? opener.value : mobileTrigger
  trigger?.focus({ preventScroll: true })
}

// Only the initial suggestion tucks away when reading further down the dashboard.
function tuck() {
  if (window.scrollY > 32 && !drag && !panel.value?.matches(':focus-within')) {
    expanded.value = false
    window.removeEventListener('scroll', tuck)
  }
}
onMounted(() => {
  if (expanded.value) window.addEventListener('scroll', tuck, { passive: true })
  compactHeight.addEventListener('change', roomForMenu)
})
onUnmounted(() => {
  window.removeEventListener('scroll', tuck)
  compactHeight.removeEventListener('change', roomForMenu)
})
watch([() => route.path, () => props.small], () => {
  expanded.value = false
})
</script>

<template>
  <div class="promo-rail" :class="{ docked: docked && expanded && !small, parked: docked && !expanded }">
    <aside
      ref="panel"
      aria-label="AI 代充与意见反馈"
      class="promo"
      :style="{ '--location': position * 100 + '%' }"
      @pointermove="move"
      @lostpointercapture="drag = undefined"
      @keydown.up.prevent="place(position - 0.1)"
      @keydown.down.prevent="place(position + 0.1)"
      @keydown.esc="close"
    >
      <button
        v-if="!expanded"
        ref="opener"
        class="promo-tab"
        aria-label="展开 AI 代充与意见反馈"
        title="点击展开，可上下拖动"
        @pointerdown="start"
        @click="open"
      >
        <svg width="21" height="20" viewBox="0 0 24 22" aria-hidden="true">
          <path fill="#ffce72" d="M1 8 6 2h12l5 6-11 13z" />
          <path fill="#ffedb9" d="m1 8 5-6h12l5 6z" />
          <path fill="#fff" d="m7 8 5-6 5 6-5 13z" />
          <path fill="#ffdf91" d="M7 8h10l-5 13z" />
        </svg>
        AI 代充
        <span>· 反馈</span>
      </button>
      <div v-else class="promo-card">
        <div class="promo-top">
          <div class="promo-handle" title="上下拖动调整位置" @pointerdown="start">
            <b>AIZC</b>
            <small>广告</small>
            <GripHorizontal :size="18" aria-hidden="true" />
          </div>
          <button class="promo-close" title="收起悬浮窗" aria-label="收起悬浮窗" @click="close">
            <X :size="16" aria-hidden="true" />
          </button>
          <a
            ref="website"
            href="https://www.aizc.club/"
            target="_blank"
            rel="noopener noreferrer"
            referrerpolicy="no-referrer"
            aria-label="AIZC 官方 AI 代充，打开 www.aizc.club（新窗口）"
          >
            <strong>官方 AI 代充</strong>
            <span>
              www.aizc.club
              <ArrowUpRight :size="15" aria-hidden="true" />
            </span>
            <svg class="jewel" viewBox="0 0 116 94" fill="none" aria-hidden="true">
              <g transform="rotate(12 58 47)">
                <path d="M15 36 33 15h48l18 21-42 45Z" fill="#ffbb50" />
                <path d="M15 36 33 15h48l18 21Z" fill="#ffde8c" />
                <path d="m33 15 5 21 19-21 19 21 5-21Z" fill="#ffefb4" />
                <path d="m38 36 19-21 19 21Z" fill="#fffbe7" />
                <path d="M15 36h23l19 45Z" fill="#ffe899" />
                <path d="M38 36h38L57 81Z" fill="#ffd36c" />
                <path d="M38 36h19v45Z" fill="#fff2be" />
                <path d="M15 36h84" stroke="#fff8ce" stroke-width="1.6" />
              </g>
              <path
                d="M86 6q1 12 13 13-12 1-13 13-1-12-13-13Q85 18 86 6ZM17 52q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9Z"
                fill="white"
              />
            </svg>
          </a>
        </div>
        <button
          class="feedback"
          :aria-label="'意见反馈，复制 QQ 号 ' + feedbackQQ"
          @click="copy(feedbackQQ)"
        >
          <span class="chat-icon"><MessageCircleMore :size="20" aria-hidden="true" /></span>
          <span>
            意见反馈
            <b>QQ {{ feedbackQQ }}</b>
          </span>
          <span class="copy-qq">
            <Copy :size="14" aria-hidden="true" />
            复制
          </span>
        </button>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.promo-rail {
  position: fixed;
  z-index: 7;
  inset: calc(var(--bar) + var(--safe-t) + 12px) max(var(--safe-r), var(--gutter)) var(--promo-bottom)
    max(var(--safe-l), var(--gutter));
  pointer-events: none;
}
.promo {
  position: absolute;
  right: 0;
  top: var(--location);
  transform: translateY(calc(-1 * var(--location)));
  max-width: 100%;
  max-height: 100%;
  overflow: auto;
  overscroll-behavior: contain;
  border-radius: var(--radius);
  box-shadow:
    0 14px 40px -9px #152a6652,
    0 2px 8px #13285418,
    0 0 0 1px #3d5bac14;
  pointer-events: auto;
  --blue: color-mix(in srgb, var(--accent) 75%, var(--mast));
}
.promo:has(.promo-tab) {
  border-radius: 32px;
}
.promo-tab,
.promo-handle {
  display: flex;
  align-items: center;
  touch-action: none;
  user-select: none;
  -webkit-user-select: none;
}
.promo-tab {
  height: 41px;
  padding: 0 14px 0 12px;
  background: linear-gradient(115deg, var(--mast), var(--blue));
  color: white;
  font-weight: 580;
  font-size: 13px;
  box-shadow: inset 0 1px 1px #ffffff42;
  border-radius: inherit;
}
.promo-tab svg {
  margin-right: 8px;
}
.promo-tab span {
  margin: 0 5px;
  opacity: 0.72;
}
.promo-card {
  width: min(268px, 100%);
  background: var(--card);
}
.promo-top {
  position: relative;
  overflow: hidden;
  color: white;
  background:
    radial-gradient(ellipse at 100% 110%, var(--mist), transparent 48%),
    linear-gradient(113deg, var(--mast), var(--blue));
}
.promo-top::before,
.promo-top::after {
  content: '';
  position: absolute;
  pointer-events: none;
  border: 1px solid #ffffff36;
  border-radius: 50%;
  width: 260px;
  height: 92px;
  transform: rotate(-36deg);
  top: 8px;
  right: -79px;
}
.promo-top::after {
  top: 22px;
  right: -87px;
  border-color: #ffffff20;
}
.promo-handle {
  height: 40px;
  margin-right: 44px;
  padding-left: 18px;
  gap: 8px;
  cursor: ns-resize;
}
.promo-handle b {
  font-size: 13px;
  letter-spacing: 0.09em;
  font-weight: 780;
}
.promo-handle small {
  font-size: 10px;
  line-height: 15px;
  border-radius: 4px;
  padding: 0 4px;
  border: 1px solid #ffffff42;
  color: #ffffffdf;
}
.promo-handle svg {
  position: absolute;
  left: calc(50% - 9px);
  color: #ffffff8c;
}
.promo-close {
  position: absolute;
  top: 0;
  right: 0;
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  z-index: 1;
}
.promo-close svg {
  background: #0e1c582e;
  border-radius: 50%;
  box-sizing: content-box;
  padding: 4px;
}
.promo-top a {
  position: relative;
  display: block;
  padding: 0 18px 16px;
  color: white;
  width: 268px;
  max-width: 100%;
}
.promo-top strong {
  display: block;
  font-size: 23px;
  letter-spacing: 0.015em;
  line-height: 1.4;
  font-weight: 700;
}
.promo-top a span {
  display: inline-flex;
  margin-top: 6px;
  align-items: center;
  gap: 5px;
  font-size: 14px;
  letter-spacing: 0.01em;
  font-weight: 520;
  color: #def2ff;
}
.jewel {
  position: absolute;
  right: 10px;
  width: 40%;
  bottom: 1px;
  filter: drop-shadow(2px 8px 8px #12166445);
}
.feedback {
  display: flex;
  align-items: center;
  text-align: left;
  width: 100%;
  padding: 12px 16px;
  gap: 10px;
  font-size: 12px;
  color: var(--body);
}
.chat-icon {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 12px;
  color: var(--primary);
  background: var(--soft);
}
.feedback b {
  display: block;
  font-size: 14px;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.copy-qq {
  display: flex;
  align-items: center;
  margin-left: auto;
  gap: 5px;
  color: var(--primary);
  font-weight: 550;
}
.promo :focus-visible {
  outline: 2px solid currentColor;
  outline-offset: -4px;
}
@media (hover: hover) {
  .promo-top a:hover span {
    text-decoration: underline;
    text-underline-offset: 3px;
    color: white;
  }
  .promo-close:hover svg {
    background: #101d5b88;
  }
  .feedback:hover {
    background: var(--pale);
  }
  .promo-tab:hover {
    filter: brightness(1.12);
  }
}
body.menu-open .promo-rail,
body.el-popup-parent--hidden .promo-rail,
body:has(.flow-editor) .promo-rail,
.workspace:has(input:focus, textarea:focus, [contenteditable='true']:focus) .promo-rail {
  display: none;
}
@media (min-width: 981px) {
  .promo-tab span {
    display: none;
  }
  .parked,
  .docked {
    z-index: 11;
  }
  .parked .promo {
    top: auto;
    bottom: 42px;
    transform: none;
    left: calc(14px - var(--gutter));
    right: auto;
    width: calc(var(--nav) - 28px);
    border-radius: 11px;
    box-shadow: none;
  }
  .parked .promo-tab {
    width: 100%;
    padding: 0 8px;
    justify-content: center;
  }
  .parked .promo-tab span {
    display: inline;
  }
  .parked .promo-tab svg {
    flex: none;
  }
  :global(.shell.slim .promo-rail.parked .promo-tab) {
    font-size: 0;
    padding: 0;
  }
  :global(.shell.slim .promo-rail.parked .promo-tab svg) {
    margin-right: 0;
  }
  :global(.shell.slim .promo-rail.parked .promo-tab span) {
    display: none;
  }
  .docked .promo {
    right: auto;
    left: calc(13px - var(--gutter));
    width: calc(var(--nav) - 26px);
    bottom: 44px;
    top: auto;
    transform: none;
    border-radius: 13px;
    box-shadow:
      0 0 0 1px var(--line),
      0 4px 10px #1225340b;
  }
  .docked .promo-card {
    width: 100%;
  }
  .docked .promo-handle {
    height: 29px;
    gap: 5px;
    padding-left: 12px;
  }
  .docked .promo-handle b {
    font-size: 10px;
  }
  .docked .promo-handle svg {
    left: 57%;
    width: 15px;
  }
  .docked .promo-handle small {
    font-size: 9px;
    line-height: 13px;
  }
  .docked .promo-close {
    width: 33px;
    height: 33px;
  }
  .docked .promo-top a {
    padding: 0 12px 9px;
    min-height: auto;
  }
  .docked .promo-top strong {
    font-size: 17px;
    line-height: 1.25;
  }
  .docked .promo-top a span {
    font-size: 12px;
    margin-top: 3px;
  }
  .docked .jewel {
    width: 36%;
    right: 5px;
  }
  .docked .feedback {
    padding: 6px 10px;
    gap: 6px;
    font-size: 10px;
  }
  .docked .feedback b {
    font-size: 12px;
  }
  .docked .copy-qq {
    font-size: 0;
    gap: 0;
  }
  .docked .chat-icon {
    width: 27px;
    height: 27px;
    border-radius: 9px;
  }
  .docked .chat-icon svg {
    width: 17px;
  }
}
@media (max-width: 720px) {
  .promo-rail:has(.promo-tab) {
    display: none;
  }
  .promo-rail {
    right: max(var(--safe-r), 12px);
  }
}
@media print {
  .promo-rail {
    display: none;
  }
}
</style>
