<script setup lang="ts">
import { computed } from 'vue'
import { QrcodeSvg } from 'qrcode.vue'
import {
  ArrowRight,
  Check,
  ChevronDown,
  CircleAlert,
  CircleCheck,
  KeyRound,
  LoaderCircle,
  Monitor,
  RefreshCw,
  ScanLine,
  Server,
  ShieldCheck,
  Smartphone,
  Unplug,
} from 'lucide-vue-next'
import { useQQScan } from './qqScan'
const emit = defineEmits<{ manual: [] }>()
const {
  visible,
  phase,
  instances,
  active,
  source,
  access,
  code,
  remember,
  resume,
  retention,
  busy,
  error,
  late,
  personal,
  qr,
  version,
  target,
  expected,
  synced,
  step,
  close,
  open,
  select,
  forget,
  start,
  poll,
  bind,
  sync,
} = useQQScan()
defineExpose({ open })
const download = computed(() => active.value?.setup_download)
const resumed = computed(() => {
  const d = download.value
  return d && d.size > 0 ? Math.floor((d.resumed * 100) / d.size) : 0
})
const downloading = computed(
  () =>
    active.value?.setup_state === 'installing' &&
    active.value.setup_progress != null &&
    active.value.setup_progress < 100,
)
const mib = (n: number) => (n / 1024 ** 2).toFixed(1)
function rate(n: number) {
  if (!n) return '正在连接…'
  return n < 1024 ** 2 ? `${(n / 1024).toFixed(1)} KiB/s` : `${mib(n)} MiB/s`
}
function manual() {
  close()
  emit('manual')
}
</script>

<template>
  <el-dialog
    :model-value="visible"
    title="登录个人 QQ"
    class="qq-login"
    width="468px"
    align-center
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    :show-close="!busy"
    destroy-on-close
    @close="close"
  >
    <div class="scan-flow">
      <p v-if="phase !== 'connected'" class="sub">
        NapCat 支持搜号与查找群友，新版服务器可直接提交。其他实例如需批量添加好友，请选择 Icalingua++
        登录。
      </p>
      <div v-if="instances.length > 1 && phase !== 'connected'" class="source">
        <label for="napcat-source">{{ active?.server ? '登录位置' : '登录实例' }}</label>
        <el-select
          id="napcat-source"
          :model-value="source"
          :disabled="busy || phase === 'installing'"
          @change="select"
        >
          <el-option
            v-for="(item, i) in instances"
            :key="item.id"
            :value="item.id"
            :label="
              item.server
                ? item.address + ' · ' + (item.bound_qq || '可扫码')
                : '实例 ' + (i + 1) + ' · ' + item.address + (item.preferred ? '（上次使用）' : '')
            "
          />
        </el-select>
      </div>

      <section v-if="phase === 'serverSetup'" class="server-setup">
        <div class="intro">
          <div class="illustration">
            <Server :size="25" />
            <i><ScanLine :size="16" /></i>
          </div>
          <div>
            <h3>服务器扫码未启用</h3>
            <p>当前后台使用外接模式，无法直接生成登录码。</p>
          </div>
        </div>
        <p>管理员只需在服务器上启用一次 QQ 服务。之后打开这里，用手机 QQ 扫码并确认登录即可。</p>
        <a
          href="https://github.com/x86begin-c/caibao-qq/blob/v1.8.11/docs/server-qq.md#现有财宝一键升级"
          target="_blank"
          rel="noopener noreferrer"
          referrerpolicy="no-referrer"
          class="text-link"
        >
          查看服务器启用步骤
          <ArrowRight :size="14" />
        </a>
        <el-button type="primary" size="large" :icon="RefreshCw" @click="open(target, expected)">
          已启用，重新检测
        </el-button>
      </section>
      <form v-else-if="phase === 'setup' || phase === 'otp'" class="setup" @submit.prevent="start">
        <template v-if="phase === 'setup'">
          <div class="intro">
            <div class="illustration">
              <Monitor :size="26" />
              <i><ScanLine :size="16" /></i>
            </div>
            <div>
              <h3>首次连接 NapCat</h3>
              <p>它负责在电脑上登录你的个人 QQ。</p>
            </div>
          </div>
          <ol class="instructions">
            <li>
              <span>1</span>
              <div>在运行 QQ 的电脑上启动 NapCat，保留启动窗口。</div>
            </li>
            <li>
              <span>2</span>
              <div>
                复制
                <strong>WebUi User Panel Url</strong>
                中带
                <code>token=</code>
                的整行。
              </div>
            </li>
          </ol>
          <label class="field" for="webui-address">NapCat 管理链接</label>
          <el-input
            id="webui-address"
            v-model="access"
            type="password"
            autocomplete="off"
            :prefix-icon="KeyRound"
            placeholder="粘贴完整链接，无需拆分"
            maxlength="2048"
            :disabled="busy"
            size="large"
            autocapitalize="off"
            spellcheck="false"
          />
          <div class="server">当前实例 · {{ active?.address }}</div>
          <el-checkbox v-model="remember" :disabled="busy">加密记住授权，下次直接扫码</el-checkbox>
          <details class="help">
            <summary>
              <ChevronDown :size="15" />
              找不到启动窗口或管理链接
            </summary>
            <p>
              先在电脑上确认已安装并启动来源可信、允许使用的 NapCat。单独打开桌面 QQ 无法提供登录码。
            </p>
            <p>
              在 NapCat 启动日志里搜索
              <b>WebUi</b>
              。也可直接粘贴自己的 WebUI 密钥。请勿输入 QQ 密码或转发管理链接。
            </p>
            <p>
              财宝不附带 NapCat。未安装时请联系部署人员配置兼容实例，仅在自己的电脑或可信服务器上使用。
            </p>
          </details>
        </template>
        <template v-else>
          <div class="intro">
            <div class="illustration"><ShieldCheck :size="27" /></div>
            <div>
              <h3>验证 NapCat 管理授权</h3>
              <p>打开绑定的身份验证器，输入当前动态码。</p>
            </div>
          </div>
          <label class="field" for="webui-otp">六位动态验证码</label>
          <el-input
            id="webui-otp"
            v-model="code"
            maxlength="6"
            size="large"
            required
            inputmode="numeric"
            autocomplete="one-time-code"
            placeholder="请输入六位数字"
          />
        </template>
        <p class="alert" role="alert" v-if="error">
          <CircleAlert :size="17" />
          {{ error }}
        </p>
        <el-button
          type="primary"
          size="large"
          native-type="submit"
          :loading="busy"
          :disabled="phase === 'setup' ? !access.trim() : !/^[0-9]{6}$/.test(code)"
        >
          {{ phase === 'setup' ? '连接并获取二维码' : '验证并继续' }}
          <ArrowRight v-if="!busy" :size="17" />
        </el-button>
      </form>

      <section v-else-if="phase === 'installing'" class="stage" aria-live="polite">
        <div class="status-icon"><LoaderCircle class="spin" :size="32" /></div>
        <h3 v-if="active?.setup_state === 'confirming'">请在 Windows 窗口确认</h3>
        <h3 v-else-if="active?.setup_state === 'installing'">正在安装个人 QQ 组件</h3>
        <h3 v-else>正在检查本机组件</h3>
        <p v-if="active?.setup_state === 'confirming'">核对组件来源和许可，确认后点「是」。</p>
        <div
          v-else-if="active?.setup_state === 'installing' && active.setup_progress != null"
          class="download-progress"
        >
          <div class="download-row">
            <strong>
              {{ active.setup_progress === 100 ? '正在校验文件并安装' : '下载组件' }} ·
              {{ active.setup_progress }}%
            </strong>
            <span v-if="resumed && downloading" class="resume-label">已从 {{ resumed }}% 继续</span>
          </div>
          <progress :value="active.setup_progress" max="100" aria-label="组件下载进度"></progress>
          <div v-if="download && downloading" class="download-row download-stats" aria-live="off">
            <span>{{ mib(download.received) }} / {{ mib(download.size) }} MiB</span>
            <span>{{ rate(download.speed) }}</span>
          </div>
        </div>
        <p v-else-if="active?.setup_state === 'installing'">
          正在准备并校验文件，首次安装可能需要几分钟。
        </p>
        <p v-else>优先使用这台电脑上已经核验的组件。</p>
        <p v-if="downloading" class="sub">
          关闭此弹窗后仍会下载。退出财宝也会保留进度，下次启动确认后继续。
        </p>
        <p v-else class="sub">财宝会自动启动、配对并显示二维码。</p>
      </section>

      <section v-else-if="phase === 'localSetup' && active?.setup_state" class="stage">
        <div class="status-icon"><Monitor :size="32" /></div>
        <h3>{{ active.setup_state === 'declined' ? '已取消本机安装' : '本机组件尚未就绪' }}</h3>
        <p v-if="active.setup_state === 'declined'">稍后可以继续，现有账号和数据会保留。</p>
        <p v-else role="alert">{{ active.issue }}</p>
        <p class="sub">也可关闭财宝，双击同目录的「启动财宝.cmd」重新准备。</p>
        <el-button type="primary" :icon="RefreshCw" @click="select(source)">重新准备</el-button>
      </section>

      <section v-else-if="phase === 'localSetup'" class="stage">
        <div class="status-icon"><Monitor :size="32" /></div>
        <h3>{{ active?.needs_install ? '准备 Windows 上的个人 QQ' : '本机 QQ 未能启动' }}</h3>
        <p role="alert">{{ active?.issue }}</p>
        <ol v-if="active?.needs_install" class="instructions local-instructions">
          <li>
            <span>1</span>
            <div>回到 Windows 电脑，在财宝启动窗口按 Ctrl+C 停止服务。</div>
          </li>
          <li>
            <span>2</span>
            <div>双击「启动财宝.cmd」，核对组件来源和许可后选「是」。财宝会自动安装。</div>
          </li>
          <li>
            <span>3</span>
            <div>等后台打开，点击「扫码登录 QQ」，用手机 QQ 扫码确认。</div>
          </li>
        </ol>
        <p v-if="active?.needs_install" class="sub">
          如需使用已有安装，双击「导入 QQ 组件.cmd」选择本机文件。请勿上传账号目录。
        </p>
        <p v-else class="sub">
          请先在电脑上解决启动窗口提示的问题，再双击「启动财宝.cmd」。已保存的账号数据会保留。
        </p>
        <el-button type="primary" @click="close">知道了</el-button>
      </section>

      <section v-else-if="phase === 'failed'" class="stage">
        <div class="status-icon warning"><Unplug :size="32" /></div>
        <h3>连接未完成</h3>
        <p role="alert">{{ error }}</p>
        <p v-if="active?.windows" class="sub">请保持 Windows 电脑开机和财宝运行，重新连接后再试。</p>
        <p v-else-if="active?.server" class="sub">
          已保存的账号不会被删除。请稍后重试或联系服务器管理员。
        </p>
        <p v-else-if="active?.managed" class="sub">请联系部署人员检查此实例的管理授权。</p>
        <el-button
          type="primary"
          :icon="RefreshCw"
          @click="source ? select(source) : open(target, expected)"
        >
          重新连接
        </el-button>
      </section>

      <section v-else class="progress" :class="{ scanning: phase === 'qr' }">
        <ol class="steps" aria-label="登录进度">
          <li
            v-for="(s, i) in ['手机扫码', '确认账号', '连接完成']"
            :key="s"
            :class="{ active: i + 1 === step, done: i + 1 < step || step === 3 }"
            :aria-current="i + 1 === step ? 'step' : undefined"
          >
            <span>
              <Check v-if="i + 1 < step || step === 3" :size="13" />
              <template v-else>{{ i + 1 }}</template>
            </span>
            {{ s }}
          </li>
        </ol>
        <div class="stage" aria-live="polite">
          <template v-if="phase === 'qr' && qr">
            <div class="qr">
              <QrcodeSvg
                :value="qr"
                :size="218"
                :margin="4"
                level="M"
                foreground="#101b31"
                background="#ffffff"
                role="img"
                aria-label="请用手机 QQ 扫描此登录二维码"
              />
            </div>
            <h3>打开手机 QQ 扫一扫</h3>
            <p v-if="active?.server">
              在手机上确认登录，财宝将自动连接。
              <br />
              {{
                active.windows
                  ? '个人 QQ 运行在本机，请保持电脑和财宝运行。'
                  : '个人 QQ 运行在服务器，关闭网页后仍可在线。'
              }}
            </p>
            <p v-else>
              在消息页右上角点「＋」选择「扫一扫」。
              <br />
              核对登录设备后，在手机上确认。
            </p>
            <button class="text-link" :disabled="busy" @click="poll(true)">
              <RefreshCw :size="14" />
              刷新二维码
            </button>
            <el-checkbox v-if="active?.server" v-model="resume">
              {{ active.windows ? '下次启动财宝时尝试恢复登录' : '服务器重启后尝试恢复登录' }}
            </el-checkbox>
            <p class="phone-tip">请在电脑打开此页，用手机 QQ 扫码。</p>
          </template>
          <template v-else-if="phase === 'expired'">
            <div class="status-icon warning"><RefreshCw :size="30" /></div>
            <h3>二维码已失效或登录中断</h3>
            <p>请刷新登录码，再用手机 QQ 扫描。</p>
            <el-button type="primary" :icon="RefreshCw" @click="poll(true)">刷新二维码</el-button>
          </template>
          <template v-else-if="phase === 'scanned'">
            <div class="status-icon"><Smartphone :size="33" /></div>
            <h3>已扫码，等待 QQ 确认</h3>
            <p>请在手机上确认电脑登录。如有安全验证，请按 QQ 的提示完成。</p>
          </template>
          <template v-else-if="phase === 'offline'">
            <div class="status-icon warning"><Monitor :size="32" /></div>
            <h3>电脑 QQ 暂时离线</h3>
            <p>
              {{
                active?.server
                  ? 'QQ 正在恢复连接。如需重新验证，请按手机 QQ 提示操作。'
                  : '请查看电脑 QQ 和 NapCat 的网络或登录提示。恢复后这里会自动更新。'
              }}
            </p>
          </template>
          <template v-else-if="phase === 'confirm' || phase === 'connecting' || phase === 'connected'">
            <div class="portrait">
              <Face :size="72" :qq="personal.qq" :name="personal.nickname" />
              <i v-if="phase === 'connected'"><Check :size="16" :stroke-width="3" /></i>
            </div>
            <h3>
              {{
                phase === 'connected'
                  ? '个人 QQ 已连接'
                  : phase === 'confirm'
                    ? '确认登录的个人 QQ'
                    : '正在核对连接'
              }}
            </h3>
            <div class="identity">
              <b>{{ personal.nickname || 'QQ 用户' }}</b>
              <span>QQ {{ personal.qq }}</span>
              <small>电脑 QQ {{ personal.qq_version }}</small>
            </div>
            <template v-if="phase === 'confirm'">
              <p v-if="personal.migration">
                这个 QQ
                已通过其他设备或协议接入。请先关闭原连接。迁移会保留客户、规则和任务，停用旧连接并清除本地
                Icalingua++ 登录资料。
              </p>
              <p v-else>
                {{
                  personal.existing
                    ? '将沿用这个账号已有的运营规则和历史记录。'
                    : active?.server
                      ? '当前设备已有登录，请先核对账号是否属于你。'
                      : '确认后，财宝会在 NapCat 中添加此账号的消息连接。'
                }}
              </p>
              <el-checkbox v-if="active?.server" v-model="resume">
                {{ active.windows ? '下次启动财宝时尝试恢复登录' : '服务器重启后尝试恢复登录' }}
              </el-checkbox>
              <el-button size="large" type="primary" :loading="busy" class="wide" @click="bind">
                {{
                  personal.migration
                    ? active?.windows
                      ? '确认迁移到本机'
                      : '确认迁移到服务器'
                    : '确认接入'
                }}
                <ArrowRight v-if="!busy" :size="17" />
              </el-button>
            </template>
            <template v-else-if="phase === 'connecting'">
              <p class="row connecting">
                <LoaderCircle :size="18" class="spin" />
                等待此 QQ 的在线回执
              </p>
              <p v-if="late" class="sub">
                暂未收到连接。请确认 NapCat
                能访问财宝，查看「连接日志」排查。可以关闭此页，后台会继续等待。
              </p>
            </template>
            <template v-else>
              <p class="row complete">
                <CircleCheck :size="17" />
                {{ synced || '登录账号与消息连接一致' }}
              </p>
              <p v-if="retention" class="sub">{{ retention }}</p>
              <p class="alert" v-if="error" role="alert">{{ error }}</p>
              <div class="actions wide">
                <el-button v-if="!synced" :loading="busy" @click="sync">同步好友和群组</el-button>
                <el-button type="primary" :disabled="busy" @click="close">完成</el-button>
              </div>
            </template>
          </template>
          <template v-else-if="phase === 'booting'">
            <div class="status-icon"><LoaderCircle class="spin" :size="30" /></div>
            <h3>{{ active?.windows ? '正在启动 Windows QQ' : '正在启动服务器上的 QQ' }}</h3>
            <p>首次启动可能需要一点时间，准备好后会自动显示登录码。</p>
          </template>
          <template v-else>
            <div class="status-icon"><LoaderCircle class="spin" :size="30" /></div>
            <h3>{{ phase === 'loading' ? '正在连接登录服务' : '正在获取 QQ 登录码' }}</h3>
            <p v-if="late && active?.server && !active.windows">
              服务器已连接，暂未收到腾讯的登录码。可以刷新重试。
            </p>
            <p v-else-if="late">请检查 NapCat 是否已启动，或尝试刷新。</p>
            <button v-if="late" class="text-link" @click="poll(true)">
              <RefreshCw :size="14" />
              刷新二维码
            </button>
          </template>
        </div>
        <div class="security">
          <ShieldCheck :size="16" />
          <span v-if="phase === 'qr'">仅限本人扫码，请勿截图转发</span>
          <span v-else-if="expected">仅接入 QQ {{ expected }}</span>
          <span v-else>仅接入个人 QQ</span>
          <small v-if="active?.windows" :title="active.component">Windows 本机登录</small>
          <small v-else-if="active?.server">服务器登录</small>
          <small v-else-if="version">NapCat {{ version }}</small>
        </div>
      </section>

      <footer v-if="phase !== 'connected'" class="between">
        <button v-if="phase === 'serverSetup'" type="button" class="text-link" @click="phase = 'setup'">
          连接已有的 NapCat
        </button>
        <button v-else-if="active?.saved" :disabled="busy" class="text-link" @click="forget">
          忘记管理授权
        </button>
        <button
          v-else-if="!active?.server && !target && ['setup', 'failed', 'otp'].includes(phase)"
          :disabled="busy"
          class="text-link"
          @click="manual"
        >
          高级 · 手动配置
        </button>
        <span v-else class="sub">{{ active?.address }}</span>
        <button class="dismiss" :disabled="busy" @click="close">
          {{
            phase === 'installing' && downloading
              ? '后台下载'
              : ['connecting', 'installing'].includes(phase)
                ? '稍后查看'
                : '取消'
          }}
        </button>
      </footer>
    </div>
  </el-dialog>
</template>
<style scoped>
.scan-flow {
  color: var(--body);
  overflow-wrap: anywhere;
}
.scan-flow h3,
strong,
.field,
.identity b {
  color: var(--ink);
}
.scan-flow ol {
  padding: 0;
  margin: 0;
  list-style: none;
}
.scan-flow p {
  font-size: 13px;
  line-height: 1.8;
  color: var(--body);
}
.scan-flow .sub,
.server {
  font-size: 12px;
  color: var(--muted);
}
.scan-flow button:disabled {
  cursor: not-allowed;
  opacity: 0.58;
}
.source,
.intro,
.instructions li,
.steps,
.steps li,
.security,
.alert {
  display: flex;
  align-items: center;
  gap: 10px;
}
.source {
  margin: 1px 0 16px;
  font-size: 13px;
}
.source label {
  flex-shrink: 0;
}
.source .el-select {
  flex: 1;
  min-width: 0;
}
.intro {
  padding: 18px;
  gap: 16px;
  border: 1px solid color-mix(in srgb, var(--primary) 12%, var(--line));
  border-radius: 15px;
  background:
    radial-gradient(ellipse 50% 120% at 5% 70%, var(--soft), transparent),
    linear-gradient(130deg, var(--pale), var(--card));
}
.intro p {
  margin-top: 4px;
  color: var(--body);
}
.illustration,
.status-icon,
.portrait {
  position: relative;
  flex: none;
  display: grid;
  place-items: center;
}
.illustration {
  width: 47px;
  height: 47px;
  margin-right: 3px;
  background: var(--card);
  color: var(--primary);
  border-radius: 15px;
  box-shadow: var(--raised);
}
.illustration i,
.portrait i {
  display: grid;
  place-items: center;
  position: absolute;
  right: -6px;
  bottom: -4px;
  width: 25px;
  height: 25px;
  border-radius: 9px;
  border: 2px solid var(--card);
  color: white;
  background: var(--active-fill);
}
.scan-flow .instructions {
  margin: 19px 0 20px;
}
.instructions li {
  align-items: flex-start;
  line-height: 1.8;
  font-size: 13px;
}
.instructions li + li {
  margin-top: 9px;
}
.instructions span,
.steps span {
  display: grid;
  place-items: center;
  flex: none;
  font-size: 12px;
  border-radius: 50%;
  height: 21px;
  width: 21px;
  font-weight: 600;
  color: var(--primary);
  background: var(--soft);
}
.instructions span {
  margin-top: 1px;
}
.instructions code {
  font-size: 12px;
  color: var(--primary);
}
.field {
  display: block;
  font-size: 13px;
  font-weight: 550;
  margin: 18px 0 8px;
}
.server {
  margin: 6px 0;
}
.help {
  padding: 5px 0 2px;
}
.help summary {
  display: flex;
  align-items: center;
  cursor: pointer;
  color: var(--primary);
  gap: 6px;
  font-size: 13px;
  width: fit-content;
}
.help summary::-webkit-details-marker {
  display: none;
}
.help[open] summary svg {
  transform: rotate(180deg);
}
.help p {
  margin-top: 6px;
  font-size: 12px;
}
.setup > .el-button {
  margin-top: 20px;
  width: 100%;
}
.server-setup {
  display: grid;
  gap: 16px;
}
.server-setup .text-link {
  justify-self: start;
}
.scan-flow .el-button--large {
  min-height: 43px;
  font-size: 14px;
}
.scan-flow .el-button--large svg {
  margin-left: 8px;
}
.scan-flow .alert {
  padding: 10px 12px;
  margin-top: 12px;
  color: var(--danger);
  background: color-mix(in srgb, var(--danger) 7%, var(--card));
  text-align: left;
  border-radius: 10px;
}
.alert svg {
  flex: none;
}
.steps {
  justify-content: space-between;
  font-size: 12px;
  color: var(--muted);
}
.steps li {
  gap: 6px;
  white-space: nowrap;
}
.steps li + li {
  flex: 1;
}
.steps li + li::before {
  content: '';
  flex: 1;
  width: 7px;
  height: 1px;
  background: var(--stroke);
  margin-right: 5px;
}
.steps li:not(.active, .done) span {
  background: var(--fog);
  color: var(--muted);
}
.steps .active {
  color: var(--primary);
  font-weight: 600;
}
.steps .done,
.complete {
  color: var(--green);
}
.steps .done span {
  background: var(--success-soft);
  color: var(--green);
}
.stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 10px;
  min-height: 265px;
  padding: 28px 0 19px;
}
.stage h3 {
  font-size: 18px;
}
.stage p {
  max-width: 320px;
}
.local-instructions {
  text-align: left;
  overflow-wrap: anywhere;
}
.stage > .el-button,
.stage > .actions {
  margin-top: 10px;
}
.stage > .actions {
  display: flex;
  gap: 10px;
}
.stage > .actions .el-button {
  flex: 1;
  min-height: 41px;
}
.qr {
  display: grid;
  place-items: center;
  padding: 3px;
  background: #fff;
  border: 1px solid var(--stroke);
  box-shadow:
    var(--raised),
    0 0 0 7px var(--pale);
  border-radius: 18px;
  margin: 4px auto 14px;
  overflow: hidden;
}
.qr svg {
  width: min(218px, 60vw);
  height: auto;
}
.phone-tip {
  display: none;
}
.status-icon {
  width: 68px;
  height: 68px;
  margin-bottom: 10px;
  background: var(--soft);
  color: var(--primary);
  border-radius: 24px;
}
.warning {
  background: color-mix(in srgb, var(--amber) 10%, var(--card));
  color: var(--amber);
}
.portrait {
  margin: 4px 0 10px;
}
.portrait i {
  right: -1px;
  bottom: -1px;
  border-radius: 50%;
  background: var(--green);
}
.identity {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  line-height: 1.6;
  margin-bottom: 6px;
}
.identity b {
  font-size: 16px;
}
.identity small {
  color: var(--muted);
}
.stage .complete {
  color: var(--green);
}
.stage .connecting {
  color: var(--primary);
}
.download-progress {
  width: min(100%, 340px);
  padding: 14px;
  border: 1px solid var(--stroke);
  background: var(--fog);
  border-radius: 14px;
  font-variant-numeric: tabular-nums;
  font-size: 13px;
  color: var(--muted);
  display: grid;
  gap: 10px;
}
.download-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 4px 10px;
  flex-wrap: wrap;
}
.download-stats,
.resume-label {
  font-size: 12px;
}
.resume-label {
  color: var(--green);
}
.download-progress progress {
  width: 100%;
  height: 7px;
  border: 0;
  border-radius: 8px;
  overflow: hidden;
  display: block;
  appearance: none;
  background: var(--stroke);
}
.download-progress progress::-webkit-progress-bar {
  background: var(--stroke);
}
.download-progress progress::-webkit-progress-value {
  background: var(--primary);
  border-radius: 8px;
}
.download-progress progress::-moz-progress-bar {
  background: var(--primary);
  border-radius: 8px;
}
.spin {
  animation: turn 1s linear infinite;
}
@keyframes turn {
  to {
    transform: rotate(360deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .spin {
    animation: none;
  }
}
.security {
  border-radius: 11px;
  background: var(--fog);
  padding: 11px 13px;
  gap: 6px;
  color: var(--body);
  font-size: 12px;
}
.security svg {
  color: var(--green);
  flex: none;
}
.security small {
  margin-left: auto;
  font-size: 11px;
  color: var(--muted);
}
footer {
  margin-top: 18px;
  border-top: 1px solid var(--line);
  padding-top: 14px;
  gap: 8px;
}
footer .text-link,
.dismiss {
  font-size: 13px;
  min-height: 28px;
}
.dismiss {
  color: var(--muted);
  margin-left: auto;
  cursor: pointer;
  padding-inline: 6px;
}
.dismiss:hover {
  color: var(--ink);
}
@media (max-width: 720px) {
  .intro {
    padding: 13px;
    gap: 13px;
  }
  .intro h3 {
    font-size: 15px;
  }
  .intro p {
    font-size: 12px;
  }
  .stage {
    padding: 24px 0 16px;
  }
  .steps {
    gap: 6px;
  }
  .steps li {
    gap: 4px;
  }
  .steps li + li::before {
    margin-right: 1px;
  }
  .stage .phone-tip {
    display: block;
    color: var(--muted);
    font-size: 12px;
  }
  .security small {
    display: none;
  }
  .security {
    justify-content: center;
  }
  footer {
    margin-top: 12px;
    padding-top: 6px;
  }
  .help summary,
  .dismiss {
    min-height: 40px;
  }
  .setup > .el-button {
    margin-top: 12px;
  }
}
@media (max-width: 365px) {
  .steps li + li::before {
    display: none;
  }
  .steps li + li {
    flex: auto;
    justify-content: flex-end;
  }
  .steps span {
    width: 17px;
    height: 17px;
  }
  .steps {
    font-size: 11px;
  }
  .setup :deep(.el-checkbox__label) {
    font-size: 12px;
  }
}
@media (max-height: 745px) {
  .scanning .stage {
    gap: 6px;
    padding: 14px 0 9px;
  }
  .qr {
    margin: 4px auto 7px;
  }
  .qr svg {
    width: clamp(156px, 29vh, 190px);
  }
  .scanning .stage h3 {
    font-size: 16px;
  }
  .scanning .stage p {
    line-height: 1.56;
  }
  .scanning + footer {
    margin-top: 8px;
    padding-top: 3px;
  }
}
@media (max-height: 602px) and (max-width: 720px) {
  .scanning .steps {
    display: none;
  }
  .scanning .stage {
    padding-top: 3px;
  }
}
</style>
