// @ts-check


////


/**
 * @typedef {{
 *   id: string,
 *   title: string,
 *   tag: string,
 *   loc: string,
 *   summary: string,
 *   invariants: string[],
 *   anchor?: string,
 * }} ArchNodeInfo
 */

/**
 * @typedef {{
 *   id: string,
 *   label: string,
 *   caption: string,
 * }} ArchFlowInfo
 */

/**
 * @typedef {{
 *   step: number,
 *   name: string,
 *   kind: string,
 *   summary: string,
 *   eliminates: string,
 *   soundness: string,
 * }} PassInfo
 */

/**
 * @typedef {{
 *   group: string,
 *   ops: string[],
 * }} OpGroupInfo
 */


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
 * Mount the interactive architecture flow diagram on `tour.html`.
 * @param {HTMLElement} root
 * @param {Record<string, ArchNodeInfo>} nodes
 * @param {ArchFlowInfo[]} flows
 */
export function mountArchDiagram(root, nodes, flows) {
  const flowControls = /** @type {HTMLElement | null} */ (root.querySelector('#arch-flow-controls'))
  const captionEl = /** @type {HTMLElement | null} */ (root.querySelector('#arch-flow-caption'))
  const inspectorEl = /** @type {HTMLElement | null} */ (root.querySelector('#arch-inspector'))
  const svgEl = root.querySelector('#arch-svg')

  if (!flowControls || !captionEl || !inspectorEl || !svgEl) {
    return
  }

  /** @param {string} nodeId */
  const selectNode = (nodeId) => {
    const info = nodes[nodeId]
    if (!info) {
      return
    }
    svgEl.querySelectorAll('.arch-node').forEach((n) => {
      n.classList.toggle('selected', n.getAttribute('data-node') === nodeId)
    })
    const invLis = info.invariants.map((item) => `<li>${esc(item)}</li>`).join('')
    const linkHtml = info.anchor
      ? `<a class="tag tag-sky" href="${esc(info.anchor)}">Jump to section &darr;</a>`
      : ''
    inspectorEl.innerHTML =
      `<div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px">` +
      `<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">` +
      `<h4 style="margin:0">${esc(info.title)}</h4>` +
      `<span class="tag tag-amber">${esc(info.tag)}</span>` +
      `<span class="tag">${esc(info.loc)}</span>` +
      `</div>${linkHtml}</div>` +
      `<p style="margin-bottom:10px">${esc(info.summary)}</p>` +
      `<ul style="margin:0;padding-left:18px;color:var(--text-2);font-size:13.5px">${invLis}</ul>`
  }

  /** @param {string} flowId */
  const selectFlow = (flowId) => {
    const flow = flows.find((f) => f.id === flowId) ?? flows[0]
    if (!flow) {
      return
    }
    flowControls.querySelectorAll('button').forEach((btn) => {
      const id = btn.getAttribute('data-flow')
      btn.className = id === flow.id ? 'seg-btn active-amber' : 'seg-btn'
    })
    svgEl.querySelectorAll('.flow-layer').forEach((layer) => {
      const el = /** @type {SVGElement} */ (layer)
      el.style.display = el.id === `flow-${flow.id}` ? '' : 'none'
    })
    captionEl.textContent = flow.caption
  }

  flowControls.innerHTML = flows
    .map((f, idx) => {
      const cls = idx === 0 ? 'seg-btn active-amber' : 'seg-btn'
      return `<button class="${cls}" type="button" data-flow="${esc(f.id)}">${esc(f.label)}</button>`
    })
    .join('')

  flowControls.querySelectorAll('button').forEach((btn) => {
    btn.addEventListener('click', () => {
      const id = btn.getAttribute('data-flow')
      if (id) {
        selectFlow(id)
      }
    })
  })

  svgEl.querySelectorAll('.arch-node').forEach((nodeEl) => {
    nodeEl.addEventListener('click', () => {
      const id = nodeEl.getAttribute('data-node')
      if (id) {
        selectNode(id)
      }
    })
  })

  if (flows.length > 0) {
    selectFlow(flows[0].id)
  }
  selectNode('hir')
}


/**
 * Mount the interactive 16-pass HIR pipeline stepper.
 * @param {HTMLElement} root
 * @param {PassInfo[]} passes
 */
export function mountPassStepper(root, passes) {
  const stripEl = /** @type {HTMLElement | null} */ (root.querySelector('#pass-strip'))
  const detailEl = /** @type {HTMLElement | null} */ (root.querySelector('#pass-detail'))

  if (!stripEl || !detailEl || passes.length === 0) {
    return
  }

  /** @param {number} idx */
  const showPass = (idx) => {
    const p = passes[idx]
    if (!p) {
      return
    }
    stripEl.querySelectorAll('button').forEach((btn, i) => {
      btn.className = i === idx ? 'pass-chip active' : 'pass-chip'
    })
    detailEl.innerHTML =
      `<div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:8px">` +
      `<span class="tag tag-emerald">Pass ${p.step} / ${passes.length}</span>` +
      `<h4 style="margin:0"><code>${esc(p.name)}</code></h4>` +
      `<span class="tag">${esc(p.kind)}</span>` +
      `</div>` +
      `<p style="margin-bottom:8px">${esc(p.summary)}</p>` +
      `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;font-size:13px">` +
      `<div style="background:var(--bg-card);border:1px solid var(--border);border-radius:6px;padding:10px 12px">` +
      `<div class="mono" style="font-size:11px;color:var(--emerald);margin-bottom:4px">WHAT IT ELIMINATES</div>` +
      `<div style="color:var(--text-2)">${esc(p.eliminates)}</div></div>` +
      `<div style="background:var(--bg-card);border:1px solid var(--border);border-radius:6px;padding:10px 12px">` +
      `<div class="mono" style="font-size:11px;color:var(--amber);margin-bottom:4px">FREE-THREADED SOUNDNESS</div>` +
      `<div style="color:var(--text-2)">${esc(p.soundness)}</div></div>` +
      `</div>`
  }

  stripEl.innerHTML = passes
    .map((p, i) => {
      return (
        `<button class="pass-chip${i === 0 ? ' active' : ''}" type="button" data-pass-idx="${i}">` +
        `<span class="pass-idx">${String(p.step).padStart(2, '0')}</span>${esc(p.name)}` +
        `</button>`
      )
    })
    .join('')

  stripEl.querySelectorAll('button').forEach((btn, i) => {
    btn.addEventListener('click', () => {
      showPass(i)
    })
  })

  showPass(0)
}


/**
 * Mount the searchable 209-op HIR IR taxonomy explorer.
 * @param {HTMLElement} root
 * @param {OpGroupInfo[]} groups
 */
export function mountOpExplorer(root, groups) {
  const inputEl = /** @type {HTMLInputElement | null} */ (root.querySelector('#op-search'))
  const countEl = /** @type {HTMLElement | null} */ (root.querySelector('#op-count'))
  const gridEl = /** @type {HTMLElement | null} */ (root.querySelector('#op-grid'))

  if (!inputEl || !countEl || !gridEl) {
    return
  }

  const render = () => {
    const q = inputEl.value.trim().toLowerCase()
    let shown = 0
    /** @type {string[]} */ const cards = []

    for (const g of groups) {
      const matched = q
        ? g.ops.filter((op) => op.toLowerCase().includes(q) || g.group.toLowerCase().includes(q))
        : g.ops
      if (matched.length === 0) {
        continue
      }
      shown += matched.length
      const pills = matched.map((op) => `<span class="op-pill">${esc(op)}</span>`).join('')
      cards.push(
        `<div class="op-group-card">` +
        `<div class="op-group-title"><span>${esc(g.group)}</span><span>${matched.length}</span></div>` +
        `<div class="op-pills">${pills}</div>` +
        `</div>`,
      )
    }

    countEl.textContent = `${shown} ops`
    gridEl.innerHTML = cards.length > 0
      ? cards.join('')
      : `<div style="color:var(--muted);padding:12px">No HIR ops match "${esc(inputEl.value)}".</div>`
  }

  inputEl.addEventListener('input', render)
  render()
}
