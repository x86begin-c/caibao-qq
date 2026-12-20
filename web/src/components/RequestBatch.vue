<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  ArrowRight,
  FileUp,
  ListChecks,
  CircleCheck,
  Check,
  Minus,
  Users,
  UserRoundPlus,
  FileText,
} from 'lucide-vue-next'
import SubmitRequests from './SubmitRequests.vue'
import QQProfileLink from './QQProfileLink.vue'
import { api, base, copy, directFriends, fileText, ok, state, selected, warn, type Row } from '../state'
const router = useRouter()
const nativeGroups = computed(() => !friends.value && selected.value?.group_applications === 'napcat')
const direct = computed(() =>
  friends.value
    ? directFriends(selected.value)
    : nativeGroups.value || selected.value?.protocol === 'icalingua',
)
const submit = ref<InstanceType<typeof SubmitRequests>>()
function openSubmit() {
  const entries = (result.value?.items || [])
    .filter((r: Row) => r.id)
    .map((r: Row) => ({
      id: r.id,
      name: r.name,
      body: r.verification,
      qq: friends.value ? r.number : '',
      group: friends.value ? group.value : r.number,
      kind: friends.value ? 'add_friend' : 'join_group',
    }))
  if (entries.length && aid === state.aid) {
    visible.value = false
    submit.value?.open(entries)
  }
}
const emit = defineEmits<{ saved: [items: Row[]]; navigate: []; finished: [] }>()
const visible = ref(false),
  friends = ref(false),
  group = ref(''),
  raw = ref(''),
  verification = ref(''),
  upload = ref<HTMLInputElement>(),
  busy = ref(false)
const step = ref(0),
  result = ref<Row>(),
  fileName = ref(''),
  skippedOnly = ref(false)
const byNumber = computed(() => friends.value && !group.value)
const memberFilters = ref<Row>({})
const numbers = computed(() => raw.value.split(/[\s,，、;；]+/).filter(Boolean))
const reviewPage = ref(1)
const rows = computed<Row[]>(
  () => result.value?.items.filter((i: Row) => !skippedOnly.value || i.reason) || [],
)
const skipped = computed(() => (result.value ? result.value.items.length - result.value.count : 0))
const disabled = computed(
  () =>
    !numbers.value.length ||
    (!group.value && numbers.value.length > 100) ||
    !!numbers.value.find((k) => k.length > 64),
)
let session = 0,
  aid = 0
function show(gid = '', chosen: string[] = [], search = false, filters: Row = {}) {
  session++
  aid = state.aid
  group.value = gid
  memberFilters.value = gid ? filters : {}
  friends.value = !!gid || search
  step.value = 0
  result.value = undefined
  reviewPage.value = 1
  raw.value = chosen.join('\n')
  fileName.value = ''
  verification.value = ''
  skippedOnly.value = false
  visible.value = true
}
function toggleSkipped() {
  skippedOnly.value = !skippedOnly.value
  reviewPage.value = 1
}
function showNumbers() {
  show('', [], true)
}
defineExpose({ show, showNumbers })
async function read(e: Event) {
  const file = fileText(e)
  if (!file) return
  if (file.size > 65536) return warn('文件不能超过 64 KB，请分批导入')
  const current = session
  busy.value = true
  try {
    const value = await file.text()
    if (current !== session) return
    if (value.includes('\u0000') || value.includes('\uFFFD'))
      return warn('请上传 UTF-8 文本或单列 CSV 文件')
    let input = value.replace(/^\uFEFF/, '')
    if (/\.csv$/i.test(file.name)) {
      // A second column may contain a phone number or a note, never treat it as a group.
      const entries: string[] = []
      for (const line of input.split(/\r\n?|\n/)) {
        const cell = line.trim()
        if (!cell) continue
        const match = cell.match(/^(?:"([^"]*)"|([^"]+))$/)
        const item = (match?.[1] ?? match?.[2] ?? '').trim()
        if (!match || /[\s,，、;；]/.test(item))
          return warn('请只保留群号一列，每行一个群号。也可以粘贴群号列表。')
        if (item) entries.push(item)
      }
      input = entries.join('\n')
    }
    raw.value = input.replace(/^\s*(?:群号|group_id)\s*(?:\r?\n|$)/i, '')
    fileName.value = file.name
  } catch {
    warn('读取失败，请直接粘贴群号')
  } finally {
    busy.value = false
  }
}
async function check(preview: boolean, send = false) {
  if (busy.value || disabled.value || aid !== state.aid) return
  // Only the rows shown as eligible in this preview can be registered, even if
  // the group or an older application changes while the dialog is open.
  const reviewed: Row[] = preview ? [] : (result.value?.items ?? [])
  const targets = preview ? numbers.value : reviewed.filter((r) => !r.reason).map((r) => r.number)
  if (!targets.length) return
  busy.value = true
  const current = session
  try {
    const response = await api(base(aid) + '/requests/prepare', 'POST', {
      kind: friends.value ? 'add_friend' : 'join_group',
      group: group.value,
      by_number: byNumber.value,
      ...memberFilters.value,
      numbers: targets,
      verification: verification.value,
      preview,
    })
    if (current !== session || aid !== state.aid) return
    if (!preview) {
      const accepted = response.items
      let index = 0
      response.items = reviewed.map((r) => (r.reason ? r : accepted[index++]))
    }
    result.value = response
    reviewPage.value = 1
    skippedOnly.value = false
    step.value = preview ? 1 : 2
    if (!preview) {
      emit('saved', response.items)
      if (response.count && send) openSubmit()
      else if (response.count) ok('已加入待提交列表，共 ' + response.count + ' 条')
    }
  } finally {
    busy.value = false
  }
}
function visit() {
  visible.value = false
  emit('navigate')
  router.push({
    path: '/requests',
    query: { tab: friends.value ? 'friends' : 'groups', status: 'prepared' },
  })
}
</script>
<template>
  <el-dialog
    v-model="visible"
    width="580px"
    class="application-modal"
    :title="
      byNumber
        ? '按 QQ 号添加好友'
        : friends
          ? '批量添加群好友'
          : direct
            ? '批量申请加群'
            : '批量登记群号'
    "
    append-to-body
    destroy-on-close
    :show-close="!busy"
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
  >
    <div class="stack">
      <div class="steps" aria-label="批量申请进度">
        <div
          v-for="(name, i) in [
            byNumber ? '输入 QQ 号' : friends ? '选择成员' : '导入群号',
            '核对名单',
            direct ? '提交申请' : '加入待办',
          ]"
          :key="name"
          :class="{ done: i <= step }"
        >
          <span>
            <Check v-if="i < step" :size="13" />
            <template v-else>{{ i + 1 }}</template>
          </span>
          {{ name }}
        </div>
      </div>
      <template v-if="step === 0">
        <div v-if="byNumber">
          <div class="between">
            <b>好友 QQ 号</b>
            <small class="muted">{{ numbers.length }} / 100</small>
          </div>
          <el-input
            type="textarea"
            v-model="raw"
            :rows="4"
            resize="vertical"
            :disabled="busy"
            placeholder="输入一个或多个 QQ 号，用换行、空格或逗号分隔"
            aria-label="好友 QQ 号"
          />
          <p class="hint" :class="{ danger: disabled && numbers.length }">
            无需同群。每次最多核对 100 个号码，搜索不会发送申请。
          </p>
        </div>
        <div v-else-if="friends" class="chosen">
          <UserRoundPlus :size="20" />
          <span>来自群 {{ group }}</span>
          <b>已选 {{ numbers.length }} 人</b>
          <small v-if="memberFilters.exclude_managers">已排除群主及管理员</small>
          <small v-if="memberFilters.min_qq_level">QQ ≥ {{ memberFilters.min_qq_level }} 级</small>
        </div>
        <template v-else>
          <div>
            <div class="between">
              <b>
                群号
                <small class="muted">{{ numbers.length }} / 100</small>
              </b>
              <input
                type="file"
                ref="upload"
                accept=".txt,.csv,text/csv,text/plain"
                hidden
                @change="read"
              />
              <el-button link type="primary" :icon="FileUp" @click="upload?.click()" :disabled="busy">
                导入 TXT / CSV
              </el-button>
            </div>
            <el-input
              type="textarea"
              v-model="raw"
              @input="fileName = ''"
              :rows="5"
              resize="vertical"
              placeholder="粘贴群号，用换行、空格或逗号分隔"
              :disabled="busy"
              aria-label="批量群号"
            />
            <small v-if="fileName" class="file clamp">
              <FileText :size="14" />
              {{ fileName }}
            </small>
            <p class="hint" :class="{ danger: disabled && numbers.length }">
              每批最多 100 个群号，单个字段不超过 64 字符。文件请使用 UTF-8 单列格式。
            </p>
          </div>
        </template>
        <div>
          <div class="between">
            <b>验证消息</b>
            <small class="muted">选填</small>
          </div>
          <el-input
            v-model="verification"
            :rows="2"
            type="textarea"
            :placeholder="direct ? '填写身份和申请原因' : '填写身份和申请原因，提交时可单独复制'"
            maxlength="100"
            show-word-limit
            :disabled="busy"
            aria-label="批量验证消息"
          />
          <div class="tokens">
            插入
            <button
              v-for="token in byNumber
                ? ['{昵称}', '{QQ号}']
                : friends
                  ? ['{昵称}', '{QQ号}', '{群号}']
                  : ['{群号}']"
              :key="token"
              :disabled="busy || verification.length + token.length > 100"
              @click="verification += token"
            >
              {{ token }}
            </button>
          </div>
        </div>
      </template>
      <template v-else-if="result">
        <div class="chosen">
          <component :is="step === 2 ? CircleCheck : ListChecks" :size="21" />
          <b>{{ step === 2 ? '已登记' : '可登记' }} {{ result.count }} 条</b>
          <button v-if="skipped" class="text-link" :aria-pressed="skippedOnly" @click="toggleSkipped">
            {{ skippedOnly ? '显示全部' : '仅看跳过' }} · {{ skipped }}
          </button>
          <span v-else>无重复或异常</span>
        </div>
        <p
          v-if="friends && direct && step === 1 && result.count && !verification.trim()"
          class="note amber"
        >
          本批验证消息为空。想让对方知道你是谁，可点“修改”补充说明。
        </p>
        <div class="preview-rows" :key="reviewPage + String(skippedOnly)">
          <div
            class="item"
            v-for="(r, i) in rows.slice((reviewPage - 1) * 50, reviewPage * 50)"
            :key="i"
          >
            <div class="flex">
              <b class="clamp">{{ r.name || (friends ? 'QQ ' + r.number : '群 ' + r.number) }}</b>
              <small v-if="r.name" class="muted">{{ r.number }}</small>
              <el-button
                v-if="friends && !direct && !r.reason"
                link
                type="primary"
                @click="copy(r.number)"
              >
                复制 QQ 号
              </el-button>
              <QQProfileLink v-if="friends && !direct && !r.reason" :qq="r.number" />
              <p v-if="r.verification && !r.reason" class="break">{{ r.verification }}</p>
            </div>
            <span :class="r.reason ? 'warn' : 'good'">
              <component :is="r.reason ? Minus : Check" :size="14" />
              {{ r.reason || (step === 2 ? '待提交' : '可登记') }}
            </span>
          </div>
        </div>
        <Pager v-if="rows.length > 50" v-model="reviewPage" :size="50" :total="rows.length" />
      </template>
      <div v-if="direct" class="handoff">
        <Users :size="17" />
        <div>
          <b>
            {{
              nativeGroups
                ? '个人 QQ'
                : selected?.protocol === 'icalingua'
                  ? 'Icalingua++ · QQ'
                  : 'NapCat · QQ'
            }}
            {{ selected?.qq }}
          </b>
          <p v-if="nativeGroups">
            {{
              selected?.online
                ? '财宝会读取每个群的入群要求。核对并确认后，由当前 QQ 逐条提交。'
                : '账号离线，可以先保存群号，上线后在申请中心提交。'
            }}
          </p>
          <p v-else>
            预检和保存不会发送申请。确认后逐条提交，以{{ friends ? '好友' : '群组' }}名单核验结果。{{
              selected?.online ? '' : '账号离线，可先保存名单。'
            }}
          </p>
        </div>
      </div>
      <div v-else class="handoff">
        <Users :size="17" />
        <div>
          <b v-if="!friends">当前连接仅支持登记群号</b>
          <p v-if="!friends">请用财宝的「扫码登录个人 QQ」完成配对。已有名单可在申请中心勾选后提交。</p>
          <b v-if="friends">NapCat · 在 QQ 客户端提交</b>
          <p v-if="friends">
            {{
              byNumber
                ? '在手机 QQ 名片点“加好友”。若未唤起 QQ，请复制号码搜索。'
                : '在来源群的成员名片点“加好友”。'
            }}
            请核对手机登录的是当前账号。想在财宝批量添加好友，请选择 Icalingua++ 登录。
          </p>
        </div>
      </div>
    </div>
    <template #footer>
      <div class="actions end">
        <el-button v-if="step === 1" :disabled="busy" :icon="ArrowLeft" @click="step = 0">
          修改
        </el-button>
        <el-button v-else :disabled="busy" @click="visible = false">
          {{ step === 2 ? '完成' : '取消' }}
        </el-button>
        <el-button
          v-if="step === 0"
          :icon="ListChecks"
          type="primary"
          :loading="busy"
          :disabled="disabled"
          @click="check(true)"
        >
          {{ byNumber ? '搜索并核对' : '预检名单' }}
        </el-button>
        <el-button
          v-else-if="step === 1"
          :type="direct ? 'default' : 'primary'"
          :loading="busy"
          :disabled="!result?.count"
          @click="check(false)"
        >
          {{ direct ? '仅保存' : '加入待提交' }}（{{ result?.count }}）
        </el-button>
        <el-button v-else :type="direct ? 'default' : 'primary'" :icon="ArrowRight" @click="visit">
          查看待提交
        </el-button>
        <el-button
          v-if="direct && step > 0"
          type="primary"
          :disabled="!result?.count || !selected?.online || busy"
          @click="step === 1 ? check(false, true) : openSubmit()"
        >
          {{ nativeGroups ? '检查入群要求' : '继续提交' }}（{{ result?.count }}）
        </el-button>
      </div>
    </template>
  </el-dialog>
  <SubmitRequests ref="submit" @finished="emit('finished')" />
</template>
<style scoped>
.steps,
.steps > div,
.steps span,
.chosen,
.tokens,
.item,
.item > span,
.handoff,
.file {
  display: flex;
  align-items: center;
  gap: 8px;
}
.steps {
  padding: 5px 0 4px;
  justify-content: space-between;
  counter-reset: step;
}
.steps > div {
  color: var(--muted);
  font-size: 13px;
  font-weight: 550;
  white-space: nowrap;
}
.steps > div:not(:first-child) {
  flex: 1;
}
.steps > div:not(:first-child)::before {
  content: '';
  height: 1px;
  background: var(--line);
  flex: 1;
}
.steps span {
  border-radius: 50%;
  width: 23px;
  height: 23px;
  justify-content: center;
  background: var(--fog);
  font-size: 12px;
}
.steps .done {
  color: var(--primary);
}
.done span {
  background: var(--active-fill);
  color: white;
}
.chosen {
  padding: 14px;
  background: var(--pale);
  border-radius: 12px;
  color: var(--primary);
}
.chosen > :last-child {
  margin-left: auto;
  font-size: 13px;
}
.between {
  margin-bottom: 8px;
}
.hint,
.tokens,
.file {
  margin-top: 7px;
}
.tokens {
  font-size: 12px;
  color: var(--muted);
}
.tokens button {
  color: var(--primary);
  background: var(--soft);
  padding: 4px 9px;
  border-radius: 7px;
}
.handoff {
  align-items: flex-start;
  padding: 13px 15px;
  color: var(--body);
  background: var(--fog);
  border-radius: 12px;
  font-size: 13px;
  line-height: 1.7;
}
.handoff svg {
  margin-top: 3px;
  flex-shrink: 0;
}
.handoff p {
  color: var(--body);
  margin-top: 3px;
}
.preview-rows {
  max-height: 38vh;
  overflow: auto;
  overscroll-behavior: contain;
}
.item {
  padding: 10px 4px;
  justify-content: space-between;
}
.item + .item {
  border-top: 1px solid var(--line);
}
.item p {
  font-size: 13px;
  margin-top: 4px;
}
.item > span {
  max-width: 47%;
  font-size: 12px;
  gap: 4px;
}
@media (max-width: 480px) {
  .steps,
  .steps > div {
    gap: 4px;
    font-size: 11px;
  }
  .steps span {
    width: 18px;
    height: 18px;
    font-size: 10px;
  }
  .chosen {
    padding: 10px;
    font-size: 13px;
    flex-wrap: wrap;
  }
}
</style>
