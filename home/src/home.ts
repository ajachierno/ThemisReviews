// Live home-page content (read-only extraction of themisreviews.com) shaped for the concept.
import raw from './data/home.json'

type Link = { text: string; href: string }
type Raw = {
  gift_intro: string
  gift_links: Link[]
  best_of: { text: string; links: Link[] } | null
  intro: string
  systems_intro: string[]
  systems: { name: string; href: string; first: string; lists: string[][]; cells: string[]; buy: Link[] }[]
  glance_head: string[]
  glance: string[][]
  protocols: ({ id: string; name: string; badge: string; summary: string; take: string; pros: string[]; cons: string[]; reviews: Link[] } | null)[]
  missing: string[]
  footer: string
  footer_links: Link[]
}
const h = raw as unknown as Raw

const clean = (s: string) => s.replace(/\s*→\s*$/, '').trim()

export const systemsIntro = h.systems_intro[0] ?? ''

const SETUP_LABELS = ['HUB', 'RADIOS', 'RUNS LOCALLY', 'PHONES']
function parseSetup(cell: string) {
  const out: { k: string; v: string }[] = []
  const re = new RegExp(`(${SETUP_LABELS.join('|')})\\s+`, 'g')
  const parts = cell.split(re).filter(Boolean)
  for (let i = 0; i < parts.length - 1; i += 2) if (SETUP_LABELS.includes(parts[i])) out.push({ k: parts[i][0] + parts[i].slice(1).toLowerCase(), v: parts[i + 1].trim() })
  return out
}

export const systems = h.systems.map((s) => {
  const first = s.first.replace(s.name, '').trim()
  const [maker, bestFor] = first.split(/\s*BEST FOR\s*/)
  const rating = s.cells[4]?.match(/([\d.]+) stars, ([\d,]+) reviews/)
  return {
    name: s.name,
    site: s.href,
    maker: maker?.trim() ?? '',
    bestFor: bestFor?.trim() ?? '',
    pros: s.lists[0] ?? [],
    cons: s.lists[1] ?? [],
    setup: parseSetup(s.cells[3] ?? ''),
    buy: s.buy.map((b) => ({ label: b.text, href: b.href })),
    rating: rating ? { stars: rating[1], reviews: rating[2] } : null,
  }
})

export const glanceHead = h.glance_head.map((x) => x.charAt(0) + x.slice(1).toLowerCase())
export const glance = h.glance

export const protocolDetail = new Map(
  h.protocols.filter(Boolean).map((p) => [
    p!.name,
    { ...p!, take: p!.take.replace(/^Our take:\s*/, ''), reviews: p!.reviews.map((r) => ({ label: clean(r.text), href: r.href })) },
  ]),
)

export const footerLinks = h.footer_links
export const notAffiliated = h.footer.match(/Not affiliated with [^.]+\./)?.[0] ?? 'Not affiliated with Amazon or any manufacturer.'
