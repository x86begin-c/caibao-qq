<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  api,
  base,
  query,
  listen,
  ok,
  confirm,
  warn,
  acct,
  fmt,
  state,
  canWrite,
  type Row,
} from '../state'
import { BookOpenText, Plus, Search, FileText, Images, MessageSquareText } from 'lucide-vue-next'
import ImageInput from '../components/ImageInput.vue'
const route = useRoute(),
  router = useRouter()
const kb = route.path === '/knowledge',
  path = kb ? '/knowledge' : '/templates',
  label = kb ? '知识条目' : '消息模板'
const q = ref(''),
  tag = ref(''),
  list = ref<Row[]>([]),
  total = ref(0),
  page = ref(1)
const form = ref<Row>({}),
  id = ref(0),
  open = ref(false),
  busy = ref(false)
const test = ref(false),
  text = ref(''),
  hits = ref<string[] | null>(null)
const kinds = ['文本', '图片', '图文', '链接', '商品', '活动']
async function load() {
  if (kb) {
    const r = await api(
      path + query({ q: q.value, page: page.value, aid: state.aid || undefined, size: 18 }),
    )
    list.value = r.items
    total.value = r.total
  } else list.value = await api(path)
}
listen([kb ? 'knowledge' : 'templates'], load)
watch(page, load)
const visible = computed(() =>
  kb
    ? list.value
    : list.value.filter(
        (t) =>
          (!tag.value || tag.value === t.kind) &&
          (t.name + t.body).toLowerCase().includes(q.value.toLowerCase()),
      ),
)
async function show(row?: Row) {
  const d = row && !kb ? await api(path + '/' + row.id) : row
  id.value = d?.id || 0
  form.value = kb
    ? {
        account: d ? d.account : state.aid || null,
        category: d?.category || '通用',
        title: d?.title || '',
        content: d?.content || '',
        active: d?.active ?? true,
      }
    : { name: d?.name || '', kind: d?.kind || '文本', body: d?.body || '', image: d?.image || '' }
  open.value = true
}
async function save() {
  busy.value = true
  try {
    await api(path + (id.value ? '/' + id.value : ''), id.value ? 'PUT' : 'POST', form.value)
    ok()
    open.value = false
    load()
  } finally {
    busy.value = false
  }
}
async function remove(row: Row) {
  if (
    !(await confirm(
      '确定删除“' + (row.title || row.name) + '”？' + (kb ? '' : '已创建任务保留发送内容快照。'),
    ))
  )
    return
  await api(path + '/' + row.id, 'DELETE')
  ok('已删除')
  load()
}
async function search() {
  if (!text.value.trim()) return warn('请输入检索内容')
  hits.value = (await api(base() + '/knowledge/search', 'POST', { q: text.value })).items
}
function showTest() {
  test.value = true
  hits.value = null
}
function filterLibrary() {
  page.value = 1
  load()
}
function clearFilters() {
  tag.value = ''
  q.value = ''
  filterLibrary()
}
</script>
<template>
  <Heading
    :note="
      kb ? '维护商品、售后和网站教程，按当前账号隔离检索范围。' : '复用文字、图片、网站链接和活动内容。'
    "
  >
    <el-button v-if="kb && state.aid && canWrite" :icon="Search" @click="showTest">检索测试</el-button>
    <el-button v-if="canWrite" :icon="Plus" type="primary" @click="show()">新增{{ label }}</el-button>
  </Heading>
  <div class="toolbar panel library-filter">
    <div class="actions">
      <el-input
        v-model="q"
        placeholder="搜索标题或内容"
        clearable
        :prefix-icon="Search"
        @clear="filterLibrary"
        @keyup.enter="filterLibrary"
      />
      <el-select v-if="!kb" placeholder="全部类型" v-model="tag" clearable>
        <el-option v-for="k in kinds" :key="k" :value="k" />
      </el-select>
      <el-button v-if="kb" @click="filterLibrary">查询</el-button>
    </div>
    <span class="hint">
      {{ kb ? '全局与当前账号' : '全局共享' }} · {{ kb ? total : visible.length }} 条
    </span>
  </div>
  <div v-if="visible.length" class="shelf">
    <section v-for="r in visible" :key="r.id" class="panel">
      <div class="pad">
        <div class="row">
          <div class="tile" :class="kb ? 'blue' : r.has_image ? 'violet' : 'good'">
            <component :is="kb ? BookOpenText : r.has_image ? Images : FileText" :size="20" />
          </div>
          <div class="flex">
            <h4 class="clamp">{{ r.title || r.name }}</h4>
            <p class="clamp">
              {{ kb ? r.category + ' · ' + (r.account ? acct(r.account) : '全局') : r.kind }}
              {{ kb && !r.active ? '· 已停用' : '' }}
            </p>
          </div>
        </div>
        <button class="excerpt break" @click="show(r)">
          {{ r.body || r.content || '图片消息 · 点击预览' }}
        </button>
      </div>
      <div class="actions">
        <el-button link type="primary" @click="show(r)">{{ canWrite ? '编辑' : '查看' }}</el-button>
        <el-button
          v-if="!kb && canWrite"
          link
          type="primary"
          @click="router.push({ path: '/tasks', query: { template: r.id } })"
        >
          创建任务
        </el-button>
        <el-button v-if="canWrite" link type="danger" @click="remove(r)">删除</el-button>
        <small style="margin-left: auto" class="muted">{{ fmt(r.created, true) }}</small>
      </div>
    </section>
  </div>
  <div class="panel blank" v-else>
    <Empty
      :icon="kb ? BookOpenText : MessageSquareText"
      :title="(tag || q ? '没有匹配的' : '暂无') + label"
      :note="
        tag || q
          ? '调整搜索条件，或清除筛选后查看全部。'
          : kb
            ? '添加常见问答，供 AI 客服检索。'
            : '添加模板后可在实时消息或定时任务中选用。'
      "
    >
      <el-button v-if="tag || q" @click="clearFilters">清除筛选</el-button>
      <el-button v-else-if="canWrite" plain type="primary" :icon="Plus" @click="show()">
        创建第一{{ kb ? '条知识' : '个模板' }}
      </el-button>
    </Empty>
  </div>
  <Pager v-if="kb" v-model="page" :total="total" :size="18" />
  <el-drawer
    v-model="open"
    size="570px"
    :title="(id ? (canWrite ? '编辑' : '查看') : '新增') + label"
    :close-on-click-modal="false"
    destroy-on-close
  >
    <el-form label-position="top" :disabled="!canWrite">
      <template v-if="kb">
        <el-form-item label="标题" required>
          <el-input v-model="form.title" maxlength="100" />
        </el-form-item>
        <div class="form-grid">
          <el-form-item label="生效范围">
            <el-select
              :model-value="form.account || 0"
              @change="(v: number) => (form.account = v || null)"
            >
              <el-option label="全局共享" :value="0" />
              <el-option v-for="a in state.accounts" :key="a.id" :value="a.id" :label="acct(a.id)" />
            </el-select>
          </el-form-item>
          <el-form-item label="分类">
            <el-input v-model="form.category" maxlength="100" placeholder="商品、售后、网站教程等" />
          </el-form-item>
        </div>
        <el-form-item label="知识内容" required>
          <el-input
            v-model="form.content"
            type="textarea"
            :rows="12"
            maxlength="16000"
            show-word-limit
            placeholder="填写可公开回答的准确资料，避免包含客户隐私或凭据。"
          />
        </el-form-item>
        <el-form-item label="参与检索"><el-switch v-model="form.active" /></el-form-item>
      </template>
      <template v-else>
        <el-form-item label="模板名称" required>
          <el-input v-model="form.name" maxlength="100" />
        </el-form-item>
        <el-form-item label="消息类型">
          <el-radio-group v-model="form.kind">
            <el-radio-button v-for="k in kinds" :key="k" :value="k">{{ k }}</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="正文">
          <el-input
            v-model="form.body"
            type="textarea"
            :rows="8"
            maxlength="4000"
            show-word-limit
            placeholder="请输入正文，链接需包含 https:// 或 http://"
          />
        </el-form-item>
        <el-form-item label="图片" v-if="canWrite"><ImageInput v-model="form.image" /></el-form-item>
        <img v-else-if="form.image" :src="form.image" style="max-width: 100%" alt="模板图片" />
        <div class="note">任务创建时保存独立的内容快照，后续修改模板不会影响已计划的任务。</div>
      </template>
    </el-form>
    <template #footer>
      <el-button @click="open = false">关闭</el-button>
      <el-button type="primary" v-if="canWrite" @click="save" :loading="busy">保存</el-button>
    </template>
  </el-drawer>
  <el-dialog v-model="test" title="知识检索测试" width="570px">
    <div class="stack">
      <div class="row">
        <el-input v-model="text" @keyup.enter="search" placeholder="输入客户问题" />
        <el-button @click="search" type="primary">检索</el-button>
      </div>
      <div class="note break" v-for="r in hits" :key="r">{{ r }}</div>
      <p v-if="hits?.length === 0">未命中已启用的知识条目。</p>
    </div>
  </el-dialog>
</template>
<style scoped>
.toolbar {
  margin-bottom: 18px;
}
.shelf {
  display: grid;
  gap: 17px;
  grid-template-columns: repeat(auto-fill, minmax(min(310px, 100%), 1fr));
}
.shelf .actions {
  border-top: 1px solid var(--line);
  padding: 12px 20px;
  gap: 13px;
}
.shelf p {
  font-size: 12px;
  margin-top: 3px;
}
.excerpt {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
  text-align: left;
  font-size: 13px;
  line-height: 1.75;
  color: var(--body);
  margin-top: 16px;
  height: 72px;
  width: 100%;
}

.shelf .panel {
  transition:
    border-color 0.16s,
    box-shadow 0.16s;
}
.shelf .panel:hover {
  border-color: var(--el-color-primary-light-7);
  box-shadow: var(--raised);
}
.shelf .pad {
  background: linear-gradient(145deg, var(--pale), var(--card) 57%);
}
.shelf .actions {
  gap: 10px;
  row-gap: 6px;
  padding-block: 13px;
}
.shelf h4 {
  font-size: 15px;
}
.excerpt:hover {
  color: var(--primary);
}
@media (max-width: 720px) {
  .library-filter .actions {
    flex-wrap: nowrap;
  }
  .library-filter :deep(.el-input) {
    flex: 1;
  }
  .library-filter :deep(.el-select) {
    flex: none;
    width: 112px;
  }
  .shelf .actions {
    padding-inline: 14px;
  }
  .shelf .actions .el-button {
    min-height: 33px;
  }
  .el-radio-group {
    gap: 3px;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    width: 100%;
    padding: 4px;
    background: var(--fog);
    border-radius: 12px;
  }
  .el-radio-group :deep(.el-radio-button__inner) {
    width: 100%;
    border: 0;
    box-shadow: none;
    border-radius: 9px;
    min-height: 36px;
    padding: 11px 7px;
  }
}
</style>
