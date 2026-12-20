'use strict'
// Deliberately small projection of the public OICQ API. No arbitrary method names,
// client objects, paths, device identifiers or credentials cross the pipe.
const sdkName = 'oicq-icalingua-plus-plus'
const sdkVersion = '1.26.34'
const good = (data) => ({ retcode: 0, status: 'ok', data })
const failure = (retcode, code) => ({
  retcode: Number.isInteger(retcode) && retcode !== 0 ? retcode : 100,
  status: 'failed',
  code: Number.isInteger(code) ? code : undefined,
})
const success = (r) => r?.retcode === 0 && r?.status === 'ok'
const rejected = (r) => failure(r?.retcode, r?.error?.code)
const valid = (id) => Number.isSafeInteger(id) && id >= 10000 && id <= 0xffffffff
const text = (s, size = 140) => String(s ?? '').slice(0, size)
function person(x) {
  if (!valid(x?.user_id)) throw new Error('user')
  return { user_id: x.user_id, nickname: text(x.nickname), remark: text(x.remark) }
}
function group(x) {
  if (!valid(x?.group_id)) throw new Error('group')
  return {
    group_id: x.group_id,
    group_name: text(x.group_name),
    member_count: Number(x.member_count) || 0,
  }
}
function member(x, gid) {
  if (!valid(gid) || (x?.group_id != null && x.group_id !== gid)) throw new Error('member')
  return {
    ...person(x),
    group_id: gid,
    card: text(x.card),
    role: text(x.role, 16),
    title: text(x.title),
    join_time: Number(x.join_time) || 0,
  }
}
function list(response, project) {
  if (!success(response)) return rejected(response)
  if (!(response.data instanceof Map)) return failure(100)
  return good(Array.from(response.data.values(), project))
}
function segments(input) {
  if (!Array.isArray(input) || !input.length || input.length > 4) throw new Error('segments')
  return input.map(({ type, data }) => {
    if (type === 'text' && typeof data.text === 'string') return { type, data: { text: data.text } }
    if (type === 'at' && valid(Number(data.qq))) return { type, data: { qq: Number(data.qq) } }
    if (
      type === 'image' &&
      typeof data.file === 'string' &&
      /^base64:\/\/[A-Za-z0-9+/]+=*$/.test(data.file)
    )
      return { type, data: { file: data.file } }
    throw new Error('unknown segment')
  })
}
async function dispatch(bot, action, p = {}) {
  const gid = p.group_id,
    uid = p.user_id
  if ((gid !== undefined && !valid(gid)) || (uid !== undefined && !valid(uid))) return failure(400)
  if (action === 'get_login_info') {
    const result = bot.getLoginInfo()
    return success(result) ? good(person(result.data)) : rejected(result)
  }
  if (action === 'get_version_info') {
    const { app_name, app_version, protocol_version } = bot.getVersionInfo().data
    return good({ app_name, app_version, protocol_version })
  }
  if (action === 'get_status') return good({ online: bot.isOnline() === true })
  if (!bot.isOnline()) return failure(104)
  let result
  switch (action) {
    case 'get_stranger_info':
      if (!valid(uid) || uid === bot.uin) return failure(400)
      result = await bot.getStrangerInfo(uid, true)
      if (!success(result)) return rejected(result)
      if (
        result.data?.user_id !== uid ||
        typeof result.data.nickname !== 'string' ||
        !result.data.nickname.trim()
      )
        return failure(404)
      return good({ user_id: uid, nickname: text(result.data.nickname, 100) })
    case 'get_friend_list':
    case 'get_group_list': {
      const friends = action === 'get_friend_list'
      result = await (friends ? bot.reloadFriendList() : bot.reloadGroupList())
      if (!success(result)) return rejected(result)
      return friends ? list(bot.getFriendList(), person) : list(bot.getGroupList(), group)
    }
    case 'get_group_member_list':
      if (!valid(gid)) return failure(400)
      return list(await bot.getGroupMemberList(gid, true), (x) => member(x, gid))
    case 'get_group_member_info':
      if (!valid(gid) || !valid(uid)) return failure(400)
      result = await bot.getGroupMemberInfo(gid, uid, true)
      return success(result) ? good(member(result.data, gid)) : rejected(result)
    case 'set_friend_add_request':
    case 'set_group_add_request':
      if (!p.flag || typeof p.flag !== 'string' || typeof p.approve !== 'boolean') return failure(400)
      // OICQ encodes the group request subtype inside the flag.
      result = await (action === 'set_friend_add_request'
        ? bot.setFriendAddRequest(p.flag, p.approve, p.remark || '')
        : bot.setGroupAddRequest(p.flag, p.approve, p.reason || ''))
      break
    case 'add_friend':
    case 'add_group':
      if (typeof p.comment !== 'string' || Buffer.byteLength(p.comment) > 255) return failure(400)
      if (p.by_number === true) {
        if (action !== 'add_friend' || gid !== undefined) return failure(400)
      } else if (!valid(gid) || p.by_number !== undefined) return failure(400)
      if (action === 'add_friend') {
        if (!valid(uid) || uid === bot.uin) return failure(400)
        if (bot.fl?.has(uid)) return failure(409)
        result = await bot.addFriend(p.by_number ? 0 : gid, uid, p.comment)
      } else {
        if (bot.gl?.has(gid)) return failure(409)
        result = await bot.addGroup(gid, p.comment)
      }
      break
    case 'send_private_msg':
    case 'send_group_msg': {
      const privateChat = action === 'send_private_msg'
      if (!valid(privateChat ? uid : gid)) return failure(400)
      const message = segments(p.message)
      result = await (privateChat ? bot.sendPrivateMsg(uid, message) : bot.sendGroupMsg(gid, message))
      if (!success(result)) return rejected(result)
      return result.data?.message_id ? good({ message_id: result.data.message_id }) : failure(100)
    }
    default:
      return failure(404)
  }
  return success(result) ? good(null) : rejected(result)
}

function normalize(event, uin) {
  if (Number(event.self_id) !== uin || !valid(event.user_id)) return
  const { post_type, group_id, user_id, time, sub_type } = event
  if (group_id != null && !valid(group_id)) return
  const base = { self_id: uin, user_id, group_id, time, post_type, sub_type }
  if (post_type === 'notice') {
    const type = {
      'friend.increase': 'friend_add',
      'group.increase': 'group_increase',
      'group.decrease': 'group_decrease',
    }[event.notice_type + '.' + sub_type]
    if (type) return { ...base, notice_type: type }
  } else if (post_type === 'request') {
    if (!['friend', 'group'].includes(event.request_type) || typeof event.flag !== 'string') return
    return {
      ...base,
      request_type: event.request_type,
      flag: event.flag,
      comment: text(event.comment, 1000),
    }
  } else if (post_type === 'message') {
    if (!['private', 'group'].includes(event.message_type) || !event.message_id) return
    const message = []
    for (const part of Array.isArray(event.message) ? event.message.slice(0, 256) : []) {
      if (part?.type === 'text')
        message.push({ type: 'text', data: { text: text(part.data?.text, 4000) } })
      if (part?.type === 'at') message.push({ type: 'at', data: { qq: text(part.data?.qq, 16) } })
      if (part?.type === 'image') message.push({ type: 'image', data: {} })
    }
    return {
      ...base,
      message_type: event.message_type,
      message_id: text(event.message_id, 160),
      sender: { nickname: text(event.sender?.nickname), card: text(event.sender?.card) },
      message: message.length ? message : text(event.raw_message, 4000),
    }
  }
}
module.exports = { dispatch, normalize, valid, failure, sdkName, sdkVersion }
