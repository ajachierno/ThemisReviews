// Three.js scene for the ThemisReviews concept.
// WebGPURenderer (falls back to WebGL 2 on its own), TSL node materials,
// GPU compute particles, bloom post-processing, PMREM environment lighting,
// CSS2D labels, raycast picking.
import * as THREE from 'three/webgpu'
import {
  Fn, If, abs, color, deltaTime, float, fract, hash, instanceIndex, instancedArray,
  mix, normalView, pass, positionViewDirection, positionWorld, sin, smoothstep, time,
  uniform, uv, vec3, max, length, vec2,
} from 'three/tsl'
import { bloom } from 'three/addons/tsl/display/BloomNode.js'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js'

export const PROTO_COLOR = {
  'z-wave': '#22d3ee',
  zigbee: '#fb7185',
  wifi: '#a3e635',
  bluetooth: '#818cf8',
  thread: '#34d399',
  matter: '#fbbf24',
  'lutron-clear-connect': '#c084fc',
  '433-mhz-rf': '#f472b6',
}
// How each protocol really moves data: mesh radios repeat for each other,
// star radios all talk to one hub (or the router, or the phone).
export const TOPOLOGY = {
  'z-wave': 'mesh', zigbee: 'mesh', thread: 'mesh', matter: 'mesh',
  wifi: 'star', bluetooth: 'star', 'lutron-clear-connect': 'star', '433-mhz-rf': 'star',
}

// type -> where it sits in the house. Root nodes are the hub and the router.
export const DEVICES = [
  { type: 'Hubs and controllers', p: [-1.2, 0.95, 0.4], root: 'hub' },
  { type: 'Mesh Wi-Fi routers', p: [1.2, 0.95, -0.8], root: 'router' },
  { type: 'Light switches', p: [-5.85, 1.25, 1.6] },
  { type: 'Smart bulbs', p: [-3.0, 2.15, 2.0] },
  { type: 'Smart speakers', p: [-4.6, 0.75, 3.3] },
  { type: 'Blinds and shades', p: [-2.2, 1.55, 3.9] },
  { type: 'Thermostats', p: [-0.12, 1.45, 1.6] },
  { type: 'Smart locks', p: [1.4, 1.0, 3.95] },
  { type: 'Video doorbells', p: [2.5, 1.25, 4.1] },
  { type: 'Motion sensors', p: [3.25, 2.1, 3.7] },
  { type: 'Door and window sensors', p: [3.4, 1.55, -2.2] },
  { type: 'Temperature sensors', p: [1.6, 1.2, -3.85] },
  { type: 'Smoke and CO detectors', p: [1.9, 2.15, -1.8] },
  { type: 'Leak sensors', p: [-4.3, 0.12, -3.55] },
  { type: 'Smart plugs', p: [-1.6, 0.45, -3.85] },
  { type: 'Robot vacuums', p: [-2.6, 0.12, 1.2], roam: 1.1 },
  { type: 'Water shutoff valves', p: [5.5, 0.45, -3.7] },
  { type: 'Garage door openers', p: [4.75, 2.15, 0.2] },
  { type: 'Outdoor cameras', p: [5.95, 2.25, 3.95] },
  { type: 'Sprinklers and timers', p: [-4.2, 0.12, 6.0] },
  { type: 'Robot lawn mowers', p: [1.8, 0.12, 6.0], roam: 0.9 },
]

export async function createScene(canvas, labelHost, opts) {
  const { mobile, reducedMotion, onPick, onHover } = opts
  // forceWebGL: the second attempt, when WebGPU failed or never finished starting on this device
  const renderer = new THREE.WebGPURenderer({ canvas, antialias: !mobile, alpha: true, forceWebGL: !!opts.forceWebGL })
  await renderer.init()
  const dpr = Math.min(window.devicePixelRatio || 1, mobile ? 1.5 : 2)
  renderer.setPixelRatio(dpr)
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.05

  const scene = new THREE.Scene()
  // match the site's panel colour so the stage sits inside the protocol section
  scene.background = new THREE.Color(opts.bg || 0x110f26)
  scene.fog = new THREE.FogExp2(opts.bg || 0x110f26, mobile ? 0.03 : 0.025)
  const pmrem = new THREE.PMREMGenerator(renderer)
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
  scene.environmentIntensity = 0.35

  const camera = new THREE.PerspectiveCamera(mobile ? 46 : 38, 1, 0.1, 120)
  const HOME_POS = mobile ? new THREE.Vector3(13.5, 14.5, 17.5) : new THREE.Vector3(13, 10, 14)
  const HOME_TGT = new THREE.Vector3(0, 0.6, 1.2)
  camera.position.copy(HOME_POS)

  const key = new THREE.DirectionalLight(0xbcd2ff, 1.4)
  key.position.set(8, 14, 6)
  scene.add(key, new THREE.HemisphereLight(0x5577ff, 0x0b0f1c, 0.55))

  // ---------- ground: TSL grid with a radar pulse rolling out from the hub
  const pulseColor = uniform(color('#38bdf8'))
  const groundMat = new THREE.MeshBasicNodeMaterial({ transparent: true, depthWrite: false })
  groundMat.colorNode = Fn(() => {
    const p = positionWorld.xz
    const g = abs(fract(p.mul(0.5)).sub(0.5)).mul(2)
    const line = smoothstep(0.94, 1.0, max(g.x, g.y))
    const r = length(p)
    const ring = smoothstep(0.85, 1.0, sin(r.mul(1.6).sub(time.mul(reducedMotion ? 0.4 : 2.2))))
    const fade = smoothstep(16.0, 3.0, r)
    return mix(vec3(0.05, 0.09, 0.18), pulseColor, ring.mul(0.35).add(line.mul(0.25))).mul(fade)
  })()
  groundMat.opacityNode = smoothstep(17.0, 6.0, length(positionWorld.xz)).mul(0.95)
  const ground = new THREE.Mesh(new THREE.CircleGeometry(18, 96), groundMat)
  ground.rotation.x = -Math.PI / 2
  ground.position.y = -0.02
  scene.add(ground)

  // ---------- the house: glossy slabs, glass walls, glowing edges
  const house = new THREE.Group()
  scene.add(house)
  const slabMat = new THREE.MeshPhysicalNodeMaterial({ color: 0x111a2e, roughness: 0.35, metalness: 0.2, clearcoat: 1, clearcoatRoughness: 0.2 })
  const glassMat = new THREE.MeshStandardNodeMaterial({ color: 0x8fb4ff, transparent: true, opacity: 0.07, roughness: 0.1, metalness: 0.5, side: THREE.DoubleSide, depthWrite: false })
  const edgeMat = new THREE.LineBasicNodeMaterial({ color: 0x5b8cff, transparent: true, opacity: 0.55 })
  const furnMat = new THREE.MeshStandardNodeMaterial({ color: 0x1b2742, roughness: 0.6, metalness: 0.1 })
  const box = (w, h, d, x, y, z, mat, edges = false) => {
    const geo = new THREE.BoxGeometry(w, h, d)
    const m = new THREE.Mesh(geo, mat)
    m.position.set(x, y, z)
    house.add(m)
    if (edges) {
      const e = new THREE.LineSegments(new THREE.EdgesGeometry(geo), edgeMat)
      e.position.copy(m.position)
      house.add(e)
    }
    return m
  }
  box(12.2, 0.16, 8.2, 0, 0.0, 0, slabMat, true) // floor
  box(12.6, 0.06, 3.4, 0, -0.04, 5.6, new THREE.MeshStandardNodeMaterial({ color: 0x0f2a1d, roughness: 0.9 })) // lawn
  const H = 2.35
  const wall = (w, d, x, z) => box(w, H, d, x, H / 2, z, glassMat, true)
  wall(12.2, 0.06, 0, -4.07) // back
  wall(0.06, 8.2, -6.07, 0) // left
  wall(0.06, 8.2, 6.07, 0) // right
  wall(4.6, 0.06, -3.75, 4.07) // front, left part (front door gap at 1.0..2.0)
  wall(4.0, 0.06, 4.05, 4.07)
  wall(0.06, 4.0, 0, -2.05) // kitchen | bedroom
  wall(6.0, 0.06, -3.0, -0.02) // living | kitchen (half)
  wall(0.06, 8.2, 3.6, 0) // garage wall
  // furniture, kept low so the devices read first
  box(2.6, 0.45, 0.9, -3.8, 0.3, 2.6, furnMat) // sofa
  box(1.4, 0.3, 0.8, -3.6, 0.22, 1.2, furnMat) // coffee table
  box(3.8, 0.9, 0.7, -3.6, 0.5, -3.6, furnMat) // counter
  box(1.6, 0.9, 1.2, -3.2, 0.5, -1.6, furnMat) // island
  box(2.0, 0.5, 2.4, 1.8, 0.3, -2.7, furnMat) // bed
  box(1.6, 0.9, 3.6, 4.8, 0.55, -0.6, new THREE.MeshPhysicalNodeMaterial({ color: 0x16223a, metalness: 0.4, roughness: 0.45, clearcoat: 0.4 })) // car

  // ---------- device nodes: fresnel hologram cores + halo sprites
  const raycastTargets = []
  const nodes = DEVICES.map((d) => {
    const tint = uniform(color('#7c8db5'))
    const glow = uniform(0.35)
    const sel = uniform(0)
    const mat = new THREE.MeshStandardNodeMaterial({ roughness: 0.2, metalness: 0.3 })
    const fres = float(1).sub(abs(normalView.dot(positionViewDirection))).pow(2.2)
    mat.colorNode = tint.mul(0.25)
    mat.emissiveNode = tint.mul(fres.mul(2.2).add(0.25)).mul(glow).mul(sin(time.mul(3).add(d.p[0])).mul(sel).mul(0.4).add(1))
    const r = d.root ? 0.3 : 0.2
    const core = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 2), mat)
    core.position.set(...d.p)
    core.userData.type = d.type
    scene.add(core)
    const hitR = mobile ? 0.75 : 0.5
    const hit = new THREE.Mesh(new THREE.SphereGeometry(hitR, 8, 8), new THREE.MeshBasicNodeMaterial({ visible: false }))
    hit.userData.type = d.type
    core.add(hit)
    raycastTargets.push(hit)

    const haloMat = new THREE.SpriteNodeMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })
    const dist = length(uv().sub(0.5))
    haloMat.colorNode = tint
    haloMat.opacityNode = smoothstep(0.5, 0.0, dist).pow(2.5).mul(glow).mul(0.9)
    const halo = new THREE.Sprite(haloMat)
    halo.scale.setScalar(d.root ? 1.6 : 1.1)
    core.add(halo)

    const el = document.createElement('div')
    el.className = 'tag3d'
    el.textContent = d.type
    const label = new CSS2DObject(el)
    label.position.set(0, r + 0.35, 0)
    label.visible = false
    core.add(label)
    return { ...d, core, mat, tint, glow, sel, halo, label, lit: false, base: new THREE.Vector3(...d.p), phase: Math.random() * 6 }
  })
  const byType = Object.fromEntries(nodes.map((n) => [n.type, n]))

  // ---------- links + packets (instanced, CPU-driven, a few hundred max)
  const linkGroup = new THREE.Group()
  scene.add(linkGroup)
  const MAX_PACKETS = 160
  const packetMat = new THREE.MeshBasicNodeMaterial({ color: 0xffffff })
  const packetTint = uniform(color('#ffffff'))
  packetMat.colorNode = packetTint.mul(3.0)
  const packets = new THREE.InstancedMesh(new THREE.SphereGeometry(0.055, 10, 10), packetMat, MAX_PACKETS)
  packets.count = 0
  packets.frustumCulled = false
  scene.add(packets)
  let links = []
  let packetList = []

  function rebuildLinks(proto, litNodes) {
    linkGroup.clear()
    links = []
    packetList = []
    if (!proto || litNodes.length < 2) { packets.count = 0; return }
    const col = new THREE.Color(PROTO_COLOR[proto])
    packetTint.value.copy(col)
    const rootType = proto === 'wifi' ? 'Mesh Wi-Fi routers' : 'Hubs and controllers'
    let root = byType[rootType]
    if (!litNodes.includes(root)) litNodes = [root, ...litNodes]
    const pairs = new Set()
    const add = (a, b) => {
      if (a === b) return
      const k = [a.type, b.type].sort().join('|')
      if (pairs.has(k)) return
      pairs.add(k)
      links.push([a, b])
    }
    const others = litNodes.filter((n) => n !== root)
    if (TOPOLOGY[proto] === 'star') {
      others.forEach((n) => add(root, n))
    } else {
      // mesh: each node to its two nearest neighbours, and the graph stays connected to the root
      others.forEach((n) => {
        const near = litNodes.filter((m) => m !== n).sort((a, b) => a.base.distanceTo(n.base) - b.base.distanceTo(n.base))
        near.slice(0, 2).forEach((m) => add(n, m))
      })
      const reached = new Set([root])
      let grew = true
      while (grew) {
        grew = false
        links.forEach(([a, b]) => {
          if (reached.has(a) && !reached.has(b)) { reached.add(b); grew = true }
          if (reached.has(b) && !reached.has(a)) { reached.add(a); grew = true }
        })
      }
      others.filter((n) => !reached.has(n)).forEach((n) => {
        const near = [...reached].sort((a, b) => a.base.distanceTo(n.base) - b.base.distanceTo(n.base))[0]
        add(n, near)
        reached.add(n)
      })
    }
    const lineMat = new THREE.LineBasicNodeMaterial({ color: col, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false })
    links.forEach(([a, b], i) => {
      // arc each link a little so overlapping links stay readable
      const mid = a.base.clone().add(b.base).multiplyScalar(0.5)
      mid.y += 0.6 + a.base.distanceTo(b.base) * 0.12
      const curve = new THREE.QuadraticBezierCurve3(a.base, mid, b.base)
      const geo = new THREE.BufferGeometry().setFromPoints(curve.getPoints(32))
      linkGroup.add(new THREE.Line(geo, lineMat))
      const per = links.length > 40 ? 1 : 2
      for (let k = 0; k < per && packetList.length < MAX_PACKETS; k++) {
        packetList.push({ curve, t: (k / per + i * 0.137) % 1, speed: 0.25 + ((i * 7) % 5) * 0.05, dir: (i + k) % 2 ? 1 : -1 })
      }
    })
    packets.count = packetList.length
  }

  // ---------- GPU compute particles: "signal dust" drifting up through the house
  const N = mobile ? 1600 : 5000
  const pos = instancedArray(N, 'vec3')
  const seed = instancedArray(N, 'float')
  const init = Fn(() => {
    const i = instanceIndex
    const p = pos.element(i)
    const a = hash(i).mul(Math.PI * 2)
    const rad = hash(i.add(7)).sqrt().mul(14)
    p.assign(vec3(a.cos().mul(rad), hash(i.add(3)).mul(7), a.sin().mul(rad)))
    seed.element(i).assign(hash(i.add(11)))
  })().compute(N)
  const speedU = uniform(reducedMotion ? 0.05 : 0.32)
  const update = Fn(() => {
    const i = instanceIndex
    const p = pos.element(i)
    const s = seed.element(i)
    p.y.addAssign(deltaTime.mul(speedU).mul(s.add(0.4)))
    p.x.addAssign(sin(time.mul(0.4).add(p.y.mul(1.3)).add(s.mul(9))).mul(deltaTime).mul(speedU).mul(0.6))
    p.z.addAssign(sin(time.mul(0.33).add(p.x.mul(0.7))).mul(deltaTime).mul(speedU).mul(0.6))
    If(p.y.greaterThan(7.5), () => { p.y.assign(0) })
  })().compute(N)
  const dustTint = uniform(color('#6aa8ff'))
  const dustMat = new THREE.SpriteNodeMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })
  dustMat.positionNode = pos.toAttribute()
  dustMat.scaleNode = seed.toAttribute().mul(0.035).add(0.015)
  dustMat.colorNode = mix(dustTint, color('#ffffff'), seed.toAttribute().mul(0.4))
  dustMat.opacityNode = smoothstep(0.5, 0.0, length(uv().sub(vec2(0.5)))).mul(smoothstep(7.5, 4.5, pos.toAttribute().y)).mul(0.5)
  const dust = new THREE.Sprite(dustMat)
  dust.count = N
  dust.frustumCulled = false
  scene.add(dust)
  await renderer.computeAsync(init)

  // ---------- post: scene pass + bloom
  const pipeline = new THREE.RenderPipeline(renderer)
  const scenePass = pass(scene, camera)
  const sceneColor = scenePass.getTextureNode('output')
  const bloomPass = bloom(sceneColor, mobile ? 0.7 : 0.9, 0.45, 0.18)
  pipeline.outputNode = sceneColor.add(bloomPass)

  // ---------- labels
  const labels = new CSS2DRenderer({ element: labelHost })

  // ---------- controls: desktop orbit, touch never steals the page scroll
  let controls = null
  if (!mobile) {
    controls = new OrbitControls(camera, canvas)
    controls.enableZoom = false
    controls.enablePan = false
    controls.enableDamping = true
    controls.minPolarAngle = 0.55
    controls.maxPolarAngle = 1.15
    controls.autoRotate = !reducedMotion
    controls.autoRotateSpeed = 0.35
    controls.target.copy(HOME_TGT)
  }
  const camGoal = { pos: HOME_POS.clone(), tgt: HOME_TGT.clone(), active: true }
  const curTgt = HOME_TGT.clone()

  // ---------- picking
  const ray = new THREE.Raycaster()
  const ndc = new THREE.Vector2()
  let hovered = null
  let down = null
  const pickAt = (x, y) => {
    const r = canvas.getBoundingClientRect()
    ndc.set(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1)
    ray.setFromCamera(ndc, camera)
    const hit = ray.intersectObjects(raycastTargets, false)[0]
    return hit ? hit.object.userData.type : null
  }
  canvas.addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'mouse') return
    const t = pickAt(e.clientX, e.clientY)
    if (t !== hovered) {
      if (hovered && byType[hovered] && byType[hovered] !== selected) byType[hovered].label.visible = false
      hovered = t
      if (t) byType[t].label.visible = true
      canvas.style.cursor = t ? 'pointer' : 'grab'
      onHover && onHover(t)
    }
  })
  canvas.addEventListener('pointerdown', (e) => { down = { x: e.clientX, y: e.clientY } })
  canvas.addEventListener('pointerup', (e) => {
    if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 8) return
    const t = pickAt(e.clientX, e.clientY)
    if (t) onPick(t)
  })

  // ---------- state
  let proto = null
  let selected = null
  const DIM = new THREE.Color('#3a4766')

  function setProtocol(p, litTypes) {
    proto = p
    const col = new THREE.Color(p ? PROTO_COLOR[p] : '#7aa2ff')
    pulseColor.value.copy(col)
    dustTint.value.copy(col).lerp(new THREE.Color('#6aa8ff'), 0.4)
    const lit = []
    nodes.forEach((n) => {
      n.lit = !p || litTypes.has(n.type)
      n.goalTint = n.lit ? (p ? col.clone() : new THREE.Color('#9db7ff')) : DIM.clone()
      n.goalGlow = n.lit ? (p ? 1.0 : 0.55) : 0.12
      if (p && n.lit) lit.push(n)
    })
    rebuildLinks(p, lit)
  }

  function setType(t) {
    if (selected) { selected.sel.value = 0; selected.label.visible = false }
    selected = t ? byType[t] || null : null
    if (selected) {
      selected.sel.value = 1
      selected.label.visible = true
      const dir = HOME_POS.clone().sub(HOME_TGT).normalize()
      camGoal.tgt.copy(selected.base).lerp(HOME_TGT, 0.5)
      camGoal.pos.copy(camGoal.tgt).add(dir.multiplyScalar(mobile ? 17 : 19))
    } else {
      camGoal.tgt.copy(HOME_TGT)
      camGoal.pos.copy(HOME_POS)
    }
    camGoal.active = true
  }

  // ---------- size + loop
  function resize() {
    const w = canvas.clientWidth
    const h = canvas.clientHeight
    if (!w || !h) return
    renderer.setSize(w, h, false)
    labels.setSize(w, h)
    camera.aspect = w / h
    const shift = opts.shiftX ? opts.shiftX() : 0
    if (shift) camera.setViewOffset(w, h, w * shift, 0, w, h)
    else camera.clearViewOffset()
    camera.updateProjectionMatrix()
  }
  new ResizeObserver(resize).observe(canvas)
  resize()

  let running = true
  new IntersectionObserver(([e]) => { running = e.isIntersecting }).observe(canvas)
  const m4 = new THREE.Matrix4()
  const v = new THREE.Vector3()
  const clock = new THREE.Timer()
  let userDragging = false
  controls && controls.addEventListener('start', () => { userDragging = true; camGoal.active = false })
  controls && controls.addEventListener('end', () => { userDragging = false })

  renderer.setAnimationLoop(() => {
    if (!running) return
    clock.update()
    const dt = Math.min(clock.getDelta(), 0.05)
    const t = clock.getElapsed()
    const k = 1 - Math.pow(0.0015, dt)
    nodes.forEach((n) => {
      if (n.goalTint) n.tint.value.lerp(n.goalTint, k)
      if (n.goalGlow !== undefined) n.glow.value += (n.goalGlow - n.glow.value) * k
      if (n.roam && !reducedMotion) {
        n.core.position.set(n.base.x + Math.cos(t * 0.35 + n.phase) * n.roam, n.base.y, n.base.z + Math.sin(t * 0.35 + n.phase) * n.roam * 0.6)
      } else if (!reducedMotion) {
        n.core.position.y = n.base.y + Math.sin(t * 1.4 + n.phase) * 0.04
      }
      n.core.rotation.y += dt * 0.4
    })
    for (let i = 0; i < packetList.length; i++) {
      const pk = packetList[i]
      if (!reducedMotion) pk.t = (pk.t + dt * pk.speed * pk.dir + 1) % 1
      pk.curve.getPoint(pk.t, v)
      packets.setMatrixAt(i, m4.makeTranslation(v.x, v.y, v.z))
    }
    packets.instanceMatrix.needsUpdate = true

    if (camGoal.active && !userDragging) {
      camera.position.lerp(camGoal.pos, k * 0.9)
      curTgt.lerp(camGoal.tgt, k * 0.9)
      if (camera.position.distanceTo(camGoal.pos) < 0.02) camGoal.active = false
    }
    if (controls) {
      if (camGoal.active) controls.target.copy(curTgt)
      controls.autoRotate = !reducedMotion && !selected
      controls.update()
    } else {
      if (!selected && !reducedMotion) {
        const a = t * 0.06
        const r = Math.hypot(HOME_POS.x, HOME_POS.z)
        camGoal.pos.set(Math.sin(a + 0.75) * r, HOME_POS.y, Math.cos(a + 0.75) * r)
        camGoal.active = true
      }
      camera.lookAt(curTgt)
    }
    renderer.compute(update)
    pipeline.render()
    labels.render(scene, camera)
  })

  return {
    setProtocol,
    setType,
    backend: renderer.backend.isWebGPUBackend ? 'WebGPU' : 'WebGL 2',
    dispose() {
      renderer.setAnimationLoop(null)
      renderer.dispose()
    },
  }
}
