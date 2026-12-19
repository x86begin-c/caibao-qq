<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import {
  CircleAlert,
  CircleCheck,
  LoaderCircle,
  QrCode,
  RefreshCw,
  Smartphone,
  UsersRound,
} from 'lucide-vue-next'
import { api, choose, loadAccounts, state, type Row } from '../state'
import IcaCheck from './IcaCheck.vue'

const emit = defineEmits<{ napcat: [account?: Row, expected?: string] }>()

type Phase = 'form' | 'preparing' | 'qr' | 'connected' | 'failed'
const visible = ref(false),
  phase = ref<Phase>('form'),
  qq = ref(''),
  locked = ref(false)
const image = ref(''),
  remaining = ref(0),
  error = ref(''),
  adopted = ref(false)
const reason = ref(''),
  direct = ref(false),
  windowsSetup = ref(false)
const canSwitch = computed(
  () => !account.value?.online && !['verify', 'mismatch', 'expired'].includes(reason.value),
)
const account = computed(() => state.accounts.find((a) => a.qq === qq.value))
const replace = computed(() => Boolean(account.value && account.value.protocol !== 'icalingua'))
const valid = computed(() => /^[1-9]\d{4,9}$/.test(qq.value) && Number(qq.value) <= 4294967295)
let release: Promise<unknown> = Promise.resolve()
let scan = '',
  generation = 0,
  timer = 0
function cancel(token: string) {
  if (token) release = api('/icalingua/cancel', 'POST', { scan: token }, true).catch(() => {})
}
function clear() {
  ++generation
  clearTimeout(timer)
  cancel(scan)
  scan = image.value = error.value = ''
  remaining.value = 0
}
function close() {
  clear()
  visible.value = false
}
let handoff = false
function napcat() {
  handoff = true
  close()
}
async function afterClose() {
  if (!handoff) return
  handoff = false
  const current = generation
  await release
  if (current === generation) emit('napcat', account.value, valid.value ? qq.value : '')
}
function open(a?: Row) {
  handoff = false
  clear()
  reason.value = ''
  direct.value = windowsSetup.value = false
  locked.value = !!a
  qq.value = a?.qq || ''
  adopted.value = false
  phase.value = 'form'
  visible.value = true
  if (a?.protocol === 'icalingua' && !a.online && a.enabled) void begin(true)
}
defineExpose({ open })
onBeforeUnmount(clear)
async function begin(fresh = false) {
  if (!valid.value || account.value?.online || (replace.value && !adopted.value)) return
  clear()
  const current = generation
  phase.value = 'preparing'
  reason.value = ''
  direct.value = false
  try {
    await release
    if (current !== generation) return
    const result = await api(
      '/icalingua/start',
      'POST',
      { qq: qq.value, replace: replace.value, fresh },
      true,
    )
    if (current !== generation) return cancel(result.scan)
    windowsSetup.value = !!result.windows_setup
    scan = result.scan
    await poll(current)
  } catch (e: any) {
    fail(current, e.message)
  }
}
function imageFailed() {
  if (!visible.value || phase.value !== 'qr' || !image.value) return
  reason.value = 'image_invalid'
  fail(generation, '二维码图片无法显示，请重新获取或使用 NapCat。')
}
function fail(current: number, message: string) {
  if (current !== generation) return
  clear()
  phase.value = 'failed'
  error.value = message
}
async function poll(current: number) {
  try {
    const value = await api('/icalingua/status?scan=' + encodeURIComponent(scan), 'GET', undefined, true)
    if (current !== generation) return
    if (value.qq !== qq.value) return fail(current, '账号校验失败，请重新扫码。')
    direct.value = value.route === 'default'
    if (value.phase === 'failed') {
      reason.value = value.reason || ''
      return fail(current, value.error)
    }
    phase.value = value.phase
    image.value = value.image || ''
    remaining.value = value.remaining || 0
    if (value.phase === 'connected') {
      clearTimeout(timer)
      await loadAccounts()
      if (current === generation && state.accounts.some((a) => a.id === value.account))
        choose(value.account)
      return
    }
    timer = window.setTimeout(() => poll(current), 1200)
  } catch (e: any) {
    fail(current, e.message)
  }
}
</script>
<template>
  <el-dialog
    :model-value="visible"
    width="458px"
    class="ica-scan"
    append-to-body
    title="Icalingua++ 扫码登录"
    :close-on-click-modal="false"
    destroy-on-close
    @close="visible && close()"
    @closed="afterClose"
  >
    <form v-if="phase === 'form'" class="stack" @submit.prevent="begin()">
      <section class="ica-feature">
        <UsersRound :size="21" />
        <div>
          <b>添加群友 · 申请入群</b>
          <p>使用个人 QQ。支持批量选择、逐条提交和名单核验。</p>
        </div>
      </section>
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
        <p class="sub" v-else>首次填一次号码，用于核对扫码身份。无需密码和令牌。</p>
      </div>
      <p v-if="account?.online" class="note amber">该账号已在线。请先在账号卡片上停止接入。</p>
      <div v-else-if="replace" class="note amber">
        <p>请先退出原协议端的 QQ。新连接通过核验后将停用旧令牌，保留原账号的资料和任务。</p>
        <el-checkbox v-model="adopted">确认切换协议并启用该账号</el-checkbox>
      </div>
      <p class="sub">第三方协议，QQ 可能要求设备验证或限制申请。登录状态保存在运行财宝的设备上。</p>
      <el-button
        size="large"
        native-type="submit"
        type="primary"
        :icon="QrCode"
        :disabled="!valid || !!account?.online || (replace && !adopted)"
      >
        获取登录二维码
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
              reason === 'verify'
                ? '需要在 QQ 内验证'
                : reason === 'expired'
                  ? '本次扫码已结束'
                  : '暂时无法登录'
            }}
          </h3>
          <p role="alert">{{ error }}</p>
          <p v-if="direct">已自动改用 QQ 默认地址尝试一次。</p>
        </div>
      </div>
      <IcaCheck :reason="reason" :direct="direct" />
      <div v-if="canSwitch" class="alternative">
        <h4>使用 NapCat 登录个人 QQ</h4>
        <p v-if="windowsSetup">财宝会在本机准备组件并自动配对。首次使用请在 Windows 窗口确认来源。</p>
        <p>主动加好友和申请入群需在 QQ 内提交。已有账号切换前会再次确认。</p>
      </div>
    </section>
    <div v-else class="ica-center" aria-live="polite">
      <template v-if="phase === 'preparing'">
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
          <el-button v-if="!locked && reason === 'mismatch'" @click="phase = 'form'">
            修改 QQ 号
          </el-button>
          <el-button :type="canSwitch ? 'default' : 'primary'" :icon="RefreshCw" @click="begin(true)">
            重新接入
          </el-button>
          <el-button v-if="canSwitch" type="primary" :icon="QrCode" @click="napcat">
            用 NapCat 扫码
          </el-button>
        </template>
        <el-button v-else-if="phase !== 'connected'" @click="close">取消</el-button>
        <el-button v-else-if="phase === 'connected'" type="primary" @click="close">完成</el-button>
      </div>
    </template>
  </el-dialog>
</template>
<style scoped>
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
  width: 100%;
  height: 100%;
  object-fit: contain;
  image-rendering: pixelated;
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
