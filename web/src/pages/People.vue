<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  RefreshCw,
  Plus,
  Search,
  ClipboardList,
  Download,
  Upload,
  CalendarPlus,
  Star,
  ListFilter,
  UserRoundPlus,
  Send,
} from 'lucide-vue-next'
import {
  compactScreen,
  api,
  state,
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
import GroupFriends from '../components/GroupFriends.vue'
const groupFriends = ref<InstanceType<typeof GroupFriends>>()
const compact = compactScreen()
const route = useRoute(),
  router = useRouter()
const group = route.path === '/groups',
  crm = route.path === '/crm',
  kind = group ? 'group' : 'user'
const label = group ? '群组' : crm ? '客户' : '好友'
const note = group
  ? '同步已加入的群聊，设置群运营权限与入群审批。'
  : crm
    ? '管理客户来源、跟进进度、联系授权与成交状态。'
    : '同步当前账号的 QQ 好友，管理分类和联系授权。'
const q = ref(''),
  consent = ref(''),
  category = ref(''),
  stage = ref(''),
  page = ref(1),
  data = ref<Row>({ items: [], total: 0 })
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
let sequence = 0
async function load() {
  const seq = ++sequence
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
  if (seq === sequence) data.value = result
}
listen(['contacts'], load)
watch(page, load)
function filter() {
  page.value = 1
  load()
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
  router.push({ path: '/messages', query: { kind, target: c.qq } })
}
</script>
<template>
  <Heading :note="note">
    <el-button v-if="group && canWrite" :icon="UserRoundPlus" @click="groupFriends?.show()">
      添加群好友
    </el-button>
    <el-button
      v-if="canWrite"
      :icon="Send"
      @click="router.push({ path: '/tasks', query: { bulk: kind } })"
    >
      发起群发
    </el-button>
    <template v-if="crm">
      <template v-if="isAdmin">
        <input ref="upload" hidden type="file" accept=".csv,text/csv" @change="importCsv" />
        <el-button :icon="Upload" @click="upload?.click()">导入 CSV</el-button>
        <a :href="'/api' + base() + '/customers.csv'" download>
          <el-button :icon="Download">导出</el-button>
        </a>
      </template>
      <el-button type="primary" v-if="canWrite" :icon="Plus" @click="show()">新增客户</el-button>
    </template>
    <template v-else>
      <el-button v-if="group && canWrite" :icon="Star" @click="action('favorite')">收藏群号</el-button>
      <el-button :icon="ClipboardList" @click="tickets(group ? 'group_request' : 'friend_request')">
        {{ group ? '入群审核' : '好友申请' }}
      </el-button>
      <el-button v-if="canWrite" type="primary" :icon="RefreshCw" :loading="syncing" @click="sync">
        同步{{ label }}
      </el-button>
    </template>
  </Heading>
  <section class="panel">
    <div class="toolbar">
      <div class="actions">
        <el-input
          v-model="q"
          :prefix-icon="Search"
          :placeholder="group ? '搜索群名、群号、标签' : '搜索昵称、QQ、标签或来源'"
          clearable
          @clear="filter"
          @keyup.enter="filter"
        />
        <el-input
          v-model="category"
          style="max-width: 140px"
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
        <el-button @click="filter" :icon="ListFilter">筛选</el-button>
      </div>
      <button class="text-link" v-if="!crm" @click="tickets('add_friend')">群好友添加记录</button>
      <button class="text-link" v-if="group" @click="tickets('favorite')">收藏与加群</button>
      <button class="text-link" v-if="crm" @click="tickets('follow')">查看跟进待办</button>
    </div>
    <template v-if="compact && data.items.length">
      <article class="narrow-row" v-for="c in data.items" :key="c.id">
        <div class="between">
          <div class="cell-person">
            <Face :qq="c.qq" :group="group" :name="nameOf(c)" />
            <div class="flex">
              <b class="clamp">{{ nameOf(c) }}</b>
              <p>{{ c.qq }}</p>
            </div>
          </div>
          <Badge :value="c.consent" />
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
        <template #default="{ row: c }"><Badge :value="c.consent" /></template>
      </el-table-column>
      <el-table-column v-if="group" label="自动化" width="89">
        <template #default="{ row: c }">{{ c.policy.automation ? '开启' : '关闭' }}</template>
      </el-table-column>
      <el-table-column label="操作" :width="canWrite ? (group ? 230 : 204) : 110" fixed="right">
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
      <template #empty>
        <Empty
          :title="'暂无匹配的' + label"
          :note="
            crm ? '新增客户或导入 CSV，好友也会同步到这里。' : '请先连接账号并同步名单，或调整筛选条件。'
          "
        />
      </template>
    </el-table>
    <Pager v-model="page" :total="data.total" />
  </section>
  <div class="note" style="margin-top: 16px" v-if="group">
    已授权为群白名单，拒绝联系为黑名单。群内自动发送还需开启自动化。主动邀请和申请加群需在 QQ
    客户端完成，由待办中心跟踪结果。
    <button class="text-link" @click="tickets('invite')">查看邀请记录</button>
  </div>
  <div class="note" style="margin-top: 16px" v-else>
    退订和拒绝联系记录由好友与客户管理共享。用户可发送“退订”停止联系，或私聊发送“同意联系”仅授权人工消息。
    <button class="text-link" @click="consent = 'unsubscribed'">查看退订名单</button>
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
            <el-checkbox value="job">定时通知</el-checkbox>
            <el-checkbox value="flow">工作流回复</el-checkbox>
            <el-checkbox value="welcome">欢迎语与首条回复</el-checkbox>
            <el-checkbox value="ai">AI 回复</el-checkbox>
          </el-checkbox-group>
          <p class="hint">
            仅勾选客户明确许可的用途。AI 回复涉及第三方模型处理消息，定时通知包含立即执行及按计划群发。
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
          <el-switch v-model="form.policy.automation" :disabled="!isAdmin" />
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
  <GroupFriends v-if="group && canWrite" ref="groupFriends" />
</template>
