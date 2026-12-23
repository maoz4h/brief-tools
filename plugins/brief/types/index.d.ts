export type Question = { q: string; since?: string; where?: string; answers?: string[]; src?: string; session?: string }

export type Pick = { q: string; answer: string }

declare module 'claude-code' {
  interface PluginState {
    brief: { list: Question[]; now: number; open: string; all: boolean; handled: string[]; on: boolean; picks: Pick[]; idle: number; asked: number }
  }
}
