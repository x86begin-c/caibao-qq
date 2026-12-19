<script setup lang="ts">
import { ref, reactive, computed } from 'vue'
import {
  UserRound,
  LockKeyhole,
  KeyRound,
  ArrowRight,
  ShieldCheck,
  Info,
  Circle,
  Check,
  CircleAlert,
  Copy,
} from 'lucide-vue-next'
import Seascape from './components/Seascape.vue'
import Brand from './components/Brand.vue'
import Appearance from './components/Appearance.vue'
import { api, state, boot, copy } from './state'
const data = reactive({ name: '', password: '', code: '' })
const busy = ref(false),
  error = ref(''),
  caps = ref(false)
const lengthOK = computed(() => Array.from(data.password.trim()).length >= 10)
const varietyOK = computed(() => new Set(data.password).size >= 5)
const docker = 'docker compose exec console cat /app/data/setup-code'
function trackCaps(e: KeyboardEvent) {
  caps.value = e.getModifierState('CapsLock')
}
async function submit() {
  if (busy.value) return
  error.value = ''
  if (!data.name || !data.password || (state.setup && !data.code)) {
    error.value = '请完整填写登录信息'
    return
  }
  if (state.setup && (!lengthOK.value || !varietyOK.value)) {
    error.value = '密码至少 10 位，需要包含 5 个不同字符'
    return
  }
  busy.value = true
  try {
    await api('/login', 'POST', data, true)
    data.password = data.code = ''
    await boot()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '登录失败，请重试'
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
      <form @submit.prevent="submit" @input="error = ''" :aria-busy="busy">
        <div class="sign-heading">
          <h1>{{ state.setup ? '创建管理员' : '欢迎回来' }}</h1>
          <p>{{ state.setup ? '首次登录，请设置管理员账号和密码' : '使用运营账号登录财宝控制台' }}</p>
        </div>
        <div v-if="state.setup" class="field">
          <label for="code">
            初始化码
            <el-popover
              placement="bottom-end"
              width="min(330px, calc(100vw - 36px))"
              trigger="click"
              popper-class="setup-help"
            >
              <div class="setup-instructions">
                <b>一次性初始化码</b>
                <p>
                  查看首次启动财宝的窗口，或在服务器的
                  <code>data/setup-code</code>
                  文件中读取。创建管理员后自动失效。
                </p>
                <p>通过 Docker Compose 部署时，在项目目录运行以下命令。</p>
                <button class="copy-command" type="button" title="复制命令" @click="copy(docker)">
                  <code>{{ docker }}</code>
                  <Copy :size="15" />
                </button>
              </div>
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
            maxlength="128"
            autocapitalize="none"
            :spellcheck="false"
            :prefix-icon="KeyRound"
          />
        </div>
        <div class="field">
          <label for="user">用户名</label>
          <el-input
            id="user"
            v-model.trim="data.name"
            autocomplete="username"
            autocapitalize="none"
            :spellcheck="false"
            maxlength="64"
            :prefix-icon="UserRound"
            placeholder="请输入用户名"
          />
        </div>
        <div class="field">
          <label for="password">登录密码</label>
          <el-input
            id="password"
            maxlength="128"
            @keyup="trackCaps"
            @keydown="trackCaps"
            @blur="caps = false"
            v-model="data.password"
            type="password"
            show-password
            :prefix-icon="LockKeyhole"
            :autocomplete="state.setup ? 'new-password' : 'current-password'"
            :placeholder="state.setup ? '设置管理员密码' : '请输入密码'"
          />
        </div>
        <div v-if="state.setup" class="rules">
          <span :class="{ good: lengthOK }">
            <Check v-if="lengthOK" :size="14" />
            <Circle v-else :size="10" />
            至少 10 位
          </span>
          <span :class="{ good: varietyOK }">
            <Check v-if="varietyOK" :size="14" />
            <Circle v-else :size="10" />
            包含 5 个不同字符
          </span>
        </div>
        <p v-if="caps" class="warn compact-line">
          <Info :size="15" />
          大写锁定已开启
        </p>
        <p v-if="error" role="alert" class="bad compact-line">
          <CircleAlert :size="16" />
          {{ error }}
        </p>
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
  --edge: clamp(16px, 1.8vw, 36px);
  --inset: clamp(36px, 4vw, 82px);
  display: grid;
  position: relative;
  grid-template-columns: minmax(0, 1.06fr) minmax(480px, 1fr);
  min-height: 100vh;
  min-height: 100dvh;
  background: var(--card);
  padding: var(--edge);
}
.vista {
  border-radius: 28px;
  position: relative;
  overflow: hidden;
  isolation: isolate;
  min-height: 610px;
  container-type: size;
  color: var(--hero-ink);
  background: var(--hero-mid);
}
.vista :deep(.seascape) {
  z-index: -2;
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 100%;
  height: 100%;
  width: min(100%, 99cqh);
  height: min(100%, 165cqw);
  overflow: visible;
}
.vista:after {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  background:
    linear-gradient(158deg, var(--hero-start), transparent 68%),
    linear-gradient(180deg, var(--hero-start) 0, transparent 59%);
}
.sign-top {
  position: absolute;
  top: calc(var(--edge) + 34px);
  inset-inline: calc(var(--edge) + var(--inset)) calc(var(--edge) + 2vw);
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.sign-top :deep(.wordmark) {
  color: var(--hero-ink);
  gap: 12px;
}
.sign-top :deep(.wordmark strong) {
  font-size: 24px;
}
.sign-top :deep(.wordmark span) {
  display: none;
}
.sign-top :deep(.wordmark img) {
  width: 42px;
  height: 42px;
}
.intro {
  position: absolute;
  top: 22%;
  left: var(--inset);
}
.intro h2 {
  font-size: clamp(34px, 3.65vw, 68px);
  letter-spacing: -0.03em;
  font-weight: 710;
}
.intro p {
  margin-top: 12px;
  color: var(--hero-body);
  display: flex;
  gap: 15px;
  align-items: center;
  font-size: clamp(14px, 1.1vw, 18px);
  letter-spacing: 0.035em;
}
.intro span {
  width: 4px;
  height: 4px;
  border-radius: 100%;
  background: currentColor;
  opacity: 0.55;
}
.signin-panel {
  display: grid;
  place-items: center;
  padding: 90px 32px 54px;
}
form {
  width: min(100%, 395px);
  line-height: 1.5;
}
.sign-heading {
  margin-bottom: 33px;
}
.sign-heading h1 {
  font-size: 30px;
  letter-spacing: 0.015em;
  font-weight: 720;
}
.sign-heading p {
  margin-top: 8px;
  font-size: 14px;
}
.field + .field {
  margin-top: 20px;
}
.field label,
.rules,
.compact-line,
.rules span,
.secure-line {
  display: flex;
  align-items: center;
  gap: 6px;
}
.field label {
  justify-content: space-between;
  font-weight: 560;
  font-size: 14px;
  margin-bottom: 9px;
}
.field :deep(.el-input__wrapper) {
  height: 48px;
  padding-inline: 15px;
  background: var(--card);
  border-radius: 11px;
  box-shadow:
    inset 0 0 0 1px var(--stroke),
    0 1px 2px #0b254303;
}
.field :deep(.el-input__wrapper:hover) {
  box-shadow: inset 0 0 0 1px var(--faint);
}
.field :deep(.el-input__wrapper.is-focus) {
  box-shadow:
    inset 0 0 0 1px var(--primary),
    0 0 0 4px var(--focus);
}
.field :deep(.el-input__inner) {
  height: 100%;
  font-size: 15px;
  color: var(--ink);
}
.field :deep(.el-input__prefix-inner .el-icon) {
  margin-right: 11px;
  color: var(--muted);
  font-size: 18px;
}
.rules {
  color: var(--muted);
  font-size: 12px;
  margin-top: 10px;
  gap: 14px;
  flex-wrap: wrap;
}
.rules .good {
  font-weight: 550;
}
.rules span svg {
  width: 14px;
}
.compact-line {
  font-size: 13px;
  margin-top: 12px;
}
.compact-line svg {
  flex-shrink: 0;
}
.enter {
  width: 100%;
  margin-top: 27px;
  height: 48px;
  border-radius: 11px;
  font-size: 15px;
  font-weight: 610;
}
.enter :deep(span) {
  gap: 12px;
}
.enter svg {
  transition: transform 0.18s;
}
.enter:hover svg {
  transform: translateX(4px);
}
.secure-line {
  justify-content: center;
  font-size: 13px;
  color: var(--muted);
  margin-top: 22px;
}
.setup-instructions p {
  margin-top: 8px;
  line-height: 1.8;
  font-size: 13px;
  color: var(--body);
}
.copy-command {
  margin-top: 7px;
  display: flex;
  align-items: center;
  text-align: left;
  gap: 8px;
  background: var(--fog);
  color: var(--primary);
  padding: 10px;
  border-radius: var(--control-radius);
}
@media (max-width: 980px) {
  .signin {
    --inset: 26px;
    grid-template-columns: minmax(0, 1fr) minmax(392px, 1.06fr);
  }
  .signin-panel {
    padding-inline: 26px 12px;
  }
  .intro p {
    gap: 8px;
    font-size: 13px;
  }
  .intro {
    top: 24%;
  }
}
@media (max-width: 760px) {
  .signin {
    display: block;
    padding: 0;
    background: var(--hero-start);
    --banner: calc(clamp(174px, 26svh, 290px) + var(--safe-t));
  }
  .sign-top {
    inset-inline: max(22px, var(--safe-l)) max(20px, var(--safe-r));
    top: calc(var(--safe-t) + 20px);
  }
  .sign-top :deep(.wordmark) {
    gap: 9px;
  }
  .sign-top :deep(.wordmark strong) {
    font-size: 21px;
  }
  .sign-top :deep(.wordmark img) {
    width: 35px;
    height: 35px;
  }
  .sign-top :deep(.appearance) {
    background: var(--glass);
    border-color: transparent;
  }
  .vista {
    min-height: 0;
    height: var(--banner);
    border-radius: 0;
  }
  .vista :deep(.seascape) {
    height: calc(var(--banner) * 2.12);
    width: calc(var(--banner) * 1.75);
    left: 54%;
  }
  .vista:after {
    background: linear-gradient(136deg, var(--hero-start) 1%, transparent 59%);
  }
  .intro {
    display: none;
  }
  .signin-panel {
    position: relative;
    min-height: calc(100dvh - var(--banner) + 24px);
    margin-top: -24px;
    border-radius: 25px 25px 0 0;
    align-items: start;
    background: var(--card);
    padding: clamp(24px, 4svh, 52px) max(24px, var(--safe-r)) max(22px, var(--safe-b))
      max(24px, var(--safe-l));
  }
  .sign-heading h1 {
    font-size: 25px;
  }
  .sign-heading {
    margin-bottom: 24px;
  }
  .sign-heading p {
    font-size: 13px;
  }
  .field :deep(.el-input__inner) {
    font-size: 16px;
  }
  .field :deep(.el-input__wrapper) {
    height: 46px;
  }
  .field + .field {
    margin-top: 17px;
  }
  .enter {
    margin-top: 23px;
  }
  .secure-line {
    margin-top: 18px;
  }
}
@media (max-height: 740px) and (max-width: 760px) {
  .signin {
    --banner: calc(148px + var(--safe-t));
  }
  .vista :deep(.seascape) {
    height: calc(var(--banner) * 1.92);
    width: calc(var(--banner) * 1.58);
    left: 56%;
  }
  .sign-top {
    top: calc(var(--safe-t) + 12px);
  }
  .signin-panel {
    padding-top: 20px;
  }
  .sign-heading {
    margin-bottom: 16px;
  }
  .field + .field {
    margin-top: 13px;
  }
  .field label {
    margin-bottom: 6px;
  }
}
</style>
