<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Clipboard, LoaderCircle, Stethoscope, TriangleAlert } from 'lucide-vue-next'
import { api, copy } from '../state'

const props = defineProps<{ reason: string; direct: boolean; password: boolean }>()
const busy = ref(false)
const failure = ref('')
const fields = { sdk: '协议组件', storage: '目录读写', network: 'QQ 默认地址' } as const
const names = Object.keys(fields) as (keyof typeof fields)[]
const labels: Record<string, string> = {
  ok: '正常',
  unchecked: '未检测',
  runtime: '无法启动',
  version: '版本不符',
  storage: '无法写入',
  disk_full: '空间不足',
  dns: '解析失败',
  network: '未连通',
  network_timeout: '连接超时',
}
const checks = ref<{ name: string; code: string }[]>([])
const code = computed(
  () =>
    'ICA-' +
    (/^[a-z_]{1,24}$/.test(props.reason) ? props.reason.toUpperCase().replaceAll('_', '-') : 'LOGIN'),
)
const summary = computed(() =>
  [
    code.value,
    props.password ? '本机密码登录' : props.direct ? '默认连接已重试' : '自动连接',
    ...checks.value.map((row) => row.name + ' ' + labels[row.code]),
  ].join(' · '),
)
const suggestion = computed(() => {
  const [sdk, storage, network] = checks.value
  if (storage?.code === 'disk_full') return '请先释放数据盘空间，保留财宝目录。'
  if (storage?.code === 'storage') return '请检查目录权限、安全软件拦截记录和解压路径。'
  if (sdk?.code !== 'ok') return '请核对安装包并完整解压到可写目录。'
  if (network?.code === 'dns') return '请在运行财宝的设备上检查 DNS 连接。'
  if (network?.code !== 'ok')
    return '默认地址暂时连不上。请检查启动财宝的设备能否联网，自动选择的登录地址可能不同。'
  return props.password
    ? '本机检查通过。此检查不验证账号与密码。'
    : '本机检查通过。QQ 是否下发二维码仍取决于实际登录响应。'
})
async function check() {
  busy.value = true
  failure.value = ''
  checks.value = []
  try {
    const result = await api('/icalingua/diagnose', 'POST', {}, true)
    checks.value = names.map((key) => ({
      name: fields[key],
      code:
        typeof result?.[key] === 'string' && Object.hasOwn(labels, result[key])
          ? result[key]
          : 'unchecked',
    }))
  } catch (e: any) {
    failure.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="ica-check" aria-label="登录环境检查">
    <div class="check-row">
      <code>{{ code }}</code>
      <button type="button" :disabled="busy" @click="check">
        <LoaderCircle v-if="busy" class="spin" :size="15" />
        <Stethoscope v-else :size="15" />
        {{ busy ? '检查中…' : checks.length ? '重新检查' : '检查登录环境' }}
      </button>
    </div>
    <p v-if="failure" role="alert">{{ failure }}</p>
    <template v-if="checks.length">
      <ul>
        <li v-for="item in checks" :key="item.name" class="check-row">
          <span>{{ item.name }}</span>
          <strong :class="item.code === 'ok' ? 'good' : 'warn'">
            <component :is="item.code === 'ok' ? Check : TriangleAlert" :size="14" />
            {{ labels[item.code] }}
          </strong>
        </li>
      </ul>
      <p>{{ suggestion }}</p>
      <button type="button" @click="copy(summary)">
        <Clipboard :size="14" />
        复制结果（不含账号）
      </button>
    </template>
    <p v-else-if="!failure">仅检测组件、目录和网络，不发送 QQ 号。</p>
  </section>
</template>

<style scoped>
.ica-check {
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--pale);
  font-size: 13px;
}
.check-row,
strong,
button {
  display: flex;
  align-items: center;
  gap: 5px;
}
.check-row {
  justify-content: space-between;
  flex-wrap: wrap;
}
code {
  font-size: 11px;
  letter-spacing: 0.035em;
  color: var(--muted);
  overflow-wrap: anywhere;
}
button {
  color: var(--accent);
  border: 0;
  background: none;
  padding: 3px 0;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}
button:disabled {
  opacity: 0.65;
  cursor: progress;
}
button:hover {
  text-decoration: underline;
}
p {
  font-size: 12px;
  color: var(--muted);
  line-height: 1.65;
  margin: 6px 0 0;
}
p + button {
  margin-top: 8px;
}
ul {
  display: grid;
  gap: 9px;
  padding: 12px 0;
  margin: 10px 0 6px;
  border-block: 1px solid var(--line);
}
.spin {
  animation: turn 1s linear infinite;
}
@keyframes turn {
  to {
    transform: rotate(360deg);
  }
}
</style>
