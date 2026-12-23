import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Pick, Question } from '../types'

// The Brief plugin's "Open questions" option (off by default). A JSON list of { q, since, answers, src } in one
// file that every tool shares: ~/.local/state/brief/open-questions.json, or the path in $BRIEF_OPEN_QUESTIONS.
// scripts/open_questions.py creates it ("on") and deletes it ("off"); hq's hourly sync adds what it finds. While the
// file is missing this module shows nothing and writes nothing.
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

const list = atom({ plugin: 'brief', key: 'list' } as const, [] as Question[])
const open = atom({ plugin: 'brief', key: 'open' } as const, '')
const all = atom({ plugin: 'brief', key: 'all' } as const, false)
const now = atom({ plugin: 'brief', key: 'now' } as const, 0)
const handled = atom({ plugin: 'brief', key: 'handled' } as const, [] as string[])
// Whether the option is on (the list file is there): an empty strip shows a line only then.
const isOn = atom({ plugin: 'brief', key: 'on' } as const, false)
// The answer pressed for each question: only that answer is drawn green.
const picks = atom({ plugin: 'brief', key: 'picks' } as const, [] as Pick[])
// Which line an empty strip shows; -1 while there are questions.
const idle = atom({ plugin: 'brief', key: 'idle' } as const, -1)
// "Answer as cards": 0 when free, the press time while it waits for its turn, minus that time once its own turn started.
const asked = atom({ plugin: 'brief', key: 'asked' } as const, 0)

const CARDS_REQUEST = 'Show my open questions as cards (from the strip).'

const PICKED = '#C9F2D0'
const PICKED_INK = '#14401F'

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

/** The list, or null when the text isn't a JSON list (a file caught half written: never write over it). */
export function parse(text: string): Question[] | null {
  let data: unknown
  try {
    data = JSON.parse(text)
  } catch {
    return null
  }
  if (!Array.isArray(data)) return null
  return data
    .filter((x): x is Question => typeof x === 'object' && x !== null && typeof (x as Question).q === 'string' && (x as Question).q.trim() !== '')
    .map(x => ({
      q: x.q.trim(),
      since: typeof x.since === 'string' ? x.since : undefined,
      where: typeof x.where === 'string' ? x.where : undefined,
      answers: answersOf(x.answers),
      src: typeof x.src === 'string' ? x.src : undefined,
      session: typeof x.session === 'string' ? x.session : undefined,
    }))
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

/**
 * The question an answer closes on, or null. Only a question that ends the answer's last line counts (not one in
 * a code block, a URL's "?", or a question the paragraph then answers itself). Its answers come from an explicit
 * "A or B" after it; otherwise Yes and No.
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
  const head = m[1] ?? ''
  const tail = (m[2] ?? '').replace(/[.!]+$/, '').trim()
  let cut = 0
  for (const b of head.slice(0, -1).matchAll(/[.!?]\s+/g)) cut = (b.index ?? 0) + b[0].length
  const q = head.slice(cut).trim()
  if (q.length < 8) return null
  let answers = ['Yes', 'No']
  if (tail !== '') {
    if (tail.length > 80 || !/\s(or|או)\s/i.test(` ${tail} `)) return null // the paragraph goes on: not a closing question
    const parts = tail.split(/,\s*(?:or\s+)?|\s+or\s+|\s+או\s+/i).map(a => a.trim()).filter(a => a !== '')
    if (parts.length < 2 || parts.length > 4 || parts.some(a => a.length > 24)) return null
    answers = parts.map(a => a.charAt(0).toUpperCase() + a.slice(1))
  }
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

export function isLater(answer: string): boolean {
  return /^(not yet|later|skip)$/i.test(answer.trim())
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

let lastIdle = -1

/** After the list changes: drop the marks of questions that left, and choose a line when it empties. */
async function settle($: EngineInterface, items: Question[]) {
  await update($, picks, cur => {
    const live = cur.filter(x => items.some(i => i.q === x.q))
    return live.length === cur.length ? cur : live
  })
  await update($, idle, cur => (items.length > 0 ? -1 : cur < 0 ? nextIdle(lastIdle, Math.random()) : cur))
  const line = await read($, idle)
  if (line >= 0) lastIdle = line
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

/** A reply: drop what it answers and this session's chat question; a "Not yet" on a listed source hides it a day. */
async function onReply($: EngineInterface, text: string) {
  const items = await current($)
  if (!items) return
  const session = await $.session.id()
  for (const x of items) {
    const a = answerTo(x.q, text)
    if (a !== null && x.src && x.src !== 'chat' && isLater(a)) await dismiss($, x.src)
  }
  await change($, cur => afterReply(cur, text, session))
}

async function refresh($: EngineInterface) {
  const items = await current($)
  const f = items ? null : await files($)
  const at = await $.clock.now()
  if (items) {
    await update($, list, () => items)
    await settle($, items)
  } else if (!f) await update($, list, () => []) // off: nothing shown; a half-written file keeps what was shown
  await update($, isOn, () => items !== null || f !== null)
  await update($, now, () => at)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await refresh($)
    $.clock.every(20000, () => refresh($))
    return next(e)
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

  on('turn.complete', async ($, e, next) => {
    const r = await next(e)
    if (e.agentId) return r // a subagent's end is not this chat's
    // Free the cards button when its own turn ends, not when a turn that was already running does.
    await update($, asked, afterTurn)
    if (e.reason === 'answer') {
      const session = await $.session.id()
      const q = closingQuestion(r.text ?? '')
      const at = new Date(await $.clock.now()).toISOString()
      await change($, items => (q ? withQuestion(items, q, at, session) : items.filter(x => !(x.src === 'chat' && x.session === session))))
    }
    await refresh($)
    return r
  }).catch(($, e, next) => next(e))

  // Clearing an answered question must never hold up the prompt: on any failure, the prompt goes on as typed.
  on('prompt.submit', async ($, e, next) => {
    const kind = e.origin.kind
    if (kind === 'composer' || kind === 'bridge') await onReply($, e.text)
    return next(e)
  }).catch(($, e, next) => next(e))

  // A reply sent while a turn runs does not pass prompt.submit: read it from its transcript row, once per row
  // (a redraw of an old row, on scrolling or resuming, must not clear a newer question with the same words).
  on('ui.render', { component: 'UserMessage' }, async ($, e, next) => {
    const kind = e.props.origin.kind
    if ((kind === 'composer' || kind === 'bridge') && e.props.text.includes(' — ')) {
      const seen = await read($, handled)
      if (!seen.includes(e.props.text)) {
        await update($, handled, cur => [...cur, e.props.text].slice(-200))
        const items = await read($, list)
        if (items.some(x => e.props.text.includes(`${x.q} — `))) await onReply($, e.props.text)
      }
    }
    return next(e)
  }).catch(($, e, next) => next(e))

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const items = await read($, list)
    if (e.props.hasSurvey) return next(e)
    if (items.length === 0) {
      const line = IDLE_LINES[await read($, idle)]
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
            <Box key={`row${i}`} flexDirection="row" gap="sm">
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
                  <Box
                    key={`q${i}a${j}`}
                    flexShrink={0}
                    backgroundColor={PICKED}
                    paddingX={1}
                    {...(e.surface === 'terminal' ? {} : { borderStyle: 'round' as const, borderColor: PICKED })}
                  >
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
