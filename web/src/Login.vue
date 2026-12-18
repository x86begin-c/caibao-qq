<script setup lang="ts">
import { ref, reactive } from 'vue'
import {
  UserRound,
  LockKeyhole,
  KeyRound,
  ArrowRight,
  ShieldCheck,
  Moon,
  Sun,
  Info,
} from 'lucide-vue-next'
import Airship from './components/Airship.vue'
import { api, state, boot, warn } from './state'
const data = reactive({ name: '', password: '', code: '' })
const busy = ref(false)
async function submit() {
  if (!data.name || !data.password || (state.setup && !data.code)) return warn('请完整填写登录信息')
  busy.value = true
  try {
    await api('/login', 'POST', data)
    await boot()
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <main class="signin">
    <section class="story">
      <div class="wordmark">
        <img src="/mark.svg" />
        <strong>云桥</strong>
        <span>QQ 运营中心</span>
      </div>
      <div class="story-center">
        <Airship />
        <div class="story-copy">
          <div class="eyebrow">
            <span />
            YUNQIAO CONSOLE
          </div>
          <h2>
            让每一次沟通，
            <br />
            都能得到回应。
          </h2>
          <p>集中管理 QQ 账号、自动化任务与客户服务。</p>
        </div>
      </div>
      <div class="story-foot">
        云桥运营管理系统
        <span>v1.0</span>
      </div>
    </section>
    <section class="signin-panel">
      <button class="icon-btn toggle" title="切换外观" @click="state.dark = !state.dark">
        <Sun v-if="state.dark" />
        <Moon v-else />
      </button>
      <form @submit.prevent="submit">
        <div class="wordmark mobile-brand">
          <img src="/mark.svg" />
          <strong>云桥</strong>
          <span>QQ 运营中心</span>
        </div>
        <div class="sign-heading">
          <h1>{{ state.setup ? '创建管理员' : '欢迎回来' }}</h1>
          <p>
            {{ state.setup ? '首次使用，设置你的控制台登录信息。' : '使用你的运营账号登录云桥控制台。' }}
          </p>
        </div>
        <div v-if="state.setup" class="field">
          <label for="code">
            初始化码
            <el-popover
              placement="top"
              width="290"
              trigger="click"
              content="在服务的 data/setup-code 文件中读取。Docker 部署可执行 docker compose exec console cat /app/data/setup-code。首次创建管理员后立即失效。"
            >
              <template #reference>
                <button class="text-link" type="button">
                  <Info :size="14" />
                  如何获取
                </button>
              </template>
            </el-popover>
          </label>
          <el-input
            id="code"
            v-model="data.code"
            type="password"
            show-password
            autocomplete="one-time-code"
            placeholder="请输入一次性初始化码"
            :prefix-icon="KeyRound"
          />
        </div>
        <div class="field">
          <label for="user">用户名</label>
          <el-input
            id="user"
            v-model.trim="data.name"
            autocomplete="username"
            maxlength="64"
            :prefix-icon="UserRound"
            placeholder="请输入用户名"
          />
        </div>
        <div class="field">
          <label for="password">登录密码</label>
          <el-input
            id="password"
            v-model="data.password"
            type="password"
            show-password
            :prefix-icon="LockKeyhole"
            :autocomplete="state.setup ? 'new-password' : 'current-password'"
            :placeholder="state.setup ? '至少 10 位，含 5 种不同字符' : '请输入密码'"
          />
        </div>
        <el-button native-type="submit" type="primary" :loading="busy" class="enter">
          {{ state.setup ? '创建并进入控制台' : '登录控制台' }}
          <ArrowRight :size="18" />
        </el-button>
        <div class="secure-line">
          <ShieldCheck :size="16" />
          仅限授权运营人员访问
        </div>
      </form>
    </section>
  </main>
</template>
<style scoped>
.signin {
  min-height: 100dvh;
  display: grid;
  grid-template-columns: 1.04fr 1fr;
  background: var(--card);
}
.story {
  position: relative;
  display: flex;
  flex-direction: column;
  padding: 44px clamp(40px, 5.2vw, 110px) 36px;
  isolation: isolate;
  overflow: hidden;
  background:
    radial-gradient(ellipse at 86% 42%, #ccf4ed 0%, transparent 60%),
    linear-gradient(155deg, #f0fbf9 3%, #e0f5f1 70%, #d7f0ed);
  color: #113f42;
}
.dark .story {
  background: radial-gradient(ellipse at 70% 40%, #12453f, transparent 75%), #0f2829;
  color: #e6fffb;
}
.story-center {
  margin: auto 0;
  display: flex;
  flex-direction: column;
  padding-bottom: 5vh;
}
.airship {
  width: 125%;
  margin: -2% -12.5% -2%;
  max-height: 51vh;
  min-height: 240px;
}
.story-copy {
  padding-left: 3%;
}
.eyebrow,
.story-foot {
  display: flex;
  align-items: center;
  font-size: 11px;
  letter-spacing: 2.5px;
  font-weight: 700;
  gap: 10px;
  color: var(--primary);
}
.eyebrow span {
  width: 25px;
  height: 2px;
  background: currentColor;
}
.story h2 {
  font-size: clamp(36px, 3.4vw, 64px);
  line-height: 1.34;
  letter-spacing: 0.02em;
  margin: 18px 0 12px;
  color: inherit;
}
.story p {
  font-size: 15px;
  letter-spacing: 0.04em;
  color: inherit;
  opacity: 0.7;
}
.story-foot {
  font-size: 12px;
  font-weight: 400;
  letter-spacing: 0.06em;
  color: inherit;
  opacity: 0.55;
}
.signin-panel {
  display: grid;
  place-items: center;
  padding: 44px;
  position: relative;
}
.signin form {
  width: min(100%, 385px);
}
.toggle {
  position: absolute;
  right: 30px;
  top: 28px;
}
.sign-heading {
  margin-bottom: 36px;
}
.sign-heading h1 {
  font-size: 30px;
  letter-spacing: 0.03em;
}
.sign-heading p {
  margin-top: 10px;
  font-size: 14px;
}
.field {
  margin: 21px 0;
}
.field label {
  display: flex;
  justify-content: space-between;
  margin-bottom: 9px;
  font-size: 14px;
  font-weight: 500;
}
.field :deep(.el-input__wrapper) {
  height: 48px;
  border-radius: 10px;
  padding: 0 15px;
}
.field :deep(.el-input__prefix .el-icon) {
  margin-right: 11px;
  font-size: 18px;
}
.enter {
  width: 100%;
  margin-top: 9px;
  height: 48px;
  font-size: 15px;
  box-shadow: 0 7px 17px #00998422;
}
.enter svg {
  margin-left: 8px;
}
.secure-line {
  display: flex;
  align-items: center;
  justify-content: center;
  margin-top: 22px;
  gap: 6px;
  color: var(--muted);
  font-size: 12px;
}
.mobile-brand {
  display: none;
}
@media (max-width: 800px) {
  .signin {
    display: block;
  }
  .story {
    display: none;
  }
  .signin-panel {
    min-height: 100dvh;
    padding: calc(32px + var(--safe-t)) max(25px, var(--safe-r)) calc(32px + var(--safe-b))
      max(25px, var(--safe-l));
  }
  .mobile-brand {
    display: flex;
    margin-bottom: 55px;
  }
  .toggle {
    top: calc(18px + var(--safe-t));
    right: 18px;
  }
}
</style>
