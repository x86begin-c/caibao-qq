<script setup lang="ts">
import { computed, ref, watch, onMounted } from 'vue'
import { UserRoundCheck, UsersRound, ScanText, ArrowUpRight, Check, ShieldCheck } from 'lucide-vue-next'
import { api, base, ok, query, warn, confirm, nameOf, state, type Row } from '../state'
import BatchProgress from './BatchProgress.vue'
const props = defineProps<{ aid: number }>()
const location = base(props.aid)
const busy = ref(false),
  ready = ref(false),
  used = ref(0),
  rule = ref<Row>({}),
  example = ref(''),
  trial = ref<Row>()
const modes = [
  { value: 'off', label: '人工审核' },
  { value: 'keywords', label: '包含关键词' },
  { value: 'exact', label: '完整匹配' },
  { value: 'all', label: '全部通过' },
]
const needsKeywords = computed(() => ['exact', 'keywords'].includes(rule.value.friend_mode))
const multiple = ref<InstanceType<typeof BatchProgress>>()
const field = ref('approval'),
  groups = ref<Row[]>([]),
  chosen = ref<string[]>([]),
  loading = ref(false),
  text = ref(''),
  enable = ref(true)
const groupNames = new Map<string, Row>()
const selected = computed(() => chosen.value.map((k) => groupNames.get(k)).filter(Boolean) as Row[])
const groupLabel = computed(() => (field.value === 'approval' ? '入群自动审批' : '群好友口令'))
let seq = 0,
  checkId = 0
async function options(q = '') {
  let id = ++seq
  loading.value = true
  try {
    const data = await api(location + '/contacts' + query({ kind: 'group', listed: true, q, size: 100 }))
    if (id === seq) {
      groups.value = data.items
      for (const g of groups.value) groupNames.set(g.qq, g)
    }
  } finally {
    if (id === seq) loading.value = false
  }
}
async function refresh() {
  const res = await api(location + '/friend-rule')
  rule.value = res.rule
  if (rule.value.friend_mode === 'keywords' && !rule.value.friend_keywords)
    rule.value.friend_mode = 'off'
  used.value = res.used
  ready.value = true
}
onMounted(() => {
  refresh()
  options()
})
watch(
  [example, rule],
  () => {
    checkId++
    trial.value = undefined
  },
  { deep: true },
)
watch(field, () => {
  text.value = ''
  enable.value = true
})
async function test() {
  let id = ++checkId
  const result = await api(location + '/friend-rule/preview', 'POST', {
    ...rule.value,
    text: example.value,
  })
  if (checkId === id) trial.value = result
}
async function save() {
  if (busy.value) return
  if (needsKeywords.value && !rule.value.friend_keywords.trim()) return warn('请填写验证关键词')
  if (
    rule.value.friend_mode === 'all' &&
    !(await confirm(
      '除已拒绝联系、已退订、命中排除词和超过限额的申请外，系统将自动同意此账号收到的所有新好友申请。',
      '启用全部通过',
    ))
  )
    return
  if (state.aid !== props.aid) return
  busy.value = true
  try {
    await api(location + '/friend-rule', 'PUT', rule.value)
    await refresh()
    ok('好友申请规则已保存')
  } finally {
    busy.value = false
  }
}
async function apply() {
  if (busy.value || !selected.value.length) return
  if (enable.value && !text.value.trim())
    return warn('请填写' + (field.value === 'approval' ? '关键词' : '口令'))
  const title = (enable.value ? '启用' : '关闭') + groupLabel.value
  const targets = selected.value.slice()
  const data = { field: field.value, enabled: enable.value, keywords: text.value.trim() }
  if (
    !(await confirm(
      '将为所选的 ' + targets.length + ' 个群' + title + '。仅更新本项规则，其他设置保持不变。',
      title,
    ))
  )
    return
  if (state.aid !== props.aid) return
  busy.value = true
  try {
    await multiple.value?.run(
      title,
      targets,
      (g) => nameOf(g) + ' · ' + g.qq,
      async (g) => {
        await api(location + '/groups/' + g.qq + '/request-rule', 'PUT', data, true)
        if (data.field === 'approval') {
          g.policy.auto_approve = data.enabled
          if (data.enabled) g.policy.keywords = data.keywords
        } else g.policy.friend_trigger = data.enabled ? data.keywords : ''
        return '已' + title
      },
    )
    await options()
  } finally {
    busy.value = false
  }
}
function current(g: Row) {
  const p = g.policy
  if (field.value === 'approval') return p.auto_approve ? p.keywords : '未开启'
  return p.friend_trigger || '未开启'
}
</script>
<template>
  <div class="rule-layout">
    <section class="panel">
      <div class="panel-title">
        <h3>
          <UserRoundCheck :size="19" />
          自动通过好友申请
        </h3>
        <small class="muted">今日自动通过 {{ used }} 人</small>
      </div>
      <el-skeleton v-if="!ready" :rows="5" class="pad" animated />
      <el-form v-else label-position="top" class="rule-body" :disabled="busy">
        <el-form-item label="收到新好友申请时">
          <el-select v-model="rule.friend_mode" aria-label="好友审批方式">
            <el-option v-for="opt in modes" :key="opt.value" v-bind="opt" />
          </el-select>
        </el-form-item>
        <el-form-item
          v-if="needsKeywords"
          :label="rule.friend_mode === 'exact' ? '完整验证语' : '验证关键词'"
          required
        >
          <el-input
            v-model="rule.friend_keywords"
            maxlength="500"
            placeholder="多项用逗号分隔，匹配任意一项"
          />
        </el-form-item>
        <template v-if="rule.friend_mode !== 'off'">
          <el-form-item label="排除词">
            <el-input
              v-model="rule.friend_exclude"
              maxlength="500"
              placeholder="含任意排除词时改为人工审核"
            />
          </el-form-item>
          <el-form-item label="每天自动通过上限">
            <el-input-number
              :min="0"
              :max="2000"
              :step="1"
              step-strictly
              v-model="rule.friend_daily"
              aria-label="自动通过上限"
            />
            <small class="muted cap">0 表示不设额外上限</small>
          </el-form-item>
          <div class="trial">
            <label>试算验证语</label>
            <div class="row">
              <el-input
                v-model="example"
                placeholder="输入一段申请验证语"
                maxlength="1000"
                @keyup.enter.prevent="test"
              />
              <el-button :icon="ScanText" @click="test">试算</el-button>
            </div>
            <p v-if="trial" :class="trial.matched ? 'good' : 'warn'" role="status">
              {{ trial.matched ? '自动通过' : '人工审核' }} · {{ trial.reason }}
            </p>
            <p v-else>仅检查文字和当日限额，不会处理真实申请。</p>
          </div>
        </template>
        <div class="rule-note">
          <ShieldCheck :size="16" />
          <p>
            新规则只对保存后收到的申请生效。拒绝联系或已退订的用户不会自动通过。好友关系与消息授权分开管理。
          </p>
        </div>
        <el-button type="primary" :icon="Check" :loading="busy" @click="save">保存好友规则</el-button>
      </el-form>
    </section>
    <section class="panel">
      <div class="panel-title">
        <h3>
          <UsersRound :size="19" />
          批量设置群规则
        </h3>
        <router-link to="/groups" class="text-link">
          管理群组
          <ArrowUpRight :size="14" />
        </router-link>
      </div>
      <el-form label-position="top" class="rule-body" :disabled="busy">
        <el-form-item label="设置项目">
          <el-segmented
            v-model="field"
            :options="[
              { label: '入群自动审批', value: 'approval' },
              { label: '群好友口令', value: 'friend_trigger' },
            ]"
          />
        </el-form-item>
        <el-form-item label="选择群聊" required>
          <el-select
            v-model="chosen"
            filterable
            remote
            multiple
            clearable
            collapse-tags
            collapse-tags-tooltip
            :multiple-limit="20"
            :remote-method="options"
            :loading="loading"
            placeholder="搜索群名或群号，最多 20 个"
            aria-label="选择群聊"
          >
            <el-option v-for="g in groups" :key="g.qq" :value="g.qq" :label="nameOf(g) + ' · ' + g.qq" />
          </el-select>
        </el-form-item>
        <div class="chosen" v-if="selected.length">
          <div class="between" v-for="g in selected" :key="g.qq">
            <span class="clamp">{{ nameOf(g) }}</span>
            <small class="clamp">{{ current(g) }}</small>
          </div>
        </div>
        <el-form-item label="批量操作">
          <el-radio-group v-model="enable">
            <el-radio :value="true">启用并更新</el-radio>
            <el-radio :value="false">关闭</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item
          v-if="enable"
          :label="field === 'approval' ? '入群验证关键词' : '群成员主动添加口令'"
          required
        >
          <el-input
            v-model="text"
            maxlength="500"
            :placeholder="
              field === 'approval'
                ? '包含任意关键词通过，用逗号分隔'
                : '例如 加我好友，多条完整口令用逗号分隔'
            "
          />
        </el-form-item>
        <div class="rule-note">
          <ShieldCheck :size="16" />
          <p v-if="field === 'approval'">
            仅在已授权的群中生效。账号须为群主或管理员，邀请本人入群仍需人工确认。
          </p>
          <p v-else>
            仅在已授权且已开启群内自动化的群中生效。成员发送完整口令后自动加入“待添加好友”，仍需本人在 QQ
            提交申请。
          </p>
        </div>
        <el-button
          type="primary"
          :icon="Check"
          :disabled="!chosen.length"
          :loading="busy"
          @click="apply"
        >
          应用到所选群（{{ chosen.length }}）
        </el-button>
      </el-form>
    </section>
    <BatchProgress ref="multiple" />
  </div>
</template>
<style scoped>
.rule-layout {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
  align-items: start;
}
h3,
.rule-note {
  display: flex;
  align-items: center;
  gap: 9px;
}
h3 svg,
.rule-note svg {
  color: var(--primary);
  flex: none;
}
.rule-body {
  padding: 5px 24px 24px;
}
.rule-note {
  align-items: flex-start;
  margin-bottom: 16px;
}
.rule-note p,
.trial p {
  font-size: 12px;
  line-height: 1.8;
}
.rule-note svg {
  margin-top: 2px;
}
.cap {
  margin-left: 10px;
}
.trial {
  background: var(--fog);
  border-radius: 12px;
  padding: 15px;
  margin-bottom: 20px;
}
.trial label {
  display: block;
  margin-bottom: 8px;
  font-weight: 600;
}
.trial p {
  margin-top: 9px;
}
.chosen {
  padding: 10px 14px;
  background: var(--fog);
  border-radius: 10px;
  font-size: 13px;
  max-height: 148px;
  overflow: auto;
  margin: -5px 0 14px;
}
.chosen .between {
  min-height: 31px;
}
.chosen small {
  color: var(--muted);
  max-width: 58%;
}
@media (max-width: 960px) {
  .rule-layout {
    grid-template-columns: 1fr;
  }
  .rule-body {
    padding: 5px 16px 18px;
  }
}
@media (max-width: 460px) {
  .panel-title {
    flex-wrap: wrap;
  }
  h3 {
    font-size: 15px;
  }
  .cap {
    margin: 4px 0 0 0;
    display: block;
    width: 100%;
  }
  .el-button--primary {
    width: 100%;
  }
}
</style>
