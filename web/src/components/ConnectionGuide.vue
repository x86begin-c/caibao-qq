<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'
import { ShieldCheck, QrCode, CircleCheck, ArrowUpRight } from 'lucide-vue-next'
import { isAdmin } from '../state'
const emit = defineEmits<{ create: [] }>()
const route = useRoute()
const router = useRouter()
const steps = [
  {
    icon: QrCode,
    heading: '手机 QQ 扫码',
    note: '打开手机 QQ，点击消息页右上角的「＋」和「扫一扫」。',
    tone: 'blue',
  },
  {
    icon: ShieldCheck,
    heading: '确认个人账号',
    note: '在手机上确认登录，回到财宝核对 QQ 号和昵称。',
    tone: 'violet',
  },
  {
    icon: CircleCheck,
    heading: '自动连接',
    note: '财宝完成配置和在线核验后，即可同步好友和群组。',
    tone: 'good',
  },
]
</script>
<template>
  <section class="panel guide">
    <div class="lead">
      <h2>{{ route.path === '/accounts' ? '还没有接入 QQ 账号' : '先接入一个 QQ 账号' }}</h2>
      <p>
        {{
          isAdmin
            ? '通过你自己的 NapCat 登录个人 QQ，无需注册官方机器人。'
            : '请联系管理员接入账号，完成后可在顶部切换。'
        }}
      </p>
      <el-button
        v-if="isAdmin"
        :icon="QrCode"
        type="primary"
        @click="route.path === '/accounts' ? emit('create') : router.push('/accounts?new=1')"
      >
        扫码登录个人 QQ
      </el-button>
      <el-button
        v-else-if="route.path !== '/accounts'"
        :icon="ArrowUpRight"
        @click="router.push('/accounts')"
      >
        前往账号管理
      </el-button>
    </div>
    <ol>
      <li v-for="(step, i) in steps" :key="i">
        <span class="tile" :class="step.tone"><component :is="step.icon" :size="22" /></span>
        <div>
          <h4>{{ step.heading }}</h4>
          <p>{{ step.note }}</p>
        </div>
      </li>
    </ol>
  </section>
</template>
<style scoped>
.guide {
  display: grid;
  grid-template-columns: 0.9fr 1.1fr;
}
.lead {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  background:
    radial-gradient(ellipse at bottom right, var(--soft) 8%, transparent 75%),
    linear-gradient(120deg, var(--card), var(--pale));
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  gap: 11px;
  padding: clamp(26px, 3.6vw, 62px);
}
.lead::after,
.lead::before {
  content: '';
  position: absolute;
  z-index: -1;
  width: 300px;
  aspect-ratio: 1/1;
  right: -150px;
  bottom: -158px;
  border: 1px solid var(--el-color-primary-light-8);
  border-radius: 45%;
  transform: rotate(45deg);
}
.lead::after {
  width: 385px;
  right: -186px;
  bottom: -194px;
  transform: rotate(14deg);
}
h2 {
  font-size: 22px;
}
p {
  font-size: 13px;
  line-height: 1.75;
}
.el-button {
  margin-top: 12px;
}
ol {
  padding: 11px clamp(24px, 2.6vw, 46px);
  margin: 0;
  list-style: none;
}
li {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 22px 0;
}
li + li {
  border-top: 1px solid var(--line);
}
.tile {
  width: 46px;
  height: 46px;
  border-radius: 15px;
}
li p {
  margin-top: 5px;
}
@media (max-width: 780px) {
  .guide {
    display: flex;
    flex-direction: column;
  }
  .lead {
    padding: 28px 22px;
  }
  .lead h2 {
    font-size: 19px;
  }
  li {
    padding: 17px 0;
    gap: 14px;
  }
  ol {
    padding: 5px 20px;
  }
  .tile {
    width: 40px;
    height: 40px;
  }
  li p {
    font-size: 12px;
    margin-top: 3px;
  }
}
</style>
