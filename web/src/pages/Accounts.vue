<script setup lang="ts">
import AccountCategories from '../components/AccountCategories.vue'
import GroupImport from '../components/GroupImport.vue'
import AccountUsage from '../components/AccountUsage.vue'
import ConnectionGuide from '../components/ConnectionGuide.vue'
import QQScan from '../components/QQScan.vue'
import IcaScan from '../components/IcaScan.vue'
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Copy,
  Search,
  Info,
  Settings2,
  QrCode,
  RefreshCw,
  ArrowRight,
  Power,
  Logs,
  KeyRound,
  Link2,
  Check,
  ChevronRight,
} from 'lucide-vue-next'
import {
  api,
  listen,
  state,
  ok,
  warn,
  nameOf,
  isAdmin,
  canWrite,
  choose,
  copy,
  clone,
  fmt,
  randomKey,
  loadAccounts,
  confirm,
  type Row,
} from '../state'
const route = useRoute(),
  router = useRouter()
const organizing = ref<InstanceType<typeof AccountCategories>>()
const transfer = ref<InstanceType<typeof GroupImport>>()
const categories = computed(() =>
  [...new Set<string>(state.accounts.map((a) => a.category).filter(Boolean))].sort(),
)
const groupFilter = ref('')
async function grouped() {
  groupFilter.value = ''
  await loadAccounts()
}
function visitGroup(id: number) {
  choose(id)
  void router.push('/requests?tab=groups')
}
const filter = ref('all'),
  search = ref('')
const usage = ref<Row>(),
  usageFailed = ref(false)
const available = computed(() =>
  state.accounts.filter((a) => {
    const term = search.value.trim().toLowerCase()
    return (
      (filter.value === 'all' ||
        (filter.value === 'online'
          ? a.online
          : filter.value === 'check'
            ? a.enabled && !a.online
            : !a.enabled)) &&
      (!groupFilter.value ||
        (groupFilter.value === 'none' ? !a.category : a.category === groupFilter.value.slice(2))) &&
      [a.qq, a.nickname, a.label, a.category, a.protocol].some((field) =>
        String(field || '')
          .toLowerCase()
          .includes(term),
      )
    )
  }),
)
const views = computed(() => [
  { key: 'all', name: '全部账号', n: state.accounts.length },
  { key: 'online', name: '在线', n: state.accounts.filter((a) => a.online).length },
  { key: 'check', name: '等待连接', n: state.accounts.filter((a) => a.enabled && !a.online).length },
  { key: 'stopped', name: '已停止', n: state.accounts.filter((a) => !a.enabled).length },
])
let usageVersion = 0,
  usageTimer = 0
async function loadUsage() {
  if (!state.accounts.length || document.hidden) return
  const version = ++usageVersion
  try {
    const result = await api('/account-usage', 'GET', undefined, true)
    if (version === usageVersion) {
      usage.value = result
      usageFailed.value = false
    }
  } catch {
    if (version === usageVersion) usageFailed.value = true
  }
}
listen(['contacts', 'jobs', 'messages', 'accounts'], loadUsage, true, false)
onMounted(() => {
  usageTimer = window.setInterval(loadUsage, 15000)
  document.addEventListener('visibilitychange', loadUsage)
})
onUnmounted(() => {
  usageVersion++
  clearInterval(usageTimer)
  document.removeEventListener('visibilitychange', loadUsage)
})
const scan = ref<InstanceType<typeof QQScan>>()
const ica = ref<InstanceType<typeof IcaScan>>()
const checkId = ref(0),
  results = ref<Row[]>([])
const actions: Row = {
  get_login_info: '账号身份',
  get_status: '状态查询',
  get_version_info: '版本信息',
  get_friend_list: '好友名单',
  get_group_list: '群组名单',
  get_group_member_info: '指定群成员',
  get_group_member_list: '群成员列表',
  send_private_msg: '好友发送',
  send_group_msg: '群聊发送',
  set_friend_add_request: '好友审批',
  set_group_add_request: '入群审批',
  add_friend: '主动添加群友',
  add_group: '主动申请入群',
}
async function refresh() {
  const id = checkId.value
  if (id) {
    const data = await api('/accounts/' + id + '/capabilities')
    if (id === checkId.value) results.value = data
  }
}
watch(checkId, () => {
  results.value = []
  refresh()
})
listen(['capabilities', 'accounts'], refresh, false, false)
const edit = ref(false),
  busy = ref(false),
  id = ref(0),
  form = ref<Row>({}),
  tab = ref('connection'),
  detail = ref(0)
const selected = computed(() => state.accounts.find((a) => a.id === detail.value))
function address(id: number) {
  return location.origin.replace(/^http/, 'ws') + '/onebot/' + id
}
function useScan(a?: Row, expectedQQ = '') {
  detail.value = 0
  scan.value?.open(a, expectedQQ)
}
function show(a?: Row) {
  id.value = a?.id || 0
  form.value = {
    paired: !!a?.paired,
    qq: a?.qq || '',
    label: a?.label || '',
    token: '',
    login_url: a?.login_url || '',
    policy: clone(
      a?.policy || {
        friend_keywords: '',
        first_reply: '',
        welcome: '',
        dedup_seconds: 300,
        pause_after: 3,
      },
    ),
  }
  edit.value = true
  tab.value = 'connection'
}
async function save() {
  if (!form.value.qq || (!id.value && !form.value.token)) return warn('请填写 QQ 号和令牌')
  busy.value = true
  try {
    const v = await api('/accounts' + (id.value ? '/' + id.value : ''), id.value ? 'PUT' : 'POST', {
      qq: form.value.qq,
      label: form.value.label,
      token: form.value.token,
      login_url: form.value.login_url,
      policy: form.value.policy,
    })
    await loadAccounts()
    choose(v.id)
    edit.value = false
    form.value.token = ''
    ok()
    if (!id.value) detail.value = v.id
  } finally {
    busy.value = false
  }
}
async function control(a: Row, action: string) {
  if (
    action !== 'start' &&
    !(await confirm(
      a.protocol === 'icalingua'
        ? action === 'stop'
          ? '将关闭本机 Icalingua++ 连接并保留登录资料。未完成的申请不会自动重发。'
          : '将使用已保存的登录状态重连，若状态过期请重新扫码。'
        : action === 'stop'
          ? '将断开运营连接并停止接受新连接。QQ 客户端仍会保持登录，已安排的任务可能失败。'
          : '将关闭当前连接，请确认协议端已开启自动重连。',
    ))
  )
    return
  await api('/accounts/' + a.id + '/connection/' + action, 'POST')
  await loadAccounts()
  ok(action === 'stop' ? '已停止接入' : '等待协议端连接')
}
function go(a: Row, path: string) {
  choose(a.id)
  router.push(path)
}
onMounted(openLogin)
watch(() => route.query.new, openLogin, { flush: 'post' })
function openLogin() {
  if (route.path === '/accounts' && route.query.new && isAdmin.value) {
    if (route.query.new === 'icalingua') ica.value?.open()
    else scan.value?.open()
    router.replace('/accounts')
  }
}
</script>
<template>
  <Heading note="接入个人 QQ，独立管理每个账号的登录方式和好友规则。">
    <el-button v-if="isAdmin" @click="router.push('/wechat')">接入微信</el-button>
    <el-button :icon="Logs" @click="router.push('/logs?area=connection')">连接日志</el-button>
    <el-button v-if="isAdmin" :icon="QrCode" type="default" @click="ica?.open()">
      Icalingua++ 登录
    </el-button>
    <el-button
      v-if="isAdmin && state.accounts.length"
      type="primary"
      :icon="QrCode"
      @click="scan?.open()"
    >
      扫码登录
    </el-button>
  </Heading>
  <div class="stack">
    <section v-if="isAdmin" class="login-methods" aria-label="两种登录方式">
      <div>
        <b>NapCat · 扫码登录个人 QQ</b>
        <p>服务器自动启动 QQ。新版服务器支持按 QQ 号或选群友直接申请，兼容性以申请中心显示为准。</p>
      </div>
      <div>
        <b>Icalingua++ · 批量添加好友</b>
        <p>想在财宝批量添加好友，请选择 Icalingua++ 登录。无需同群，核对名单后逐条提交。</p>
      </div>
    </section>
    <ConnectionGuide v-if="!state.accounts.length" @create="scan?.open()" />
    <template v-else>
      <div class="account-tools between">
        <div class="views" role="group" aria-label="账号状态">
          <button
            v-for="v in views"
            :key="v.key"
            :aria-pressed="filter === v.key"
            @click="filter = v.key"
          >
            {{ v.name }}
            <span>{{ v.n }}</span>
          </button>
        </div>
        <div class="actions category-tools">
          <el-input
            v-if="state.accounts.length > 1"
            v-model="search"
            placeholder="搜索账号、昵称或协议"
            :prefix-icon="Search"
            clearable
          />
          <el-select
            v-if="categories.length"
            v-model="groupFilter"
            clearable
            aria-label="按账号分类筛选"
            placeholder="全部分类"
          >
            <el-option value="none" label="未分类" />
            <el-option v-for="v in categories" :key="v" :value="'c:' + v" :label="v" />
          </el-select>
          <AccountCategories
            v-if="isAdmin"
            ref="organizing"
            channel="qq"
            :items="state.accounts"
            @changed="grouped"
          />
          <el-button v-if="canWrite" @click="transfer?.show(state.aid)">跨账号导入群聊</el-button>
        </div>
      </div>
      <div class="ac-grid" :class="{ solo: available.length === 1 }">
        <section
          v-for="a in available"
          :key="a.id"
          class="panel account-card"
          :class="{ selected: a.id === state.aid }"
        >
          <div class="account-main pad">
            <div class="row identity">
              <Face :name="nameOf(a)" :qq="a.qq" :size="48" />
              <div class="flex">
                <h3 class="clamp">{{ nameOf(a) }}</h3>
                <p class="clamp">QQ {{ a.qq }} {{ a.label ? a.nickname : '' }}</p>
              </div>
              <Badge
                :color="a.online ? 'good' : a.enabled ? 'warn' : 'neutral'"
                :label="
                  a.online ? '在线' : a.enabled ? (a.connected ? 'QQ 离线' : '等待连接') : '已停止'
                "
              />
            </div>
            <div class="between account-scope">
              <button
                v-if="isAdmin"
                class="text-link category-name"
                :title="a.category || '设置账号分类'"
                @click="organizing?.show(a)"
              >
                {{ a.category || '设置分类' }}
              </button>
              <small v-else>{{ a.category || '未分类' }}</small>
              <span v-if="a.id === state.aid" class="row">
                <Check :size="15" />
                当前使用的账号
              </span>
              <button v-else class="text-link" @click="choose(a.id)">
                切换为当前账号
                <ChevronRight :size="14" />
              </button>
            </div>
            <div class="properties">
              <div class="between">
                <span>接入协议</span>
                <b>{{ a.protocol === 'icalingua' ? 'Icalingua++' : 'NapCat' }}</b>
              </div>
              <div class="between">
                <span>账号核验</span>
                <b :class="{ green: a.personal_verified }">
                  {{
                    a.personal_verified
                      ? '个人 QQ · 已核验'
                      : a.paired
                        ? '个人 QQ · 等待连接'
                        : '手动接入 · 未核验客户端'
                  }}
                </b>
              </div>
              <div class="between" v-if="a.paired && a.qq_version">
                <span>电脑 QQ</span>
                <b>{{ a.qq_version }}</b>
              </div>
              <div class="between">
                <span>协议端</span>
                <b>{{ a.version || '未报告版本' }}</b>
              </div>
              <div class="between">
                <span>最后在线检查</span>
                <b>{{ fmt(a.seen) }}</b>
              </div>
              <div class="between">
                <span>AI 回复</span>
                <b :class="{ green: a.ai_enabled }">{{ a.ai_enabled ? '已开启' : '已关闭' }}</b>
              </div>
            </div>
            <div class="actions access">
              <el-button
                v-if="isAdmin && a.paired"
                :icon="QrCode"
                :disabled="!a.enabled"
                @click="a.protocol === 'icalingua' ? ica?.open(a) : scan?.open(a)"
                v-show="a.protocol !== 'icalingua' || !a.online"
              >
                {{ a.online ? '登录管理' : '重新登录' }}
              </el-button>
              <el-button v-else-if="isAdmin" :icon="Link2" @click="detail = a.id">接入与扫码</el-button>
              <el-button
                v-if="isAdmin && !a.online && !a.connected"
                @click="a.protocol === 'icalingua' ? scan?.open(a) : ica?.open(a)"
              >
                切至 {{ a.protocol === 'icalingua' ? 'NapCat' : 'Icalingua++' }}
              </el-button>
              <el-button v-if="isAdmin" :icon="Settings2" @click="show(a)">账号配置</el-button>
              <el-button v-if="canWrite && state.accounts.length > 1" @click="transfer?.show(a.id)">
                导出群聊给其他账号
              </el-button>
              <el-button :icon="Logs" @click="go(a, '/logs?area=connection&aid=' + a.id)">
                日志
              </el-button>
            </div>
          </div>
          <AccountUsage
            :account="a"
            :usage="usage?.accounts[a.id]"
            :updated="usage?.ts"
            :failed="usageFailed"
            @visit="(path) => go(a, path)"
            @retry="loadUsage"
          />
          <div class="bottom between">
            <button class="text-link" @click="checkId = a.id">接口回执</button>
            <button class="text-link" @click="go(a, '/tasks')">
              独立任务
              <ChevronRight :size="15" />
            </button>
            <div class="row" v-if="isAdmin">
              <button class="text-link" v-if="a.enabled" @click="control(a, 'reconnect')">
                <RefreshCw :size="14" />
                重连
              </button>
              <button
                class="text-link"
                :class="{ danger: a.enabled }"
                @click="control(a, a.enabled ? 'stop' : 'start')"
              >
                <Power :size="14" />
                {{ a.enabled ? '停止接入' : '启用接入' }}
              </button>
            </div>
          </div>
        </section>
      </div>
      <div class="panel" v-if="!available.length">
        <Empty title="没有匹配的账号">
          <el-button
            @click="
              () => {
                filter = 'all'
                groupFilter = ''
                search = ''
              }
            "
          >
            清除筛选
          </el-button>
        </Empty>
      </div>
    </template>
    <p class="note account-tips">
      <Info :size="16" />
      <span>
        服务器已启用 QQ 服务时，点「扫码登录个人
        QQ」即可。批量入群和好友申请以申请中心的接入能力检查为准。切换登录方式前，请先停止接入并退出原设备上的
        QQ。
      </span>
    </p>
  </div>
  <IcaScan v-if="isAdmin" ref="ica" @napcat="useScan" />
  <QQScan v-if="isAdmin" ref="scan" @manual="show()" />
  <el-drawer
    v-model="edit"
    size="550px"
    :title="id ? '账号配置' : '手动配置 NapCat'"
    destroy-on-close
    :close-on-click-modal="false"
  >
    <el-form label-position="top" @submit.prevent>
      <el-tabs v-model="tab">
        <el-tab-pane label="接入信息" name="connection">
          <el-form-item label="QQ 号" required>
            <el-input
              v-model="form.qq"
              :disabled="!!id"
              placeholder="填写要登录的 QQ 号码"
              maxlength="16"
            />
          </el-form-item>
          <el-form-item label="账号别名">
            <el-input v-model="form.label" placeholder="用于区分不同团队或用途" maxlength="80" />
          </el-form-item>
          <div v-if="form.paired" class="note">已通过扫码接入个人 QQ。消息连接由财宝自动配置。</div>
          <template v-else>
            <el-form-item label="OneBot 访问令牌" :required="!id">
              <div class="row wide">
                <el-input
                  v-model="form.token"
                  type="password"
                  show-password
                  autocomplete="new-password"
                  :placeholder="id ? '留空保留原令牌' : '至少 16 位，需与协议端相同'"
                />
                <el-button @click="form.token = randomKey()" :icon="KeyRound">生成</el-button>
                <el-button
                  :disabled="!form.token"
                  @click="copy(form.token)"
                  :icon="Copy"
                  title="复制令牌"
                />
              </div>
              <div class="hint">请在保存前复制到协议端。保存后不再回显，轮换令牌会断开已有连接。</div>
            </el-form-item>
            <el-form-item label="协议端登录页（可选）">
              <el-input v-model="form.login_url" placeholder="外部 WebUI 地址，不能包含令牌或参数" />
              <p class="hint">仅限你信任的地址。可从接入面板跳转并用手机 QQ 扫码。</p>
            </el-form-item>
            <div class="note green">
              仅支持个人 QQ 的 NapCat.Onebot v11。保存后获得反向 WebSocket 地址。需启用 Universal
              通用连接、数组消息和自动重连。
            </div>
          </template>
        </el-tab-pane>
        <el-tab-pane label="好友规则" name="rules">
          <el-form-item
            v-if="!form.policy.friend_mode || form.policy.friend_mode === 'keywords'"
            label="自动通过申请的关键词"
          >
            <el-input
              v-model="form.policy.friend_keywords"
              placeholder="多个关键词用逗号分隔，留空则人工处理"
            />
            <p class="hint">好友验证信息包含任意关键词时通过。通过申请不会自动授予推广权限。</p>
          </el-form-item>
          <div class="note" v-if="id" style="margin-bottom: 16px">
            <span>
              审批方式 ·
              {{
                form.policy.friend_mode === 'all'
                  ? '全部通过'
                  : form.policy.friend_mode === 'exact'
                    ? '完整匹配'
                    : form.policy.friend_mode !== 'off' && form.policy.friend_keywords
                      ? '包含关键词'
                      : '人工审核'
              }}
            </span>
            <button
              type="button"
              class="text-link"
              @click="
                () => {
                  edit = false
                  choose(id)
                  router.push('/requests?tab=rules')
                }
              "
            >
              在申请中心设置规则和每日上限
              <ArrowRight :size="14" />
            </button>
          </div>
          <el-form-item label="新好友欢迎语">
            <el-input
              v-model="form.policy.welcome"
              type="textarea"
              :rows="4"
              placeholder="收到新增好友通知后发送，留空关闭"
            />
          </el-form-item>
          <el-form-item label="新好友首条消息自动回复">
            <el-input
              v-model="form.policy.first_reply"
              type="textarea"
              :rows="4"
              placeholder="首次私聊时回复，留空关闭"
            />
          </el-form-item>
          <div class="note">
            只向已授权客户发送。退订、敏感问题、待人工处理和已匹配工作流的消息优先。
          </div>
        </el-tab-pane>
        <el-tab-pane label="重复与失败保护" name="safe">
          <div class="form-grid">
            <el-form-item label="相同内容拦截时长（秒）">
              <el-input-number v-model="form.policy.dedup_seconds" :min="30" :max="86400" />
            </el-form-item>
            <el-form-item label="连续失败多少次后暂停">
              <el-input-number v-model="form.policy.pause_after" :min="1" :max="10" />
            </el-form-item>
          </div>
          <div class="note">同一对象的重复内容会被拦截。回执不明时请先在 QQ 核实，避免重复发送。</div>
        </el-tab-pane>
      </el-tabs>
    </el-form>
    <template #footer>
      <el-button @click="edit = false">取消</el-button>
      <el-button type="primary" :loading="busy" @click="save">
        {{ id ? '保存配置' : '保存并获取地址' }}
      </el-button>
    </template>
  </el-drawer>
  <el-dialog :model-value="!!selected" @close="detail = 0" width="570px" title="接入与扫码">
    <div class="stack" v-if="selected">
      <div class="between">
        <h3>{{ selected.qq }}</h3>
        <Badge
          :value="selected.online ? 'online' : 'pending'"
          :label="selected.online ? '在线' : '未在线'"
        />
      </div>
      <el-button
        v-if="selected.enabled && !selected.connected"
        :icon="QrCode"
        type="primary"
        @click="useScan(selected)"
      >
        改用个人 QQ 扫码登录
      </el-button>
      <p>手动接入步骤</p>
      <p>1. 打开自己的 NapCat，在可信的登录页用手机 QQ 扫码。</p>
      <div v-if="selected.login_url">
        <a :href="selected.login_url" target="_blank" rel="noopener noreferrer" class="text-link">
          <QrCode :size="18" />
          打开协议端扫码登录
          <ArrowRight :size="15" />
        </a>
        <p class="hint break">{{ selected.login_url }}</p>
      </div>
      <div class="note" v-else>
        尚未配置登录页，请从外部协议端完成扫码。OneBot 11 没有统一的二维码接口。
      </div>
      <p>2. 在协议端添加反向 WebSocket 客户端，选择通用连接。填写与后台相同的访问令牌及以下地址。</p>
      <div class="row">
        <el-input readonly :model-value="address(detail)" />
        <el-button :icon="Copy" @click="copy(address(detail))">复制</el-button>
      </div>
      <p class="hint">
        如果协议端部署在其他主机，请替换为对方可达的主机与端口。受登录保护的云预览地址不能直接用作外部回调。
      </p>
      <p>3. 启用连接后，本页会实时显示身份核验和在线状态。再到好友或群组管理同步名单。</p>
    </div>
  </el-dialog>
  <el-drawer :model-value="!!checkId" @close="checkId = 0" size="550px" title="当前连接的接口回执">
    <div class="note">
      仅显示协议端在本次连接中对实际操作的最后一次响应。未验证表示尚无回执。不会为了测试而主动发消息或处理申请。
    </div>
    <article v-for="r in results" :key="r.action" class="between observation">
      <div class="flex">
        <b>{{ actions[r.action] }}</b>
        <p class="mono">{{ r.action }}</p>
      </div>
      <div class="column end" style="align-items: end">
        <Badge
          :color="!r.at ? 'neutral' : r.ok ? 'good' : 'bad'"
          :label="
            !r.at ? '未验证' : r.ok ? '返回成功' : r.code === null ? '无有效回执' : '返回码 ' + r.code
          "
        />
        <small class="muted" v-if="r.at">{{ fmt(r.at, true) }} · {{ r.ms }} ms</small>
      </div>
    </article>
  </el-drawer>
  <GroupImport
    v-if="canWrite"
    ref="transfer"
    channel="qq"
    :accounts="state.accounts"
    @visit="visitGroup"
  />
</template>
<style scoped>
.category-name {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  display: inline-block;
  max-width: 48%;
  text-align: left;
}
.category-tools .el-input {
  max-width: 220px;
}
.category-tools .el-select {
  max-width: 150px;
}
@media (max-width: 680px) {
  .category-tools {
    width: 100%;
  }
  .category-tools .el-input {
    max-width: none;
    flex: 1 1 55%;
  }
  .category-tools .el-select {
    flex: 1 1 34%;
  }
}
.login-methods {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 270px), 1fr));
  gap: 12px;
}
.login-methods > div {
  background: var(--surface, var(--pale));
  border: 1px solid var(--stroke);
  border-radius: 14px;
  padding: 15px 18px;
}
.login-methods b {
  font-size: 14px;
}
.login-methods p {
  margin: 5px 0 0;
  color: var(--body);
  line-height: 1.6;
  font-size: 13px;
}

.account-card {
  position: relative;
  display: flex;
  flex-direction: column;
}
.account-card.selected {
  border-color: var(--el-color-primary-light-7);
}
.account-card .identity p {
  font-size: 13px;
  margin-top: 4px;
}
.account-card .identity {
  gap: 13px;
}
.account-card .account-main {
  background: linear-gradient(155deg, var(--pale), var(--card) 44%);
  display: flex;
  flex-direction: column;
  flex: 1;
}
.account-card .usage {
  border-top: 1px solid var(--line);
}
.account-card .properties {
  flex: 1;
}
.account-card .bottom {
  margin-top: auto;
}
.account-card .text-link.danger {
  color: var(--danger);
}
.account-card .text-link.danger:hover {
  text-decoration: underline;
}
.account-card .access {
  margin-top: auto;
}
.account-tools {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}
.account-tools .el-input {
  width: min(100%, 284px);
}
.views {
  display: flex;
  gap: 5px;
  flex-wrap: wrap;
}
.views button {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 11px;
  color: var(--body);
  font-size: 13px;
  border-radius: 10px;
}
.views button[aria-pressed='true'],
.views button:hover {
  color: var(--primary);
  background: var(--card);
  box-shadow: var(--shadow);
  font-weight: 580;
}
.views span {
  font-weight: 620;
}
.account-tips {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.account-tips svg {
  flex: none;
  margin-top: 3px;
  color: var(--primary);
}
@media (min-width: 1090px) {
  .ac-grid.solo {
    grid-template-columns: 1fr;
  }
  .solo .account-card {
    display: grid;
    grid-template-columns: 1.04fr 1fr;
  }
  .solo .account-card .usage {
    align-self: stretch;
    padding: 26px 30px;
    gap: 18px;
    border-top: 0;
    border-left: 1px solid var(--line);
  }
  .solo .account-card .account-main {
    padding: 26px 30px;
  }
  .solo .account-card .identity h3 {
    font-size: 18px;
  }
  .solo .bottom {
    grid-column: 1/-1;
    padding-inline: 30px;
    justify-content: flex-start;
    gap: 28px;
  }
  .solo .bottom .row {
    margin-left: auto;
  }
  .solo .bottom button {
    font-size: 13px;
    min-height: 26px;
  }
}
@media (max-width: 680px) {
  .account-tools .el-input {
    width: 100%;
  }
  .views {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    width: 100%;
  }
  .views button {
    height: 40px;
    justify-content: space-between;
    padding-inline: 14px;
  }
}
.account-card .access .el-button {
  flex: auto;
}
.account-scope {
  font-size: 12px;
  margin-top: 14px;
}
.account-scope span {
  color: var(--primary);
  gap: 5px;
}
.properties {
  padding: 12px 0;
  border-block: 1px solid var(--line);
}
.bottom button {
  font-size: 12px;
}
.bottom .row {
  gap: 14px;
}
@media (max-width: 540px) {
  .account-card .bottom {
    padding: 12px 15px;
    gap: 10px;
  }
  .account-card .bottom .row {
    gap: 10px;
  }
  .access {
    gap: 6px;
  }
  .access .el-button {
    padding-inline: 7px;
    font-size: 12px;
  }
  .properties .between {
    line-height: 1.6;
    min-height: 33px;
  }
  .properties b {
    text-align: right;
  }
  .bottom button {
    min-height: 34px;
  }
}

.observation {
  border-bottom: 1px solid var(--line);
  padding: 14px 0;
  font-size: 13px;
}
.bottom {
  flex-wrap: wrap;
}
.ac-grid {
  display: grid;
  gap: 18px;
  grid-template-columns: repeat(auto-fill, minmax(min(375px, 100%), 1fr));
}
.properties {
  font-size: 13px;
  color: var(--muted);
  line-height: 2.45;
  margin: 17px 0;
}
.properties b {
  font-weight: 500;
  color: var(--body);
  max-width: 70%;
  overflow-wrap: anywhere;
}
.bottom {
  padding: 13px 22px;
  border-top: 1px solid var(--line);
  background: var(--fog);
}
.el-form {
  padding-top: 4px;
}
</style>
