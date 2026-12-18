import { useEffect, useMemo, useRef, useState } from 'react'
import { PROTOCOL_ORDER, SHORT, pagesByProtocol, rankUrl } from './data'
import type { SceneApi } from './protomap/scene'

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

  // Load three.js only when the section gets close to the screen.
  useEffect(() => {
    const el = canvas.current
    if (!el) return
    let gone = false
    const io = new IntersectionObserver(async ([e]) => {
      if (!e.isIntersecting) return
      io.disconnect()
      setState('loading')
      try {
        const { createScene } = await import('./protomap/scene.js')
        const mobile = matchMedia('(max-width: 760px)').matches
        const s = await createScene(el, labels.current!, {
          mobile,
          reducedMotion: matchMedia('(prefers-reduced-motion: reduce)').matches,
          bg: 0x110f26,
          onPick: (t) => setPicked(t),
        })
        if (gone) return
        api.current = s
        setState('ready')
      } catch {
        setState('none') // no WebGPU or WebGL 2: the chips and cards below still work
      }
    }, { rootMargin: '400px' })
    io.observe(el)
    return () => { gone = true; io.disconnect() }
  }, [])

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
        <canvas ref={canvas} aria-hidden="true" />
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
        {state === 'loading' && <p className="pmap-hint">Loading the map…</p>}
        {state === 'ready' && !picked && <p className="pmap-hint"><span className="mouse">Click a glowing device · drag to turn</span><span className="touch">Tap a glowing device</span></p>}
        {state === 'none' && <p className="pmap-hint">This browser can't draw the 3D map. The comparison below has everything.</p>}
      </div>
    </div>
  )
}
