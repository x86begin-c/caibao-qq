<script setup lang="ts">
import { computed, onUnmounted, ref, nextTick } from 'vue'
import {
  ArrowRight,
  Link2,
  MessageCircle,
  Monitor,
  Plus,
  UsersRound,
  ListChecks,
  BookOpenText,
  Download,
} from 'lucide-vue-next'
import { api, listen, ok, confirm } from '../state'
import { archive, type Space } from '../wechat'
import AccountCategories from '../components/AccountCategories.vue'
import GroupImport from '../components/GroupImport.vue'
import WeChatWorkspace from '../components/WeChatWorkspace.vue'

const spaces = ref<Space[]>([])
const transfer = ref<InstanceType<typeof GroupImport>>()
const workspace = ref<InstanceType<typeof WeChatWorkspace>>()
async function visit(id: number) {
  active.value = id
  await nextTick()
  workspace.value?.tasks()
}
const active = ref(0)
const loading = ref(true),
  failed = ref(false),
  creating = ref(false),
  saving = ref(false)
const name = ref('')
const selected = computed(() => spaces.value.find((i) => i.id === active.value))
let epoch = 0
async function refresh(pick?: number) {
  const id = ++epoch
  try {
    const data = await api<Space[]>('/wechat', 'GET', undefined, true)
    if (epoch !== id) return
    spaces.value = data
    if (pick) active.value = pick
    if (!selected.value) active.value = data[0]?.id || 0
    failed.value = false
  } catch {
    if (id === epoch) failed.value = true
  } finally {
    if (id === epoch) loading.value = false
  }
}
listen(['wechat'], () => refresh(), true, false)
onUnmounted(() => epoch++)
function open() {
  name.value = spaces.value.length ? '' : '我的微信'
  creating.value = true
}
async function create() {
  if (!name.value.trim() || saving.value) return
  saving.value = true
  try {
    const { id } = await api('/wechat', 'POST', { name: name.value.trim() })
    creating.value = false
    await refresh(id)
    ok('工作区已创建')
  } finally {
    saving.value = false
  }
}
async function remove() {
  const item = selected.value
  if (!item || !(await confirm('移除空工作区「' + item.name + '」？不会操作电脑微信。'))) return
  await api('/wechat/' + item.id, 'DELETE')
  await refresh()
}
</script>
<template>
  <Heading note="使用 Windows 微信助手接入个人微信，每个账号独立管理。">
    <el-select
      v-if="spaces.length"
      v-model="active"
      filterable
      aria-label="切换微信工作区"
      style="width: 178px"
    >
      <el-option
        v-for="item in spaces"
        :key="item.id"
        :label="item.category ? '[' + item.category + '] ' + item.name : item.name"
        :value="item.id"
      />
    </el-select>
    <AccountCategories v-if="spaces.length" :items="spaces" channel="wechat" @changed="refresh()" />
    <el-button v-if="spaces.length" @click="transfer?.show(active)">跨账号导入群聊</el-button>
    <el-button v-if="spaces.length" :icon="Plus" @click="open">新建工作区</el-button>
  </Heading>
  <div v-if="loading" class="panel pad"><el-skeleton animated :rows="4" /></div>
  <div v-else-if="failed" class="note amber between" role="alert">
    微信工作区加载失败，请检查连接。
    <button class="text-link" @click="refresh()">重试</button>
  </div>
  <WeChatWorkspace
    v-else-if="selected"
    ref="workspace"
    :key="selected.id"
    :initial="selected"
    @remove="remove"
  />
  <div v-else class="wx-welcome panel">
    <div class="wx-intro">
      <div class="wx-symbol" aria-hidden="true">
        <Monitor :size="50" :stroke-width="1.5" />
        <span><MessageCircle :size="28" /></span>
      </div>
      <div>
        <h2>把电脑微信接入财宝</h2>
        <p>先建一个工作区，再连接已登录微信的 Windows 电脑。电脑不在身边时，也能整理名单和准备消息。</p>
        <div class="actions">
          <el-button type="primary" :icon="Plus" @click="open">创建微信工作区</el-button>
          <a :href="archive" target="_blank" rel="noopener noreferrer" class="text-link">
            <Download :size="15" />
            下载 Windows 完整包
          </a>
        </div>
      </div>
    </div>
    <div class="wx-guide">
      <article>
        <Link2 />
        <h3>连接电脑</h3>
        <p>
          在 Windows
          完整包中双击「启动微信助手」，在财宝生成一次性配对信息。微信登录和扫码只在电脑端进行。
        </p>
      </article>
      <article>
        <UsersRound />
        <h3>整理好友和群聊</h3>
        <p>核对账号后按需同步。也可粘贴名单，设置星标、客户阶段和下次跟进时间。</p>
      </article>
      <article>
        <ListChecks />
        <h3>安排消息和申请</h3>
        <p>复用 QQ 文字模板，预览每个对象的内容。提交前由电脑端确认，回执不明时保留核实记录。</p>
      </article>
    </div>
    <div class="wx-help">
      <BookOpenText :size="16" />
      微信助手基于 pywechat 的 pyweixin 模块，需要微信提供可读取的窗口控件。
      <a
        href="https://github.com/x86begin-c/caibao-qq/blob/main/docs/wechat.md"
        target="_blank"
        rel="noopener noreferrer"
      >
        查看接入说明
        <ArrowRight :size="13" />
      </a>
    </div>
  </div>
  <GroupImport ref="transfer" channel="wechat" :accounts="spaces" @visit="visit" />
  <el-dialog v-model="creating" title="新建微信工作区" width="425px" append-to-body>
    <label class="field-title" for="wx-space-name">工作区名称</label>
    <el-input
      id="wx-space-name"
      v-model="name"
      maxlength="60"
      placeholder="例如，门店客服"
      @keyup.enter="create"
    />
    <p class="hint" style="margin-top: 10px">
      仅当前管理员可见。首次核对账号后，此工作区只接受同一个微信。
    </p>
    <template #footer>
      <el-button @click="creating = false">取消</el-button>
      <el-button type="primary" :disabled="!name.trim()" :loading="saving" @click="create">
        创建工作区
      </el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.wx-intro {
  display: flex;
  align-items: center;
  gap: 34px;
  padding: clamp(30px, 4vw, 64px);
  background: linear-gradient(110deg, color-mix(in srgb, #13ad78 9%, var(--card)), var(--card) 82%);
  border-bottom: 1px solid var(--line);
}
.wx-symbol {
  background: var(--card);
  width: 102px;
  height: 102px;
  flex: none;
  border: 1px solid color-mix(in srgb, #0c9a65 18%, var(--line));
  box-shadow: 0 8px 28px #02624810;
  border-radius: 28px;
  display: grid;
  place-items: center;
  color: var(--good, #088562);
  position: relative;
}
.wx-symbol span {
  position: absolute;
  right: -9px;
  bottom: -5px;
  background: #088562;
  color: white;
  border: 4px solid var(--card);
  border-radius: 50%;
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
}
h2 {
  font-size: clamp(21px, 2vw, 27px);
  letter-spacing: 0.005em;
}
p {
  line-height: 1.85;
  font-size: 14px;
  margin: 9px 0 20px;
  max-width: 600px;
}
.wx-guide {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 36px clamp(24px, 4vw, 64px);
  gap: 36px;
}
.wx-guide article > svg {
  color: var(--primary);
  margin-bottom: 10px;
}
h3 {
  font-size: 16px;
}
article p {
  font-size: 13px;
  margin: 8px 0 0;
}
.wx-help {
  padding: 19px clamp(24px, 4vw, 64px);
  border-top: 1px solid var(--line);
  font-size: 12px;
  color: var(--muted);
  line-height: 1.9;
}
.wx-help svg {
  vertical-align: middle;
}
a {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
@media (max-width: 760px) {
  .wx-intro {
    align-items: flex-start;
    flex-direction: column;
    gap: 20px;
    padding: 24px;
  }
  .wx-symbol {
    width: 67px;
    height: 67px;
    border-radius: 18px;
  }
  .wx-symbol > svg {
    width: 36px;
  }
  .wx-symbol span {
    width: 34px;
    height: 34px;
  }
  .wx-symbol span svg {
    width: 18px;
  }
  .wx-guide {
    grid-template-columns: 1fr;
    padding: 24px;
    gap: 20px;
  }
  .wx-guide article > svg {
    float: left;
    width: 19px;
    margin-right: 9px;
  }
  article p {
    margin-left: 28px;
  }
  .wx-help {
    padding: 15px 22px;
  }
}
</style>
