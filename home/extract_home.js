// Reads the text sections (systems, protocols, glance table, footer links) from the classic home page
// build.py writes to docs/index-classic.html. Used by react_home.py; returns the shape src/home.ts expects.
() => {
  const txt = el => (el ? el.innerText.replace(/\s+/g, ' ').trim() : null)
  const out = {}
  // seasonal banner (first element above gift guides with a star)
  const banner = [...document.querySelectorAll('body *')].find(e => /★/.test(e.textContent) && e.children.length < 3 && e.innerText && e.innerText.length < 160)
  out.banner = txt(banner)
  const gg = document.getElementById('gift-guides')
  out.gift_intro = txt(gg && gg.querySelector('p'))
  out.gift_links = gg ? [...gg.querySelectorAll('a')].map(a => ({ text: txt(a), href: a.getAttribute('href') })) : []
  const bo = [...document.querySelectorAll('h2')].find(h => /Best of 2026/.test(h.textContent))
  const boSec = bo && bo.closest('section,div')
  out.best_of = boSec ? { text: txt(boSec), links: [...boSec.querySelectorAll('a')].map(a => ({ text: txt(a), href: a.getAttribute('href') })) } : null
  // quick nav options
  const opt = id => { const s = document.getElementById(id); return s ? [...s.options].map(o => ({ v: o.value, t: o.text })) : [] }
  out.qn_protocol = opt('qn-protocol'); out.qn_type = opt('qn-type'); out.qn_review = opt('qn-review')
  out.picker = { fam: opt('pk-fam'), sys: opt('pk-sys'), head: txt(document.getElementById('pk-h')) }
  out.picker_checks = [...document.querySelectorAll('#picker input[type=checkbox]')].map(i => ({ name: i.name || i.value, label: txt(i.closest('label')) }))
  // intro
  const h1 = document.querySelector('h1'); out.h1 = txt(h1)
  out.intro = txt(h1 && h1.nextElementSibling)
  // systems table
  const sys = document.getElementById('systems')
  out.systems_intro = sys ? [...sys.querySelectorAll('p')].map(txt).slice(0, 3) : []
  out.systems = sys ? [...sys.querySelectorAll('tbody tr')].map(tr => {
    const tds = [...tr.querySelectorAll('td,th')]
    const a = tr.querySelector('a')
    const lists = [...tr.querySelectorAll('ul')].map(u => [...u.querySelectorAll('li')].map(txt))
    return { name: txt(a) || txt(tds[0]), href: a && a.getAttribute('href'), first: txt(tds[0]), lists, cells: tds.map(txt), buy: [...(tds[4]||document.createElement('i')).querySelectorAll('a')].map(x => ({ text: txt(x), href: x.getAttribute('href') })) }
  }) : []
  out.systems_head = sys ? [...sys.querySelectorAll('thead th')].map(txt) : []
  // at a glance
  const cmp = document.getElementById('compare')
  out.glance_head = cmp ? [...cmp.querySelectorAll('thead th')].map(txt) : []
  out.glance = cmp ? [...cmp.querySelectorAll('tbody tr')].map(tr => [...tr.querySelectorAll('td,th')].map(txt)) : []
  out.glance_note = cmp ? [...cmp.querySelectorAll('p')].map(txt) : []
  // protocols
  out.protocols = ['z-wave','zigbee','wifi','bluetooth','thread','matter','lutron-clear-connect','433-mhz-rf'].map(id => {
    const el = document.getElementById(id); if (!el) return null
    const lists = [...el.querySelectorAll('ul')]
    const h3s = [...el.querySelectorAll('h3')]
    const take = [...el.querySelectorAll('*')].find(e => /^Our take:/.test(e.innerText || '') && e.children.length <= 2)
    const det = el.querySelector('details')
    return {
      id, name: txt(el.querySelector('h2')),
      badge: txt(el.querySelector('h2 + *, .freq, .badge')),
      summary: txt([...el.querySelectorAll('p')].find(p => !/^Our take/.test(p.innerText))),
      take: txt(take),
      pros: h3s[0] ? [...h3s[0].nextElementSibling.querySelectorAll('li')].map(txt) : [],
      cons: h3s[1] ? [...h3s[1].nextElementSibling.querySelectorAll('li')].map(txt) : [],
      reviews: det ? [...det.querySelectorAll('a')].map(a => ({ text: a.textContent.replace(/\s+/g,' ').trim(), href: a.getAttribute('href') })) : [],
    }
  })
  // request form
  const dlg = document.getElementById('req-dlg')
  out.request = { open_text: txt(document.getElementById('req-open')), dialog: txt(dlg), fields: dlg ? [...dlg.querySelectorAll('input,textarea,select')].map(i => ({ id: i.id, type: i.type, placeholder: i.placeholder, required: i.required })) : [], action: document.getElementById('req-form') && document.getElementById('req-form').getAttribute('action') }
  const missing = [...document.querySelectorAll('h2')].filter(h => /Missing a protocol/.test(h.textContent)).map(h => txt(h.parentElement))
  out.missing = missing
  out.footer = txt(document.querySelector('footer'))
  out.footer_links = [...document.querySelectorAll('footer a')].map(a => ({ text: txt(a), href: a.getAttribute('href') }))
  out.chips = [...document.querySelectorAll('nav a, .chips a, .jump a')].map(a => txt(a)).slice(0, 30)
  out.search_placeholder = (document.querySelector('input[type=search]') || {}).placeholder
  return out
}
