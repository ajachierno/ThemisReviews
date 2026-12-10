import raw from './data/themis.json'
import liveParams from './data/live-params.json'
import live from './data/site-live.json'

export type Product = {
  asin: string
  brand: string
  model: string
  name: string
  price: number
  rating: number
  reviews_count: number
  score: number
  awards: string[] | null
  works_with: string[] | null
  works_without: { neutral_wire?: boolean; hub?: boolean; subscription?: boolean } | null
  bought_last_month: string | null
  verdict: string
  image: string
}

export type Page = {
  slug: string
  title: string
  url: string
  protocol: string
  type: string
  updated: string | null
  data_captured: string | null
  count: number
  weights: Record<string, number> | null
  top: Product[]
  all: Product[]
  change: { date: string; notes: string[] } | null
}

export type Drop = {
  asin: string
  brand: string
  model: string
  page: string
  was: number
  now: number
  pct: number
  image: string
  date: string
  rank: number
  of: number
  awards: string[]
  lowest: boolean
  held: number
}

type Snapshot = {
  captured: string
  protocols: { slug: string; name: string; summary: string }[]
  pages: Page[]
  drops: Drop[]
  drop_window: { from: string; to: string }
}

// react_home.py ships Amazon image ids only. 300 px covers the largest thumbnail (170 px) on a 2x screen.
const img = (v: string) => (v && !v.includes('/') ? `https://m.media-amazon.com/images/I/${v}._AC_SL300_.jpg` : v)
// react_home.py packs products as short arrays with bit masks (see _pack there). Unpack to the shapes above.
type PackedRow = [string, string, string, number, number, number, number, string]
type PackedTop = [number, number, number, string[] | null, string | null]
type Packed = Omit<Snapshot, 'pages'> & {
  pack: { systems: string[]; without: string[] }
  pages: (Omit<Page, 'top' | 'all'> & { top: PackedTop[]; all: PackedRow[] })[]
}
function unpack(src: Packed): Snapshot {
  const { systems, without } = src.pack
  const bits = <T extends string>(m: number, names: T[]) => names.filter((_, i) => m & (1 << i))
  return {
    ...src,
    pages: src.pages.map((pg) => {
      const all: Product[] = pg.all.map(([asin, brand, model, price, score, ww, wo, image]) => ({
        asin, brand, model, name: '', price, score, image, verdict: '',
        rating: 0, reviews_count: 0, awards: null, bought_last_month: null,
        works_with: ww < 0 ? null : bits(ww, systems),
        works_without: wo < 0 ? null : Object.fromEntries(without.map((k, i) => [k, !!(wo & (1 << i))])),
      }))
      const top = pg.top.map(([i, rating, reviews_count, awards, bought_last_month]) => ({ ...all[i], rating, reviews_count, awards, bought_last_month }))
      return { ...pg, top, all }
    }),
  }
}
export const data = unpack(raw as unknown as Packed)
for (const pg of data.pages) for (const x of [...pg.top, ...pg.all]) x.image = img(x.image)
for (const d of data.drops) d.image = img(d.image)
export const SITE = 'https://themisreviews.com/'

export const SYSTEMS = [
  { id: 'any', label: 'Any system' },
  { id: 'Home Assistant', label: 'Home Assistant' },
  { id: 'Apple Home', label: 'Apple Home' },
  { id: 'Google Home', label: 'Google Home' },
  { id: 'Amazon Alexa', label: 'Alexa' },
  { id: 'SmartThings', label: 'SmartThings' },
  { id: 'Hubitat Elevation', label: 'Hubitat' },
  { id: 'Homey Pro', label: 'Homey' },
] as const

export const PROTOCOL_ORDER = ['Wi-Fi', 'Matter', 'Z-Wave', 'Zigbee', 'Thread', 'Bluetooth', 'Lutron Clear Connect', '433 MHz RF']
export const SHORT: Record<string, string> = { 'Lutron Clear Connect': 'Lutron', '433 MHz RF': '433 MHz' }

export const pagesByProtocol = (() => {
  const m = new Map<string, Page[]>()
  for (const p of data.pages) {
    if (!m.has(p.protocol)) m.set(p.protocol, [])
    m.get(p.protocol)!.push(p)
  }
  return m
})()

export const pageBySlug = new Map(data.pages.map((p) => [p.slug, p]))

export const productPage = new Map<string, Page>()
for (const p of data.pages) for (const t of p.top) if (!productPage.has(t.asin)) productPage.set(t.asin, p)

export function worksWith(p: Product, system: string) {
  return system === 'any' || (p.works_with ?? []).includes(system)
}

export const money = (n: number) =>
  n.toLocaleString('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2 })

export const fmtDate = (iso: string) =>
  new Date(iso + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })

export const pageUrl = (slug: string, asin?: string) => `${SITE}${slug}.html${asin ? '#' + asin : ''}`

/** Site data written by react_home.py on every build: holiday windows, header themes, Best of reveal, request endpoint. */
type StripItem = { slug: string; label: string; holiday: boolean; from: string | null; until: string | null; theme: string | null; phase: { from: string; label: string; theme: string } | null }
type HolWindow = { from: string; until: string; theme: string; note: string }
type SiteLive = { built: string; updated: string; request_endpoint: string; strip: StripItem[]; hol: HolWindow[]; hol_colors: Record<string, string[]>; best_of: { slug: string; reveal: string } }
export const siteLive = live as unknown as SiteLive

/** 'YYYY-MM-DD' or 'YYYY-MM-DDTHH:MM' as local time, the same rule build.py's REVEAL_JS uses. */
export function localDate(s: string) {
  const p = s.split(/[-T:]/).map(Number)
  return new Date(p[0], p[1] - 1, p[2], p[3] || 0, p[4] || 0)
}
export const inWindow = (now: Date, from: string | null, until: string | null) => (!from || now >= localDate(from)) && (!until || now < localDate(until))
/** Sales calendar: holidays that ended in the last 30 days, the live one, and those opening in the next 90.
    Only a live holiday is a link; the others show their dates, so no page is reachable outside its window. */
export function salesCalendar(now: Date) {
  const day = 864e5
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  return siteLive.strip
    .filter((x) => x.holiday && x.from && x.until)
    .map((x) => {
      const from = localDate(x.from!), until = localDate(x.until!)
      const status = now < from ? 'soon' : now < until ? 'live' : 'past'
      const ph = x.phase && now >= localDate(x.phase.from) ? x.phase : null
      return { slug: x.slug, label: (ph?.label ?? x.label).replace(/\s*Smart Home Deals.*$/i, ''), status, from: x.from!,
               lastDay: iso(new Date(until.getTime() - day)), theme: ph?.theme ?? x.theme, start: from, end: until }
    })
    .filter((c) => (c.status === 'past' ? now.getTime() - c.end.getTime() < 30 * day : c.status === 'live' || c.start.getTime() - now.getTime() < 90 * day))
    .sort((a, b) => a.start.getTime() - b.start.getTime())
}
/** Gift guides and holiday deal pages linked from the home page right now (holiday pages only inside their window). */
export function stripNow(now: Date) {
  return siteLive.strip.filter((x) => inWindow(now, x.from, x.until)).map((x) => {
    const ph = x.phase && now >= localDate(x.phase.from) ? x.phase : null
    return { ...x, label: ph?.label ?? x.label, theme: ph?.theme ?? x.theme }
  })
}
/** The holiday logo theme and note for the header, or null outside every window. Later-starting windows win. */
export function holNow(now: Date) {
  let a: HolWindow | null = null
  for (const w of siteLive.hol) if (inWindow(now, w.from, w.until)) a = w
  return a
}

/** Substantive change notes, newest first (routine price refreshes filtered out). */
export const updates = data.pages
  .flatMap((p) => (p.change?.notes ?? []).filter((n) => !/refreshed from Amazon/i.test(n)).map((n) => ({ page: p, note: n, date: p.change!.date })))
  .sort((a, b) => b.date.localeCompare(a.date))

/** Oldest and newest price-capture dates across all rankings. */
export const priceRange = (() => {
  const ds = data.pages.map((p) => p.data_captured).filter(Boolean).sort() as string[]
  return { from: ds[0], to: ds[ds.length - 1] }
})()

/** Amazon Associates required statement. */
export const ASSOCIATE = 'As an Amazon Associate, ThemisReviews earns from qualifying purchases.'

export const AMAZON_PRICE_NOTE =
  'Product prices and availability are accurate as of the date/time indicated and are subject to change. Any price and availability information displayed on Amazon at the time of purchase will apply to the purchase of this product.'

/** Compatibility line for a product, with the hub caveat. Null when no system is chosen. */
export function compatLine(p: Product, system: string, label: string, protocol = '', direct: string[] = []) {
  if (system === 'any' || !worksWith(p, system)) return null
  if (direct.includes(protocol)) return `Connects straight to ${HUB_NAME[system] ?? label} over ${protocol}`
  const hubFree = p.works_without?.hub === true
  return hubFree ? `Works with ${label}, no extra hub needed` : `Works with ${label} through the maker's hub or bridge`
}

/** The device that carries each system's built-in radios. Alexa and Apple Home only have them on specific hardware. */
export const HUB_NAME: Record<string, string> = {
  'Apple Home': 'a HomePod or Apple TV 4K (Apple Home hub)',
  'Amazon Alexa': 'an Echo with a built-in smart home hub',
  'Google Home': 'a Google Home hub such as Nest Hub (2nd gen) or Nest Wifi Pro',
  SmartThings: 'a SmartThings hub or Station',
  'Hubitat Elevation': 'the Hubitat hub',
  'Homey Pro': 'the Homey Pro',
  'Home Assistant': 'your Home Assistant server',
}

/** Deal-breaker boxes each live page actually offers; values it doesn't offer would be dropped silently. */
const WO_BY_PAGE = (liveParams as { without?: Record<string, string[]> }).without ?? {}
export function unsupportedAvoid(slug: string, avoid: string[]) {
  const ok = WO_BY_PAGE[slug]
  return ok ? avoid.filter((a) => !ok.includes(WO_PARAM[a] ?? a)) : []
}
export function noNeedChips(p: Product) {
  const w = p.works_without ?? {}
  return [w.neutral_wire && 'No neutral wire needed', w.subscription && 'No subscription'].filter(Boolean) as string[]
}


/** Values the live site's own pages read: ?system=, ?protocol= (comparison pages) and ?without= (comma list). */
export const SYS_PARAM: Record<string, string> = {
  'Home Assistant': 'home-assistant', 'Apple Home': 'apple-home', 'Google Home': 'google-home', 'Amazon Alexa': 'alexa',
  SmartThings: 'smartthings', 'Hubitat Elevation': 'hubitat', 'Homey Pro': 'homey',
}
const WO_PARAM: Record<string, string> = { neutral_wire: 'neutral', hub: 'hub', subscription: 'sub' }
const PROTO_PARAM = (liveParams as { protocols: Record<string, string> }).protocols
const FAMILY = (liveParams as { families: Record<string, string> }).families

function query(system: string, avoid: string[], proto?: string, slug?: string) {
  const q = new URLSearchParams()
  if (system !== 'any' && SYS_PARAM[system]) q.set('system', SYS_PARAM[system])
  if (proto && PROTO_PARAM[proto]) q.set('protocol', PROTO_PARAM[proto])
  const drop = slug ? unsupportedAvoid(slug, avoid) : []
  const keep = avoid.filter((a) => !drop.includes(a))
  if (keep.length) q.set('without', keep.map((a) => WO_PARAM[a] ?? a).join(','))
  const qs = q.toString().replace(/%2C/g, ',')
  return qs ? '?' + qs : ''
}

/** Ranking link that carries the visitor's choices. The live ranking pages already apply ?system= on load. */
export function rankUrl(slug: string, system = 'any', avoid: string[] = [], asin?: string) {
  return `${SITE}${slug}.html${query(system, avoid, undefined, slug)}${asin ? '#' + asin : ''}`
}

/** The live all-protocols comparison page for a device type ("All 35 motion sensors we rank ... in one table"). */
export function familyUrl(type: string, system = 'any', avoid: string[] = [], proto?: string) {
  const slug = FAMILY[type]
  return slug ? `${SITE}${slug}.html${query(system, avoid, proto, slug)}` : null
}
