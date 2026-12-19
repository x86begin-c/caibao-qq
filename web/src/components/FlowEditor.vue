<script setup lang="ts">
import { ref, computed, nextTick } from 'vue'
import {
  VueFlow,
  Handle,
  Position,
  MarkerType,
  useVueFlow,
  type Connection,
  type Edge,
} from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/controls/dist/style.css'
import {
  ArrowLeft,
  Undo2,
  Redo2,
  Network,
  ListChecks,
  Zap,
  Split,
  MessageSquareText,
  Image,
  Tag,
  Bot,
  Package,
  Globe,
  CalendarClock,
  Bell,
  ShieldCheck,
  Trash2,
  Check,
  Expand,
  Plus,
  Settings2,
  MousePointer2,
} from 'lucide-vue-next'
import { useFlowHistory, arrangeGraph } from '../flowHistory'
import { api, ok, triggers, ops, warn, clone, randomKey, type Row, type Target } from '../state'
import Timing from './Timing.vue'
import Targets from './Targets.vue'
import ImageInput from './ImageInput.vue'
const props = defineProps<{ initial: Row; saving: boolean }>()
const emit = defineEmits<{ close: []; save: [data: Row] }>()
const defs: Record<string, { label: string; icon: any; style: string; hint: string }> = {
  start: { label: '触发器', icon: Zap, style: 'good', hint: '指定流程的启动条件' },
  condition: { label: '条件分支', icon: Split, style: 'warn', hint: '根据匹配结果选择路径' },
  reply: { label: '回复消息', icon: MessageSquareText, style: 'blue', hint: '发送文本、商品或链接' },
  image: { label: '发送图片', icon: Image, style: 'blue', hint: '发送图片与可选文字' },
  tag: { label: '添加标签', icon: Tag, style: 'violet', hint: '将标签添加到客户资料' },
  ai: { label: 'AI 回复', icon: Bot, style: 'violet', hint: '调用已启用的模型并发送回复' },
  product: { label: '查询商品', icon: Package, style: 'good', hint: '查询结果保存在 result 变量中' },
  api: { label: '网站接口', icon: Globe, style: 'good', hint: '只调用管理员已配置的接口' },
  follow: { label: '创建跟进', icon: CalendarClock, style: 'blue', hint: '在待办中心添加客户跟进' },
  notify: { label: '通知管理员', icon: Bell, style: 'warn', hint: '创建可实时查看的后台通知' },
  review: { label: '人工审批', icon: ShieldCheck, style: 'warn', hint: '暂停执行，等待待办中心审核' },
}
const fields: Row = {
  text: '输入文本',
  qq: '客户 QQ',
  group: '群号',
  event: '事件类型',
  result: '上一步结果',
}
const labels: Row = {
  reply: '发送正文',
  ai: '提问内容（留空使用输入文本）',
  image: '图片说明（可选）',
  product: '商品检索词',
  api: '请求参数 q',
  tag: '标签名称',
  notify: '通知内容',
  review: '审核说明',
  follow: '跟进内容',
  condition: '比较值',
}
const placeholders: Row = {
  product: '默认为输入文本',
  api: '默认为输入文本',
  ai: '默认为输入文本',
  review: '默认为工作流名称',
  condition: '输入需要匹配的内容',
}
const data = ref(clone(props.initial))
const targets = ref<Target[]>(data.value.payload.target ? [data.value.payload.target] : [])
const active = ref(''),
  panel = ref(true)
type EditorNode = { id: string; type: string; position: { x: number; y: number }; data: Row }
const makeNode = (n: Row): EditorNode => ({
  id: n.id,
  type: 'action',
  position: { x: n.x, y: n.y },
  data: {
    type: n.type,
    value: n.value || '',
    image: n.image || '',
    field: n.field || 'text',
    op: n.op || 'contains',
    api: n.api || 'product',
    delay: n.delay ?? 24,
  },
})
const makeEdge = (e: Row): Edge => ({
  id: e.source + '-' + e.port,
  source: e.source,
  target: e.target,
  sourceHandle: e.port,
  type: 'smoothstep',
  markerEnd: MarkerType.ArrowClosed,
  style: { stroke: e.port === 'no' ? 'var(--amber)' : 'var(--primary)', strokeWidth: 2 },
})
const nodes = ref<EditorNode[]>(data.value.payload.nodes.map(makeNode))
const edges = ref<
  Pick<Edge, 'id' | 'source' | 'target' | 'sourceHandle' | 'type' | 'markerEnd' | 'style'>[]
>(data.value.payload.edges.map(makeEdge))
const current = computed(() => nodes.value.find((n) => n.id === active.value))
const start = computed(() => nodes.value.find((n) => n.data.type === 'start'))
active.value = start.value?.id || ''
const { fitView } = useVueFlow()
function fit() {
  nextTick(() =>
    requestAnimationFrame(() =>
      requestAnimationFrame(() => fitView({ padding: 0.12, maxZoom: 1.08, duration: 0 })),
    ),
  )
}
function select(id: string) {
  active.value = id
  panel.value = true
}
function add(type: string) {
  if (nodes.value.length >= 40) return warn('单个工作流最多 40 个节点')
  const prev = current.value || nodes.value.at(-1)!
  const id = 'n' + randomKey().slice(0, 8)
  const port = prev.data.type === 'condition' ? ['yes', 'no'].find((k) => !target(prev.id, k)) : 'next'
  const auto = !!port && !target(prev.id, port)
  let x = prev.position.x + (auto ? 270 : 0),
    y = prev.position.y + (auto ? (port === 'no' ? 120 : port === 'yes' ? -120 : 0) : 140)
  while (nodes.value.some((n) => Math.abs(n.position.x - x) < 200 && Math.abs(n.position.y - y) < 85))
    y += 130
  nodes.value.push(makeNode({ id, x, y, type }))
  if (auto) link(prev.id, id, port!)
  select(id)
  fit()
}
function target(id: string, port: string) {
  return edges.value.find((e) => e.source === id && e.sourceHandle === port)?.target
}
function link(source: string, target: string | undefined, port: string) {
  if (source === target || target === start.value?.id) return warn('请连接到其他动作节点')
  edges.value = edges.value.filter((e) => !(e.source === source && e.sourceHandle === port))
  if (target) edges.value.push(makeEdge({ source, target, port }))
}
function connect(c: Connection) {
  link(c.source, c.target, c.sourceHandle || 'next')
}
function remove() {
  if (!current.value || current.value.data.type === 'start') return
  nodes.value = nodes.value.filter((n) => n.id !== active.value)
  edges.value = edges.value.filter((e) => e.source !== active.value && e.target !== active.value)
  select(start.value!.id)
}
function snapshot() {
  return {
    name: data.value.name,
    trigger: data.value.trigger,
    schedule: { ...data.value.schedule },
    targets: targets.value.map((t) => ({ ...t })),
    active: active.value,
    keyword: data.value.payload.keyword || '',
    nodes: nodes.value.map((n) => ({
      id: n.id,
      x: Math.round(n.position.x),
      y: Math.round(n.position.y),
      ...n.data,
    })),
    edges: edges.value.map((e) => ({
      source: e.source,
      target: e.target,
      port: e.sourceHandle || 'next',
    })),
  }
}

const { undo, redo, travel, drag } = useFlowHistory(
  snapshot,
  (s) => {
    data.value.name = s.name
    data.value.trigger = s.trigger
    data.value.schedule = { ...s.schedule }
    data.value.payload.keyword = s.keyword
    targets.value = s.targets.map((t) => ({ ...t }))
    nodes.value = s.nodes.map(makeNode)
    edges.value = s.edges.map(makeEdge)
    active.value = s.active
    fit()
  },
  () => props.saving,
)

function job() {
  const { nodes, edges, keyword } = snapshot()
  const target = ['schedule', 'webhook'].includes(data.value.trigger) ? targets.value[0] || null : null
  return { ...data.value, payload: { nodes, edges, keyword, target } }
}
const checking = ref(false)
async function check() {
  if (checking.value || props.saving) return
  if (!data.value.name?.trim()) return warn('请先输入工作流名称')
  checking.value = true
  const graph = job()
  try {
    await api('/flows/validate', 'POST', graph)
    if (JSON.stringify(job()) === JSON.stringify(graph)) ok('流程结构检查通过，未保存或执行')
  } finally {
    checking.value = false
  }
}
function save() {
  if (!data.value.name?.trim()) return warn('请输入工作流名称')
  emit('save', job())
}
function arrange() {
  arrangeGraph(nodes.value, edges.value)
  fit()
}
function append(field: string) {
  current.value!.data.value += '{{' + field + '}}'
}
</script>
<template>
  <teleport to="body">
    <div class="flow-editor" role="dialog" aria-modal="true" aria-label="工作流编辑器">
      <div class="flow-bar">
        <button class="icon-btn" aria-label="退出编辑" @click="emit('close')"><ArrowLeft /></button>
        <el-input
          v-model="data.name"
          aria-label="工作流名称"
          class="title-input"
          placeholder="工作流名称"
          maxlength="100"
        />
        <div class="flex"></div>
        <button class="icon-btn" title="适应画布" @click="fit"><Expand /></button>
        <button class="icon-btn" title="节点设置" :aria-expanded="panel" @click="panel = !panel">
          <Settings2 />
        </button>
        <el-button type="primary" :icon="Check" @click="save" :loading="saving">保存工作流</el-button>
      </div>
      <div class="flow-main">
        <div class="palette">
          <h4 class="between">
            节点库
            <small>{{ nodes.length }} / 40</small>
          </h4>
          <button
            v-for="kind in Object.keys(defs).slice(1)"
            :key="kind"
            :title="defs[kind].hint"
            @click="add(kind)"
          >
            <i class="tile" :class="defs[kind].style"><component :is="defs[kind].icon" :size="17" /></i>
            <span>{{ defs[kind].label }}</span>
            <Plus :size="14" />
          </button>
        </div>
        <div class="canvas">
          <VueFlow
            v-model:nodes="nodes"
            v-model:edges="edges"
            fit-view-on-init
            @nodes-initialized="fit"
            :min-zoom="0.1"
            :max-zoom="1.5"
            :delete-key-code="null"
            :default-viewport="{ zoom: 1 }"
            @connect="connect"
            @node-drag-start="drag(true)"
            @node-drag-stop="drag(false)"
            @node-click="({ node }) => select(node.id)"
            @pane-click="panel = false"
          >
            <Background pattern-color="var(--faint)" :gap="22" :size="1.15" />
            <Controls position="bottom-left" :show-interactive="false" />
            <template #node-action="{ id, data: n }">
              <div class="flow-node" :class="{ chosen: id === active }">
                <Handle v-if="n.type !== 'start'" type="target" :position="Position.Left" />
                <div class="row">
                  <span class="tile" :class="defs[n.type].style">
                    <component :is="defs[n.type].icon" :size="19" />
                  </span>
                  <div class="flex">
                    <b>{{ defs[n.type].label }}</b>
                    <p class="clamp">
                      {{ n.type === 'start' ? triggers[data.trigger] : n.value || defs[n.type].hint }}
                    </p>
                  </div>
                </div>
                <template v-if="n.type === 'condition'">
                  <span class="mark yes">是</span>
                  <span class="mark no">否</span>
                  <Handle type="source" id="yes" :position="Position.Right" :style="{ top: '26%' }" />
                  <Handle
                    type="source"
                    id="no"
                    :position="Position.Right"
                    :style="{ top: '74%', background: 'var(--amber)' }"
                  />
                </template>
                <Handle v-else type="source" id="next" :position="Position.Right" />
              </div>
            </template>
          </VueFlow>
          <div class="flow-tools" role="group" aria-label="画布操作">
            <button
              aria-label="撤销"
              title="撤销 (Ctrl / ⌘ Z)"
              :disabled="!undo.length || saving"
              @click="travel()"
            >
              <Undo2 />
            </button>
            <button
              aria-label="重做"
              title="重做 (Ctrl / ⌘ Shift Z)"
              :disabled="!redo.length || saving"
              @click="travel(true)"
            >
              <Redo2 />
            </button>
            <i />
            <button
              aria-label="自动排列"
              title="自动排列"
              :disabled="nodes.length < 2 || saving"
              @click="arrange"
            >
              <Network />
              <span>自动排列</span>
            </button>
            <button
              aria-label="检查结构"
              title="检查流程结构，不执行工作流"
              :disabled="saving || checking"
              @click="check"
            >
              <ListChecks />
              <span>检查结构</span>
            </button>
          </div>
          <div class="flow-tip">
            <MousePointer2 :size="14" />
            点击左侧添加，拖动端点连线
          </div>
        </div>
        <div v-if="current && panel" class="inspector">
          <div class="between">
            <h3 class="row">
              <span class="tile" :class="defs[current.data.type].style">
                <component :is="defs[current.data.type].icon" :size="19" />
              </span>
              {{ defs[current.data.type].label }}
            </h3>
            <el-button
              v-if="current.data.type !== 'start'"
              link
              type="danger"
              :icon="Trash2"
              @click="remove"
            >
              移除
            </el-button>
            <el-button v-else link @click="panel = false">收起</el-button>
          </div>
          <p class="hint">{{ defs[current.data.type].hint }}</p>
          <el-form label-position="top" :key="current.id">
            <template v-if="current.data.type === 'start'">
              <el-form-item label="触发条件">
                <el-select v-model="data.trigger">
                  <el-option v-for="(v, k) in triggers" :key="k" :label="v" :value="k" />
                </el-select>
              </el-form-item>
              <el-form-item v-if="data.trigger === 'keyword'" label="包含任意关键词">
                <el-input v-model="data.payload.keyword" placeholder="用逗号分隔" />
              </el-form-item>
              <Timing v-if="data.trigger === 'schedule'" v-model="data.schedule" />
              <el-form-item
                v-if="['schedule', 'webhook'].includes(data.trigger)"
                label="固定接收对象（可选）"
              >
                <Targets v-model="targets" single auto optional />
                <p class="hint">定时发送需指定。网站事件若带有会话，固定对象须与会话一致。</p>
              </el-form-item>
              <p class="hint" v-else>QQ 事件只回复触发会话，发消息前会再次核验名单及联系授权。</p>
            </template>
            <template v-else>
              <template v-if="current.data.type === 'condition'">
                <el-form-item label="判断字段">
                  <el-select v-model="current.data.field">
                    <el-option v-for="(v, k) in fields" :key="k" :value="k" :label="v" />
                  </el-select>
                </el-form-item>
                <el-form-item label="匹配方式">
                  <el-select v-model="current.data.op">
                    <el-option value="contains" label="包含" />
                    <el-option value="equals" label="完全相等" />
                    <el-option value="starts" label="开头为" />
                  </el-select>
                </el-form-item>
              </template>
              <el-form-item label="已配置操作" v-if="current.data.type === 'api'">
                <el-select v-model="current.data.api">
                  <el-option v-for="(v, k) in ops" :key="k" :value="k" :label="v" />
                </el-select>
              </el-form-item>
              <el-form-item :label="labels[current.data.type]">
                <el-input
                  v-model="current.data.value"
                  type="textarea"
                  :rows="4"
                  :placeholder="placeholders[current.data.type] || '请输入内容'"
                  maxlength="4000"
                />
                <div class="inline variables">
                  <button
                    class="text-link"
                    v-for="(v, k) in fields"
                    :key="k"
                    type="button"
                    @click="append(String(k))"
                  >
                    + {{ v }}
                  </button>
                </div>
              </el-form-item>
              <el-form-item v-if="current.data.type === 'image'">
                <ImageInput v-model="current.data.image" />
              </el-form-item>
              <el-form-item v-if="current.data.type === 'follow'" label="多少小时后跟进">
                <el-input-number v-model="current.data.delay" :min="0" :max="8760" />
              </el-form-item>
            </template>
            <div class="delimiter"></div>
            <el-form-item
              v-for="port in current.data.type === 'condition' ? ['yes', 'no'] : ['next']"
              :key="port"
              :label="port === 'next' ? '下一节点' : port === 'yes' ? '满足时' : '不满足时'"
            >
              <el-select
                :model-value="target(current.id, port)"
                placeholder="选择下一节点"
                clearable
                @change="(v: string) => link(current!.id, v, port)"
              >
                <el-option
                  v-for="n in nodes.filter((n) => n.id !== active && n.data.type !== 'start')"
                  :key="n.id"
                  :value="n.id"
                  :label="defs[n.data.type].label + ' · ' + (n.data.value || n.id).slice(0, 18)"
                />
              </el-select>
            </el-form-item>
            <div class="note">
              节点按出口顺序执行。添加节点会自动连接空闲出口。条件节点需要两条路径，不可形成循环。
            </div>
          </el-form>
        </div>
      </div>
    </div>
  </teleport>
</template>
<style scoped>
.flow-editor {
  padding: var(--safe-t) var(--safe-r) var(--safe-b) var(--safe-l);
  position: fixed;
  inset: 0;
  z-index: 1000;
  background: var(--paper);
  display: flex;
  flex-direction: column;
}
.flow-bar {
  background: var(--card);
  border-bottom: 1px solid var(--line);
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 14px 20px;
}
.title-input {
  width: 290px;
  max-width: 40vw;
}
.flow-main {
  display: flex;
  flex: 1;
  position: relative;
  min-height: 0;
}
.palette,
.inspector {
  padding: 20px;
  background: var(--card);
  overflow: auto;
}
.palette {
  width: 202px;
  border-right: 1px solid var(--line);
  padding: 20px 14px;
}
.palette h4 {
  padding-left: 11px;
  margin-bottom: 16px;
}
.palette button {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px;
  width: 100%;
  font-size: 13px;
  border-radius: 11px;
}
.palette button > svg:last-child {
  margin-left: auto;
  color: var(--faint);
}
.palette button:hover {
  background: var(--soft);
}
.canvas {
  flex: 1;
  min-width: 0;
  position: relative;
}
.flow-tip {
  position: absolute;
  top: 15px;
  left: 16px;
  border-radius: 8px;
  background: var(--card);
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  padding: 8px 12px;
  pointer-events: none;
}
.flow-node {
  position: relative;
  border-radius: 15px;
  background: var(--card);
  border: 1px solid var(--line);
  padding: 15px 19px;
  width: 214px;
  box-shadow: var(--raised);
}
.flow-node.chosen {
  border-color: var(--primary);
  box-shadow: 0 0 0 3px var(--focus);
}
.flow-node b {
  font-size: 14px;
}
.flow-node p {
  font-size: 11px;
  margin-top: 3px;
}
.flow-node .mark {
  position: absolute;
  right: 8px;
  font-size: 10px;
}
.yes {
  top: 13%;
  color: var(--primary);
}
.no {
  bottom: 13%;
  color: var(--amber);
}
:deep(.vue-flow__handle) {
  background: var(--accent);
  border: 2px solid var(--card);
  width: 12px;
  height: 12px;
}
.inspector {
  width: 350px;
  border-left: 1px solid var(--line);
}
.inspector > .hint {
  margin: 7px 0 21px;
}
.variables {
  gap: 3px 9px;
  margin-top: 9px;
}
.variables button {
  font-size: 11px;
}
@media (max-width: 1000px) {
  .palette {
    width: 75px;
    padding: 8px 3px;
  }
  .palette h4,
  .palette button > svg:last-child {
    display: none;
  }
  .palette button {
    flex-direction: column;
    gap: 4px;
    font-size: 11px;
    padding: 9px 0;
  }
  .inspector {
    width: 306px;
  }
}
@media (max-width: 720px) {
  .flow-bar {
    gap: 4px;
    padding: 10px;
  }
  .flow-bar > .icon-btn {
    width: 26px;
  }
  .inspector {
    position: absolute;
    bottom: 0;
    right: 0;
    width: calc(100% - 75px);
    height: 49%;
    border-top: 1px solid var(--line);
    padding: 14px;
    z-index: 4;
  }
  .canvas:has(+ .inspector) {
    height: 51%;
  }
  .flow-tip {
    font-size: 11px;
    left: 6px;
    top: 6px;
  }
  .flow-bar .el-button {
    padding: 7px;
  }
  .flow-main {
    align-items: stretch;
  }
}

.palette h4 small {
  font-weight: 500;
  color: var(--muted);
  padding-right: 6px;
}
.palette .tile,
.inspector h3 .tile {
  width: 32px;
  height: 32px;
  border-radius: 10px;
}
.palette button {
  font-weight: 500;
  color: var(--body);
  transition: background-color 0.16s;
}
.flow-tip {
  background: var(--glass);
  border: 1px solid var(--line);
  box-shadow: var(--shadow);
}
.flow-node.chosen {
  background: linear-gradient(135deg, var(--card) 40%, var(--pale));
}
.flow-node.chosen .tile {
  box-shadow: 0 2px 7px var(--focus);
}
:deep(.vue-flow__controls) {
  overflow: hidden;
  border-radius: 11px;
  box-shadow: var(--raised);
  border: 1px solid var(--line);
}
:deep(.vue-flow__controls-button) {
  background: var(--card);
  border-color: var(--line);
  color: var(--body);
  width: 33px;
  height: 33px;
}
:deep(.vue-flow__controls-button svg) {
  fill: currentColor;
}
:deep(.vue-flow__controls-button:hover) {
  background: var(--soft);
  color: var(--primary);
}
:deep(.vue-flow__edge .vue-flow__edge-path) {
  transition: stroke-width 0.16s;
}
:deep(.vue-flow__edge:hover .vue-flow__edge-path) {
  stroke-width: 3.2;
}
@media (max-width: 720px) {
  .title-input {
    flex: 1;
    min-width: 0;
  }
  .flow-bar > .icon-btn {
    width: 31px;
  }
  .flow-bar .el-button {
    font-size: 12px;
  }
  .palette .tile {
    width: 29px;
    height: 29px;
  }
  .flow-tip {
    max-width: calc(100% - 14px);
    font-size: 11px;
  }
  .flow-tip svg {
    flex: none;
  }
  .flow-main .inspector {
    border-radius: 16px 0 0;
    box-shadow: 0 -6px 16px #192d5e08;
  }
}
.flow-tools {
  display: flex;
  align-items: center;
  gap: 3px;
  padding: 4px;
  position: absolute;
  left: 16px;
  top: 14px;
  z-index: 5;
  background: var(--card);
  box-shadow: var(--shadow);
  border: 1px solid var(--line);
  border-radius: 13px;
}
.flow-tools button {
  display: flex;
  gap: 6px;
  align-items: center;
  justify-content: center;
  min-width: 34px;
  min-height: 34px;
  border-radius: 9px;
  color: var(--body);
  font-size: 13px;
  padding: 0 8px;
}
.flow-tools button:hover:not(:disabled) {
  background: var(--soft);
  color: var(--primary);
}
.flow-tools button:disabled {
  opacity: 0.45;
  cursor: default;
}
.flow-tools svg {
  width: 17px;
  height: 17px;
}
.flow-tools i {
  height: 17px;
  width: 1px;
  background: var(--line);
  margin-inline: 4px;
}
.flow-tip {
  left: auto;
  top: auto;
  bottom: 16px;
  right: 16px;
}
@media (max-width: 1100px) {
  .flow-tools {
    left: 10px;
    top: 10px;
  }
  .flow-tools button span {
    display: none;
  }
}
@media (max-width: 720px) {
  .flow-tip {
    display: none;
  }
  .flow-tools button {
    min-height: 36px;
    min-width: 39px;
  }
}
@media (max-height: 540px) {
  .flow-tools button {
    min-height: 28px;
  }
}
</style>
