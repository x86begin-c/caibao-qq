'use strict'

// The same single-process client host as the Windows launcher. Stay within
// the dedicated QQ process started by this image. No second login.
process.env.NAPCAT_DISABLE_MULTI_PROCESS = '1'
void import('file:///app/napcat/napcat.mjs').then(() => {
  const { connect, recovery } = require('./caibao-friends.cjs')
  connect(
    () => require('./wrapper.node').NodeIQQNTWrapperSession.getNTWrapperSession('nt_1'),
    recovery(() => require('./wrapper.node').NodeIKernelLoginService.get()),
  )
})
