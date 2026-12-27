import { expect, test } from 'claude-code/testing'
import { clockText, switchFile, timesIn } from './message-times'

const at = (h: number, m: number, day = 24, year = 2026) => new Date(year, 11, day, h, m).getTime()
const NOW = at(9, 0)
const row = (type: string, uuid: string, t: number, more = {}) =>
  JSON.stringify({ type, uuid, timestamp: new Date(t).toISOString(), message: { role: type, content: 'hi' }, ...more })
const FILE = `${row('user', 'u1', at(8, 35))}\n${row('assistant', 'a1', at(23, 5, 23))}\n`

function world(on: any, isOn: boolean, file: string | null | { text: string } = FILE) {
  const bytes = () => new TextEncoder().encode(typeof file === 'string' ? file : (file?.text ?? ''))
  const reads: number[] = []
  on('clock.now', () => ({ value: NOW }))
  on('clock.every', () => ({ value: undefined }))
  on('env.get', (_: unknown, e: any) => ({ value: JSON.stringify(e).includes('HOME') ? '/home/dana' : undefined }))
  on('fs.exists', (_: unknown, e: any) => ({ value: isOn && JSON.stringify(e).includes('message-times') }))
  on('session.info', () => ({ value: { transcriptPath: '/home/dana/chat.jsonl' } }))
  on('fs.stat', () => {
    if (file === null) throw new Error('missing')
    return { value: { size: bytes().length } }
  })
  on('fs.read', (_: unknown, e: any) => {
    reads.push(1)
    return { value: new TextDecoder().decode(bytes().slice(e.offset ?? 0, (e.offset ?? 0) + (e.length ?? 1e9))) }
  })
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  return reads
}
const start = ($: any) => $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
const mine = (id: string, props = {}) =>
  ({ plugin: 'brief', component: 'UserMessage', requestId: id, surface: 'desktop', props: { text: 'hi', origin: { kind: 'composer' }, isExpanded: false, ...props } }) as never
const claudes = (id: string, isFirstOfReply = true) =>
  ({ plugin: 'brief', component: 'AssistantMessage', requestId: id, surface: 'desktop', props: { text: 'hello', isFirstOfReply } }) as never
const shows = async ($: any, what: never) => {
  const ui = await $.ui.mount(what)
  const found = await ui.find({ type: 'Text', text: /\d\d:\d\d$/ })
  await ui.unmount()
  return found?.text ?? ''
}

test('a message from before shows the time the chat file has', async ($, on) => {
  world(on, true)
  await start($)
  expect(await shows($, mine('u1'))).toBe('08:35')
  expect(await shows($, claudes('a1'))).toBe('23 Dec, 23:05')
})

test('off: no time, and the chat file is never read', async ($, on) => {
  const reads = world(on, false)
  await start($)
  expect(await shows($, mine('u1'))).toBe('')
  expect(await shows($, claudes('a1'))).toBe('')
  expect(reads.length).toBe(0)
})

test('an unknown message, a later part of a reply and a task notice get no time', async ($, on) => {
  world(on, true)
  await start($)
  expect(await shows($, mine('other'))).toBe('')
  expect(await shows($, claudes('a1', false))).toBe('')
  expect(await shows($, mine('u1', { task: { id: 't', status: 'completed' } }))).toBe('')
})

test('a chat file that is missing stops nothing', async ($, on) => {
  world(on, true, null)
  await start($)
  expect(await shows($, mine('u1'))).toBe('')
})

test('a new message gets its time at the end of the turn, also when its line was read half written', async ($, on) => {
  const chat = { text: `${FILE}${row('user', 'שלום', at(8, 36))}\n` }
  world(on, true, chat)
  on('turn.complete', () => ({ text: 'Done.' }))
  await start($)
  const done = () => ($ as any).turn.complete({ reason: 'answer', text: 'Done.' })
  expect(await shows($, mine('n1'))).toBe('')
  const line = row('user', 'n1', at(8, 40))
  chat.text += line.slice(0, 60)
  await done()
  expect(await shows($, mine('n1'))).toBe('')
  chat.text += `${line.slice(60)}\n${row('assistant', 'n2', at(8, 41))}\n`
  await done()
  expect(await shows($, mine('n1'))).toBe('08:40')
  expect(await shows($, claudes('n2'))).toBe('08:41')
})

test('the times come only from whole lines of real messages', () => {
  const t = at(8, 35)
  const text = [
    row('user', 'u1', t),
    row('system', 's1', t),
    '{"type":"user","uuid":"cut","timest',
    JSON.stringify({ type: 'user', uuid: 'u2', timestamp: 'soon' }),
    JSON.stringify({ type: 'system', note: '"type":"user"', uuid: 's2', timestamp: new Date(t).toISOString() }),
  ].join('\n')
  expect(timesIn(text)).toEqual([['u1', t]])
})

test('today is a time, another day has its date, another year too', () => {
  expect(clockText(at(8, 5), NOW)).toBe('08:05')
  expect(clockText(at(8, 5, 23), NOW)).toBe('23 Dec, 08:05')
  expect(clockText(at(8, 5, 23, 2025), NOW)).toBe('23 Dec 2025, 08:05')
})

test('the switch is under the home folder, or nowhere', () => {
  expect(switchFile('/home/dana/')).toBe('/home/dana/.local/state/brief/message-times')
  expect(switchFile(undefined)).toBe(null)
})
