// Shared operation used by the Windows QQ host and by the optional authenticated
// extension on deployments that support custom NapCat plugins.
// Group search/approval data stays in this process. Only a separate, confirmed
// request may submit an application for the QQ currently using this instance.
const number = /^[1-9]\d{3,15}$/
const inFlight = new Set()
const attempts = new Map()

function active(core, qq) {
  return (
    typeof qq === 'string' &&
    number.test(qq) &&
    String(core?.selfInfo?.uin) === qq &&
    core.selfInfo.online !== false
  )
}

function groupService(core) {
  const api = core?.apis?.GroupApi
  const service = core?.context?.session?.getGroupService?.()
  if (
    typeof api?.searchGroup !== 'function' ||
    typeof api.getGroups !== 'function' ||
    typeof service?.reqToJoinGroup !== 'function'
  )
    return
  return { api, service }
}

async function limit(work, ms) {
  let timer
  try {
    return await Promise.race([
      work,
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error('timeout')), ms)
      }),
    ])
  } finally {
    clearTimeout(timer)
  }
}

async function lookup(driver, api, qq, group) {
  const all = await limit(api.getGroups(false), 6000)
  if (!Array.isArray(all)) return { state: 'unavailable' }
  if (all.some((item) => String(item?.groupCode) === group)) return { state: 'joined' }
  if (!driver.active(qq)) return { state: 'account' }
  const found = await limit(api.searchGroup(group), 6500)
  // NapCat's GroupInfo envelope and the nested SearchGroupInfo can BOTH
  // carry a groupCode. Only the latter has the rule, question and join auth.
  const envelope = found?.data ?? found
  const item = envelope?.searchGroupInfo ?? envelope
  if (envelope?.groupCode != null && String(envelope.groupCode) !== group) return { state: 'not_found' }
  if (String(item?.groupCode ?? '') !== group) return { state: 'not_found' }
  const name = String(item.groupName ?? '').slice(0, 100)
  const option = Number.isInteger(item.groupOption)
    ? item.groupOption
    : typeof item.groupOption === 'string' && /^[1-5]$/.test(item.groupOption)
      ? Number(item.groupOption)
      : 0
  if (option === 3) return { state: 'closed', name }
  if (![1, 2, 4, 5].includes(option)) return { state: 'unknown_rule', name }
  if (Number(item.maxMemberNum) > 0 && Number(item.memberNum) >= Number(item.maxMemberNum)) {
    return { state: 'full', name }
  }
  const question = [4, 5].includes(option) ? String(item.groupQuestion ?? '').trim() : ''
  if (question.length > 500) return { state: 'unknown_rule', name }
  return { state: 'ready', name, option, question, auth: String(item.joinGroupAuth ?? '') }
}

function invoke(service, group, request) {
  // Native bindings may expose Function.length == 0. Only an explicit
  // synchronous arity error permits choosing the other documented signature.
  if (service.reqToJoinGroup.length >= 2) return service.reqToJoinGroup(group, request)
  try {
    return service.reqToJoinGroup(request)
  } catch (error) {
    if (
      service.reqToJoinGroup.length === 0 &&
      /\breqToJoinGroup\b/i.test(String(error?.message)) &&
      /(?:\bneeds?\s+2\s+arguments?\b|\bargc\s*==\s*2\b)/i.test(String(error?.message))
    ) {
      return service.reqToJoinGroup(group, request)
    }
    throw error
  }
}

export async function processGroup(driver, payload, submit) {
  const { qq, group, operation, verification } = payload ?? {}
  if (!driver.active(qq)) return { state: 'account' }
  if (typeof group !== 'string' || !number.test(group) || !Number.isSafeInteger(Number(group))) {
    return { state: 'invalid' }
  }
  if (
    submit &&
    (payload.confirmed !== true ||
      typeof operation !== 'string' ||
      !/^[a-f0-9]{32}$/.test(operation) ||
      typeof verification !== 'string' ||
      [...verification].length > 100 ||
      Buffer.byteLength(verification) > 255)
  ) {
    return { state: 'invalid' }
  }
  const handle = driver.services()
  if (!handle) return { state: 'unsupported' }
  const key = qq + '/' + group
  if (inFlight.has(key)) return { state: 'busy' }
  inFlight.add(key)
  try {
    const info = await lookup(driver, handle.api, qq, group)
    if (!driver.active(qq)) return { state: 'account' }
    const { auth, ...safe } = info
    if (!submit || info.state !== 'ready') return safe
    if (
      info.option !== payload.option ||
      info.question !== payload.question ||
      info.name !== payload.name
    )
      return { state: 'changed' }
    if ([4, 5].includes(info.option) && !verification.trim()) return { state: 'answer_required' }
    if (driver.authorize && !(await driver.authorize(qq, group, operation))) return { state: 'account' }
    if (!driver.active(qq)) return { state: 'account' }
    const now = Date.now()
    for (const [id, expiry] of attempts) if (expiry <= now) attempts.delete(id)
    if (attempts.has(operation)) return { state: 'uncertain' }
    if (attempts.size >= 4096) return { state: 'busy' }
    const request = {
      groupCode: Number(group),
      sourceId: 3,
      sourceSubId: 0,
      applyMsg: verification,
      auth,
      token: '',
      noVerifyAuth: '',
    }
    attempts.set(operation, now + 3600000)
    try {
      const result = await limit(invoke(handle.service, group, request), 15000)
      if (!driver.active(qq)) return { state: 'uncertain' }
      const code = typeof result === 'number' ? result : result?.result
      if (!Number.isSafeInteger(code)) return { state: 'uncertain' }
      if ((result?.errCode ?? 0) !== 0 || (result?.errorCode ?? 0) !== 0) return { state: 'uncertain' }
      // Code 1 has been seen for pending approval as well as generic failures.
      // An ambiguous result must not be displayed as a successful application.
      if (code === 1) {
        const message = String(result?.errMsg ?? '').trim()
        if (
          [2, 5].includes(info.option) &&
          /^(?:(?:申请|请求)已(?:提交|发送)[，,。 ]*)?(?:请)?等待(?:群主或)?管理员(?:审核|验证|同意)[。！!]*$/.test(
            message,
          )
        )
          return { state: 'submitted' }
        return { state: 'uncertain', code }
      }
      if (code !== 0) return { state: 'rejected', code }
      return { state: 'submitted' }
    } catch {
      // Never repeat the write on a rejected Promise, timeout or unknown reply.
      return { state: 'uncertain' }
    }
  } finally {
    inFlight.delete(key)
  }
}

export async function plugin_init(ctx) {
  for (const route of ['inspect', 'apply']) {
    ctx.router.post('/' + route, async (req, res) => {
      let result
      try {
        result = await processGroup(
          {
            active: (qq) => active(ctx.core, qq),
            services: () => groupService(ctx.core),
          },
          req.body,
          route === 'apply',
        )
      } catch {
        // An exception before invoke means no application was sent.
        result = { state: 'unavailable' }
      }
      res.json({
        code: 0,
        data: {
          version: 1,
          qq: String(ctx.core?.selfInfo?.uin ?? ''),
          group: req.body?.group,
          ...result,
        },
      })
    })
  }
}
