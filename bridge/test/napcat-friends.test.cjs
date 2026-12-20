const { test } = require('node:test')
const assert = require('node:assert/strict')
const { createHandler, recovery } = require('../../scripts/linux-qq/friends.cjs')

const inspect = {
  action: 'inspect',
  target: '4123456780',
  qq: '12345678',
  comment: '中文验证',
  id: 'a'.repeat(32),
}
const commit = { ...inspect, action: 'apply', confirmed: true }

test('stalled cold start restores only the opted-in QQ once across reconnects', async () => {
  const calls = []
  const service = {
    getMsfStatus: () => 1,
    getLoginList: async () => ({
      LocalLoginInfoList: [
        { uin: inspect.qq, isQuickLogin: true },
        { uin: inspect.target, isQuickLogin: false },
      ],
    }),
    quickLoginWithUin: async (qq) => {
      calls.push(qq)
      return { result: '0', loginErrorInfo: { errMsg: '' } }
    },
    getQRCodePicture: () => true,
  }
  const restore = recovery(() => service)
  const request = { action: 'restore', id: inspect.id, qq: inspect.qq }
  const handle = createHandler(() => null, restore)
  assert.equal((await handle({ ...request, qq: inspect.target })).state, 'unavailable')
  assert.equal((await handle({ ...request, qq: '55555' })).state, 'unavailable')
  assert.equal((await handle(request)).state, 'requested')
  assert.equal((await createHandler(() => null, restore)(request)).state, 'invalid')
  assert.equal((await handle({ action: 'refresh', id: inspect.id })).state, 'requested')
  service.getMsfStatus = () => 2
  assert.equal((await handle({ action: 'refresh', id: inspect.id })).state, 'unavailable')
  assert.deepEqual(calls, [inspect.qq])
})
function client(override = {}, fn) {
  const state = { calls: [], session: 'slot', settings: 0 }
  state.rows = () => [
    { isInitiator: true, reqTime: String(Math.floor(Date.now() / 1000)), friendUid: 'internal' },
  ]
  state.handle = createHandler(() => ({
    getSessionId: () => state.session,
    getProfileService: () => ({
      getUinByUid: (_tag, [uid]) => new Map([[uid, state.cached]]),
      async getUserDetailInfoByUin(uin) {
        assert.equal(uin, inspect.target)
        return { result: 0, detail: { uin, uid: 'internal', ...state.profile } }
      },
    }),
    getAddBuddyService: () => ({
      addBuddy: state.modern,
      getBuddySetting: async (name, packet) => {
        assert.equal(name, 'Caibao')
        assert.equal(packet.targetInfo.uin, inspect.target)
        assert.equal(packet.targetInfo.uid, state.profile ? undefined : 'internal')
        assert.equal(packet.sourceId, 1)
        assert.equal(packet.sourceSubId, 3)
        state.settings++
        return {
          result: 0,
          rsp: {
            result: 0,
            querySetting: 1,
            targetInfo: { uin: packet.targetInfo.uin, uid: 'internal' },
            ...override,
          },
        }
      },
    }),
    getBuddyService: () => ({
      addKernelBuddyListener(listener) {
        state.listener = listener
        return 'listener'
      },
      removeKernelBuddyListener(id) {
        assert.equal(id, 'listener')
        state.listener = null
      },
      async getBuddyReq() {
        state.listener.onBuddyReqChange({ buddyReqs: state.rows() })
        state.afterRefresh?.(state.listener)
        return { result: state.listResult || 0 }
      },
      reqToAddFriends(...args) {
        state.calls.push(args)
        return fn ? fn(...args) : { result: 0, errMsg: '' }
      },
    }),
  }))
  return state
}

test('read-only stranger lookup and one confirmed request, preserving unsigned QQ number', async () => {
  const { calls, handle } = client()
  const preview = await handle(inspect)
  assert.deepEqual(preview, { state: 'ready', rule: 1 })
  assert.equal(calls.length, 0)
  assert.equal((await handle(commit)).state, 'submitted')
  assert.equal((await handle(commit)).state, 'changed')
  assert.equal(calls.length, 1)
  assert.equal(calls[0][0].buddyUin, inspect.target)
  assert.equal(calls[0][0].buddyUid, 'internal')
  assert.equal(calls[0][0].verifyInfo, inspect.comment)
  assert.equal(calls[0][0].answer, inspect.comment)
  assert.equal(calls[0][0].addFriendSetting, 1)
})

test('question, refusal, unavailable settings and mismatched identities never dispatch', async () => {
  for (const [info, reason] of [
    [{ querySetting: 99 }, 'closed'],
    [{ querySetting: 2 }, 'question'],
    [{ querySetting: 3 }, 'question'],
    [{ querySetting: 4 }, 'rule'],
    [{ errorCode: 101 }, 'lookup'],
    [{ targetInfo: { uin: 12345 } }, 'mismatch'],
    [{ targetInfo: { uin: inspect.target, uid: 'wrong' } }, 'mismatch'],
    [{ question: ['测试问题'] }, 'question'],
  ]) {
    const { handle, calls } = client(info)
    assert.equal((await handle(inspect)).state, reason)
    assert.equal((await handle(commit)).state, 'changed')
    assert.equal(calls.length, 0)
  }
})

test('account, operation, validation message and confirmation are bound to one selection', async () => {
  const state = client()
  for (const change of [
    { target: inspect.qq },
    { comment: '中'.repeat(86) },
    { target: '4294967296' },
    { id: 'x' },
  ])
    assert.equal((await state.handle({ ...inspect, ...change })).state, 'invalid')
  assert.equal(state.settings, 0)
  for (const change of [
    { confirmed: false },
    { qq: '23456789' },
    { id: 'b'.repeat(32) },
    { target: '23456789' },
  ]) {
    await state.handle(inspect)
    assert.equal((await state.handle({ ...commit, ...change })).state, 'changed')
    assert.equal((await state.handle(commit)).state, 'changed')
  }
  await state.handle(inspect)
  state.session = 'different'
  assert.equal((await state.handle(commit)).state, 'changed')
  assert.equal(state.calls.length, 0)
})

test('refused, lost, contradictory and unrecognized replies do not yield success or replay', async () => {
  for (const [fn, state] of [
    [() => ({ result: 9, errMsg: 'sensitive' }), 'rejected'],
    [() => ({ result: 0, errorCode: 10 }), 'rejected'],
    [() => ({}), 'uncertain'],
    [() => ({ result: 0, errMsg: 'sensitive' }), 'uncertain'],
    [
      async () => {
        throw Error('needs 2 arguments')
      },
      'uncertain',
    ],
    [
      () => {
        throw Error('timeout')
      },
      'uncertain',
    ],
  ]) {
    const { handle, calls } = client({}, fn)
    await handle(inspect)
    const result = await handle(commit)
    assert.equal(result.state, state)
    assert.doesNotMatch(JSON.stringify(result), /sensitive/)
    await handle(commit)
    assert.equal(calls.length, 1)
  }
})

test('masked identifiers stay private and number search uses one target-bound request', async () => {
  for (const [response, expected] of [
    [{ result: 0, targetInfo: { uin: inspect.target } }, 'submitted'],
    [{ result: 0, targetInfo: { uin: '12345678' } }, 'uncertain'],
    [{ result: 0, errorCode: 5 }, 'rejected'],
    [null, 'uncertain'],
  ]) {
    const c = client({ targetInfo: { uin: inspect.target, uid: 'u_***' } })
    c.profile = { uid: 'u_***' }
    c.cached = inspect.target
    let writes = 0
    c.modern = async (source, data, context) => {
      writes++
      assert.equal(source, '1-3')
      assert.deepEqual(data.targetInfo, { uin: inspect.target })
      assert.equal(data.answer, inspect.comment)
      assert.equal(data.addFriendSetting, 1)
      assert.ok(context instanceof Uint8Array)
      return { result: 0, rsp: response }
    }
    assert.equal((await c.handle(inspect)).state, 'ready')
    assert.equal((await c.handle(commit)).state, expected)
    assert.equal((await c.handle(commit)).state, 'changed')
    assert.equal(writes, 1)
    assert.equal(c.calls.length, 0)
  }
})

test('a correlated acknowledgement alone cannot confirm the outbound list', async () => {
  const c = client({ targetInfo: { uin: inspect.target } })
  c.profile = { uid: '' }
  c.modern = async () => ({ result: 0, rsp: { result: 0, targetInfo: { uin: inspect.target } } })
  assert.equal((await c.handle(inspect)).state, 'ready')
  assert.equal((await c.handle(commit)).state, 'ack_only')
  assert.equal(c.calls.length, 0)
})

test('missing or mismatched profile blocks even the settings lookup', async () => {
  for (const profile of [{ uin: '' }, { uin: '-171510516' }, { uin: '123456' }]) {
    const c = client()
    c.profile = profile
    assert.notEqual((await c.handle(inspect)).state, 'ready')
    assert.equal((await c.handle(commit)).state, 'changed')
    assert.equal(c.settings, 0)
    assert.equal(c.calls.length, 0)
  }
})

test('success code alone, old records and incoming requests cannot confirm a send', async () => {
  for (const change of [
    { isInitiator: false },
    { friendUid: 'wrong' },
    { reqTime: '12345' },
    { reqTime: Date.now() + 180000 },
    { reqTime: 'unknown' },
  ]) {
    const c = client()
    const row = c.rows()[0]
    c.rows = () => [{ ...row, ...change }]
    await c.handle(inspect)
    assert.deepEqual(await c.handle(commit), { state: 'reqTime' in change ? 'outside' : 'missing' })
    assert.equal((await c.handle(commit)).state, 'changed')
    assert.equal(c.calls.length, 1)
    assert.equal(c.listener, null)
  }
})

test('verification is surfaced without relaying a URL, receipts are read-only', async () => {
  const c = client({}, () => {
    c.listener.onAddBuddyNeedVerify({ url: 'private' })
    return { result: 0 }
  })
  await c.handle(inspect)
  assert.deepEqual(await c.handle(commit), { state: 'verification' })
  const receipt = { ...inspect, action: 'receipt', since: Math.floor(Date.now() / 1000) }
  c.rows = () => [{ isInitiator: true, friendUid: 'internal', reqTime: Date.now() }]
  assert.deepEqual(await c.handle(receipt), { state: 'outgoing' })
  assert.equal((await c.handle({ ...receipt, since: -1 })).state, 'invalid')
  c.rows = () => []
  assert.deepEqual(await c.handle(receipt), { state: 'missing' })
  assert.equal(c.calls.length, 1)
  assert.equal(c.listener, null)
})

test('a partial notification is not the final refresh and never triggers a second send', async () => {
  const c = client()
  const rows = c.rows()
  c.rows = () => []
  c.afterRefresh = (listener) => setTimeout(() => listener.onBuddyReqChange({ buddyReqs: rows }), 30)
  await c.handle(inspect)
  assert.equal((await c.handle(commit)).state, 'submitted')
  assert.equal(c.calls.length, 1)
  assert.equal(c.listener, null)
})

test('a numeric placeholder can only be matched via a verified local contact mapping', async () => {
  const c = client()
  c.profile = { uid: 'u_***' }
  const since = Math.floor(Date.now() / 1000)
  const query = { ...inspect, action: 'receipt', since }
  c.rows = () => [{ isInitiator: true, friendUin: '0', friendUid: 'local', reqTime: since }]
  assert.deepEqual(await c.handle(query), { state: 'unmatched' })
  c.cached = inspect.target
  assert.deepEqual(await c.handle(query), { state: 'outgoing' })
  c.rows = () => [{ isInitiator: true, friendUin: '12345678', friendUid: 'local', reqTime: since }]
  assert.deepEqual(await c.handle(query), { state: 'missing' })
  assert.equal(c.calls.length, 0)
})

test('old, overlapping and flagged records never establish this application', async () => {
  const c = client()
  const since = Math.floor(Date.now() / 1000)
  const query = { ...inspect, action: 'receipt', since, previous: since - 600 }
  const row = { isInitiator: true, friendUid: 'internal', reqTime: since }
  c.rows = () => [{ ...row, reqTime: query.previous }]
  assert.deepEqual(await c.handle(query), { state: 'earlier' })
  c.rows = () => [row]
  assert.deepEqual(await c.handle({ ...query, previous: since - 45 }), { state: 'overlap' })
  assert.deepEqual(await c.handle({ ...query, previous: since }), { state: 'invalid' })
  c.rows = () => [row, { ...row, isDoubt: true }]
  assert.deepEqual(await c.handle(query), { state: 'flagged' })
  c.rows = () => [{ ...row, isDecide: true, isAgreed: false, isBuddy: false }]
  assert.deepEqual(await c.handle(query), { state: 'declined' })
  c.rows = () => []
  c.listResult = 19
  assert.deepEqual(await c.handle(query), { state: 'unavailable' })
  assert.equal(c.calls.length, 0)
  assert.equal(c.listener, null)
})

test('a verification payload wins over a zero response without disclosing its contents', async () => {
  for (const bytes of [new Uint8Array([1]), new Uint8Array()]) {
    const c = client()
    let count = 0
    c.modern = async () => {
      count++
      return { result: 0, rsp: { result: 0, targetInfo: { uin: inspect.target }, verify: bytes } }
    }
    await c.handle(inspect)
    assert.deepEqual(await c.handle(commit), { state: bytes.length ? 'verify_info' : 'submitted' })
    assert.equal((await c.handle(commit)).state, 'changed')
    assert.equal(count, 1)
    assert.equal(c.listener, null)
  }
})
