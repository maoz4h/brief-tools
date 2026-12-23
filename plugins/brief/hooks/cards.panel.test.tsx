import { expect, test } from 'claude-code/testing'
import { IDLE_LINES } from './open-questions'

const STRIP = { plugin: 'brief', component: 'AbovePrompt', props: { hasSurvey: false }, surface: 'desktop' } as never
const panel = (surface: string, placement = 'dock') => ({
  plugin: 'brief', component: 'Pane', requestId: 'cards', surface,
  props: { title: 'Cards', isFocused: false, bodyColumns: 40, placement, scroll: { offset: 0, bodyRows: 20 }, view: {} },
}) as never
const LIST = '/home/dana/.local/state/brief/open-questions.json'
const CARDS = '/home/dana/.local/state/brief/open-questions-cards.json'
const THREE = JSON.stringify([
  { q: 'Merge it?', answers: ['Merge', 'Not yet'], src: 'pr:https://example.com/1' },
  { q: 'Go?', answers: ['Yes', 'No'] },
  { q: 'Later on?' },
])
const CHECKED = JSON.stringify({ date: '2026-12-24', labels: { header: 'Morning answers', none: 'None' }, cards: [
  { n: 1, tag: 'Shipped', kind: 'info', title: 'A new page', answers: ['Got it'] },
  { n: 2, tag: 'Events', kind: 'pick', title: 'Which?', options: ['Concert', 'Fair', 'Play'] },
] })

/** The engine beneath, from memory. `isPlaced`: whether the panel can be drawn. */
function world(on: any, files: Record<string, string>, opt: { isPlaced?: boolean; draft?: string; isFilled?: boolean; store?: Record<string, unknown> } = {}) {
  const seen = { fills: [] as { text: string; mode?: string }[], sent: [] as string[], opened: 0, closed: 0, tools: [] as string[], toasts: 0 }
  const store = opt.store ?? {}
  const path = (e: any) => String(e.path ?? '')
  on('clock.now', () => ({ value: 1_000_000 }))
  on('clock.every', () => ({ value: undefined }))
  on('env.get', (_: unknown, e: any) => ({ value: JSON.stringify(e).includes('HOME') ? '/home/dana' : undefined }))
  on('fs.exists', (_: unknown, e: any) => ({ value: path(e) in files }))
  on('fs.read', (_: unknown, e: any) => {
    if (!(path(e) in files)) throw new Error('no such file')
    return { value: files[path(e)] }
  })
  on('fs.write', (_: unknown, e: any) => { files[path(e)] = e.text; return { value: undefined } })
  on('fs.rename', (_: unknown, e: any) => { files[e.to] = files[e.from]!; delete files[e.from]; return { value: undefined } })
  on('session.id', () => ({ value: 's1' }))
  on('fs.remove', (_: unknown, e: any) => { delete files[path(e)]; return { value: undefined } })
  on('store.get', (_: unknown, e: any) => ({ value: store[e.key] }))
  on('store.set', (_: unknown, e: any) => { store[e.key] = e.value; return { value: undefined } })
  on('tool.register', (_: unknown, e: any) => { seen.tools.push(e.name); return { value: { tool: `mcp__brief__${e.name}` } } })
  on('prompt.read', () => ({ value: { text: opt.draft ?? '', cursor: 0 } }))
  on('prompt.fill', (_: unknown, e: any) => { seen.fills.push({ text: e.text, mode: e.mode }); return { isFilled: opt.isFilled ?? true } })
  on('prompt.submit', (_: unknown, e: any) => { seen.sent.push(e.text); return { text: e.text } })
  on('ui.open', () => { seen.opened++; return { value: opt.isPlaced === false ? { isPlaced: false, reason: 'none' } : { isPlaced: true } } })
  on('ui.close', () => { seen.closed++; return { value: undefined } })
  on('ui.toast', () => { seen.toasts++; return { value: undefined } })
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  return seen
}
const start = ($: any) => $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
const has = async (ui: any, text: RegExp) => (await ui.find({ type: 'Text', text })) !== undefined
// The host draws Progress as boxes and a Text with its figure.
const bar = async (ui: any) => (await ui.find({ type: 'Text', text: /\d+ of \d+ answered/ }))?.text.match(/\d+ of \d+ answered/)?.[0]
const greens = async (ui: any) => (await ui.findAll({ type: 'Box' })).filter((b: any) => b.props.backgroundColor === '#C9F2D0').map((b: any) => b.text)

for (const surface of ['desktop', 'terminal'] as const) {
  test(`the cards button opens the panel with no model call, and the end only fills the message box (${surface})`, async ($, on) => {
    const seen = world(on, { [LIST]: THREE })
    await start($)
    const strip = await $.ui.mount(STRIP)
    await strip.press({ key: 'cards' })
    expect([seen.opened, seen.sent.length]).toEqual([1, 0])
    const ui = await $.ui.mount(panel(surface))
    expect(await bar(ui)).toBe('0 of 3 answered')
    expect(await has(ui, /1\. Merge it\?/)).toBe(true)
    expect(await has(ui, /2\. Go\?/)).toBe(false) // one at a time
    await ui.press({ key: 'a0' })
    expect(await bar(ui)).toBe('1 of 3 answered')
    await ui.input({ key: 'note2', text: 'only on\nSunday' } as never)
    await ui.press({ key: 'skip' })
    expect(await bar(ui)).toBe('2 of 3 answered')
    expect(await has(ui, /Your answers/)).toBe(true)
    await ui.press({ key: 'send' })
    expect(seen.fills).toEqual([{ text: 'Merge it? — Merge\nGo? — only on Sunday\n', mode: 'append' }])
    expect([seen.closed, seen.sent.length]).toEqual([1, 0])
    expect(await greens(strip)).toEqual(['Merge']) // the strip shows what was answered
    await ui.unmount()
    await strip.unmount()
  })
}

test('Back shows the pressed answer in green; Skip there keeps it', async ($, on) => {
  world(on, { [LIST]: THREE })
  await start($)
  const strip = await $.ui.mount(STRIP)
  await strip.press({ key: 'cards' })
  const ui = await $.ui.mount(panel('desktop'))
  expect(await ui.find({ key: 'back' })).toBeUndefined()
  await ui.press({ key: 'a1' })
  await ui.press({ key: 'back' })
  expect(await greens(ui)).toEqual(['Not yet'])
  await ui.press({ key: 'skip' })
  expect(await bar(ui)).toBe('1 of 3 answered')
  expect(await has(ui, /2\. Go\?/)).toBe(true)
  await ui.press({ key: 'back' })
  await ui.press({ key: 'a0' }) // another answer takes its place
  await ui.press({ key: 'back' })
  expect(await greens(ui)).toEqual(['Merge'])
  await ui.unmount()
  await strip.unmount()
})

test('with every card skipped there is nothing to put in the message', async ($, on) => {
  world(on, { [LIST]: THREE })
  await start($)
  const strip = await $.ui.mount(STRIP)
  await strip.press({ key: 'cards' })
  const ui = await $.ui.mount(panel('desktop'))
  for (let i = 0; i < 3; i++) await ui.press({ key: 'skip' })
  expect(await has(ui, /Your answers/)).toBe(true)
  expect(await ui.find({ key: 'send' })).toBeUndefined()
  await ui.press({ key: 'sum2' }) // a line of the summary goes back to its card
  expect(await has(ui, /2\. Go\?/)).toBe(true)
  await ui.unmount()
  await strip.unmount()
})

test('closed halfway, the panel opens again where it stopped', async ($, on) => {
  world(on, { [LIST]: THREE })
  await start($)
  const strip = await $.ui.mount(STRIP)
  await strip.press({ key: 'cards' })
  const ui = await $.ui.mount(panel('desktop'))
  await ui.press({ key: 'a0' })
  await strip.press({ key: 'cards' })
  expect(await bar(ui)).toBe('1 of 3 answered')
  expect(await has(ui, /2\. Go\?/)).toBe(true)
  await ui.unmount()
  await strip.unmount()
})

test('a message box that takes nothing keeps the panel and its answers', async ($, on) => {
  const seen = world(on, { [LIST]: '[{"q":"Go?"}]' }, { isFilled: false })
  await start($)
  const strip = await $.ui.mount(STRIP)
  await strip.press({ key: 'cards' })
  const ui = await $.ui.mount(panel('desktop'))
  await ui.press({ key: 'a0' })
  await ui.press({ key: 'send' })
  expect([seen.closed, seen.toasts]).toEqual([0, 1])
  expect(await bar(ui)).toBe('1 of 1 answered')
  await ui.unmount()
  await strip.unmount()
})

test('where the panel cannot be drawn it is closed, and twelve presses send one request', async ($, on) => {
  const seen = world(on, { [LIST]: THREE }, { isPlaced: false })
  await start($)
  const strip = await $.ui.mount(STRIP)
  for (let i = 0; i < 12; i++) await strip.press({ key: 'cards' })
  expect(seen.sent).toEqual(['Show my open questions as cards (from the strip).'])
  expect([seen.opened, seen.closed]).toEqual([1, 1])
  await strip.unmount()
})

test('show_cards draws the checked cards once and answers in Morning\'s form', async ($, on) => {
  const files: Record<string, string> = { [LIST]: '[]', [CARDS]: CHECKED }
  const seen = world(on, files, { draft: 'hi' })
  await start($)
  expect(seen.tools).toEqual(['show_cards'])
  const call = async () => JSON.stringify(await $.tool.call({ tool: 'mcp__brief__show_cards' } as never))
  expect(await call()).toContain('Shown: 2 cards.')
  expect(CARDS in files).toBe(false)
  const ui = await $.ui.mount(panel('desktop'))
  await ui.press({ key: 'a0' })
  await ui.press({ key: 'add' }) // nothing ticked: nothing happens
  expect(await bar(ui)).toBe('1 of 2 answered')
  await ui.press({ key: 'a2' })
  await ui.press({ key: 'a0' })
  await ui.press({ key: 'add' })
  await ui.press({ key: 'back' })
  expect((await ui.find({ key: 'add' }))?.text ?? '').toContain('(2)') // the ticks come back with the card
  await ui.press({ key: 'skip' })
  await ui.press({ key: 'send' })
  expect(seen.fills[0]?.text).toBe('\nMorning answers 2026-12-24:\n1. [Shipped] A new page — Got it\n2. [Events] Which? — Concert | Play\n')
  expect(await call()).toContain('Not shown')
  await ui.unmount()
})

test('show_cards says so when the panel cannot be drawn', async ($, on) => {
  world(on, { [LIST]: '[]', [CARDS]: CHECKED }, { isPlaced: false })
  await start($)
  expect(JSON.stringify(await $.tool.call({ tool: 'mcp__brief__show_cards' } as never))).toContain('Not shown')
})

/** Types `text` in a chat, with the strip drawn on `surface` (null: not drawn). What is left on the list, and the marks made. */
async function typeIn($: any, on: any, list: string, text: string, surface: string | null = 'desktop') {
  const files = { [LIST]: list }
  const seen = world(on, files)
  const marks: unknown[] = []
  on('state.set', (_: unknown, e: any, next: any) => { if (e.key === 'picks' && e.value?.length) marks.push(e.value); return next(e) })
  await start($)
  const strip = surface ? await $.ui.mount({ ...(STRIP as any), surface }) : null
  await $.prompt.submit({ text, origin: { kind: 'composer' } })
  await strip?.unmount()
  return { left: JSON.parse(files[LIST]!).map((x: any) => x.q), marks, sent: seen.sent }
}
const ONE = '[{"q":"Merge it?","answers":["Merge","Not now"],"src":"hq:1"}]'

test('typing the only question\'s answer counts as pressing it, and the message goes on unchanged', async ($, on) => {
  const r = await typeIn($, on, ONE, ' Merge\n')
  expect(r.left).toEqual([])
  expect(r.marks).toEqual([[{ q: 'Merge it?', answer: 'Merge' }]])
  expect(r.sent).toEqual([' Merge\n'])
})

test('with two questions a typed answer clears neither', async ($, on) => {
  const r = await typeIn($, on, '[{"q":"Merge it?","src":"hq:1"},{"q":"Go?","src":"hq:2"}]', 'Yes')
  expect([r.left, r.marks]).toEqual([['Merge it?', 'Go?'], []])
})

test('longer text that starts with the answer clears nothing', async ($, on) => {
  const r = await typeIn($, on, ONE, 'Merge the other one first')
  expect([r.left, r.marks]).toEqual([['Merge it?'], []])
})

for (const surface of [null, 'mobile']) {
  test(`where the strip isn't on screen (${surface ?? 'not drawn'}), a typed answer clears nothing`, async ($, on) => {
    const r = await typeIn($, on, ONE, 'Merge', surface)
    expect([r.left, r.marks]).toEqual([['Merge it?'], []])
  })
}

test('with the option off there is no tool, and nothing is stored', async ($, on) => {
  const store = {}
  const seen = world(on, {}, { store })
  await start($)
  expect(seen.tools).toEqual([])
  expect(store).toEqual({})
})

test('an emptied list takes a new line, shared by every window until the list fills again', async ($, on) => {
  const files = { [LIST]: '[]' }
  const store: Record<string, any> = { 'empty-line': { line: IDLE_LINES[2], on: false } } // the last session's line
  world(on, files, { store })
  await start($)
  const first = store['empty-line']
  expect(first.on).toBe(true)
  expect(IDLE_LINES.includes(first.line)).toBe(true)
  expect(first.line).not.toBe(IDLE_LINES[2])
  await start($) // another look at the same empty list
  expect(store['empty-line']).toEqual(first)
  const ui = await $.ui.mount(STRIP)
  expect(await has(ui, /✓/)).toBe(true)
  expect((await ui.find({ type: 'Text', text: /✓/ }))?.text).toContain(first.line)
  files[LIST] = THREE
  await start($)
  expect(store['empty-line']).toEqual({ line: first.line, on: false })
  files[LIST] = '[]'
  await start($)
  expect(store['empty-line'].on).toBe(true)
  expect(store['empty-line'].line).not.toBe(first.line)
  await ui.unmount()
})
