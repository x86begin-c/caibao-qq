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
    <div class="vista">
      <Seascape wide />
      <div class="intro">
        <h2>QQ 运营中心</h2>
        <p>
          多账号管理
          <span />
          消息自动化
          <span />
          AI 智能客服
        </p>
      </div>
    </div>
    <div class="sign-top">
      <Brand />
      <Appearance />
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
  --gutter: clamp(22px, 2.2vw, 48px);
  --sign-inset: clamp(38px, 4.3vw, 104px);
  display: grid;
  position: relative;
  min-height: 100vh;
  min-height: 100dvh;
  isolation: isolate;
  grid-template-columns: minmax(0, 1.15fr) minmax(440px, 1fr);
  padding: var(--gutter);
  background: var(--card);
}
.vista {
  position: relative;
  border-radius: 28px;
  overflow: hidden;
  isolation: isolate;
  background: var(--mast);
  min-height: 625px;
}
.vista .seascape {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  z-index: -2;
}
.vista:before {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, var(--mast), transparent 60%);
  z-index: -1;
}
.sign-top {
  position: absolute;
  top: calc(var(--gutter) + var(--sign-inset) * 0.68);
  inset-inline: calc(var(--gutter) + var(--sign-inset)) calc(var(--gutter) + 2vw);
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.sign-top :deep(.wordmark) {
  color: white;
}
.sign-top :deep(.wordmark img) {
  background: #ffffff15;
  box-shadow: 0 0 0 1px #ffffff40;
  border-radius: 11px;
}
.sign-top :deep(.wordmark span) {
  color: var(--caption);
}
.intro {
  position: absolute;
  top: 23%;
  left: var(--sign-inset);
  color: white;
  max-width: 90%;
}
.intro h2 {
  font-size: clamp(36px, 3.25vw, 72px);
  font-weight: 660;
  letter-spacing: 0.007em;
  line-height: 1.3;
}
.intro p {
  display: flex;
  align-items: center;
  font-size: clamp(14px, 1.05vw, 20px);
  gap: 16px;
  letter-spacing: 0.06em;
  margin-top: 16px;
  color: var(--caption);
}
.intro p span {
  display: block;
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: currentColor;
}
.signin-panel {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 88px 40px 55px;
}
.signin-panel form {
  width: clamp(352px, 27.5vw, 456px);
  max-width: 100%;
  margin-inline: auto;
}
.sign-heading {
  margin-bottom: 32px;
}
.sign-heading h1 {
  font-size: clamp(28px, 2.15vw, 35px);
  line-height: 1.45;
  letter-spacing: 0.02em;
  font-weight: 680;
}
.sign-heading p {
  margin-top: 9px;
  color: var(--muted);
  font-size: 14px;
}
.field {
  margin: 22px 0;
}
.field label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
  font-weight: 550;
  margin-bottom: 9px;
}
.field :deep(.el-input__wrapper) {
  height: 49px;
  padding: 0 16px;
  border-radius: 11px;
  background: var(--card);
}
.field :deep(.el-input__inner) {
  font-size: 14px;
}
.field :deep(.el-input__prefix .el-icon) {
  margin-right: 12px;
  color: var(--muted);
  font-size: 17px;
}
.enter.el-button {
  margin-top: 10px;
  width: 100%;
  height: 49px;
  border-radius: 11px;
  background-image: var(--active-fill);
  box-shadow: 0 7px 15px -8px var(--accent-shadow);
  font-size: 15px;
  font-weight: 580;
}
.enter.el-button:hover {
  filter: brightness(1.06);
}
.enter svg {
  margin-left: 5px;
  transition: transform 0.18s;
}
.enter:hover svg {
  transform: translateX(4px);
}
.secure-line {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  margin-top: 25px;
  color: var(--muted);
  font-size: 12px;
}
@media (max-width: 1030px) {
  .signin {
    grid-template-columns: minmax(0, 1fr) minmax(415px, 1fr);
  }
  .signin-panel {
    padding-inline: 34px 16px;
  }
  .intro p {
    gap: 9px;
    font-size: 13px;
  }
  .intro h2 {
    font-size: 33px;
  }
}
@media (max-width: 875px) {
  .signin {
    display: block;
    padding: 0;
    --gutter: max(23px, var(--safe-l));
    --mast-tall: calc(clamp(194px, 30dvh, 310px) + var(--safe-t));
  }
  .sign-top {
    top: calc(23px + var(--safe-t));
    inset-inline: var(--gutter) max(22px, var(--safe-r));
  }
  .sign-top :deep(.wordmark strong) {
    font-size: 21px;
  }
  .sign-top :deep(.wordmark img) {
    width: 32px;
    height: 32px;
  }
  .sign-top :deep(.appearance) {
    background: var(--glass);
    border-color: transparent;
    box-shadow: var(--shadow);
  }
  .vista {
    height: calc(var(--mast-tall) + 30px);
    min-height: 0;
    border-radius: 0;
  }
  .vista .seascape {
    top: auto;
    left: auto;
    right: -7%;
    bottom: 30px;
    width: max(108%, 520px);
    height: max(100%, 55vw, 288px);
  }
  .vista:before {
    background:
      linear-gradient(#071d2ca6, transparent 70%), linear-gradient(90deg, #071c2e6b, transparent 76%);
  }
  .intro {
    display: none;
  }
  .signin-panel {
    position: relative;
    background: var(--card);
    border-radius: 25px 25px 0 0;
    z-index: 1;
    margin-top: -31px;
    padding: 32px max(var(--gutter), var(--safe-r)) calc(20px + var(--safe-b));
  }
  .signin-panel form {
    width: min(100%, 455px);
  }
  .sign-heading {
    margin-bottom: 24px;
  }
  .sign-heading h1 {
    font-size: 26px;
  }
  .sign-heading p {
    font-size: 13px;
    margin-top: 6px;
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
    margin-top: 18px;
  }
}
@media (max-width: 875px) and (max-height: 745px) {
  .signin {
    --mast-tall: calc(157px + var(--safe-t));
  }
  .signin-panel {
    padding-top: 21px;
  }
  .sign-heading {
    margin-bottom: 15px;
  }
  .field {
    margin: 11px 0;
  }
  .field :deep(.el-input__wrapper) {
    height: 43px;
  }
  .field label {
    margin-bottom: 6px;
  }
  .enter.el-button {
    height: 46px;
    margin-top: 8px;
  }
  .sign-top {
    top: calc(15px + var(--safe-t));
  }
}
@media (max-height: 510px) and (max-width: 875px) {
  .signin {
    --mast-tall: calc(72px + var(--safe-t));
  }
  .sign-top {
    top: calc(10px + var(--safe-t));
  }
  .vista .seascape {
    display: none;
  }
  .signin-panel {
    padding-top: 18px;
  }
  .sign-heading h1 {
    font-size: 20px;
  }
  .sign-heading p {
    display: none;
  }
}
</style>
