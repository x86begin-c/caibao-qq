'use strict'

// The same single-process client host as the Windows launcher. Stay within
// the dedicated QQ process started by this image. No second login.
process.env.NAPCAT_DISABLE_MULTI_PROCESS = '1'
void import('file:///app/napcat/napcat.mjs').then(() => {
  const { connect, recovery } = require('./caibao-friends.cjs')
  const current = () => require('./wrapper.node').NodeIQQNTWrapperSession.getNTWrapperSession('nt_1')
  connect(
    current,
    recovery(() => require('./wrapper.node').NodeIKernelLoginService.get()),
  )
  void import('./windows-groups.mjs').then(({ serveGroups }) => {
    function connectGroups() {
      const socket = require('node:net').createConnection({ path: '/run/caibao-slot/groups.sock' })
      socket.once('connect', () => {
        const lines = serveGroups(current, socket, socket)
        socket.once('close', () => lines.close())
        socket.write('{"groups":1}\n')
      })
      socket.on('error', () => socket.destroy())
      socket.once('close', () => setTimeout(connectGroups, 2000).unref())
    }
    connectGroups()
  })
})
