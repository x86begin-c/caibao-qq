// Local Windows QQ host. Both the normal login/OneBot entry and the native
// group client run inside the launcher-owned Node process. No public socket,
// changes to third-party files, plugin registration or QQ credentials.
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { createInterface } from 'node:readline'
import { processGroup } from './napcat-groups.mjs'

const localRequire = createRequire(import.meta.url)
const idPattern = /^[a-f0-9]{32}$/
const number = /^[1-9]\d{3,15}$/

// The QQ SDK reports the result of these read operations via listeners.
// Keep just one pair of listeners per client and ignore unrelated events.
function listener(service, register, eventName, decode) {
  let receive
  const callbacks = new Proxy(Object.create(null), {
    get(_, name) {
      if (name === 'then' || typeof name !== 'string') return undefined
      if (name !== eventName) return () => {}
      return (...args) => receive?.(args)
    },
  })
  service[register](callbacks)
  return async (call, target) => {
    if (receive) throw new Error('read busy')
    let timer
    try {
      const event = new Promise((done) => {
        receive = (args) => {
          const result = decode(args, target)
          if (result !== undefined) done(result)
        }
      })
      const reply = Promise.resolve()
        .then(call)
        .then((res) => {
          if (res?.result != null && res.result !== 0) throw new Error('read failed')
          return event
        })
      return await Promise.race([
        reply,
        new Promise((_, fail) => {
          timer = setTimeout(() => fail(new Error('read timeout')), 5500)
        }),
      ])
    } finally {
      clearTimeout(timer)
      receive = undefined
    }
  }
}

export function nativeServices(session) {
  const service = session?.getGroupService?.()
  const search = session?.getSearchService?.()
  if (
    typeof service?.getGroupList !== 'function' ||
    typeof service.reqToJoinGroup !== 'function' ||
    typeof service.addKernelGroupListener !== 'function' ||
    typeof search?.searchGroup !== 'function' ||
    typeof search.addKernelSearchListener !== 'function'
  )
    return undefined
  const groups = listener(service, 'addKernelGroupListener', 'onGroupListUpdate', (args) => {
    // onGroupListUpdate(updateType, groupList)
    return Array.isArray(args[1]) ? args[1] : Array.isArray(args[0]) ? args[0] : undefined
  })
  const find = listener(search, 'addKernelSearchListener', 'onSearchGroupResult', ([result], group) => {
    if (result?.keyWord && String(result.keyWord) !== group) return
    if (!Array.isArray(result?.groupInfos) || result.errorCode) return
    const match = result.groupInfos.find((g) => String(g?.groupCode) === group)
    if (match) return match
    if (result.isEnd && String(result.keyWord) === group) return null
  })
  const api = {
    getGroups: () => groups(() => service.getGroupList(false)),
    searchGroup: (group) =>
      find(
        () =>
          search.searchGroup({
            keyWords: group,
            groupNum: 25,
            exactSearch: false,
            penetrate: '',
          }),
        group,
      ),
  }
  return { service, api }
}

export function serveGroups(openSession, input = process.stdin, output = process.stdout) {
  const lines = createInterface({ input, crlfDelay: Infinity, terminal: false })
  let handle, activeId, pending
  const write = (id, frame) => output.write('\n\x1eCBG1:' + JSON.stringify({ id, ...frame }) + '\n')
  function authorize(qq, group, operation) {
    // Ask the parent to revalidate the session, QQ and exact ticket after search.
    return new Promise((done) => {
      const timer = setTimeout(() => {
        pending = undefined
        done(false)
      }, 6500)
      pending = (frame) => {
        clearTimeout(timer)
        pending = undefined
        done(
          frame?.approved === true &&
            frame.qq === qq &&
            frame.group === group &&
            frame.operation === operation,
        )
      }
      write(activeId, { stage: 'verify', qq, group, operation })
    })
  }
  async function execute(id, action, identity, packet) {
    let result
    try {
      if (!number.test(identity) || typeof identity !== 'string' || packet?.qq !== identity)
        result = { state: 'account' }
      else
        result = await processGroup(
          {
            active: (qq) => qq === identity && activeId === id,
            services: () => (handle ??= nativeServices(openSession())),
            authorize,
          },
          packet,
          action === 'apply',
        )
    } catch {
      result = { state: 'unavailable' }
    }
    if (activeId === id) {
      activeId = undefined
      write(id, { stage: 'result', data: { version: 1, qq: identity, group: packet?.group, ...result } })
    }
  }
  lines.on('line', (line) => {
    if (line.length > 16384) return
    let frame
    try {
      frame = JSON.parse(line)
    } catch {
      return
    }
    if (typeof frame?.id !== 'string' || !idPattern.test(frame.id)) return
    if (frame.action === 'verify') {
      if (frame.id === activeId) pending?.(frame)
      return
    }
    if (!['inspect', 'apply'].includes(frame.action)) return
    if (activeId) {
      write(frame.id, {
        stage: 'result',
        data: { version: 1, qq: frame.identity, group: frame.packet?.group, state: 'busy' },
      })
      return
    }
    activeId = frame.id
    void execute(activeId, frame.action, frame.identity, frame.packet)
  })
  lines.once('close', () => {
    activeId = undefined
    pending?.(null)
  })
  return lines
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const root = process.cwd()
  // The launcher's verified Windows Node distribution supplies this entry.
  // Its single-process option lets the client SDK use the same signed-in QQ
  // instance. This host never starts a second login or reads session files.
  process.env.NAPCAT_DISABLE_MULTI_PROCESS = '1'
  localRequire(resolve(root, 'index.js'))
  serveGroups(() => {
    const sdk = localRequire(resolve(root, 'wrapper.node'))
    return sdk.NodeIQQNTWrapperSession.getNTWrapperSession('nt_1')
  })
}
