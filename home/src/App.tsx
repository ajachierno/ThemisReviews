import { useEffect, useMemo, useState, type CSSProperties } from 'react'
import {
  data, SYSTEMS, pageBySlug, money, fmtDate, SITE, siteLive, localDate, holNow, priceRange, AMAZON_PRICE_NOTE, ASSOCIATE, rankUrl,
} from './data'
import { NotesCtx, Note, PRINCIPLES } from './notes'
import { SearchPalette } from './Search'
import { RouterCard, fits, linkAvoid } from './Router'
import { PicksByType } from './Picks'
import { PageNav, Gifts, BestOf, ProtocolDecision, Systems, Trust, RequestBox, Footer, ReportLink } from './Sections'

const Icon = {
  search: <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>,
  home: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 11 12 4l9 7v9h-6v-6H9v6H3z" /></svg>,
  grid: <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="7" height="7" rx="1.5" /><rect x="13" y="4" width="7" height="7" rx="1.5" /><rect x="4" y="13" width="7" height="7" rx="1.5" /><rect x="13" y="13" width="7" height="7" rx="1.5" /></svg>,
  tag: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12 12 20 4 12V4h8z" /><circle cx="8.5" cy="8.5" r="1.5" /></svg>,
  spark: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6" /></svg>,
}

/** Deals sit above the picks only in the Black Friday to Christmas window, when "is now a good time" is the real question. */
/** Holiday logo colors from build.py's HOLIDAY_LOGO: background, border, ring, logo text, note text, stripe band. */
function holStyle(theme: string) {
  const c = siteLive.hol_colors[theme]
  if (!c) return undefined
  return { '--hol-bg': c[0], '--hol-bd': c[1], '--hol-ring': c[2], '--hol-ink': c[3], '--hol-note': c[4], '--hol-band': c[5] } as CSSProperties
}

function dealSeason(d: Date) {
  const m = d.getMonth() + 1, day = d.getDate()
  return (m === 11 && day >= 20) || (m === 12 && day <= 25)
}

function Drops({ system, avoid }: { system: string; avoid: string[] }) {
  const sysLabel = SYSTEMS.find((s) => s.id === system)?.label ?? ''
  const drops = useMemo(
    () => data.drops.filter((d) => { const pr = pageBySlug.get(d.page)?.all.find((t) => t.asin === d.asin); return !pr || fits(pr, system, avoid, pageBySlug.get(d.page)?.protocol) }).slice(0, 8),
    [system, avoid],
  )
  return (
    <section id="drops" aria-labelledby="drops-h">
      <div className="sec-h">
        <h2 id="drops-h">Ranked picks that dropped in price</h2>
        <a href={`${SITE}price-tracker.html`}>Price tracker →</a>
      </div>
      <Note id="drops">
        <p className="sec-sub">Price on {fmtDate(data.drop_window.to)} vs its usual price: the price Amazon charged on the most of our checks from {fmtDate(data.drop_window.from)}. Only products in the top half of their ranking, at most two per brand{system !== 'any' ? `, filtered to ${sysLabel}` : ''}.</p>
      </Note>
      <p className="disclose">{ASSOCIATE} It doesn't change our rankings, which come from the published formula.</p>
      {drops.length === 0 ? (
        <p className="empty-state">None of this week's drops fit your filters.</p>
      ) : (
        <ul className="hscroll" aria-label="Price drops">
          {drops.map((d) => (
            <li key={d.asin}>
              <a className="drop" href={rankUrl(d.page, system, linkAvoid(system, pageBySlug.get(d.page)?.protocol ?? '', avoid), d.asin)}>
                <span className="drop-img"><img src={d.image} alt={`${d.brand} ${d.model}`} loading="lazy" /></span>
                <span className="drop-b">
                  <small>{d.awards[0] ?? `#${d.rank} of ${d.of}`} · {pageBySlug.get(d.page)?.type ?? ''}</small>
                  <b>{d.brand} {d.model}</b>
                  <span className="price"><strong>{money(d.now)}</strong></span>
                  <span className="vs">{d.pct}% below its usual {money(d.was)} (charged on {d.held} checks){d.lowest ? '. Lowest we have logged.' : ''}</span>
                  <span className="asof">Amazon price, {fmtDate(d.date)}</span>
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}
      <p className="price-note">{AMAZON_PRICE_NOTE}</p>
      <ReportLink what="price" />
    </section>
  )
}

export default function App() {
  // First render matches the prerendered HTML; saved choices are applied right after hydration.
  const [notes, setNotes] = useState(false)
  const [system, setSystemState] = useState<string>('any')
  const [mac, setMac] = useState(false)
  useEffect(() => {
    setNotes(new URLSearchParams(location.search).has('notes'))
    const saved = localStorage.getItem('themis.system')
    if (saved) setSystemState(saved)
    setMac(/Mac|iP(hone|ad)/.test(navigator.platform))
  }, [])
  const [notSure, setNotSure] = useState(false)
  const setSystem = (s: string) => { setSystemState(s); localStorage.setItem('themis.system', s); if (s !== 'any') setNotSure(false) }
  const [type, setType] = useState('')
  const [proto, setProto] = useState('')
  const [avoid, setAvoid] = useState<string[]>([])
  const [searchOpen, setSearchOpen] = useState(false)
  // First render uses the build time so it matches the prerendered HTML; then the visitor's clock takes over,
  // so holiday links and the header theme switch on the right day even between builds.
  const [now, setNow] = useState(() => localDate(siteLive.built))
  useEffect(() => setNow(new Date()), [])
  const dealsFirst = dealSeason(now)
  const hol = holNow(now)

  const [pastHero, setPastHero] = useState(false)
  useEffect(() => {
    const h = document.querySelector('.hero')
    if (!h) return
    const io = new IntersectionObserver(([e]) => setPastHero(!e.isIntersecting), { threshold: 0 })
    io.observe(h)
    return () => io.disconnect()
  }, [])

  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      const typing = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT'
      if ((e.key === 'k' && (e.metaKey || e.ctrlKey)) || (e.key === '/' && !typing)) { e.preventDefault(); setSearchOpen(true) }
      if (e.key === 'Escape') setSearchOpen(false)
    }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [])

  return (
    <NotesCtx.Provider value={notes}>
      <a className="skip" href="#main">Skip to content</a>

      <header className={hol ? `hdr hol-head hol-${hol.theme}` : 'hdr'} style={hol ? holStyle(hol.theme) : undefined}>
        <div className="wrap hdr-in">
          <a className="brand" href={SITE} aria-label="ThemisReviews home">
            <img src={`${SITE}assets/favicon.png`} alt="" width={34} height={34} />
            <span className="serif">ThemisReviews</span>
          </a>
          {hol && hol.note && <p className="hol-note">{hol.note}</p>}
          <nav className="top-nav" aria-label="Main">
            <a href="#picks">Top picks</a>
            <a href="#gifts">Gifts and deals</a>
            <a href="#protocols">Protocols</a>
            <a href="#systems">Systems</a>
            <a href="#trust">How we score</a>
          </nav>
          <button className="search-btn" onClick={() => setSearchOpen(true)} aria-label="Search">
            {Icon.search}<span>Search</span><kbd className="kbd-hint">{mac ? '⌘K' : 'Ctrl K'}</kbd>
          </button>
          {notes && (
            <button className="notes-btn on" onClick={() => setNotes(false)} aria-pressed={notes} aria-label="Design notes">
              {Icon.spark}<span>Design notes</span>
            </button>
          )}
        </div>
      </header>

      <main id="main">
        <section className="hero">
          <div className="wrap hero-in">
            <Note id="hero">
              <div className="hero-copy">
                <p className="kicker"><i aria-hidden="true" />Prices checked {fmtDate(priceRange.from)} to {fmtDate(priceRange.to)}. Each price shows its own date.</p>
                <h1 className="serif">Smart home gear, <em>weighed fairly.</em></h1>
                <p className="proof-line">{data.pages.length} rankings from real Amazon ratings, reviews and prices. Prices checked {fmtDate(priceRange.from)} to {fmtDate(priceRange.to)}.</p>
                <p className="lede">{data.pages.length} rankings scored from real Amazon ratings, review counts and prices. Tell us what runs your home and what you want to add, and we'll take you to the ranking that fits.</p>
              </div>
            </Note>
            <div className="hero-side">
              <Gifts now={now} system={system} compact />
            </div>
            {/* Full width under both hero columns, so the headline side doesn't leave a gap. */}
            <div className="hero-router">
              <Note id="router">
              <RouterCard system={system} setSystem={setSystem} notSure={notSure} setNotSure={setNotSure} type={type} setType={setType} proto={proto} setProto={setProto} avoid={avoid} setAvoid={setAvoid} onSearch={() => setSearchOpen(true)} />
              </Note>
            </div>
          </div>
        </section>

        <div className="wrap">
          <PageNav />
          {dealsFirst && <Drops system={system} avoid={avoid} />}
          <PicksByType system={system} avoid={avoid} type={type} setType={setType} proto={proto} setProto={setProto} />
          <BestOf now={now} />
          {!dealsFirst && <Drops system={system} avoid={avoid} />}
          <ProtocolDecision system={system} />
          <Systems system={system} setSystem={setSystem} notSure={notSure} />
          <Trust />
          <RequestBox />
          <Note id="a11y">
            <Footer />
          </Note>
        </div>
      </main>

      <nav className={pastHero ? 'tabbar show' : 'tabbar'} aria-label="Quick">
        <a href="#main" className="on">{Icon.home}<span>Home</span></a>
        <a href="#picks">{Icon.grid}<span>Picks</span></a>
        <a href="#gifts">{Icon.tag}<span>Deals</span></a>
        <button onClick={() => setSearchOpen(true)}>{Icon.search}<span>Search</span></button>
      </nav>

      {notes && (
        <aside className="notes-legend" aria-label="Design principles used">
          <b>Design notes on</b>
          <span>{Object.keys(PRINCIPLES).length} principles annotated in place. Turn them off in the header.</span>
        </aside>
      )}

      <SearchPalette open={searchOpen} onClose={() => setSearchOpen(false)} system={system} />
    </NotesCtx.Provider>
  )
}
