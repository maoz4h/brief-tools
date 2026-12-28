import { memberOf, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

// The Brief plugin's "Message times" option (off by default): a small grey time under each message of the chat, yours
// and Claude's. It is on while one empty file is there: ~/.local/state/brief/message-times
// (scripts/message_times.py makes and deletes it). It only draws: the stored messages, and what Claude reads, stay as
// they are. A message whose time isn't known gets no time, never a guess.
export function switchFile(home: string | undefined): string | null {
  const h = (home ?? '').replace(/\/+$/, '')
  return h.startsWith('/') ? `${h}/.local/state/brief/message-times` : null
}

// One value per message id, so a new message redraws its own row only.
const at = { plugin: 'brief', key: 'saidAt' } as const
const ready = { plugin: 'brief', key: 'timesOn' } as const

// The end of the chat's own file that is read for the times of messages from before this window opened. A longer chat's
// oldest messages show no time.
export const TAIL = 16 * 1024 * 1024
const PART = 4 * 1024 * 1024

const past = new Map<string, number>()

/** The id and the time of each chat message in some lines of the chat's file. Lines that aren't whole are skipped. */
export function timesIn(text: string): [string, number][] {
  const out: [string, number][] = []
  for (const line of text.split('\n')) {
    if (!/"type":"(user|assistant)"/.test(line)) continue
    try {
      const d = JSON.parse(line) as { type?: unknown; uuid?: unknown; timestamp?: unknown }
      if (d.type !== 'user' && d.type !== 'assistant') continue
      const t = typeof d.timestamp === 'string' ? Date.parse(d.timestamp) : NaN
      if (typeof d.uuid === 'string' && !Number.isNaN(t)) out.push([d.uuid, t])
    } catch {
      // cut in the middle, or still being written
    }
  }
  return out
}

const two = (n: number) => String(n).padStart(2, '0')

/** "08:35", or with its day when that isn't today: "23 Dec, 08:35" (and the year when it's another one). */
export function clockText(t: number, now: number): string {
  const d = new Date(t)
  const n = new Date(now)
  const time = `${two(d.getHours())}:${two(d.getMinutes())}`
  if (d.toDateString() === n.toDateString()) return time
  const year = d.getFullYear() === n.getFullYear() ? '' : ` ${d.getFullYear()}`
  return `${d.getDate()} ${d.toLocaleString('en-US', { month: 'short' })}${year}, ${time}`
}

async function isOn($: EngineInterface): Promise<boolean> {
  const file = switchFile(await $.env.get('HOME'))
  try {
    return file !== null && (await $.fs.exists(file))
  } catch {
    return false
  }
}

/** How many bytes a text takes in a file. */
function bytes(text: string): number {
  let n = 0
  for (const c of text) {
    const code = c.codePointAt(0) ?? 0
    n += code < 0x80 ? 1 : code < 0x800 ? 2 : code < 0x10000 ? 3 : 4
  }
  return n
}

// Where the next read of the chat's file starts: just after the last whole line that was read.
let seen = 0

/** The times of the lines added to the chat's file since the last read (at first: the end of the file). */
async function readNew($: EngineInterface): Promise<[string, number][]> {
  const { transcriptPath } = await $.session.info()
  if (!transcriptPath) return []
  const { size } = await $.fs.stat(transcriptPath)
  if (size < seen) seen = 0 // the file was written anew
  if (size === seen) return []
  const out: [string, number][] = []
  let rest = ''
  for (let from = Math.max(seen, size - TAIL); from < size; from += PART) {
    const text = rest + (await $.fs.read(transcriptPath, { offset: from, length: Math.min(PART, size - from) }))
    const cut = text.lastIndexOf('\n') + 1
    out.push(...timesIn(text.slice(0, cut)))
    rest = text.slice(cut)
  }
  seen = size - bytes(rest) // a line still being written is read whole next time
  return out
}

/** Called when the session starts (a module has one session.start hook, in open-questions.tsx). */
export async function startTimes($: EngineInterface) {
  const on = await isOn($)
  if (on) {
    try {
      seen = 0
      for (const [id, t] of await readNew($)) past.set(id, t)
    } catch {
      // no file yet, or it can't be read: later reads may find it
    }
  }
  await update($, ready, () => on)
}

/**
 * Gives the messages added since the last look their time. The strip's refresh calls it, every 20 seconds and when a turn
 * ends. (The app skips a plugin's own hook on storing a message, so the times come from the chat's file.)
 */
export async function moreTimes($: EngineInterface) {
  if ((await read($, ready)) !== true) return
  try {
    for (const [id, t] of await readNew($)) if (!past.has(id)) await update($, memberOf(at, { requestId: id }), () => t)
  } catch {
    // tried again at the next look
  }
}

/** When a message was sent, as the text to show; '' when that isn't known or the option is off. */
async function timeOf($: EngineInterface, id: string): Promise<string> {
  if ((await read($, ready)) !== true) return ''
  const t = (await read($, memberOf(at, { requestId: id }))) ?? past.get(id)
  return typeof t === 'number' ? clockText(t, await $.clock.now()) : ''
}

export const times: Register = on => {
  on('ui.render', { component: 'UserMessage' }, async ($, e, next) => {
    const time = e.props.task ? '' : await timeOf($, e.requestId)
    if (time === '') return next(e)
    const { Box, Text } = $.ui.resolve(e)
    return (
      <Box flexDirection="column">
        {await next(e)}
        <Text dimColor>{time}</Text>
      </Box>
    )
  })

  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    const time = e.props.isFirstOfReply ? await timeOf($, e.requestId) : ''
    if (time === '') return next(e)
    const { Box, Text } = $.ui.resolve(e)
    return (
      <Box flexDirection="column">
        {await next(e)}
        <Text dimColor>{time}</Text>
      </Box>
    )
  })
}
