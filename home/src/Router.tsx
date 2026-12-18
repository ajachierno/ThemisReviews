import { useEffect, useMemo, useRef, useState } from 'react'
import { data, SYSTEMS, PROTOCOL_ORDER, SHORT, HUB_NAME, worksWith, rankUrl, familyUrl, unsupportedAvoid, type Page, type Product } from './data'
import { systems } from './home'

/** Placeholder for the 8 most-visited types until analytics picks them. */
export const POPULAR_TYPES = ['Light switches', 'Smart plugs', 'Motion sensors', 'Door and window sensors', 'Smart locks', 'Thermostats', 'Leak sensors', 'Smart bulbs']
export const ALL_TYPES = [...new Set(data.pages.map((p) => p.type))].sort()

export const AVOID = [
  { id: 'neutral_wire', label: 'No neutral wire' },
  { id: 'hub', label: 'No extra hub' },
  { id: 'subscription', label: 'No subscription' },
] as const

/** "No hub" means no extra hub: when the system's own hub speaks the ranking's protocol, that hub is enough. */
export function fits(p: Product, system: string, avoid: string[], protocol = '') {
  if (!worksWith(p, system)) return false
  const ww = p.works_without ?? {}
  return avoid.every((a) => ww[a as keyof typeof ww] === true || (a === 'hub' && isDirect(system, protocol)))
}
const directCache = new Map<string, string[]>()
export function isDirect(system: string, protocol: string) {
  if (system === 'any' || !protocol) return false
  if (!directCache.has(system)) directCache.set(system, directProtocols(system).direct)
  return directCache.get(system)!.includes(protocol)
}
/** Deal-breakers to hand to a live page: "hub" is already satisfied on a protocol the system speaks directly. */
export const linkAvoid = (system: string, protocol: string, avoid: string[]) => (isDirect(system, protocol) ? avoid.filter((a) => a !== 'hub') : avoid)

/** Protocols a system's own hub speaks directly, from the systems comparison "Radios" row. Parenthetical notes are dropped, not split on. */
export function directProtocols(system: string) {
  const r = systems.find((x) => x.name === system)?.setup.find((x) => x.k === 'Radios')?.v ?? ''
  const clean = r.replace(/\([^)]*\)/g, '').split(/\. /)[0]
  if (/^none/i.test(clean.trim())) return { text: r, direct: [] as string[] }
  // A radio only counts as built in if our rankings back it up: at least one ranked product on that protocol lists the system.
  const backed = (p: string) => data.pages.some((pg) => pg.protocol === p && pg.all.some((x) => (x.works_with ?? []).includes(system)))
  return { text: r, direct: PROTOCOL_ORDER.filter((p) => new RegExp(`\\b${p.replace('-', '.?')}\\b`, 'i').test(clean) && backed(p)) }
}

export function requestIt(text: string) {
  window.dispatchEvent(new CustomEvent('themis:request', { detail: text }))
}

type Props = {
  system: string
  setSystem: (s: string) => void
  notSure: boolean
  setNotSure: (b: boolean) => void
  type: string
  setType: (t: string) => void
  proto: string
  setProto: (p: string) => void
  avoid: string[]
  setAvoid: (a: string[]) => void
  onSearch: () => void
}

export function RouterCard({ system, setSystem, notSure, setNotSure, type, setType, proto, setProto, avoid, setAvoid, onSearch }: Props) {
  const [more, setMore] = useState(avoid.length > 0)
  const [choose, setChoose] = useState(false)
  const sysLabel = SYSTEMS.find((s) => s.id === system)?.label ?? ''

  const rankings = useMemo(() => {
    if (!type) return []
    return data.pages
      .filter((p) => p.type === type && (!proto || p.protocol === proto))
      .map((page) => ({ page, n: page.all.filter((p) => fits(p, system, avoid, page.protocol)).length }))
      .sort((a, b) => b.n - a.n)
  }, [type, proto, system, avoid])
  // A product can sit in more than one protocol ranking (a Matter-over-Wi-Fi plug, say), so count unique products.
  const uniq = (sys: string, av: string[]) => new Set(rankings.flatMap((r) => r.page.all.filter((p) => fits(p, sys, av, r.page.protocol)).map((p) => p.asin))).size
  const total = useMemo(() => uniq(system, avoid), [rankings, system, avoid]) // eslint-disable-line react-hooks/exhaustive-deps
  const withHub = useMemo(() => (avoid.includes('hub') ? uniq(system, avoid.filter((a) => a !== 'hub')) : 0), [rankings, system, avoid]) // eslint-disable-line react-hooks/exhaustive-deps
  const looser = useMemo(() => (system !== 'any' ? uniq('any', avoid) : 0), [rankings, system, avoid]) // eslint-disable-line react-hooks/exhaustive-deps

  const lc = type.toLowerCase()
  const protoTypes = useMemo(() => (proto ? new Set(data.pages.filter((p) => p.protocol === proto).map((p) => p.type)) : null), [proto])
  const typeList = protoTypes ? ALL_TYPES.filter((t) => protoTypes.has(t)) : ALL_TYPES
  const direct = system === 'any' ? [] : directProtocols(system).direct
  const label = !type
    ? 'Pick a device type'
    : `Show ${total} ranked ${proto ? `${SHORT[proto] ?? proto} ` : ''}${lc}${system !== 'any' ? ` that work with ${sysLabel}` : ''}`
  const pickProto = (p: string) => {
    setProto(p); setChoose(false)
    if (p && type && !data.pages.some((x) => x.protocol === p && x.type === type)) setType('')
  }
  // deal-breakers a target ranking page can't apply (after the system's own hub has covered "no extra hub")
  const lost = [...new Set(rankings.flatMap((r) => unsupportedAvoid(r.page.slug, linkAvoid(system, r.page.protocol, avoid))))]
  const famAll = type ? new Set(data.pages.filter((p) => p.type === type).flatMap((p) => p.all.map((x) => x.asin))).size : 0
  const famHref = type ? familyUrl(type, system, proto ? linkAvoid(system, proto, avoid) : direct.length ? avoid.filter((a) => a !== 'hub') : avoid, proto || undefined) : null
  // "Not sure yet" visitors go to the all-protocol table first instead of being asked to pick a protocol ranking
  const famFirst = notSure && system === 'any' && !proto && !!famHref && total > 0
  const go = (page: Page) => rankUrl(page.slug, system, linkAvoid(system, page.protocol, avoid))
  // On a phone the result of a pick lands below the fold; bring it up so the tap visibly does something.
  const live = useRef<HTMLDivElement>(null)
  const mounted = useRef(false)
  useEffect(() => {
    if (!mounted.current) { mounted.current = true; return }
    const el = live.current
    if (!type || !el || window.innerWidth >= 760) return
    const r = el.getBoundingClientRect()
    if (r.bottom > window.innerHeight - 16) window.scrollBy({ top: r.top - window.innerHeight * 0.4, behavior: 'smooth' })
  }, [type, choose])

  return (
    <div className="router">
      <p className="router-q" id="sys-label">I use</p>
      <div className="sys-opts" role="radiogroup" aria-labelledby="sys-label">
        {SYSTEMS.map((s) => {
          const on = s.id === 'any' ? system === 'any' && notSure : system === s.id
          return (
            <button key={s.id} role="radio" aria-checked={on} className={on ? 'chip on' : 'chip'}
              onClick={() => { setSystem(s.id); setNotSure(s.id === 'any'); setChoose(false) }}>
              {s.id === 'any' ? 'Not sure yet/see all' : s.label}
            </button>
          )
        })}
      </div>

      {notSure && system === 'any' && <p className="router-sub">No problem. Pick what you want to add and we'll show everything we rank for it, or <a className="link" href="#systems">compare the 7 systems</a> first.</p>}

      <p className="router-q" id="proto-label">With this protocol</p>
      <div className="sys-opts proto-opts" role="radiogroup" aria-labelledby="proto-label">
        <button role="radio" aria-checked={!proto} className={!proto ? 'chip sm on' : 'chip sm'} onClick={() => pickProto('')}>Any protocol</button>
        {[...direct, ...PROTOCOL_ORDER.filter((p) => !direct.includes(p))].map((p) => (
          <button key={p} role="radio" aria-checked={proto === p} className={`chip sm${proto === p ? ' on' : ''}${direct.includes(p) ? ' direct' : ''}`}
            onClick={() => pickProto(proto === p ? '' : p)} title={direct.includes(p) ? `${sysLabel} speaks ${p} directly` : undefined}>
            {SHORT[p] ?? p}{direct.includes(p) && <span className="dot" aria-label={`, built into ${sysLabel}`} />}
          </button>
        ))}
      </div>
      {direct.length > 0 && <p className="router-sub"><span className="dot" aria-hidden="true" /> Built into {HUB_NAME[system] ?? sysLabel}, so these need no extra bridge.</p>}
      {type && avoid.length > 0 && lost.length > 0 && (
        <p className="router-sub">Some of these ranking pages can't filter by {lost.map((a) => AVOID.find((x) => x.id === a)?.label.replace(/^No /, '').toLowerCase()).join(' or ')} yet. The counts here already include that filter; check each pick's tags on the page.</p>
      )}

      <label className="router-q" htmlFor="type-sel">I want to add</label>
      <select id="type-sel" value={type} onChange={(e) => { setType(e.target.value); setChoose(false) }}>
        <option value="">Choose from {proto ? `${typeList.length} ${SHORT[proto] ?? proto}` : `all ${ALL_TYPES.length}`} device types…</option>
        {typeList.map((t) => <option key={t} value={t}>{t}</option>)}
      </select>
      {POPULAR_TYPES.some((t) => typeList.includes(t)) && <p className="chips-label" id="common-label">Common categories</p>}
      <div className="type-chips" aria-labelledby="common-label">
        {POPULAR_TYPES.filter((t) => typeList.includes(t)).map((t) => (
          <button key={t} className={type === t ? 'chip sm on' : 'chip sm'} aria-pressed={type === t} onClick={() => { setType(type === t ? '' : t); setChoose(false) }}>{t}</button>
        ))}
      </div>

      <button className="more-btn" aria-expanded={more} onClick={() => setMore(!more)}>{more ? 'Hide' : 'More'} filters{avoid.length ? ` (${avoid.length})` : ''}</button>
      {more && (
        <div className="avoid" role="group" aria-label="Deal-breakers">
          {AVOID.map((a) => {
            const on = avoid.includes(a.id)
            return <button key={a.id} role="checkbox" aria-checked={on} className={on ? 'chip sm on' : 'chip sm'} onClick={() => setAvoid(on ? avoid.filter((x) => x !== a.id) : [...avoid, a.id])}>{on ? '✓ ' : ''}{a.label}</button>
          })}
        </div>
      )}

      <div aria-live="polite" ref={live}>
        {type && total === 0 ? (
          <div className="empty-route">
            <p><b>No ranked {lc} fit all of that.</b></p>
            {withHub > 0 && <button className="link" onClick={() => setAvoid(avoid.filter((a) => a !== 'hub'))}>{withHub} work{withHub === 1 ? 's' : ''} with {sysLabel || 'it'} if you allow the maker's own hub or bridge: show them</button>}
            {avoid.length > 0 && <button className="link" onClick={() => setAvoid([])}>Drop the deal-breakers</button>}
            {looser > 0 && <button className="link" onClick={() => { setSystem('any'); setNotSure(true) }}>See all {looser} for any system</button>}
            <button className="link" onClick={() => requestIt(`${type}${system !== 'any' ? ` that work with ${sysLabel}` : ''}${avoid.length ? ` (${avoid.map((a) => AVOID.find((x) => x.id === a)?.label.toLowerCase()).join(', ')})` : ''}`)}>Ask us to rank more</button>
          </div>
        ) : famFirst ? (
          <a className="btn wide" href={famHref!}>Compare all {famAll} ranked {lc} →</a>
        ) : rankings.length > 1 && choose ? (
          <ul className="chooser">
            {rankings.map((r) => (
              <li key={r.page.slug}><a className={r.n ? '' : 'none'} href={go(r.page)}><span>{r.page.protocol} {lc}</span><small>{r.n ? `${r.n} of ${r.page.count} fit` : `none of ${r.page.count} fit`}</small></a></li>
            ))}
          </ul>
        ) : (
          rankings.length > 1
            ? <button className="btn wide" onClick={() => setChoose(true)}>{label} →</button>
            : rankings.length === 1
              ? <a className="btn wide" href={go(rankings[0].page)}>{label} →</a>
              : <button className="btn wide" disabled>{label}</button>
        )}
      </div>
      {type && rankings.length > 1 && !choose && total > 0 && !famFirst && <p className="router-sub">{rankings.length} rankings across {[...new Set(rankings.map((r) => r.page.protocol))].join(', ')}. You'll pick one next.</p>}
      {type && total > 0 && famHref && !famFirst && <a className="link router-family" href={famHref}>Or compare all {famAll} ranked {lc} in one table{proto ? `, filtered to ${SHORT[proto] ?? proto}` : ''} →</a>}
      {type && <p className="router-sub">Top picks for this choice are in <a href="#picks" className="link">Quick view of top rated items</a> below.</p>}
      <button className="link router-search" onClick={onSearch}>Or search by brand or model</button>
    </div>
  )
}
