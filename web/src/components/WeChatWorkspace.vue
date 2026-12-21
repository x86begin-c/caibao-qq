<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  CircleHelp,
  ClipboardCopy,
  Download,
  Link2,
  Link2Off,
  ListChecks,
  MessageCircle,
  Monitor,
  RefreshCw,
  UserRoundPlus,
  UsersRound,
  ContactRound,
  CalendarClock,
  ShieldCheck,
  UserCheck,
} from 'lucide-vue-next'
import { api, copy, confirm, listen, ok, state, type Row } from '../state'
import { archive, type Person, type Space, type ChatKind, type Desktop } from '../wechat'
import WeChatDirectory from './WeChatDirectory.vue'
import WeChatCompose from './WeChatCompose.vue'
import WeChatTasks from './WeChatTasks.vue'
import WeChatActivity from './WeChatActivity.vue'

const props = defineProps<{ initial: Space }>()
defineEmits<{ remove: [] }>()
const sid = props.initial.id
const root = '/wechat/' + sid
const status = ref(props.initial)
const desktop = computed(() => status.value.desktop)
const ready = computed(
  () =>
    desktop.value.connected &&
    desktop.value.verified &&
    desktop.value.state === 'ready' &&
    !state.offline,
)
const issue = ref(''),
  busy = ref(''),
  pairing = ref(false),
  pair = ref(''),
  end = ref(0),
  clock = ref(Date.now())
const contacts = ref<Person[]>([])
const loaded = ref(false)
const compose = ref<InstanceType<typeof WeChatCompose>>()

const tab = ref('friends')
const result = ref('')
const jobId = ref(0)
const due = computed(() =>
  contacts.value.filter((p) => p.follow_at && p.follow_at <= clock.value / 1000),
)
const tabs = computed(() => [
  {
    id: 'friends',
    text: '好友',
    icon: ContactRound,
    count: contacts.value.filter((p) => p.kind === 'user').length,
  },
  {
    id: 'groups',
    text: '群聊',
    icon: UsersRound,
    count: contacts.value.filter((p) => p.kind === 'group').length,
  },
  { id: 'follow', text: '跟进', icon: CalendarClock, count: due.value.length || undefined },
  { id: 'inbox', text: '最近会话', icon: MessageCircle },
  { id: 'requests', text: '新的朋友', icon: UserCheck },
  { id: 'jobs', text: '任务列表', icon: ListChecks },
])
const seconds = computed(() => Math.max(0, Math.ceil((end.value - clock.value) / 1000)))
const kind = computed<ChatKind | undefined>(() =>
  tab.value === 'friends' ? 'user' : tab.value === 'groups' ? 'group' : undefined,
)
const heading = computed(() =>
  !desktop.value.connected
    ? desktop.value.pending
      ? '等待电脑配对'
      : '未连接微信助手'
    : ready.value
      ? '账号已核对'
      : desktop.value.state === 'ready'
        ? '等待核对账号'
        : '电脑已连接',
)
const note = computed(() =>
  busy.value
    ? '请在电脑上核对本次操作。可随时在微信助手选择「否」。'
    : !desktop.value.connected
      ? '支持手工登记、跟进和保存草稿。需要操作微信时，请先连接电脑。'
      : ready.value
        ? '请保持电脑桌面解锁。会话内容按需读取，每项微信操作均需本机确认。'
        : desktop.value.state === 'ready'
          ? '点击「核对微信账号」后，在电脑上确认。' +
            (status.value.bound ? '请使用原账号。' : '首次核对后将绑定此账号。')
          : desktop.value.hint,
)
let alive = true,
  stamp = 0,
  seq = 0,
  timer = 0,
  polling = false
async function refresh() {
  if (polling || !alive) return
  polling = true
  try {
    const fresh = await api<Space>(root, 'GET', undefined, true)
    if (!alive) return
    const paired = !status.value.desktop.connected && fresh.desktop.connected
    status.value = fresh
    issue.value = ''
    if (fresh.desktop.connected) {
      pair.value = ''
      end.value = 0
      if (paired) pairing.value = false
    }
  } catch {
    if (alive) issue.value = '连接状态更新失败，请刷新核实'
  } finally {
    polling = false
  }
}
async function load() {
  const ticket = ++seq
  try {
    const list = await api<Person[]>(root + '/contacts')
    if (alive && ticket === seq) contacts.value = list
  } finally {
    if (alive && ticket === seq) loaded.value = true
  }
}
onMounted(() => {
  void load()
  void refresh()
  timer = window.setInterval(() => {
    clock.value = Date.now()
    if (pair.value && !seconds.value) pair.value = ''
    if (!document.hidden && clock.value - stamp > (pair.value ? 2300 : 14500)) {
      stamp = clock.value
      void refresh()
    }
  }, 1000)
})
onUnmounted(() => {
  alive = false
  seq++
  window.clearInterval(timer)
  pair.value = ''
})
listen(['wechat'], refresh, false, false)
watch(tab, () => {
  result.value = ''
})

async function call(endpoint: string, data: Row = {}) {
  if (busy.value || !alive) throw Error('上一项操作尚未完成')
  busy.value = endpoint
  try {
    const reply = await api(root + '/' + endpoint, 'POST', data)
    if (!alive) throw Error('工作区已切换')
    return reply
  } finally {
    busy.value = ''
    void refresh()
  }
}
async function setup() {
  if (
    !window.isSecureContext ||
    (!location.origin.startsWith('https://') && location.hostname !== '127.0.0.1')
  ) {
    issue.value = '配对请使用 HTTPS 或电脑本机的 127.0.0.1 地址'
    return
  }
  const value = await api(root + '/pair', 'POST', {})
  if (!alive) return
  pair.value = location.origin + ' ' + value.code
  end.value = Date.now() + 1000 * value.expires_in
  clock.value = Date.now()
  await refresh()
}
async function disconnect() {
  if (
    !(await confirm(
      desktop.value.connected
        ? '断开后任务将暂停，已开始的操作请在电脑微信核对。'
        : '取消本次配对并使配对信息失效？',
    ))
  )
    return
  await api(root + '/disconnect', 'POST', {})
  pair.value = ''
  pairing.value = false
  await refresh()
}
async function check(op: 'identify' | 'probe') {
  const reviewed: Desktop = await call(op)
  status.value = { ...status.value, desktop: reviewed }
  if (reviewed.verified) ok('已核对当前微信')
}
async function sync() {
  const action = tab.value
  const r = await call('read/' + action)
  if (tab.value === action)
    result.value =
      '本次读取 ' +
      r.count +
      ' 个名称，新增 ' +
      r.added +
      ' 个。' +
      (r.duplicates ? '有重名，已标记为待核对。' : '未出现的旧记录已保留。')
  await load()
}
function goTask(id: number) {
  tab.value = 'jobs'
  jobId.value = id
}
function composeFor(list: Person[], preset = '') {
  compose.value?.show('send', list, preset)
}
function applyFor() {
  compose.value?.show('apply', [])
}
defineExpose({ tasks: () => begin('jobs') })
function begin(t: string) {
  tab.value = t
  jobId.value = 0
}
</script>
<template>
  <div class="stack wx-board">
    <section class="panel wx-device" :class="{ ready }" aria-label="电脑连接">
      <div class="device-line">
        <span class="pc">
          <Monitor :size="22" />
          <i />
        </span>
        <div class="flex">
          <div class="row">
            <strong>{{ heading }}</strong>
            <small v-if="desktop.connected">
              微信 {{ desktop.client || '未识别' }} · pywechat {{ desktop.sdk || '未就绪' }}
            </small>
          </div>
          <p>{{ issue || note }}</p>
        </div>
      </div>
      <div class="actions">
        <template v-if="desktop.connected">
          <el-button
            v-if="desktop.state === 'ready' && !ready"
            type="primary"
            :loading="busy === 'identify'"
            :icon="ShieldCheck"
            :disabled="!!busy"
            @click="check('identify')"
          >
            核对微信账号
          </el-button>
          <el-button
            :icon="RefreshCw"
            :loading="busy === 'probe'"
            :disabled="!!busy"
            @click="check('probe')"
          >
            检查环境
          </el-button>
          <el-button :icon="Link2Off" @click="disconnect">断开</el-button>
        </template>
        <template v-else>
          <el-button v-if="loaded && !contacts.length" text @click="$emit('remove')">
            移除空工作区
          </el-button>
          <el-button :icon="Link2" type="primary" @click="pairing = true">
            {{ desktop.pending ? '查看配对' : '连接电脑' }}
          </el-button>
        </template>
        <button class="icon-btn" title="微信接入帮助" aria-label="微信接入帮助" @click="pairing = true">
          <CircleHelp :size="18" />
        </button>
      </div>
    </section>
    <div class="panel">
      <div class="wx-tabs" role="group" aria-label="微信业务">
        <button v-for="t in tabs" :key="t.id" :aria-pressed="tab === t.id" @click="begin(t.id)">
          <component :is="t.icon" :size="16" />
          {{ t.text }}
          <span v-if="t.count !== undefined">{{ t.count }}</span>
        </button>
      </div>
      <div v-if="busy" role="status" class="note wx-result">
        已请求 Windows 助手，请查看电脑上的确认窗口。处理期间请勿切换微信账号。
      </div>
      <div v-if="result" role="status" class="note green wx-result">{{ result }}</div>
      <template v-if="kind || tab === 'follow'">
        <WeChatDirectory
          :key="tab"
          :contacts="contacts"
          :root="root"
          :kind="kind"
          :ready="ready"
          :loading="!loaded"
          :busy="!!busy"
          :run="call"
          @reload="load"
          @compose="composeFor"
        >
          <el-button v-if="kind === 'user'" :icon="UserRoundPlus" @click="applyFor">添加好友</el-button>
          <el-button
            v-if="kind"
            :icon="RefreshCw"
            type="primary"
            :disabled="!ready || !!busy"
            @click="sync"
          >
            {{ kind === 'user' ? '同步好友' : '同步群聊' }}
          </el-button>
        </WeChatDirectory>
      </template>
      <WeChatTasks
        v-else-if="tab === 'jobs'"
        :root="root"
        :ready="ready"
        :focus="jobId"
        @apply="applyFor"
      />
      <WeChatActivity
        v-else
        :key="tab"
        :contacts="contacts"
        :mode="tab"
        :ready="ready"
        :busy="!!busy"
        :run="call"
        @compose="composeFor"
        @apply="applyFor"
      />
    </div>
    <WeChatCompose ref="compose" :root="root" :ready="ready" @created="goTask" />
    <el-dialog v-model="pairing" title="连接 Windows 微信助手" width="515px" append-to-body>
      <div class="stack wx-steps">
        <p>
          <b>1　打开电脑微信</b>
          请在 Windows 登录个人微信
          4.x，并让主窗口保持可见。手机上也能管理任务，实际操作需要这台电脑在线。
        </p>
        <p>
          <b>2　双击「启动微信助手.cmd」</b>
          解压财宝 Windows x64 完整包。首次运行会联网准备 pywechat 组件。
          <a :href="archive" target="_blank" rel="noopener noreferrer">
            <Download :size="14" />
            下载财宝 Windows 完整包
          </a>
        </p>
        <p>
          <b>3　配对并核对账号</b>
          在下方生成并复制配对信息，粘贴到助手窗口，核对服务器地址后回车。回到工作台点击「核对微信账号」。
        </p>
        <div class="note amber">
          配对信息仅供本人使用。退出财宝账号或关闭助手会断开连接。微信密码和登录二维码只在微信内处理。
        </div>
        <div v-if="!desktop.connected" class="actions">
          <el-button v-if="pair" type="primary" :icon="ClipboardCopy" @click="copy(pair)">
            复制配对信息 · {{ seconds }} 秒
          </el-button>
          <el-button :type="pair ? 'default' : 'primary'" @click="setup">
            {{ pair || desktop.pending ? '重新生成' : '生成配对信息' }}
          </el-button>
          <el-button v-if="pair || desktop.pending" link @click="disconnect">取消配对</el-button>
        </div>
      </div>
    </el-dialog>
  </div>
</template>
<style scoped>
.wx-board {
  gap: 18px;
}
.wx-device {
  padding: 20px 23px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
}
.device-line {
  display: flex;
  align-items: center;
  gap: 15px;
  flex: 1 1 370px;
  min-width: 0;
}
.device-line .row {
  flex-wrap: wrap;
  gap: 4px 10px;
}
.device-line p {
  font-size: 13px;
  line-height: 1.65;
  margin-top: 5px;
}
.pc {
  height: 46px;
  width: 46px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 14px;
  background: var(--fog);
  color: var(--muted);
  position: relative;
}
.pc i {
  position: absolute;
  right: 0;
  bottom: 0;
  width: 13px;
  height: 13px;
  border-radius: 50%;
  border: 2px solid var(--card);
  background: var(--muted);
}
.ready .pc {
  background: color-mix(in srgb, #16b77a 13%, var(--card));
  color: var(--good, #139b71);
}
.ready .pc i {
  background: #14ad78;
}
.wx-tabs {
  padding: 0 20px;
  display: flex;
  gap: 22px;
  border-bottom: 1px solid var(--line);
  overflow: auto;
  scrollbar-width: thin;
}
.wx-tabs button {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--muted);
  border-bottom: 2px solid transparent;
  flex: none;
  min-height: 55px;
  font-size: 14px;
}
.wx-tabs button[aria-pressed='true'] {
  color: var(--primary);
  font-weight: 600;
  border-color: var(--primary);
}
.wx-tabs button:hover {
  color: var(--primary);
}
.wx-tabs span {
  background: var(--fog);
  border-radius: 7px;
  padding: 1px 6px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.wx-tabs [aria-pressed='true'] span {
  background: var(--pale);
}
.wx-result {
  margin: 16px 20px 0;
}
.wx-steps {
  gap: 16px;
}
.wx-steps p {
  line-height: 1.8;
}
.wx-steps b {
  display: block;
  color: var(--title, var(--body));
  font-size: 15px;
  margin-bottom: 3px;
}
.wx-steps a {
  display: flex;
  align-items: center;
  gap: 6px;
}
@media (max-width: 700px) {
  .wx-device {
    padding: 15px;
  }
  .pc {
    width: 38px;
    height: 38px;
  }
  .wx-tabs {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 3px;
    padding: 6px;
  }
  .wx-tabs button {
    justify-content: center;
    min-height: 38px;
    border-radius: 8px;
    border: none;
    font-size: 13px;
    gap: 4px;
  }
  .wx-tabs button[aria-pressed='true'] {
    background: var(--pale);
  }
  .wx-tabs span {
    font-size: 11px;
    padding: 0 3px;
  }
  .wx-tabs svg {
    display: none;
  }
  .wx-board {
    gap: 12px;
  }
  .wx-result {
    margin: 12px;
  }
}
</style>
