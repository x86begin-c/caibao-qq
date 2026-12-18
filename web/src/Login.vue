<script setup lang="ts">
import { ref, reactive } from 'vue'
import { UserRound, LockKeyhole, KeyRound, ArrowRight, ShieldCheck, Info } from 'lucide-vue-next'
import Seascape from './components/Seascape.vue'
import Brand from './components/Brand.vue'
import Appearance from './components/Appearance.vue'
import { api, state, boot, warn } from './state'
const data = reactive({ name: '', password: '', code: '' })
const busy = ref(false)
async function submit() {
  if (busy.value) return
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
    <div class="vista"><Seascape wide /></div>
    <div class="sign-top">
      <Brand />
      <Appearance />
    </div>
    <div class="intro">
      <h2>财宝 QQ 运营中心</h2>
      <p>
        多账号管理
        <span />
        消息自动化
        <span />
        AI 智能客服
      </p>
    </div>
    <section class="signin-panel">
      <form @submit.prevent="submit">
        <div class="sign-heading">
          <h1>{{ state.setup ? '创建管理员' : '欢迎回来' }}</h1>
          <p>{{ state.setup ? '首次登录，请设置管理员账号和密码' : '使用运营账号登录财宝控制台' }}</p>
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
                  获取方式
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
  --side: clamp(40px, 7vw, 160px);
  display: flex;
  align-items: center;
  justify-content: flex-end;
  min-height: 100vh;
  min-height: 100dvh;
  position: relative;
  isolation: isolate;
  padding: 106px max(var(--side), calc((100vw - 1470px) / 2)) 80px var(--side);
}
.vista {
  position: absolute;
  inset: 0;
  z-index: -1;
  overflow: hidden;
  background: var(--hero-mid);
}
.dark .vista {
  background: var(--hero-mid);
}
.vista .seascape {
  width: 100%;
  height: 100%;
}
.sign-top {
  position: absolute;
  top: clamp(24px, 5vh, 55px);
  inset-inline: clamp(32px, 4.75vw, 110px);
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.sign-top :deep(.appearance) {
  background: var(--glass);
  border-color: transparent;
  box-shadow: var(--shadow);
}
.sign-top :deep(.wordmark strong) {
  font-size: 24px;
}
.intro {
  position: absolute;
  top: 23%;
  left: max(var(--side), calc((100vw - 1470px) / 2));
  color: var(--hero-ink);
}
.intro h2 {
  letter-spacing: -0.01em;
  font-size: clamp(35px, 3.35vw, 70px);
  font-weight: 750;
  line-height: 1.35;
}
.intro p {
  display: flex;
  align-items: center;
  gap: 15px;
  margin-top: 17px;
  font-size: clamp(14px, 1.11vw, 20px);
  letter-spacing: 0.065em;
  color: var(--hero-body);
}
.intro p span {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: currentColor;
  opacity: 0.55;
}
.dark .intro {
  color: #f5f9ff;
}
.dark .intro p {
  color: #bdcdeb;
}
.signin-panel {
  width: clamp(408px, 33.5vw, 500px);
  padding: clamp(32px, 3vw, 54px) clamp(34px, 3.1vw, 52px) 33px;
  background: linear-gradient(135deg, #fffffffc, #ffffffed);
  border-radius: 28px;
  border: 1px solid #ffffffc2;
  box-shadow:
    0 30px 80px -13px #0e36662b,
    0 4px 14px #26497c08;
  backdrop-filter: blur(26px);
  -webkit-backdrop-filter: blur(26px);
}
.dark .signin-panel {
  background: linear-gradient(140deg, var(--glass), var(--card));
  border-color: #a1b3e029;
  box-shadow: 0 25px 85px #0b132659;
}
.sign-heading {
  margin-bottom: 30px;
}
.sign-heading h1 {
  font-size: 29px;
  font-weight: 700;
  letter-spacing: 0.015em;
}
.sign-heading p {
  margin-top: 8px;
  font-size: 14px;
}
.field {
  margin: 19px 0;
}
.field label {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  font-weight: 550;
  font-size: 14px;
}
.field :deep(.el-input__wrapper) {
  height: 48px;
  padding: 0 15px;
  border-radius: 12px;
}
.field :deep(.el-input__inner) {
  font-size: 14px;
}
.field :deep(.el-input__prefix .el-icon) {
  margin-right: 11px;
  color: var(--muted);
  font-size: 17px;
}
.enter.el-button {
  width: 100%;
  margin-top: 10px;
  height: 49px;
  font-size: 15px;
  border-radius: 12px;
  font-weight: 600;
  background-image: var(--active-fill);
  box-shadow: 0 6px 17px -6px var(--accent-shadow);
}
.enter.el-button:hover {
  filter: brightness(1.06);
}
.enter svg {
  margin-left: 5px;
  transition: transform 0.16s;
}
.enter:hover svg {
  transform: translateX(3px);
}
.secure-line {
  display: flex;
  align-items: center;
  justify-content: center;
  margin-top: 23px;
  gap: 7px;
  color: var(--muted);
  font-size: 12px;
}
@media (min-width: 1850px) {
  .signin {
    padding-right: 10vw;
  }
  .intro {
    left: 10vw;
  }
}
@media (max-width: 1100px) {
  .signin {
    --side: 5vw;
  }
  .intro h2 {
    font-size: 32px;
  }
  .intro p {
    font-size: 13px;
    gap: 9px;
  }
}
@media (max-width: 875px) {
  .signin {
    padding: calc(clamp(200px, 30dvh, 365px) + var(--safe-t)) max(16px, var(--safe-r))
      calc(22px + var(--safe-b)) max(16px, var(--safe-l));
    align-items: flex-start;
    justify-content: center;
    background: var(--paper);
  }
  .sign-top {
    inset-inline: max(22px, var(--safe-l)) max(22px, var(--safe-r));
    top: calc(22px + var(--safe-t));
  }
  .sign-top :deep(.wordmark strong) {
    font-size: 21px;
  }
  .sign-top :deep(.wordmark img) {
    width: 33px;
    height: 33px;
  }
  .sign-top :deep(.wordmark span) {
    font-size: 12px;
  }
  .vista {
    height: calc(clamp(200px, 30dvh, 365px) + 132px + var(--safe-t));
    mask-image: linear-gradient(#000 68%, transparent 87%);
  }
  .vista .seascape {
    width: 145%;
    max-width: none;
    margin-left: -16%;
    transform: translateY(-13%);
  }
  .intro {
    display: none;
  }
  .signin-panel {
    width: min(100%, 465px);
    padding: 29px clamp(20px, 5.8vw, 40px) 25px;
    border-radius: 23px;
    background: var(--card);
    box-shadow: 0 10px 35px -12px #344b7a21;
  }
  .sign-heading {
    margin-bottom: 24px;
  }
  .sign-heading h1 {
    font-size: 25px;
  }
  .sign-heading p {
    font-size: 13px;
  }
  .field {
    margin: 16px 0;
  }
  .field :deep(.el-input__inner) {
    font-size: 16px;
  }
  .field :deep(.el-input__inner::placeholder) {
    font-size: 14px;
  }
  .secure-line {
    margin-top: 17px;
  }
}
@media (max-width: 875px) and (max-height: 745px) {
  .signin {
    padding-top: calc(162px + var(--safe-t));
  }
  .vista {
    height: calc(255px + var(--safe-t));
  }
  .vista .seascape {
    transform: translateY(-11%);
  }
  .signin-panel {
    padding-block: 23px 19px;
  }
  .sign-heading {
    margin-bottom: 18px;
  }
  .field {
    margin: 12px 0;
  }
  .field :deep(.el-input__wrapper) {
    height: 43px;
  }
}
@media (min-width: 876px) and (max-height: 790px) {
  .signin {
    padding-block: 78px 44px;
  }
  .signin-panel {
    padding-block: 27px;
  }
  .sign-heading {
    margin-bottom: 22px;
  }
  .field {
    margin: 16px 0;
  }
  .sign-top {
    top: 24px;
  }
}
@media (max-height: 520px) {
  .signin {
    padding-top: calc(85px + var(--safe-t));
  }
  .sign-top {
    top: calc(18px + var(--safe-t));
  }
}
</style>
