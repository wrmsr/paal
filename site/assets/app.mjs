// @ts-check


import {
  mountArchDiagram,
  mountOpExplorer,
  mountPassStepper,
} from './arch.mjs'

import {
  mountBenchExplorer,
  mountLocChart,
} from './charts.mjs'

import {
  ARCH_FLOWS,
  ARCH_NODES,
  BENCH_SUITES,
  HIR_OP_GROUPS,
  HIR_PASSES,
  LAB_EXAMPLES,
  LOC_SUBSYSTEMS,
  QUICKSTART_SNIPPETS,
  TIMELINE_ITEMS,
} from './data.mjs'

import {
  mountCompilationLab,
  mountHeroShowcase,
} from './lab.mjs'


////


/**
 * @param {string} s
 * @returns {string}
 */
function esc(s) {
  return s
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}


/**
 * Escape HTML and turn inline backtick spans into `<code>` elements.
 * @param {string} s
 * @returns {string}
 */
function fmtInline(s) {
  return esc(s).replace(/`([^`]+)`/g, '<code>$1</code>')
}


function initTheme() {
  const saved = (() => {
    try {
      return localStorage.getItem('paal-site-theme')
    } catch {
      return null
    }
  })()

  if (saved === 'light' || saved === 'dark') {
    document.documentElement.setAttribute('data-theme', saved)
  }

  const updateLabels = () => {
    const cur = document.documentElement.getAttribute('data-theme') || 'dark'
    document.querySelectorAll('[data-theme-toggle]').forEach((btn) => {
      btn.textContent = cur === 'light' ? 'Dark' : 'Light'
    })
  }

  document.querySelectorAll('[data-theme-toggle]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const cur = document.documentElement.getAttribute('data-theme') || 'dark'
      const next = cur === 'light' ? 'dark' : 'light'
      document.documentElement.setAttribute('data-theme', next)
      try {
        localStorage.setItem('paal-site-theme', next)
      } catch {
        // Ignore storage errors in private browsing.
      }
      updateLabels()
    })
  })

  updateLabels()
}


function initQuickstart() {
  const box = /** @type {HTMLElement | null} */ (document.querySelector('#quickstart-box'))
  if (!box) {
    return
  }

  const tabsEl = /** @type {HTMLElement | null} */ (box.querySelector('#qs-tabs'))
  const codeEl = /** @type {HTMLElement | null} */ (box.querySelector('#qs-code'))
  const copyBtn = /** @type {HTMLButtonElement | null} */ (box.querySelector('#qs-copy'))

  if (!tabsEl || !codeEl || !copyBtn) {
    return
  }

  let activeId = QUICKSTART_SNIPPETS[0]?.id ?? 'cli'

  const render = () => {
    const item = QUICKSTART_SNIPPETS.find((s) => s.id === activeId) ?? QUICKSTART_SNIPPETS[0]
    if (!item) {
      return
    }
    tabsEl.innerHTML = QUICKSTART_SNIPPETS
      .map((s) => `<button class="qs-tab${s.id === item.id ? ' active' : ''}" type="button" data-qs="${esc(s.id)}">${esc(s.label)}</button>`)
      .join('')
    tabsEl.querySelectorAll('button').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = btn.getAttribute('data-qs')
        if (id) {
          activeId = id
          render()
        }
      })
    })
    codeEl.textContent = item.code
  }

  copyBtn.addEventListener('click', async () => {
    const text = codeEl.textContent ?? ''
    try {
      await navigator.clipboard.writeText(text)
      copyBtn.textContent = 'Copied'
      window.setTimeout(() => {
        copyBtn.textContent = 'Copy'
      }, 1400)
    } catch {
      copyBtn.textContent = 'Select & Copy'
      window.setTimeout(() => {
        copyBtn.textContent = 'Copy'
      }, 1400)
    }
  })

  render()
}


function initScrollSpy() {
  const links = Array.from(document.querySelectorAll('.rail-link'))
  if (links.length === 0) {
    return
  }

  /** @type {Array<{link: Element, target: HTMLElement}>} */
  const pairs = []
  for (const link of links) {
    const href = link.getAttribute('href')
    if (!href || !href.startsWith('#')) {
      continue
    }
    const target = document.getElementById(href.slice(1))
    if (target) {
      pairs.push({link, target})
    }
  }

  if (pairs.length === 0) {
    return
  }

  const onScroll = () => {
    const y = window.scrollY + 120
    let active = pairs[0]
    for (const pair of pairs) {
      if (pair.target.offsetTop <= y) {
        active = pair
      }
    }
    for (const pair of pairs) {
      pair.link.classList.toggle('active', pair === active)
    }
  }

  window.addEventListener('scroll', onScroll, {passive: true})
  onScroll()
}


function initTimeline() {
  const host = /** @type {HTMLElement | null} */ (document.querySelector('#timeline-list'))
  const filters = /** @type {HTMLElement | null} */ (document.querySelector('#timeline-filters'))
  if (!host || !filters) {
    return
  }

  let activeCat = 'all'

  const render = () => {
    filters.querySelectorAll('button').forEach((btn) => {
      const cat = btn.getAttribute('data-cat')
      btn.className = cat === activeCat ? 'seg-btn active-amber' : 'seg-btn'
    })

    const shown = activeCat === 'all'
      ? TIMELINE_ITEMS
      : TIMELINE_ITEMS.filter((item) => item.category === activeCat)

    host.innerHTML = shown
      .map((item) => {
        const metricHtml = item.metric
          ? `<span class="tag tag-emerald">${esc(item.metric)}</span>`
          : ''
        return (
          `<article class="tl-item">` +
          `<div class="tl-head">` +
          `<span class="tl-doc">${esc(item.docs)} &middot; ${esc(item.phase)}</span>` +
          `<div style="display:flex;gap:6px;flex-wrap:wrap">` +
          `<span class="tag">${esc(item.category)}</span>${metricHtml}</div>` +
          `</div>` +
          `<h3 style="margin-bottom:8px;font-size:16.5px">${fmtInline(item.title)}</h3>` +
          `<p style="margin:0;font-size:14.5px">${fmtInline(item.body)}</p>` +
          `</article>`
        )
      })
      .join('')
  }

  filters.querySelectorAll('button').forEach((btn) => {
    btn.addEventListener('click', () => {
      const cat = btn.getAttribute('data-cat')
      if (cat) {
        activeCat = cat
        render()
      }
    })
  })

  render()
}


function bootstrap() {
  initTheme()
  initQuickstart()
  initScrollSpy()
  initTimeline()

  const kpiRealEl = /** @type {HTMLElement | null} */ (document.querySelector('#kpi-real-speedup'))
  const realSuite = BENCH_SUITES.find((s) => s.id === 'real')
  if (kpiRealEl && realSuite) {
    kpiRealEl.textContent = `${realSuite.geomean_speedup.toFixed(2)}\u00d7`
  }

  const heroShowcase = /** @type {HTMLElement | null} */ (document.querySelector('#hero-showcase'))
  if (heroShowcase && LAB_EXAMPLES.length > 0) {
    mountHeroShowcase(heroShowcase, LAB_EXAMPLES[0])
  }

  const benchRoot = /** @type {HTMLElement | null} */ (document.querySelector('#bench-explorer'))
  if (benchRoot) {
    mountBenchExplorer(benchRoot, BENCH_SUITES)
  }

  const archRoot = /** @type {HTMLElement | null} */ (document.querySelector('#arch-explorer'))
  if (archRoot) {
    mountArchDiagram(archRoot, ARCH_NODES, ARCH_FLOWS)
  }

  const passRoot = /** @type {HTMLElement | null} */ (document.querySelector('#pass-stepper'))
  if (passRoot) {
    mountPassStepper(passRoot, HIR_PASSES)
  }

  const opRoot = /** @type {HTMLElement | null} */ (document.querySelector('#op-explorer'))
  if (opRoot) {
    mountOpExplorer(opRoot, HIR_OP_GROUPS)
  }

  const labRoot = /** @type {HTMLElement | null} */ (document.querySelector('#compilation-lab'))
  if (labRoot) {
    mountCompilationLab(labRoot, LAB_EXAMPLES)
  }

  const locRoot = /** @type {HTMLElement | null} */ (document.querySelector('#loc-chart'))
  if (locRoot) {
    mountLocChart(locRoot, LOC_SUBSYSTEMS)
  }
}


if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', bootstrap)
} else {
  bootstrap()
}
