<script setup lang="ts">
import { ref, watch, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  RefreshCw,
  Ellipsis,
  Plus,
  Search,
  ClipboardList,
  Tags,
  Download,
  Upload,
  CalendarPlus,
  Star,
  History,
  UserCheck,
  UsersRound,
  SlidersHorizontal,
  Bookmark,
  Check,
  X,
  ListFilter,
  UserRoundPlus,
  Send,
} from 'lucide-vue-next'
import {
  compactScreen,
  api,
  state,
  selected,
  query,
  listen,
  ok,
  warn,
  base,
  nameOf,
  stages,
  consents,
  canWrite,
  isAdmin,
  clone,
  fmt,
  tickets,
  fileText,
  confirm,
  type Row,
} from '../state'
import DirectorySegments from '../components/DirectorySegments.vue'
import OrganizeContacts from '../components/OrganizeContacts.vue'
import GroupFriends from '../components/GroupFriends.vue'
import CreateChat from '../components/CreateChat.vue'
import FriendActions from '../components/FriendActions.vue'
const friendActions = ref<InstanceType<typeof FriendActions>>()
const groupFriends = ref<InstanceType<typeof GroupFriends>>()
const compact = compactScreen()
const route = useRoute(),
  router = useRouter()
const group = route.path === '/groups',
  crm = route.path === '/crm',
  kind = group ? 'group' : 'user'
const label = group ? '群组' : crm ? '客户' : '好友'
const friends = !group && !crm
const note = group
  ? '同步已加入的群聊，设置群运营权限与入群审批。'
  : crm
    ? '管理客户来源、跟进进度、联系授权与成交状态。'
    : '勾选好友可发起群聊，也可以向已授权的好友群发通知。'
const q = ref(typeof route.query.q === 'string' ? route.query.q.slice(0, 100) : ''),
  consent = ref(''),
  category = ref(''),
  stage = ref(''),
  page = ref(1),
  data = ref<Row>({ items: [], total: 0 })
const expanded = ref(false)
const selecting = ref(false),
  selection = ref<Row[]>([])
const segment = computed({
  get: () => (crm ? stage.value : consent.value),
  set: (value: string) => {
    if (crm) stage.value = value
    else consent.value = value
  },
})
watch(
  () => state.aid,
  () => {
    selection.value = []
    selecting.value = false
  },
)
const picking = computed(() => friends && canWrite.value && !selecting.value)
function excluded(c: Row) {
  return (
    picking.value && (c.qq === selected.value?.qq || ['blocked', 'unsubscribed'].includes(c.consent))
  )
}
const available = computed<Row[]>(() => data.value.items.filter((c: Row) => !excluded(c)))
const allPicked = computed(() => available.value.length > 0 && available.value.every(checked))
function togglePage() {
  const previous = selection.value.filter((c) => !available.value.some((v) => v.id === c.id))
  if (allPicked.value) selection.value = previous
  else if (previous.length + available.value.length > 100) warn('所选超过 100 位，请减少选择')
  else selection.value = [...previous, ...available.value]
}
function broadcast() {
  if (picking.value && selection.value.length) friendActions.value?.show(selection.value)
  else router.push({ path: '/tasks', query: { bulk: kind } })
}
function checked(c: Row) {
  return selection.value.some((v) => v.id === c.id)
}
function toggle(c: Row) {
  if (excluded(c)) return
  const limit = picking.value ? 100 : 200
  if (checked(c)) selection.value = selection.value.filter((v) => v.id !== c.id)
  else if (selection.value.length < limit) selection.value.push(c)
  else warn('单次最多选择 ' + limit + ' 条')
}
const filterCount = computed(
  () => [consent.value, stage.value, category.value.trim()].filter(Boolean).length,
)
watch(() => route.query.members, openMembers, { flush: 'post' })
onMounted(openMembers)
function openMembers() {
  if (group && route.path === '/groups' && canWrite.value && route.query.members === '1') {
    groupFriends.value?.show()
    router.replace('/groups')
  }
}
function reset() {
  q.value = category.value = consent.value = stage.value = ''
  filter()
}
function showUnsubscribed() {
  expanded.value = true
  consent.value = 'unsubscribed'
}
const form = ref<Row>({}),
  edit = ref(false),
  id = ref(0),
  tab = ref('info'),
  saving = ref(false),
  syncing = ref(false),
  upload = ref<HTMLInputElement>()
const records = ref<Row>({ items: [], total: 0 }),
  historyPage = ref(1),
  act = ref<Row>({})
const loading = ref(true),
  failed = ref(false)
let sequence = 0
async function load() {
  const seq = ++sequence
  loading.value = true
  try {
    const result = await api(
      base() +
        '/contacts' +
        query({
          kind,
          listed: !crm,
          q: q.value,
          category: category.value,
          stage: stage.value,
          consent: consent.value,
          page: page.value,
        }),
    )
    if (seq !== sequence) return
    if (page.value > 1 && !result.items.length) {
      page.value = Math.max(1, Math.ceil(result.total / 20))
      return
    }
    data.value = result
    failed.value = false
  } catch {
    if (seq === sequence) failed.value = true
  } finally {
    if (seq === sequence) loading.value = false
  }
}
listen(['contacts'], load)
watch(page, load)
function filter() {
  if (page.value === 1) load()
  else page.value = 1
}
watch([consent, stage], filter)
async function sync() {
  syncing.value = true
  try {
    const d = await api(base() + '/sync/' + kind, 'POST')
    ok('已同步 ' + d.count + ' 个' + label)
    await load()
  } finally {
    syncing.value = false
  }
}
function show(c?: Row, t = 'info') {
  id.value = c?.id || 0
  form.value = {
    kind,
    qq: c?.qq || '',
    alias: c?.alias || '',
    category: c?.category || '',
    tags: clone(c?.tags || []),
    source: c?.source || 'QQ',
    stage: c?.stage || 'lead',
    notes: c?.notes || '',
    consent: c?.consent || 'unknown',
    proof: c?.proof || '',
    policy: {
      scopes: ['manual'],
      keywords: '',
      welcome: '',
      auto_approve: false,
      friend_trigger: '',
      automation: false,
      ...clone(c?.policy || {}),
    },
  }
  tab.value = t
  edit.value = true
  historyPage.value = 1
  if (t === 'history' || t === 'follow') history()
}
async function save() {
  if (!form.value.qq) return warn('请填写客户 QQ')
  if (form.value.consent === 'allowed' && !form.value.proof) return warn('请记录授权来源与依据')
  saving.value = true
  try {
    await api(
      base() + '/contacts' + (id.value ? '/' + id.value : ''),
      id.value ? 'PUT' : 'POST',
      form.value,
    )
    ok()
    edit.value = false
    await load()
  } finally {
    saving.value = false
  }
}
async function history() {
  if (!id.value || !['history', 'follow'].includes(tab.value)) return
  const params =
    tab.value === 'history'
      ? group
        ? { target: form.value.qq, kind }
        : { qq: form.value.qq }
      : { kind: 'follow,human,invite', qq: form.value.qq }
  records.value = await api(
    (tab.value === 'history' ? '/messages' : '/tickets') +
      query({ ...params, aid: state.aid, page: historyPage.value, size: 15 }),
  )
}
watch(tab, () => {
  historyPage.value = 1
  history()
})
watch(historyPage, history)
function action(kind: string, c?: Row) {
  act.value = {
    kind,
    qq: group ? '' : c?.qq || '',
    group: group ? c?.qq || '' : '',
    body: '',
    due: null,
  }
}
async function createTicket() {
  const form = clone(act.value)
  form.due = form.due ? Math.floor(new Date(form.due).getTime() / 1000) : null
  await api(base() + '/tickets', 'POST', form)
  ok('已加入待办中心')
  act.value = {}
  history()
}
async function importCsv(e: Event) {
  const file = fileText(e)
  if (
    !file ||
    !(await confirm(
      '按 UTF-8 读取，第一行需含 QQ，可选姓名、来源、分组、标签、阶段、备注。已有客户跳过，不批量授予联系权限。',
      '导入 ' + file.name,
    ))
  )
    return
  const r = await api(base() + '/customers.csv', 'POST', file)
  ok('导入 ' + r.count + ' 条，跳过 ' + r.skipped + ' 条')
  load()
}
function chat(c: Row) {
  router.push({ path: '/messages', query: { talk: kind + '/' + c.qq, aid: state.aid } })
}
</script>
<template>
  <Heading :note="note" class="people-heading" :class="{ group, crm }">
    <el-button v-if="group && canWrite" :icon="UserRoundPlus" @click="groupFriends?.show()">
      添加群好友
    </el-button>
    <CreateChat v-if="picking" :selection="selection" @created="selection = []" />
    <el-button v-if="canWrite" :icon="Send" @click="broadcast">发起群发</el-button>
    <template v-if="crm">
      <template v-if="isAdmin">
        <input ref="upload" hidden type="file" accept=".csv,text/csv" @change="importCsv" />
        <el-button :icon="Upload" @click="upload?.click()">导入 CSV</el-button>
        <el-button tag="a" :icon="Download" :href="'/api' + base() + '/customers.csv'" download>
          导出
        </el-button>
      </template>
      <el-button type="primary" v-if="canWrite" :icon="Plus" @click="show()">新增客户</el-button>
    </template>
    <template v-else>
      <el-button v-if="canWrite" type="primary" :icon="RefreshCw" :loading="syncing" @click="sync">
        同步{{ label }}
      </el-button>
    </template>
  </Heading>
  <DirectorySegments v-model="segment" :crm="crm" :kind="kind" :label="label" />
  <section class="panel directory">
    <div class="toolbar">
      <div class="actions finder">
        <el-input
          v-model="q"
          :placeholder="group ? '搜索群名、群号、标签' : '搜索昵称、QQ、标签或来源'"
          clearable
          @clear="filter"
          @keyup.enter="filter"
        >
          <template #suffix>
            <button aria-label="搜索名单" class="search-submit" @click="filter">
              <Search :size="16" />
            </button>
          </template>
        </el-input>
        <el-button
          :icon="ListFilter"
          :plain="expanded || !!filterCount"
          :type="expanded || filterCount ? 'primary' : 'default'"
          :aria-expanded="expanded"
          @click="expanded = !expanded"
        >
          筛选{{ filterCount ? ' · ' + filterCount : '' }}
        </el-button>
      </div>
      <div class="shortcuts">
        <button
          v-if="canWrite"
          class="organize-toggle"
          :aria-pressed="selecting"
          @click="
            () => {
              selecting = !selecting
              selection = []
            }
          "
        >
          <Tags />
          批量整理
        </button>
        <template v-if="!crm">
          <button
            @click="
              router.push({
                path: '/requests',
                query: { kind: group ? 'group_request' : 'friend_request' },
              })
            "
          >
            <UserCheck />
            {{ group ? '入群审核' : '好友申请' }}
          </button>
          <button v-if="group && canWrite" @click="router.push('/requests?tab=groups&start=groups')">
            <UsersRound />
            批量加群
          </button>
          <button v-if="group && canWrite" @click="router.push('/requests?tab=groups&start=import')">
            <UsersRound />
            从其他账号导入
          </button>
          <button v-if="!group && canWrite" @click="router.push('/requests?tab=friends&start=friends')">
            <UserRoundPlus />
            批量添加好友
          </button>

          <el-dropdown trigger="click" placement="bottom-end">
            <button class="more">
              <Ellipsis />
              更多
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item :icon="History" @click="tickets('add_friend')">
                  群好友添加记录
                </el-dropdown-item>
                <el-dropdown-item v-if="group && canWrite" :icon="Star" @click="action('favorite')">
                  收藏群号
                </el-dropdown-item>
                <el-dropdown-item v-if="group" :icon="Bookmark" @click="tickets('favorite')">
                  收藏与加群
                </el-dropdown-item>
                <el-dropdown-item
                  v-if="isAdmin"
                  divided
                  :icon="SlidersHorizontal"
                  @click="router.push('/requests?tab=rules')"
                >
                  自动规则
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </template>
        <button v-else @click="tickets('follow')">
          <ClipboardList />
          查看跟进待办
        </button>
      </div>
    </div>
    <el-collapse-transition>
      <div v-show="expanded" class="filters">
        <el-input
          v-model="category"
          placeholder="按分组筛选"
          clearable
          @clear="filter"
          @keyup.enter="filter"
        />
        <el-select v-model="consent" placeholder="联系状态" clearable>
          <el-option v-for="(v, k) in consents" :key="k" :label="v" :value="k" />
        </el-select>
        <el-select v-if="crm" v-model="stage" placeholder="客户阶段" clearable>
          <el-option v-for="(v, k) in stages" :key="k" :label="v" :value="k" />
        </el-select>
        <el-button type="primary" :icon="Check" @click="filter">应用筛选</el-button>
        <el-button :icon="X" @click="reset">重置</el-button>
      </div>
    </el-collapse-transition>
    <div v-if="picking && (data.items.length || selection.length)" class="friend-picker">
      <el-checkbox
        :model-value="allPicked"
        :indeterminate="!allPicked && available.some(checked)"
        :disabled="!available.length"
        @change="togglePage"
      >
        全选本页好友
      </el-checkbox>
      <span v-if="!selection.length" class="muted">勾选后可群发或建群</span>
      <template v-else>
        <b>已选 {{ selection.length }} 位</b>
        <button class="text-link" @click="selection = []">清空</button>
        <el-button :icon="Send" type="primary" size="small" @click="broadcast">批量发消息</el-button>
      </template>
    </div>
    <OrganizeContacts
      v-if="canWrite && selecting"
      v-model="selection"
      v-model:enabled="selecting"
      :label="label"
      :rows="data.items"
      :kind="kind"
      :crm="crm"
      @done="load"
    />
    <div class="pad" v-if="loading && !data.items.length" role="status" aria-label="正在加载名单">
      <el-skeleton animated :rows="4" />
    </div>
    <Empty v-else-if="failed" title="名单加载失败" note="检查服务连接后重试，已选记录会保留。">
      <el-button :icon="RefreshCw" @click="load">重新加载</el-button>
    </Empty>
    <Empty
      v-else-if="!data.items.length"
      :icon="filterCount || q ? Search : UserRoundPlus"
      :title="filterCount || q ? '没有匹配的' + label : '暂无' + label"
      :note="
        filterCount || q
          ? '可以更改关键词或清除筛选条件。'
          : crm
            ? '可以新增客户、导入 CSV 或同步好友。'
            : 'QQ 在线时，同步' + label + '即可更新名单。'
      "
    >
      <el-button v-if="filterCount || q" @click="reset">清除筛选</el-button>
    </Empty>
    <template v-else-if="compact">
      <article class="narrow-row" v-for="c in data.items" :key="c.id">
        <div class="between">
          <div class="cell-person">
            <el-checkbox
              v-if="selecting || picking"
              :disabled="excluded(c)"
              :model-value="checked(c)"
              :aria-label="'选择 ' + c.qq"
              @change="toggle(c)"
            />
            <Face :qq="c.qq" :group="group" :name="nameOf(c)" />
            <div class="flex">
              <b class="clamp">{{ nameOf(c) }}</b>
              <p>{{ c.qq }}</p>
            </div>
          </div>
          <span v-if="friends && c.qq === selected?.qq" class="muted">本人</span>
          <Badge
            v-else
            :value="c.consent"
            :label="
              friends && c.consent === 'allowed' && c.policy.scopes?.includes('job')
                ? '可群发'
                : consents[c.consent]
            "
          />
        </div>
        <div class="about inline">
          <span>{{ c.category || '未分组' }}</span>
          <span v-if="crm">{{ c.source }} · {{ stages[c.stage] }}</span>
          <span v-if="group">
            {{ c.members }} 名成员 · 自动化{{ c.policy.automation ? '开启' : '关闭' }}
          </span>
          <el-tag v-for="tag in c.tags" :key="tag" size="small">{{ tag }}</el-tag>
        </div>
        <div class="actions">
          <el-button link type="primary" @click="show(c)">{{ canWrite ? '编辑' : '查看' }}</el-button>
          <el-button link type="primary" @click="show(c, 'history')">历史</el-button>
          <template v-if="canWrite">
            <el-button link type="primary" v-if="group" @click="groupFriends?.show(c)">成员</el-button>
            <el-button link type="primary" @click="action(group ? 'invite' : 'follow', c)">
              {{ group ? '邀请' : '跟进' }}
            </el-button>
            <el-button link type="primary" @click="chat(c)">消息</el-button>
          </template>
        </div>
      </article>
    </template>
    <el-table v-else :data="data.items" row-key="id">
      <el-table-column v-if="selecting || picking" width="46" fixed="left">
        <template #default="{ row }">
          <el-checkbox
            :disabled="excluded(row)"
            :model-value="checked(row)"
            :aria-label="'选择 ' + row.qq"
            @change="toggle(row)"
          />
        </template>
      </el-table-column>
      <el-table-column :label="label + '信息'" min-width="192">
        <template #default="{ row: c }">
          <div class="cell-person">
            <Face :qq="c.qq" :group="group" :name="nameOf(c)" />
            <div class="flex">
              <b class="clamp">{{ nameOf(c) }}</b>
              <p>{{ c.qq }}</p>
            </div>
          </div>
        </template>
      </el-table-column>
      <el-table-column v-if="group" label="成员数" prop="members" width="84" />
      <el-table-column v-if="crm" label="来源" min-width="90" prop="source" show-overflow-tooltip />
      <el-table-column label="分组 / 标签" min-width="152">
        <template #default="{ row: c }">
          <div class="inline">
            <span>{{ c.category || '未分组' }}</span>
            <el-tag v-for="t in c.tags" size="small" :key="t" effect="light">{{ t }}</el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column v-if="crm" label="阶段" width="106">
        <template #default="{ row: c }"><Badge :value="c.stage" /></template>
      </el-table-column>
      <el-table-column label="联系状态" width="111">
        <template #default="{ row: c }">
          <span v-if="friends && c.qq === selected?.qq" class="muted">本人</span>
          <Badge
            v-else
            :value="c.consent"
            :label="
              friends && c.consent === 'allowed' && c.policy.scopes?.includes('job')
                ? '可群发'
                : consents[c.consent]
            "
          />
        </template>
      </el-table-column>
      <el-table-column v-if="group" label="自动化" width="89">
        <template #default="{ row: c }">{{ c.policy.automation ? '开启' : '关闭' }}</template>
      </el-table-column>
      <el-table-column label="操作" :width="canWrite ? (group ? 256 : 210) : 110" fixed="right">
        <template #default="{ row: c }">
          <div class="actions">
            <el-button link type="primary" @click="show(c)">{{ canWrite ? '编辑' : '查看' }}</el-button>
            <el-button link type="primary" @click="show(c, 'history')">历史</el-button>
            <template v-if="canWrite">
              <el-button link type="primary" v-if="group" @click="groupFriends?.show(c)">成员</el-button>
              <el-button link type="primary" @click="action(group ? 'invite' : 'follow', c)">
                {{ group ? '邀请' : '跟进' }}
              </el-button>
              <el-button link type="primary" @click="chat(c)">消息</el-button>
            </template>
          </div>
        </template>
      </el-table-column>
    </el-table>
    <Pager v-model="page" :total="data.total" />
  </section>
  <div class="note" style="margin-top: 16px" v-if="group">
    已授权为群白名单，拒绝联系为黑名单。群内自动发送还需开启自动化。邀请他人需在 QQ
    内操作。用财宝扫码登录后，可在申请中心勾选群号，核对入群要求并提交。
    <button class="text-link" @click="tickets('invite')">查看邀请记录</button>
  </div>
  <div class="note" style="margin-top: 16px" v-else>
    退订和拒绝联系记录由好友与客户管理共享。用户可发送“退订”停止联系，或私聊发送“同意联系”仅授权人工消息。
    <button class="text-link" @click="showUnsubscribed">查看退订名单</button>
  </div>
  <el-drawer
    v-model="edit"
    size="555px"
    :title="id ? label + '详情' : '新增客户'"
    destroy-on-close
    :close-on-click-modal="false"
  >
    <el-tabs v-model="tab">
      <el-tab-pane label="基本信息" name="info" />
      <el-tab-pane label="联系授权" name="auth" />
      <el-tab-pane v-if="group" label="群运营规则" name="rules" />
      <el-tab-pane v-if="id" label="互动历史" name="history" />
      <el-tab-pane v-if="id && !group" label="跟进记录" name="follow" />
    </el-tabs>
    <el-form label-position="top" :disabled="!canWrite">
      <div v-if="tab === 'info'" class="form-grid">
        <el-form-item :label="group ? '群号' : '客户 QQ'" required>
          <el-input v-model="form.qq" :disabled="!!id" maxlength="16" />
        </el-form-item>
        <el-form-item label="备注名">
          <el-input v-model="form.alias" placeholder="便于识别的名称" />
        </el-form-item>
        <el-form-item label="分组">
          <el-input v-model="form.category" placeholder="填写分组名称" />
        </el-form-item>
        <el-form-item v-if="!group" label="客户来源"><el-input v-model="form.source" /></el-form-item>
        <el-form-item label="标签" class="full">
          <el-select
            v-model="form.tags"
            multiple
            filterable
            allow-create
            default-first-option
            :reserve-keyword="false"
            placeholder="输入标签后按回车"
          />
        </el-form-item>
        <el-form-item v-if="!group" label="转化阶段" class="full">
          <el-radio-group v-model="form.stage">
            <el-radio v-for="(v, k) in stages" :key="k" :value="k">{{ v }}</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="备注" class="full">
          <el-input v-model="form.notes" type="textarea" :rows="4" maxlength="4000" />
        </el-form-item>
      </div>
      <template v-if="tab === 'auth'">
        <el-form-item label="联系状态">
          <el-select
            v-model="form.consent"
            :disabled="!isAdmin && ['blocked', 'unsubscribed'].includes(form.consent)"
          >
            <el-option
              v-for="(v, k) in consents"
              :key="k"
              :value="k"
              :label="v"
              :disabled="!isAdmin && k === 'allowed'"
            />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.consent === 'allowed'" label="获准的联系用途" required>
          <el-checkbox-group v-model="form.policy.scopes" :disabled="!isAdmin">
            <el-checkbox value="manual">人工消息</el-checkbox>
            <el-checkbox value="job">群发通知（立即 / 定时）</el-checkbox>
            <el-checkbox value="flow">工作流回复</el-checkbox>
            <el-checkbox value="welcome">欢迎语与首条回复</el-checkbox>
            <el-checkbox value="ai">AI 回复</el-checkbox>
          </el-checkbox-group>
          <p class="hint">
            仅勾选客户明确许可的用途。AI 回复涉及第三方模型处理消息，群发通知包含立即发送及按计划发送。
          </p>
        </el-form-item>
        <el-form-item label="授权依据或变更原因">
          <el-input
            v-model="form.proof"
            :disabled="!isAdmin"
            placeholder="记录客户同意的时间、渠道和范围"
            type="textarea"
            :rows="4"
            maxlength="500"
          />
        </el-form-item>
        <div class="note">
          只有管理员可以登记授权或修改拒绝联系记录。请确认已获得与发送内容匹配的许可。好友、群组和群成员的授权相互独立。
        </div>
      </template>
      <template v-if="tab === 'rules'">
        <el-form-item label="允许群内自动化和定时发送">
          <el-switch
            v-model="form.policy.automation"
            :disabled="!isAdmin"
            @change="
              (v: any) => {
                if (!v) form.policy.friend_trigger = ''
              }
            "
          />
        </el-form-item>
        <el-form-item label="自动审批入群申请">
          <el-switch v-model="form.policy.auto_approve" :disabled="!isAdmin" />
          <p class="hint">仅匹配关键词且已授权的群生效。执行前会向协议端核验群主或管理员身份。</p>
        </el-form-item>
        <el-form-item label="入群验证关键词">
          <el-input
            v-model="form.policy.keywords"
            :disabled="!isAdmin"
            placeholder="逗号分隔，匹配任意一个"
          />
        </el-form-item>
        <el-form-item label="群好友口令">
          <el-input
            v-model="form.policy.friend_trigger"
            :disabled="!isAdmin || !form.policy.automation"
            maxlength="500"
            placeholder="例如 加我好友，多个口令用逗号分隔"
          />
          <p class="hint">已授权群中，成员发送完整口令后自动进入待添加名单。留空关闭。</p>
        </el-form-item>
        <el-form-item label="群内欢迎语">
          <el-input
            v-model="form.policy.welcome"
            :disabled="!isAdmin"
            type="textarea"
            :rows="4"
            placeholder="新成员入群时发送，留空关闭"
          />
        </el-form-item>
      </template>
    </el-form>
    <template v-if="tab === 'history' || tab === 'follow'">
      <Empty v-if="!records.total" title="暂无相关记录" />
      <div v-else class="stack">
        <div class="note" v-for="r in records.items" :key="r.id">
          <div class="between">
            <b>
              {{
                r.direction
                  ? r.direction === 'in'
                    ? '收到'
                    : '发送'
                  : r.kind === 'follow'
                    ? '跟进'
                    : r.kind === 'human'
                      ? '人工客服'
                      : '邀请'
              }}
            </b>
            <Badge :value="r.status" />
          </div>
          <div class="break">{{ r.image ? '[图片] ' : '' }}{{ r.body }}</div>
          <p v-if="r.result">处理结果 · {{ r.result }}</p>
          <small>{{ fmt(r.created) }} {{ r.actor }}</small>
        </div>
      </div>
      <Pager v-model="historyPage" :total="records.total" :size="15" />
    </template>
    <template #footer>
      <el-button v-if="id && !group && canWrite" :icon="CalendarPlus" @click="action('follow', form)">
        新增跟进
      </el-button>
      <el-button @click="edit = false">关闭</el-button>
      <el-button v-if="canWrite" type="primary" :loading="saving" @click="save">保存</el-button>
    </template>
  </el-drawer>
  <el-dialog
    :model-value="!!act.kind"
    width="460px"
    @close="act = {}"
    :title="
      act.kind === 'invite'
        ? '登记入群邀请'
        : act.kind === 'favorite'
          ? '群号收藏与加群审核'
          : '新建跟进'
    "
    append-to-body
  >
    <el-form label-position="top">
      <el-form-item label="客户 QQ" v-if="act.kind !== 'favorite'">
        <el-input v-model="act.qq" :disabled="act.kind === 'follow'" />
      </el-form-item>
      <el-form-item label="群号" v-if="act.kind !== 'follow'">
        <el-input v-model="act.group" :disabled="act.kind === 'invite'" />
      </el-form-item>
      <el-form-item label="计划跟进时间（本地时间）" v-if="act.kind === 'follow'">
        <el-date-picker v-model="act.due" type="datetime" placeholder="选择时间" />
      </el-form-item>
      <el-form-item label="事项说明">
        <el-input type="textarea" v-model="act.body" maxlength="500" :rows="3" />
      </el-form-item>
    </el-form>
    <div class="note" v-if="act.kind !== 'follow'">
      此操作创建人工待办，审核后在 QQ 内完成操作并登记结果。
    </div>
    <template #footer>
      <el-button @click="act = {}">取消</el-button>
      <el-button type="primary" @click="createTicket">创建待办</el-button>
    </template>
  </el-dialog>
  <FriendActions v-if="picking" ref="friendActions" @changed="load" />
  <GroupFriends v-if="group && canWrite" ref="groupFriends" />
</template>

<style scoped>
.friend-picker {
  display: flex;
  align-items: center;
  gap: 6px 14px;
  flex-wrap: wrap;
  padding: 7px 16px;
  border-top: 1px solid var(--line);
  font-size: 13px;
}
.friend-picker .el-checkbox {
  margin: 0;
}
.friend-picker b {
  color: var(--primary);
}
.friend-picker .el-button {
  margin-left: auto;
}
@media (max-width: 520px) {
  .friend-picker {
    gap: 4px 9px;
    padding: 6px 10px;
    font-size: 12px;
  }
  .friend-picker :deep(.el-checkbox__label) {
    padding-left: 5px;
    font-size: 12px;
  }
}
.finder {
  flex-wrap: nowrap;
  flex: 1;
  max-width: 432px;
}
.finder .el-input {
  width: auto;
  min-width: 140px;
  flex: 1;
}
.search-submit {
  color: var(--muted);
  display: grid;
  place-items: center;
  padding: 6px;
  margin-right: -6px;
}
.search-submit:hover {
  color: var(--primary);
}
.shortcuts,
.shortcuts button,
.filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 9px;
}
.shortcuts {
  gap: 4px;
  margin-left: auto;
}
.shortcuts button {
  gap: 6px;
  border-radius: 8px;
  padding: 7px 9px;
  color: var(--body);
  font-size: 13px;
  font-weight: 500;
}
.shortcuts .more {
  background: var(--fog);
  border: 1px solid var(--line);
}
.shortcuts .more[aria-expanded='true'] {
  background: var(--soft);
  color: var(--primary);
}
.shortcuts svg {
  color: var(--muted);
  height: 16px;
  width: 16px;
}
.organize-toggle[aria-pressed='true'],
.shortcuts button:hover {
  color: var(--primary);
  background: var(--pale);
}
.shortcuts button:hover svg {
  color: inherit;
}
.filters {
  padding: 0 22px 17px;
  border-bottom: 1px solid var(--line);
}
.filters .el-input,
.filters .el-select {
  width: 154px;
}
.directory :deep(.el-table .el-button.is-link) {
  font-weight: 500;
}
.directory :deep(.el-table .actions) {
  flex-wrap: nowrap;
  gap: 10px;
}
.narrow-row > .actions {
  border-top: 1px dashed var(--line);
  margin-top: 5px;
  padding-top: 4px;
  gap: clamp(8px, 4vw, 22px);
}
.narrow-row > .actions .el-button:last-child {
  margin-left: auto;
}
.narrow-row {
  padding-bottom: 9px;
}
@media (max-width: 1150px) {
  .shortcuts {
    gap: 2px;
  }
  .shortcuts button {
    padding-inline: 6px;
  }
}
@media (max-width: 720px) {
  .finder {
    max-width: 100%;
    flex-basis: 100%;
  }
  .finder .el-input {
    min-width: 0;
  }
  .filters {
    padding: 0 15px 15px;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 9px;
  }
  .filters .el-input,
  .filters .el-select {
    width: 100%;
  }
  .filters .el-select:nth-child(3) {
    grid-column: 1/-1;
  }
  .shortcuts {
    margin: 0 -4px;
    justify-content: space-between;
    width: calc(100% + 8px);
    gap: 2px;
  }
  .shortcuts button {
    white-space: nowrap;
    flex-wrap: nowrap;
    flex: auto;
    justify-content: center;
    padding-inline: 5px;
    min-height: 39px;
    font-size: 13px;
    gap: 4px;
  }
  .shortcuts svg {
    color: var(--primary);
  }
  .directory .toolbar {
    gap: 9px;
    padding-bottom: 10px;
  }
  .people-heading :deep(.actions) {
    width: 100%;
    flex-wrap: wrap;
  }
  .people-heading :deep(.el-button) {
    flex: auto;
    padding: 9px;
    min-height: 40px;
  }
  .people-heading:not(.crm) :deep(.el-button) {
    font-size: 12px;
  }
  .people-heading.crm :deep(.el-button) {
    font-size: 12px;
    padding-inline: 7px;
  }
}
@media (max-width: 520px) {
  .people-heading.crm :deep(.actions) {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .people-heading.crm :deep(.el-button:only-child) {
    grid-column: 1/-1;
  }
}
@media (max-width: 460px) {
  .shortcuts:has(.more) button:not(.more) svg {
    display: none;
  }
  .shortcuts:has(.more) button:not(.more) {
    padding-inline: 3px;
  }
  .shortcuts .more {
    font-size: 12px;
    padding: 5px 7px;
  }
  .shortcuts:has(.more) > button + button {
    position: relative;
  }
  .shortcuts:has(.more) > button + button:before {
    position: absolute;
    left: 0;
    width: 1px;
    height: 12px;
    background: var(--line);
    content: '';
  }
}
@media (max-width: 360px) {
  .shortcuts:has(.more) button {
    font-size: 12px;
  }
  .shortcuts .more svg {
    display: none;
  }
}
@media (max-width: 380px) {
  .people-heading:not(.crm) :deep(.el-button) {
    padding-inline: 7px;
  }
  .people-heading:not(.crm) :deep(.el-button .el-icon) {
    display: none;
  }
  .people-heading:not(.crm) :deep(.el-button > span) {
    margin: 0;
  }
}
</style>
