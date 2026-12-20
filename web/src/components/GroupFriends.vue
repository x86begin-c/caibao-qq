<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Copy,
  Search,
  UserRoundPlus,
  ClipboardList,
  RefreshCw,
  ListPlus,
  UsersRound,
} from 'lucide-vue-next'
import {
  api,
  base,
  query,
  nameOf,
  ok,
  warn,
  tickets,
  copy,
  compactScreen,
  state,
  selected,
  directFriends,
  type Row,
} from '../state'
import RequestBatch from './RequestBatch.vue'
import FriendTasks from './FriendTasks.vue'
import QQProfileLink from './QQProfileLink.vue'
const batch = ref<InstanceType<typeof RequestBatch>>()
const tasks = ref<InstanceType<typeof FriendTasks>>()
const chosen = ref<string[]>([])
const selectedNumbers = computed(() => new Set(chosen.value))
const excludeManagers = ref(false)
const filterLevel = ref(false)
const minLevel = ref(10)
const minimum = computed(() => (filterLevel.value ? minLevel.value || 10 : 0))
const syncing = ref(false),
  accountId = state.aid
const showSelected = ref(false)
const multiple = ref(false)
const compact = compactScreen(),
  router = useRouter()
const drawer = ref(false),
  groups = ref<Row[]>([]),
  gid = ref(''),
  members = ref<Row[]>([]),
  loading = ref(false)
const search = ref(''),
  page = ref(1),
  relation = ref(''),
  person = ref<Row>(),
  verification = ref(''),
  busy = ref(false)
const relations: Row = {
  available: '可申请',
  prepared: '待添加',
  question: '待答题',
  failed: '提交失败',
  uncertain: '待核实',
  sending: '提交中',
  submitted: '等待对方通过',
  friend: '已是好友',
  self: '当前账号',
  blocked: '拒绝联系',
}
const matches = computed(() =>
  members.value.filter(
    (m) =>
      (!excludeManagers.value || m.role === 'member') &&
      (!relation.value || m.relation === relation.value) &&
      [m.user_id, m.nickname, m.card]
        .join(' ')
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()),
  ),
)
const unknownLevel = computed(() => matches.value.filter((m) => m.qq_level == null).length)
const missingLevels = computed(() =>
  matches.value.filter((m) => m.relation === 'available' && m.qq_level == null),
)
const levelProgress = ref<{ done: number; total: number }>()
const levelNotice = ref('')
let levelRequest = 0
function cancelLevels() {
  levelRequest++
  levelProgress.value = undefined
  levelNotice.value = ''
}
watch([drawer, gid, filterLevel, excludeManagers, relation, search, () => state.aid], cancelLevels)
onBeforeUnmount(cancelLevels)
async function lookupLevels() {
  if (!gid.value || accountId !== state.aid || !minimum.value || levelProgress.value) return
  const pending = [...missingLevels.value]
  const request = ++levelRequest
  const source = gid.value
  let found = 0
  levelNotice.value = ''
  levelProgress.value = { done: 0, total: pending.length }
  try {
    for (let i = 0; i < pending.length; i += 4) {
      if (request !== levelRequest || source !== gid.value || state.aid !== accountId || !drawer.value)
        return
      const batch = pending.slice(i, i + 4)
      const values = await api<Row[]>(
        base(accountId) + '/groups/' + source + '/member-levels',
        'POST',
        {
          numbers: batch.map((m) => String(m.user_id)),
        },
        true,
      )
      if (request !== levelRequest || source !== gid.value || state.aid !== accountId || !drawer.value)
        return
      for (const m of batch) {
        const level = values.find((v) => v.user_id === String(m.user_id))?.qq_level
        if (Number.isInteger(level) && level > 0) {
          m.qq_level = level
          found++
        }
      }
      levelProgress.value = { done: i + batch.length, total: pending.length }
    }
    levelNotice.value = '已补查 ' + pending.length + ' 人，取得 ' + found + ' 人的 QQ 等级'
  } catch (e) {
    if (request === levelRequest)
      levelNotice.value = '补查已停止。' + (e instanceof Error ? e.message : '请刷新群成员后再试')
  } finally {
    if (request === levelRequest) levelProgress.value = undefined
  }
}
const eligibleMatches = computed(() =>
  matches.value.filter((m) => !minimum.value || (m.qq_level != null && m.qq_level >= minimum.value)),
)
const filtered = computed(() =>
  showSelected.value
    ? eligibleMatches.value.filter((m) => selectedNumbers.value.has(String(m.user_id)))
    : eligibleMatches.value,
)
const rows = computed(() => filtered.value.slice((page.value - 1) * 25, page.value * 25))
const available = computed(() =>
  filtered.value.filter((m) => m.relation === 'available').map((m) => String(m.user_id)),
)
const pageNumbers = computed(() =>
  rows.value.filter((m) => m.relation === 'available').map((m) => String(m.user_id)),
)
const checked = computed(
  () => !!pageNumbers.value.length && pageNumbers.value.every((n) => selectedNumbers.value.has(n)),
)
const allChecked = computed(
  () => !!available.value.length && available.value.every((n) => selectedNumbers.value.has(n)),
)
function flipAll() {
  if (allChecked.value) resetSelection()
  else chosen.value = [...available.value]
}
function flipPage() {
  if (checked.value) chosen.value = chosen.value.filter((n) => !pageNumbers.value.includes(n))
  else addNumbers(pageNumbers.value)
}
function addNumbers(numbers: string[]) {
  const combined = [...new Set([...chosen.value, ...numbers])]
  chosen.value = combined
}
function resetSelection() {
  chosen.value = []
  showSelected.value = false
}
watch(showSelected, () => {
  page.value = 1
})
watch([search, relation, excludeManagers, minimum], () => {
  page.value = 1
  const matching = new Set(eligibleMatches.value.map((m) => String(m.user_id)))
  chosen.value = chosen.value.filter((n) => matching.has(n))
  if (!chosen.value.length) showSelected.value = false
})
watch(
  () => filtered.value.length,
  (n) => {
    page.value = Math.min(page.value, Math.ceil(n / 25) || 1)
  },
)
function saved(items: Row[]) {
  const ids = new Set(items.filter((t) => t.id).map((t) => t.number))
  members.value.forEach((m) => {
    if (ids.has(String(m.user_id))) m.relation = 'prepared'
  })
  resetSelection()
  multiple.value = false
}
function beginBatch() {
  if (!chosen.value.length) return
  batch.value?.show(gid.value, [...chosen.value], false, {
    exclude_managers: excludeManagers.value,
    min_qq_level: minimum.value,
  })
}
let sequence = 0
let lookup = 0
async function groupOptions(q = '') {
  const seq = ++lookup
  const data = await api(base() + '/contacts' + query({ kind: 'group', listed: true, q, size: 100 }))
  if (seq !== lookup || accountId !== state.aid) return
  groups.value = data.items.filter((g: Row) => !['blocked', 'unsubscribed'].includes(g.consent))
}
async function syncGroups() {
  if (syncing.value || accountId !== state.aid) return
  syncing.value = true
  try {
    const data = await api(base(accountId) + '/sync/group', 'POST')
    if (accountId !== state.aid || !drawer.value) return
    await groupOptions()
    ok('已同步 ' + data.count + ' 个群聊')
  } finally {
    syncing.value = false
  }
}
async function show(g?: Row, bulk = false) {
  lookup++
  resetSelection()
  multiple.value = bulk
  page.value = 1
  search.value = ''
  relation.value = ''
  excludeManagers.value = filterLevel.value = false
  minLevel.value = 10
  members.value = []
  gid.value = g?.qq || ''
  groups.value = g ? [g] : []
  drawer.value = true
  if (g) await load()
  else await groupOptions()
}
async function load() {
  cancelLevels()
  const current = ++sequence
  resetSelection()
  loading.value = true
  members.value = []
  page.value = 1
  try {
    const data = await api(base() + '/groups/' + gid.value + '/members')
    if (current === sequence)
      members.value = [...new Map<string, Row>(data.map((m: Row) => [String(m.user_id), m])).values()]
  } finally {
    if (current === sequence) loading.value = false
  }
}
function close() {
  sequence++
  lookup++
  resetSelection()
  drawer.value = false
  members.value = []
  loading.value = false
  person.value = undefined
}
function review() {
  close()
  tickets('add_friend')
}
function select(m: Row) {
  if (directFriends(selected.value))
    return batch.value?.show(gid.value, [String(m.user_id)], false, {
      exclude_managers: excludeManagers.value,
      min_qq_level: minimum.value,
    })
  person.value = m
  verification.value = ''
}
async function prepare(submitted: boolean) {
  if (!person.value || accountId !== state.aid) return
  if (!gid.value) return warn('请先选择来源群')
  const m = person.value
  busy.value = true
  try {
    const t = await api(base() + '/groups/' + gid.value + '/friends', 'POST', {
      qq: String(m.user_id),
      verification: verification.value,
    })
    m.relation = 'prepared'
    person.value = undefined
    if (submitted) {
      await api('/tickets/' + t.id + '/submitted', 'POST')
      m.relation = 'submitted'
      ok('已登记提交，等待 QQ 核验好友关系')
    } else ok('已加入添加记录，可在待办中心继续')
  } finally {
    busy.value = false
  }
}
function chat(m: Row, at = false) {
  router.push({
    path: '/messages',
    query: at
      ? { kind: 'group', target: gid.value, member: String(m.user_id) }
      : { kind: 'user', target: String(m.user_id) },
  })
}
defineExpose({ show })
</script>
<template>
  <RequestBatch ref="batch" @saved="saved" @navigate="close" @finished="close" />
  <FriendTasks ref="tasks" @finished="close" />
  <el-drawer
    :model-value="drawer"
    title="群成员 · 添加群好友"
    size="760px"
    @close="close"
    destroy-on-close
  >
    <div class="stack">
      <div class="pick-mode">
        <div class="flex">
          <b>知道对方的 QQ 号？</b>
          <p v-if="directFriends(selected)">
            无需同群。输入一个或多个 QQ 号，核对后由当前账号提交申请。
          </p>
          <p v-else>无需同群。想在财宝批量添加好友，请选择 Icalingua++ 登录。</p>
        </div>
        <el-button :icon="Search" @click="batch?.showNumbers()">按 QQ 号搜索</el-button>
      </div>
      <div class="row member-selector">
        <el-select
          v-model="gid"
          placeholder="选择已加入的群，或输入群号搜索"
          filterable
          remote
          :remote-method="groupOptions"
          @change="load"
          @visible-change="
            (v: boolean) => {
              if (v) groupOptions()
            }
          "
        >
          <el-option v-for="g in groups" :label="nameOf(g) + ' · ' + g.qq" :key="g.qq" :value="g.qq" />
        </el-select>
        <el-button
          :icon="RefreshCw"
          title="刷新群成员"
          :disabled="!gid"
          @click="load"
          :loading="loading"
        />
        <el-button :icon="ClipboardList" @click="review">添加记录</el-button>
        <el-button v-if="directFriends(selected)" @click="tasks?.open()">添加任务</el-button>
      </div>
      <div class="pick-mode">
        <div class="flex">
          <b>{{ multiple ? '批量选择群成员' : '添加群好友' }}</b>
          <p>
            {{
              multiple
                ? '全选覆盖所有页。调整筛选会移除不再符合条件的已选成员。'
                : directFriends(selected)
                  ? '勾选已同意接收申请的群友，核对名单后提交。'
                  : '可单独添加，也可以批量勾选后在 QQ 中提交。'
            }}
          </p>
        </div>
        <el-button
          :icon="UsersRound"
          :type="multiple ? 'default' : 'primary'"
          @click="
            () => {
              multiple = !multiple
              resetSelection()
            }
          "
        >
          {{ multiple ? '退出多选' : '批量选择' }}
        </el-button>
      </div>
      <div class="note" v-if="!gid">
        <p>
          {{
            selected?.online
              ? '请选择已加入的群，只显示这个 QQ 有权查看的成员。'
              : '当前 QQ 离线，请先在账号管理中恢复连接。'
          }}
        </p>
        <el-button
          link
          type="primary"
          :icon="RefreshCw"
          :loading="syncing"
          v-if="selected?.online"
          @click="syncGroups"
        >
          同步群列表
        </el-button>
        <el-button v-else link type="primary" @click="router.push('/accounts')">账号管理</el-button>
      </div>
      <template v-if="gid">
        <div class="row">
          <el-input
            v-model="search"
            clearable
            placeholder="搜索昵称、群名片或 QQ"
            @input="page = 1"
            :prefix-icon="Search"
          />
          <el-select
            v-model="relation"
            placeholder="全部关系"
            clearable
            style="max-width: 150px"
            @change="page = 1"
          >
            <el-option v-for="(v, k) in relations" :label="v" :value="k" :key="k" />
          </el-select>
        </div>
        <div class="member-filters">
          <el-checkbox v-model="excludeManagers">排除群主和管理员</el-checkbox>
          <div class="level-filter">
            <el-checkbox v-model="filterLevel">QQ 等级至少</el-checkbox>
            <el-input-number
              v-model="minLevel"
              aria-label="最低 QQ 等级"
              :disabled="!filterLevel"
              :precision="0"
              :min="1"
              :max="999"
              :value-on-clear="10"
              size="small"
            />
            <span>级</span>
          </div>
          <small v-if="minimum && unknownLevel" class="muted">
            {{ unknownLevel }} 人未返回 QQ 等级，已排除
          </small>
        </div>
        <div
          v-if="minimum && (levelProgress || missingLevels.length || levelNotice)"
          class="level-lookup note"
        >
          <template v-if="levelProgress">
            <span>正在补查 QQ 等级 · {{ levelProgress.done }} / {{ levelProgress.total }}</span>
            <el-button size="small" @click="cancelLevels">停止补查</el-button>
            <el-progress
              :percentage="Math.round((100 * levelProgress.done) / levelProgress.total)"
              :show-text="false"
            />
          </template>
          <template v-else-if="selected?.protocol !== 'icalingua'">
            <span>
              {{ levelNotice || '可从 QQ 资料补查符合当前筛选的可申请成员。只查等级，不发申请。' }}
            </span>
            <el-button
              v-if="missingLevels.length"
              type="primary"
              size="small"
              :disabled="loading || !selected?.online"
              @click="lookupLevels"
            >
              补查等级（{{ missingLevels.length }}）
            </el-button>
          </template>
          <span v-else>
            当前连接没有返回这些成员的 QQ 等级。可切换到托管 NapCat 补查，群内等级不计入。
          </span>
        </div>
        <div v-if="multiple" class="check-bar">
          <el-checkbox
            :model-value="allChecked"
            :indeterminate="!allChecked && !!chosen.length"
            :disabled="!available.length || !!levelProgress"
            @change="flipAll"
          >
            跨页全选（{{ available.length }}）
          </el-checkbox>
          <el-checkbox
            :model-value="checked"
            :indeterminate="!checked && pageNumbers.some((n) => selectedNumbers.has(n))"
            :disabled="!pageNumbers.length"
            @change="flipPage"
          >
            全选本页
          </el-checkbox>
          <button
            v-if="chosen.length || showSelected"
            class="text-link"
            @click="showSelected = !showSelected"
          >
            {{ showSelected ? '查看全部' : '只看已选' }}
          </button>
        </div>
        <div v-loading="loading">
          <Empty
            v-if="!filtered.length"
            :title="
              loading
                ? '正在获取可访问的成员'
                : levelProgress
                  ? '正在核对等级'
                  : minimum && missingLevels.length
                    ? '暂无已核实达到等级的成员'
                    : '暂无匹配的群成员'
            "
          />
          <div
            class="person"
            v-for="m in rows"
            :key="m.user_id"
            :class="{ picked: multiple && selectedNumbers.has(String(m.user_id)) }"
          >
            <el-checkbox
              v-if="multiple"
              :aria-label="'选择成员 ' + m.user_id"
              :disabled="m.relation !== 'available'"
              :model-value="selectedNumbers.has(String(m.user_id))"
              @change="
                (yes: any) =>
                  yes
                    ? addNumbers([String(m.user_id)])
                    : (chosen = chosen.filter((n) => n !== String(m.user_id)))
              "
            />
            <div class="row flex">
              <Face :qq="String(m.user_id)" :name="m.card || m.nickname || String(m.user_id)" />
              <div class="flex">
                <b class="clamp">{{ m.card || m.nickname || '群成员' }}</b>
                <div class="inline muted">
                  <span>{{ m.user_id }}</span>
                  <small v-if="!compact || m.role !== 'member'">
                    {{
                      m.role === 'owner'
                        ? '群主'
                        : m.role === 'admin'
                          ? '管理员'
                          : m.role === 'member'
                            ? '成员'
                            : '身份未知'
                    }}
                  </small>
                  <small v-if="m.qq_level != null">QQ {{ m.qq_level }} 级</small>
                </div>
              </div>
            </div>
            <span
              class="relation"
              v-if="multiple"
              :class="m.relation === 'available' ? 'good' : 'muted'"
            >
              {{ relations[m.relation] }}
            </span>
            <div class="actions" v-else>
              <el-button
                v-if="m.relation === 'available'"
                :icon="UserRoundPlus"
                type="primary"
                link
                @click="select(m)"
              >
                添加好友
              </el-button>
              <el-button v-else-if="m.relation === 'friend'" link type="primary" @click="chat(m)">
                好友私聊
              </el-button>
              <el-button
                v-else-if="['prepared', 'submitted', 'question'].includes(m.relation)"
                link
                type="primary"
                @click="review"
              >
                {{ relations[m.relation] }}
              </el-button>
              <span v-else class="muted">{{ relations[m.relation] }}</span>
              <el-button v-if="!['self', 'blocked'].includes(m.relation)" link @click="chat(m, true)">
                群内 @
              </el-button>
            </div>
          </div>
        </div>
        <Pager v-model="page" :size="25" :total="filtered.length" />
      </template>
    </div>
    <template v-if="multiple && gid" #footer>
      <div class="between bottom-summary">
        <div>
          已选
          <b>{{ chosen.length }}</b>
          人
          <button v-if="chosen.length" class="text-link" @click="resetSelection">清空</button>
        </div>
        <el-button
          type="primary"
          :icon="ListPlus"
          :disabled="!chosen.length || !!levelProgress"
          @click="beginBatch"
        >
          批量添加好友
        </el-button>
      </div>
    </template>
  </el-drawer>
  <el-dialog
    :model-value="!!person"
    title="添加群好友"
    width="490px"
    append-to-body
    :close-on-click-modal="false"
    @close="person = undefined"
  >
    <div class="stack" v-if="person">
      <div class="between member-record">
        <div class="cell-person">
          <Face :name="person.nickname" :qq="String(person.user_id)" />
          <div class="flex">
            <b class="clamp">{{ person.card || person.nickname }}</b>
            <p>QQ {{ person.user_id }} · 群 {{ gid }}</p>
          </div>
        </div>
        <el-button link type="primary" :icon="Copy" @click="copy(String(person.user_id))">
          复制 QQ 号
        </el-button>
      </div>
      <div>
        <div class="between">
          <b>验证消息（选填）</b>
          <el-button link type="primary" :disabled="!verification.trim()" @click="copy(verification)">
            复制消息
          </el-button>
        </div>
        <el-input
          type="textarea"
          style="margin-top: 8px"
          v-model="verification"
          :rows="3"
          :maxlength="100"
          placeholder="说明身份、共同群和希望私聊的事项，方便对方决定是否通过"
        />
      </div>
      <div class="note">
        <QQProfileLink :qq="String(person.user_id)" />
        <p>
          请核对手机 QQ 登录账号，打开名片点「加好友」。若未能唤起
          QQ，请在群内搜索该号码。此处只登记进度，收到好友通知或同步名单后核验。
        </p>
      </div>
    </div>
    <template #footer>
      <el-button :disabled="busy" @click="prepare(false)">保存为待添加</el-button>
      <el-button type="primary" :loading="busy" @click="prepare(true)">已在 QQ 提交</el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.level-lookup {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.level-lookup span {
  flex: 1 1 180px;
  font-size: 13px;
}
.level-lookup .el-progress {
  flex: 1 1 100%;
}
.member-filters,
.level-filter {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 14px;
}
.level-filter {
  gap: 6px;
  font-size: 13px;
}
.member-filters .el-checkbox {
  margin: 0;
}
.level-filter .el-input-number {
  width: 98px;
}
.person .inline {
  flex-wrap: wrap;
  gap: 4px 8px;
}
.check-bar .el-checkbox {
  margin-right: 0;
}
.pick-mode,
.check-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.pick-mode {
  background: var(--pale);
  padding: 14px 16px;
  border-radius: 13px;
  color: var(--ink);
}
.pick-mode p {
  margin-top: 3px;
  font-size: 12px;
  color: var(--body);
}
.check-bar {
  padding: 0 10px;
  border-radius: 10px;
  background: var(--fog);
  gap: 8px 18px;
}
.check-bar .text-link,
.bottom-summary .text-link {
  font-size: 13px;
}
.bottom-summary .text-link {
  display: inline-flex;
  margin-left: 6px;
}
.bottom-summary b {
  color: var(--primary);
}
.relation {
  font-size: 12px;
  text-align: right;
}
.person.picked {
  background: var(--pale);
}
.person :deep(.el-checkbox) {
  padding-inline: 7px;
  min-height: 40px;
}
.person :deep(.el-checkbox__inner) {
  height: 17px;
  width: 17px;
}
.person :deep(.el-checkbox__inner:after) {
  left: 5px;
  top: 2px;
}
.person .flex {
  min-width: 0;
}
@media (max-width: 500px) {
  .pick-mode {
    padding: 10px;
    gap: 6px;
  }
  .pick-mode .el-button {
    padding: 0 10px;
  }
  .pick-mode b {
    font-size: 13px;
  }
  .pick-mode p {
    font-size: 11px;
  }
  .bottom-summary {
    font-size: 12px;
  }
  .check-bar {
    column-gap: 9px;
  }
  .check-bar .text-link {
    font-size: 12px;
  }
  .check-bar :deep(.el-checkbox__label) {
    font-size: 12px;
  }
}

.person {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 14px 0;
  border-bottom: 1px solid var(--line);
  font-size: 13px;
}
.person .muted {
  font-size: 12px;
  margin-top: 4px;
}
.person .actions {
  justify-content: flex-end;
}
@media (max-width: 550px) {
  .person .actions {
    max-width: 110px;
  }
  .person .inline {
    font-size: 11px;
  }
}

.member-record {
  gap: 8px;
  flex-wrap: wrap;
}
.member-record .cell-person {
  min-width: 0;
  flex: 1 1 165px;
}
.member-record p {
  overflow-wrap: anywhere;
}
.member-selector .el-select {
  min-width: 0;
}
@media (max-width: 550px) {
  .person {
    padding-block: 12px;
  }
  .member-record .cell-person {
    gap: 8px;
  }
  .member-record .el-button {
    margin-left: auto;
    min-height: 33px;
  }
  .member-selector {
    gap: 6px;
    flex-wrap: wrap;
  }
  .member-selector .el-select {
    width: 100%;
  }
  .member-selector .el-button {
    flex: auto;
  }
}
</style>
