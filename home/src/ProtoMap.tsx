import { useEffect, useMemo, useRef, useState } from 'react'
import { PROTOCOL_ORDER, SHORT, pagesByProtocol, rankUrl } from './data'
import type { SceneApi } from './protomap/scene'
// Stills of the map (Z-Wave view) shown until the 3D scene is ready. They live in public/home-assets/
// (copied as-is to docs/home-assets/), so the prerendered HTML and the app use the same URL.
// Regenerate with protomap/make_posters.py against a local build of docs/, then bump ?v=.
const posterWide = 'home-assets/protomap-poster-wide.webp?v=1'
const posterTall = 'home-assets/protomap-poster-tall.webp?v=1'

// Kept here (not imported from scene.js) so the chips render before the 3D bundle loads.
const COLOR: Record<string, string> = {
  'z-wave': '#22d3ee', zigbee: '#fb7185', wifi: '#a3e635', bluetooth: '#818cf8',
  thread: '#34d399', matter: '#fbbf24', 'lutron-clear-connect': '#c084fc', '433-mhz-rf': '#f472b6',
}
const slug = (name: string) => name.toLowerCase().replace(/^wi-fi$/, 'wifi').replace(/[^a-z0-9]+/g, '-')

// Device types the 3D house has a spot for (scene.js DEVICES).
const HOUSE_TYPES = new Set([
  'Hubs and controllers', 'Mesh Wi-Fi routers', 'Light switches', 'Smart bulbs', 'Smart speakers', 'Blinds and shades',
  'Thermostats', 'Smart locks', 'Video doorbells', 'Motion sensors', 'Door and window sensors', 'Temperature sensors',
  'Smoke and CO detectors', 'Leak sensors', 'Smart plugs', 'Robot vacuums', 'Water shutoff valves', 'Garage door openers',
  'Outdoor cameras', 'Sprinklers and timers', 'Robot lawn mowers',
])

const HOW: Record<string, { shape: 'Mesh' | 'Star'; line: string }> = {
  'Z-Wave': { shape: 'Mesh', line: 'Plugged-in devices repeat the signal for each other, so range grows as you add them. Needs a Z-Wave hub.' },
  Zigbee: { shape: 'Mesh', line: 'Plugged-in devices repeat the signal for each other. Needs a Zigbee hub or a speaker with one built in.' },
  Thread: { shape: 'Mesh', line: 'Plugged-in devices repeat the signal, and a border router (often a speaker or hub) links the mesh to your network.' },
  Matter: { shape: 'Mesh', line: 'Matter rides on Thread or Wi-Fi. Drawn here as the Thread mesh, with the hub as the border router.' },
  'Wi-Fi': { shape: 'Star', line: 'Every device talks straight to your router. No hub, but each one takes a spot on your Wi-Fi.' },
  Bluetooth: { shape: 'Star', line: 'Most devices pair one to one with a phone or a hub in the same room. Short range.' },
  'Lutron Clear Connect': { shape: 'Star', line: 'Devices talk to the Lutron bridge directly; they don\'t relay for each other.' },
  '433 MHz RF': { shape: 'Star', line: 'Simple radio signals to a hub or bridge. Long range, but most sensors only send and never confirm.' },
}

export function ProtoMap({ active, setActive, system }: { active: string; setActive: (p: string) => void; system: string }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const labels = useRef<HTMLDivElement>(null)
  const api = useRef<SceneApi | null>(null)
  const [state, setState] = useState<'idle' | 'loading' | 'ready' | 'none'>('idle')
  const [picked, setPicked] = useState<string | null>(null)
  const pages = pagesByProtocol.get(active) ?? []
  const lit = useMemo(() => new Set(pages.map((p) => p.type)), [pages])
  const inHouse = useMemo(() => [...lit].filter((t) => HOUSE_TYPES.has(t)).length, [lit])

  // Attempt 0 lets three.js pick WebGPU; attempt 1 forces WebGL 2 on a fresh canvas (a canvas can't
  // switch context types). Each attempt has a time limit, so a GPU that never answers can't leave
  // the map on "Loading" forever.
  const [attempt, setAttempt] = useState(0)

  // Load three.js only when the section gets close to the screen.
  useEffect(() => {
    const el = canvas.current
    if (!el) return
    let gone = false
    const log = (msg: string) => console.info(`[protomap] ${msg} (${Math.round(performance.now())} ms)`)
    const start = async () => {
      setState('loading')
      const forceWebGL = attempt > 0
      log(`start, ${forceWebGL ? 'WebGL 2' : 'WebGPU if available'}`)
      // The download gets as long as it needs (slow phone connections); only the GPU start is timed.
      let createScene: typeof import('./protomap/scene.js').createScene
      try {
        ({ createScene } = await import('./protomap/scene.js'))
      } catch (err) {
        if (!gone) { log(`three.js failed to load: ${(err as Error)?.message ?? err}`); setState('none') }
        return
      }
      if (gone) return
      log('three.js loaded')
      let timer = 0
      const late = new Promise<never>((_, no) => { timer = window.setTimeout(() => no(new Error('timed out')), 7000) })
      const made = createScene(el, labels.current!, {
        mobile: matchMedia('(max-width: 760px)').matches,
        reducedMotion: matchMedia('(prefers-reduced-motion: reduce)').matches,
        bg: 0x110f26,
        forceWebGL,
        onPick: (t) => setPicked(t),
      })
      // If this attempt is abandoned (timed out, or the section unmounted) and the scene turns up
      // later, shut it down so two renderers never run at once.
      let stale = false
      made.then((s) => { if (gone || stale) { log('late scene disposed'); s.dispose() } }, () => {})
      try {
        const s = await Promise.race([made, late])
        if (gone) return
        api.current = s
        log(`ready on ${s.backend}`)
        setState('ready')
      } catch (err) {
        if (gone) return
        stale = true
        log(`failed: ${(err as Error)?.message ?? err}`)
        if (attempt === 0) setAttempt(1)
        else setState('none') // no working WebGPU or WebGL 2: the chips and cards below still work
      } finally {
        clearTimeout(timer)
      }
    }
    if (attempt > 0) { start(); return () => { gone = true } }
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return
      io.disconnect()
      start()
    }, { rootMargin: '600px' })
    io.observe(el)
    return () => { gone = true; io.disconnect() }
  }, [attempt])

  useEffect(() => {
    api.current?.setProtocol(slug(active), lit)
    setPicked(null)
  }, [active, lit, state])
  useEffect(() => { api.current?.setType(picked) }, [picked])

  const how = HOW[active]
  const pickedPage = picked ? pages.find((p) => p.type === picked) : undefined
  const col = COLOR[slug(active)]

  return (
    <div className="pmap" style={{ ['--pc' as string]: col }}>
      <div className="pmap-chips" role="radiogroup" aria-label="Protocol shown on the map">
        {PROTOCOL_ORDER.map((p) => (
          <button key={p} role="radio" aria-checked={p === active} className={p === active ? 'chip on' : 'chip'} onClick={() => setActive(p)}>
            <span className="dot" style={{ background: COLOR[slug(p)] }} />{SHORT[p] ?? p}
          </button>
        ))}
      </div>
      <div className={`pmap-stage ${state}`}>
        <picture className="pmap-poster" aria-hidden="true">
          <source media="(max-width: 760px)" srcSet={posterTall} />
          <img src={posterWide} alt="" decoding="async" />
        </picture>
        <canvas key={attempt} ref={canvas} aria-hidden="true" />
        <div ref={labels} className="pmap-labels" aria-hidden="true" />
        <div className="pmap-info">
          <div className="pmap-info-h"><b>{active}</b><span>{how.shape} network</span></div>
          <p>{how.line}</p>
          <p className="muted small">Lit: {inHouse} device types in this house that we rank on {active}. {pages.length} rankings in all.</p>
        </div>
        {picked && (
          <div className="pmap-pick" role="status">
            <b>{picked}</b>
            {pickedPage
              ? <a className="link" href={rankUrl(pickedPage.slug, system)}>See the {pickedPage.count} ranked on {SHORT[active] ?? active} &rarr;</a>
              : <span className="muted small">Not ranked on {active} yet</span>}
            <button type="button" className="icon-btn" aria-label="Close" onClick={() => setPicked(null)}>✕</button>
          </div>
        )}
        {(state === 'idle' || state === 'loading') && <p className="pmap-hint pmap-loading"><span className="pulse" />Loading the 3D map…</p>}
        {state === 'ready' && !picked && <p className="pmap-hint"><span className="mouse">Click a glowing device · drag to turn</span><span className="touch">Tap a glowing device</span></p>}
        {state === 'none' && <p className="pmap-hint">This browser can't draw the 3D map. The comparison below has everything.</p>}
      </div>
    </div>
  )
}
