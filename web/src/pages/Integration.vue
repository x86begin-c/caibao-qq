<script setup lang="ts">
import { ref, computed } from 'vue'
import AITrial from '../components/AITrial.vue'
import { useRoute } from 'vue-router'
import {
  Check,
  Copy,
  KeyRound,
  FlaskConical,
  ShieldCheck,
  Trash2,
  Bot,
  PlugZap,
  MessagesSquare,
  BrainCircuit,
  ChevronDown,
  ExternalLink,
} from 'lucide-vue-next'
import {
  api,
  ops,
  ok,
  base,
  clone,
  state,
  selected,
  loadAccounts,
  confirm,
  randomKey,
  copy,
  warn,
  type Row,
} from '../state'
const ai = useRoute().path === '/ai'
const providers: Row = {
  OpenAI: 'https://api.openai.com/v1',
  Gemini: 'https://generativelanguage.googleapis.com/v1beta/openai',
  DeepSeek: 'https://api.deepseek.com',
  Grok: 'https://api.grok.com/v1',
  Claude: 'https://api.anthropic.com/v1',
  自定义: '',
}
const strategies: Row = {
  private: '仅私聊',
  mention: '私聊和群内 @ 本账号',
  all: '私聊和已授权群消息',
  workflow: '仅由工作流触发',
}
const form = ref<Row>({}),
  saving = ref(false),
  testing = ref(false),
  q = ref(''),
  result = ref(''),
  op = ref('product')
const trialElement = ref<HTMLElement>()
const baseline = ref('')
const dirty = computed(() => JSON.stringify(form.value) !== baseline.value)
const path = ai ? 'ai' : 'site'
const current = computed(() => selected.value?.[path] || {})
const hook = location.origin + '/api/hooks/' + state.aid
function reset() {
  const { has_api_key, has_secret, ...values } = clone(current.value)
  form.value = ai
    ? {
        provider: 'OpenAI',
        base_url: providers.OpenAI,
        model: '',
        api_key: '',
        enabled: false,
        context: 8,
        strategy: 'private',
        sensitive: '人工客服,投诉,退款,隐私,转人工',
        prompt: '你是客服助手。请用简体中文简洁回答，资料不足时说明需要人工确认。',
        ...values,
      }
    : { api_key: '', secret: '', urls: {}, ...values }
  baseline.value = JSON.stringify(form.value)
}
reset()
function change(p: string) {
  form.value.base_url = providers[p]
  form.value.model = ''
  form.value.api_key = ''
}
async function save() {
  saving.value = true
  try {
    await api(base() + '/' + path, 'PUT', form.value)
    await loadAccounts()
    reset()
    ok('已保存账号配置')
  } finally {
    saving.value = false
  }
}
async function clear(field: string) {
  if (!(await confirm('将移除已保存的密钥并重新加载配置。未保存的修改会丢失。'))) return
  await api(base() + '/secrets/' + field, 'DELETE')
  await loadAccounts()
  reset()
  ok('已移除')
}
async function test() {
  if (!q.value.trim()) return warn('请输入测试内容')
  if (
    ['custom', 'consult'].includes(op.value) &&
    !(await confirm('这会向已配置的网站接口提交真实 POST 请求，可能在网站创建记录。'))
  )
    return
  testing.value = true
  result.value = ''
  try {
    result.value = (await api(base() + '/website/' + op.value, 'POST', { q: q.value })).text
  } finally {
    testing.value = false
  }
}
</script>
<template>
  <Heading
    :note="
      ai
        ? '按 QQ 账号定制客服人设、会话记忆和人工接管策略。'
        : '为 aizc.club 配置真实适配器地址，接收有签名的业务事件。'
    "
  >
    <span v-if="dirty" class="unsaved">未保存</span>
    <el-button @click="reset">还原已保存配置</el-button>
    <el-button type="primary" :icon="Check" @click="save" :loading="saving">保存配置</el-button>
  </Heading>
  <section class="panel ai-summary" v-if="ai" aria-label="AI 客服已保存配置">
    <div class="row ai-identity">
      <span class="ai-seal" aria-hidden="true"><Bot :size="27" /></span>
      <div class="flex">
        <strong class="clamp">{{ current.model || '未配置模型' }}</strong>
        <small>{{ current.provider || 'OpenAI' }} · QQ {{ selected?.qq }}</small>
      </div>
    </div>
    <div class="setting">
      <small>
        <MessagesSquare :size="14" />
        触发范围
      </small>
      <b>{{ strategies[current.strategy || 'private'] }}</b>
    </div>
    <div class="setting">
      <small>
        <BrainCircuit :size="15" />
        对话记忆
      </small>
      <b>{{ current.context ?? 8 }} 条消息</b>
    </div>
    <div class="status">
      <Badge
        :color="current.enabled ? 'good' : 'neutral'"
        :label="current.enabled ? '自动回复已开启' : '自动回复已关闭'"
      />
      <button class="text-link trial-jump" @click="trialElement?.scrollIntoView({ block: 'start' })">
        客服试答
        <ChevronDown :size="14" />
      </button>
    </div>
  </section>
  <div class="integrations">
    <div class="stack">
      <section class="panel configuration">
        <div class="panel-title">
          <h3>
            <component :is="ai ? Bot : PlugZap" :size="20" :class="ai ? 'violet' : 'blue'" />
            {{ ai ? '模型服务' : '网站适配器' }}
          </h3>
          <Badge v-if="!ai" :label="'QQ ' + selected?.qq" color="blue" />
          <Badge
            v-else
            :label="current.has_api_key ? '密钥已保存' : '未配置密钥'"
            :color="current.has_api_key ? 'good' : 'neutral'"
          />
        </div>
        <el-form class="pad" label-position="top">
          <template v-if="ai">
            <div class="form-grid">
              <el-form-item label="服务商">
                <el-select v-model="form.provider" @change="change">
                  <el-option v-for="(_, k) in providers" :key="k" :label="String(k)" :value="k" />
                </el-select>
              </el-form-item>
              <el-form-item label="模型名称">
                <el-input v-model.trim="form.model" placeholder="服务商提供的模型 ID" />
              </el-form-item>
            </div>
            <el-form-item label="API Base URL">
              <el-input v-model.trim="form.base_url" placeholder="兼容 OpenAI 的基础地址" />
              <p class="hint">
                系统将追加 /chat/completions，使用 Bearer 鉴权。请确认所选模型和网关支持此格式。
              </p>
            </el-form-item>
          </template>
          <template v-else>
            <div class="note" style="margin-bottom: 20px">
              未预设网站接口，留空即不调用。请填写完整 HTTPS 地址。查询接口使用 GET 参数
              q，咨询和自定义操作使用 POST JSON，统一返回 text 字段。
            </div>
            <el-form-item
              v-for="(v, k) in ops"
              :key="k"
              :label="v + ' · ' + (['consult', 'custom'].includes(String(k)) ? 'POST' : 'GET')"
            >
              <el-input
                v-model.trim="form.urls[k]"
                placeholder="填写由网站方提供的完整接口地址"
                clearable
              />
            </el-form-item>
          </template>
          <el-form-item label="API Key">
            <div class="row wide">
              <el-input
                v-model="form.api_key"
                autocomplete="new-password"
                type="password"
                show-password
                :placeholder="current.has_api_key ? '已加密保存，留空保留' : '输入访问密钥'"
              />
              <el-button
                v-if="current.has_api_key"
                :icon="Trash2"
                title="移除当前密钥"
                @click="clear(path)"
              />
            </div>
            <p class="hint">密钥只写不回显。更改目标地址时需重新填写已有密钥。</p>
          </el-form-item>
        </el-form>
      </section>
      <section class="panel" v-if="ai">
        <div class="panel-title">
          <h3>回复策略</h3>
          <div class="row">
            <span class="hint">AI 自动回复</span>
            <el-switch v-model="form.enabled" aria-label="AI 自动回复" />
          </div>
        </div>
        <el-form label-position="top" class="pad">
          <div class="form-grid">
            <el-form-item label="触发范围">
              <el-select v-model="form.strategy">
                <el-option v-for="(v, k) in strategies" :key="k" :value="k" :label="v" />
              </el-select>
            </el-form-item>
            <el-form-item label="上下文消息条数">
              <el-input-number :min="0" :max="32" v-model="form.context" />
            </el-form-item>
          </div>
          <el-form-item label="系统提示词">
            <el-input v-model="form.prompt" type="textarea" :rows="6" maxlength="4000" show-word-limit />
          </el-form-item>
          <el-form-item label="敏感问题关键词">
            <el-input v-model="form.sensitive" placeholder="多个关键词用逗号分隔" />
            <div class="hint">命中后转人工并暂停该会话的自动处理，直至人工待办关闭。</div>
          </el-form-item>
        </el-form>
      </section>
      <section class="panel" v-else>
        <div class="panel-title">
          <h3>网站 Webhook</h3>
          <Badge
            :color="current.has_secret ? 'good' : 'neutral'"
            :label="current.has_secret ? '已启用' : '未启用'"
          />
        </div>
        <el-form label-position="top" class="pad">
          <el-form-item label="接收地址">
            <div class="row wide">
              <el-input :model-value="hook" readonly />
              <el-button :icon="Copy" @click="copy(hook)">复制</el-button>
            </div>
            <p class="hint">
              上线时使用网站后端可达的 HTTPS 域名。个人云预览地址需要登录，不能直接接收站外回调。
            </p>
          </el-form-item>
          <el-form-item label="签名密钥">
            <div class="row wide">
              <el-input
                v-model="form.secret"
                type="password"
                autocomplete="new-password"
                show-password
                :placeholder="current.has_secret ? '留空保留原密钥' : '至少 24 位'"
              />
              <el-button :icon="KeyRound" @click="form.secret = randomKey()">生成</el-button>
              <el-button
                :icon="Copy"
                @click="copy(form.secret)"
                :disabled="!form.secret"
                title="复制签名密钥"
              />
              <el-button
                v-if="current.has_secret"
                :icon="Trash2"
                @click="clear('secret')"
                title="停用 Webhook"
              />
            </div>
            <p class="hint">
              保存前复制到网站后端。签名算法为 HMAC-SHA256，详见部署包中的网站适配文档。
            </p>
          </el-form-item>
          <div class="note">
            接收订单完成、售后工单、咨询、活动或自定义事件。使用
            <router-link to="/workflows">工作流</router-link>
            的“收到网站回调”触发器，按 event 字段分支。
          </div>
        </el-form>
      </section>
    </div>
    <div class="stack trial-side" ref="trialElement">
      <AITrial v-if="ai" :config="current" :key="JSON.stringify(current)" :dirty="dirty" />
      <section v-else class="panel configuration">
        <div class="panel-title">
          <h3>
            <FlaskConical :size="18" />
            接口测试
          </h3>
        </div>
        <div class="pad stack">
          <p class="hint">使用已保存的配置发出真实请求。请勿输入真实客户隐私。</p>
          <el-select v-model="op" aria-label="测试操作">
            <el-option v-for="(v, k) in ops" :key="k" :label="v" :value="k" />
          </el-select>
          <el-input v-model="q" type="textarea" :rows="4" placeholder="输入查询参数 q" />
          <el-button @click="test" :loading="testing" :icon="FlaskConical">发起测试</el-button>
          <div class="note break reply-preview" v-if="result">{{ result }}</div>
        </div>
      </section>
      <section class="panel pad stack">
        <h4 class="row">
          <ShieldCheck class="green" :size="18" />
          数据与授权
        </h4>
        <p class="hint" v-if="ai">
          问题、指定轮数的历史消息和命中的知识会提交给模型服务。请确认数据处理权限，避免在知识库中录入秘密。已配置商品查询时，价格和推荐类咨询会同时使用网站返回的资料。
        </p>
        <p class="hint" v-else>
          网站仅能通过已签名的回调触发配置好的工作流。回调本身不能授予联系权限。订单和售后信息请先在网站校验客户身份，避免将个人信息发到群内。
        </p>
        <router-link :to="ai ? '/knowledge' : '/workflows'" class="text-link">
          <ExternalLink :size="14" />
          {{ ai ? '维护知识库' : '编排网站通知' }}
        </router-link>
      </section>
    </div>
  </div>
</template>
<style scoped>
.unsaved {
  color: var(--amber);
  font-size: 12px;
  margin-right: 5px;
}
.ai-summary {
  margin-bottom: var(--grid-gap);
  padding: 21px 24px;
  display: grid;
  grid-template-columns: minmax(185px, 1.55fr) 1fr 0.78fr auto;
  align-items: center;
  gap: 22px;
  background: radial-gradient(ellipse at left top, var(--soft) 0%, transparent 60%), var(--card);
}
.ai-identity {
  gap: 14px;
  min-width: 0;
}
.ai-identity strong {
  font-size: 17px;
  letter-spacing: -0.015em;
}
.ai-summary small {
  font-size: 12px;
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 6px;
}
.ai-identity small {
  margin-top: 4px;
  overflow-wrap: anywhere;
}
.ai-seal {
  width: 46px;
  height: 46px;
  flex: none;
  border-radius: 15px;
  display: grid;
  place-items: center;
  color: white;
  background: linear-gradient(140deg, var(--accent), #8251e5);
  box-shadow:
    0 6px 12px -4px var(--accent-shadow),
    inset 1px 1px 2px #ffffff50;
}
.setting {
  border-left: 1px solid var(--stroke);
  display: grid;
  gap: 3px;
  padding-left: clamp(16px, 2vw, 42px);
}
.setting b {
  font-size: 14px;
  font-weight: 560;
}
.status {
  display: grid;
  gap: 10px;
  justify-items: end;
}
.trial-jump {
  display: none;
}
.trial-side {
  scroll-margin-top: calc(var(--bar) + 16px);
}
@media (max-width: 1120px) {
  .ai-summary {
    gap: 14px;
    padding: 16px;
    grid-template-columns: 1.15fr 1fr auto;
  }
  .setting:nth-child(3) {
    display: none;
  }
}
@media (max-width: 850px) {
  .ai-summary {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .setting {
    display: none;
  }
  .trial-jump {
    display: inline-flex;
    font-size: 12px;
  }
  .ai-identity strong {
    font-size: 15px;
  }
  .ai-identity {
    gap: 9px;
  }
  .ai-seal {
    width: 38px;
    height: 38px;
    border-radius: 11px;
  }
  .ai-seal svg {
    width: 22px;
  }
  .ai-identity small {
    font-size: 11px;
  }
  .unsaved {
    display: none;
  }
}
@media (max-width: 360px) {
  .ai-seal {
    display: none;
  }
}
.integrations {
  display: grid;
  grid-template-columns: minmax(0, 1.75fr) minmax(290px, 1fr);
  gap: 18px;
}
.el-form > .el-form-item:last-child {
  margin-bottom: 2px;
}
@media (max-width: 850px) {
  .integrations {
    grid-template-columns: 1fr;
  }
}

.configuration .panel-title {
  background: linear-gradient(160deg, var(--pale), transparent 78%);
}
.reply-preview {
  background: var(--pale);
  border-color: var(--soft);
  max-height: 50vh;
  overflow: auto;
}
@media (min-width: 1130px) {
  .integrations > .stack:nth-child(2) {
    position: sticky;
    top: calc(var(--bar) + 22px);
    align-self: start;
    max-height: calc(100dvh - var(--bar) - 36px);
    overflow-y: auto;
    scrollbar-width: thin;
  }
  .integrations > .stack:nth-child(2) .panel {
    flex-shrink: 0;
  }
}
</style>
