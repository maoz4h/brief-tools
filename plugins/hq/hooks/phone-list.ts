import type { EngineInterface, Register } from 'claude-code'

// The phone widget's list, sent by itself (hq's option "Phone widget updates: by itself"). No model takes part.
// scripts/phone_widget.py decides whether to send, what, and which session does it. This file only carries that text to
// the person's own page, and only while the page is private to them. It sends only from a chat in the Brief folder, and
// only when no settings file defines another server with the page server's name (the script checks both). Nothing here may ever get in a session's way.

const LOOK = 20_000 // how often the list file's time is looked at
const AGAIN = 5 * 60_000 // how often to ask anyway: the 6-hour refresh, and tries after a failure
const WAIT = 60_000 // another session is sending, or the last upload was a moment ago
const OFF = 10 * 60_000 // the option is off: turning it on is noticed within this time
const NO_TOOLS = 60 * 60_000 // this session can't reach the person's pages
const LONGEST = 80_000 // the claim is good for two minutes; past this, don't start a write
const SERVER = 'claude-artifacts'

type Result = { content: readonly unknown[]; isError: boolean }
type Claim = { id: string; token: string; data: string }
export type Why = 'shared' | 'no-tools' | 'read' | 'live-file' | 'conflict' | 'refused' | 'slow'

function texts(result: Result): string[] {
  return result.content.flatMap(b => {
    const text = b && typeof b === 'object' && 'text' in b ? b.text : undefined
    return typeof text === 'string' ? [text] : []
  })
}

function parsed(text: string): Record<string, unknown> | null {
  try {
    const value: unknown = JSON.parse(text)
    return value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null
  } catch {
    return null
  }
}

/** The page's live version when it is this page and only its owner can see it; otherwise why not. */
export function privateVersion(result: Result, id: string): { version: string } | { why: Why } {
  if (result.isError) return { why: 'read' }
  const facts = texts(result).map(parsed).find(f => f?.slug === id)
  if (!facts || typeof facts.version !== 'string' || !facts.version || typeof facts.read !== 'string' ||
    typeof facts.folder_audience !== 'string') return { why: 'read' }
  const isPrivate = facts.read === 'owner' && facts.folder_audience === 'owner'
  return isPrivate ? { version: facts.version } : { why: 'shared' }
}

/** The live data.json as it stands, taken out of the tag the server puts around it. Only ever used as text to replace. */
export function liveText(result: Result): string | null {
  if (result.isError) return null
  for (const text of texts(result)) {
    const m = /^<untrusted-document-([0-9a-f]+)>([\s\S]*)<\/untrusted-document-\1>\s*$/.exec(text)
    if (m?.[2]?.trim()) return m[2]
  }
  return null
}

function isConflict(result: Result): boolean {
  return /conflict|no longer (?:the )?live/i.test(texts(result).join('\n'))
}

/** Sends the list. Resolves to nothing when it worked, or to the reason it didn't. */
export async function send($: EngineInterface, claim: Claim): Promise<Why | undefined> {
  const startedAt = await $.clock.now()
  for (let attempt = 0; attempt < 2; attempt++) {
    let page: Result
    try {
      page = await $.mcp.call(SERVER, 'get_artifact', { slug: claim.id })
    } catch {
      return 'no-tools'
    }
    const seen = privateVersion(page, claim.id)
    if ('why' in seen) return seen.why
    try {
      const live = liveText(await $.mcp.call(SERVER, 'read_file', { slug: claim.id, path: 'data.json' }))
      if (live === null) return 'live-file'
      if ((await $.clock.now()) - startedAt > LONGEST) return 'slow'
      // The whole file is replaced in one edit, so the new text goes in the call itself and no file is picked up from
      // disk. `shared_live` stays out on purpose: the server then refuses if the page was shared a moment ago.
      const result: Result = await $.mcp.call(SERVER, 'edit_version', {
        slug: claim.id,
        base_version: seen.version,
        path: 'data.json',
        edits: [{ old_text: live, new_text: claim.data }],
      })
      if (!result.isError) return undefined
      if (!isConflict(result)) return 'refused'
    } catch {
      return 'refused'
    }
  }
  return 'conflict'
}

export function claimOf(out: string): Claim | null {
  const c = parsed(out)
  return c && typeof c.id === 'string' && typeof c.token === 'string' && typeof c.data === 'string'
    ? { id: c.id, token: c.token, data: c.data }
    : null
}

async function script($: EngineInterface, args: string[]): Promise<string> {
  const root = (await $.process.hookEnv()).CLAUDE_PLUGIN_ROOT
  if (!root) throw new Error('no plugin folder')
  for (const python of ['python3', '/usr/bin/python3']) {
    let r
    try {
      r = await $.process.run([python, '-I', `${root}/scripts/phone_widget.py`, ...args], { timeoutMs: 15000 })
    } catch {
      continue // not found: the app may have a short PATH
    }
    if (r.exitCode !== 0) throw new Error('phone_widget.py failed')
    return r.stdout.trim()
  }
  throw new Error('no python3')
}

/** When the strip's list last changed; 0 when it can't be told. The script itself decides what the change means. */
async function changedAt($: EngineInterface): Promise<number> {
  try {
    const home = ((await $.env.get('HOME')) ?? '').replace(/\/+$/, '')
    const given = ((await $.env.get('BRIEF_OPEN_QUESTIONS')) ?? '').trim().replace(/^~(?=\/)/, home)
    return (await $.fs.stat(given.startsWith('/') ? given : `${home}/.local/state/brief/open-questions.json`)).mtimeMs
  } catch {
    return 0
  }
}

// This session's own part. A reload starts it over, which costs one extra question to the script.
let isBusy = false
let askAt = 0 // ask the script again at this time, change or not
let holdUntil = 0 // and never before this one
let handled = -1 // the list's time when the script was last asked

/** Called every LOOK: asks the script when there may be something to send, and sends it. Never fails. */
async function look($: EngineInterface): Promise<void> {
  if (isBusy) return
  isBusy = true
  try {
    const now = await $.clock.now()
    if (now < holdUntil) return
    const changed = await changedAt($)
    if (changed === handled && now < askAt) return
    askAt = now + AGAIN
    holdUntil = now + WAIT // stands when the script fails
    const out = await script($, ['claim', '--root', await $.session.root()])
    if (out === 'WAIT') {
      askAt = holdUntil
      return
    }
    handled = changed
    // A server is connected when the session starts, so taking it out of the settings later doesn't clear this session.
    if (out === 'UNSAFE') holdUntil = Infinity
    else holdUntil = out === 'OFF' || out === 'ELSEWHERE' ? now + OFF : 0
    const claim = claimOf(out)
    if (!claim) return
    const why = await send($, claim)
    if (why === 'no-tools') holdUntil = now + NO_TOOLS
    await script($, why ? ['failed', '--token', claim.token, '--why', why] : ['done', '--token', claim.token])
  } catch {
    // quiet: the script keeps what went wrong for hq's hourly run, and the widget says when its list is old
  } finally {
    isBusy = false
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const started = await next(e)
    try {
      $.clock.every(LOOK, () => look($))
    } catch {
      // no timer: this session leaves the phone to the others
    }
    return started
  }).catch(($, e, next) => next(e))
}
