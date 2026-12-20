// The browser suite uses the production Windows host or plugin against a local QQ stub.
// No socket, real account or third-party SDK is used by this process.
const { readFileSync, appendFileSync } = require('node:fs')
const assert = require('node:assert/strict')
async function run() {
  const native = process.argv[2] === '--native'
  const { plugin_init } = await import('../scripts/napcat-groups.mjs')
  const handlers = new Map()
  const writes = []
  const service = {
    async createGroupWithMembers(name, members) {
      assert.equal(name, '读书讨论')
      assert.deepEqual(members, ['uid-23456789', 'uid-22334455'])
      appendFileSync(process.argv[3], JSON.stringify({ created: name, count: members.length }) + '\n')
      return { errCode: 0, result: { ownerUin: '12345678', groupCode: '22336688' } }
    },
    async reqToJoinGroup(request) {
      assert.equal(typeof request.groupCode, 'string')
      assert.equal(request.auth, 'test-private-' + request.groupCode)
      writes.push({ group: String(request.groupCode), message: request.applyMsg })
      if (native) {
        await new Promise((resolve) => setTimeout(resolve, 800))
        appendFileSync(process.argv[3], JSON.stringify(writes.at(-1)) + '\n')
      }
      return { result: 0, errMsg: '' }
    },
  }
  const groups = {
    22334455: { groupName: '研发交流小组', groupOption: 2 },
    22334456: { groupName: '周末读书会', groupOption: 5, groupQuestion: '最近在读哪一本书？' },
    22334457: { groupName: '设计分享会', groupOption: 1, memberNum: 200, maxMemberNum: 200 },
    22334458: { groupName: '同城摄影交流', groupOption: 1 },
  }
  const GroupApi = {
    async getGroups() {
      return []
    },
    async searchGroup(groupCode) {
      assert.ok(Object.hasOwn(groups, groupCode))
      return {
        groupCode,
        searchGroupInfo: { groupCode, ...groups[groupCode], joinGroupAuth: 'test-private-' + groupCode },
      }
    },
  }
  if (native) {
    const { serveGroups } = await import('../scripts/windows-groups.mjs')
    let groupListener, searchListener
    const session = {
      getBuddyService() {
        return { isBuddy: (uid) => ['uid-23456789', 'uid-22334455'].includes(uid) }
      },
      getProfileService() {
        return {
          getUidByUin: (_, list) => new Map(list.map((q) => [q, 'uid-' + q])),
          getUinByUid: (_, list) => new Map(list.map((u) => [u, u.slice(4)])),
        }
      },
      getGroupService() {
        return {
          ...service,
          addKernelGroupListener(listener) {
            groupListener = listener
          },
          async getGroupList(refresh) {
            assert.equal(refresh, false)
            queueMicrotask(() => groupListener.onGroupListUpdate(1, []))
            return { result: 0 }
          },
        }
      },
      getSearchService() {
        return {
          addKernelSearchListener(listener) {
            searchListener = listener
          },
          async searchGroup({ keyWords }) {
            const found = await GroupApi.searchGroup(keyWords)
            queueMicrotask(() =>
              searchListener.onSearchGroupResult({
                keyWord: keyWords,
                groupInfos: [found],
                errorCode: 0,
                isEnd: true,
              }),
            )
            return { result: 0 }
          },
        }
      },
    }
    console.log('isolated startup output')
    serveGroups(() => session)
    return
  }
  const { route, body } = JSON.parse(readFileSync(0, 'utf8'))
  await plugin_init({
    core: {
      selfInfo: { online: true, uin: '12345678' },
      apis: { GroupApi },
      context: { session: { getGroupService: () => service } },
    },
    router: { post: (name, handler) => handlers.set(name, handler) },
  })
  let response
  await handlers.get('/' + route)(
    { body },
    {
      json: (value) => {
        response = value
      },
    },
  )
  assert.equal(response.code, 0)
  assert.ok(!JSON.stringify(response).includes('test-private-'))
  process.stdout.write(JSON.stringify({ data: response.data, writes }))
}
run().catch((err) => {
  console.error(err)
  process.exitCode = 1
})
