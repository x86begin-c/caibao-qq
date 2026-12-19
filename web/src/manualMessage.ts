import { api, base, canWrite, confirm, ok, selected, state, warn, type Target } from './state'

// Both the live conversation and the standalone composer use the same confirmation
// and the original server-side authorization, limit and deduplication checks.
export async function sendManual(
  recipient: Target,
  body: string,
  image: string,
  stillOpen: () => boolean,
) {
  const aid = state.aid,
    qq = selected.value?.qq,
    user = state.user?.id
  const target = { ...recipient }
  if (!canWrite.value || !aid || !qq || !user || state.offline) return false
  if (!body.trim() && !image) {
    warn('请填写消息内容或添加图片')
    return false
  }
  const channel = target.kind === 'group' ? '群 ' : '好友 '
  if (
    !(await confirm(
      `将通过 QQ ${qq} 发送给 ${channel}${target.qq}${target.member ? ' @' + target.member : ''}。请确认已获得授权。`,
      '确认立即发送',
    ))
  )
    return false
  if (
    !stillOpen() ||
    state.user?.id !== user ||
    state.aid !== aid ||
    selected.value?.qq !== qq ||
    state.offline ||
    !canWrite.value
  ) {
    warn('当前账号、会话或连接状态已变化，已取消发送')
    return false
  }
  const result = await api(base(aid) + '/send', 'POST', { target, body, image })
  if (state.aid === aid && state.user?.id === user) ok('收到发送回执 · ' + result.message_id)
  return true
}
