import type { Card, Deck, Parked, Question, Replies } from '../types'

// The cards panel's data: decks, where to go next, and the message its answers become. No drawing and no files here.

// The panel's words. A cards file may carry its own (Morning in another language), under the same names.
const LABELS: Record<string, string> = {
  back: 'Back', skip: 'Skip', add: 'Add selected', none: 'None', progress: '{done} of {total} answered',
  send: 'Put answers in my message', summary: 'Your answers', skipped: 'skipped', header: 'Open questions', note: 'note',
  type: 'Or type your own answer', reply: 'Reply',
}

/** What a skipped card holds: no button and no typed answer can be this. */
export const SKIPPED = '\u0000skipped'

const NOTE_MAX = 300
const TITLE_MAX = 70

const text = (v: unknown): string => (typeof v === 'string' ? v.replace(/[\x00-\x1f\x7f\s]+/g, ' ').trim() : '')
const texts = (v: unknown): string[] => (Array.isArray(v) ? v.map(text).filter(t => t !== '') : [])
const obj = (v: unknown): Record<string, unknown> => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {})

const dirOf = (v: unknown): 'ltr' | 'rtl' | undefined => (v === 'ltr' || v === 'rtl' ? v : undefined)

/** A question's context: up to three short lines, as plain text (no control or direction-changing characters). */
export function contextOf(v: unknown): string[] | undefined {
  const out = texts(v).map(t => t.replace(/[\u200b\u202a-\u202e\u2060\u2066-\u2069\ufeff]/g, '').slice(0, 200)).filter(t => t !== '').slice(0, 3)
  return out.length > 0 ? out : undefined
}

/** A plain web address, or ''. */
export function webLink(v: unknown): string {
  return typeof v === 'string' && /^https?:\/\/[^\s"'<>`\\]+$/.test(v) && v.length <= 2000 ? v : ''
}

/**
 * The deck in a checked cards file (what `morning.py cards` prints), or null when the text isn't one. Every card must
 * carry its own number: the answers go back by number, so a file the helper didn't number is refused, never guessed.
 */
export function deckOf(raw: string): Deck | null {
  let data: unknown
  try {
    data = JSON.parse(raw)
  } catch {
    return null
  }
  const d = obj(data)
  if (!Array.isArray(d.cards) || d.cards.length === 0) return null
  const labels = { ...LABELS }
  for (const [k, v] of Object.entries(obj(d.labels))) {
    // The helper's English "Send answers" would say more than the button does: nothing is sent until the person sends it.
    if (k in LABELS && text(v) && v !== 'Send answers') labels[k] = text(v)
  }
  const cards: Card[] = []
  for (const one of d.cards) {
    const c = obj(one)
    const kind = c.kind === 'pick' ? 'pick' : c.kind === 'ask' ? 'ask' : 'info'
    const card: Card = {
      n: typeof c.n === 'number' ? c.n : 0,
      tag: text(c.tag),
      kind,
      title: text(c.title),
      context: texts(c.context),
      links: (Array.isArray(c.links) ? c.links : []).map(obj).flatMap(l => {
        const url = webLink(l.url)
        return url ? [{ label: text(l.label) || url, url }] : []
      }),
      answers: texts(kind === 'pick' ? c.options : c.answers),
      dir: dirOf(c.dir),
    }
    // One card the panel can't show means the whole deck isn't shown: the text list has them all.
    if (!Number.isInteger(card.n) || card.n < 1 || cards.some(x => x.n === card.n) || !card.title || card.answers.length === 0) return null
    cards.push(card)
  }
  return { from: 'file', header: `${labels.header}${text(d.date) ? ` ${text(d.date)}` : ''}`, labels, dir: dirOf(d.dir), cards }
}

const SOURCES: Record<string, string> = { pr: 'Pull request', session: 'A session', chat: 'A chat', morning: 'Morning', hq: 'HQ' }

/** The strip's questions as cards, each question once. */
export function deckFrom(items: Question[]): Deck {
  const once = items.filter((x, i) => items.findIndex(y => y.q === x.q) === i)
  return {
    from: 'strip',
    header: 'Open questions',
    labels: { ...LABELS },
    cards: once.map((x, i) => {
      const url = x.src?.startsWith('pr:') ? webLink(x.src.slice(3)) : ''
      return {
        n: i + 1,
        tag: x.where ?? SOURCES[x.src?.split(':')[0] ?? ''] ?? 'Question',
        kind: 'ask' as const,
        title: x.q,
        context: x.context ?? [],
        links: url ? [{ label: 'Pull request', url }] : [],
        answers: x.answers ?? ['Yes', 'No'],
      }
    }),
  }
}

/**
 * Answers given earlier and not put in the message yet, for the same cards in a new deck of the same kind. Morning's
 * must be the same day's and say the same in every part, the link included. The strip's go by words and link: the hourly
 * run may word a question's context anew. A card that appears twice is left open, never guessed.
 */
export function carried(old: Parked | null, next: Deck): Replies {
  const out: Replies = {}
  if (!old || old.deck.from !== next.from || old.deck.header !== next.header) return out
  const key = (c: Card) => JSON.stringify(next.from === 'strip' ? [c.title, c.links] : [c.title, c.tag, c.kind, c.answers, c.context, c.links])
  for (const c of old.deck.cards) {
    const v = old.replies[String(c.n)]
    const same = next.cards.filter(x => key(x) === key(c))
    if (same.length !== 1 || old.deck.cards.filter(x => key(x) === key(c)).length !== 1) continue
    if (v !== undefined && v !== SKIPPED) out[String(same[0]?.n)] = v
  }
  return out
}

/** A strip deck's answers without those whose question left the list; the same object when none did. */
export function live(deck: Deck, replies: Replies, items: Question[]): Replies {
  if (deck.from !== 'strip') return replies
  const gone = deck.cards.filter(c => String(c.n) in replies && !items.some(x => x.q === c.title)).map(c => String(c.n))
  return gone.length === 0 ? replies : Object.fromEntries(Object.entries(replies).filter(([n]) => !gone.includes(n)))
}

/** Where to go after card `at`: the next one with no reply, then an earlier one passed over, then the summary. */
export function nextOpen(deck: Deck, replies: Replies, at: number): number {
  const free = (i: number) => !(String(deck.cards[i]?.n) in replies)
  for (let i = at + 1; i < deck.cards.length; i++) if (free(i)) return i
  for (let i = 0; i < at; i++) if (free(i)) return i
  return deck.cards.length
}

export function answered(replies: Replies): number {
  return Object.values(replies).filter(v => v !== SKIPPED).length
}

export function progress(deck: Deck, replies: Replies): string {
  return (deck.labels.progress ?? '').replace('{done}', String(answered(replies))).replace('{total}', String(deck.cards.length))
}

/** A typed answer: one line, so it can't add a line of its own. Morning's cards mark it as the person's own words. */
export function typed(deck: Deck, words: string): string {
  const w = text(words).slice(0, NOTE_MAX)
  return w === '' || deck.from === 'strip' ? w : `${deck.labels.note}: ${w}`
}

/** A strip deck's answers. A skipped question is left out: its line would clear it from the strip. */
export function answersIn(deck: Deck, replies: Replies): { q: string; answer: string }[] {
  return deck.cards.flatMap(c => {
    const v = replies[String(c.n)]
    return v === undefined || v === SKIPPED ? [] : [{ q: c.title, answer: v }]
  })
}

function cardLine(deck: Deck, c: Card, replies: Replies): string {
  const v = replies[String(c.n)]
  const title = c.title.length > TITLE_MAX ? `${c.title.slice(0, TITLE_MAX - 1)}…` : c.title
  return `${c.n}. [${c.tag}] ${title} — ${v === undefined || v === SKIPPED ? deck.labels.skipped : v}`
}

/** A cards file's answers in the form Morning reads: the header, then one line per card, skipped ones too. */
export function fileMessage(deck: Deck, replies: Replies): string {
  return `${deck.header}:\n${deck.cards.map(c => cardLine(deck, c, replies)).join('\n')}\n`
}

/** The lines of that message that answer nothing. */
export function skippedLines(deck: Deck, replies: Replies): string[] {
  return deck.cards.filter(c => (replies[String(c.n)] ?? SKIPPED) === SKIPPED).map(c => cardLine(deck, c, replies))
}
