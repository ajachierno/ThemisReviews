import { useMemo } from 'react'
import { data, SYSTEMS, money, fmtDate, rankUrl, compatLine, noNeedChips, AMAZON_PRICE_NOTE, ASSOCIATE, type Product } from './data'
import { POPULAR_TYPES, ALL_TYPES, fits, isDirect, linkAvoid } from './Router'
import { Note } from './notes'

const TIERS = ['Best Overall', 'Best Budget', 'Best Premium']

function ProductCell({ p, award, slug, protocol, system, avoid, sysLabel, count, type, captured }: {
  p: Product; award: string; slug: string; protocol: string; system: string; avoid: string[]; sysLabel: string; count: number; type: string; captured: string | null
}) {
  const compat = compatLine(p, system, sysLabel, protocol, isDirect(system, protocol) ? [protocol] : [])
  return (
    <a className="tier" href={rankUrl(slug, system, linkAvoid(system, protocol, avoid), p.asin)}>
      <span className="tier-award">{award}</span>
      <span className="tier-img"><img src={p.image} alt={`${p.brand} ${p.model}`} loading="lazy" /></span>
      <b>{p.brand} {p.model}</b>
      {compat && <span className="compat">{compat}</span>}
      {noNeedChips(p).length > 0 && <span className="nn">{noNeedChips(p).map((c) => <i key={c}>{c}</i>)}</span>}
      <span className="proof"><span aria-hidden="true">★</span> {p.rating.toFixed(1)} from {p.reviews_count.toLocaleString()} Amazon reviews</span>
      {p.bought_last_month && <span className="bought">{p.bought_last_month} on Amazon</span>}
      <span className="tier-score">Score {p.score} / 100 among {count} {type.toLowerCase()}</span>
      <strong className="tier-price">{money(p.price)}</strong>
      <span className="asof">Amazon price, {captured ? fmtDate(captured) : 'date not recorded'}</span>
    </a>
  )
}

export function PicksByType({ system, avoid, type, setType, proto, setProto }: { system: string; avoid: string[]; type: string; setType: (t: string) => void; proto: string; setProto: (p: string) => void }) {
  const shown = type || (proto ? (data.pages.find((p) => p.protocol === proto && POPULAR_TYPES.includes(p.type)) ?? data.pages.find((p) => p.protocol === proto))!.type : POPULAR_TYPES[0])
  const sysLabel = SYSTEMS.find((s) => s.id === system)?.label ?? ''
  const pages = useMemo(() => data.pages.filter((p) => p.type === shown && (!proto || p.protocol === proto)).sort((a, b) => a.protocol.localeCompare(b.protocol)), [shown, proto])
  const protos = [...new Set(data.pages.filter((p) => p.type === shown).map((p) => p.protocol))].sort()

  return (
    <section id="picks" aria-labelledby="picks-h">
      <div className="sec-h"><h2 id="picks-h">Top picks by device type</h2></div>
      <Note id="picks">
        <div className="tabs-row" role="tablist" aria-label="Device type">
          {POPULAR_TYPES.filter((t) => ALL_TYPES.includes(t)).map((t) => (
            <button key={t} role="tab" aria-selected={shown === t} className={shown === t ? 'chip on' : 'chip'} onClick={() => { setType(t); if (proto && !data.pages.some((p) => p.protocol === proto && p.type === t)) setProto('') }}>{t}</button>
          ))}
          <select aria-label="More device types" value={POPULAR_TYPES.includes(shown) ? '' : shown} onChange={(e) => { if (e.target.value) { setType(e.target.value); if (proto && !data.pages.some((p) => p.protocol === proto && p.type === e.target.value)) setProto('') } }}>
            <option value="">More types…</option>
            {ALL_TYPES.filter((t) => !POPULAR_TYPES.includes(t)).map((t) => <option key={t}>{t}</option>)}
          </select>
        </div>
      </Note>
      {protos.length > 1 && (
        <label className="proto-sel">Protocol
          <select value={proto} onChange={(e) => setProto(e.target.value)}>
            <option value="">All protocols ({protos.length})</option>
            {protos.map((p) => <option key={p}>{p}</option>)}
          </select>
        </label>
      )}
      <p className="disclose">{ASSOCIATE} It doesn't change our rankings, which come from the published formula.</p>
      <div className="type-blocks">
        {pages.map((page) => {
          const tiers = page.top
            .map((p) => ({ p, award: TIERS.find((t) => (p.awards ?? []).includes(t)) ?? (p.awards ?? [])[0] }))
            .filter((x) => x.award)
          const fitting = tiers.filter((x) => fits(x.p, system, avoid, page.protocol))
          const nFit = page.all.filter((p) => fits(p, system, avoid, page.protocol)).length
          return (
            <article key={page.slug} className="type-block">
              <header>
                <h3>{page.protocol} {page.type.toLowerCase()}</h3>
                <small>
                  {page.count <= 3 ? `We rank ${page.count} of these. Few qualify.` : `${page.count} ranked`}
                  {system !== 'any' || avoid.length ? ` · ${nFit} fit your filters` : ''}
                </small>
              </header>
              {fitting.length === 0 ? (
                <p className="muted small">None of the award winners here fit your filters. {nFit > 0 ? `${nFit} other ranked ${nFit === 1 ? 'pick does' : 'picks do'}.` : ''}</p>
              ) : (
                <div className="tiers">
                  {fitting.map(({ p, award }) => (
                    <ProductCell key={p.asin} p={p} award={award!} slug={page.slug} protocol={page.protocol} system={system} avoid={avoid} sysLabel={sysLabel} count={page.count} type={page.type} captured={page.data_captured} />
                  ))}
                </div>
              )}
              <a className="link" href={rankUrl(page.slug, system, linkAvoid(system, page.protocol, avoid))}>See all {page.count} ranked {page.protocol} {page.type.toLowerCase()} →</a>
            </article>
          )
        })}
      </div>
      <p className="price-note">{AMAZON_PRICE_NOTE}</p>
    </section>
  )
}
