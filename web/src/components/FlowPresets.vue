<script setup lang="ts">
import { ref } from 'vue'
import {
  ArrowUpRight,
  CalendarClock,
  CheckCheck,
  MessageSquareText,
  Tag,
  Webhook,
  Clock3,
  Split,
  Bell,
  ChevronDown,
  PanelsTopLeft,
  LoaderCircle,
} from 'lucide-vue-next'
import { api, isAdmin, state, type Row } from '../state'
const emit = defineEmits<{ open: [flow: Row] }>()
const expanded = ref(localStorage.getItem('caibao.flowPresets') !== 'closed')
const templates = [
  {
    id: 'renewal-followup',
    kind: '关键词触发',
    title: '咨询标签与跟进',
    desc: '识别续费关键词，添加客户标签，安排两小时后跟进。',
    steps: [MessageSquareText, Tag, CalendarClock, Bell],
  },
  {
    id: 'review-reminder',
    kind: '定时触发',
    title: '值班交接提醒',
    desc: '创建人工审核待办，核对交接事项后通知值班人员。',
    steps: [Clock3, CheckCheck, Bell],
  },
  {
    id: 'order-review',
    kind: '网站回调',
    title: '订单审核与分流',
    desc: '按网站事件类型分支，完成订单需人工确认，其他事件通知管理员。',
    steps: [Webhook, Split, CheckCheck, Bell],
  },
]
const loading = ref('')
async function open(id: string) {
  if (loading.value || !isAdmin.value) return
  const aid = state.aid
  loading.value = id
  try {
    const draft = await api('/flows/presets/' + id + '?aid=' + aid)
    if (aid === state.aid && isAdmin.value) emit('open', draft)
  } finally {
    loading.value = ''
  }
}
function toggle() {
  expanded.value = !expanded.value
  localStorage.setItem('caibao.flowPresets', expanded.value ? 'open' : 'closed')
}
</script>
<template>
  <section class="panel starter">
    <button
      class="between collapse"
      @click="toggle"
      :aria-expanded="expanded"
      aria-controls="preset-options"
    >
      <span class="row">
        <b>
          <PanelsTopLeft :size="17" />
          从模板创建
        </b>
        <small v-if="expanded">打开后可编辑，保存时启用</small>
        <small v-else>3 个内置流程</small>
      </span>
      <ChevronDown :size="17" />
    </button>
    <div v-show="expanded" class="presets" id="preset-options">
      <button
        v-for="p in templates"
        :key="p.id"
        :disabled="!!loading"
        :aria-label="'使用模板 · ' + p.title"
        @click="open(p.id)"
      >
        <span class="route" aria-hidden="true">
          <i v-for="(icon, i) in p.steps" :key="i"><component :is="icon" :size="17" /></i>
        </span>
        <span class="kind">{{ p.kind }}</span>
        <span class="title">
          <b>{{ p.title }}</b>
          <LoaderCircle v-if="loading === p.id" :size="16" class="is-loading" />
          <ArrowUpRight v-else :size="16" />
        </span>
        <span class="desc">{{ p.desc }}</span>
      </button>
    </div>
  </section>
</template>
<style scoped>
.starter {
  margin-bottom: var(--grid-gap);
}
.collapse {
  width: 100%;
  padding: 17px 22px;
  color: var(--muted);
}
.collapse b {
  font-size: 16px;
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--ink);
}
.collapse small {
  font-size: 12px;
}
.collapse b svg,
.collapse:hover {
  color: var(--primary);
}
.collapse[aria-expanded='true'] > svg {
  transform: rotate(180deg);
}
.presets {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 15px;
  padding: 0 22px 20px;
}
.presets > button {
  --tone: var(--primary);
  display: grid;
  position: relative;
  grid-template-columns: 1fr auto;
  grid-template-rows: auto auto 1fr;
  align-items: center;
  gap: 8px;
  text-align: left;
  padding: 17px 18px;
  border: 1px solid color-mix(in srgb, var(--tone) 9%, var(--line));
  border-radius: 14px;
  overflow: hidden;
  background: linear-gradient(165deg, color-mix(in srgb, var(--tone) 8%, var(--card)), var(--card) 86%);
  transition:
    border-color 0.18s,
    box-shadow 0.18s;
}
.presets > button:nth-child(2) {
  --tone: var(--violet);
}
.presets > button:nth-child(3) {
  --tone: var(--green);
}
.presets > button:before {
  position: absolute;
  content: '';
  inset: 0;
  pointer-events: none;
  background: radial-gradient(
      circle,
      color-mix(in srgb, var(--tone) 21%, transparent) 1px,
      transparent 1px
    )
    0 0/12px 12px;
  mask-image: linear-gradient(0deg, transparent 55%, #000);
}
.presets > button:hover {
  border-color: color-mix(in srgb, var(--tone) 48%, var(--line));
  box-shadow: 0 4px 14px -8px color-mix(in srgb, var(--tone) 35%, transparent);
}
.route {
  position: relative;
  display: flex;
  align-items: center;
  gap: 14px;
  z-index: 0;
}
.route i {
  display: grid;
  place-items: center;
  border: 1px solid color-mix(in srgb, var(--tone) 15%, var(--line));
  background: var(--card);
  color: var(--tone);
  height: 33px;
  width: 33px;
  border-radius: 10px;
  position: relative;
  box-shadow: 0 2px 5px #1127530b;
}
.route i + i:before {
  content: '';
  position: absolute;
  width: 15px;
  top: 50%;
  right: 100%;
  border-top: 1px dashed var(--tone);
  opacity: 0.55;
  z-index: -1;
}
.route i:first-child {
  background: var(--tone);
  color: var(--card);
}
.kind {
  font-size: 11px;
  color: var(--tone);
  font-weight: 550;
}
.title {
  grid-column: 1/-1;
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
  font-size: 15px;
  color: var(--ink);
}
.title svg {
  color: var(--tone);
  transition: transform 0.15s;
}
button:hover .title svg {
  transform: translate(2px, -2px);
}
.desc {
  grid-column: 1/-1;
  font-size: 12px;
  color: var(--body);
  align-self: start;
  line-height: 1.7;
}
@media (min-width: 721px) and (max-width: 1220px) {
  .presets {
    gap: 10px;
    padding: 0 18px 16px;
  }
  .presets > button {
    padding: 14px;
  }
  .kind {
    display: none;
  }
}
@media (max-width: 720px) {
  .collapse {
    padding: 14px 15px;
  }
  .collapse small {
    font-size: 11px;
  }
  .presets {
    grid-template-columns: 1fr;
    gap: 9px;
    padding: 0 13px 14px;
  }
  .presets > button {
    padding: 12px 14px;
    gap: 4px 7px;
  }
  .presets > button:before {
    mask-image: linear-gradient(90deg, transparent 45%, #000);
  }
  .title {
    grid-row: 1;
    grid-column: 1;
    margin: 0;
    font-size: 14px;
    gap: 4px;
  }
  .kind {
    display: none;
  }
  .route {
    grid-column: 2;
    grid-row: 1;
    gap: 7px;
  }
  .route i {
    width: 26px;
    height: 26px;
    border-radius: 8px;
  }
  .route svg {
    width: 14px;
    height: 14px;
  }
  .desc {
    margin-top: 2px;
  }
}
@media (max-width: 365px) {
  .collapse small {
    display: none;
  }
  .route {
    gap: 4px;
  }
  .route i {
    width: 23px;
    height: 23px;
    border-radius: 7px;
  }
  .title {
    font-size: 13px;
  }
}
</style>
