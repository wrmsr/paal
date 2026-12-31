// @ts-check


////


/**
 * @typedef {{
 *   id: string,
 *   kind: 'hir' | 'llpy',
 *   label: string,
 *   subtitle: string,
 *   highlights: string[],
 *   speedup_text: string,
 *   ceval_us?: number,
 *   hir_us?: number,
 *   code_bytes: number,
 *   frameless_bytes: number,
 *   source: string,
 *   bytecode: string,
 *   hir_pre: string,
 *   hir_post: string,
 *   qbe_il: string,
 *   asm_amd64_hot: string,
 *   asm_amd64_full: string,
 *   asm_arm64_hot: string,
 *   asm_arm64_full: string,
 * }} LabExample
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
}


/**
 * Single-pass zero-dependency line highlighter for Python, HIR SSA, QBE IL, and ASM.
 * @param {string} text
 * @param {string} mode
 * @returns {string}
 */
function highlightCode(text, mode) {
  const lines = text.split('\n')
  return lines
    .map((raw) => {
      const line = esc(raw)
      if (mode === 'source') {
        if (/^\s*#/.test(raw)) {
          return `<span class="tok-cmt">${line}</span>`
        }
        return line.replace(
          /(#.*$)|(@[A-Za-z0-9_.]+)|\b(def|class|return|for|in|while|if|elif|else|try|except|raise|from|import|not|and|or|is)\b/g,
          (m, cmt, deco, kw) => {
            if (cmt) {
              return `<span class="tok-cmt">${m}</span>`
            }
            if (deco) {
              return `<span class="tok-virt">${m}</span>`
            }
            if (kw) {
              return `<span class="tok-kw">${m}</span>`
            }
            return m
          },
        )
      }
      if (mode === 'hir_pre' || mode === 'hir_post') {
        if (/^b\d+:/.test(raw)) {
          return `<span class="tok-lbl">${line}</span>`
        }
        return line.replace(
          /(;.*$)|\b(Virtual[A-Za-z0-9_]+|IntWideChain)\b|\b(Guard[A-Za-z0-9_]+|IsTypeVersion|Resumed|leave)\b|\b(FloatBinary|IntBinary|IntCompare|UnboxFloat|UnboxInt|BoxFloat|BoxInt|LoadField|StoreField|ObjectLock|for_iter|branch|jump|return|phi|unchecked)\b/g,
          (m, cmt, virt, grd, op) => {
            if (cmt) {
              return `<span class="tok-cmt">${m}</span>`
            }
            if (virt) {
              return `<span class="tok-virt">${m}</span>`
            }
            if (grd) {
              return `<span class="tok-guard">${m}</span>`
            }
            if (op) {
              return `<span class="tok-op">${m}</span>`
            }
            return m
          },
        )
      }
      if (mode === 'asm_amd64' || mode === 'asm_arm64') {
        if (/^\s*(#|\/\/|\/\*)/.test(raw)) {
          return `<span class="tok-cmt">${line}</span>`
        }
        if (/^[.A-Za-z_][A-Za-z0-9_.]*:$/.test(raw.trim())) {
          return `<span class="tok-lbl">${line}</span>`
        }
        const m = /^(\s+)([a-z][a-z0-9.]+)(\s*)(.*)$/.exec(line)
        if (!m) {
          return line
        }
        const rest = m[4].replace(
          /(%[a-z0-9]+|\b(?:x[0-9]{1,2}|w[0-9]{1,2}|d[0-9]{1,2}|v[0-9]{1,2}|sp|xzr|wzr)\b|\$-?[0-9]+|#-?[0-9]+)/g,
          (tok) => {
            if (tok.startsWith('$') || tok.startsWith('#')) {
              return `<span class="tok-num">${tok}</span>`
            }
            return `<span class="tok-kw">${tok}</span>`
          },
        )
        return `${m[1]}<span class="tok-op">${m[2]}</span>${m[3]}${rest}`
      }
      if (mode === 'qbe_il') {
        if (/^\s*#/.test(raw)) {
          return `<span class="tok-cmt">${line}</span>`
        }
        if (/^@[A-Za-z0-9_.$]+/.test(raw.trim())) {
          return `<span class="tok-lbl">${line}</span>`
        }
      }
      return line
    })
    .join('\n')
}


/**
 * Mount the compact Hero Showcase Card on `index.html`.
 * @param {HTMLElement} root
 * @param {LabExample} example
 */
export function mountHeroShowcase(root, example) {
  const tabsEl = /** @type {HTMLElement | null} */ (root.querySelector('#hero-stage-tabs'))
  const bodyEl = /** @type {HTMLElement | null} */ (root.querySelector('#hero-stage-body'))
  const footEl = /** @type {HTMLElement | null} */ (root.querySelector('#hero-stage-foot'))

  if (!tabsEl || !bodyEl || !footEl) {
    return
  }

  /** @type {Array<{id: string, label: string, mode: string, text: string}>} */
  const stages = [
    {id: 'source', label: 'Python', mode: 'source', text: example.source},
    {id: 'hir', label: 'HIR SSA', mode: 'hir_post', text: example.hir_post},
    {id: 'amd64', label: 'amd64', mode: 'asm_amd64', text: example.asm_amd64_hot},
    {id: 'arm64', label: 'arm64', mode: 'asm_arm64', text: example.asm_arm64_hot},
  ]

  /** @param {string} stageId */
  const show = (stageId) => {
    const st = stages.find((s) => s.id === stageId) ?? stages[0]
    tabsEl.querySelectorAll('button').forEach((btn) => {
      const id = btn.getAttribute('data-stage')
      btn.className = id === st.id ? 'seg-btn active-amber' : 'seg-btn'
    })
    bodyEl.innerHTML = highlightCode(st.text, st.mode)
  }

  tabsEl.innerHTML = stages
    .map((s, idx) => `<button class="${idx === 0 ? 'seg-btn active-amber' : 'seg-btn'}" type="button" data-stage="${s.id}">${s.label}</button>`)
    .join('')

  tabsEl.querySelectorAll('button').forEach((btn) => {
    btn.addEventListener('click', () => {
      const id = btn.getAttribute('data-stage')
      if (id) {
        show(id)
      }
    })
  })

  footEl.innerHTML =
    `<span class="showcase-stat"><span>vs 3.15.3t PGO+LTO:</span><strong class="tnum">${esc(example.speedup_text)}</strong></span>` +
    `<span>0 heap <code>Vec2</code> allocs &middot; 0 frames &middot; <code>[FL]</code>+<code>[UB]</code></span>`

  show('source')
}


/**
 * Mount the full Interactive Live Compilation Lab on `tour.html`.
 * @param {HTMLElement} root
 * @param {LabExample[]} examples
 */
export function mountCompilationLab(root, examples) {
  const fnTabsEl = /** @type {HTMLElement | null} */ (root.querySelector('#lab-fn-tabs'))
  const leftTabsEl = /** @type {HTMLElement | null} */ (root.querySelector('#lab-left-tabs'))
  const rightTabsEl = /** @type {HTMLElement | null} */ (root.querySelector('#lab-right-tabs'))
  const rightWrapEl = /** @type {HTMLElement | null} */ (root.querySelector('#lab-right-wrap'))
  const splitBtn = /** @type {HTMLButtonElement | null} */ (root.querySelector('#lab-split-toggle'))
  const fullBtn = /** @type {HTMLButtonElement | null} */ (root.querySelector('#lab-full-toggle'))
  const summaryEl = /** @type {HTMLElement | null} */ (root.querySelector('#lab-summary'))
  const panesEl = /** @type {HTMLElement | null} */ (root.querySelector('#lab-panes'))

  if (!fnTabsEl || !leftTabsEl || !rightTabsEl || !splitBtn || !fullBtn || !summaryEl || !panesEl || examples.length === 0) {
    return
  }

  const stageDefs = [
    {id: 'source', label: 'Python'},
    {id: 'bytecode', label: '3.15 Bytecode'},
    {id: 'hir_pre', label: 'HIR (Pre-Pass)'},
    {id: 'hir_post', label: 'HIR (Post-16)'},
    {id: 'qbe_il', label: 'QBE IL'},
    {id: 'asm_amd64', label: 'amd64 ASM'},
    {id: 'asm_arm64', label: 'arm64 ASM'},
  ]

  let activeFnId = examples[0].id
  let leftStage = 'source'
  let rightStage = 'hir_post'
  let splitMode = true
  let fullAsm = false

  /**
   * @param {LabExample} ex
   * @param {string} stageId
   * @returns {string}
   */
  const getStageText = (ex, stageId) => {
    if (stageId === 'source') {
      return ex.source
    }
    if (stageId === 'bytecode') {
      return ex.bytecode
    }
    if (stageId === 'hir_pre') {
      return ex.hir_pre
    }
    if (stageId === 'hir_post') {
      return ex.hir_post
    }
    if (stageId === 'qbe_il') {
      return ex.qbe_il
    }
    if (stageId === 'asm_amd64') {
      return fullAsm ? ex.asm_amd64_full : ex.asm_amd64_hot
    }
    return fullAsm ? ex.asm_arm64_full : ex.asm_arm64_hot
  }

  const render = () => {
    const ex = examples.find((e) => e.id === activeFnId) ?? examples[0]

    fnTabsEl.innerHTML = examples
      .map((e) => {
        const cls = e.id === ex.id ? 'seg-btn active-amber' : 'seg-btn'
        return `<button class="${cls}" type="button" data-fn="${esc(e.id)}">${esc(e.label)}</button>`
      })
      .join('')

    fnTabsEl.querySelectorAll('button').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = btn.getAttribute('data-fn')
        if (id) {
          activeFnId = id
          if (id === 'll_int_and_u59') {
            leftStage = 'source'
            rightStage = 'asm_amd64'
          }
          render()
        }
      })
    })

    const buildStageBar = (/** @type {HTMLElement} */ host, /** @type {string} */ cur, /** @type {(id: string) => void} */ onPick) => {
      host.innerHTML = stageDefs
        .map((s) => `<button class="${s.id === cur ? 'seg-btn active' : 'seg-btn'}" type="button" data-st="${s.id}">${s.label}</button>`)
        .join('')
      host.querySelectorAll('button').forEach((btn) => {
        btn.addEventListener('click', () => {
          const st = btn.getAttribute('data-st')
          if (st) {
            onPick(st)
          }
        })
      })
    }

    buildStageBar(leftTabsEl, leftStage, (st) => {
      leftStage = st
      render()
    })
    buildStageBar(rightTabsEl, rightStage, (st) => {
      rightStage = st
      render()
    })

    if (rightWrapEl) {
      rightWrapEl.style.display = splitMode ? 'flex' : 'none'
    } else {
      rightTabsEl.style.display = splitMode ? 'inline-flex' : 'none'
    }
    splitBtn.className = splitMode ? 'seg-btn active-emerald' : 'seg-btn'
    splitBtn.textContent = splitMode ? 'Split View: ON' : 'Split View: OFF'
    fullBtn.className = fullAsm ? 'seg-btn active-amber' : 'seg-btn'
    fullBtn.textContent = fullAsm ? 'ASM: Full' : 'ASM: Hot Path'

    const tagsHtml = ex.highlights.map((h) => `<span class="tag tag-emerald">${esc(h)}</span>`).join(' ')
    const sizeInfo = ex.frameless_bytes > 0
      ? `<span class="tag">Frameless: ${ex.frameless_bytes.toLocaleString()} B</span>`
      : ''
    summaryEl.innerHTML =
      `<div><strong style="color:var(--text)">${esc(ex.subtitle)}</strong> ` +
      `<div style="margin-top:6px;display:flex;flex-wrap:wrap;gap:6px">${tagsHtml} ${sizeInfo}</div></div>` +
      `<div class="mono tnum" style="color:var(--emerald);font-weight:700">${esc(ex.speedup_text)}</div>`

    panesEl.className = splitMode ? 'lab-panes split' : 'lab-panes'

    const makePane = (/** @type {string} */ stageId) => {
      const def = stageDefs.find((d) => d.id === stageId) ?? stageDefs[0]
      const rawText = getStageText(ex, stageId)
      const lineCount = rawText.split('\n').length
      return (
        `<div class="lab-pane">` +
        `<div class="lab-pane-head">` +
        `<span>${esc(ex.id)} &middot; ${esc(def.label)}</span>` +
        `<span class="tnum">${lineCount} lines</span>` +
        `</div>` +
        `<pre class="code-block">${highlightCode(rawText, stageId)}</pre>` +
        `</div>`
      )
    }

    panesEl.innerHTML = splitMode
      ? makePane(leftStage) + makePane(rightStage)
      : makePane(leftStage)
  }

  splitBtn.addEventListener('click', () => {
    splitMode = !splitMode
    render()
  })

  fullBtn.addEventListener('click', () => {
    fullAsm = !fullAsm
    render()
  })

  render()
}
