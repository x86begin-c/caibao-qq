<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Copy, Search, UserRoundPlus, ClipboardList, RefreshCw } from 'lucide-vue-next'
import { api, base, query, nameOf, ok, warn, tickets, copy, compactScreen, type Row } from '../state'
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
  submitted: '等待对方通过',
  friend: '已是好友',
  self: '当前账号',
  blocked: '拒绝联系',
}
const filtered = computed(() =>
  members.value.filter(
    (m) =>
      (!relation.value || m.relation === relation.value) &&
      [m.user_id, m.nickname, m.card]
        .join(' ')
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()),
  ),
)
const rows = computed(() => filtered.value.slice((page.value - 1) * 25, page.value * 25))
let sequence = 0
async function groupOptions(q = '') {
  const data = await api(base() + '/contacts' + query({ kind: 'group', listed: true, q, size: 100 }))
  groups.value = data.items.filter((g: Row) => !['blocked', 'unsubscribed'].includes(g.consent))
}
async function show(g?: Row) {
  page.value = 1
  search.value = ''
  relation.value = ''
  members.value = []
  gid.value = g?.qq || ''
  groups.value = g ? [g] : []
  drawer.value = true
  if (g) await load()
  else await groupOptions()
}
async function load() {
  const current = ++sequence
  loading.value = true
  members.value = []
  page.value = 1
  try {
    const data = await api(base() + '/groups/' + gid.value + '/members')
    if (current === sequence) members.value = data
  } finally {
    if (current === sequence) loading.value = false
  }
}
function close() {
  sequence++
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
  person.value = m
  verification.value = ''
}
async function prepare(submitted: boolean) {
  if (!person.value) return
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
  <el-drawer
    :model-value="drawer"
    title="群成员 · 添加群好友"
    size="710px"
    @close="close"
    destroy-on-close
  >
    <div class="stack">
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
      </div>
      <div class="note">
        选择成员后，请在 QQ 群内提交好友申请。对方通过后，系统根据好友通知或同步名单核验。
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
        <div v-loading="loading">
          <Empty
            v-if="!filtered.length"
            :title="loading ? '正在获取可访问的成员' : '暂无匹配的群成员'"
          />
          <div class="person" v-for="m in rows" :key="m.user_id">
            <div class="row flex">
              <Face :qq="String(m.user_id)" :name="m.card || m.nickname || String(m.user_id)" />
              <div class="flex">
                <b class="clamp">{{ m.card || m.nickname || '群成员' }}</b>
                <div class="inline muted">
                  <span>{{ m.user_id }}</span>
                  <small v-if="!compact">
                    {{ m.role === 'owner' ? '群主' : m.role === 'admin' ? '管理员' : '成员' }}
                  </small>
                </div>
              </div>
            </div>
            <div class="actions">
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
                v-else-if="['prepared', 'submitted'].includes(m.relation)"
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
        OneBot 11 不支持主动加好友。请在 QQ
        群内打开成员资料，点「加好友」提交申请。若对方禁止添加，请停止操作。此处仅登记进度，好友关系由 QQ
        确认。
      </div>
    </div>
    <template #footer>
      <el-button :disabled="busy" @click="prepare(false)">保存为待添加</el-button>
      <el-button type="primary" :loading="busy" @click="prepare(true)">已在 QQ 提交</el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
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
