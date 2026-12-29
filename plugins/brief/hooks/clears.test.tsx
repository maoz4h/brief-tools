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
  const seen = { moved: [] as string[], runs: [] as string[][], timers: [] as (() => unknown)[], at: Date.parse(`${DAY}T07:00:00Z`) }
  on('clock.now', () => ({ value: seen.at }))
  on('clock.every', (_: unknown, e: any) => { if (typeof e.fn === 'function') seen.timers.push(e.fn); return { value: undefined } })
  on('env.get', (_: unknown, e: any) => ({ value: JSON.stringify(e).includes('"HOME"') ? '/Users/dana' : undefined }))
  on('session.id', () => ({ value: 's1' }))
  on('fs.exists', (_: unknown, e: any) => ({ value: e.path in disk }))
  on('fs.read', (_: unknown, e: any) => { if (!(e.path in disk)) throw new Error('missing'); return { value: disk[e.path] } })
  on('fs.write', (_: unknown, e: any) => { disk[e.path] = e.content ?? e.text ?? ''; return { value: undefined } })
  on('fs.remove', (_: unknown, e: any) => { delete disk[e.path]; return { value: undefined } })
  on('fs.rename', (_: unknown, e: any) => { const to = e.to ?? e.newPath; const from = e.from ?? e.oldPath ?? e.path; seen.moved.push(to); disk[to] = disk[from]!; delete disk[from]; return { value: undefined } })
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

test('card answers sent while Claude is working count too', async ($, on) => {
  const w = world(on, [MORNING, OTHER])
  await start($)
  await $.prompt.submit({ text: ANSWERS, origin: { kind: 'composer' }, turnId: 't1', wait: false } as never)
  expect(w.left()).toEqual([OTHER.q])
})

test("another session's message in the same form clears nothing", async ($, on) => {
  const w = world(on, [MORNING])
  await start($)
  await say($, ANSWERS, 'peer')
  expect(w.left()).toEqual([MORNING.q])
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

const RECORDS = LIST.replace('.json', '-answered.json')
const DRAFT = { q: 'Send the draft?', src: 'hq:draft', answers: ['Send', 'Not yet'] }
const records = (w: { disk: Record<string, string> }) => JSON.parse(w.disk[RECORDS] ?? '[]') as { src?: string; q: string; at: string }[]

test('an answered question is written down, so the hourly sync does not add it again', async ($, on) => {
  const w = world(on, [MERGE, DRAFT, OTHER])
  await start($)
  await say($, `${MERGE.q} — Merge\n${DRAFT.q} — Not yet\n`)
  expect(w.left()).toEqual([OTHER.q])
  const at = `${DAY}T07:00:00.000Z`
  expect(records(w)).toEqual([{ src: MERGE.src, q: MERGE.q, at }, { src: DRAFT.src, q: DRAFT.q, at }])
})

test('an answer on the question buttons is written down too', async ($, on) => {
  const w = world(on, [DRAFT])
  on('tool.call', () => ({ result: { answers: { [DRAFT.q]: 'Send' } }, text: 'ok' }))
  await start($)
  await $.tool.call({ tool: 'AskUserQuestion', questions: [] } as never)
  expect(w.left()).toEqual([])
  expect(records(w).map(x => x.q)).toEqual([DRAFT.q])
})

test('the record is there before the question leaves the list', async ($, on) => {
  const w = world(on, [DRAFT])
  await start($)
  await say($, `${DRAFT.q} — Send`)
  expect(w.left()).toEqual([])
  expect(w.seen.moved.filter(p => p === RECORDS || p === LIST)).toEqual([RECORDS, LIST])
})

test('a message that answers nothing writes no record', async ($, on) => {
  const w = world(on, [DRAFT])
  await start($)
  await say($, 'What is the draft about?')
  expect(RECORDS in w.disk).toBe(false)
})

test("Morning's question is not written down: it stays off only once its cards are answered", async ($, on) => {
  const w = world(on, [MORNING])
  await start($)
  await say($, `${MORNING.q} — Answer as cards`)
  expect(w.left()).toEqual([])
  expect(records(w)).toEqual([])
})

test('old records go, the same question is kept once, and the rest stay', async ($, on) => {
  const w = world(on, [DRAFT])
  const fresh = { src: MERGE.src, q: MERGE.q, at: `${DAY}T06:00:00.000Z` }
  w.disk[RECORDS] = JSON.stringify([
    { src: 'hq:old', q: 'Old?', at: '2026-12-27T06:59:00.000Z' }, { src: DRAFT.src, q: DRAFT.q, at: fresh.at }, fresh, null, { q: 'No time?' },
  ])
  await start($)
  await say($, `${DRAFT.q} — Send`)
  expect(records(w)).toEqual([fresh, { src: DRAFT.src, q: DRAFT.q, at: `${DAY}T07:00:00.000Z` }])
})

for (const text of ['', '[{', '{}', '5']) {
  test(`a broken record file (${text || 'empty'}) is replaced, and the answer still counts`, async ($, on) => {
    const w = world(on, [DRAFT])
    w.disk[RECORDS] = text
    await start($)
    await say($, `${DRAFT.q} — Send`)
    expect(w.left()).toEqual([])
    expect(records(w).map(x => x.q)).toEqual([DRAFT.q])
  })
}
