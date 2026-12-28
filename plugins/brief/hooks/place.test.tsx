import { expect, test } from 'claude-code/testing'
import { briefFolders, isEverywhere, isIn } from './place'

const HOME = '/u/dana' // not under /home: a Mac keeps that for network folders, and the engine doesn't look there
const LIST = `${HOME}/.local/state/brief/open-questions.json`
const GLOBAL = `${HOME}/.claude/CLAUDE.md`
const BRIEF = `${HOME}/notes/Brief`
const LINE = 'At the start of a session, read ~/notes/Brief/CONTEXT.md (my projects and people).\n'
const TWO = JSON.stringify([
  { q: 'Send the draft?', src: 'chat', session: 's2', where: 'shop' },
  { q: 'Go?', src: 'chat', session: 's3' },
])
const STRIP = { plugin: 'brief', component: 'AbovePrompt', props: { hasSurvey: false }, surface: 'desktop' } as never

type World = {
  root?: string
  files?: Record<string, string>
  /** Folders by the path asked for, with where each really is. */
  links?: Record<string, string>
  /** Each repository copy's root, with its main copy's. */
  repos?: Record<string, string>
  env?: Record<string, string>
  /** The engine refuses to say where a folder is. */
  isRefused?: boolean
}

/** Dana's computer: her Brief, a shop project, and the engine beneath from memory. */
function world(on: any, w: World = {}) {
  const files: Record<string, string> = { [LIST]: TWO, [GLOBAL]: LINE, [`${BRIEF}/CONTEXT.md`]: 'x', ...w.files }
  const at = { root: w.root ?? `${HOME}/shop` }
  const seen = { tools: [] as string[], opened: 0, looks: 0, fills: [] as string[] }
  const env: Record<string, string> = { HOME, ...w.env }
  on('clock.now', () => ({ value: 1_000_000 }))
  on('clock.every', () => ({ value: undefined }))
  on('env.get', (_: unknown, e: any) => ({ value: env[e.name] }))
  on('fs.exists', (_: unknown, e: any) => ({ value: e.path in files }))
  on('fs.read', (_: unknown, e: any) => {
    if (e.path === GLOBAL) seen.looks++
    if (!(e.path in files)) throw new Error('no such file')
    return { value: files[e.path] }
  })
  on('fs.stat', (_: unknown, e: any) => (
    { value: { kind: 'dir', size: 0, mtimeMs: 0, isLink: false, realPath: w.isRefused ? undefined : w.links?.[e.path] ?? e.path } }))
  on('fs.write', (_: unknown, e: any) => { files[e.path] = e.text; return { value: undefined } })
  on('fs.rename', (_: unknown, e: any) => { files[e.to] = files[e.from]!; delete files[e.from]; return { value: undefined } })
  on('fs.remove', (_: unknown, e: any) => { delete files[e.path]; return { value: undefined } })
  on('vcs.detect', (_: unknown, e: any) => {
    const root = Object.keys(w.repos ?? {}).find(r => e.path === r || e.path.startsWith(`${r}/`))
    return root ? { vcs: 'git', root, mainRoot: w.repos![root]!, revision: null, branch: null, defaultBranch: null, remote: null } : null
  })
  on('session.root', () => ({ value: at.root }))
  on('session.id', () => ({ value: 's1' }))
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  on('turn.complete', (_: unknown, e: any) => ({ text: e.answer }))
  on('tool.register', (_: unknown, e: any) => { seen.tools.push(e.name); return { value: { tool: `mcp__brief__${e.name}` } } })
  on('prompt.submit', (_: unknown, e: any) => ({ text: e.text }))
  on('prompt.read', () => ({ value: { text: '', cursor: 0 } }))
  on('prompt.fill', (_: unknown, e: any) => { seen.fills.push(e.text); return { isFilled: true } })
  on('ui.open', () => { seen.opened++; return { value: { isPlaced: true } } })
  return { files, seen, at }
}
const start = ($: any) => $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
const left = (files: Record<string, string>) => JSON.parse(files[LIST]!).map((x: any) => x.q)

/** Is anything of the strip drawn: its questions, its cards button, or an empty list's line? */
async function isDrawn($: any): Promise<boolean> {
  const ui = await $.ui.mount(STRIP)
  const row = await ui.find({ type: 'Text', text: /waiting on you|✓/ })
  const button = await ui.find({ key: 'cards' })
  await ui.unmount()
  return row !== undefined || button !== undefined
}

const CONFIG = `${BRIEF}/config/brief.md`
const cases: Record<string, [boolean, World]> = {
  'in the Brief folder': [true, { root: BRIEF }],
  'in a folder inside the Brief': [true, { root: `${BRIEF}/projects/shop` }],
  'in the Brief spelled in other letters': [true, { root: `${HOME}/Notes/brief` }],
  'in the Brief through a link': [true, { root: `${HOME}/b`, links: { [`${HOME}/b`]: BRIEF } }],
  'where the CLAUDE.md line names a link to the Brief': [true, { root: '/disk/Brief', links: { [BRIEF]: '/disk/Brief' } }],
  'in a worktree inside the Brief': [true, { root: `${BRIEF}/.claude/worktrees/w1`, repos: { [`${BRIEF}/.claude/worktrees/w1`]: BRIEF } }],
  'in a worktree of the Brief somewhere else': [true, { root: '/tmp/w1/projects', repos: { '/tmp/w1': BRIEF } }],
  'in a worktree of a repo that holds the Brief in a folder': [true, { root: '/tmp/w1/Brief', repos: { '/tmp/w1': `${HOME}/notes` } }],
  'elsewhere in a worktree of that repo': [false, { root: '/tmp/w1/shop', repos: { '/tmp/w1': `${HOME}/notes` } }],
  'in another folder': [false, {}],
  'in another repo': [false, { repos: { [`${HOME}/shop`]: `${HOME}/shop` } }],
  "in a worktree of another repo": [false, { root: '/tmp/w2', repos: { '/tmp/w2': `${HOME}/shop` } }],
  'in a folder whose name only starts like the Brief': [false, { root: `${BRIEF}-tools` }],
  'in another folder with an empty list': [false, { files: { [LIST]: '[]' } }],
  'in another folder, the setting on brief': [false, { files: { [CONFIG]: '- Open questions strip: brief\n' } }],
  'in another folder, the setting on everywhere': [true, { files: { [CONFIG]: '- Open questions: on\n- Open questions strip: everywhere\n' } }],
  'in another folder, no Brief to find': [true, { files: { [GLOBAL]: 'Be brief.\n' } }],
  'in another folder, the named Brief is gone': [true, { files: { [GLOBAL]: 'read ~/old/CONTEXT.md\n' } }],
  'in another folder, where nothing says where a folder is': [true, { isRefused: true }],
  'in another folder, the Brief in the default place': [false, { files: { [GLOBAL]: '', [`${HOME}/Dev/brief/CONTEXT.md`]: 'x' } }],
  'in another folder, CLAUDE.md kept elsewhere': [false, { env: { CLAUDE_CONFIG_DIR: '/cfg' }, files: { [GLOBAL]: '', '/cfg/CLAUDE.md': LINE } }],
}
for (const [name, [want, w]] of Object.entries(cases)) {
  test(`the strip is ${want ? 'shown' : 'hidden'} ${name}`, async ($, on) => {
    world(on, w)
    await start($)
    expect(await isDrawn($)).toBe(want)
  })
}

test('a hidden strip still lists what its chat asks, with the project it came from, and an answer there takes it off', async ($, on) => {
  const { files } = world(on, { root: '/tmp/w2', repos: { '/tmp/w2': `${HOME}/shop` } })
  await start($)
  await $.turn.complete({ reason: 'answer', answer: 'Done. Push the branch now?' } as never)
  expect(JSON.parse(files[LIST]!).at(-1)).toMatchObject({ q: 'Push the branch now?', src: 'chat', session: 's1', where: 'shop' })
  await $.prompt.submit({ text: 'yes', origin: { kind: 'composer' } } as never)
  expect(left(files)).toEqual(['Send the draft?', 'Go?'])
  await $.turn.complete({ reason: 'answer', answer: 'Pushed. Merge it?' } as never)
  await $.prompt.submit({ text: 'Merge it? — No', origin: { kind: 'composer' } } as never)
  expect(left(files)).toEqual(['Send the draft?', 'Go?'])
})

test("Morning's cards panel still opens where the strip is hidden", async ($, on) => {
  const { seen } = world(on, { files: { [LIST.replace('.json', '-cards.json')]: JSON.stringify({ date: '2026-12-27', labels: {}, cards: [
    { n: 1, tag: 'Shipped', kind: 'info', title: 'A new page', answers: ['Got it'] }] }) } })
  await start($)
  expect(await isDrawn($)).toBe(false)
  expect(seen.tools).toEqual(['show_cards'])
  expect(JSON.stringify(await $.tool.call({ tool: 'mcp__brief__show_cards' } as never))).toContain('Shown: 1 cards.')
  expect(seen.opened).toBe(1)
})

test('in the Brief, a question from another chat says which project it came from; a press only fills the message box', async ($, on) => {
  const { files, seen } = world(on, { root: BRIEF })
  await start($)
  const ui = await $.ui.mount(STRIP)
  expect(await ui.find({ type: 'Text', text: /Send the draft\?.*· shop/ })).toBeTruthy()
  await ui.press({ key: 'q0a0' })
  expect(seen.fills).toEqual(['Send the draft? — Yes\n'])
  expect(left(files)).toEqual(['Send the draft?', 'Go?'])
  await ui.unmount()
  await $.prompt.submit({ text: seen.fills[0]!, origin: { kind: 'composer' } } as never)
  expect(left(files)).toEqual(['Go?']) // once sent, it leaves the strip, whichever chat asked it
})

test("the Brief's own chat names no project, and the home folder's name is never used", async ($, on) => {
  const { files, at } = world(on, { root: BRIEF })
  await start($)
  await $.turn.complete({ reason: 'answer', answer: 'Push it now?' } as never)
  expect(JSON.parse(files[LIST]!).at(-1).where).toBeUndefined()
  at.root = HOME
  await $.turn.complete({ reason: 'answer', answer: 'Push it now?' } as never)
  expect(JSON.parse(files[LIST]!).at(-1).where).toBeUndefined()
})

test('a session that moves to another folder is looked up again, and only then', async ($, on) => {
  const { seen, at } = world(on, { root: BRIEF })
  await start($)
  await $.turn.complete({ reason: 'answer', answer: 'Done.' } as never)
  expect([await isDrawn($), seen.looks]).toEqual([true, 1])
  at.root = `${HOME}/shop`
  await $.turn.complete({ reason: 'answer', answer: 'Done.' } as never)
  expect([await isDrawn($), seen.looks]).toEqual([false, 2])
})

test('the Brief folder comes from the CLAUDE.md line, else the default', () => {
  expect(briefFolders(LINE, HOME)).toEqual([BRIEF, `${HOME}/Dev/brief`])
  expect(briefFolders('read `/x/My Brief/CONTEXT.md`', HOME)).toEqual(['/x/My Brief', `${HOME}/Dev/brief`])
  expect(briefFolders('read notes/CONTEXT.md', HOME)).toEqual([`${HOME}/Dev/brief`])
  expect(isIn('/a/Briefs', '/a/Brief')).toBe(false)
  expect(isIn('/a/brief/', '/A/Brief')).toBe(true)
})

test('the setting counts only above the first section, and only the word everywhere', () => {
  expect(isEverywhere('- Open questions strip: Everywhere\n')).toBe(true)
  expect(isEverywhere('- Open questions strip (optional): everywhere\n')).toBe(true)
  expect(isEverywhere('- Open questions strip: brief\n')).toBe(false)
  expect(isEverywhere('- Open questions: everywhere\n')).toBe(false)
  expect(isEverywhere('- Open questions: on\n\n## What each means\n- Open questions strip: everywhere\n')).toBe(false)
})
