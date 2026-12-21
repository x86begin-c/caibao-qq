<script setup lang="ts">
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Check, ChevronDown, ArrowUpRight, Search, UserRoundCog, X } from 'lucide-vue-next'
import { state, choose, selected, nameOf } from '../state'
const router = useRouter(),
  route = useRoute()
const open = ref(false),
  q = ref(''),
  root = ref<HTMLElement>(),
  toggle = ref<HTMLButtonElement>(),
  search = ref<HTMLInputElement>(),
  panel = ref<HTMLElement>()
const online = computed(() => state.accounts.filter((a) => a.online).length)
const accounts = computed(() => {
  const term = q.value.trim().toLowerCase()
  return state.accounts.filter((a) =>
    [a.qq, a.nickname, a.label, a.category, a.protocol === 'icalingua' ? 'Icalingua++' : 'NapCat'].some(
      (v) =>
        String(v || '')
          .toLowerCase()
          .includes(term),
    ),
  )
})
function hide(focus = false) {
  open.value = false
  if (focus) toggle.value?.focus()
}
function pick(aid: number) {
  if (!state.accounts.some((a) => a.id === aid)) return
  choose(aid)
  hide(true)
}
function outside(e: Event) {
  if (open.value && !root.value?.contains(e.target as Node)) hide()
}
function move(delta: number) {
  const controls = Array.from(panel.value?.querySelectorAll<HTMLElement>('input,button') || [])
  if (!controls.length) return
  const index = controls.indexOf(document.activeElement as HTMLElement)
  controls[(index + (index < 0 && delta < 0 ? 0 : delta) + controls.length) % controls.length]?.focus()
}
function show() {
  open.value = true
  q.value = ''
  nextTick(() => {
    if (!matchMedia('(pointer:coarse)').matches && search.value) search.value.focus()
    else
      panel.value
        ?.querySelector<HTMLElement>('[aria-pressed="true"], .manage')
        ?.focus({ preventScroll: true })
  })
}
function manage() {
  hide(true)
  router.push('/accounts')
}
watch(
  () => route.fullPath,
  () => hide(),
)
onMounted(() => {
  document.addEventListener('pointerdown', outside, true)
  document.addEventListener('focusin', outside)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', outside, true)
  document.removeEventListener('focusin', outside)
})
</script>
<template>
  <div class="account-choice" ref="root" @keydown.esc.stop="hide(true)">
    <button
      class="account-picker"
      ref="toggle"
      aria-label="选择 QQ 账号"
      :aria-expanded="open"
      aria-controls="identity-list"
      :title="selected ? nameOf(selected) + ' · ' + selected.qq : '管理 QQ 账号'"
      @click="open ? hide() : show()"
      @keydown.down.prevent="open ? move(1) : show()"
    >
      <i :class="{ on: selected?.online }" />
      <span>{{ selected ? nameOf(selected) : '未接入账号' }}</span>
      <small v-if="selected">{{ selected.online ? '在线' : '离线' }}</small>
      <ChevronDown :size="14" />
    </button>
    <transition name="el-zoom-in-top">
      <section
        v-if="open"
        ref="panel"
        id="identity-list"
        class="chooser"
        aria-label="切换 QQ 账号"
        @keydown.down.prevent="move(1)"
        @keydown.up.prevent="move(-1)"
      >
        <div class="between intro">
          <h3>切换 QQ 账号</h3>
          <small>{{ online }} / {{ state.accounts.length }} 在线</small>
        </div>
        <label v-if="state.accounts.length > 1" class="row search-account">
          <Search :size="16" />
          <input
            v-model="q"
            ref="search"
            type="search"
            placeholder="搜索 QQ 号、昵称、分类或协议"
            aria-label="搜索 QQ 账号"
            @keydown.enter.prevent="!$event.isComposing && accounts[0] && pick(accounts[0].id)"
          />
          <button
            v-if="q"
            aria-label="清空搜索"
            @click="
              () => {
                q = ''
                search?.focus()
              }
            "
          >
            <X :size="15" />
          </button>
        </label>
        <div class="identities">
          <button
            v-for="a in accounts"
            :key="a.id"
            class="identity"
            :aria-pressed="state.aid === a.id"
            @click="pick(a.id)"
          >
            <span class="picture">
              <Face :qq="a.qq" :name="nameOf(a)" :size="34" />
              <i :class="{ online: a.online }" />
            </span>
            <span class="who">
              <strong class="clamp">{{ nameOf(a) }}</strong>
              <small class="clamp">
                {{ a.category ? a.category + ' · ' : '' }}{{ a.qq }} ·
                {{ a.protocol === 'icalingua' ? 'Icalingua++' : 'NapCat' }}
              </small>
            </span>
            <small :class="{ on: a.online }">{{ a.online ? '在线' : '离线' }}</small>
            <Check v-if="state.aid === a.id" :size="17" :stroke-width="2.4" />
          </button>
          <p v-if="!accounts.length">
            {{ state.accounts.length ? '没有匹配的 QQ 账号' : '尚未接入个人 QQ' }}
          </p>
        </div>
        <button class="manage row" @click="manage">
          <UserRoundCog :size="16" />
          管理 QQ 账号
          <ArrowUpRight :size="15" />
        </button>
      </section>
    </transition>
  </div>
</template>
<style scoped>
.account-choice {
  position: relative;
}
.chooser {
  position: absolute;
  right: 0;
  top: calc(100% + 12px);
  width: 344px;
  padding: 15px 10px 6px;
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 16px;
  box-shadow:
    0 16px 60px #09234e22,
    0 4px 14px #1428590a;
  color: var(--body);
  z-index: 1;
}
.intro {
  padding: 0 7px 13px;
}
h3 {
  font-size: 15px;
}
small {
  color: var(--muted);
  font-size: 12px;
}
.search-account {
  margin: 0 6px 8px;
  height: 38px;
  border-radius: 9px;
  background: var(--fog);
  border: 1px solid var(--line);
  padding-inline: 11px;
  gap: 8px;
  color: var(--muted);
}
.search-account:focus-within {
  border-color: var(--primary);
  box-shadow: 0 0 0 2px var(--soft);
}
input {
  min-width: 0;
  font-size: 13px;
  flex: 1;
  color: var(--ink);
  background: none;
  border: 0;
  outline: 0;
  appearance: none;
}
input::-webkit-search-cancel-button {
  display: none;
}
.search-account button {
  display: flex;
  padding: 6px;
  margin-right: -6px;
}
.identities {
  max-height: min(44dvh, 350px);
  overflow-y: auto;
  overscroll-behavior: contain;
}
.identity {
  display: grid;
  align-items: center;
  grid-template-columns: auto minmax(0, 1fr) auto 18px;
  gap: 10px;
  text-align: left;
  padding: 9px;
  width: 100%;
  border-radius: 10px;
}
.identity:hover {
  background: var(--fog);
}
.identity[aria-pressed='true'] {
  background: var(--pale);
  color: var(--primary);
}
.identity:focus-visible {
  outline-offset: -2px;
}
.identity .on {
  color: var(--green);
}
.picture {
  position: relative;
}
.picture i {
  position: absolute;
  width: 11px;
  height: 11px;
  right: -1px;
  bottom: 0;
  background: var(--faint);
  border-radius: 50%;
  border: 2px solid var(--card);
}
.picture i.online {
  background: #14ba8f;
}
.who {
  min-width: 0;
  line-height: 1.45;
}
.who strong {
  display: block;
  font-size: 14px;
  font-weight: 600;
}
.who small {
  white-space: nowrap;
  font-size: 11.5px;
}
.manage {
  margin-top: 9px;
  padding: 12px 8px;
  gap: 8px;
  border-top: 1px solid var(--line);
  width: 100%;
  color: var(--primary);
  font-weight: 550;
  font-size: 13px;
}
.manage svg:last-child {
  margin-left: auto;
}
p {
  padding: 12px;
  text-align: center;
}
@media (max-width: 720px) {
  .account-choice {
    position: static;
  }
  .chooser {
    right: max(10px, var(--safe-r));
    width: min(360px, calc(100vw - 20px - var(--safe-l) - var(--safe-r)));
    top: calc(100% + 7px);
  }
  input {
    font-size: 16px;
  }
  .identities {
    max-height: min(43dvh, 360px);
  }
}
</style>
