import { onMounted, onBeforeUnmount, nextTick, shallowRef, watch } from 'vue'
import { warn, type Row } from './state'

/** Snapshots contain only editable fields. Vue Flow's live graph also contains
 * element references and measured sizes, which must never enter the history. */
export function useFlowHistory<T extends { nodes: Row[]; active: string }>(
  snapshot: () => T,
  apply: (state: T) => void,
  locked: () => boolean,
) {
  const undo = shallowRef<T[]>([]),
    redo = shallowRef<T[]>([])
  const signature = (value: T) =>
    JSON.stringify(value, (k, v) => (k === 'image' || k === 'active' ? undefined : v))
  const same = (a: T, b: T) =>
    signature(a) === signature(b) && a.nodes.every((n, i) => n.image === b.nodes[i].image)
  let last = snapshot(),
    previousField: Element | null = null,
    changedAt = 0,
    dragging = false
  let restoring = false
  const max = 36
  function remember(value: T) {
    if (restoring || dragging) return
    if (!same(value, last)) {
      const field = document.activeElement?.matches('textarea,input[type=text]')
        ? document.activeElement
        : null
      const time = performance.now()
      if (!field || field !== previousField || time - changedAt > 550)
        undo.value = [...undo.value.slice(1 - max), last]
      changedAt = time
      previousField = field
      redo.value = []
    }
    last = value
  }
  watch(snapshot, remember)
  function drag(start: boolean) {
    dragging = start
    previousField = null
    if (!start) remember(snapshot())
  }
  async function travel(forward = false) {
    if (locked() || dragging || restoring) return
    const from = forward ? redo : undo,
      to = forward ? undo : redo
    const destination = from.value.at(-1)
    if (!destination) return
    restoring = true
    previousField = null
    from.value = from.value.slice(0, -1)
    to.value = [...to.value, last]
    try {
      apply(destination)
      await nextTick()
      last = snapshot()
    } finally {
      restoring = false
    }
  }
  function key(event: KeyboardEvent) {
    if (!(event.metaKey || event.ctrlKey) || event.altKey || event.isComposing || event.defaultPrevented)
      return
    if ((event.target as HTMLElement)?.closest?.('input,textarea,[contenteditable=true]')) return
    const key = event.key.toLowerCase()
    if (key !== 'z' && key !== 'y') return
    if (
      Array.from(document.querySelectorAll<HTMLElement>('.el-overlay,.el-message-box')).some(
        (el) => el.offsetWidth,
      )
    )
      return
    event.preventDefault()
    travel(key === 'y' || event.shiftKey)
  }
  onMounted(() => window.addEventListener('keydown', key))
  onBeforeUnmount(() => window.removeEventListener('keydown', key))
  return { undo, redo, travel, drag }
}

/** Topological columns keep shared destinations beyond every incoming branch.
 * Do not partially move a graph with a cycle. All 40 nodes fit the server's coordinate bounds. */
export function arrangeGraph(
  nodes: { id: string; position: { x: number; y: number } }[],
  edges: { source: string; target: string; sourceHandle?: string | null }[],
) {
  const links = new Map(nodes.map((n) => [n.id, [] as string[]]))
  const inputs = new Map(nodes.map((n) => [n.id, 0]))
  for (const edge of edges) {
    if (!inputs.has(edge.target) || !links.has(edge.source)) return warn('请先修复缺少端点的连线')
    if (edge.sourceHandle === 'yes') links.get(edge.source)!.unshift(edge.target)
    else links.get(edge.source)!.push(edge.target)
    inputs.set(edge.target, 1 + inputs.get(edge.target)!)
  }
  let queue = nodes.filter((n) => inputs.get(n.id) === 0).map((n) => n.id)
  const columns: string[][] = []
  while (queue.length) {
    columns.push(queue)
    const next: string[] = []
    for (const source of queue) {
      for (const target of links.get(source)!) {
        const count = inputs.get(target)! - 1
        inputs.set(target, count)
        if (!count) next.push(target)
      }
    }
    queue = next
  }
  if (columns.flat().length !== nodes.length) return warn('检测到循环连线，先移除循环再排列')
  for (const [col, ids] of columns.entries()) {
    for (const [row, id] of ids.entries()) {
      const node = nodes.find((n) => n.id === id)!
      node.position = {
        x: (col - (columns.length - 1) / 2) * 276,
        y: (row - (ids.length - 1) / 2) * 156,
      }
    }
  }
}
