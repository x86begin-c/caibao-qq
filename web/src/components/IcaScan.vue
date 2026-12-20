<script setup lang="ts">
import {
  CircleAlert,
  CircleCheck,
  KeyRound,
  LoaderCircle,
  Monitor,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Smartphone,
} from 'lucide-vue-next'
import { type Row } from '../state'
import IcaCheck from './IcaCheck.vue'
import { useIcaLogin } from './icaLogin'

const emit = defineEmits<{ napcat: [account?: Row, expected?: string] }>()
const {
  visible,
  phase,
  method,
  localPassword,
  qq,
  locked,
  adopted,
  image,
  remaining,
  error,
  reason,
  direct,
  windowsSetup,
  serverScan,
  account,
  replace,
  valid,
  allowed,
  guarded,
  canSwitch,
  offerPassword,
  close,
  napcat,
  afterClose,
  form,
  open,
  begin,
  imageFailed,
  continueDevice,
} = useIcaLogin((a, expected) => emit('napcat', a, expected))
defineExpose({ open })
</script>

<template>
  <el-dialog
    :model-value="visible"
    width="458px"
    class="ica-scan"
    append-to-body
    title="Icalingua++ 登录"
    align-center
    :close-on-click-modal="false"
    destroy-on-close
    @close="visible && close()"
    @closed="afterClose"
  >
    <form v-if="phase === 'form'" class="stack" @submit.prevent="begin(method)">
      <p class="sub">Icalingua++ 登录后可按 QQ 号或从群内选择好友，确认后批量提交申请。</p>
      <div v-if="localPassword" role="group" aria-label="登录方式" class="ica-modes">
        <button type="button" :aria-pressed="method === 'qr'" @click="form('qr')">
          <QrCode :size="16" />
          手机扫码
        </button>
        <button type="button" :aria-pressed="method === 'password'" @click="form('password')">
          <KeyRound :size="16" />
          账号密码
        </button>
      </div>
      <div>
        <label class="field" for="ica-account">要登录的 QQ 号</label>
        <el-input
          id="ica-account"
          v-model="qq"
          size="large"
          maxlength="10"
          inputmode="numeric"
          autocomplete="off"
          :readonly="locked"
          placeholder="填写自己的 QQ 号"
          @input="adopted = false"
        />
        <p v-if="qq && !valid" class="danger">请填写有效的 QQ 号（10000 至 4294967295）。</p>
        <p class="sub" v-else-if="method === 'qr'">用这个号码的手机 QQ 扫码确认，无需密码和令牌。</p>
      </div>
      <p v-if="account?.online" class="note amber">该账号已在线。请先在账号卡片上停止接入。</p>
      <div v-else-if="replace" class="note amber">
        <p>请先退出原协议端的 QQ。新连接通过核验后将停用旧令牌，保留原账号的资料和任务。</p>
        <el-checkbox v-model="adopted">确认切换协议并启用该账号</el-checkbox>
      </div>
      <section class="ica-feature" v-if="method === 'password'">
        <ShieldCheck :size="20" />
        <div>
          <b>仅在本机 Windows 窗口输入</b>
          <p>核对 QQ 号后，在「财宝 · Icalingua++ 本机登录」窗口填写 QQ 密码。网页不接收密码。</p>
        </div>
      </section>
      <p class="sub">第三方组件会在运行财宝的设备上保存登录状态。QQ 可能要求本人验证。</p>
      <p v-if="error" role="status" class="sub">{{ error }}</p>
      <el-button
        size="large"
        native-type="submit"
        type="primary"
        :icon="method === 'password' ? Monitor : QrCode"
        :disabled="!allowed"
      >
        {{ method === 'password' ? '打开本机密码窗口' : '获取登录二维码' }}
      </el-button>
      <button v-if="!account?.online" type="button" class="alternate" @click="napcat">
        改用 NapCat 扫码登录
      </button>
    </form>
    <section v-else-if="phase === 'failed'" class="ica-failed" aria-live="polite">
      <div class="failure-head">
        <span class="failure-icon"><CircleAlert :size="23" /></span>
        <div>
          <h3>
            {{
              guarded
                ? '请在官方 QQ 中处理'
                : reason === 'expired'
                  ? '本次扫码已结束'
                  : reason === 'no_image'
                    ? '这次没能获取二维码'
                    : reason === 'credentials'
                      ? '请核对账号和密码'
                      : '暂时无法登录'
            }}
          </h3>
          <p role="alert">{{ error }}</p>
          <p v-if="direct">已自动改用 QQ 默认地址尝试一次。</p>
        </div>
      </div>
      <div v-if="offerPassword" class="password-option">
        <KeyRound :size="19" />
        <div>
          <h4>使用同一 QQ 号登录</h4>
          <p>在 Windows 本机窗口输入密码，继续使用 Icalingua++。网页不接收密码。</p>
        </div>
        <el-button type="primary" @click="begin('password')">用账号密码登录</el-button>
      </div>
      <IcaCheck
        v-if="!guarded && !['credentials', 'update', 'window'].includes(reason)"
        :reason="reason"
        :direct="direct"
        :password="method === 'password'"
      />
      <p class="switch-note" v-if="offerPassword">
        改用 NapCat 后可批量申请入群，主动加好友仍需在 QQ 内提交。
      </p>
      <div v-else-if="canSwitch" class="alternative">
        <h4>{{ serverScan ? '服务器扫码已启用' : '使用 NapCat 登录个人 QQ' }}</h4>
        <p v-if="serverScan">用手机 QQ 扫码并确认登录即可。服务器会自动完成配对。</p>
        <p v-if="windowsSetup">财宝会在本机准备组件并自动配对。首次使用请在 Windows 窗口确认来源。</p>
        <p v-if="account">切换已有账号前会再次确认。群申请能力取决于当前接入方式。</p>
      </div>
    </section>
    <div v-else class="ica-center" aria-live="polite">
      <template v-if="phase === 'prompt'">
        <span class="screen-icon"><Monitor :size="29" /></span>
        <h3>请在 Windows 窗口输入 QQ 密码</h3>
        <p>核对 QQ {{ qq }} 后，点击窗口里的「登录 QQ」。</p>
        <p>按 Alt + Tab 可切换至「财宝 · Icalingua++ 本机登录」。窗口会在 2 分钟后自动关闭。</p>
      </template>
      <template v-else-if="phase === 'authenticating'">
        <LoaderCircle class="spin" :size="32" />
        <h3>等待 QQ 确认登录</h3>
        <p>正在核对个人账号 {{ qq }} 的登录状态…</p>
      </template>
      <template v-else-if="phase === 'device'">
        <div class="row">
          <ShieldCheck :size="18" />
          <b>QQ 需要验证这台电脑</b>
        </div>
        <div class="ica-code">
          <img :src="image" alt="QQ 设备验证二维码" draggable="false" @error="imageFailed" />
        </div>
        <p>请用手机 QQ {{ qq }} 扫码，核对设备后完成验证。</p>
        <p>剩余 {{ remaining }} 秒 · 请勿转发验证二维码</p>
      </template>
      <template v-else-if="phase === 'preparing'">
        <LoaderCircle class="spin" :size="32" />
        <h3>正在连接个人 QQ</h3>
        <p v-if="direct">首次连接未成功，正在尝试 QQ 默认地址…</p>
        <p v-else>正在检查 {{ qq }} 的登录状态…</p>
      </template>
      <template v-else-if="phase === 'qr'">
        <div class="row">
          <Smartphone :size="17" />
          <b>请使用手机 QQ {{ qq }} 扫码</b>
        </div>
        <div class="ica-code">
          <img :src="image" alt="个人 QQ 登录二维码" draggable="false" @error="imageFailed" />
        </div>
        <h3>扫码后在手机上确认登录</h3>
        <p>剩余 {{ remaining }} 秒 · 请勿转发或分享二维码</p>
        <p>如遇验证，请在官方 QQ 内完成。建议使用同一网络。</p>
      </template>
      <template v-else-if="phase === 'connected'">
        <CircleCheck class="good" :size="38" />
        <h3>个人 QQ 已连接</h3>
        <p>{{ qq }} · 正在同步好友和群组，结果可在连接日志中查看。</p>
      </template>
    </div>
    <template #footer v-if="phase !== 'form'">
      <div class="actions end" :class="{ 'failure-actions': phase === 'failed' }">
        <template v-if="phase === 'failed'">
          <el-button v-if="guarded" type="primary" @click="close">知道了</el-button>
          <template v-else>
            <el-button v-if="method === 'password' || reason === 'mismatch'" @click="form(method)">
              返回登录
            </el-button>
            <el-button
              v-else
              :type="canSwitch ? 'default' : 'primary'"
              :icon="RefreshCw"
              @click="begin('qr', true)"
            >
              重新取码
            </el-button>
            <el-button
              v-if="canSwitch"
              :type="offerPassword ? 'default' : 'primary'"
              :icon="QrCode"
              @click="napcat"
            >
              {{ serverScan ? '用服务器扫码' : '用 NapCat 扫码' }}
            </el-button>
          </template>
        </template>
        <template v-else-if="phase !== 'connected'">
          <el-button @click="close">取消</el-button>
          <el-button v-if="phase === 'device'" type="primary" @click="continueDevice">
            已验证，继续登录
          </el-button>
        </template>
        <el-button v-else-if="phase === 'connected'" type="primary" @click="close">完成</el-button>
      </div>
    </template>
  </el-dialog>
</template>
<style scoped>
.ica-modes {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px;
  padding: 4px;
  background: var(--soft);
  border: 1px solid var(--line);
  border-radius: 13px;
}
.ica-modes button {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 7px;
  padding: 9px 0;
  color: var(--muted);
  cursor: pointer;
  border: 0;
  background: transparent;
  border-radius: 9px;
  font: inherit;
  font-weight: 600;
}
.ica-modes button[aria-pressed='true'] {
  box-shadow: 0 1px 5px #14204416;
  color: var(--accent);
  background: var(--el-bg-color);
}
.password-option {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 12px;
  padding: 17px;
  background: var(--pale);
  border: 1px solid color-mix(in srgb, var(--accent) 17%, transparent);
  color: var(--accent);
  border-radius: 14px;
}
.password-option .el-button {
  grid-column: 1/-1;
}
.screen-icon {
  color: var(--accent);
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  background: var(--pale);
  border-radius: 18px;
  margin-bottom: 10px;
}
.ica-failed {
  display: grid;
  gap: 18px;
  padding-top: 6px;
}
.ica-failed h3,
.ica-failed h4 {
  margin: 0;
  color: var(--ink);
}
.ica-failed h3 {
  font-size: 16px;
}
.ica-failed h4 {
  font-size: 14px;
}
.ica-failed p {
  margin: 5px 0 0;
  line-height: 1.65;
  font-size: 13px;
  color: var(--muted);
}
.ica-failed .switch-note {
  margin: 0;
  font-size: 12px;
}
.failure-head {
  display: flex;
  align-items: flex-start;
  gap: 13px;
}
.failure-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border-radius: 13px;
  background: color-mix(in srgb, var(--amber) 10%, transparent);
  color: var(--amber);
}
.alternate {
  color: var(--accent);
  font: inherit;
  cursor: pointer;
  background: none;
  border: 0;
  font-size: 13px;
  padding-block: 5px;
}
.alternate:hover {
  text-decoration: underline;
}
.failure-actions {
  display: flex;
  gap: 9px;
  flex-wrap: wrap;
}
.failure-actions .el-button {
  margin: 0;
}
@media (max-width: 480px) {
  .failure-actions .el-button {
    flex: 1 1 auto;
    padding-inline: 10px;
  }
  .ica-failed {
    gap: 14px;
  }
}
.ica-feature {
  display: flex;
  align-items: flex-start;
  gap: 13px;
  background: var(--soft);
  padding: 17px;
  border-radius: 14px;
  color: var(--accent);
}
.ica-feature svg {
  flex-shrink: 0;
}
.sub,
.ica-feature p,
.ica-center p {
  font-size: 13px;
  line-height: 1.75;
  color: var(--muted);
  margin: 5px 0 0;
}
.ica-center {
  padding: 18px 6px;
  min-height: 210px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 6px;
}
.ica-code {
  width: min(230px, 72vw);
  aspect-ratio: 1;
  background: white;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 16px;
  margin: 10px 0;
}
.ica-code img {
  image-rendering: pixelated;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.spin {
  color: var(--accent);
  animation: rotate 1.4s linear infinite;
}
@keyframes rotate {
  to {
    transform: rotate(360deg);
  }
}
</style>
