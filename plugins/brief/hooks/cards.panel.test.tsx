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
function world(on: any, files: Record<string, string>, opt: { isPlaced?: boolean; draft?: string; isFilled?: boolean } = {}) {
  const seen = { fills: [] as { text: string; mode?: string }[], sent: [] as string[], opened: 0, closed: 0, tools: [] as string[], toasts: 0 }
  const path = (e: any) => String(e.path ?? '')
  on('clock.now', () => ({ value: 1_000_000 }))
  on('clock.every', () => ({ value: undefined }))
  on('env.get', (_: unknown, e: any) => ({ value: ({ HOME: '/home/dana', CLAUDE_CODE_HOST_SESSION_ID: 'local_1' } as any)[e.name] }))
  on('fs.exists', (_: unknown, e: any) => ({ value: path(e) in files }))
  on('fs.read', (_: unknown, e: any) => {
    if (!(path(e) in files)) throw new Error('no such file')
    return { value: files[path(e)] }
  })
  on('fs.write', (_: unknown, e: any) => { files[path(e)] = e.text; return { value: undefined } })
  on('fs.rename', (_: unknown, e: any) => { files[e.to] = files[e.from]!; delete files[e.from]; return { value: undefined } })
  on('session.id', () => ({ value: 's1' }))
  on('turn.complete', (_: unknown, e: any) => ({ text: e.answer }))
  on('fs.remove', (_: unknown, e: any) => { delete files[path(e)]; return { value: undefined } })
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

/** Types `text` in chat s1, after an answer that ended with `asked`. What is left on the list, and what was sent. */
async function typeIn($: any, on: any, list: object[], text: string, asked = '', kind = 'composer') {
  const files = { [LIST]: JSON.stringify(list) }
  const seen = world(on, files)
  await start($)
  if (asked) await $.turn.complete({ reason: 'answer', answer: asked })
  await $.prompt.submit({ text, origin: { kind } })
  return { left: JSON.parse(files[LIST]!).map((x: any) => x.q), sent: seen.sent }
}
const HQ = { q: 'Merge it?', answers: ['Merge', 'Not now'], src: 'hq:1' }

test('typing an answer to what this chat just asked clears it, capitals aside, and the message goes on unchanged', async ($, on) => {
  const r = await typeIn($, on, [HQ, { q: 'Go?', src: 'hq:2' }], ' merge\n', 'All checks passed. Merge it?')
  expect(r).toEqual({ left: ['Go?'], sent: [' merge\n'] })
})

test('the same from the phone', async ($, on) => {
  expect((await typeIn($, on, [HQ], 'Merge', 'Merge it?', 'bridge')).left).toEqual([])
})

for (const [name, x] of Object.entries({
  "HQ's": HQ, "another chat's": { ...HQ, src: 'chat', session: 's2' }, 'one listed for another chat': { ...HQ, src: 'session:local_2' },
})) {
  test(`a question this chat didn't ask (${name}) stays when its answer is typed here, even alone on the strip`, async ($, on) => {
    expect((await typeIn($, on, [x], 'Merge')).left).toEqual(['Merge it?'])
  })
}

test("a question listed for this chat is this chat's", async ($, on) => {
  expect((await typeIn($, on, [{ q: 'Waiting on the plan', src: 'session:local_1' }], 'yes')).left).toEqual([])
})

test('longer text that starts with the answer clears nothing', async ($, on) => {
  expect((await typeIn($, on, [HQ], 'Merge the other one first', 'Merge it?')).left).toEqual(['Merge it?'])
})

test('once the person wrote something else, a later "merge" is no answer to the old question', async ($, on) => {
  const files = { [LIST]: JSON.stringify([HQ]) }
  world(on, files)
  await start($)
  await $.turn.complete({ reason: 'answer', answer: 'Merge it?' } as never)
  await $.prompt.submit({ text: 'What changed?', origin: { kind: 'composer' } } as never)
  await $.prompt.submit({ text: 'Merge', origin: { kind: 'composer' } } as never)
  expect(JSON.parse(files[LIST]!).length).toBe(1)
})

test('an unsent panel answer is dropped with its question, so the same words asked again start open', async ($, on) => {
  const files = { [LIST]: '[{"q":"Push it?","src":"hq:1"},{"q":"Go?","src":"hq:2"}]' }
  world(on, files)
  await start($)
  const strip = await $.ui.mount(STRIP)
  await strip.press({ key: 'cards' })
  const ui = await $.ui.mount(panel('desktop'))
  await ui.press({ key: 'a0' })
  await $.prompt.submit({ text: 'Push it? — No', origin: { kind: 'composer' } } as never)
  files[LIST] = '[{"q":"Push it?","src":"hq:3"},{"q":"Go?","src":"hq:2"}]'
  await start($)
  await strip.press({ key: 'cards' })
  expect(await bar(ui)).toBe('0 of 2 answered')
  await ui.unmount()
  await strip.unmount()
})

test("the strip's cards and Morning's keep each other's unsent answers", async ($, on) => {
  const files: Record<string, string> = { [LIST]: THREE, [CARDS]: CHECKED }
  world(on, files)
  await start($)
  const morning = () => $.tool.call({ tool: 'mcp__brief__show_cards' } as never)
  await morning()
  const ui = await $.ui.mount(panel('desktop'))
  await ui.press({ key: 'a0' })
  const strip = await $.ui.mount(STRIP)
  await strip.press({ key: 'cards' })
  expect(await bar(ui)).toBe('0 of 3 answered')
  await ui.press({ key: 'a0' })
  await ui.press({ key: 'a0' })
  files[CARDS] = CHECKED
  await morning()
  expect(await bar(ui)).toBe('1 of 2 answered')
  await strip.press({ key: 'cards' })
  expect(await bar(ui)).toBe('2 of 3 answered')
  await ui.unmount()
  await strip.unmount()
})

test("a card skipped in Morning's panel leaves the same question on the strip", async ($, on) => {
  const files: Record<string, string> = {
    [LIST]: '[{"q":"Merge it?","src":"hq:1"},{"q":"Go?","src":"hq:2"}]',
    [CARDS]: JSON.stringify({ date: '2026-12-24', labels: { skipped: 'passed' }, cards: [
      { n: 1, tag: 'On you', kind: 'ask', title: 'Merge it?', answers: ['Yes', 'No'] },
      { n: 2, tag: 'On you', kind: 'ask', title: 'Go?', answers: ['Yes', 'No'] }] }),
  }
  const seen = world(on, files)
  await start($)
  await $.tool.call({ tool: 'mcp__brief__show_cards' } as never)
  const ui = await $.ui.mount(panel('desktop'))
  await ui.press({ key: 'skip' })
  await ui.press({ key: 'a0' })
  await ui.press({ key: 'send' })
  await $.prompt.submit({ text: seen.fills[0]!.text, origin: { kind: 'composer' } } as never)
  expect(JSON.parse(files[LIST]!).map((x: any) => x.q)).toEqual(['Merge it?'])
  await ui.unmount()
})

test('with the option off there is no tool, and nothing is written', async ($, on) => {
  const files = {}
  const seen = world(on, files)
  await start($)
  expect(seen.tools).toEqual([])
  expect(files).toEqual({})
})

const EMPTY = '/home/dana/.local/state/brief/open-questions-empty.json'
test('an emptied list takes a new line, kept in a file for every window and reader until the list fills again', async ($, on) => {
  const files: Record<string, string> = { [LIST]: '[]', [EMPTY]: JSON.stringify({ line: IDLE_LINES[2], on: false }) } // the last session's
  const kept = () => JSON.parse(files[EMPTY]!)
  world(on, files)
  await start($)
  const first = kept()
  expect(first.on).toBe(true)
  expect(IDLE_LINES.includes(first.line)).toBe(true)
  expect(first.line).not.toBe(IDLE_LINES[2])
  await start($) // another look at the same empty list
  expect(kept()).toEqual(first)
  const ui = await $.ui.mount(STRIP)
  expect((await ui.find({ type: 'Text', text: /✓/ }))?.text).toContain(first.line)
  files[LIST] = THREE
  await start($)
  expect(kept()).toEqual({ line: first.line, on: false })
  expect(await has(ui, /waiting on you/)).toBe(true)
  files[LIST] = '[]'
  files[EMPTY] = '{"line":"A line the phone picked.","on":true}'
  await start($)
  expect(kept().line).toBe('A line the phone picked.')
  expect((await ui.find({ type: 'Text', text: /✓/ }))?.text).toContain('A line the phone picked.')
  await ui.unmount()
})

test("a chat's closing question is written to the list file, where any reader sees it", async ($, on) => {
  const files: Record<string, string> = { [LIST]: '[]' }
  world(on, files)
  await start($)
  await $.turn.complete({ reason: 'answer', answer: 'Done. Push the branch now?' } as never)
  expect(JSON.parse(files[LIST]!)).toMatchObject([{ q: 'Push the branch now?', answers: ['Yes', 'No'], src: 'chat', session: 's1' }])
  await $.prompt.submit({ text: 'yes', origin: { kind: 'composer' } } as never)
  expect(files[LIST]).toBe('[]')
})

test('an unanswered Morning is the first card, and context shows on a card and on an opened question', async ($, on) => {
  world(on, { [LIST]: JSON.stringify([
    { q: 'Go?', src: 'hq:1', context: ['Every check passed.', 'It is\n<b>small</b>.', 'c', 'd'] },
    { q: 'Morning 12-24: 5 cards not answered', src: 'morning:2026-12-24', answers: ['Answer as cards'] }]) })
  await start($)
  const strip = await $.ui.mount(STRIP)
  expect(await has(strip, /Every check passed/)).toBe(false)
  await strip.press({ key: 't1' })
  expect(await has(strip, /• It is <b>small<\/b>\./)).toBe(true)
  await strip.press({ key: 'cards' })
  const ui = await $.ui.mount(panel('desktop'))
  expect(await has(ui, /1\. Morning 12-24/)).toBe(true)
  await ui.press({ key: 'skip' })
  expect(await has(ui, /• Every check passed\./)).toBe(true)
  expect(await has(ui, /• d/)).toBe(false) // three lines at most
  await ui.unmount()
  await strip.unmount()
})

test('"Look at it" hides a pull request for a day, so the hourly run does not bring it straight back', async ($, on) => {
  const src = 'pr:https://example.com/9'
  const files: Record<string, string> = { [LIST]: JSON.stringify([{ q: 'Look at it all?', src, answers: ['Look at it', 'Not yet'] }]) }
  world(on, files)
  await start($)
  await $.prompt.submit({ text: 'Look at it all? — Look at it', origin: { kind: 'composer' } } as never)
  expect(files[LIST]).toBe('[]')
  expect(files['/home/dana/.local/state/brief/open-questions-dismissed.json']).toContain(src)
})
