import { useEffect, useMemo, useRef, useState } from 'react'
import { useModal } from './useModal'
import { data, PROTOCOL_ORDER, SYSTEMS, pagesByProtocol, pageBySlug, rankUrl, money, fmtDate, SITE, updates, ASSOCIATE, worksWith, siteLive, stripNow, salesCalendar, localDate, type Product } from './data'
import { systems, glance, glanceHead, protocolDetail, footerLinks, notAffiliated } from './home'
import { Note } from './notes'
import { directProtocols } from './Router'

const ext = { target: '_blank', rel: 'noreferrer' } as const
export const REQUEST_ENDPOINT = siteLive.request_endpoint
export const REPORT = 'https://github.com/ajachierno/ThemisReviews/issues/new'

/** Drop stale cached prices from system buy links: Amazon links say "See price on Amazon". */
function buyLabel(label: string, href: string) {
  if (!/amazon\./i.test(href)) return label
  const item = label.replace(/:?\s*\$[\d,.]+(\s*on Amazon)?/i, '').trim()
  return item && !/^on Amazon$/i.test(item) ? `${item}: see price on Amazon` : 'See price on Amazon'
}

export function ReportLink({ what }: { what: string }) {
  return <a className="report" href={REPORT} {...ext}>See a wrong {what}? Report a mistake</a>
}

/* ---------------------------------------------------------------- page nav */
export function PageNav() {
  const items = [
    ['gifts', 'Gifts and deals'], ['picks', 'Top picks'], ['drops', 'Price drops'],
    ['protocols', 'Which protocol'], ['systems', 'Compare systems'], ['trust', 'How this site works'],
  ]
  return (
    <nav className="page-nav" aria-label="On this page">
      {items.map(([id, label]) => <a key={id} href={`#${id}`} className="chip">{label}</a>)}
    </nav>
  )
}

/* ----------------------------------------- gifts by budget + works anywhere */
const BIG4 = ['Apple Home', 'Google Home', 'Amazon Alexa', 'SmartThings']
/** Gift-friendly types: they plug in or stick on, so nobody needs an electrician or a hub. */
const GIFT_TYPES = ['Smart plugs', 'Smart bulbs', 'Outdoor smart plugs', 'Light strips', 'Lamps', 'Leak sensors', 'Air quality monitors', 'Smart power strips', 'Presence sensors']
const BUDGETS = [25, 50, 100]
const giftPool = (() => {
  const seen = new Set<string>()
  const out: { p: Product; slug: string; type: string; captured: string | null }[] = []
  for (const pg of data.pages)
    if (GIFT_TYPES.includes(pg.type))
      for (const p of pg.top)
        if (!seen.has(p.asin) && p.works_without?.hub === true) { seen.add(p.asin); out.push({ p, slug: pg.slug, type: pg.type, captured: pg.data_captured }) }
  return out.sort((a, b) => b.p.reviews_count - a.p.reviews_count)
})()
function giftPicks(system: string, budget: number) {
  const types = new Set<string>()
  return giftPool.filter(({ p, type }) => {
    const ok = p.price <= budget && (system === 'any' ? BIG4.every((s) => (p.works_with ?? []).includes(s)) : worksWith(p, system)) && !types.has(type)
    if (ok) types.add(type)
    return ok
  }).slice(0, 6)
}

const md = (iso: string) => new Date(iso + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' })

export function Gifts({ now, system = 'any', compact = false }: { now: Date; system?: string; compact?: boolean }) {
  const strip = stripNow(now)
  const hols = strip.filter((x) => x.holiday), gifts = strip.filter((x) => !x.holiday)
  const cal = salesCalendar(now)
  const [open, setOpen] = useState(false)
  const [budget, setBudget] = useState(50)
  const sysLabel = SYSTEMS.find((x) => x.id === system)?.label ?? ''
  const picks = giftPicks(system, budget)
  return (
    <section id="gifts" className={compact ? 'gifts-compact' : ''} aria-labelledby="gifts-h">
      <div className="sec-h"><h2 id="gifts-h">Gifts and holiday deals</h2></div>
      <Note id="guides">
        <div className="gift-row">
          {hols.map((h) => <a key={h.slug} className={`chip budget hol hol-${h.theme}`} href={`${SITE}${h.slug}.html`}>{h.label}</a>)}
          {gifts.map((g) => (
            <a key={g.slug} className="chip budget" href={`${SITE}${g.slug}.html`}>{g.label.replace(/^Smart Home Gifts:?\s*/i, '').replace(/^Gifts\s*/i, '')}</a>
          ))}
        </div>
      </Note>
      {cal.length > 0 && (
        <ul className="deal-row" aria-label="Holiday sales calendar">
          {cal.map((c) => {
            const body = <>
              <span className={`st ${c.status}`}>{c.status === 'live' ? 'Live now' : c.status === 'soon' ? 'Coming up' : 'Ended'}</span>
              <b>{c.label}</b>
              <small>{c.status === 'soon' ? `Deals open ${md(c.from)}` : c.status === 'live' ? `Through ${md(c.lastDay)}` : `Ended ${md(c.lastDay)}`}</small>
            </>
            return <li key={c.slug}>{c.status === 'live' ? <a className="deal live" href={`${SITE}${c.slug}.html`}>{body}</a> : <div className={`deal ${c.status}`}>{body}</div>}</li>
          })}
        </ul>
      )}
      <div className="anywhere">
        <button className="more-btn" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide' : 'Show'} easy gifts: plug in, no hub, no wiring</button>
        {open && (
          <>
            <p className="small">{system === 'any'
              ? <><b>Not sure what they use?</b> These run on their own app and also work with Apple Home, Google Home, Alexa and SmartThings.</>
              : <>Picks that work with {sysLabel} and need no hub.</>}</p>
            <div className="gift-budget" role="radiogroup" aria-label="Budget">
              {BUDGETS.map((b) => <button key={b} role="radio" aria-checked={budget === b} className={budget === b ? 'chip sm on' : 'chip sm'} onClick={() => setBudget(b)}>Under ${b}</button>)}
            </div>
            {picks.length === 0 ? <p className="small muted">None of our ranked gift picks fit that budget{system !== 'any' ? ` and ${sysLabel}` : ''}. Try a higher budget.</p> : (
              <ul className="anywhere-list">
                {picks.map(({ p, slug, type, captured }) => (
                  <li key={p.asin}>
                    <a href={rankUrl(slug, system, [], p.asin)}>
                      <img src={p.image} alt="" loading="lazy" />
                      <span><b>{p.brand} {p.model}</b><small>{type} · {money(p.price)} on Amazon{captured ? `, ${fmtDate(captured)}` : ''}</small></span>
                    </a>
                  </li>
                ))}
              </ul>
            )}
            <p className="muted small">{ASSOCIATE} Check the delivery date on Amazon before you order a gift.</p>
          </>
        )}
      </div>
    </section>
  )
}

/* ------------------------------------------------------------- best of 2026 */
export function BestOf({ now }: { now: Date }) {
  // Unlinked until its reveal date, the same rule build.py applies to the classic home.
  if (now < localDate(siteLive.best_of.reveal)) return null
  const bestOf = { href: `${siteLive.best_of.slug}.html` }
  const winners = data.pages.reduce((n, p) => n + p.top.filter((t) => (t.awards ?? []).length).length, 0)
  return (
    <Note id="bestof">
      <a className="bestof" href={`${SITE}${bestOf.href}`}>
        <span><small>Best of 2026</small><b>Every 2026 award winner from our {data.pages.length} rankings in one table</b><em>{winners} award winners, with the same plain labels the rankings use.</em></span>
        <span aria-hidden="true">→</span>
      </a>
    </Note>
  )
}

/* ------------------------------------------------ protocols as a decision */
const radiosFor = directProtocols

/* Review pages link back to ./#z-wave, ./#wifi and so on (the slugs the
   classic home used), and to ./#compare for the protocol section. */
export const protoSlug = (name: string) => name.toLowerCase().replace(/^wi-fi$/, 'wifi').replace(/[^a-z0-9]+/g, '-')

/* The controller each protocol needs, from that protocol's hubs page (top 3
   award picks). Wi-Fi has no entry: Wi-Fi devices join the router directly. */
const CONTROLLERS: Record<string, { slug: string; note: string }> = {
  'Z-Wave': { slug: 'z-wave-controllers', note: 'Z-Wave needs a controller: a hub, or a USB stick plugged into a Home Assistant box.' },
  'Zigbee': { slug: 'zigbee-coordinators', note: 'Zigbee needs a coordinator: a hub like the Hue Bridge, or a USB dongle for Home Assistant or Zigbee2MQTT.' },
  'Matter': { slug: 'matter-controllers', note: 'Matter needs a controller. A recent Apple, Google or Amazon speaker can do it, and a hub adds local control. Thread-based Matter devices also need a Thread border router.' },
  'Thread': { slug: 'thread-border-routers', note: 'Thread devices reach your network through a border router. Some HomePod, Nest and Echo models already are one.' },
  'Bluetooth': { slug: 'bluetooth-proxies', note: 'Bluetooth devices pair with a phone. To reach them from Home Assistant across the house, add an ESPHome Bluetooth proxy.' },
  'Lutron Clear Connect': { slug: 'lutron-bridges', note: 'Caseta needs a Lutron Smart Bridge for the app, schedules and voice control. Pico remotes pair to dimmers without one.' },
  '433 MHz RF': { slug: 'rf-bridges', note: '433 MHz devices pair with their own remote. To use them from a hub, add an RF bridge. SDR receivers only listen, so they read sensors but can\'t send.' },
}
const amazonUrl = (asin: string) => `https://www.amazon.com/dp/${asin}?tag=themisreviews-20&linkCode=ll1`

function Controllers({ name, system }: { name: string; system: string }) {
  const c = CONTROLLERS[name]
  const page = c && pageBySlug.get(c.slug)
  if (!c || !page || !page.top.length) return null
  return (
    <div className="ctl">
      <h4>Controllers</h4>
      <p className="ctl-note">{c.note}</p>
      <ul className="ctl-list">
        {page.top.map((p) => (
          <li key={p.asin}>
            <a href={amazonUrl(p.asin)} target="_blank" rel="sponsored nofollow noopener">
              <img src={p.image} alt={`${p.brand} ${p.model}`} loading="lazy" />
              <span className="ctl-txt">
                {p.awards?.[0] && <span className="ctl-award">{p.awards[0]}</span>}
                <b>{p.brand} {p.model}</b>
                <span className="ctl-meta"><span aria-hidden="true">★</span> {p.rating.toFixed(1)} ({p.reviews_count.toLocaleString()}) · {money(p.price)}</span>
              </span>
            </a>
          </li>
        ))}
      </ul>
      <a className="ctl-all" href={rankUrl(c.slug, system)}>All {page.count} in our {name} {page.type.toLowerCase()} ranking →</a>
      <p className="ctl-disclose">{ASSOCIATE} Prices are Amazon's as of {fmtDate(page.data_captured ?? data.captured)}.</p>
    </div>
  )
}

export function ProtocolDecision({ system }: { system: string }) {
  const [open, setOpen] = useState<string | null>(null)
  useEffect(() => {
    const fromHash = () => {
      const h = decodeURIComponent(location.hash.slice(1))
      const name = PROTOCOL_ORDER.find((p) => protoSlug(p) === h)
      if (!name && h !== 'compare') return
      if (name) setOpen(name)
      // Scroll again once hydration and the opened card have settled; the
      // browser's own jump happens before the layout above it is final.
      setTimeout(() => document.getElementById(h)?.scrollIntoView(), 150)
    }
    fromHash()
    window.addEventListener('hashchange', fromHash)
    return () => window.removeEventListener('hashchange', fromHash)
  }, [])
  const sysLabel = SYSTEMS.find((s) => s.id === system)?.label ?? ''
  const { text, direct } = system === 'any' ? { text: '', direct: [] as string[] } : radiosFor(system)
  const order = [...direct, ...PROTOCOL_ORDER.filter((p) => !direct.includes(p))]
  return (
    <section id="protocols" aria-labelledby="proto-h">
      <span id="compare" className="anchor" aria-hidden="true" />
      <div className="sec-h"><h2 id="proto-h">Z-Wave vs Zigbee vs Matter: which fits your home?</h2></div>
      <Note id="protocols">
        <p className="sec-sub">
          {system === 'any'
            ? 'Pick your system at the top and the protocols it speaks directly move to the front.'
            : `${sysLabel} radios, from our system comparison: ${text}${text.endsWith('.') ? '' : '.'}${direct.length ? ` Shown first: ${direct.join(', ')}.` : ''}`}
        </p>
      </Note>
      <ul className="decide-grid">
        {order.map((name) => {
          const d = protocolDetail.get(name)
          const row = glance.find((r) => r[0] === name)
          const n = (pagesByProtocol.get(name) ?? []).length
          const isOpen = open === name
          const isDirect = direct.includes(name)
          return (
            <li key={name} id={protoSlug(name)} className={`decide ${isDirect ? 'direct' : ''} ${isOpen ? 'open' : ''}`}>
              <div className="decide-h">
                <h3>{name}</h3>
                {isDirect && <span className="tag">Direct with {sysLabel}</span>}
                <span className="badge">{n} rankings</span>
              </div>
              {d && <p className="take">{d.take}</p>}
              {row && (
                <dl className="facts">
                  {row.slice(1).map((c, i) => <div key={i}><dt>{glanceHead[i + 1]}</dt><dd>{c}</dd></div>)}
                </dl>
              )}
              <Controllers name={name} system={system} />
              <button className="more-btn" aria-expanded={isOpen} aria-controls={`proto-body-${name.replace(/\W+/g, '-')}`} onClick={() => setOpen(isOpen ? null : name)}>{isOpen ? 'Hide' : 'Show'} what's good, what to watch, and all {n} rankings</button>
              {d && (
                <div className="proto-body" id={`proto-body-${name.replace(/\W+/g, '-')}`} hidden={!isOpen}>
                  <div className="pc">
                    <div><h4 className="pro-h">What's good</h4><ul>{d.pros.map((x) => <li key={x}>{x}</li>)}</ul></div>
                    <div><h4 className="con-h">What to watch</h4><ul>{d.cons.map((x) => <li key={x}>{x}</li>)}</ul></div>
                  </div>
                  <ul className="proto-list">
                    {(pagesByProtocol.get(name) ?? []).map((p) => <li key={p.slug}><a href={rankUrl(p.slug, system)}>{p.type}<small>{p.count}</small></a></li>)}
                  </ul>
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/* --------------------------------------- systems, for people still choosing */
export function Systems({ system, setSystem, notSure }: { system: string; setSystem: (s: string) => void; notSure: boolean }) {
  const [expanded, setExpanded] = useState(notSure)
  const [open, setOpen] = useState<string | null>(null)
  useEffect(() => { if (notSure) setExpanded(true) }, [notSure])
  return (
    <section id="systems" aria-labelledby="systems-h">
      <div className="sec-h"><h2 id="systems-h">{notSure ? 'Not sure yet? Start with the system' : 'Compare the 7 systems'}</h2></div>
      <Note id="systems">
        <p className="sec-sub">The system is the app and hub that runs everything, and it decides which protocols you can use. Pick it before you buy switches and sensors.</p>
      </Note>
      {!expanded ? (
        <button className="btn ghost" onClick={() => setExpanded(true)}>Compare the 7 systems</button>
      ) : (
        <>
          <p className="disclose">{ASSOCIATE} Amazon links below are affiliate links; it doesn't change what we recommend. Where Amazon isn't the right place to buy, we link to the maker.</p>
          <ul className="sys-grid">
            {systems.map((s) => {
              const mine = system === s.name
              const isOpen = open === s.name
              return (
                <li key={s.name} className={`sys ${mine ? 'mine' : ''}`}>
                  <div className="sys-top">
                    <div><a className="sys-name" href={s.site} {...ext}>{s.name}</a><small>{s.maker}</small></div>
                    <button className={mine ? 'chip on' : 'chip'} aria-pressed={mine} onClick={() => setSystem(mine ? 'any' : s.name)}>{mine ? '✓ My system' : 'This is mine'}</button>
                  </div>
                  <p className="best-for"><span>Best for</span>{s.bestFor}</p>
                  <div className="pc">
                    <div><h3 className="pro-h">Good</h3><ul>{(isOpen ? s.pros : s.pros.slice(0, 2)).map((x) => <li key={x}>{x}</li>)}</ul></div>
                    <div><h3 className="con-h">Watch</h3><ul>{(isOpen ? s.cons : s.cons.slice(0, 2)).map((x) => <li key={x}>{x}</li>)}</ul></div>
                  </div>
                  {(s.pros.length > 2 || s.cons.length > 2) && <button className="more-btn" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : s.name)}>{isOpen ? 'Fewer' : 'All'} pros and cons</button>}
                  <dl className="setup">{s.setup.map((x) => <div key={x.k}><dt>{x.k}</dt><dd>{x.v}</dd></div>)}</dl>
                  <div className="buy-row">{s.buy.map((b) => <a key={b.href} className="buy-link" href={b.href} {...ext}>{buyLabel(b.label, b.href)}</a>)}</div>
                </li>
              )
            })}
          </ul>
          <ReportLink what="system detail" />
        </>
      )}
    </section>
  )
}

/* ----------------------------------------------------- how this site works */
export function Trust() {
  const zw = pageBySlug.get('z-wave-switches')
  const since = new Date(Date.parse(data.captured) - 6 * 864e5).toISOString().slice(0, 10)
  const audited = data.pages.filter((p) => p.updated && p.updated >= since).length
  return (
    <section id="trust" aria-labelledby="trust-h">
      <div className="sec-h"><h2 id="trust-h">How this site works</h2></div>
      <Note id="score">
        <div className="trust-grid">
          <div className="trust score-card">
            <h3>How we score</h3>
            <p>Every ranking publishes its weights. Z-Wave light switches:</p>
            {zw?.weights && (
              <div className="bar" role="img" aria-label={`Rating ${Math.round(zw.weights.rating * 100)}%, review volume ${Math.round(zw.weights.reviews * 100)}%, features ${Math.round(zw.weights.features * 100)}%`}>
                <span style={{ width: `${zw.weights.rating * 100}%` }} className="w1">{Math.round(zw.weights.rating * 100)}%</span>
                <span style={{ width: `${zw.weights.reviews * 100}%` }} className="w2">{Math.round(zw.weights.reviews * 100)}%</span>
                <span style={{ width: `${zw.weights.features * 100}%` }} className="w3">{Math.round(zw.weights.features * 100)}%</span>
              </div>
            )}
            {/* Names sit under the bar: inside it they were cut off ("Revie...") in the narrow desktop card. */}
            {zw?.weights && <p className="bar-key" aria-hidden="true"><span><i className="w1" />Rating</span><span><i className="w2" />Review count</span><span><i className="w3" />Features</span></p>}
            <a className="link" href={`${SITE}how-we-rank.html`}>Read the full method →</a>
          </div>
          <div className="trust">
            <h3>Just updated</h3>
            <p className="big">{audited}</p>
            <p>rankings updated between {fmtDate(since)} and {fmtDate(data.captured)}.</p>
            <ul className="updates mini">
              {updates.slice(0, 3).map((u, i) => (
                <li key={i}><a href={rankUrl(u.page.slug)}><span>{u.note}</span><small>{u.page.title.replace(/^The (\d+ )?Best /, '')} · {fmtDate(u.date)}</small></a></li>
              ))}
            </ul>
          </div>
          <div className="trust">
            <h3>All our data</h3>
            <p>Every ranking in one CSV: prices, ratings, review counts, scores and specs, with dates. Free to use.</p>
            <a className="link" href={`${SITE}themis-reviews-data.csv`}>Download the CSV ⇩</a>
          </div>
          <div className="trust">
            <h3>Found something wrong?</h3>
            <p>Prices move and listings change. Tell us and we'll fix it in public.</p>
            <a className="link" href={REPORT} {...ext}>Report a mistake →</a>
          </div>
        </div>
      </Note>
    </section>
  )
}

/* ---------------------------------------------------- request a missing item */
export function RequestBox() {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [bad, setBad] = useState<'' | 'request' | 'email'>('')
  const [hp, setHp] = useState('')
  const t0 = useRef(0)
  const ta = useRef<HTMLTextAreaElement>(null)
  const em$ = useRef<HTMLInputElement>(null)
  const box = useRef<HTMLDivElement>(null)
  const done = useRef<HTMLButtonElement>(null)
  useModal(open, () => setOpen(false), box, '.req-card button')
  useEffect(() => { if (sent) done.current?.focus() }, [sent])
  // Say what's wrong, mark the field and move focus to it.
  const fail = (field: 'request' | 'email', text: string) => { setMsg(text); setBad(field); (field === 'email' ? em$ : ta).current?.focus() }
  const start = (prefill?: string) => { if (prefill !== undefined) setText(prefill); setSent(false); setMsg(''); setBad(''); t0.current = Date.now(); setOpen(true); setTimeout(() => ta.current?.focus(), 20) }
  // Same endpoint, payload and checks as the live home page's request form.
  const submit = async () => {
    const r = text.trim(), em = email.trim()
    if (!r) return fail('request', 'Tell us what you’d like added.')
    if (r.length > 500) return fail('request', 'Keep it under 500 characters.')
    if (!/^[^\s@]+@[^\s@]+\.[A-Za-z]{2,}$/.test(em)) return fail('email', 'Enter a valid email address, like you@example.com.')
    setBusy(true); setMsg(''); setBad('')
    try {
      const res = await fetch(REQUEST_ENDPOINT, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ request: r, email: em, website: hp, elapsed: Date.now() - t0.current, page: location.pathname }) })
      const j = await res.json().catch(() => ({}))
      if (res.ok && j.ok) { setSent(true); setText(''); setEmail('') }
      else setMsg(j.error || 'Couldn’t send that. Try again in a few minutes.')
    } catch { setMsg('Couldn’t send that. Check your connection and try again.') }
    setBusy(false)
  }
  useEffect(() => {
    const h = (e: Event) => start((e as CustomEvent<string>).detail ?? '')
    window.addEventListener('themis:request', h)
    return () => window.removeEventListener('themis:request', h)
  }, [])
  return (
    <section className="request" aria-labelledby="req-h">
      <Note id="request">
        <div className="req-card">
          <div>
            <h2 id="req-h">Missing a protocol, device type or feature?</h2>
            <p>Tell us what you'd like ranked and we'll email you when it's added.</p>
          </div>
          <button className="btn ghost" onClick={() => start()}>Request it</button>
        </div>
      </Note>
      {open && (
        <div className="palette-bg" onClick={() => setOpen(false)}>
          <div ref={box} className="quiz-modal req-modal" role="dialog" aria-modal="true" aria-labelledby="req-dh" onClick={(e) => e.stopPropagation()}>
          <form className="req-form" noValidate onSubmit={(e) => { e.preventDefault(); if (!busy) submit() }}>
            <div className="qm-head"><h2 id="req-dh">What should we rank?</h2><button type="button" className="icon-btn" aria-label="Close" onClick={() => setOpen(false)}>✕</button></div>
            {sent ? (
              <p className="qm-body" role="status">Thanks, got it. We'll email you when it's added.</p>
            ) : (
              <div className="qm-body req-fields">
                <label>Your request<textarea ref={ta} required aria-invalid={bad === 'request'} aria-describedby={bad === 'request' ? 'req-msg' : undefined} maxLength={500} value={text} onChange={(e) => setText(e.target.value)} placeholder="A device type, protocol or feature you couldn't find here" /></label>
                <small className="muted">{text.length}/500</small>
                <label>Your email, so we can tell you when it's added<input ref={em$} type="email" required aria-invalid={bad === 'email'} aria-describedby={bad === 'email' ? 'req-use req-msg' : 'req-use'} autoComplete="email" maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" /></label>
                <small className="muted" id="req-use">We only use it to email you about this request. No newsletter. See our <a className="inline-link" href={`${SITE}privacy.html#request-form`}>privacy policy</a>.</small>
                <input type="text" name="website" tabIndex={-1} autoComplete="off" className="hp" aria-hidden="true" value={hp} onChange={(e) => setHp(e.target.value)} />
                <p className="req-msg" id="req-msg" role="status" aria-live="polite">{msg}</p>
              </div>
            )}
            <div className="qm-foot">
              <button ref={done} type="button" className="btn ghost" onClick={() => setOpen(false)}>{sent ? 'Close' : 'Cancel'}</button>
              {!sent && <button className="btn" disabled={busy}>{busy ? 'Sending…' : 'Send request'}</button>}
            </div>
          </form>
          </div>
        </div>
      )}
    </section>
  )
}

/* ------------------------------------------------------------------ footer */
export function Footer() {
  const link = (href: string) => (href.startsWith('http') ? href : SITE + href)
  const nav = useMemo(() => footerLinks.filter((l) => !/csv/i.test(l.href)), [])
  return (
    <footer className="foot">
      <div className="foot-grid">
        <div>
          <b className="serif foot-brand">ThemisReviews</b>
          <p>Smart home tech, weighed fairly.</p>
        </div>
        <nav aria-label="Footer">
          {nav.map((l) => <a key={l.href} href={link(l.href)} {...(l.href.startsWith('http') ? ext : {})}>{l.text}</a>)}
        </nav>
        <div className="csv">
          <b>Run your own analysis</b>
          <p>Every page in one file: prices, ratings, review counts, scores and specs as of the date shown. Free to use.</p>
          <a className="link" href={`${SITE}themis-reviews-data.csv`}>Download the CSV ⇩</a>
        </div>
      </div>
      <p><b>Affiliate disclosure.</b> {ASSOCIATE} ThemisReviews is reader-supported: when you buy through links on this site we may earn an Amazon Associates commission, at no extra cost to you. Prices and ratings come from Amazon and change over time.</p>
      <p className="muted small">{`Last updated on ${fmtDate(siteLive.updated)}. `}Rankings and prices are updated several times a week and can change as new data comes in. {notAffiliated}</p>
    </footer>
  )
}
