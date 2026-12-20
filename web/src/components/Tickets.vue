<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ClipboardList, Clock3 } from 'lucide-vue-next'
import {
  api,
  query,
  acct,
  fmt,
  canWrite,
  listen,
  ok,
  state,
  directFriends,
  ticketTypes,
  choose,
  warn,
  copy,
  confirm,
  isAdmin,
  type Row,
} from '../state'
const router = useRouter()
const open = computed({
  get: () => state.drawer === 'tickets',
  set: (v) => {
    if (!v) state.drawer = ''
  },
})
const kind = ref(''),
  status = ref('pending'),
  aid = ref(0),
  page = ref(1)
const data = ref<Row>({ items: [], total: 0 }),
  current = ref<Row | null>(null),
  note = ref(''),
  busy = ref(false)
async function load() {
  if (!open.value) return
  data.value = await api(
    '/tickets' +
      query({
        kind: kind.value,
        status: status.value,
        aid: aid.value || undefined,
        page: page.value,
        size: 15,
      }),
  )
}
watch(open, (v) => {
  if (v) {
    kind.value = state.ticketKind
    status.value = 'pending'
    aid.value = state.ticketKind ? state.aid : 0
    page.value = 1
    load()
  }
})
watch([kind, aid, status], () => {
  page.value = 1
  load()
})
watch(page, load)
listen(['tickets', 'contacts'], load, false, false)
function show(t: Row, approve: boolean) {
  current.value = { ...t, approve }
  note.value = ''
}
async function decide() {
  const t = current.value!
  if (t.approve && ['favorite', 'invite'].includes(t.kind) && !note.value.trim())
    return warn('请填写 QQ 客户端的实际操作结果')
  busy.value = true
  try {
    await api('/tickets/' + t.id, 'POST', { approve: t.approve, note: note.value })
    current.value = null
    ok('已记录处理结果')
    await load()
  } finally {
    busy.value = false
  }
}
function chat(t: Row) {
  const privateChat = t.kind === 'add_friend' || !t.group
  choose(t.account)
  open.value = false
  router.push({
    path: '/messages',
    query: { target: privateChat ? t.qq : t.group, kind: privateChat ? 'user' : 'group' },
  })
}
async function advance(t: Row, action: 'submitted' | 'sync' | 'manual-consent') {
  if (
    action === 'submitted' &&
    !(await confirm('请确认已在 QQ 客户端向 ' + t.qq + ' 提交了好友申请。此操作只记录进度。'))
  )
    return
  if (
    action === 'manual-consent' &&
    !(await confirm(
      '请确认对方已经明确同意和你人工私聊。此操作会记录本次许可，仅允许人工消息，群发和自动回复仍保持关闭。',
      '登记人工私聊许可',
    ))
  )
    return
  busy.value = true
  try {
    if (action === 'sync') {
      const result = await api('/accounts/' + t.account + '/sync/user', 'POST')
      ok('已同步 ' + result.count + ' 位好友，确认 ' + result.confirmed + ' 条新增好友记录')
    } else {
      await api('/tickets/' + t.id + '/' + action, 'POST')
      if (action === 'manual-consent') {
        ok('已登记人工私聊许可')
        chat(t)
        return
      }
      ok('等待对方通过')
    }
    await load()
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <el-drawer v-model="open" size="580px" title="待办中心">
    <div class="stack">
      <div class="row">
        <el-select v-model="aid" aria-label="待办账号">
          <el-option :value="0" label="全部账号" />
          <el-option v-for="a in state.accounts" :key="a.id" :value="a.id" :label="acct(a.id)" />
        </el-select>
        <el-select v-model="kind" aria-label="待办类型" placeholder="全部类型" clearable>
          <el-option v-for="(v, k) in ticketTypes" :key="k" :value="k" :label="v" />
        </el-select>
        <el-select v-model="status" aria-label="处理进度" placeholder="全部状态" clearable>
          <el-option label="待处理" value="pending" />
          <el-option label="已处理" value="approved" />
          <el-option label="待核实" value="unknown" />
          <el-option label="已拒绝" value="rejected" />
        </el-select>
      </div>
      <div v-if="kind === 'add_friend'" class="note">
        请在申请中心核对名单。已接入好友申请的账号可直接提交，其他账号请在 QQ
        中发送。核验通过后记录会移入
        <button class="text-link" @click="status = 'approved'">已处理</button>
        。
      </div>
      <Empty v-if="!data.total" title="当前没有匹配的待办" :icon="ClipboardList" />
      <section class="panel pad" v-for="t in data.items" :key="t.id">
        <div class="between">
          <h4>
            {{ ticketTypes[t.kind] }} {{ t.subtype === 'invite' ? '· 邀请账号入群' : '' }}
            <small class="muted">#{{ t.id }}</small>
          </h4>
          <Badge :value="t.status" />
        </div>
        <p class="meta">
          {{ acct(t.account) }} · {{ fmt(t.created) }}
          <br v-if="t.qq || t.group" />
          {{ t.qq ? '客户 ' + t.qq : '' }} {{ t.group ? '群 ' + t.group : '' }}
        </p>
        <div v-if="t.body" class="break">
          {{ t.kind === 'add_friend' ? '验证消息 · ' : '' }}{{ t.body }}
        </div>
        <div v-if="t.due" class="row warn">
          <Clock3 :size="14" />
          {{ fmt(t.due) }} 跟进
        </div>
        <p v-if="t.result || t.actor" class="note">
          {{ t.actor }} {{ t.result }} {{ t.handled ? fmt(t.handled) : '' }}
        </p>
        <div
          v-if="
            (t.kind === 'join_group' ||
              (t.kind === 'add_friend' &&
                t.status === 'pending' &&
                state.accounts.some((a) => a.id === t.account && directFriends(a))) ||
              t.status === 'unknown') &&
            canWrite
          "
          class="actions end"
        >
          <el-button
            type="primary"
            @click="
              () => {
                choose(t.account)
                open = false
                router.push({
                  path: '/requests',
                  query: {
                    tab:
                      t.kind === 'join_group'
                        ? 'groups'
                        : t.kind === 'add_friend'
                          ? 'friends'
                          : 'review',
                    status: t.status,
                  },
                })
              }
            "
          >
            在申请中心处理
          </el-button>
        </div>
        <div v-else-if="t.kind === 'add_friend' && canWrite" class="actions end">
          <template v-if="t.status === 'pending'">
            <el-button link @click="copy(t.qq)">复制 QQ 号</el-button>
            <el-button v-if="t.body" link @click="copy(t.body)">复制验证消息</el-button>
            <el-button link @click="show(t, false)">取消跟进</el-button>
            <el-button v-if="t.subtype === 'prepared'" :loading="busy" @click="advance(t, 'submitted')">
              已在 QQ 提交
            </el-button>
            <el-button type="primary" :loading="busy" @click="advance(t, 'sync')">同步核验</el-button>
          </template>
          <template v-if="t.status === 'approved'">
            <el-button v-if="t.can_chat" type="primary" @click="chat(t)">去私聊</el-button>
            <el-button
              v-else-if="isAdmin && t.listed && t.consent === 'unknown'"
              type="primary"
              :loading="busy"
              @click="advance(t, 'manual-consent')"
            >
              登记私聊许可
            </el-button>
            <span class="muted" v-else>
              {{ t.listed ? '请先在好友管理核对人工消息许可' : '已不在好友列表' }}
            </span>
          </template>
        </div>
        <div class="actions end" v-else-if="canWrite && t.status === 'pending'">
          <el-button v-if="['human', 'follow'].includes(t.kind)" @click="chat(t)">查看会话</el-button>
          <el-button @click="show(t, false)">拒绝</el-button>
          <el-button type="primary" @click="show(t, true)">
            {{ ['friend_request', 'group_request', 'review'].includes(t.kind) ? '通过' : '登记完成' }}
          </el-button>
        </div>
      </section>
      <Pager v-model="page" :total="data.total" :size="15" />
    </div>
  </el-drawer>
  <el-dialog
    :model-value="!!current"
    @close="current = null"
    title="确认处理待办"
    width="460px"
    append-to-body
  >
    <template v-if="current">
      <p v-if="['invite', 'favorite'].includes(current.kind)" class="note amber">
        {{
          current.kind === 'favorite'
            ? '此处只登记收藏结果。需要申请入群，请前往申请中心批量提交。'
            : '邀请他人入群请先确认对方授权，在 QQ 操作后登记实际结果。'
        }}
      </p>
      <p v-else-if="['friend_request', 'group_request'].includes(current.kind)" class="note">
        将向 QQ 协议端提交{{ current.approve ? '同意' : '拒绝' }}请求。申请通过后仍需单独登记联系授权。
      </p>
      <p v-else-if="current.kind === 'review'" class="note">
        {{ current.approve ? '通过后工作流将继续执行。' : '拒绝后终止本次工作流。' }}
      </p>
      <p v-else-if="current.kind === 'add_friend'" class="note">
        将停止跟进这条申请，已在 QQ 提交的请求无法从这里撤回。
      </p>
      <el-input
        v-model="note"
        type="textarea"
        :rows="3"
        placeholder="处理结果或说明"
        maxlength="500"
        style="margin-top: 14px"
      />
    </template>
    <template #footer>
      <el-button @click="current = null">取消</el-button>
      <el-button type="primary" :loading="busy" @click="decide">
        确认{{ current?.approve ? '处理' : '拒绝' }}
      </el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.meta {
  font-size: 12px;
  margin: 10px 0;
}
.note,
.end {
  margin-top: 14px;
}
.break {
  font-size: 13px;
}
</style>
