import { createContext, useContext, type ReactNode } from 'react'

export const NotesCtx = createContext(false)

export const PRINCIPLES: Record<string, { title: string; body: string }> = {
  hero: {
    title: 'Visual hierarchy, one primary action',
    body: 'One headline, one line of proof, then a single router. On a phone the live page opens with a 230px banner image, then a stack of equal-weight buttons.',
  },
  drops: {
    title: 'Honest anchors',
    body: 'Drops are measured against the price Amazon actually charged most often over 30 days (FTC 16 CFR 233.1: a former price has to be one that was really charged), never a midpoint or a one-day high. Only products in the top half of their ranking, two per brand at most. Each card says where the product ranks.',
  },
  picks: {
    title: 'Overall, Budget, Premium side by side',
    body: 'Picks are grouped by device type and show the awards each ranking already gave. A budget option next to the overall pick lowers the fear of overpaying. Scores are only compared inside one ranking, and no tier is invented where a ranking has none.',
  },
  protocols: {
    title: 'A decision, not an encyclopedia',
    body: 'Protocols the chosen system speaks directly move to the front. Facts are a stacked list, not a sideways-scrolling table. Pros and cons open together, so the downsides are never hidden behind an extra click.',
  },
  score: {
    title: 'Proof grouped in one place',
    body: "Formula, recent updates (counted, not typed), the full CSV and a report link sit together. Publishing your data and inviting correction is something a manipulative site wouldn't do.",
  },
  guides: {
    title: 'Budget first for gift buyers',
    body: 'Gift buyers start from a spending limit, so budgets come first. "Works anywhere" answers their biggest worry: what if they use a different system. No countdowns.',
  },
  systems: {
    title: 'Shown to the people who need it',
    body: 'The comparison opens for visitors who pick "Not sure yet" and stays one tap away for everyone else. Links to Apple and Google stay, even though they earn nothing.',
  },
  request: {
    title: 'Dead ends lead somewhere',
    body: "Empty results offer the nearest match, a looser filter, or a request with the gap prefilled. Email is optional and says what it's for.",
  },
  router: {
    title: 'One router instead of five tools',
    body: '"I use X, I want to add Y" replaces the system card, the quiz, the jump-to-reviews picker and the protocol tabs. Fewer tools means fewer decisions before the useful one (Hick\'s law, choice overload). The button counts what will show, and "Not sure yet" is an equal choice, never pre-selected.',
  },
  bestof: {
    title: 'Authority without fake seals',
    body: 'One card for the "just tell me the winners" visitor. Plain award labels, nothing that looks like a third-party badge.',
  },
  a11y: {
    title: 'Accessible by default',
    body: 'Skip link, landmarks, visible focus rings, tap targets of at least 24px (WCAG 2.2 AA), 44px for links and main buttons, WCAG AA contrast on text, alt text, and animation turned off for people who ask for reduced motion.',
  },
}

export function Note({ id, children }: { id: keyof typeof PRINCIPLES | string; children?: ReactNode }) {
  const on = useContext(NotesCtx)
  const p = PRINCIPLES[id]
  if (!on || !p) return <>{children}</>
  return (
    <div className="note-wrap">
      <aside className="note" aria-label={`Design note: ${p.title}`}>
        <strong>{p.title}</strong>
        <span>{p.body}</span>
      </aside>
      {children}
    </div>
  )
}
