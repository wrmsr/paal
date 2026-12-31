// @ts-check


////


/**
 * @typedef {{
 *   name: string,
 *   ceval_ms: number,
 *   jit_ms: number,
 *   ratio: number,
 *   speedup: number,
 *   desc: string,
 *   extra?: string,
 * }} BenchEntry
 */

/**
 * @typedef {{
 *   id: string,
 *   label: string,
 *   badge: string,
 *   methodology: string,
 *   geomean_speedup: number,
 *   geomean_ratio: number,
 *   summary_pills: Array<{label: string, value: string}>,
 *   unit: string,
 *   ceval_label: string,
 *   jit_label: string,
 *   entries: BenchEntry[],
 * }} BenchSuite
 */

/**
 * @typedef {{
 *   name: string,
 *   hand_loc: number,
 *   gen_loc: number,
 *   files: number,
 *   role: string,
 * }} LocEntry
 */


/**
 * @param {string} s
 * @returns {string}
 */
function escapeHtml(s) {
  return s
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}


/**
 * @param {number} val
 * @param {string} unit
 * @returns {string}
 */
function fmtTime(val, unit) {
  if (unit === 'us') {
    if (val >= 1000) {
      return `${(val / 1000).toFixed(2)} ms`
    }
    return `${val.toFixed(1)} us`
  }
  if (val >= 100) {
    return `${val.toFixed(1)} ${unit}`
  }
  if (val >= 10) {
    return `${val.toFixed(2)} ${unit}`
  }
  return `${val.toFixed(2)} ${unit}`
}


/**
 * @param {number} speedup
 * @returns {string}
 */
function barColorForSpeedup(speedup) {
  if (speedup >= 3.0) {
    return 'var(--emerald)'
  }
  if (speedup >= 1.6) {
    return 'var(--amber)'
  }
  if (speedup >= 1.05) {
    return 'var(--sky)'
  }
  return 'var(--muted)'
}


/**
 * Render an interactive SVG horizontal bar chart of speedups for a suite.
 * @param {HTMLElement} container
 * @param {BenchSuite} suite
 * @param {'speedup' | 'name'} sortMode
 * @param {(entry: BenchEntry) => void} onSelect
 */
function renderBenchSvg(container, suite, sortMode, onSelect) {
  const rows = [...suite.entries]
  if (sortMode === 'speedup') {
    rows.sort((a, b) => b.speedup - a.speedup)
  } else {
    rows.sort((a, b) => a.name.localeCompare(b.name))
  }

  const maxSpeedup = Math.max(2.0, ...rows.map((r) => r.speedup))
  // Use a clean log-compressed scale when a suite spans >12x so smaller bars stay readable.
  const useLog = maxSpeedup > 14.0
  const labelW = 166
  const rightW = 178
  const chartW = 540
  const totalW = labelW + chartW + rightW
  const rowH = 30
  const topPad = 24
  const bottomPad = 14
  const totalH = topPad + rows.length * rowH + bottomPad

  /** @param {number} sp */
  const xOf = (sp) => {
    if (useLog) {
      const num = Math.log10(Math.max(0.5, sp) / 0.5)
      const den = Math.log10(maxSpeedup / 0.5)
      return labelW + Math.max(2, (num / den) * chartW)
    }
    return labelW + Math.max(2, (sp / (maxSpeedup * 1.08)) * chartW)
  }

  const baselineX = xOf(1.0)
  const ticks = useLog
    ? [1, 2, 4, 8, 16, 32, 64].filter((t) => t <= maxSpeedup * 1.1)
    : (() => {
      const step = maxSpeedup > 6 ? 2 : (maxSpeedup > 3 ? 1 : 0.5)
      /** @type {number[]} */ const arr = []
      for (let v = step; v <= maxSpeedup * 1.05; v += step) {
        arr.push(Number(v.toFixed(1)))
      }
      if (!arr.includes(1)) {
        arr.unshift(1)
      }
      return arr
    })()

  /** @type {string[]} */ const svgParts = []
  svgParts.push(
    `<svg viewBox="0 0 ${totalW} ${totalH}" width="100%" style="min-width:680px;display:block" ` +
    `xmlns="http://www.w3.org/2000/svg" font-family="var(--mono)">`,
  )

  for (const t of ticks) {
    const tx = xOf(t)
    const isBase = Math.abs(t - 1.0) < 1e-6
    svgParts.push(
      `<line x1="${tx.toFixed(1)}" y1="${topPad - 4}" x2="${tx.toFixed(1)}" y2="${totalH - bottomPad}" ` +
      `stroke="${isBase ? 'var(--coral)' : 'var(--border)'}" ` +
      `stroke-width="${isBase ? '1.4' : '1'}" stroke-dasharray="${isBase ? '4 3' : '2 4'}"/>`,
    )
    svgParts.push(
      `<text x="${tx.toFixed(1)}" y="14" text-anchor="middle" font-size="10.5" ` +
      `fill="${isBase ? 'var(--coral)' : 'var(--muted)'}" font-weight="${isBase ? '700' : '500'}">` +
      `${isBase ? '1.0x ceval' : `${t}x`}</text>`,
    )
  }

  rows.forEach((row, idx) => {
    const y = topPad + idx * rowH
    const barEnd = xOf(row.speedup)
    const barW = Math.max(4, barEnd - labelW)
    const fill = barColorForSpeedup(row.speedup)
    const spText = `${row.speedup.toFixed(2)}x`
    const ratioText = `(${row.ratio.toFixed(2)}x time)`
    svgParts.push(
      `<g class="bench-bar-row" data-bench-idx="${idx}">` +
      `<rect class="bar-bg" x="0" y="${y}" width="${totalW}" height="${rowH - 2}" rx="4" fill="transparent"/>` +
      `<text x="${labelW - 10}" y="${y + 19}" text-anchor="end" font-size="12" fill="var(--text)" font-weight="600">` +
      `${escapeHtml(row.name)}</text>` +
      `<rect x="${labelW}" y="${y + 6}" width="${barW.toFixed(1)}" height="${rowH - 14}" rx="4" fill="${fill}" opacity="0.88"/>` +
      `<text x="${(barEnd + 8).toFixed(1)}" y="${y + 19}" font-size="12" fill="var(--text)" font-weight="700">` +
      `${spText}<tspan dx="8" font-size="10.5" fill="var(--muted)" font-weight="500">${ratioText}</tspan></text>` +
      `</g>`,
    )
  })

  svgParts.push(
    `<line x1="${baselineX.toFixed(1)}" y1="${topPad - 4}" x2="${baselineX.toFixed(1)}" y2="${totalH - bottomPad}" ` +
    `stroke="var(--coral)" stroke-width="1.4" stroke-dasharray="4 3" pointer-events="none"/>`,
  )
  svgParts.push('</svg>')

  container.innerHTML = svgParts.join('')

  const rowEls = container.querySelectorAll('.bench-bar-row')
  rowEls.forEach((el) => {
    const idxStr = el.getAttribute('data-bench-idx')
    if (idxStr === null) {
      return
    }
    const entry = rows[Number(idxStr)]
    if (!entry) {
      return
    }
    el.addEventListener('mouseenter', () => {
      onSelect(entry)
    })
    el.addEventListener('click', () => {
      onSelect(entry)
    })
  })
}


/**
 * Mount the interactive benchmark explorer on the landing page.
 * @param {HTMLElement} root
 * @param {BenchSuite[]} suites
 */
export function mountBenchExplorer(root, suites) {
  const tabsEl = /** @type {HTMLElement | null} */ (root.querySelector('#bench-suite-tabs'))
  const sortEl = /** @type {HTMLElement | null} */ (root.querySelector('#bench-sort-tabs'))
  const metaEl = /** @type {HTMLElement | null} */ (root.querySelector('#bench-methodology'))
  const pillsEl = /** @type {HTMLElement | null} */ (root.querySelector('#bench-summary-pills'))
  const chartEl = /** @type {HTMLElement | null} */ (root.querySelector('#bench-chart'))
  const detailEl = /** @type {HTMLElement | null} */ (root.querySelector('#bench-detail'))

  if (!tabsEl || !sortEl || !metaEl || !pillsEl || !chartEl || !detailEl || suites.length === 0) {
    return
  }

  /** @type {string} */ let activeSuiteId = suites[0].id
  /** @type {'speedup' | 'name'} */ let sortMode = 'speedup'

  /** @param {BenchSuite} suite @param {BenchEntry} entry */
  const showDetail = (suite, entry) => {
    const extraHtml = entry.extra ? ` <span class="tag tag-sky">${escapeHtml(entry.extra)}</span>` : ''
    detailEl.innerHTML =
      `<div><strong><code>${escapeHtml(entry.name)}</code></strong>: ${escapeHtml(entry.desc)}${extraHtml}</div>` +
      `<div class="mono tnum">` +
      `${escapeHtml(suite.ceval_label)}: <strong>${fmtTime(entry.ceval_ms, suite.unit)}</strong> &rarr; ` +
      `${escapeHtml(suite.jit_label)}: <strong style="color:var(--emerald)">${fmtTime(entry.jit_ms, suite.unit)}</strong> ` +
      `(<strong style="color:var(--amber)">${entry.speedup.toFixed(2)}x</strong> faster)` +
      `</div>`
  }

  const render = () => {
    const suite = suites.find((s) => s.id === activeSuiteId) ?? suites[0]

    tabsEl.innerHTML = suites
      .map((s) => {
        const cls = s.id === suite.id ? 'seg-btn active-amber' : 'seg-btn'
        return `<button class="${cls}" type="button" data-suite="${escapeHtml(s.id)}">${escapeHtml(s.label)}</button>`
      })
      .join('')

    tabsEl.querySelectorAll('button').forEach((btn) => {
      btn.addEventListener('click', () => {
        const nextId = btn.getAttribute('data-suite')
        if (nextId) {
          activeSuiteId = nextId
          render()
        }
      })
    })

    sortEl.querySelectorAll('button').forEach((btn) => {
      const m = btn.getAttribute('data-sort')
      btn.className = m === sortMode ? 'seg-btn active' : 'seg-btn'
    })

    metaEl.innerHTML =
      `<div><span class="tag tag-emerald">${escapeHtml(suite.badge)}</span> ${escapeHtml(suite.methodology)}</div>` +
      `<div class="mono" style="color:var(--muted)">Higher bar = faster than baseline</div>`

    pillsEl.innerHTML = suite.summary_pills
      .map((p) => `<div class="bench-pill">${escapeHtml(p.label)}<b class="tnum">${escapeHtml(p.value)}</b></div>`)
      .join('')

    renderBenchSvg(chartEl, suite, sortMode, (entry) => {
      showDetail(suite, entry)
    })

    const topEntry = [...suite.entries].sort((a, b) => b.speedup - a.speedup)[0]
    if (topEntry) {
      showDetail(suite, topEntry)
    }
  }

  sortEl.querySelectorAll('button').forEach((btn) => {
    btn.addEventListener('click', () => {
      const m = btn.getAttribute('data-sort')
      if (m === 'speedup' || m === 'name') {
        sortMode = m
        render()
      }
    })
  })

  render()
}


/**
 * Render the codebase anatomy stacked LOC chart (`paal.tools.srcmetrics`).
 * @param {HTMLElement} container
 * @param {LocEntry[]} items
 */
export function mountLocChart(container, items) {
  const maxTot = Math.max(1, ...items.map((x) => x.hand_loc + x.gen_loc))
  const html = items
    .map((item, idx) => {
      const handPct = (item.hand_loc / maxTot) * 100
      const genPct = (item.gen_loc / maxTot) * 100
      const genLabel = item.gen_loc > 0 ? ` (+${(item.gen_loc / 1000).toFixed(1)}k gen)` : ''
      return (
        `<div class="loc-row" data-loc-idx="${idx}" title="${escapeHtml(item.role)}">` +
        `<div class="loc-name"><code>${escapeHtml(item.name)}</code></div>` +
        `<div class="loc-track">` +
        `<div class="loc-fill-hand" style="width:${handPct.toFixed(2)}%"></div>` +
        `<div class="loc-fill-gen" style="width:${genPct.toFixed(2)}%"></div>` +
        `</div>` +
        `<div class="loc-num">${item.hand_loc.toLocaleString()} L${escapeHtml(genLabel)}</div>` +
        `</div>`
      )
    })
    .join('')

  container.innerHTML = `<div class="loc-list">${html}</div>`

  const detailEl = /** @type {HTMLElement | null} */ (document.querySelector('#loc-detail'))
  if (!detailEl || items.length === 0) {
    return
  }

  /** @param {LocEntry} item */
  const showItem = (item) => {
    const genTxt = item.gen_loc > 0 ? ` + ${item.gen_loc.toLocaleString()} AOT-gen` : ''
    detailEl.innerHTML =
      `<div><strong><code>${escapeHtml(item.name)}</code></strong>: ${escapeHtml(item.role)}</div>` +
      `<div class="mono tnum">${item.files} files &middot; ${item.hand_loc.toLocaleString()} hand LOC${genTxt}</div>`
  }

  container.querySelectorAll('.loc-row').forEach((rowEl) => {
    const idxStr = rowEl.getAttribute('data-loc-idx')
    if (idxStr === null) {
      return
    }
    const item = items[Number(idxStr)]
    if (!item) {
      return
    }
    rowEl.addEventListener('mouseenter', () => {
      showItem(item)
    })
    rowEl.addEventListener('click', () => {
      showItem(item)
    })
  })

  showItem(items[0])
}
