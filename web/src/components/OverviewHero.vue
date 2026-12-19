<script setup lang="ts">
import { ref, computed, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Plus, QrCode, CalendarDays, ListChecks, Send, UserRoundPlus } from 'lucide-vue-next'
import { state, isAdmin, canWrite, tickets } from '../state'
import Seascape from './Seascape.vue'
const router = useRouter()
const now = ref(new Date())
const timer = window.setInterval(() => {
  now.value = new Date()
}, 30000)
onUnmounted(() => window.clearInterval(timer))
const emit = defineEmits<{ midnight: [] }>()
const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'full', timeZone: 'Asia/Shanghai' })
const date = computed(() => dateFormat.format(now.value).replace('星期', '  星期'))
const greeting = computed(() => {
  const h = (now.value.getUTCHours() + 8) % 24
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
      <div class="date">
        <CalendarDays :size="14" />
        {{ date }}
        <i />
        全部账号
      </div>
      <h1>
        <span class="sr-only">运营概览 ·</span>
        {{ greeting }}，
        <span class="username">{{ state.user?.name }}</span>
      </h1>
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
          Icalingua++ 扫码
        </el-button>
        <template v-if="state.aid && canWrite">
          <el-button :icon="Send" class="mass" @click="router.push('/tasks?bulk=user')">
            发起群发
          </el-button>
          <el-button :icon="UserRoundPlus" @click="router.push('/groups?members=1')">
            添加群好友
          </el-button>
        </template>
        <el-button v-else :icon="ListChecks" @click="tickets()">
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
  --from: var(--mast);
  position: relative;
  overflow: hidden;
  isolation: isolate;
  color: #fff;
  background: var(--from);
  border-radius: 19px;
  border: 1px solid #ffffff0f;
  min-height: 180px;
  padding: 25px clamp(24px, 2.35vw, 42px);
  margin-bottom: 18px;
  box-shadow: 0 4px 16px -9px #10353d33;
}
.sky .seascape {
  position: absolute;
  height: auto;
  width: clamp(650px, 66%, 945px);
  right: -1px;
  top: 50%;
  transform: translateY(-47%);
  z-index: -2;
  mask-image: linear-gradient(90deg, transparent 0%, #0005 13%, #000 42%);
}
.sky:before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  pointer-events: none;
  background:
    radial-gradient(ellipse 54% 160% at 12% 120%, #08958336, transparent),
    linear-gradient(100deg, var(--from) 4%, transparent 74%);
}
.sky:after {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  pointer-events: none;
  background: radial-gradient(
    ellipse at -17% 157%,
    transparent 51%,
    #c8fff31c 51.25%,
    transparent 51.5%,
    transparent 56%,
    #c8fff30e 56.25%,
    transparent 56.5%
  );
  width: 52%;
}
.welcome {
  max-width: 100%;
  min-width: 0;
}
.date {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--caption);
  font-size: 12px;
  font-weight: 470;
  letter-spacing: 0.04em;
  white-space: pre;
}
.date i {
  height: 10px;
  width: 1px;
  background: currentColor;
  opacity: 0.48;
  margin-inline: 5px;
}
h1 {
  display: flex;
  align-items: baseline;
  white-space: nowrap;
  line-height: 1.28;
  font-size: clamp(26px, 2vw, 34px);
  font-weight: 670;
  letter-spacing: 0.015em;
  margin-top: 9px;
  max-width: min(45vw, 600px);
}
.username {
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  letter-spacing: -0.027em;
}
.actions {
  margin-top: 21px;
  gap: 10px;
}
.sky .el-button {
  height: 37px;
  padding-inline: 16px;
  border-radius: 9px;
  font-size: 13px;
  box-shadow: none;
  font-weight: 560;
}
.sky .el-button--primary {
  background: var(--cta);
  border-color: transparent;
  color: var(--mast);
}
.sky .el-button:not(.el-button--primary) {
  background: #ffffff12;
  border: 1px solid #e7fffa42;
  color: #fff;
  backdrop-filter: blur(10px);
}
.sky .el-button:hover {
  background: white;
  color: var(--mast);
  border-color: transparent;
}
.pending {
  font-size: 11px;
  font-weight: 650;
  padding: 1px 5px;
  border-radius: 6px;
  background: #ffffff35;
}
@media (min-width: 1580px) {
  .sky {
    min-height: 200px;
    padding-block: 32px;
  }
}
@media (max-width: 1180px) {
  .sky {
    min-height: 166px;
    padding: 21px 24px;
  }
  .sky .seascape {
    width: 610px;
  }
  .sky .el-button {
    padding-inline: 13px;
  }
  .sky:before {
    background: linear-gradient(90deg, var(--from) 6%, transparent 82%);
  }
}
@media (max-width: 980px) {
  .sky {
    padding: 20px;
  }
  .sky .seascape {
    width: 585px;
  }
  .sky .el-button {
    padding-inline: 12px;
  }
}
@media (max-width: 760px) {
  .sky .seascape {
    width: 555px;
    right: -46px;
  }
  .sky:before {
    background: linear-gradient(
      90deg,
      var(--from) 0%,
      color-mix(in srgb, var(--from) 65%, transparent) 34%,
      transparent 78%
    );
  }
  .sky .task {
    display: none;
  }
  .sky .el-button.mass {
    background: var(--cta);
    color: var(--mast);
    border-color: transparent;
  }
  h1 {
    font-size: 24px;
    max-width: 60vw;
  }
  .sky {
    padding: 20px;
    margin-bottom: 13px;
    min-height: 156px;
  }
}
@media (max-width: 545px) {
  .sky {
    min-height: 153px;
    border-radius: 16px;
    padding: 17px;
  }
  .sky .seascape {
    width: 520px;
    right: -73px;
    transform: translateY(-49%);
    mask-image: none;
  }
  .sky:before {
    background:
      linear-gradient(
        90deg,
        var(--from) 4%,
        color-mix(in srgb, var(--from) 82%, transparent) 32%,
        transparent 76%
      ),
      linear-gradient(0deg, #001f294d, transparent 43%);
  }
  h1 {
    font-size: 22px;
    max-width: 52vw;
    margin-top: 11px;
  }
  .date {
    font-size: 11px;
    letter-spacing: 0;
    gap: 5px;
  }
  .date i {
    margin-inline: 1px;
  }
  .actions {
    gap: 8px;
    margin-top: 21px;
  }
  .sky .el-button {
    height: 37px;
    font-size: 12px;
    padding-inline: 10px;
  }
  .sky .el-button:not(.mass):not(.el-button--primary) {
    background: #163b40aa;
  }
}
@media (max-width: 379px) {
  .sky {
    padding: 16px 12px;
    min-height: 0;
  }
  h1 {
    font-size: 20px;
  }
  .date {
    font-size: 10px;
  }
  .sky .seascape {
    right: -94px;
  }
  .sky .el-button {
    padding-inline: 8px;
  }
}
</style>
