<script setup lang="ts">
import { computed, ref } from 'vue'
import { Copy, Download, Monitor, Smartphone, ShieldCheck } from 'lucide-vue-next'
import { QrcodeSvg } from 'qrcode.vue'
import { installed, invitation, install } from '../platform'
import { api, copy, confirm, listen, fmt, ok, type Row } from '../state'
const current = location.origin
const draft = ref('')
function secureOrigin(value: string) {
  try {
    const url = new URL(value)
    const host = url.hostname.toLowerCase()
    if (
      url.protocol !== 'https:' ||
      url.username ||
      url.password ||
      url.search ||
      url.hash ||
      url.pathname !== '/' ||
      host === 'localhost' ||
      host.endsWith('.localhost') ||
      host.startsWith('127.') ||
      host === '[::1]' ||
      host === '0.0.0.0'
    )
      return ''
    return url.origin + '/'
  } catch {
    return ''
  }
}
const address = computed(() => secureOrigin(draft.value || current))
const sessions = ref<Row[]>([])
const revoking = ref(0)
let request = 0
async function load() {
  const id = ++request
  const rows = await api('/sessions')
  if (id === request) sessions.value = rows
}
listen(['sessions'], load, true, false)
async function revoke(session: Row) {
  if (
    !(await confirm(
      '将退出 ' + session.device + ' 在 ' + fmt(session.created) + ' 建立的登录。当前设备会保持登录。',
      '退出其他设备',
    ))
  )
    return
  revoking.value = session.id
  try {
    await api('/sessions/' + session.id, 'DELETE')
    await load()
    ok('已撤销该设备的登录')
  } finally {
    revoking.value = 0
  }
}
</script>
<template>
  <section class="panel device">
    <div class="panel-title">
      <h3>
        <Smartphone class="green" :size="19" />
        电脑和 iPhone
      </h3>
      <Badge v-if="installed" label="已安装" color="good" />
      <el-button v-else-if="invitation" type="primary" plain :icon="Download" @click="install">
        安装财宝
      </el-button>
    </div>
    <div class="pad body">
      <div class="stack flex">
        <div>
          <h4 class="row">
            <Monitor :size="16" />
            Windows
          </h4>
          <p>
            使用 Edge 或 Chrome 访问后台。浏览器提供安装入口时，可从地址栏或浏览器菜单将财宝安装为应用。
          </p>
        </div>
        <div>
          <h4 class="row">
            <Smartphone :size="16" />
            iPhone
          </h4>
          <p>
            用相机扫描访问码，在 Safari 中登录。选择分享菜单里的「添加到主屏幕」，如有「作为网页 App
            打开」选项，请打开它。
          </p>
        </div>
        <small>两台设备登录同一后台即可同步数据。访问码只包含地址，手机仍需独立登录。</small>
      </div>
      <div class="bridge">
        <template v-if="address">
          <div class="qr"><QrcodeSvg :value="address" :size="152" level="M" :margin="4" /></div>
          <button class="text-link" @click="copy(address)">
            <Copy :size="14" />
            复制访问地址
          </button>
          <small class="break">{{ address }}</small>
        </template>
        <div v-else class="note">
          <b>手机需要可访问的 HTTPS 地址</b>
          <p>
            手机上的 127.0.0.1 指向手机自己。先配置受信任的 HTTPS
            反向代理或私有网络，使用该地址访问后台后即可扫码。
          </p>
        </div>
        <details v-if="!secureOrigin(current)">
          <summary>已配置手机访问地址</summary>
          <el-input
            v-model.trim="draft"
            inputmode="url"
            type="url"
            placeholder="https://你的后台域名"
            clearable
          />
          <p class="hint" v-if="draft && !address">
            请填写不含账号、路径、查询参数或片段的 HTTPS 根地址。
          </p>
          <small v-else>仅在本机生成二维码，不会自动对外开放服务。</small>
        </details>
      </div>
    </div>
  </section>
  <section class="panel">
    <div class="panel-title">
      <h3>
        <ShieldCheck class="green" :size="19" />
        登录设备
      </h3>
      <small>我的有效会话 · {{ sessions.length }}</small>
    </div>
    <div class="pad stack">
      <div class="session-line between" v-for="s in sessions" :key="s.id">
        <div class="row flex">
          <component
            :is="/iPhone|iPad|Android/.test(s.device) ? Smartphone : Monitor"
            :size="19"
            class="muted"
          />
          <div class="flex">
            <b>{{ s.device }}</b>
            <small class="times">
              <span>登录于 {{ fmt(s.created) }}</span>
              <span>{{ fmt(s.expires, true) }} 到期</span>
            </small>
          </div>
        </div>
        <Badge v-if="s.current" label="当前设备" color="good" />
        <el-button v-else :disabled="!!revoking" :loading="revoking === s.id" plain @click="revoke(s)">
          退出设备
        </el-button>
      </div>
      <div class="note">
        设备名称由浏览器提供，仅供识别。主屏幕应用和浏览器可能分别登录。如发现陌生会话，请退出该设备并修改密码。
      </div>
    </div>
  </section>
</template>
<style scoped>
.session-line {
  font-size: 14px;
}
.session-line + .session-line {
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
.times {
  display: flex;
  flex-wrap: wrap;
  column-gap: 14px;
  font-size: 12px;
}
.body {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) minmax(230px, 1fr);
  gap: 26px;
  align-items: center;
}
h4 {
  font-size: 14px;
}
p,
small {
  color: var(--muted);
  line-height: 1.8;
  margin-top: 6px;
}
p {
  font-size: 13px;
}
.bridge {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.qr {
  border: 1px solid var(--line);
  background: white;
  border-radius: 14px;
  overflow: hidden;
  display: flex;
}
details {
  width: 100%;
  font-size: 13px;
}
summary {
  cursor: pointer;
  color: var(--primary);
  padding: 8px 0;
}
@media (max-width: 700px) {
  .body {
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
}
</style>
