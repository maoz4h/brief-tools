import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Deck, Parked, Pick, Question, Replies } from '../types'
import { moreTimes, startTimes, times } from './message-times'
import {
  answered, answersIn, carried, contextOf, deckFrom, deckOf, fileMessage, live, nextOpen, progress, skippedLines, SKIPPED, typed,
} from './cards'
import { placeOf } from './place'
import type { Place } from './place'

// The Brief plugin's "Open questions" option (off by default). A JSON list of { q, since, answers, src, context } in one
// file that every tool shares: ~/.local/state/brief/open-questions.json, or the path in $BRIEF_OPEN_QUESTIONS.
// scripts/open_questions.py creates it ("on") and deletes it ("off"); hq's hourly sync adds what it finds. While the
// file is missing this module shows nothing and writes nothing.
// The strip itself is drawn only in sessions that work in the person's Brief (place.ts). Everything behind it runs in
// every session: a question any chat ends on goes on the list, and an answer given in that chat takes it off.
export function listFile(home: string | undefined, override: string | undefined): string | null {
  const h = home ? home.replace(/\/+$/, '') : ''
  const o = (override ?? '').trim()
  // Only an absolute path (or ~/...) counts, as in the scripts: a relative one would differ from folder to folder.
  if (o.startsWith('/')) return o
  if (o.startsWith('~/') && h) return h + o.slice(1)
  if (!h) return null
  return `${h}/.local/state/brief/open-questions.json`
}

export function dismissedFile(list: string): string {
  return list.replace(/\.json$/, '') + '-dismissed.json'
}

/** Where a tool leaves checked cards for the panel (Morning: what `morning.py cards` prints). Read once, then removed. */
export function cardsFile(list: string): string {
  return list.replace(/\.json$/, '') + '-cards.json'
}

/** The line an empty strip shows, as { line, on }, for anything else that shows the list (a phone widget). */
export function emptyFile(list: string): string {
  return list.replace(/\.json$/, '') + '-empty.json'
}

/** The questions answered lately, for hq's hourly sync: it doesn't add one again while its record is fresh. */
export function answeredFile(list: string): string {
  return list.replace(/\.json$/, '') + '-answered.json'
}

const list = atom({ plugin: 'brief', key: 'list' } as const, [] as Question[])
const open = atom({ plugin: 'brief', key: 'open' } as const, '')
const all = atom({ plugin: 'brief', key: 'all' } as const, false)
const now = atom({ plugin: 'brief', key: 'now' } as const, 0)
// Whether the option is on (the list file is there): an empty strip shows a line only then.
const isOn = atom({ plugin: 'brief', key: 'on' } as const, false)
// The answer pressed for each question: only that answer is drawn green.
const picks = atom({ plugin: 'brief', key: 'picks' } as const, [] as Pick[])
// The line an empty strip shows; '' while there are questions.
const empty = atom({ plugin: 'brief', key: 'empty' } as const, '')
// "Answer as cards": 0 when free, the press time while it waits for its turn, minus that time once its own turn started.
const asked = atom({ plugin: 'brief', key: 'asked' } as const, 0)

// The cards panel: its cards, the card it shows (their count: the summary), the answers so far, and a pick card's ticks.
const PANE = 'cards'
const deck = atom({ plugin: 'brief', key: 'deck' } as const, null as Deck | null)
const place = atom({ plugin: 'brief', key: 'at' } as const, 0)
const replies = atom({ plugin: 'brief', key: 'replies' } as const, {} as Replies)
const ticks = atom({ plugin: 'brief', key: 'ticks' } as const, [] as string[])
// Answers not sent yet of the other kind of cards (the strip's, or Morning's), while this kind is in the panel.
const parked = atom({ plugin: 'brief', key: 'parked' } as const, null as Parked | null)
// The question this chat's last answer closed on, until the person writes again: what a typed "yes" answers.
const mine = atom({ plugin: 'brief', key: 'mine' } as const, null as Question | null)

// Whether the strip is drawn in this session.
const isShown = atom({ plugin: 'brief', key: 'shown' } as const, true)

const CARDS_REQUEST = 'Show my open questions as cards (from the strip).'

const PICKED = '#C9F2D0'
const PICKED_INK = '#14401F'
const PROGRESS = '#2E9E4F'

/** The pressed answer's box. A border would make it three rows tall in a terminal. */
function green(surface: string) {
  return {
    flexShrink: 0,
    backgroundColor: PICKED,
    paddingX: 1,
    ...(surface === 'terminal' ? {} : { borderStyle: 'round' as const, borderColor: PICKED }),
  } as const
}

/** A turn ended: free the button if that was the cards turn, keep it held if the request is still queued. */
export function afterTurn(asked: number): number {
  return asked < 0 ? 0 : asked
}

export const IDLE_LINES = [
  'Nothing is waiting on you. Suspicious.',
  'All clear. Even the bots are bored.',
  'You answered everything. Who are you?',
  'Empty. I could make up a question, if you miss me.',
  'Inbox zero has a cousin. You just met it.',
  'No decisions left. You may now choose what to have for lunch.',
  'All done. I will pretend to look busy.',
  'Nothing here. Please do not start a new project to celebrate.',
  'Clean strip. Take a screenshot, nobody will believe you.',
  'The queue is empty. The agents are playing cards.',
  'No questions. This line is unemployed too.',
  'Quiet. Too quiet.',
]

/** A line for an empty strip, never the same one twice in a row. */
export function nextIdle(last: number, random: number): number {
  const i = Math.min(IDLE_LINES.length - 1, Math.floor(random * IDLE_LINES.length))
  return i === last ? (i + 1) % IDLE_LINES.length : i
}

export function pick(cur: Pick[], q: string, answer: string): Pick[] {
  return [...cur.filter(x => x.q !== q), { q, answer }]
}

/** Is a cards request still on its way? A stuck one frees the button after half an hour. */
export function isAsking(asked: number, at: number): boolean {
  return asked !== 0 && at - Math.abs(asked) < 30 * 60000
}

/** An unanswered Morning first, the rest in their order. */
export function morningFirst(items: Question[]): Question[] {
  const isMorning = (x: Question) => x.src?.startsWith('morning:') === true
  return [...items.filter(isMorning), ...items.filter(x => !isMorning(x))]
}

/** The list, or null when the text isn't a JSON list (a file caught half written: never write over it). */
export function parse(text: string): Question[] | null {
  let data: unknown
  try {
    data = JSON.parse(text)
  } catch {
    return null
  }
  if (!Array.isArray(data)) return null
  const items = data
    .filter((x): x is Question => typeof x === 'object' && x !== null && typeof (x as Question).q === 'string' && (x as Question).q.trim() !== '')
    .map(x => ({
      q: x.q.trim(),
      since: typeof x.since === 'string' ? x.since : undefined,
      where: typeof x.where === 'string' ? x.where : undefined,
      answers: answersOf(x.answers),
      src: typeof x.src === 'string' ? x.src : undefined,
      session: typeof x.session === 'string' ? x.session : undefined,
      context: contextOf(x.context),
    }))
  return morningFirst(items)
}

export function answersOf(raw: unknown): string[] {
  if (!Array.isArray(raw)) return ['Yes', 'No']
  const out = raw.filter((a): a is string => typeof a === 'string' && a.trim() !== '').map(a => a.trim()).slice(0, 4)
  return out.length > 0 ? out : ['Yes', 'No']
}

export function answerLine(q: string, answer: string): string {
  return `${q} — ${answer}\n`
}

/**
 * How an answer goes into the message box: in place of this question's earlier answer when the draft can be read and
 * has one, else at the end. (Where the draft can't be read, both lines stay, and the last one counts.)
 */
export function fillFor(draft: string, q: string, answer: string): { text: string; mode: 'replace' | 'append' } {
  const lines = draft.split('\n')
  const at = lines.findIndex(l => l.startsWith(`${q} — `))
  if (at < 0) return { text: `${draft === '' || draft.endsWith('\n') ? '' : '\n'}${answerLine(q, answer)}`, mode: 'append' }
  const rest = lines.filter((l, i) => i === at || !l.startsWith(`${q} — `))
  rest[at] = answerLine(q, answer).trimEnd()
  return { text: rest.join('\n'), mode: 'replace' }
}

/** Several answers at once, by the same rule: the whole draft when a line of it changes, else only what is added. */
export function fillAll(draft: string, answers: { q: string; answer: string }[]): { text: string; mode: 'replace' | 'append' } {
  let text = draft
  let isReplaced = false
  for (const a of answers) {
    const f = fillFor(text, a.q, a.answer)
    text = f.mode === 'replace' ? f.text : text + f.text
    if (f.mode === 'replace') isReplaced = true
  }
  return isReplaced ? { text, mode: 'replace' } : { text: text.slice(draft.length), mode: 'append' }
}

/** The strip's questions that a set of question buttons answered, as reply lines. A button's text starts with the strip's words. */
export function linesFrom(items: Question[], answers: unknown): string {
  if (!answers || typeof answers !== 'object') return ''
  let out = ''
  for (const [k, v] of Object.entries(answers)) {
    const x = items.filter(i => k.startsWith(i.q)).sort((a, b) => b.q.length - a.q.length)[0]
    if (x && typeof v === 'string' && v.trim() !== '') out += answerLine(x.q, v.replace(/\s+/g, ' ').trim())
  }
  return out
}

export function age(since: string | undefined, at: number): string {
  if (!since) return ''
  const t = Date.parse(since)
  if (Number.isNaN(t) || at <= 0) return ''
  const min = Math.max(0, Math.round((at - t) / 60000))
  if (min < 60) return `${min} min`
  const h = Math.floor(min / 60)
  if (h < 24) return `${h} h`
  return `${Math.floor(h / 24)} d`
}

/** Words that open a question of its own, so "Should I merge or wait?" is never read as two choices. */
const ASKS = /^(?:should|shall|do|does|did|is|are|was|were|can|could|will|would|have|has|may|want|what|which|who|when|where|why|how|האם|מה|מי|איזה|איזו|מתי|איפה|למה|איך|כמה)(?:\s|$)/i

/** Where the last sentence of a line starts. */
function lastSentence(line: string): number {
  let cut = 0
  for (const b of line.slice(0, -1).matchAll(/[.!?]\s+/g)) cut = (b.index ?? 0) + b[0].length
  return cut
}

/** The answers in "A, B or C", or null when the words are not a short list of choices. */
function choicesIn(words: string): string[] | null {
  if (words.length > 80 || !/\s(or|או)\s/i.test(` ${words} `)) return null
  const parts = words.split(/,\s*(?:or\s+)?|\s+or\s+|\s+או\s+/i).map(a => a.trim()).filter(a => a !== '')
  if (parts.length < 2 || parts.length > 4 || parts.some(a => a.length > 24)) return null
  return parts.map(a => a.charAt(0).toUpperCase() + a.slice(1))
}

/**
 * The question an answer closes on, or null. Only a question that ends the answer's last line counts (not one in
 * a code block, a URL's "?", or a question the paragraph then answers itself). Its answers come from an explicit
 * "A or B" after it, with or without a question mark of its own; otherwise Yes and No.
 */
export function closingQuestion(text: string): Question | null {
  if ((text.match(/```/g) ?? []).length % 2 === 1) return null
  const paras = text.split(/\n\s*\n/).map(p => p.replace(/\s+$/, '')).filter(p => p.trim() !== '')
  const last = paras[paras.length - 1]
  if (!last || last.length > 400 || /^\s*```/.test(last) || /^( {4}|\t)/.test(last)) return null
  const lines = last.split('\n')
  const line = (lines[lines.length - 1] ?? '').replace(/^\s*(?:[-*>]|\d+\.)\s+/, '').replace(/[*_`]/g, '').trim()
  const m = /^(.*\?)(?:\s+(.*))?$/.exec(line)
  if (!m) return null
  let head = m[1] ?? ''
  let tail = (m[2] ?? '').replace(/[.!]+$/, '').trim()
  let cut = lastSentence(head)
  if (tail === '' && head.slice(0, cut).trimEnd().endsWith('?')) {
    // "Merge it? Yes or not yet?": the last sentence is the choices, and the one before it is the question.
    const choices = head.slice(cut, -1).trim()
    if (choicesIn(choices) && !ASKS.test(choices)) {
      head = head.slice(0, cut).trimEnd()
      tail = choices
      cut = lastSentence(head)
    }
  }
  const q = head.slice(cut).trim()
  if (q.length < 8) return null
  if (tail === '') return { q, answers: ['Yes', 'No'], src: 'chat' }
  const answers = choicesIn(tail)
  if (!answers) return null // the paragraph goes on: not a closing question
  return { q, answers, src: 'chat' }
}

/** What a reply leaves: this session's chat question goes, and so does any question the reply answers. */
export function afterReply(items: Question[], reply: string, session: string): Question[] {
  return items.filter(x => !(x.src === 'chat' && x.session === session) && !reply.includes(`${x.q} — `))
}

/** The answer a reply gives to a question ("<q> — <answer>"), or null. */
export function answerTo(q: string, reply: string): string | null {
  const at = reply.lastIndexOf(`${q} — `) // the last answer counts
  if (at < 0) return null
  return reply.slice(at + q.length + 3).split('\n')[0]?.trim() ?? ''
}

/** A session's new closing question: replaces that session's last one; one HQ already lists isn't added twice. */
export function withQuestion(items: Question[], q: Question, since: string, session: string): Question[] {
  const rest = items.filter(x => !(x.src === 'chat' && (x.session === session || x.q === q.q)))
  if (rest.some(x => x.q === q.q)) return rest
  return [...rest, { ...q, since, session }]
}

/**
 * The questions a typed message answers when it is only an answer's words ("yes"), capitals aside. Only questions this
 * chat asked: its own, one a tool lists for this chat (`ids`: its session ids), or one in the words it just asked in.
 * Another chat's question is never cleared this way, even when it is the only one on the strip.
 */
export function typedAnswers(items: Question[], text: string, asked: Question | null, ids: string[]): Pick[] {
  const said = text.trim().toLowerCase()
  const isHere = (x: Question) => {
    if (x.src === 'chat') return x.session !== undefined && ids.includes(x.session)
    if (x.src?.startsWith('session:')) return ids.includes(x.src.slice('session:'.length))
    return x.q === asked?.q
  }
  return items.filter(isHere).flatMap(x => {
    const answer = (x.answers ?? ['Yes', 'No']).find(a => a.toLowerCase() === said)
    return answer === undefined ? [] : [{ q: x.q, answer }]
  })
}

/**
 * The day whose Morning cards a message answers, or null. Known by its form (a line that ends with the day, then
 * numbered cards), since the words are in the person's own language: "Morning answers 2026-12-28:", "1. [Inbox] ... — Got it".
 */
export function cardsAnswered(text: string): string | null {
  return /(?:^|\n)[^\n]*(\d{4}-\d{2}-\d{2}):[ \t]*\r?\n1\. \[[^\]\n]+\] [^\n]* — [^\n]*\S/.exec(text)?.[1] ?? null
}

/** The address of the pull request a question came from, or null. Only a plain GitHub one is ever given to `gh`. */
export function pullOf(src: string | undefined): string | null {
  return /^pr:(https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/pull\/\d+)(?:#look)?$/.exec(src ?? '')?.[1] ?? null
}

/** An answer that leaves the source open, so the hourly sync would list it again: hidden for a day instead. */
export function isLater(answer: string): boolean {
  return /^(not yet|later|skip|look at it)$/i.test(answer.trim())
}

async function files($: EngineInterface): Promise<{ file: string; dismissed: string } | null> {
  const file = listFile(await $.env.get('HOME'), await $.env.get('BRIEF_OPEN_QUESTIONS'))
  if (!file) return null
  try {
    if (!(await $.fs.exists(file))) return null
  } catch {
    return null
  }
  return { file, dismissed: dismissedFile(file) }
}

/** Write a whole new file and move it into place, so a reader never finds it half written. */
async function put($: EngineInterface, list: string, path: string, text: string) {
  const tmp = `${path}.${await $.session.id()}.tmp`
  await $.fs.write(tmp, text)
  if (!(await $.fs.exists(list))) {
    await $.fs.remove(tmp) // turned off meanwhile: don't bring the list (or its dismissed file) back
    return
  }
  await $.fs.rename(tmp, path)
}

/** The list on disk; null when the option is off or the file can't be read as a list right now. */
async function current($: EngineInterface): Promise<Question[] | null> {
  const f = await files($)
  if (!f) return null
  try {
    return parse(await $.fs.read(f.file))
  } catch {
    return null
  }
}

/** Read, change and write back in one go, re-reading right before the write so another writer's items stay. */
async function change($: EngineInterface, fn: (items: Question[]) => Question[]) {
  const f = await files($)
  if (!f) return
  const items = await current($)
  if (!items) return
  const next = fn(items)
  if (JSON.stringify(next) === JSON.stringify(items)) return
  await put($, f.file, f.file, JSON.stringify(next, null, 1))
  await update($, list, () => next)
  await settle($, next)
}

type Line = { line: string; on: boolean }

// The empty strip's line, one for all open windows and kept from session to session, in a file next to the list: `on`
// while the list is empty, and afterwards the last line shown, so the next one differs. Another reader may pick the
// line too, so any short text counts. This copy serves when the file can't be read.
let ownLine: Line = { line: '', on: false }

async function sharedLine($: EngineInterface): Promise<Line> {
  const f = await files($)
  try {
    const d = JSON.parse(await $.fs.read(emptyFile(f?.file ?? ''))) as Partial<Line> | null
    return { line: contextOf([d?.line])?.[0] ?? '', on: d?.on === true }
  } catch {
    return ownLine
  }
}

async function shareLine($: EngineInterface, l: Line) {
  ownLine = l
  try {
    const f = await files($)
    if (f) await put($, f.file, emptyFile(f.file), JSON.stringify(l))
  } catch {
    // only a joke: it never stops the strip
  }
}

/** After the list changes: drop the marks and panel answers of questions that left, and choose a line when it empties. */
async function settle($: EngineInterface, items: Question[]) {
  await update($, picks, cur => {
    const left = cur.filter(x => items.some(i => i.q === x.q))
    return left.length === cur.length ? cur : left
  })
  // An answer must not wait in the panel for a later question in the same words.
  const d = await read($, deck)
  if (d) await update($, replies, cur => live(d, cur, items))
  await update($, parked, cur => {
    const left = cur && live(cur.deck, cur.replies, items)
    return cur && left && left !== cur.replies ? { deck: cur.deck, replies: left } : cur
  })
  const kept = await sharedLine($)
  if (items.length > 0) {
    if (kept.on) await shareLine($, { ...kept, on: false })
    await update($, empty, () => '')
    return
  }
  // Whoever sees the list empty first picks the line; the others show the same one.
  let line = kept.on ? kept.line : ''
  if (line === '') {
    line = IDLE_LINES[nextIdle(IDLE_LINES.indexOf(kept.line), Math.random())] ?? ''
    await shareLine($, { line, on: true })
  }
  await update($, empty, () => line)
}

/**
 * Show a deck in the panel. False when nothing here can draw it now (a phone, a narrow terminal, a run with nobody
 * there); then it is closed again, so it doesn't come up later next to the fallback.
 */
async function show($: EngineInterface, d: Deck): Promise<boolean> {
  const was = await read($, deck)
  const cur = was ? { deck: was, replies: await read($, replies) } : null
  const held = await read($, parked)
  const kept = carried(cur?.deck.from === d.from ? cur : held, d)
  if (cur && cur.deck.from !== d.from) await update($, parked, () => (answered(cur.replies) > 0 ? cur : null))
  else if (held?.deck.from === d.from) await update($, parked, () => null)
  await update($, deck, () => d)
  await update($, replies, () => kept)
  await update($, ticks, () => [])
  await update($, place, () => nextOpen(d, kept, -1))
  try {
    if ((await $.ui.open({ id: PANE, title: d.header })).isPlaced) return true
    await $.ui.close({ id: PANE })
  } catch {
    // no panel here: the caller falls back
  }
  return false
}

/** Move to card `i`, with a pick card's ticks as they were answered. */
async function go($: EngineInterface, d: Deck, i: number) {
  const c = d.cards[i]
  const v = c?.kind === 'pick' ? (await read($, replies))[String(c.n)] : undefined
  const on = v === undefined ? [] : v.split(' | ')
  await update($, ticks, () => (c ? c.answers.filter(a => on.includes(a)) : []))
  await update($, place, () => i)
}

/** Answer card `i` (or skip it: an answer it already has stays) and go on. */
async function reply($: EngineInterface, d: Deck, i: number, value: string) {
  const n = String(d.cards[i]?.n)
  await update($, replies, cur => (value === SKIPPED && n in cur ? cur : { ...cur, [n]: value }))
  await go($, d, nextOpen(d, await read($, replies), i))
}

// The skipped cards' lines of the last Morning message made here: such a line is no answer to a question on the strip.
let passedOver: string[] = []

/** Every answer into the message box, for the person to send. The panel closes only once the box holds them. */
async function putAnswers($: EngineInterface, d: Deck) {
  const got = await read($, replies)
  const draft = (await $.prompt.read()).text
  const given = answersIn(d, got)
  const fill = d.from === 'strip'
    ? fillAll(draft, given)
    : { text: `${draft === '' || draft.endsWith('\n') ? '' : '\n'}${fileMessage(d, got)}`, mode: 'append' as const }
  if (!(await $.prompt.fill(fill)).isFilled) {
    $.ui.toast("The message box didn't take your answers. They are still in the panel: press again.")
    return
  }
  if (d.from === 'file') passedOver = skippedLines(d, got)
  if (d.from === 'strip') for (const a of given) await update($, picks, cur => pick(cur, a.q, a.answer))
  await update($, deck, () => null)
  await update($, replies, () => ({}))
  await $.ui.close({ id: PANE })
}

async function dismiss($: EngineInterface, src: string) {
  const f = await files($)
  if (!f) return
  let map: Record<string, string> = {}
  try {
    const data: unknown = JSON.parse(await $.fs.read(f.dismissed))
    if (data && typeof data === 'object' && !Array.isArray(data)) map = data as Record<string, string>
  } catch {
    map = {}
  }
  const at = await $.clock.now()
  for (const [k, v] of Object.entries(map)) if (at - Date.parse(v) > 86400000 || Number.isNaN(Date.parse(v))) delete map[k]
  map[src] = new Date(at).toISOString()
  await put($, f.file, f.dismissed, JSON.stringify(map, null, 1))
}

type Answered = { src?: string; q: string; at: string }

// As long as "Not yet" hides a source, and as hq's sync looks back (ANSWERED_FOR there).
const DAY_MS = 24 * 60 * 60000

/** Write down answered questions (source, words, time) next to the list. Records older than a day go. */
async function recordAnswered($: EngineInterface, items: Question[]) {
  const f = await files($)
  if (!f || items.length === 0) return
  let old: Answered[] = []
  try {
    const data: unknown = JSON.parse(await $.fs.read(answeredFile(f.file)))
    if (Array.isArray(data)) old = data.filter((r): r is Answered => typeof r?.q === 'string' && typeof r.at === 'string')
  } catch {
    // none yet, or not readable: start again
  }
  const at = await $.clock.now()
  const kept = old.filter(r => Math.abs(at - Date.parse(r.at)) < DAY_MS && !items.some(x => x.q === r.q && x.src === r.src))
  const added = items.map(x => ({ src: x.src, q: x.q, at: new Date(at).toISOString() }))
  await put($, f.file, answeredFile(f.file), JSON.stringify([...kept, ...added], null, 1))
}

/**
 * A reply: drop what it answers and this session's chat question; a "Not yet" on a listed source hides it a day.
 * What it answers is written down first, so a sync that runs in between can't add it back. Not Morning's question: it
 * has its own mark (morningDone), and should come back when its cards were opened and never answered.
 */
async function onReply($: EngineInterface, message: string) {
  const text = message.split('\n').filter(l => !passedOver.includes(l.trimEnd())).join('\n')
  const items = await current($)
  if (!items) return
  const day = cardsAnswered(message)
  if (day) await morningDone($, day)
  const session = await $.session.id()
  try {
    await recordAnswered($, items.filter(x => answerTo(x.q, text) !== null && !x.src?.startsWith('morning:')))
  } catch {
    // the answer still takes its question off the list
  }
  for (const x of items) {
    const a = answerTo(x.q, text)
    if (a !== null && x.src && x.src !== 'chat' && isLater(a)) await dismiss($, x.src)
  }
  await change($, cur => afterReply(cur, text, session))
}

/**
 * Morning's cards were answered: its question leaves the strip, and an empty file next to the list tells hq's hourly
 * sync not to add it again (the same file its `cards-answered` makes).
 */
async function morningDone($: EngineInterface, day: string) {
  const f = await files($)
  if (f) await put($, f.file, `${f.file.replace(/\.json$/, '')}-morning-${day}`, '')
  await change($, items => items.filter(x => x.src !== `morning:${day}`))
}

// The desktop app's PATH can be shorter than the terminal's, so gh is also looked for where installers put it.
const GH = ['gh', '/opt/homebrew/bin/gh', '/usr/local/bin/gh']
const CHECK_EVERY = 5 * 60000
let checkedAt = 0

/** Whether GitHub says this pull request is merged or closed. No answer means no. */
async function isClosed($: EngineInterface, url: string): Promise<boolean> {
  for (const gh of GH) {
    try {
      const r = await $.process.run([gh, 'pr', 'view', url, '--json', 'state'], { timeoutMs: 10000 })
      if (r.exitCode !== 0) return false
      return /^(MERGED|CLOSED)$/.test(String((JSON.parse(r.stdout) as { state?: unknown }).state))
    } catch {
      // not here: try the next place
    }
  }
  return false
}

/** Questions about pull requests that were merged or closed meanwhile, here or anywhere, leave the list. */
async function dropClosed($: EngineInterface) {
  checkedAt = await $.clock.now()
  const urls = [...new Set(((await current($)) ?? []).flatMap(x => pullOf(x.src) ?? []))].slice(0, 20)
  const closed: string[] = []
  await Promise.all(urls.map(async u => { if (await isClosed($, u)) closed.push(u) }))
  if (closed.length > 0) await change($, items => items.filter(x => !closed.includes(pullOf(x.src) ?? '')))
}

/** The timer's round: the list, and every few minutes, where the strip is drawn, its pull requests. */
async function tick($: EngineInterface) {
  await refresh($)
  if ((await read($, isShown)) && (await $.clock.now()) - checkedAt >= CHECK_EVERY) await dropClosed($)
}

/** A typed message as the reply lines it stands for: only an answer's words, to a question this chat asked. */
async function asReply($: EngineInterface, text: string): Promise<string> {
  // The desktop app's own id for this chat is the one HQ lists a waiting session under.
  const ids = [await $.session.id(), await $.env.get('CLAUDE_CODE_HOST_SESSION_ID')].filter((x): x is string => !!x)
  const given = typedAnswers((await current($)) ?? [], text, await read($, mine), ids)
  return given.length === 0 ? text : given.map(a => answerLine(a.q, a.answer)).join('')
}

// Found once per session, and again only when the session moves to another folder.
let found: { root: string; at: Place } | null = null

/** Where this session works. */
async function whereAmI($: EngineInterface): Promise<Place> {
  let root: string
  try {
    root = await $.session.root()
  } catch {
    return { isShown: true, name: undefined }
  }
  if (found?.root !== root) found = { root, at: await placeOf($, root) }
  return found.at
}

async function refresh($: EngineInterface) {
  const items = await current($)
  const f = items ? null : await files($)
  const at = await $.clock.now()
  if (items || f) {
    const { isShown: is } = await whereAmI($)
    await update($, isShown, () => is) // before the list, so a strip that stays hidden never flashes
  }
  if (items) {
    await update($, list, () => items)
    await settle($, items)
  } else if (!f) await update($, list, () => []) // off: nothing shown; a half-written file keeps what was shown
  await update($, isOn, () => items !== null || f !== null)
  await update($, now, () => at)
  await moreTimes($)
}

export const register: Register = (on, options) => {
  times(on, options) // the other option of this module: a time under each message

  on('session.start', async ($, e, next) => {
    found = null
    await startTimes($)
    await refresh($)
    $.clock.every(20000, () => tick($))
    try {
      const f = await files($)
      if (f) {
        await $.tool.register({
          name: 'show_cards',
          description: `Show checked cards in a panel beside the chat, one at a time, with no more model calls. First write the output of \`morning.py cards\` to ${cardsFile(f.file)}; this reads that file once and removes it. Takes no input. Says whether the panel is on screen; when it isn't, use the skill's other way to show them.`,
          inputSchema: { type: 'object', properties: {} },
        })
      }
    } catch {
      // without the tool, Morning shows its cards the way it did before
    }
    return next(e)
  })

  on('tool.run', { tool: 'mcp__brief__show_cards' }, async $ => {
    const f = await files($)
    if (!f) return { result: 'Not shown: the Open questions option is off.' }
    let d: Deck | null = null
    try {
      d = deckOf(await $.fs.read(cardsFile(f.file)))
      await $.fs.remove(cardsFile(f.file))
    } catch {
      // no file, or it couldn't be removed: a deck that was read is still shown
    }
    if (!d) return { result: `Not shown: ${cardsFile(f.file)} is missing or isn't the output of morning.py cards.` }
    return { result: (await show($, d)) ? `Shown: ${d.cards.length} cards.` : 'Not shown: nothing here can draw the panel.' }
  }).catch(() => ({ result: 'Not shown: the panel failed.' }))

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Button, Input, Link, Progress, Text } = $.ui.resolve(e)
    const d = await read($, deck)
    if (!d) return <Text dimColor>No cards.</Text>
    const got = await read($, replies)
    const bar = progress(d, got)
    if (e.props.placement === 'widget') return <Text>{bar}</Text>
    const at = await read($, place)
    const ticked = await read($, ticks)
    const L = d.labels
    const c = d.cards[at]
    const top = (
      <Box flexDirection="column" gap="sm">
        <Progress label={d.header} value={answered(got)} max={d.cards.length} valueText={bar} color={PROGRESS} />
        <Box flexDirection="row" gap="sm">
          {at > 0 ? <Button key="back" label={L.back} onPress={() => go($, d, at - 1)} /> : null}
          {c ? <Button key="skip" label={L.skip} onPress={() => reply($, d, at, SKIPPED)} /> : null}
        </Box>
      </Box>
    )
    if (!c) {
      return (
        <Box flexDirection="column" gap="md">
          {top}
          <Text bold>{L.summary}</Text>
          {d.cards.map((x, i) => {
            const v = got[String(x.n)]
            return (
              <Button key={`sum${x.n}`} plain label={`${x.n}. ${x.title}`} onPress={() => go($, d, i)}>
                <Text wrap="wrap" dir={x.dir ?? d.dir}>{x.n}. {x.title} <Text dimColor>— {v === undefined || v === SKIPPED ? L.skipped : v}</Text></Text>
              </Button>
            )
          })}
          {answered(got) > 0 ? <Button key="send" variant="primary" label={L.send} onPress={() => putAnswers($, d)} /> : null}
        </Box>
      )
    }
    const mine = got[String(c.n)]
    const dir = c.dir ?? d.dir
    return (
      <Box flexDirection="column" gap="md">
        {top}
        <Text dimColor dir={dir}>{c.tag}</Text>
        <Text bold wrap="wrap" dir={dir}>{c.n}. {c.title}</Text>
        {c.context.map(x => <Text wrap="wrap" dir={dir}>• {x}</Text>)}
        {c.links.map(l => <Link href={l.url} label={l.label} />)}
        <Box flexDirection="row" flexWrap="wrap" gap="sm">
          {c.answers.map((a, j) => {
            if (c.kind === 'pick') {
              const isOn = ticked.includes(a)
              return (
                <Button
                  key={`a${j}`}
                  label={isOn ? `✓ ${a}` : a}
                  onPress={() => update($, ticks, cur => (cur.includes(a) ? cur.filter(x => x !== a) : [...cur, a]))}
                />
              )
            }
            return mine === a ? (
              <Box key={`a${j}`} {...green(e.surface)}>
                <Text color={PICKED_INK}>{a}</Text>
              </Box>
            ) : (
              <Button key={`a${j}`} label={a} onPress={() => reply($, d, at, a)} />
            )
          })}
        </Box>
        {c.kind === 'pick' ? (
          <Box flexDirection="row" gap="sm">
            <Button
              key="add"
              variant="primary"
              label={ticked.length > 0 ? `${L.add} (${ticked.length})` : L.add}
              onPress={() => (ticked.length > 0 ? reply($, d, at, c.answers.filter(a => ticked.includes(a)).join(' | ')) : undefined)}
            />
            <Button key="none" label={L.none} onPress={() => reply($, d, at, L.none ?? 'None')} />
          </Box>
        ) : null}
        <Input
          key={`note${c.n}`}
          placeholder={L.type}
          submitLabel={L.reply}
          onSubmit={v => {
            const words = typed(d, v)
            if (words) void reply($, d, at, words)
          }}
        />
        {mine !== undefined && mine !== SKIPPED && !c.answers.includes(mine) ? <Text dimColor wrap="wrap">✓ {mine}</Text> : null}
      </Box>
    )
  })

  // The cards request's own turn began: only its end frees the button.
  on('turn.start', async ($, e, next) => {
    if (!e.agentId && e.text.includes(CARDS_REQUEST)) await update($, asked, cur => (cur > 0 ? -cur : cur))
    return next(e)
  }).catch(($, e, next) => next(e))

  // Answers picked on the built-in question buttons leave the strip like answers typed in the box.
  on('tool.call', { tool: 'AskUserQuestion' }, async ($, e, next) => {
    const r = await next(e)
    const lines = linesFrom(await read($, list), (r as { result?: { answers?: unknown } }).result?.answers)
    if (lines) await onReply($, lines)
    return r
  }).catch(($, e, next) => next(e))

  // A pull request merged or closed in this chat leaves the strip at once, not at the next round.
  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const r = await next(e)
    try {
      if (/\bgh\s+pr\s+(?:merge|close)\b/.test(e.command)) await dropClosed($)
    } catch {
      // never past here: a hook that fails after `next` could run the command twice
    }
    return r
  })

  on('turn.complete', async ($, e, next) => {
    const r = await next(e)
    if (e.agentId) return r // a subagent's end is not this chat's
    // Free the cards button when its own turn ends, not when a turn that was already running does.
    await update($, asked, afterTurn)
    if (e.reason === 'answer') {
      const session = await $.session.id()
      const q = closingQuestion(r.text ?? '')
      const at = new Date(await $.clock.now()).toISOString()
      const where = q ? contextOf([(await whereAmI($)).name])?.[0] : undefined
      await update($, mine, () => q)
      await change($, items => (q ? withQuestion(items, where ? { ...q, where } : q, at, session) : items.filter(x => !(x.src === 'chat' && x.session === session))))
    }
    await refresh($)
    return r
  }).catch(($, e, next) => next(e))

  // Clearing an answered question must never hold up the prompt: on any failure, the prompt goes on as typed.
  // A message typed while Claude works comes here too, at Enter, with the running turn's id.
  on('prompt.submit', async ($, e, next) => {
    const kind = e.origin.kind
    if (kind === 'composer' || kind === 'bridge') {
      const text = await asReply($, e.text)
      await update($, mine, () => null)
      await onReply($, text)
    }
    return next(e)
  }).catch(($, e, next) => next(e))

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const items = await read($, list)
    if (e.props.hasSurvey || !(await read($, isShown))) return next(e)
    if (items.length === 0) {
      const line = await read($, empty)
      if (!(await read($, isOn)) || !line) return next(e)
      const { Text } = $.ui.resolve(e)
      return <Text dimColor>✓ {line}</Text>
    }
    const at = await read($, now)
    const marks = await read($, picks)
    const asking = isAsking(await read($, asked), at)
    const opened = await read($, open)
    const showAll = await read($, all)
    const { Box, Button, Text } = $.ui.resolve(e)
    const shown = showAll ? items : items.slice(0, 4)
    return (
      <Box flexDirection="column">
        <Box flexDirection="row" gap="sm">
          <Box flexGrow={1}>
            <Text bold>⏳ {items.length} waiting on you <Text dimColor>(tap a question to see all of it)</Text></Text>
          </Box>
          <Button
            key="cards"
            label={asking ? 'On the way…' : 'Answer as cards'}
            onPress={async () => {
              const t = await $.clock.now()
              if (isAsking(await read($, asked), t)) return
              // The panel opens at once, with no model call. Only where it can't be drawn is Claude asked to show them.
              if (await show($, deckFrom(items))) return
              let first = false
              await update($, asked, cur => {
                first = !isAsking(cur, t)
                return first ? t : cur
              })
              if (!first) return
              // Resolves only when that turn starts: don't hold the press open.
              void $.prompt.submit({ text: CARDS_REQUEST }).then(
                r => (r.drop === undefined ? undefined : update($, asked, () => 0)),
                () => update($, asked, () => 0),
              )
            }}
          />
        </Box>
        {shown.map((x, i) => {
          const a = age(x.since, at)
          const mark = marks.find(m => m.q === x.q)
          return (
            <Box key={`row${i}`} flexDirection="column">
            <Box flexDirection="row" gap="sm">
              <Box flexGrow={1} flexShrink={1}>
                <Button
                  key={`t${i}`}
                  plain
                  label={x.q}
                  onPress={() => update($, open, cur => (cur === x.q ? '' : x.q))}
                >
                  <Text wrap={opened === x.q ? 'wrap' : 'truncate-end'}>
                    {i + 1}. {x.q}
                    <Text dimColor>{a ? `  · ${a}` : ''}{x.where && x.where !== 'HQ' ? `  · ${x.where}` : ''}</Text>
                  </Text>
                </Button>
              </Box>
              {(x.answers ?? ['Yes', 'No']).map((ans, j) =>
                mark?.answer === ans ? (
                  <Box key={`q${i}a${j}`} {...green(e.surface)}>
                    <Text color={PICKED_INK}>{ans}</Text>
                  </Box>
                ) : (
                  <Button
                    key={`q${i}a${j}`}
                    label={ans}
                    onPress={async () => {
                      await $.prompt.fill(fillFor((await $.prompt.read()).text, x.q, ans))
                      await update($, picks, cur => pick(cur, x.q, ans))
                    }}
                  />
                ),
              )}
            </Box>
            {opened === x.q ? (x.context ?? []).map(l => <Text dimColor wrap="wrap">   • {l}</Text>) : null}
            </Box>
          )
        })}
        {items.length > 4 ? (
          <Button
            key="more"
            plain
            label={showAll ? 'Show fewer' : `+${items.length - 4} more`}
            onPress={() => update($, all, cur => !cur)}
          />
        ) : null}
      </Box>
    )
  })
}
