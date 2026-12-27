/** `context`: up to three short lines of plain text, shown on the question's card and when it is opened on the strip. */
export type Question = {
  q: string; since?: string; where?: string; answers?: string[]; src?: string; session?: string; context?: string[]
}

export type Pick = { q: string; answer: string }

/** One card of the panel. `pick` cards have several options to tick; the others are answered with one press. */
export type Card = {
  n: number
  tag: string
  kind: 'ask' | 'info' | 'pick'
  title: string
  context: string[]
  links: { label: string; url: string }[]
  answers: string[]
  dir?: 'ltr' | 'rtl'
}

/** The panel's cards: the strip's own questions, or a checked cards file (Morning's). */
export type Deck = { from: 'strip' | 'file'; header: string; labels: Record<string, string>; dir?: 'ltr' | 'rtl'; cards: Card[] }

/** The panel's answers by card number; a skipped card holds SKIPPED (hooks/cards.ts). */
export type Replies = Record<string, string>

/** A deck set aside with its answers. */
export type Parked = { deck: Deck; replies: Replies }

declare module 'claude-code' {
  interface PluginState {
    brief: {
      list: Question[]
      now: number
      open: string
      all: boolean
      on: boolean
      picks: Pick[]
      empty: string
      asked: number
      deck: Deck | null
      at: number
      replies: Replies
      ticks: string[]
      parked: Parked | null
      mine: Question | null
      shown: boolean
      saidAt: StateFamily<number>
      timesOn: boolean
    }
  }
}
