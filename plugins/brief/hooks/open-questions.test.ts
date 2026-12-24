import { expect, test } from 'claude-code/testing'
import {
  afterReply, age, answerLine, answersOf, answerTo, closingQuestion, isLater, parse, listFile, dismissedFile, withQuestion,
} from './open-questions'

test('parse keeps only questions with text', () => {
  const out = parse('[{"q":" Merge the docs PR? ","since":"2026-12-22T15:00:00Z"},{"q":""},{"x":1},5]') ?? []
  expect(out.length).toBe(1)
  expect(out[0]?.q).toBe('Merge the docs PR?')
})

test('a file that is not a list right now reads as null, never as empty', () => {
  expect(parse('not json')).toBe(null)
  expect(parse('[{"q":"a"')).toBe(null)
  expect(parse('{"q":"a"}')).toBe(null)
  expect(parse('[]')).toEqual([])
})

test('age reads minutes, hours and days', () => {
  const t = Date.parse('2026-12-22T15:00:00Z')
  expect(age('2026-12-22T15:00:00Z', t + 40 * 60000)).toBe('40 min')
  expect(age('2026-12-22T15:00:00Z', t + 3 * 3600000)).toBe('3 h')
  expect(age('2026-12-22T15:00:00Z', t + 50 * 3600000)).toBe('2 d')
  expect(age(undefined, t)).toBe('')
})

test('answers default to Yes and No, and keep at most four', () => {
  expect(answersOf(undefined)).toEqual(['Yes', 'No'])
  expect(answersOf([' Merge ', '', 'Later', 'a', 'b', 'c'])).toEqual(['Merge', 'Later', 'a', 'b'])
})

test('a press writes the question and the answer as one line, and a reply reads it back', () => {
  expect(answerLine('Merge the docs PR?', 'Yes')).toBe('Merge the docs PR? — Yes\n')
  expect(answerTo('Merge the docs PR?', 'Merge the docs PR? — Not yet\nmore')).toBe('Not yet')
  expect(answerTo('Other?', 'Merge the docs PR? — Yes')).toBe(null)
})

test('the closing question is captured with its answers', () => {
  const q = closingQuestion('Done.\n\nShould I remove the old routines/morning.md copy? Yes or not yet.')
  expect(q?.q).toBe('Should I remove the old routines/morning.md copy?')
  expect(q?.answers).toEqual(['Yes', 'Not yet'])
  expect(closingQuestion('Text.\n\nShould the strip be public or only yours? Public or only mine.')?.answers).toEqual(['Public', 'Only mine'])
  expect(closingQuestion('All set. Push the branch now?')?.q).toBe('Push the branch now?')
  // The choices can end with a question mark of their own: they are still the choices, not the question.
  const twice = closingQuestion('All done.\n\nWant me to merge it? Yes or not yet?')
  expect(twice?.q).toBe('Want me to merge it?')
  expect(twice?.answers).toEqual(['Yes', 'Not yet'])
  const he = closingQuestion('הכול מוכן.\n\nלמזג את זה? כן או עוד לא?')
  expect(he?.q).toBe('למזג את זה?')
  expect(he?.answers).toEqual(['כן', 'עוד לא'])
  expect(closingQuestion('Which way? Public, private or only mine?')?.answers).toEqual(['Public', 'Private', 'Only mine'])
  // A last question that stands by itself stays the question.
  expect(closingQuestion('Ready to go? Should I merge or wait?')?.q).toBe('Should I merge or wait?')
  expect(closingQuestion('Is it live? Do you want tea or coffee?')?.q).toBe('Do you want tea or coffee?')
  expect(closingQuestion('It is live. Merge now or later?')?.q).toBe('Merge now or later?')
})

test('no closing question, no item (review 2026-12-22)', () => {
  expect(closingQuestion('All done. Nothing waiting.')).toBe(null)
  expect(closingQuestion('Details at https://example.com/x?id=3 if needed.')).toBe(null)
  expect(closingQuestion('Here:\n\n```\nconst a = b ? c : d\n```')).toBe(null)
  expect(closingQuestion('Here:\n\n```\nwhy?')).toBe(null)
  expect(closingQuestion('Why does this matter? Because the cache, the queue, and the db all share it.')).toBe(null)
  const item = closingQuestion('- Did it pass? yes\n- Lint: clean')
  expect(item).toBe(null)
})

test('a reply clears what it answers and only its own session\'s chat question', () => {
  const items = [
    { q: 'Merge PR #5?', src: 'pr:x' },
    { q: 'Merge PR #6?', src: 'pr:y' },
    { q: 'Should I go?', src: 'chat', session: 'a' },
    { q: 'Should I stay?', src: 'chat', session: 'b' },
  ]
  expect(afterReply(items, 'Merge PR #5? — Merge\n', 'a').map(x => x.q)).toEqual(['Merge PR #6?', 'Should I stay?'])
})

test('a new chat question replaces its own session\'s old one, not another session\'s', () => {
  const out = withQuestion(
    [{ q: 'Old?', src: 'chat', session: 'a' }, { q: 'B asks?', src: 'chat', session: 'b' }, { q: 'PR?', src: 'pr:z' }],
    { q: 'New?', src: 'chat' }, '2026-12-22T16:00:00Z', 'a')
  expect(out.map(x => x.q)).toEqual(['B asks?', 'PR?', 'New?'])
})

test('a question HQ already listed keeps its own source', () => {
  const out = withQuestion([{ q: 'Send the draft?', src: 'hq:draft' }], { q: 'Send the draft?', src: 'chat' }, 't', 'a')
  expect(out).toEqual([{ q: 'Send the draft?', src: 'hq:draft' }])
})

test('Not yet and Later hide a source item for a day; No is an answer', () => {
  expect(isLater('Not yet')).toBe(true)
  expect(isLater('later')).toBe(true)
  expect(isLater('No')).toBe(false)
  expect(isLater('Merge')).toBe(false)
})

test('a button answer sent mid-turn clears that item', () => {
  const items = [{ q: 'Fix the import script and remove 2 stray copies?' }, { q: 'Other?' }]
  const kept = afterReply(items, 'Fix the import script and remove 2 stray copies? — Yes\n', 'a')
  expect(kept.map(x => x.q)).toEqual(['Other?'])
})

test('one list file for every tool: HOME, or BRIEF_OPEN_QUESTIONS when set', () => {
  expect(listFile('/home/dana', undefined)).toBe('/home/dana/.local/state/brief/open-questions.json')
  expect(listFile('/home/dana/', '')).toBe('/home/dana/.local/state/brief/open-questions.json')
  expect(listFile('/home/dana', '/tmp/q.json')).toBe('/tmp/q.json')
  expect(listFile('/home/dana', '~/q.json')).toBe('/home/dana/q.json')
  expect(listFile('/home/dana', 'q.json')).toBe('/home/dana/.local/state/brief/open-questions.json')
  expect(listFile(undefined, undefined)).toBe(null)
  expect(dismissedFile('/tmp/q.json')).toBe('/tmp/q-dismissed.json')
})
