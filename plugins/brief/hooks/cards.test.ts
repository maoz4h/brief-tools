import { expect, test } from 'claude-code/testing'
import { answered, answersIn, carried, deckFrom, deckOf, fileMessage, nextOpen, progress, SKIPPED, typed, webLink } from './cards'
import { fillAll } from './open-questions'

// What `morning.py cards` prints: checked, in order, numbered.
export const CHECKED = {
  date: '2026-12-24', dir: 'ltr', labels: { header: 'Morning answers', got_it: 'Got it', send: 'Send answers', back: 'Previous' },
  cards: [
    { n: 1, tag: 'Checks', tier: 'urgent', kind: 'ask', title: 'Undo it?', context: ['Since Monday', 5], links: [{ label: 'x', url: 'javascript:alert(1)' }, { label: 'The PR', url: 'https://example.com/1' }], answers: ['Yes', 'No'] },
    { n: 2, tag: 'Shipped', tier: 'rest', kind: 'info', title: 'A new page', context: [], links: [], answers: ['Got it'] },
    { n: 3, tag: 'Events', tier: 'rest', kind: 'pick', title: 'Which go to the calendar?', context: [], links: [], options: ['Concert', 'Fair', 'Play'] },
  ],
}
const deck = () => deckOf(JSON.stringify(CHECKED))!

test('a cards file becomes text, plain web links and its own labels', () => {
  const d = deck()
  expect(d.header).toBe('Morning answers 2026-12-24')
  expect(d.cards[0]?.links).toEqual([{ label: 'The PR', url: 'https://example.com/1' }])
  expect(d.cards[0]?.context).toEqual(['Since Monday'])
  expect(d.cards[2]?.answers).toEqual(['Concert', 'Fair', 'Play'])
  expect(d.labels.back).toBe('Previous')
  expect(d.labels.send).toBe('Put answers in my message') // the button doesn't send
})

test('a file that is not the checked output is refused whole', () => {
  const with1 = (change: object) => deckOf(JSON.stringify({ cards: [CHECKED.cards[0], { ...CHECKED.cards[1], ...change }] }))
  expect(with1({})?.cards.length).toBe(2)
  expect(with1({ n: undefined })).toBe(null) // Morning's raw file: answers would go to the wrong card
  expect(with1({ n: 1 })).toBe(null)
  expect(with1({ answers: [] })).toBe(null)
  expect(with1({ title: ' ' })).toBe(null)
  expect(deckOf('PROBLEM: no cards')).toBe(null)
  expect(deckOf('null')).toBe(null)
  expect(deckOf('{"cards":[]}')).toBe(null)
  expect(deckOf('{"cards":[null]}')).toBe(null)
})

test('only http and https are links', () => {
  expect(webLink('https://example.com/a?b=1')).toBe('https://example.com/a?b=1')
  for (const bad of ['javascript:alert(1)', 'file:///etc/hosts', ' https://example.com', 'https://a b', 'data:text/html,x', 5]) expect(webLink(bad)).toBe('')
})

test('file answers come back in the form Morning reads', () => {
  const got = { '1': typed(deck(), ' only\nafter  lunch '), '2': SKIPPED, '3': 'Concert | Play' }
  expect(fileMessage(deck(), got)).toBe(
    'Morning answers 2026-12-24:\n1. [Checks] Undo it? — note: only after lunch\n2. [Shipped] A new page — skipped\n3. [Events] Which go to the calendar? — Concert | Play\n')
  expect(progress(deck(), got)).toBe('2 of 3 answered')
  expect(answered({ '2': SKIPPED })).toBe(0)
})

test('next goes on, then back to a card passed over, then to the summary', () => {
  expect(nextOpen(deck(), {}, -1)).toBe(0)
  expect(nextOpen(deck(), { '1': 'Yes' }, 0)).toBe(1)
  expect(nextOpen(deck(), { '3': 'Fair' }, 2)).toBe(0)
  expect(nextOpen(deck(), { '1': 'Yes', '2': 'Got it', '3': 'Fair' }, 2)).toBe(3)
})

test('the strip\'s questions as cards: each once, with where it comes from', () => {
  const d = deckFrom([
    { q: 'Merge it?', src: 'pr:https://example.com/1', answers: ['Merge', 'Not yet'] }, { q: 'Merge it?', src: 'chat' },
    { q: 'Go?', src: 'session:s1' }, { q: 'Odd?', src: 'pr:javascript:alert(1)' },
  ])
  expect(d.cards.map(c => [c.n, c.title, c.tag, c.links.length])).toEqual([[1, 'Merge it?', 'Pull request', 1], [2, 'Go?', 'A session', 0], [3, 'Odd?', 'Pull request', 0]])
  expect(answersIn(d, { '1': 'Merge', '2': SKIPPED })).toEqual([{ q: 'Merge it?', answer: 'Merge' }])
  expect(typed(d, 'on  Sunday')).toBe('on Sunday')
})

test('answers not sent yet follow their question into a new deck, skips do not', () => {
  const old = deckFrom([{ q: 'A?' }, { q: 'B?' }, { q: 'C?' }])
  const next = deckFrom([{ q: 'C?' }, { q: 'B?' }, { q: 'New?' }])
  expect(carried({ deck: old, replies: { '1': 'Yes', '2': SKIPPED, '3': 'No' } }, next)).toEqual({ '1': 'No' })
  expect(carried(null, next)).toEqual({})
  expect(carried({ deck: deck(), replies: { '1': 'Yes' } }, next)).toEqual({})
  expect(carried({ deck: deck(), replies: { '1': 'Yes' } }, deck())).toEqual({ '1': 'Yes' })
  const tomorrow = deckOf(JSON.stringify({ ...CHECKED, date: '2026-12-25' }))!
  expect(carried({ deck: deck(), replies: { '1': 'Yes' } }, tomorrow)).toEqual({}) // another day's cards
  const changed = deckOf(JSON.stringify({ ...CHECKED, cards: [{ ...CHECKED.cards[0], context: ['Since Tuesday'] }] }))!
  expect(carried({ deck: deck(), replies: { '1': 'Yes' } }, changed)).toEqual({}) // the same title, other details
  const pr = (n: number) => deckFrom([{ q: 'Merge it?', src: `pr:https://example.com/${n}` }])
  expect(carried({ deck: pr(1), replies: { '1': 'Merge' } }, pr(2))).toEqual({}) // the same words, another pull request
  const said = (context: string[]) => deckFrom([{ q: 'Go on?', src: 'session:s1', context }])
  expect(carried({ deck: said(['The plan is ready.']), replies: { '1': 'Yes' } }, said(['Plan is ready.']))).toEqual({ '1': 'Yes' })
})

test('the draft in the message box is kept, and an earlier answer in it is replaced', () => {
  const two = [{ q: 'A?', answer: 'Yes' }, { q: 'B?', answer: 'No' }]
  expect(fillAll('', two)).toEqual({ text: 'A? — Yes\nB? — No\n', mode: 'append' })
  expect(fillAll('hello', two)).toEqual({ text: '\nA? — Yes\nB? — No\n', mode: 'append' })
  expect(fillAll('hello\nB? — Yes', two)).toEqual({ text: 'hello\nB? — No\nA? — Yes\n', mode: 'replace' })
})
