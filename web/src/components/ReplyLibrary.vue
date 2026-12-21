<script setup lang="ts">
import { ref } from 'vue'
import { BookOpenText, Search } from 'lucide-vue-next'
import { api, warn, type Row } from '../state'
import Pager from './Pager.vue'
const props = defineProps<{ limit: number; aid?: number; disabled?: boolean }>()
const body = defineModel<string>({ required: true })
const visible = ref(false),
  query = ref(''),
  loading = ref(false),
  page = ref(1),
  total = ref(0)
const entries = ref<Row[]>([])
let seq = 0
async function load(n = 1) {
  const current = ++seq
  const params = new URLSearchParams({
    page: String(n),
    size: '8',
    reply_only: 'true',
    q: query.value.trim(),
  })
  if (props.aid) params.set('aid', String(props.aid))
  page.value = n
  loading.value = true
  entries.value = []
  try {
    const data = await api('/knowledge?' + params)
    if (current !== seq) return
    entries.value = data.items
    total.value = data.total
  } finally {
    if (current === seq) loading.value = false
  }
}
function open() {
  visible.value = true
  query.value = ''
  void load()
}
function append(text: string) {
  if (props.disabled) return
  const next = body.value ? body.value.trimEnd() + '\n' + text : text
  if (next.length > props.limit)
    return warn('加入后超出 ' + props.limit + ' 字，请缩短正文或复制部分内容。')
  body.value = next
  visible.value = false
}
</script>
<template>
  <button type="button" class="text-link wx-library" :disabled="disabled" @click="open">
    <BookOpenText :size="15" />
    知识库
  </button>
  <el-dialog v-model="visible" width="590px" title="从知识库插入文字" append-to-body @close="seq++">
    <div class="stack">
      <div class="row">
        <el-input
          v-model="query"
          placeholder="搜索标题、分类或正文"
          clearable
          @keyup.enter="load()"
          @clear="load()"
        />
        <el-button :icon="Search" :loading="loading" @click="load()">搜索</el-button>
      </div>
      <span class="hint">
        {{
          aid ? '仅显示已启用的当前 QQ 和通用条目。' : '微信仅使用已启用的通用条目。'
        }}文字将追加到当前草稿。
      </span>
      <div v-if="entries.length" class="entries">
        <article v-for="r in entries" :key="r.id">
          <div class="between">
            <strong>{{ r.title }}</strong>
            <el-button type="primary" link :disabled="disabled" @click="append(r.content)">
              插入正文
            </el-button>
          </div>
          <small>{{ r.category }} · {{ r.account ? '当前 QQ' : '通用' }}</small>
          <p>{{ r.content }}</p>
        </article>
      </div>
      <div v-else-if="!loading" class="note">没有匹配的知识。可以在知识库中添加可复用的通用答复。</div>
      <Pager :model-value="page" :total="total" :size="8" @update:model-value="load" />
    </div>
  </el-dialog>
</template>
<style scoped>
.wx-library {
  gap: 5px;
  white-space: nowrap;
  font-size: 13px;
}
.entries {
  max-height: 48vh;
  overflow: auto;
}
article {
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--fog);
  overflow-wrap: anywhere;
}
article + article {
  margin-top: 9px;
}
small {
  color: var(--muted);
}
p {
  line-height: 1.7;
  white-space: pre-wrap;
  margin-top: 6px;
  max-height: 9em;
  overflow: auto;
  font-size: 13px;
}
</style>
