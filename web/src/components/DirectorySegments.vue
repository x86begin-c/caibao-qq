<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  Ban,
  CircleDashed,
  CircleMinus,
  ClipboardCheck,
  ContactRound,
  RefreshCw,
  ShieldCheck,
  Target,
  UserCheck,
  UserMinus,
  UsersRound,
  UserRoundSearch,
} from 'lucide-vue-next'
import { api, base, consents, listen, query, stages, type Row } from '../state'
const props = defineProps<{ kind: 'user' | 'group'; crm: boolean; label: string }>()
const choice = defineModel<string>({ required: true })
const summary = ref<Row>()
const error = ref(false)
const icons: Record<string, typeof Ban> = {
  all: props.kind === 'user' ? ContactRound : UsersRound,
  allowed: ShieldCheck,
  unknown: CircleDashed,
  unsubscribed: UserMinus,
  blocked: Ban,
  lead: UserRoundSearch,
  interested: Target,
  following: ClipboardCheck,
  won: UserCheck,
  lost: CircleMinus,
}
const buttons = computed(() => {
  const map = props.crm ? stages : consents
  const counters = props.crm ? summary.value?.stages : summary.value?.consent
  return [
    { key: '', name: '全部' + props.label, n: summary.value?.total, icon: icons.all },
    ...Object.keys(map).map((k) => ({
      key: k,
      name: map[k],
      n: counters ? counters[k] || 0 : undefined,
      icon: icons[k],
    })),
  ]
})
let request = 0
async function load() {
  const id = ++request
  try {
    const data = await api(
      base() + '/contact-summary' + query({ kind: props.kind, listed: !props.crm }),
      'GET',
      undefined,
      true,
    )
    if (id === request) {
      summary.value = data
      error.value = false
    }
  } catch {
    if (id === request) error.value = true
  }
}
listen(['contacts'], load)
</script>
<template>
  <div v-if="error" class="note amber between summary">
    名单统计更新失败
    <button class="text-link" @click="load">
      <RefreshCw :size="15" />
      重试
    </button>
  </div>
  <div v-else class="segments panel" role="group" :aria-label="crm ? '客户阶段筛选' : '联系权限筛选'">
    <button
      v-for="v in buttons"
      :key="v.key"
      :aria-pressed="choice === v.key"
      :class="v.key || 'all'"
      :aria-label="'筛选' + v.name"
      :title="v.name + ' · 当前账号全部名单，点击筛选'"
      @click="choice = choice === v.key ? '' : v.key"
    >
      <span>
        <component :is="v.icon" :size="16" />
        {{ v.name }}
      </span>
      <b class="number">{{ v.n?.toLocaleString() ?? '—' }}</b>
    </button>
  </div>
</template>
<style scoped>
.segments,
.summary {
  margin-bottom: var(--grid-gap);
}
.segments {
  display: flex;
  gap: 0;
  padding: 7px;
  overflow-x: auto;
  scrollbar-width: thin;
}
button:not(.text-link) {
  --tone: var(--primary);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  flex: 1;
  gap: 5px;
  position: relative;
  border-radius: 11px;
  padding: 11px;
  transition: background 0.18s;
}
button span {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--body);
  white-space: nowrap;
  font-size: 13px;
}
button svg {
  color: var(--tone);
  flex-shrink: 0;
}
button.allowed,
button.won {
  --tone: var(--green);
}
button.unknown,
button.following {
  --tone: var(--amber);
}
button.blocked {
  --tone: var(--danger);
}
button.unsubscribed,
button.lost {
  --tone: var(--muted);
}
button.interested {
  --tone: var(--violet);
}
button b {
  color: var(--ink);
  font-size: 22px;
  line-height: 1.3;
  letter-spacing: -0.025em;
}
button[aria-pressed='false']:hover {
  background: var(--fog);
}
button[aria-pressed='true'] {
  background: color-mix(in srgb, var(--tone) 8%, var(--card));
}
button[aria-pressed='true'] span,
button[aria-pressed='true'] b {
  color: var(--tone);
}
button[aria-pressed='true'] span {
  font-weight: 560;
}
button[aria-pressed='false'] + button[aria-pressed='false']:before {
  content: '';
  height: 45%;
  width: 1px;
  position: absolute;
  left: 0;
  top: 27%;
  background: var(--line);
}
@media (min-width: 1300px) {
  button:not(.text-link) {
    flex-direction: row;
    gap: clamp(10px, 1.3vw, 26px);
    padding-block: 18px;
  }
  button span {
    font-size: 14px;
  }
  button:not(.text-link):has(+ :nth-child(6)) {
    gap: 12px;
  }
}
@media (max-width: 720px) {
  .segments {
    padding: 5px;
    scrollbar-width: none;
  }
  button:not(.text-link) {
    padding: 9px 8px;
    gap: 2px;
  }
  button svg {
    display: none;
  }
  button span {
    font-size: 12px;
  }
  button b {
    font-size: 18px;
  }
}
</style>
