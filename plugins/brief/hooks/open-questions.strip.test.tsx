import { expect, test } from 'claude-code/testing'
import { afterTurn, answerTo, fillFor, IDLE_LINES, isAsking, linesFrom, nextIdle, pick } from './open-questions'

const STRIP = { plugin: 'brief', component: 'AbovePrompt', props: { hasSurvey: false }, surface: 'desktop' } as never
const ONE = '[{"q":"Merge it?","answers":["Merge","Not yet"]}]'

function world(on: any, file: string | null) {
  on('clock.now', () => ({ value: 1_000_000 }))
  on('clock.every', () => ({ value: undefined }))
  on('env.get', (_: unknown, e: any) => ({ value: JSON.stringify(e).includes('HOME') ? '/home/dana' : undefined }))
  on('fs.exists', () => ({ value: file !== null }))
  on('fs.read', () => ({ value: file ?? '' }))
  on('prompt.read', () => ({ value: { text: '', cursor: 0 } }))
  on('prompt.fill', () => ({ isFilled: true }))
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
}
const start = ($: any) => $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

test('only the pressed answer turns green, and another press moves it', async ($, on) => {
  world(on, ONE)
  await start($)
  const ui = await $.ui.mount(STRIP)
  const green = async () => (await ui.findAll({ type: 'Box' })).filter(b => (b.props as any).backgroundColor).map(b => b.text)
  expect(await green()).toEqual([])
  await ui.press({ key: 'q0a0' })
  expect(await green()).toEqual(['Merge'])
  await ui.press({ key: 'q0a1' })
  expect(await green()).toEqual(['Not yet'])
  await ui.unmount()
})

test('twelve presses on the cards button send one request', async ($, on) => {
  let sent = 0
  world(on, ONE)
  on('prompt.submit', (_, e) => { sent++; return { text: e.text } as never })
  await start($)
  const ui = await $.ui.mount(STRIP)
  for (let i = 0; i < 12; i++) await ui.press({ key: 'cards' })
  expect(sent).toBe(1)
  await ui.unmount()
})

test('an empty list shows one of the lines', async ($, on) => {
  world(on, '[]')
  await start($)
  const ui = await $.ui.mount(STRIP)
  const row = await ui.find({ type: 'Text', text: /✓/ })
  expect(IDLE_LINES.some(l => (row?.text ?? '').includes(l))).toBe(true)
  await ui.unmount()
})

test('turned off, the strip shows nothing at all', async ($, on) => {
  world(on, null)
  await start($)
  const ui = await $.ui.mount(STRIP)
  expect(await ui.find({ type: 'Text', text: /✓|waiting/ })).toBeFalsy()
  await ui.unmount()
})

test('a cards request holds the button until it is freed or half an hour passes', () => {
  expect(isAsking(0, 1000)).toBe(false)
  expect(isAsking(1000, 1001)).toBe(true)
  expect(isAsking(-1000, 1001)).toBe(true)
  expect(isAsking(1000, 1000 + 31 * 60000)).toBe(false)
})

test('the empty line never repeats, and a question keeps one mark', () => {
  for (let i = 0; i < IDLE_LINES.length; i++) expect(nextIdle(i, i / IDLE_LINES.length)).not.toBe(i)
  expect(pick([{ q: 'A?', answer: 'Yes' }], 'A?', 'No')).toEqual([{ q: 'A?', answer: 'No' }])
})

test('a turn that was already running does not free a queued cards request', () => {
  expect(afterTurn(1000)).toBe(1000)
  expect(afterTurn(-1000)).toBe(0)
  expect(afterTurn(0)).toBe(0)
})

test('changing an answer replaces its line when the draft can be read', () => {
  expect(fillFor('', 'A?', 'Yes')).toEqual({ text: 'A? — Yes\n', mode: 'append' })
  expect(fillFor('hello', 'A?', 'Yes')).toEqual({ text: '\nA? — Yes\n', mode: 'append' })
  expect(fillFor('hello\nA? — Yes\nB? — No\n', 'A?', 'No')).toEqual({ text: 'hello\nA? — No\nB? — No\n', mode: 'replace' })
})

test('picks on the question buttons become reply lines, the longest match first', () => {
  const items = [{ q: 'Merge it?' }, { q: 'Merge it? Today?' }, { q: 'Other?' }]
  expect(linesFrom(items, { 'Merge it? From the docs PR.': 'Not yet', 'Unknown?': 'Yes' })).toBe('Merge it? — Not yet\n')
  expect(linesFrom(items, { 'Merge it? Today? x': 'Yes' })).toBe('Merge it? Today? — Yes\n')
  expect(linesFrom(items, undefined)).toBe('')
})

test('two answers to one question in a message: the last one counts', () => {
  expect(answerTo('A?', 'A? — Merge\nA? — Not yet\n')).toBe('Not yet')
})

test('a refused cards request frees the button', async ($, on) => {
  let sent = 0
  world(on, ONE)
  on('prompt.submit', () => { sent++; return { drop: 'stopped' } as never })
  await start($)
  const ui = await $.ui.mount(STRIP)
  await ui.press({ key: 'cards' })
  await ui.press({ key: 'cards' })
  expect(sent).toBe(2)
  await ui.unmount()
})
