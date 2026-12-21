export type ChatKind = 'user' | 'group'
export type Flags = { pinned: boolean; starred: boolean; muted: boolean }
export type Person = Flags & {
  id: number
  space: number
  kind: ChatKind
  name: string
  alias: string
  category: string
  tags: string[]
  stage: string
  consent: string
  proof: string
  notes: string
  checked: number
  ambiguous: boolean
  follow_at: number
}
export type Desktop = {
  connected: boolean
  verified: boolean
  pending?: boolean
  busy: boolean
  client?: string
  sdk?: string
  state?: string
  hint?: string
}
export type Space = {
  category: string
  id: number
  name: string
  bound: boolean
  desktop: Desktop
  synced_friends?: number
  synced_groups?: number
}
export type Op = 'send' | 'apply'
export type Entry = {
  id?: number
  kind: ChatKind
  name: string
  state: string
  detail: string
  at: number
}
export type Summary = {
  id: number
  space: number
  state: string
  action: Op | 'join'
  created: number
  interval: number
  next_at: number
  detail: string
  counts: Record<string, number>
  total: number
  preview: string
}
export type Job = Omit<Summary, 'counts' | 'total' | 'preview'> & { body: string; rows: Entry[] }
export const jobLabels: Record<string, string> = {
  active: '执行中',
  done: '已处理',
  paused: '已暂停',
  cancelled: '已取消',
  draft: '草稿',
  waiting: '待处理',
  manual: '待手工处理',
  working: '等待电脑',
  review: '待核实',
  uncertain: '回执不明',
  confirmed: '已核实',
  failed: '未成功',
  skipped: '已跳过',
}
export const kindName = (kind: ChatKind) => (kind === 'group' ? '群聊' : '好友')
export const describe = (p: Person) => p.alias || p.name
export const uniqueLines = (value: string) => [
  ...new Set(
    value
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean),
  ),
]
export function renderText(text: string, name: string) {
  return text.split('{昵称}').join(name)
}
export function localTime(value: number) {
  if (!value) return ''
  const date = new Date(value * 1000)
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
export const toSeconds = (time: string) => (time ? Math.floor(new Date(time).getTime() / 1000) : 0)
export const archive = 'https://github.com/x86begin-c/caibao-qq/releases/latest'
