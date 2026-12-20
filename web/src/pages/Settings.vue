<script setup lang="ts">
import { ref, onMounted } from 'vue'
import DeviceAccess from '../components/DeviceAccess.vue'
import {
  KeyRound,
  Users,
  DatabaseBackup,
  UserRoundPlus,
  ShieldCheck,
  SunMoon,
  Rows3,
  MonitorCog,
  Palette,
  Settings2,
} from 'lucide-vue-next'
import {
  api,
  state,
  compactScreen,
  palettes,
  isAdmin,
  roles,
  fmt,
  warn,
  clearSession,
  ok,
  type Row,
} from '../state'
const compact = compactScreen()
const users = ref<Row[]>([]),
  backups = ref<Row[]>([]),
  edit = ref(false),
  member = ref<Row>({})
const old = ref(''),
  password = ref(''),
  repeat = ref(''),
  busy = ref(false)
const sqlite = ref(false)
async function load() {
  if (!isAdmin.value) return
  const [accounts, stats] = await Promise.all([api('/users'), api('/stats?days=1')])
  users.value = accounts
  sqlite.value = stats.database === 'sqlite'
  if (sqlite.value) backups.value = await api('/backups')
}
onMounted(load)
async function change() {
  if (!old.value || !password.value || password.value !== repeat.value)
    return warn('请核对原密码和两次输入的新密码')
  await api('/password', 'PUT', { current: old.value, password: password.value })
  ok('密码已更新，请重新登录')
  clearSession()
}
function show(user?: Row) {
  member.value = user ? { ...user } : { name: '', role: 'operator', password: '' }
  edit.value = true
}
async function save() {
  const m = member.value
  if (m.id) await api('/users/' + m.id, 'PUT', { role: m.role, active: m.active })
  else await api('/users', 'POST', m)
  ok()
  edit.value = false
  member.value = {}
  load()
}
async function backup() {
  busy.value = true
  try {
    await api('/backups', 'POST')
    ok('数据库已备份并通过完整性检查')
    await load()
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <Heading note="设置界面外观、登录安全和设备访问权限。" />
  <div class="stack">
    <div class="split-grid">
      <section class="panel">
        <div class="panel-title">
          <h3>
            <ShieldCheck :size="19" class="green" />
            当前用户
          </h3>
          <Badge color="blue" :label="roles[state.user?.role]" />
        </div>
        <div class="pad stack">
          <div class="row member-line">
            <span class="initial">{{ state.user?.name.slice(0, 1).toUpperCase() }}</span>
            <b>{{ state.user?.name }}</b>
            <small class="muted">加入于 {{ fmt(state.user?.created) }}</small>
          </div>
          <div class="between">
            <span class="row">
              <SunMoon :size="18" />
              深色模式
            </span>
            <el-switch v-model="state.dark" aria-label="深色模式" @change="state.autoTheme = false" />
          </div>
          <div class="between">
            <span class="row">
              <MonitorCog :size="18" />
              跟随系统深浅色
            </span>
            <el-switch v-model="state.autoTheme" aria-label="跟随系统深浅色" />
          </div>
          <div class="between">
            <span class="row">
              <Rows3 :size="18" />
              紧凑列表
            </span>
            <el-switch v-model="state.compact" aria-label="紧凑列表" />
          </div>
          <div class="between color-choice">
            <span class="row">
              <Palette :size="18" />
              主题配色
            </span>
            <div class="swatches" aria-label="主题配色" role="group">
              <button
                v-for="tone in palettes"
                :key="tone.key"
                type="button"
                :aria-pressed="state.palette === tone.key"
                @click="state.palette = tone.key"
              >
                <i :style="{ background: tone.color }" />
                {{ tone.label }}
              </button>
            </div>
          </div>
          <div class="note">
            管理会话 12
            小时后过期。修改密码、停用账号或变更角色会撤销原会话。退出登录可用右上角个人菜单。
          </div>
          <router-link to="/accounts" class="text-link">
            <Settings2 :size="16" />
            管理账号规则、重复过滤和失败保护
          </router-link>
        </div>
      </section>
      <section class="panel">
        <div class="panel-title">
          <h3>
            <KeyRound :size="19" class="green" />
            修改登录密码
          </h3>
        </div>
        <el-form label-position="top" class="pad" @submit.prevent="change">
          <el-form-item label="原密码">
            <el-input v-model="old" type="password" show-password autocomplete="current-password" />
          </el-form-item>
          <div class="form-grid">
            <el-form-item label="新密码">
              <el-input
                v-model="password"
                placeholder="至少 10 位，含 5 种不同字符"
                type="password"
                show-password
                autocomplete="new-password"
              />
            </el-form-item>
            <el-form-item label="确认新密码">
              <el-input v-model="repeat" type="password" show-password autocomplete="new-password" />
            </el-form-item>
          </div>
          <el-button native-type="submit">更新密码</el-button>
        </el-form>
      </section>
    </div>
    <DeviceAccess />
    <template v-if="isAdmin">
      <section class="panel">
        <div class="panel-title">
          <h3>
            <Users :size="19" class="green" />
            成员与权限
          </h3>
          <el-button type="primary" :icon="UserRoundPlus" @click="show()">新增成员</el-button>
        </div>
        <template v-if="compact">
          <article v-for="row in users" :key="row.id" class="narrow-row member">
            <div class="between">
              <b>{{ row.name }}</b>
              <Badge :color="row.active ? 'good' : 'warn'" :label="row.active ? '启用' : '停用'" />
            </div>
            <div class="between">
              <span>{{ roles[row.role] }}</span>
              <el-button v-if="row.id !== state.user?.id" type="primary" link @click="show(row)">
                编辑权限
              </el-button>
              <span v-else class="hint">当前用户</span>
            </div>
            <small class="muted">创建于 {{ fmt(row.created) }}</small>
          </article>
        </template>
        <el-table v-else :data="users">
          <el-table-column label="用户名" min-width="140" prop="name" />
          <el-table-column label="角色" min-width="120">
            <template #default="{ row }">{{ roles[row.role] }}</template>
          </el-table-column>
          <el-table-column label="账号状态" width="110">
            <template #default="{ row }">
              <Badge :color="row.active ? 'good' : 'warn'" :label="row.active ? '启用' : '停用'" />
            </template>
          </el-table-column>
          <el-table-column label="创建时间" min-width="170">
            <template #default="{ row }">{{ fmt(row.created) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="110">
            <template #default="{ row }">
              <el-button v-if="row.id !== state.user?.id" type="primary" link @click="show(row)">
                编辑权限
              </el-button>
              <span v-else class="hint">当前用户</span>
            </template>
          </el-table-column>
        </el-table>
        <p class="pad hint">
          管理员可维护密钥、授权、工作流和成员。运营人员可同步、审核、编辑资料和创建发送任务。只读成员仅能查看业务数据。所有角色可查看全部
          QQ 账号的消息和客户资料。
        </p>
      </section>
      <section class="panel">
        <div class="panel-title">
          <h3>
            <DatabaseBackup :size="19" class="green" />
            数据库备份
          </h3>
          <el-button v-if="sqlite" @click="backup" :loading="busy">立即备份</el-button>
        </div>
        <p class="pad hint" v-if="sqlite">
          SQLite 每天北京时间 03:10 自动在线备份，保留最新 14 份，位于
          data/backups。请另行安全保存主密钥和异地副本。
        </p>
        <p class="pad hint" v-else>
          当前使用 PostgreSQL，请由部署管理员配置 pg_dump 或数据库托管服务的备份，并另行保管应用主密钥。
        </p>
        <template v-if="compact">
          <article v-for="row in backups" :key="row.name" class="narrow-row member">
            <b>{{ row.name }}</b>
            <div class="between hint">
              <span>{{ fmt(row.created) }}</span>
              <span>{{ (row.size / 1024).toFixed(1) }} KB</span>
            </div>
          </article>
        </template>
        <el-table v-else-if="backups.length" :data="backups">
          <el-table-column label="备份文件" min-width="270" prop="name" />
          <el-table-column label="大小" width="135">
            <template #default="{ row }">{{ (row.size / 1024).toFixed(1) }} KB</template>
          </el-table-column>
          <el-table-column label="备份时间" min-width="170">
            <template #default="{ row }">{{ fmt(row.created) }}</template>
          </el-table-column>
        </el-table>
      </section>
    </template>
  </div>
  <el-dialog v-model="edit" width="450px" :title="member.id ? '编辑成员权限' : '新增成员'">
    <el-form label-position="top">
      <el-form-item label="用户名">
        <el-input v-model="member.name" :disabled="!!member.id" maxlength="64" />
      </el-form-item>
      <el-form-item label="角色">
        <el-select v-model="member.role">
          <el-option v-for="(v, k) in roles" :key="k" :label="v" :value="k" />
        </el-select>
      </el-form-item>
      <el-form-item v-if="member.id" label="允许登录">
        <el-switch v-model="member.active" />
      </el-form-item>
      <el-form-item v-else label="初始密码">
        <el-input
          type="password"
          v-model="member.password"
          show-password
          autocomplete="new-password"
          placeholder="至少 10 位，含 5 种不同字符"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="edit = false">取消</el-button>
      <el-button type="primary" @click="save">保存</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.member-line {
  flex-wrap: wrap;
}
.member-line b,
.member b {
  min-width: 0;
  overflow-wrap: anywhere;
}
.member {
  display: grid;
  gap: 9px;
  grid-template-columns: minmax(0, 1fr);
}
.member b {
  color: var(--ink);
  font-weight: 600;
}
.member small {
  font-size: 12px;
}
.member .between {
  flex-wrap: wrap;
}

.color-choice {
  flex-wrap: wrap;
}
.swatches {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 4px;
  border-radius: 12px;
  background: var(--fog);
}
.swatches button {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 11px;
  border-radius: 9px;
  font-weight: 500;
  font-size: 12px;
  color: var(--body);
}
.swatches button[aria-pressed='true'] {
  color: var(--primary);
  background: var(--card);
  box-shadow: 0 1px 5px #19285717;
}
.swatches button:hover {
  color: var(--primary);
}
.swatches i {
  height: 13px;
  width: 13px;
  border-radius: 50%;
}
@media (max-width: 720px) {
  .swatches {
    width: 100%;
    justify-content: space-between;
  }
  .swatches button {
    flex: auto;
    justify-content: center;
    padding: 10px 5px;
    min-width: 66px;
  }
}
</style>
