import { expect, test } from 'claude-code/testing'
import { cardsAnswered, pullOf } from './open-questions'

const LIST = '/Users/dana/.local/state/brief/open-questions.json'
const DAY = '2026-12-28'
const MORNING = { q: 'Morning 12-28: 3 cards not answered', src: `morning:${DAY}`, answers: ['Answer as cards'] }
const LOOK = { q: 'Look at notes#44 (yours, no checks ran): "tidy"?', src: 'pr:https://github.com/dana/notes/pull/44#look', answers: ['Look at it', 'Not yet'] }
const MERGE = { q: 'Merge notes#45: docs?', src: 'pr:https://github.com/dana/notes/pull/45', answers: ['Merge', 'Not yet'] }
const OTHER = { q: 'Which day suits you?', src: 'hq' }
const ANSWERS = `Morning answers ${DAY}:\n1. [Inbox] A call at 14:00 — Got it\n2. [Brief] Approve the update? — Approve all\n3. [Job] Send it? — skipped\n`

/** A small disk, a clock whose timers the test runs, and a gh that knows each pull request's state. */
function world(on: any, items: unknown[], states: Record<string, string> = {}, gh = 'gh') {
  const disk: Record<string, string> = { [LIST]: JSON.stringify(items) }
  const seen = { runs: [] as string[][], timers: [] as (() => unknown)[], at: Date.parse(`${DAY}T07:00:00Z`) }
  on('clock.now', () => ({ value: seen.at }))
  on('clock.every', (_: unknown, e: any) => { if (typeof e.fn === 'function') seen.timers.push(e.fn); return { value: undefined } })
  on('env.get', (_: unknown, e: any) => ({ value: JSON.stringify(e).includes('"HOME"') ? '/Users/dana' : undefined }))
  on('session.id', () => ({ value: 's1' }))
  on('fs.exists', (_: unknown, e: any) => ({ value: e.path in disk }))
  on('fs.read', (_: unknown, e: any) => { if (!(e.path in disk)) throw new Error('missing'); return { value: disk[e.path] } })
  on('fs.write', (_: unknown, e: any) => { disk[e.path] = e.content ?? e.text ?? ''; return { value: undefined } })
  on('fs.remove', (_: unknown, e: any) => { delete disk[e.path]; return { value: undefined } })
  on('fs.rename', (_: unknown, e: any) => { const to = e.to ?? e.newPath; const from = e.from ?? e.oldPath ?? e.path; disk[to] = disk[from]!; delete disk[from]; return { value: undefined } })
  on('prompt.submit', (_: unknown, e: any) => ({ text: e.text }))
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  on('process.run', (_: unknown, e: any) => {
    seen.runs.push(e.argv)
    if (e.argv[0] !== gh) throw new Error('not found')
    const state = states[e.argv[3]]
    return { value: state ? { exitCode: 0, stdout: JSON.stringify({ state }), stderr: '' } : { exitCode: 1, stdout: '', stderr: 'offline' } }
  })
  return { disk, seen, left: () => (JSON.parse(disk[LIST]!) as { q: string }[]).map(x => x.q) }
}
const start = ($: any) => $.session.start({ cwd: '/Users/dana', surface: 'desktop', isInteractive: true })
const say = ($: any, text: string, kind = 'composer') => $.prompt.submit({ text, origin: { kind } } as never)

for (const kind of ['composer', 'bridge']) {
  test(`Morning's card answers take Morning off the strip, and the hourly run is told (${kind})`, async ($, on) => {
    const w = world(on, [MORNING, OTHER])
    await start($)
    await say($, ANSWERS, kind)
    expect(w.left()).toEqual([OTHER.q])
    expect(LIST.replace('.json', `-morning-${DAY}`) in w.disk).toBe(true)
  })
}

// Sent while Claude is working: such a message skips prompt.submit and is only seen as a row of the chat.
test("card answers sent in the middle of a turn count too, and only the person's own", async ($, on) => {
  const w = world(on, [MORNING, OTHER])
  on('ui.render', () => null)
  const row = (kind: string) => $.ui.render({ plugin: 'brief', component: 'UserMessage', props: { text: ANSWERS, origin: { kind } }, surface: 'desktop' } as never)
  await start($)
  await row('peer')
  expect(w.left()).toEqual([MORNING.q, OTHER.q])
  await row('composer')
  expect(w.left()).toEqual([OTHER.q])
  expect(LIST.replace('.json', `-morning-${DAY}`) in w.disk).toBe(true)
})

test("another day's answers, or a message that only mentions them, leave today's Morning on the strip", async ($, on) => {
  const w = world(on, [MORNING])
  await start($)
  await say($, ANSWERS.replaceAll(DAY, '2026-12-27'))
  await say($, `Why did "Morning answers ${DAY}:" not come through?`)
  expect(w.left()).toEqual([MORNING.q])
})

test('the answers are known by their form, in any language', () => {
  expect(cardsAnswered(ANSWERS)).toBe(DAY)
  expect(cardsAnswered(`תשובות הבוקר ${DAY}:\n1. [דואר] שיחה — הבנתי\n`)).toBe(DAY)
  // 2026-12-28: a header that held the date already came with it twice
  expect(cardsAnswered(`Morning answers ${DAY}: ${DAY}:\n1. [Inbox] A call — Got it`)).toBe(DAY)
  expect(cardsAnswered(`hello\n\n${ANSWERS}`)).toBe(DAY)
  expect(cardsAnswered(`Morning answers ${DAY}:\nnothing here`)).toBe(null)
  expect(cardsAnswered(`Plan for ${DAY}:\n1. Buy milk — two`)).toBe(null)
})

test('a merge in this chat takes its pull request off at once, whatever was asked about it', async ($, on) => {
  const w = world(on, [LOOK, MERGE, OTHER], { 'https://github.com/dana/notes/pull/44': 'MERGED', 'https://github.com/dana/notes/pull/45': 'OPEN' })
  on('tool.call', () => ({ result: 'ok', text: 'ok' }))
  await start($)
  await $.tool.call({ tool: 'Bash', command: 'cd notes && gh pr merge 44 --squash' } as never)
  expect(w.left()).toEqual([MERGE.q, OTHER.q])
})

test('other commands ask GitHub nothing', async ($, on) => {
  const w = world(on, [LOOK], { 'https://github.com/dana/notes/pull/44': 'MERGED' })
  on('tool.call', () => ({ result: 'ok', text: 'ok' }))
  await start($)
  await $.tool.call({ tool: 'Bash', command: 'git status' } as never)
  expect(w.seen.runs).toEqual([])
})

test('when GitHub does not answer, the question stays', async ($, on) => {
  const w = world(on, [LOOK])
  on('tool.call', () => ({ result: 'ok', text: 'ok' }))
  await start($)
  await $.tool.call({ tool: 'Bash', command: 'gh pr merge 44' } as never)
  expect(w.left()).toEqual([LOOK.q])
})

test('gh is found where Homebrew puts it, when the app has a short PATH', async ($, on) => {
  const w = world(on, [LOOK], { 'https://github.com/dana/notes/pull/44': 'CLOSED' }, '/opt/homebrew/bin/gh')
  on('tool.call', () => ({ result: 'ok', text: 'ok' }))
  await start($)
  await $.tool.call({ tool: 'Bash', command: 'gh pr close 44' } as never)
  expect(w.left()).toEqual([])
})

test('only a plain GitHub pull request address is ever passed on', () => {
  expect(pullOf('pr:https://github.com/dana/notes/pull/44#look')).toBe('https://github.com/dana/notes/pull/44')
  expect(pullOf('pr:--help')).toBe(null)
  expect(pullOf('pr:https://evil.example/dana/notes/pull/44')).toBe(null)
  expect(pullOf('morning:2026-12-28')).toBe(null)
  expect(pullOf(undefined)).toBe(null)
})
