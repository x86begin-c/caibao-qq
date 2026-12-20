const { test } = require('node:test')
const assert = require('node:assert/strict')
const { randomBytes } = require('node:crypto')

async function instance() {
  const { plugin_init } = await import('../../scripts/napcat-groups.mjs')
  const handlers = new Map()
  const seen = []
  const calls = []
  const payload = { qq: '12345678', group: '22334455' }
  const info = {
    groupCode: payload.group,
    groupName: '申请测试',
    groupOption: 2,
    memberNum: 10,
    maxMemberNum: 50,
    joinGroupAuth: 'private-key',
    groupAnswer: 'never expose',
  }
  const service = {
    async reqToJoinGroup(request) {
      calls.push(request)
      return { result: 0, errMsg: '' }
    },
  }
  const api = {
    async getGroups(refresh) {
      assert.equal(refresh, false)
      return []
    },
    async searchGroup(groupCode) {
      seen.push(groupCode)
      return { groupCode, searchGroupInfo: info }
    },
  }
  const core = {
    selfInfo: { uin: payload.qq, online: true },
    apis: { GroupApi: api },
    context: { session: { getGroupService: () => service } },
  }
  await plugin_init({ core, router: { post: (name, handler) => handlers.set(name, handler) } })
  assert.deepEqual([...handlers.keys()], ['/inspect', '/apply'])
  async function post(route, body) {
    let reply
    await handlers.get(route)(
      { body },
      {
        json: (r) => {
          reply = r
        },
      },
    )
    assert.equal(reply.code, 0)
    assert.doesNotMatch(JSON.stringify(reply), /private-key|never expose|private-answer|native-secret/)
    return reply.data
  }
  const check = (values = {}) => post('/inspect', { ...payload, ...values })
  const apply = (values = {}) =>
    post('/apply', {
      ...payload,
      name: info.groupName,
      question: '',
      option: 2,
      verification: 'private-answer',
      confirmed: true,
      operation: randomBytes(16).toString('hex'),
      ...values,
    })
  return { apply, check, core, info, api, calls, service, seen }
}

test('real NapCat nested group info wins over its outer groupCode; inspect has no side effects', async () => {
  const { check, apply, calls, seen, info } = await instance()
  const plan = await check()
  assert.equal(plan.state, 'ready')
  assert.equal(plan.option, 2)
  assert.equal(plan.name, info.groupName)
  assert.deepEqual(calls, [])
  assert.equal((await apply()).state, 'submitted')
  assert.deepEqual(seen, ['22334455', '22334455'])
  assert.deepEqual(calls, [
    {
      groupCode: '22334455',
      sourceId: 3,
      sourceSubId: 0,
      applyMsg: 'private-answer',
      auth: 'private-key',
      token: '',
      noVerifyAuth: '',
    },
  ])
})

test('refuse changed rules, missed questions, wrong identity, full group and membership', async () => {
  const { check, apply, calls, core, info, api } = await instance()
  assert.equal((await apply({ confirmed: false })).state, 'invalid')
  assert.equal((await apply({ operation: '' })).state, 'invalid')
  assert.equal((await apply({ qq: '12345679' })).state, 'account')
  assert.equal((await apply({ verification: '中'.repeat(86) })).state, 'invalid')
  assert.equal((await apply({ group: '9999999999999999' })).state, 'invalid')
  assert.equal((await apply({ name: 'stale name' })).state, 'changed')
  info.groupOption = 5
  info.groupQuestion = '问题'
  assert.equal((await check()).question, '问题')
  assert.equal((await apply()).state, 'changed')
  assert.equal((await apply({ option: 5, question: '已改变' })).state, 'changed')
  assert.equal(
    (await apply({ option: 5, question: '问题', verification: ' ' })).state,
    'answer_required',
  )
  info.groupOption = 3
  assert.equal((await apply()).state, 'closed')
  info.groupOption = true
  assert.equal((await apply()).state, 'unknown_rule')
  info.groupOption = 1
  info.memberNum = 50
  assert.equal((await apply()).state, 'full')
  info.groupCode = '77777777'
  assert.equal((await apply()).state, 'not_found')
  api.getGroups = async () => [{ groupCode: '22334455' }]
  assert.equal((await apply()).state, 'joined')
  core.selfInfo.online = false
  assert.equal((await check()).state, 'account')
  assert.deepEqual(calls, [])
})

test('pending/ambiguous and failed replies never count as confirmed membership', async () => {
  const { service, apply } = await instance()
  let count = 0
  for (const [reply, state] of [
    [undefined, 'uncertain'],
    [null, 'uncertain'],
    [false, 'uncertain'],
    [{}, 'uncertain'],
    [{ result: '0' }, 'uncertain'],
    [{ result: 0, errCode: 6 }, 'uncertain'],
    [{ result: 1 }, 'uncertain'],
    [{ result: 1, errMsg: '等待管理员审核' }, 'submitted'],
    [{ result: 3, errMsg: 'native-secret' }, 'rejected'],
    [0, 'submitted'],
  ]) {
    service.reqToJoinGroup = () => {
      count++
      return reply
    }
    assert.equal((await apply()).state, state)
  }
  assert.equal(count, 10)
  service.reqToJoinGroup = async () => {
    count++
    throw new Error('reqToJoinGroup needs 2 arguments native-secret')
  }
  assert.equal((await apply()).state, 'uncertain')
  assert.equal(count, 11)
})

test('one operation only, even for concurrent clicks or a lost result', async () => {
  const { service, apply } = await instance()
  const operation = randomBytes(16).toString('hex')
  let release,
    count = 0
  const blocked = new Promise((resolve) => {
    release = resolve
  })
  service.reqToJoinGroup = async () => {
    count++
    await blocked
    return { result: 0 }
  }
  const first = apply({ operation })
  assert.equal((await apply({ operation })).state, 'busy')
  release()
  assert.equal((await first).state, 'submitted')
  assert.equal((await apply({ operation })).state, 'uncertain')
  assert.equal(count, 1)
})

test('choose native arity conservatively and never retry a network error', async () => {
  const { service, apply, api, core } = await instance()
  let count = 0
  service.reqToJoinGroup = (number, request) => {
    count++
    assert.equal(number, String(request.groupCode))
    return 0
  }
  assert.equal((await apply()).state, 'submitted')
  service.reqToJoinGroup = (...args) => {
    if (args.length !== 2) throw new TypeError('reqToJoinGroup needs 2 arguments')
    count++
    assert.equal(args[0], String(args[1].groupCode))
    return { result: 0 }
  }
  assert.equal((await apply()).state, 'submitted')
  service.reqToJoinGroup = () => {
    count++
    throw new Error('network error')
  }
  assert.equal((await apply()).state, 'uncertain')
  assert.equal(count, 3)
  api.searchGroup = async () => {
    core.selfInfo.uin = '88888888'
    return null
  }
  assert.equal((await apply()).state, 'account')
  assert.equal(count, 3)
  delete service.reqToJoinGroup
  core.selfInfo.uin = '12345678'
  assert.equal((await apply()).state, 'unsupported')
})

test('chat creation uses only verified friends, two phases, matching owner and a one-shot operation', async () => {
  const { processChat } = await import('../../scripts/windows-groups.mjs')
  const packet = {
    qq: '12345678',
    name: '读书会',
    members: ['23456789', '33445566'],
    operation: 'e'.repeat(32),
    confirmed: true,
  }
  let approved = false,
    invert = false,
    online = true,
    owner = packet.qq,
    writes = 0,
    friend = true
  const session = {
    getProfileService: () => ({
      getUidByUin: (_, list) => new Map(list.map((n) => [n, 'uid-' + n])),
      getUinByUid: (_, list) => new Map(list.map((u) => [u, invert ? '99999999' : u.slice(4)])),
    }),
    getBuddyService: () => ({ isBuddy: () => friend }),
    getGroupService: () => ({
      async createGroupWithMembers(name, uids) {
        writes++
        assert.equal(name, packet.name)
        assert.deepEqual(
          uids,
          packet.members.map((n) => 'uid-' + n),
        )
        return { errCode: 0, result: { ownerUin: owner, groupCode: '77889900', sign: 'private-test' } }
      },
    }),
  }
  const driver = {
    session,
    active: () => online,
    authorize: async (qq, group, key, body) => {
      assert.equal(qq, packet.qq)
      assert.equal(group, undefined)
      assert.deepEqual(body, { name: packet.name, members: packet.members })
      return approved
    },
  }
  const run = (data = {}) => processChat(driver, { ...packet, ...data }, true)
  assert.equal((await processChat(driver, packet, false)).state, 'ready')
  assert.equal((await run()).state, 'account')
  approved = true
  for (const members of [[packet.qq, '23456789'], ['23456789'], ['23456789', '23456789']]) {
    assert.equal((await run({ members })).state, 'invalid')
  }
  friend = false
  assert.equal((await run()).state, 'changed')
  friend = true
  invert = true
  assert.equal((await run()).state, 'changed')
  invert = false
  online = false
  assert.equal((await run()).state, 'account')
  online = true
  assert.equal(writes, 0)
  assert.deepEqual(await run(), { state: 'created', group: '77889900' })
  assert.equal((await run()).state, 'uncertain')
  assert.equal(writes, 1)
  owner = '99778855'
  assert.equal((await run({ operation: 'd'.repeat(32) })).state, 'uncertain')
  assert.equal(writes, 2)
})
