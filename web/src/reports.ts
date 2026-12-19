import { download } from './state'

export type Day = {
  day: string
  date: string
  in: number
  sent: number
  ai: number
  consult: number
  new: number
  joined: number
  won: number
  success: number
  failed: number
}
export type Field = Exclude<keyof Day, 'day' | 'date'>
export const labels: Record<Field, string> = {
  sent: '发送消息',
  in: '接收消息',
  ai: 'AI 回复',
  consult: '咨询人数',
  joined: '新增好友',
  new: '新增客户',
  won: '成交客户',
  success: '执行成功',
  failed: '执行失败',
}
export type Report = {
  total: number
  online: number
  friends: number
  groups: number
  group_members: number
  new_friends: number
  leads: number
  won: number
  allowed: number
  trend: Day[]
  previous: Day[]
  since: number
  until: number
  success: number
  failed: number
  active: number
  pending: number
  due: number
  scheduler: boolean
  database: string
  started: number
  ts: number
}
export const fields = Object.keys(labels) as Field[]
export const charts: Record<string, { title: string; fields: Field[] }> = {
  消息: { title: '消息收发趋势', fields: ['sent', 'in', 'ai'] },
  客户: { title: '客户转化趋势', fields: ['new', 'won', 'consult'] },
  任务: { title: '任务执行趋势', fields: ['success', 'failed'] },
}
export function total(rows: Day[], key: Field) {
  return rows.reduce((sum, entry) => sum + entry[key], 0)
}
export function percent(n: number, t: number) {
  return t ? Math.round((n * 1000) / t) / 10 + '%' : '—'
}
// The last day is inclusive. Work with ISO days, never the device's local midnight.
export function dayString(timestamp: number) {
  return new Date((timestamp + 8 * 3600) * 1000).toISOString().slice(0, 10)
}
export function periodLength(start: string, end: string) {
  return Math.round((Date.parse(end) - Date.parse(start)) / 86400000) + 1
}
export function periodText(rows: Day[]) {
  const start = rows[0]?.day
  const end = rows.at(-1)?.day
  return start === end ? start : start + ' 至 ' + end
}
export function saveDailyReport(report: Report, scope: number) {
  // All cells come from fixed labels, calendar days and numeric aggregates.
  // Never put user-defined names, IDs, prompts, or conversation content in the CSV.
  const values = (kind: string, row: Day) => [
    kind,
    row.day,
    ...fields.map((k) => row[k]),
    percent(row.success, row.success + row.failed),
  ]
  const rows = [
    ['周期', '日期（北京时间）', ...fields.map((k) => labels[k]), '任务成功率'],
    ...report.trend.map((row) => values('本期', row)),
    ...report.previous.map((row) => values('上期', row)),
  ]
  const name = scope ? '账号' + scope : '全部账号'
  download(
    `财宝-${name}-${report.trend[0].day}至${report.trend.at(-1)!.day}.csv`,
    '\ufeff' + rows.map((row) => row.join(',')).join('\r\n') + '\r\n',
    'text/csv;charset=utf-8',
  )
}
