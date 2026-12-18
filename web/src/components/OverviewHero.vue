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
      <h1>
        <span class="sr-only">运营概览 ·</span>
        {{ greeting }}，
        <span class="username">{{ state.user?.name }}</span>
      </h1>
      <p>
        <CalendarDays :size="15" />
        {{ date }}
        <i />
        全部账号
      </p>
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
  background: linear-gradient(105deg, var(--hero-start), var(--hero-mid) 39%, var(--hero-end));
  position: relative;
  overflow: hidden;
  isolation: isolate;
  padding: 24px clamp(24px, 2.2vw, 37px);
  border-radius: 20px;
  margin-bottom: 19px;
  color: var(--hero-ink);
  border: 1px solid color-mix(in srgb, var(--hero-body) 7%, transparent);
}
.sky .seascape {
  position: absolute;
  right: 0;
  top: -4%;
  height: 109%;
  width: auto;
  aspect-ratio: 1450/475;
  z-index: -1;
  mask-image: linear-gradient(90deg, transparent, #00000024 11%, #000000ac 26%, #000 43%);
}
.welcome {
  min-width: 0;
  max-width: 70%;
}
h1 {
  max-width: clamp(310px, 38vw, 650px);
}
h1 {
  display: flex;
  align-items: baseline;
  white-space: nowrap;
  letter-spacing: 0.005em;
  font-size: 27px;
  font-weight: 700;
  line-height: 1.38;
}
.username {
  font-weight: 680;
  overflow: hidden;
  text-overflow: ellipsis;
  letter-spacing: -0.018em;
}
.sky p {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--hero-body);
  font-size: 13px;
  white-space: pre;
  margin-top: 6px;
}
p i {
  height: 11px;
  width: 1px;
  background: currentColor;
  opacity: 0.38;
  margin-inline: 5px;
}
.actions {
  margin-top: 19px;
  gap: 11px;
}
.el-button {
  height: 36px;
  padding-inline: 16px;
}
.el-button:not(.el-button--primary) {
  background: var(--glass);
  color: var(--hero-ink);
  border-color: transparent;
  box-shadow: 0 2px 5px #21427a0b;
}
.el-button:not(.el-button--primary):hover {
  border-color: var(--el-color-primary-light-7);
  color: var(--primary);
}
.pending {
  border-radius: 9px;
  line-height: 18px;
  font-weight: 650;
  background: var(--soft);
  color: var(--primary);
  font-size: 11px;
  padding-inline: 5px;
}
@media (min-width: 1300px) {
  .sky .seascape {
    height: 123%;
    top: -13%;
  }
}
@media (min-width: 1620px) {
  .sky {
    padding-block: 30px;
  }
  .sky .seascape {
    height: 131%;
    top: -19%;
  }
}
@media (max-width: 1160px) {
  .sky {
    padding: 22px 24px;
  }
  .sky .seascape {
    height: 103%;
    top: 0;
  }
}
@media (max-width: 840px) {
  .sky {
    padding: 19px 20px;
  }
  .sky .seascape {
    mask-image: linear-gradient(90deg, transparent 11%, #000 58%);
  }
}
@media (max-width: 720px) {
  .sky {
    padding: 19px 17px 17px;
    border-radius: 17px;
    margin-bottom: 13px;
  }
  .sky .seascape {
    right: -62px;
    top: 0;
    height: 106%;
    mask-image: linear-gradient(90deg, transparent 23%, #000 74%);
  }
  .welcome {
    max-width: 100%;
  }
  .task {
    display: none;
  }
  .sky .el-button.mass {
    background: var(--active-fill);
    color: white;
    box-shadow: 0 3px 8px var(--accent-shadow);
  }
  .sky .el-button.mass:hover {
    color: white;
  }
  .sky h1 {
    max-width: 57vw;
    font-size: 22px;
  }
  .sky p {
    font-size: 11px;
    gap: 4px;
  }
  .sky p svg {
    width: 13px;
  }
  .sky p i {
    margin-inline: 3px;
  }
  .actions {
    gap: 8px;
    margin-top: 18px;
  }
  .el-button {
    font-size: 12px;
    height: 37px;
    padding-inline: 12px;
  }
}
@media (max-width: 520px) {
  .sky .seascape {
    right: -87px;
    top: 0;
    height: 100%;
    mask-image: linear-gradient(90deg, transparent 40%, #000 64%);
  }
  .sky h1 {
    max-width: 54vw;
    font-size: 21px;
  }
  .sky p {
    font-weight: 500;
  }
}
@media (max-width: 380px) {
  .sky {
    padding-inline: 13px;
  }
  .sky .seascape {
    right: -109px;
    top: 0;
    height: 100%;
    mask-image: linear-gradient(90deg, transparent 41%, #000 68%);
  }
  .sky h1 {
    max-width: 55vw;
    font-size: 19px;
  }
  .el-button {
    padding-inline: 9px;
  }
  .sky p {
    font-size: 10px;
  }
  .sky .actions .el-button:not(.el-button--primary) {
    background-color: var(--card);
  }
  .sky .actions {
    gap: 6px;
  }
}
</style>
