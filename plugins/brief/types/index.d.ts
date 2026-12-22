export type Question = { q: string; since?: string; where?: string; answers?: string[]; src?: string; session?: string }

declare module 'claude-code' {
  interface PluginState {
    brief: { list: Question[]; now: number; open: string; all: boolean; handled: string[] }
  }
}
