import type { EngineInterface } from 'claude-code'

// Where this session works: in the person's Brief, or somewhere else. The strip is drawn only in the Brief, unless
// `- Open questions strip: everywhere` in the Brief's config/brief.md says otherwise.

export type Place = {
  /** Whether the strip is drawn here. True as well when the Brief, or where this session is, can't be told. */
  isShown: boolean
  /** The project folder's name, for a question this chat asks: the strip in the Brief says where it came from. */
  name: string | undefined
}

/** The folders a global CLAUDE.md names as the Brief ("read <folder>/CONTEXT.md"), then the default one. */
export function briefFolders(claudeMd: string, home: string): string[] {
  const named = [
    ...claudeMd.matchAll(/read ["'`]?([^\s"'`]*)\/CONTEXT\.md/g), // as hooks/session-start.sh reads it
    ...claudeMd.matchAll(/read ["'`]?([~/][^\n"'`]*?)\/CONTEXT\.md/g), // a folder with a space in its name
  ].map(m => m[1] ?? '')
  const full = [...named, '~/Dev/brief'].map(f => f.replace(/^~(?=\/|$)/, home))
  return [...new Set(full.filter(f => f.startsWith('/')))]
}

/** Is `path` the folder, or in it? Letter case and the way an accent is stored don't count, as on a Mac's disk. */
export function isIn(path: string, folder: string): boolean {
  const flat = (p: string) => `${p.normalize('NFC').toLowerCase().replace(/\/+$/, '')}/`
  return flat(path).startsWith(flat(folder))
}

/** The setting in config/brief.md, above its first "## " heading. Anything but "everywhere" means only in the Brief. */
export function isEverywhere(config: string): boolean {
  const top = config.split(/^## /m)[0] ?? ''
  return /^-[ \t]*Open questions strip(?: \([^)\n]*\))?:[ \t]*everywhere\b/im.test(top)
}

function baseName(path: string): string | undefined {
  return path.replace(/\/+$/, '').split('/').pop() || undefined
}

async function textOf($: EngineInterface, path: string): Promise<string> {
  try {
    return await $.fs.read(path)
  } catch {
    return ''
  }
}

/** The path with every link followed. */
async function real($: EngineInterface, path: string): Promise<string> {
  const at = (await $.fs.stat(path, { resolve: true })).realPath
  if (!at) throw new Error('that path leads nowhere')
  return at
}

/** The person's Brief folder, every link followed; null when there is none to find. */
async function findBrief($: EngineInterface, home: string): Promise<string | null> {
  const config = (await $.env.get('CLAUDE_CONFIG_DIR')) || `${home}/.claude`
  const given = await $.env.get('BRIEF_DIR') // the same override as hooks/session-start.sh
  const folders = briefFolders(await textOf($, `${config}/CLAUDE.md`), home)
  for (const f of given ? [given.replace(/^~(?=\/|$)/, home)] : folders) {
    try {
      if (await $.fs.exists(`${f}/CONTEXT.md`)) return await real($, f)
    } catch {
      // not readable: try the next one
    }
  }
  return null
}

/** Where the session at `root` works. Never fails: what can't be told means the strip is shown. */
export async function placeOf($: EngineInterface, root: string): Promise<Place> {
  let name: string | undefined
  try {
    const home = ((await $.env.get('HOME')) ?? '').replace(/\/+$/, '')
    if (root !== home) name = baseName(root)
    const brief = await findBrief($, home)
    const here = await real($, root)
    if (brief && isIn(here, brief)) return { isShown: true, name: undefined }
    // A worktree lies anywhere: ask where the same folder is in the repository's main copy.
    const copy = await $.vcs.detect({ path: root })
    if (copy) {
      const main = copy.mainRoot ?? copy.root
      if (main !== home) name = baseName(main)
      const top = await real($, copy.root)
      const twin = (await real($, main)) + (isIn(here, top) ? here.slice(top.length) : '')
      if (brief && isIn(twin, brief)) return { isShown: true, name: undefined }
    }
    return { isShown: !brief || isEverywhere(await textOf($, `${brief}/config/brief.md`)), name }
  } catch {
    return { isShown: true, name }
  }
}
