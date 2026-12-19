<script setup lang="ts">
import { ref, computed, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Plus,
  QrCode,
  CalendarDays,
  ListChecks,
  Send,
  UserRoundPlus,
  ChevronDown,
  Check,
} from 'lucide-vue-next'
import { state, isAdmin, canWrite, tickets, selected, nameOf } from '../state'
import Seascape from './Seascape.vue'
const router = useRouter()
const scope = defineModel<number>({ required: true })
const now = ref(new Date())
const timer = window.setInterval(() => {
  now.value = new Date()
}, 30000)
onUnmounted(() => window.clearInterval(timer))
const emit = defineEmits<{ midnight: [] }>()
const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'full', timeZone: 'Asia/Shanghai' })
const date = computed(() => dateFormat.format(now.value).replace('星期', '  星期'))
const hour = computed(() => (now.value.getUTCHours() + 8) % 24)
const night = computed(() => hour.value < 5 || hour.value >= 18)
const greeting = computed(() => {
  const h = hour.value
  return h < 5 || h >= 18
    ? '晚上好'
    : h < 9
      ? '早上好'
      : h < 12
        ? '上午好'
        : h < 14
          ? '中午好'
          : '下午好'
})
watch(date, () => emit('midnight'))
</script>
<template>
  <section class="heading sky">
    <Seascape />
    <div class="welcome">
      <h1>
        <span class="sr-only">运营概览 ·</span>
        <span class="greeting">{{ greeting }}，</span>
        <span class="username">{{ state.user?.name }}</span>
        <svg v-if="night" aria-hidden="true" width="26" height="26" viewBox="0 0 28 28">
          <path d="M22 19A11 11 0 0 1 8 4a11.7 11.7 0 1 0 14 15" fill="#ffb133" />
          <path d="M22 19A11 11 0 0 1 8 4C3 16 12 24 22 19" fill="#ffda61" />
          <path
            d="M20 1q0 6 5 6-5 0-5 6 0-6-5-6 5 0 5-6M13 9q0 3 3 3-3 0-3 3 0-3-3-3 3 0 3-3"
            fill="#fb962b"
          />
        </svg>
        <svg v-else aria-hidden="true" width="26" height="26" viewBox="0 0 28 28">
          <defs>
            <linearGradient id="golden" x2="0" y2="1">
              <stop stop-color="#ffde60" />
              <stop offset="1" stop-color="#ff9628" />
            </linearGradient>
          </defs>
          <circle cx="14" cy="14" r="8.2" fill="url(#golden)" />
          <path
            v-for="i in 8"
            :key="i"
            d="M14 1.5v2"
            stroke="#ffaa26"
            stroke-width="2.2"
            stroke-linecap="round"
            :transform="`rotate(${i * 45} 14 14)`"
          />
        </svg>
      </h1>
      <div class="date">
        <CalendarDays :size="14" />
        <span class="full-date">{{ date }}</span>
        <span class="month-date">{{ date.slice(date.indexOf('年') + 1) }}</span>
        <i />
        <el-dropdown v-if="selected" trigger="click" @command="(v: number) => (scope = v)">
          <button aria-label="切换概览统计范围" class="choose-scope">
            {{ scope ? '当前账号' : '全部账号' }}
            <ChevronDown :size="14" />
          </button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item :command="0">
                <span class="flex">全部账号</span>
                <Check v-if="!scope" :size="15" />
              </el-dropdown-item>
              <el-dropdown-item :command="state.aid">
                <span class="flex clamp">当前账号 · {{ nameOf(selected) }}</span>
                <Check v-if="scope" :size="15" />
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <span v-else>全部账号</span>
      </div>
      <div class="actions">
        <el-button
          type="primary"
          :icon="state.aid ? Plus : QrCode"
          :class="{ task: state.aid }"
          v-if="canWrite && (state.aid || isAdmin)"
          @click="router.push(state.aid ? '/tasks?new=1' : '/accounts?new=1')"
        >
          {{ state.aid ? '新建任务' : '扫码登录 QQ' }}
        </el-button>
        <el-button
          v-if="isAdmin && !state.aid"
          :icon="QrCode"
          @click="router.push('/accounts?new=icalingua')"
        >
          Icalingua++ 登录
        </el-button>
        <template v-if="state.aid && canWrite">
          <el-button :icon="Send" class="mass" @click="router.push('/tasks?bulk=user')">
            发起群发
          </el-button>
          <el-button :icon="UserRoundPlus" @click="router.push('/groups?members=1')">
            添加群好友
          </el-button>
        </template>
        <el-button v-else-if="state.aid || !isAdmin" :icon="ListChecks" @click="tickets()">
          待办中心
          <span v-if="state.pending" class="pending">
            {{ state.pending > 99 ? '99+' : state.pending }}
          </span>
        </el-button>
      </div>
    </div>
  </section>
</template>
<style scoped>
.sky {
  --sky-left: color-mix(in srgb, var(--hero-start) 83%, var(--card));
  position: relative;
  isolation: isolate;
  display: flex;
  align-items: center;
  margin: 0 0 var(--grid-gap);
  padding: 20px clamp(24px, 2.2vw, 38px);
  background: var(--sky-left);
  overflow: hidden;
  border-radius: calc(var(--radius) + 2px);
  color: var(--hero-ink);
  box-shadow: var(--shadow);
  min-height: 158px;
}
.sky :deep(.seascape) {
  position: absolute;
  z-index: -2;
  height: 100%;
  inset: 0 0 0 auto;
  width: auto;
  min-width: 52%;
  mask-image: linear-gradient(90deg, transparent 0%, transparent 22%, #000 49%);
  overflow: visible;
}
.sky:before {
  content: '';
  position: absolute;
  z-index: -1;
  inset: 0;
  background: linear-gradient(
    100deg,
    var(--sky-left) 10%,
    color-mix(in srgb, var(--sky-left) 92%, transparent) 31%,
    transparent 68%
  );
}
.sky:after {
  content: '';
  position: absolute;
  pointer-events: none;
  inset: 0;
  border-radius: inherit;
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--primary) 8%, transparent);
}
.welcome {
  min-width: 0;
  max-width: 58%;
}
h1 {
  display: flex;
  align-items: center;
  font-size: clamp(24px, 1.85vw, 31px);
  letter-spacing: -0.025em;
  line-height: 1.35;
  font-weight: 700;
}
.greeting,
h1 svg {
  flex: none;
}
h1 svg {
  margin-left: 12px;
}
.username {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.date,
.choose-scope {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--hero-body);
  font-size: 13px;
}
.date {
  height: 26px;
  margin-top: 3px;
  font-variant-numeric: tabular-nums;
}
.date i {
  height: 11px;
  width: 1px;
  background: currentColor;
  opacity: 0.3;
  margin: 0 5px;
}
.choose-scope {
  gap: 4px;
  font-weight: 500;
  height: 28px;
  padding-inline: 4px;
  margin-inline: -4px;
}
.choose-scope:hover {
  color: var(--primary);
}
.actions {
  margin-top: 16px;
  gap: 10px;
}
.actions :deep(.el-button) {
  height: 37px;
  padding-inline: 16px;
  font-weight: 550;
}
.actions :deep(.el-button:not(.el-button--primary)) {
  background: color-mix(in srgb, var(--card) 88%, transparent);
  color: var(--hero-ink);
  border-color: color-mix(in srgb, var(--hero-ink) 9%, transparent);
  box-shadow: 0 2px 3px #18468508;
}
.actions :deep(.el-button:not(.el-button--primary):hover) {
  background: var(--card);
  color: var(--primary);
  border-color: var(--el-color-primary-light-7);
}
.pending {
  margin-left: 4px;
  font-size: 12px;
  color: var(--primary);
}
@media (min-width: 1640px) {
  .sky {
    min-height: 168px;
  }
  .sky :deep(.seascape) {
    right: 4%;
  }
}
@media (max-width: 1160px) {
  .sky {
    padding: 18px 23px;
    min-height: 149px;
  }
  .sky :deep(.seascape) {
    right: -4%;
  }
  .sky:before {
    background: linear-gradient(
      100deg,
      var(--sky-left) 20%,
      color-mix(in srgb, var(--sky-left) 86%, transparent) 40%,
      transparent 73%
    );
  }
}
@media (max-width: 720px) {
  .sky {
    padding: 17px 17px 16px;
    min-height: 143px;
  }
  .sky :deep(.seascape) {
    right: calc(23% - 166px);
    height: 89%;
    top: auto;
    bottom: -2%;
  }
  .sky:before {
    background: linear-gradient(
      104deg,
      var(--sky-left) 0%,
      color-mix(in srgb, var(--sky-left) 76%, transparent) 36%,
      transparent 68%
    );
  }
  h1 {
    font-size: 22px;
  }
  h1 svg {
    width: 21px;
    height: 21px;
    margin-left: 7px;
  }
  .date {
    font-size: 12px;
    margin-top: 4px;
    gap: 6px;
  }
  .date i {
    margin-inline: 3px;
  }
  .choose-scope {
    height: 34px;
    font-size: 12px;
    gap: 2px;
  }
  .welcome {
    max-width: 100%;
  }
  .username {
    max-width: 35vw;
  }
  .actions .task {
    display: none;
  }
  .actions {
    margin-top: 15px;
    gap: 8px;
  }
  .actions :deep(.el-button) {
    min-height: 38px;
    height: 38px;
    padding: 9px 13px;
    font-size: 13px;
  }
  .actions :deep(.el-button.mass) {
    color: white;
    background: var(--active-fill);
    border-color: transparent;
    box-shadow: 0 2px 6px var(--accent-shadow);
  }
}
.month-date {
  display: none;
}
@media (max-width: 540px) {
  .full-date {
    display: none;
  }
  .month-date {
    display: inline;
  }
  .sky :deep(.seascape) {
    right: calc(19% - 117px);
    height: 67%;
    bottom: 14%;
    mask-image:
      linear-gradient(90deg, transparent 22%, #000 49%), linear-gradient(#000 84%, transparent 100%);
    mask-composite: intersect;
  }
  .sky:before {
    background: linear-gradient(
      100deg,
      var(--sky-left) 3%,
      color-mix(in srgb, var(--sky-left) 87%, transparent) 43%,
      transparent 66%
    );
  }
}
@media (max-width: 380px) {
  .sky {
    padding: 14px;
    min-height: 132px;
  }
  .sky :deep(.seascape) {
    height: 61%;
    right: calc(16% - 99px);
    bottom: 17%;
  }
  h1 {
    font-size: 20px;
  }
  .date {
    font-size: 11px;
  }
  .date > svg {
    display: none;
  }
  .actions :deep(.el-button) {
    padding-inline: 9px;
    font-size: 12px;
  }
}
</style>
