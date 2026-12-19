import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { createInterface } from 'node:readline'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { once } from 'node:events'
const root = fileURLToPath(new URL('..', import.meta.url))
const py =
  process.env.PYTHON ||
  resolve(root, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
const results = resolve(root, process.env.CAIBAO_TEST_RESULTS || 'scratch/ui-check')
mkdirSync(results, { recursive: true })
const child = spawn(py, ['-u', 'scripts/ui_fixture.py'], {
  cwd: root,
  stdio: ['ignore', 'pipe', 'inherit'],
})
const ready = new Promise((ok, bad) => {
  const timeout = setTimeout(() => bad(Error('UI fixture startup timed out')), 30000)
  createInterface({ input: child.stdout }).on('line', (l) => {
    if (l.startsWith('UI_FIXTURE ')) {
      clearTimeout(timeout)
      ok(JSON.parse(l.slice(11)))
    }
  })
  child.once('exit', (code) => {
    clearTimeout(timeout)
    bad(Error('UI fixture exited ' + code))
  })
})
async function shutdown() {
  if (child.exitCode === null) {
    const stopped = once(child, 'exit')
    child.kill('SIGTERM')
    await stopped.catch(() => {})
  }
}
export { root, results, ready, shutdown }
