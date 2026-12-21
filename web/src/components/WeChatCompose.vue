<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Clock3, Save, Send, BookOpen, UserRoundPlus } from 'lucide-vue-next'
import { api, confirm, consents, ok, randomKey, UnconfirmedOperation, warn, type Row } from '../state'
import {
  kindName,
  renderText,
  toSeconds,
  uniqueLines,
  type Op,
  type Person,
  type Summary,
} from '../wechat'
import ReplyLibrary from './ReplyLibrary.vue'

const props = defineProps<{ root: string; ready: boolean }>()
const emit = defineEmits<{ created: [id: number] }>()
const visible = ref(false),
  action = ref<Op>('send'),
  people = ref<Person[]>([])
const addresses = ref(''),
  body = ref(''),
  when = ref(''),
  interval = ref(30)
const saving = ref(false),
  consented = ref(false),
  uncertain = ref(false)
const key = ref(''),
  templates = ref<Row[]>([]),
  picker = ref<number>()
const apply = computed(() => action.value === 'apply')
const names = computed(() =>
  apply.value ? uniqueLines(addresses.value) : people.value.map((p) => p.name),
)
const length = computed(() => (apply.value ? 100 : 1900))
const rows = computed(() =>
  names.value.map((name, i) => {
    const p = people.value[i]
    const blocked = !apply.value && (p.ambiguous || p.consent !== 'allowed' || !p.proof)
    const invalid = apply.value && !/^(?:[A-Za-z][A-Za-z0-9_-]{5,19}|1[3-9][0-9]{9})$/.test(name)
    const reason = apply.value
      ? invalid
        ? '格式有误'
        : '好友申请'
      : (p.ambiguous ? '重名' : consents[p.consent]) + ' · ' + kindName(p.kind)
    return { name, reason, invalid, blocked, text: renderText(body.value.trim(), name) }
  }),
)
const available = computed(() => rows.value.filter((row) => !row.invalid && !row.blocked).length)
const warning = computed(() => {
  if (!names.value.length)
    return apply.value ? '请逐行填写已同意接收申请的微信号或手机号' : '请选择联系人'
  if (names.value.length > 200) return '一次最多 200 项，请缩小范围'
  if (apply.value && new Set(names.value.map((s) => s.toLowerCase())).size !== names.value.length)
    return '存在仅大小写不同的微信号，请核对'
  if (rows.value.some((r) => r.invalid)) return '请检查名单中标注格式有误的微信号或手机号'
  if (!apply.value && !body.value.trim()) return '请填写消息正文'
  if (/\{(?:QQ号?|群号|群名|账号|发送者|内容|时间|qq|target)\}/.test(body.value))
    return '微信仅支持 {昵称}，请调整模板变量'
  if (rows.value.some((r) => Array.from(r.text).length > length.value))
    return '替换昵称后有正文超长，请缩短'
  if (when.value && (!Number.isFinite(toSeconds(when.value)) || toSeconds(when.value) <= 0))
    return '请检查时间'
  if (!Number.isInteger(interval.value) || interval.value < 1 || interval.value > 86400)
    return '间隔应在 1 至 86400 秒之间'
  return ''
})
watch([addresses, body, when, interval], () => {
  consented.value = false
})
function show(op: Op, chosen: Person[], preset = '') {
  if (saving.value) return
  key.value = randomKey()
  action.value = op
  people.value = chosen
  addresses.value = ''
  body.value = preset
  interval.value = 30
  when.value = ''
  consented.value = false
  uncertain.value = false
  picker.value = undefined
  visible.value = true
}
defineExpose({ show })
async function getTemplates(open: boolean) {
  if (!open) return
  const data = await api<Row[]>('/templates')
  templates.value = data.filter((item) => item.body?.trim() && !item.has_image)
}
async function useTemplate(id: number) {
  picker.value = undefined
  const item = templates.value.find((t) => t.id === id)
  if (!item) return
  if (body.value && !(await confirm('用所选模板替换当前文字？', '替换正文'))) return
  body.value = item.body
}
async function create(draft: boolean) {
  if (saving.value || uncertain.value) return
  if (warning.value) return warn(warning.value)
  if (!draft) {
    if (!props.ready || !available.value || !consented.value) return
    if (when.value && toSeconds(when.value) <= Date.now() / 1000)
      return warn('计划时间已过，请重选或清空时间')
  }
  saving.value = true
  try {
    const task = await api<Summary>(props.root + '/tasks', 'POST', {
      action: action.value,
      contacts: people.value.map((p) => p.id),
      addresses: apply.value ? names.value : [],
      body: body.value.trim(),
      key: key.value,
      draft,
      confirmed: !draft && consented.value,
      run_at: toSeconds(when.value),
      interval: interval.value,
    })
    visible.value = false
    ok(draft ? '草稿已保存' : '已加入任务列表，请在电脑确认')
    emit('created', task.id)
  } catch (error) {
    if (error instanceof UnconfirmedOperation) uncertain.value = true
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <el-dialog
    v-model="visible"
    :title="apply ? '添加微信好友' : names.length > 1 ? '发起微信群发' : '写微信消息'"
    width="700px"
    append-to-body
    :close-on-click-modal="false"
    :close-on-press-escape="!saving"
    :show-close="!saving"
  >
    <div class="stack wx-compose">
      <div v-if="apply" class="column">
        <label for="wx-addresses">申请对象 · {{ names.length }} 项</label>
        <el-input
          id="wx-addresses"
          v-model="addresses"
          type="textarea"
          :rows="4"
          placeholder="每行一个微信号或大陆手机号，最多 200 项"
          maxlength="6000"
        />
        <small>两端的联系人独立管理。请勿填写 QQ 号、群昵称或群号。</small>
      </div>
      <div class="actions wx-tools">
        <el-select
          v-model="picker"
          filterable
          placeholder="复用文字模板"
          aria-label="复用文字模板"
          :prefix-icon="BookOpen"
          @visible-change="getTemplates"
          @change="useTemplate"
        >
          <el-option v-for="t in templates" :key="t.id" :value="t.id" :label="t.name" />
        </el-select>
        <ReplyLibrary v-model="body" :limit="length" :disabled="saving" />
        <button v-if="!apply" class="text-link" @click="body += '{昵称}'">插入昵称</button>
      </div>
      <el-input
        v-model="body"
        type="textarea"
        :rows="4"
        :maxlength="length"
        show-word-limit
        :placeholder="
          apply ? '填写验证语，留空使用微信默认内容' : '填写消息正文，{昵称} 会替换为微信会话名'
        "
      />
      <div class="form-grid wx-date">
        <label class="column">
          开始时间 · 本机时区
          <el-input
            v-model="when"
            type="datetime-local"
            :prefix-icon="Clock3"
            aria-label="开始时间"
            clearable
          />
          <small>留空立即排队。草稿需手动启动。</small>
        </label>
        <label v-if="names.length > 1 || apply" class="column">
          每项间隔（秒）
          <el-input-number
            v-model="interval"
            :min="1"
            :max="86400"
            :precision="0"
            controls-position="right"
          />
          <small>从上一项完成起算，每项都需本机确认。</small>
        </label>
      </div>
      <div v-if="names.length" class="column">
        <div class="between">
          <strong>逐项预览</strong>
          <small>共 {{ rows.length }} 项 · {{ available }} 项可核对</small>
        </div>
        <div class="wx-preview">
          <article v-for="(row, index) in rows" :key="index">
            <div class="between">
              <b>{{ row.name }}</b>
              <small :class="{ problem: row.invalid || row.blocked }">
                {{ row.reason }}{{ row.blocked ? ' · 将跳过' : '' }}
              </small>
            </div>
            <p>{{ row.text || (apply ? '（使用微信默认内容）' : '待填写正文') }}</p>
          </article>
        </div>
      </div>
      <div v-if="uncertain" class="note amber">提交结果未知，请关闭此窗口并先到任务列表核对记录。</div>
      <p v-else-if="warning" class="hint" role="status">{{ warning }}</p>
      <div v-else-if="!ready || !available" class="note">
        {{
          !ready ? '电脑尚未连接或未核对微信账号。' : '当前名单没有可执行的对象，请检查重名和联系授权。'
        }}可保存草稿，稍后在任务列表处理。
      </div>
      <el-checkbox v-else v-model="consented" class="wx-approved">
        我已核对预览，确认所选对象同意接收本次{{ apply ? '好友申请' : '消息' }}。
      </el-checkbox>
    </div>
    <template #footer>
      <div class="actions wx-footer">
        <el-button :disabled="saving" @click="visible = false">关闭</el-button>
        <el-button :icon="Save" :disabled="!!warning || saving || uncertain" @click="create(true)">
          存草稿
        </el-button>
        <el-button
          :icon="apply ? UserRoundPlus : Send"
          type="primary"
          :disabled="!ready || !!warning || !consented || uncertain || !available"
          :loading="saving"
          @click="create(false)"
        >
          加入任务
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>
<style scoped>
.wx-compose {
  font-size: 13px;
  gap: 14px;
}
.wx-tools {
  gap: 15px;
}
.wx-tools .el-select {
  width: 170px;
}
.wx-date {
  row-gap: 10px;
}
.wx-date .el-input-number {
  width: 100%;
}
.wx-preview {
  max-height: 190px;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: 10px;
}
article {
  padding: 11px 14px;
  overflow-wrap: anywhere;
}
article + article {
  border-top: 1px solid var(--line);
}
article div small {
  flex: none;
}
article p {
  white-space: pre-wrap;
  line-height: 1.7;
  margin-top: 5px;
}
small {
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}
.problem {
  color: var(--amber);
}
.wx-footer {
  justify-content: flex-end;
}
.wx-approved {
  height: auto;
  white-space: normal;
  align-items: baseline;
}
.wx-approved :deep(.el-checkbox__label) {
  line-height: 1.7;
}
@media (max-width: 580px) {
  .wx-date {
    grid-template-columns: 1fr;
  }
  .wx-footer .el-button {
    padding: 0 10px;
  }
  .wx-footer :deep(.el-icon) {
    display: none;
  }
  .wx-tools {
    gap: 10px;
  }
  .wx-tools .el-select {
    width: 135px;
  }
}
</style>
