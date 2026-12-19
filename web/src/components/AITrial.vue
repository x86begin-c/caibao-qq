<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import {
  ScanSearch,
  MessagesSquare,
  Send,
  FlaskConical,
  Trash2,
  BookOpenText,
  Headset,
  ShieldCheck,
  Copy,
  TriangleAlert,
} from 'lucide-vue-next'
import { api, base, copy, ops, state, type Row } from '../state'
type Turn = { role: 'user' | 'assistant'; content: string }
type Inspection = {
  sensitive: string[]
  enabled: boolean
  configured: boolean
  operations: string[]
  documents: { title: string; excerpt: string }[]
}
const props = defineProps<{ config: Row; dirty: boolean }>()
const aid = state.aid
const url = base(aid) + '/ai/'
const local = ref(true),
  q = ref(''),
  history = ref<Turn[]>([])
const inspection = ref<Inspection>(),
  pending = ref(false)
const timeline = ref<HTMLElement>()
const ready = computed(() => props.config.model && props.config.base_url)
const limit = computed(() => Math.min(props.config.context ?? 8, history.value.length))
const question = computed(() => q.value.trim())
const allowed = computed(
  () => !props.dirty && !!question.value && !pending.value && (local.value || ready.value),
)
watch(q, () => (inspection.value = undefined))
async function run() {
  if (!allowed.value || state.aid !== aid) return
  const text = question.value
  pending.value = true
  try {
    if (local.value) {
      inspection.value = await api<Inspection>(url + 'inspect', 'POST', { q: text })
    } else {
      const previous = limit.value ? history.value.slice(-limit.value) : []
      const response = await api(url + 'test', 'POST', { q: text, history: previous })
      if (state.aid !== aid) return
      history.value = [
        ...history.value.slice(-30),
        { role: 'user', content: text },
        { role: 'assistant', content: response.text },
      ]
      q.value = ''
      await nextTick()
      if (timeline.value) timeline.value.scrollTop = timeline.value.scrollHeight
    }
  } finally {
    pending.value = false
  }
}
function shortcut(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.isComposing && (e.ctrlKey || e.metaKey)) {
    e.preventDefault()
    run()
  }
}
</script>
<template>
  <section class="panel trials">
    <div class="panel-title">
      <h3>
        <FlaskConical :size="18" />
        客服试答
      </h3>
      <button
        v-if="history.length && !local"
        :disabled="pending"
        class="text-link reset"
        @click="history = []"
      >
        <Trash2 :size="14" />
        清空对话
      </button>
    </div>
    <div class="pad stack">
      <div class="test-modes" role="group" aria-label="客服试答模式">
        <button :aria-pressed="local" :disabled="pending" @click="local = true">
          <ScanSearch :size="16" />
          本地预检
        </button>
        <button :aria-pressed="!local" :disabled="pending" @click="local = false">
          <MessagesSquare :size="16" />
          多轮试答
        </button>
      </div>
      <p v-if="dirty" class="notice">
        <TriangleAlert :size="15" />
        有未保存的修改。保存或还原配置后再测试。
      </p>
      <p v-else-if="local" class="hint">
        按已保存规则检查敏感词、知识库和网站查询条件。不会调用模型、访问网站或发送 QQ 消息。
      </p>
      <p v-else-if="!ready" class="hint">
        填入模型名称和接口地址，保存后即可试答。可以保持自动回复关闭。
      </p>
      <p v-else class="hint">
        将调用已保存的模型及匹配的网站接口，可能产生费用。试答不发送到 QQ，切换账号或离开本页后清空。
      </p>
      <div
        v-if="!local && history.length"
        class="trial-chat"
        ref="timeline"
        role="log"
        aria-label="试答记录"
      >
        <div v-for="(turn, i) in history" :key="i" :class="turn.role">
          <small>
            {{ turn.role === 'user' ? '测试问题' : config.model }}
            <button v-if="turn.role === 'assistant'" aria-label="复制试答" @click="copy(turn.content)">
              <Copy :size="13" />
            </button>
          </small>
          <span>{{ turn.content }}</span>
        </div>
      </div>
      <el-input
        v-model="q"
        type="textarea"
        :rows="3"
        :disabled="pending"
        :placeholder="local ? '输入需要检查的咨询内容' : '输入测试问题'"
        :maxlength="4000"
        show-word-limit
        @keydown="shortcut"
      />
      <div class="between trial-actions">
        <small>{{ local ? '仅使用本地数据' : '引用 ' + limit + ' 条试答上下文' }}</small>
        <el-button
          :disabled="!allowed"
          @click="run"
          type="primary"
          :loading="pending"
          :icon="local ? ScanSearch : Send"
        >
          {{ local ? '检查规则' : '测试回复' }}
        </el-button>
      </div>
      <div v-if="local && inspection && !dirty" class="inspection" aria-live="polite">
        <template v-if="inspection.sensitive.length">
          <b class="notice">
            <Headset :size="16" />
            命中转人工规则
          </b>
          <p>敏感词为「{{ inspection.sensitive.join('」「') }}」。本次检查不会创建人工待办。</p>
        </template>
        <template v-else>
          <b class="safe">
            <ShieldCheck :size="16" />
            未命中敏感词
          </b>
          <p v-if="!inspection.configured">尚未配置模型，仍可检查知识库匹配结果。</p>
          <p v-else-if="!inspection.enabled">自动回复已关闭，可切到多轮试答单独验证。</p>
          <p v-else>实际回复还需匹配触发范围、联系授权和发送限额。</p>
          <b class="knowledge">
            <BookOpenText :size="15" />
            命中 {{ inspection.documents.length }} 条知识
          </b>
          <details v-for="(doc, i) in inspection.documents" :key="i">
            <summary>{{ doc.title }}</summary>
            <p>{{ doc.excerpt }}</p>
          </details>
          <p>
            网站查询 ·
            {{
              inspection.operations.length
                ? inspection.operations.map((op) => ops[op]).join('、')
                : '无匹配接口'
            }}
          </p>
        </template>
      </div>
    </div>
  </section>
</template>
<style scoped>
.trials .panel-title {
  background: linear-gradient(150deg, var(--pale), transparent);
}
.trials h3 svg,
.safe {
  color: var(--primary);
}
.trials .pad {
  gap: 13px;
}
.test-modes {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  background: var(--fog);
  border-radius: 11px;
  padding: 4px;
}
.test-modes button,
.inspection b,
.notice {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
.test-modes button {
  min-height: 34px;
  border-radius: 8px;
  justify-content: center;
  color: var(--muted);
}
.test-modes button[aria-pressed='true'] {
  box-shadow: 0 2px 5px #0f1c4017;
  background: var(--card);
  color: var(--primary);
  font-weight: 600;
}
.reset,
.trial-actions small,
.trial-chat small,
.inspection p {
  font-size: 12px;
  color: var(--muted);
}
.trial-actions .el-button {
  height: 36px;
}
.notice {
  color: var(--amber);
  font-size: 12px;
}
.notice svg {
  flex: none;
}
.inspection {
  border-radius: 12px;
  padding: 13px 15px;
  background: var(--fog);
  line-height: 1.7;
  overflow-wrap: anywhere;
}
.inspection p {
  margin-top: 5px;
}
.inspection b.knowledge {
  margin-top: 13px;
  color: var(--ink);
}
details {
  font-size: 13px;
  padding-block: 6px;
  border-bottom: 1px solid var(--stroke);
}
summary {
  cursor: pointer;
  color: var(--body);
}
.trial-chat {
  display: grid;
  gap: 14px;
  max-height: 310px;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 13px;
  border-radius: 12px;
  background: var(--fog);
}
.trial-chat > div {
  display: grid;
  justify-items: start;
  gap: 4px;
  overflow-wrap: anywhere;
  min-width: 0;
}
.trial-chat small {
  display: flex;
  align-items: center;
  gap: 9px;
}
.trial-chat small button {
  display: flex;
  padding: 4px;
}
.trial-chat span {
  background: var(--card);
  max-width: 95%;
  padding: 8px 12px;
  border-radius: 3px 12px 12px;
  white-space: pre-wrap;
  font-size: 13px;
  line-height: 1.7;
}
.trial-chat .user {
  justify-items: end;
}
.trial-chat .user span {
  border-radius: 12px 3px 12px 12px;
  background: var(--soft);
  color: var(--ink);
}
@media (max-width: 720px) {
  .test-modes button {
    height: 40px;
  }
}
</style>
