// @ts-check


////


/**
 * @typedef {{
 *   label: string,
 *   cold?: boolean,
 *   start: number,
 *   end: number,
 *   hir_tags: string[],
 *   bc_offsets: number[],
 * }} CodeBlock
 */

/**
 * @typedef {{
 *   qualname: string,
 *   module: string,
 *   filename: string,
 *   lineno: number,
 *   arch: string,
 *   tier: string,
 *   engine_kind: string,
 *   source: string,
 *   source_lineno: number,
 *   bytecode: string,
 *   hir: string,
 *   qbe_il: string,
 *   asm: string,
 *   frameless_qbe_il: string,
 *   frameless_asm: string,
 *   code_bytes: number,
 *   frameless_bytes: number,
 *   typed: number,
 *   generic: number,
 *   leaves: number,
 *   sides: number,
 *   compile_ms: number,
 *   deopts: number,
 *   native_calls: number,
 *   deopt_sites: Record<string, number>,
 *   guards: Record<string, number>,
 *   deps_count: number,
 *   spliced_sites: number[],
 *   despecialized: number[],
 *   big_int_sites: number[],
 *   from_vault: boolean,
 *   has_loop: boolean,
 *   qbe_blocks: CodeBlock[],
 *   asm_blocks: CodeBlock[],
 *   error: string,
 * }} FunctionView
 */

/**
 * @typedef {{
 *   seq: number,
 *   t_rel_ms: number,
 *   kind: string,
 *   qualname: string,
 *   module: string,
 *   filename: string,
 *   lineno: number,
 *   tier: string,
 *   engine_kind: string,
 *   code_bytes: number,
 *   frameless: boolean,
 *   typed: number,
 *   generic: number,
 *   leaves: number,
 *   sides: number,
 *   compile_ms: number,
 *   from_vault: boolean,
 *   deopts: number,
 *   native_calls: number,
 *   reason: string,
 *   detail: string,
 * }} JitEvent
 */

/**
 * @typedef {{
 *   format_version?: number,
 *   python_version?: string,
 *   platform?: string,
 *   arch?: string,
 *   started_at_utc?: string,
 *   code_arena?: {
 *     used_bytes?: number,
 *     total_bytes?: number,
 *     reclamation?: {
 *       total_reaped?: number,
 *       total_reaped_code_bytes?: number,
 *       retired_pending?: number,
 *     },
 *     budget?: {
 *       evictions?: number,
 *       max_code_bytes?: number,
 *       compile_paused?: boolean,
 *     },
 *   },
 * }} JitTraceMeta
 */

/**
 * @typedef {{
 *   meta?: JitTraceMeta,
 *   summary?: Record<string, number>,
 *   events?: JitEvent[],
 * }} JitTrace
 */

/**
 * @typedef {{
 *   title?: string,
 *   views?: FunctionView[],
 *   trace?: JitTrace | null,
 * }} VizPayload
 */

/** @typedef {'qbe' | 'asm' | 'hir' | 'py' | 'bc'} CodeMode */

/**
 * @typedef {{
 *   selected: number,
 *   tab: string,
 *   filter: string,
 *   query: string,
 *   dimCold: boolean,
 *   pinnedKey: string | null,
 * }} VizState
 */


////


/** @returns {HTMLElement} */
function requireElement(/** @type {string} */ id) {
  const el = document.getElementById(id)
  if (!(el instanceof HTMLElement)) {
    throw new Error('Missing required element: #' + id)
  }
  return el
}

/** @returns {HTMLInputElement} */
function requireInputElement(/** @type {string} */ id) {
  const el = document.getElementById(id)
  if (!(el instanceof HTMLInputElement)) {
    throw new Error('Missing required input element: #' + id)
  }
  return el
}

/** @returns {HTMLElement | null} */
function closestElement(
  /** @type {EventTarget | null} */ target,
  /** @type {string} */ selector,
) {
  if (!(target instanceof Element)) {
    return null
  }
  const match = target.closest(selector)
  return match instanceof HTMLElement ? match : null
}

/** @returns {string} */
function esc(/** @type {unknown} */ s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

/** @returns {string} */
function highlightTokens(
  /** @type {string} */ raw,
  /** @type {RegExp} */ re,
  /** @type {(m: RegExpExecArray) => string | null} */ pick,
) {
  let out = ''
  let last = 0
  re.lastIndex = 0

  /** @type {RegExpExecArray | null} */ let m = null
  while ((m = re.exec(raw)) !== null) {
    if (m.index > last) {
      out += esc(raw.slice(last, m.index))
    }
    const rendered = pick(m)
    out += rendered !== null ? rendered : esc(m[0])
    last = re.lastIndex
    if (m[0].length === 0) {
      re.lastIndex++
    }
  }

  if (last < raw.length) {
    out += esc(raw.slice(last))
  }
  return out
}

/** @returns {string} */
function tok(
  /** @type {string} */ cls,
  /** @type {string} */ text,
) {
  return '<span class="' + cls + '">' + esc(text) + '</span>'
}

/** @returns {string} */
function fmtBytes(/** @type {number} */ n) {
  if (!n) {
    return '0 B'
  }
  if (n < 1024) {
    return n + ' B'
  }
  return (n / 1024).toFixed(1) + ' KB'
}

/** @returns {string[]} */
function extractTags(/** @type {string} */ line) {
  /** @type {string[]} */ const tags = []
  const hm = line.match(/(?:#|\/\/)\s*(hir\s+\S+(?:\s+\S+)?\s+#\d+)/)
  if (hm) {
    tags.push('hir:' + hm[1])
  }
  const bm = line.match(/(?:#|\/\/)\s*(\d+)\s+[A-Z0-9_]+/)
  if (bm) {
    tags.push('bc:' + bm[1])
  }
  return tags
}


////


const QBE_RE = new RegExp(
  '(#.*$)' +
  '|(@[A-Za-z0-9_.$]+)' +
  '|(%[A-Za-z0-9_.$]+)' +
  '|(\\$[A-Za-z0-9_.$]+)' +
  '|\\b(function|export|jmp|jnz|ret|hlt|call|phi|load[a-z]*|store[a-z]*|alloc\\d+' +
  '|add|sub|mul|u?div|u?rem|and|or|xor|shl|shr|sar|copy|ext[a-z]+|trunc[a-z]*' +
  '|swtof|uwtof|sltof|ultof|stosi|stoui|dtosi|dtoui|cast|c(?:eq|ne|[su]?[lg][te]|o|uo)[a-z])\\b' +
  '|(-?\\b(?:0x[0-9a-fA-F]+|\\d+)\\b)',
  'g',
)

/** @returns {string} */
function colorQbe(/** @type {string} */ line) {
  const trimmed = line.trim()
  if (trimmed.startsWith('#')) {
    return tok('tok-cmt', line)
  }
  if (trimmed.startsWith('@')) {
    return tok(trimmed.endsWith('.cold') ? 'tok-lbl-cold' : 'tok-lbl', line)
  }
  return highlightTokens(line, QBE_RE, m => {
    if (m[1]) {
      return tok('tok-cmt', m[1])
    }
    if (m[2]) {
      return tok(m[2].endsWith('.cold') ? 'tok-lbl-cold' : 'tok-lbl', m[2])
    }
    if (m[3]) {
      return tok('tok-tmp', m[3])
    }
    if (m[4]) {
      return tok('tok-sym', m[4])
    }
    if (m[5]) {
      return tok('tok-op', m[5])
    }
    if (m[6]) {
      return tok('tok-num', m[6])
    }
    return null
  })
}

const ASM_REST_RE = new RegExp(
  '(\\/\\/.*$|#(?:\\s.*|$))' +
  '|(\\.L[A-Za-z0-9_.$]+)' +
  '|(%[a-z][a-z0-9]*)' +
  '|\\b([xwdqvs]\\d{1,2}|sp|lr|fp|xzr|wzr)\\b' +
  '|([#$]-?(?:0x[0-9a-fA-F]+|\\d+)|-?\\b(?:0x[0-9a-fA-F]+|\\d+)\\b)',
  'g',
)

/** @returns {string} */
function colorAsm(/** @type {string} */ line) {
  const trimmed = line.trim()
  if (trimmed.startsWith('#') || trimmed.startsWith('//')) {
    return tok('tok-cmt', line)
  }
  if (/^\.?[A-Za-z0-9_.$]+:$/.test(trimmed)) {
    return tok('tok-lbl', line)
  }

  const m = line.match(/^(\s*)(\.?[a-z][a-z0-9_.]*)(\s+.*)?$/i)
  if (!m) {
    return esc(line)
  }

  const indent = m[1] ?? ''
  const op = m[2]
  if (!op) {
    return esc(line)
  }

  const opCls = op.startsWith('.') ? 'tok-kw' : 'tok-op'
  const rest = m[3] ? highlightTokens(m[3], ASM_REST_RE, r => {
    if (r[1]) {
      return tok('tok-cmt', r[1])
    }
    if (r[2]) {
      return tok('tok-lbl', r[2])
    }
    if (r[3]) {
      return tok('tok-reg', r[3])
    }
    if (r[4]) {
      return tok('tok-reg', r[4])
    }
    if (r[5]) {
      return tok('tok-num', r[5])
    }
    return null
  }) : ''

  return esc(indent) + tok(opCls, op) + rest
}

const HIR_RE = new RegExp(
  '(;.*$)' +
  '|(^[ \\t]*[A-Za-z0-9_]+:)' +
  '|(<[^>\\n]+>)' +
  '|\\b(Guard[A-Za-z0-9_]*|Check[A-Za-z0-9_]*)\\b' +
  '|\\b(leave|raise|return|branch|jump|for_iter|yield|send|dispatch)\\b' +
  '|(@\\d+)' +
  '|\\b(v\\d+)(:[a-z_]+)?\\b',
  'g',
)

/** @returns {string} */
function colorHir(/** @type {string} */ line) {
  return highlightTokens(line, HIR_RE, m => {
    if (m[1]) {
      return tok('tok-cmt', m[1])
    }
    if (m[2]) {
      return tok('tok-lbl', m[2])
    }
    if (m[3]) {
      return tok('tok-ty', m[3])
    }
    if (m[4]) {
      return tok('tok-guard', m[4])
    }
    if (m[5]) {
      return tok('tok-leave', m[5])
    }
    if (m[6]) {
      return tok('tok-num', m[6])
    }
    if (m[7]) {
      return tok('tok-tmp', m[7]) + (m[8] ? tok('tok-ty', m[8]) : '')
    }
    return null
  })
}

const PY_RE = new RegExp(
  '(#.*$)' +
  '|((?:[rRbBuUfF]{0,2})(?:\'(?:\\\\.|[^\'\\\\])*\'|"(?:\\\\.|[^"\\\\])*"))' +
  '|\\b(def|class|return|if|elif|else|for|while|in|not|and|or|is|None|True|False' +
  '|try|except|finally|with|as|yield|await|async|raise|pass|break|continue|lambda|import|from)\\b' +
  '|\\b(0x[0-9a-fA-F]+|\\d+(?:\\.\\d+)?)\\b',
  'g',
)

/** @returns {string} */
function colorPy(/** @type {string} */ line) {
  return highlightTokens(line, PY_RE, m => {
    if (m[1]) {
      return tok('tok-cmt', m[1])
    }
    if (m[2]) {
      return tok('tok-str', m[2])
    }
    if (m[3]) {
      return tok('tok-kw', m[3])
    }
    if (m[4]) {
      return tok('tok-num', m[4])
    }
    return null
  })
}

const BC_RE = /(>>)|\b([A-Z][A-Z0-9_]{2,})\b/g

/** @returns {string} */
function colorBc(/** @type {string} */ line) {
  return highlightTokens(line, BC_RE, m => {
    if (m[1]) {
      return tok('tok-guard', m[1])
    }
    if (m[2]) {
      return tok('tok-op', m[2])
    }
    return null
  })
}

/** @returns {string} */
function renderCodeLines(
  /** @type {string} */ text,
  /** @type {CodeMode} */ mode,
  /** @type {number} */ startLine,
) {
  const lines = text ? text.split('\n') : []
  if (lines.length && lines[lines.length - 1] === '') {
    lines.pop()
  }

  let inCold = false
  let curHirTag = ''
  /** @type {string[]} */ const html = []

  for (const [i, raw] of lines.entries()) {
    const trimmed = raw.trim()

    if (mode === 'qbe' && trimmed.startsWith('@')) {
      inCold = trimmed.endsWith('.cold')
    }

    const tags = extractTags(raw)
    if (tags.length) {
      const ht = tags.find(t => t.startsWith('hir:'))
      if (ht) {
        curHirTag = ht
      }
    }

    let key = ''
    if (mode === 'qbe' || mode === 'asm') {
      const firstTag = tags[0]
      if (firstTag) {
        key = firstTag
      } else if (mode === 'qbe' && trimmed.startsWith('@')) {
        key = 'qlbl:' + trimmed.slice(1)
      } else if (mode === 'asm' && /^\.L[A-Za-z0-9_.$]+:$/.test(trimmed)) {
        key = 'albl:' + trimmed.slice(0, -1)
      } else if (curHirTag) {
        key = curHirTag
      }
    } else if (mode === 'hir') {
      const om = raw.match(/@(\d+)/)
      if (om) {
        key = 'bc:' + om[1]
      }
    } else if (mode === 'bc') {
      const bm = raw.match(/^\s*\d*\s*(?:>>)?\s*(\d+)\s+[A-Z]/)
      if (bm) {
        key = 'bc:' + bm[1]
      }
    }

    let colored = esc(raw)
    if (mode === 'qbe') {
      colored = colorQbe(raw)
    } else if (mode === 'asm') {
      colored = colorAsm(raw)
    } else if (mode === 'hir') {
      colored = colorHir(raw)
    } else if (mode === 'py') {
      colored = colorPy(raw)
    } else if (mode === 'bc') {
      colored = colorBc(raw)
    }

    const cls = ['cl']
    if (inCold) {
      cls.push('cold')
    }
    if (key) {
      cls.push('has-tag')
    }

    const ln = (startLine || 1) + i
    const attr = key ? ' data-key="' + esc(key) + '"' : ''
    html.push(
      '<div class="' + cls.join(' ') + '"' + attr + '>' +
      '<span class="ln">' + ln + '</span>' +
      '<span class="tx">' + colored + '</span></div>',
    )
  }

  return html.join('')
}


////


class VizApp {
  constructor(/** @type {VizPayload} */ data) {
    /** @type {VizPayload} */ this.data = data
    /** @type {FunctionView[]} */ this.views = data.views || []
    /** @type {JitTrace | null} */ this.trace = data.trace || null
    /** @type {JitEvent[]} */ this.events = (this.trace && this.trace.events) ? this.trace.events : []

    const initHash = new URLSearchParams((location.hash || '').replace(/^#/, ''))
    const initFn = initHash.has('fn') ? Number(initHash.get('fn')) : 0

    /** @type {VizState} */ this.state = {
      selected: this.views.length > 0
        ? Math.max(0, Math.min(this.views.length - 1, Number.isFinite(initFn) ? initFn : 0))
        : -1,
      tab: initHash.get('tab') || (this.views.length > 0 ? 'qbe-asm' : 'trace'),
      filter: 'all',
      query: '',
      dimCold: false,
      pinnedKey: null,
    }

    /** @type {HTMLElement} */ this.kpisEl = requireElement('kpis')
    /** @type {HTMLElement} */ this.timelineWrapEl = requireElement('timeline-wrap')
    /** @type {HTMLInputElement} */ this.searchInputEl = requireInputElement('search-input')
    /** @type {HTMLElement} */ this.filterRowEl = requireElement('filter-row')
    /** @type {HTMLElement} */ this.fnTreeEl = requireElement('fn-tree')
    /** @type {HTMLElement} */ this.fnHeaderEl = requireElement('fn-header')
    /** @type {HTMLElement} */ this.tabsEl = requireElement('tabs')
    /** @type {HTMLElement} */ this.paneContentEl = requireElement('pane-content')
    /** @type {HTMLElement} */ this.exportBtnEl = requireElement('btn-export')
  }

  /** @returns {void} */
  renderKpis() {
    const totalBytes = this.views.reduce((a, v) => a + (v.code_bytes || 0), 0)
    const flCount = this.views.filter(v => v.frameless_bytes > 0 || v.frameless_qbe_il).length
    const typed = this.views.reduce((a, v) => a + (v.typed || 0), 0)
    const gen = this.views.reduce((a, v) => a + (v.generic || 0), 0)
    const ratio = (typed + gen) > 0 ? Math.round((typed * 100) / (typed + gen)) + '%' : '-'
    const deopts = this.views.reduce((a, v) => a + (v.deopts || 0), 0)
    const compMs = this.events.length
      ? this.events.reduce((a, e) => a + (e.compile_ms || 0), 0)
      : this.views.reduce((a, v) => a + (v.compile_ms || 0), 0)
    const arch = (this.views[0] && this.views[0].arch) ||
      (this.trace && this.trace.meta && this.trace.meta.arch) ||
      ''

    const kpis = [
      '<span class="kpi">arch<b>' + esc(arch || 'n/a') + '</b></span>',
      '<span class="kpi">funcs<b>' + this.views.length + '</b></span>',
      '<span class="kpi">code<b>' + fmtBytes(totalBytes) + '</b></span>',
      '<span class="kpi">frameless<b>' + flCount + '</b></span>',
      '<span class="kpi">typed<b>' + ratio + '</b></span>',
      '<span class="kpi">compile<b>' + compMs.toFixed(1) + 'ms</b></span>',
      '<span class="kpi">deopts<b>' + deopts + '</b></span>',
    ]
    const arena = this.trace && this.trace.meta && this.trace.meta.code_arena
    if (arena) {
      if (typeof arena.used_bytes === 'number') {
        kpis.push('<span class="kpi">arena<b>' + fmtBytes(arena.used_bytes) + '</b></span>')
      }
      if (arena.reclamation && typeof arena.reclamation.total_reaped_code_bytes === 'number' && arena.reclamation.total_reaped_code_bytes > 0) {
        kpis.push('<span class="kpi">reaped<b>' + fmtBytes(arena.reclamation.total_reaped_code_bytes) + '</b></span>')
      }
      if (arena.budget && typeof arena.budget.evictions === 'number' && arena.budget.evictions > 0) {
        kpis.push('<span class="kpi">evicted<b>' + arena.budget.evictions + '</b></span>')
      }
    }
    this.kpisEl.innerHTML = kpis.join('')
  }

  /** @returns {boolean} */
  matchesFilter(/** @type {FunctionView} */ v) {
    if (this.state.filter === 'frameless' && !(v.frameless_bytes > 0 || v.frameless_qbe_il)) {
      return false
    }
    if (this.state.filter === 'deopts' && !(v.deopts > 0)) {
      return false
    }
    if (this.state.filter === 'vault' && !v.from_vault) {
      return false
    }
    if (this.state.filter === 'loops' && !v.has_loop) {
      return false
    }
    if (this.state.query) {
      const q = this.state.query.toLowerCase()
      const hay = (v.qualname + ' ' + v.module + ' ' + v.filename).toLowerCase()
      if (!hay.includes(q)) {
        return false
      }
    }
    return true
  }

  /** @returns {void} */
  renderTree() {
    /** @type {Map<string, Array<{v: FunctionView, idx: number}>>} */ const groups = new Map()
    for (const [idx, v] of this.views.entries()) {
      if (!this.matchesFilter(v)) {
        continue
      }
      const mod = v.module || '<unknown>'
      let items = groups.get(mod)
      if (!items) {
        items = []
        groups.set(mod, items)
      }
      items.push({v, idx})
    }

    if (!groups.size) {
      this.fnTreeEl.innerHTML = '<div class="empty-state">No matching functions.</div>'
      return
    }

    /** @type {string[]} */ const parts = []
    for (const [mod, items] of groups.entries()) {
      parts.push(
        '<details class="mod-group" open><summary><span>' + esc(mod) +
        '</span><span class="badge b-muted">' + items.length + '</span></summary>',
      )
      for (const {v, idx} of items) {
        const sel = idx === this.state.selected ? ' selected' : ''
        /** @type {string[]} */ const badges = []
        if (v.from_vault) {
          badges.push('<span class="badge b-vault">V</span>')
        }
        if (v.frameless_bytes > 0 || v.frameless_qbe_il) {
          badges.push('<span class="badge b-fl">FL</span>')
        }
        if (v.deopts > 0) {
          badges.push('<span class="badge b-deopt">' + v.deopts + 'd</span>')
        }
        badges.push(
          '<span class="badge ' + (v.tier === 'optimizing' ? 'b-opt' : 'b-first') + '">' +
          fmtBytes(v.code_bytes) + '</span>',
        )
        parts.push(
          '<div class="fn-item' + sel + '" data-idx="' + idx + '">' +
          '<span class="fn-name" title="' + esc(v.qualname) + '">' + esc(v.qualname) + '</span>' +
          '<span class="fn-badges">' + badges.join('') + '</span></div>',
        )
      }
      parts.push('</details>')
    }

    this.fnTreeEl.innerHTML = parts.join('')
  }

  /** @returns {string} */
  renderTraceTable() {
    if (!this.events.length) {
      return '<div class="empty-state">No trace events captured in this report.</div>'
    }

    const rows = this.events.map(e => (
      '<tr data-qn="' + esc(e.qualname) + '" data-ln="' + e.lineno + '">' +
      '<td>' + e.seq + '</td>' +
      '<td>' + e.t_rel_ms.toFixed(2) + ' ms</td>' +
      '<td>' + esc(e.kind) + '</td>' +
      '<td>' + esc(e.tier || '-') + (e.from_vault ? ' [vault]' : '') + (e.frameless ? ' [fl]' : '') + '</td>' +
      '<td>' + esc(e.qualname) + '</td>' +
      '<td>' + fmtBytes(e.code_bytes) + '</td>' +
      '<td>' + e.compile_ms.toFixed(2) + ' ms</td>' +
      '<td>' + e.deopts + '</td>' +
      '<td>' + esc(e.reason || '') + '</td></tr>'
    )).join('')

    return '<div class="tbl-wrap"><table class="ev-tbl"><thead><tr>' +
      '<th>#</th><th>Time</th><th>Kind</th><th>Tier</th><th>Function</th>' +
      '<th>Code</th><th>Compile</th><th>Deopts</th><th>Reason</th></tr></thead>' +
      '<tbody>' + rows + '</tbody></table></div>'
  }

  /** @returns {void} */
  renderMain() {
    const v = this.state.selected >= 0 ? (this.views[this.state.selected] ?? null) : null

    if (!v && this.state.tab !== 'trace') {
      this.fnHeaderEl.innerHTML = '<div class="fn-title">No function selected</div>'
      this.tabsEl.innerHTML = ''
      this.paneContentEl.innerHTML = '<div class="empty-state">Select a function or open Trace Events.</div>'
      return
    }

    if (v) {
      const badges = [
        '<span class="badge ' + (v.tier === 'optimizing' ? 'b-opt' : 'b-first') + '">' +
          esc(v.tier || 'offline') + '</span>',
        '<span class="badge b-muted">' + esc(v.arch) + '</span>',
        '<span class="badge b-muted">' + fmtBytes(v.code_bytes) + '</span>',
      ]
      if (v.frameless_bytes > 0 || v.frameless_qbe_il) {
        badges.push('<span class="badge b-fl">frameless ' + fmtBytes(v.frameless_bytes) + '</span>')
      }
      if (v.from_vault) {
        badges.push('<span class="badge b-vault">vault</span>')
      }
      if (v.has_loop) {
        badges.push('<span class="badge b-loop">loop</span>')
      }
      if (v.deopts > 0) {
        badges.push('<span class="badge b-deopt">deopts: ' + v.deopts + '</span>')
      }

      const guardPills = Object.entries(v.guards || {}).map(([g, n]) => (
        '<span class="guard-pill" data-guard="' + esc(g) + '">' + esc(g) + ' &times;' + n + '</span>'
      )).join('')
      const deoptPills = Object.entries(v.deopt_sites || {}).map(([off, n]) => (
        '<span class="badge b-deopt">@' + esc(off) + ': ' + n + '</span>'
      )).join('')

      this.fnHeaderEl.innerHTML =
        '<div class="fn-title-row">' +
          '<div><div class="fn-title">' + esc(v.qualname) + '</div>' +
          '<div class="fn-loc">' + esc(v.filename) + ':' + v.lineno + ' &middot; ' + esc(v.module) + '</div></div>' +
          '<div class="fn-badges">' + badges.join('') + '</div>' +
        '</div>' +
        '<details class="meta-details" open><summary>Pipeline Stats, Guards &amp; Sites</summary>' +
        '<div class="meta-grid">' +
          '<span class="kpi">typed<b>' + v.typed + '</b></span>' +
          '<span class="kpi">generic<b>' + v.generic + '</b></span>' +
          '<span class="kpi">leaves<b>' + v.leaves + '</b></span>' +
          '<span class="kpi">sides<b>' + v.sides + '</b></span>' +
          '<span class="kpi">deps<b>' + v.deps_count + '</b></span>' +
          '<span class="kpi">calls<b>' + v.native_calls + '</b></span>' +
          '<span class="kpi">spliced<b>' + (v.spliced_sites || []).length + '</b></span>' +
          '<span class="kpi">despec<b>' + (v.despecialized || []).length + '</b></span>' +
          '<span class="kpi">big_int<b>' + (v.big_int_sites || []).length + '</b></span>' +
          guardPills + deoptPills +
        '</div></details>'
    }

    /** @type {Array<[string, string]>} */ const tabDefs = []
    if (v) {
      tabDefs.push(['qbe-asm', 'QBE IL &harr; Native ASM'])
      tabDefs.push(['src-hir', 'Source / Bytecode &harr; HIR'])
      if (v.frameless_qbe_il) {
        tabDefs.push(['fl-asm', 'Frameless QBE &harr; ASM'])
      }
      tabDefs.push(['hir', 'Full HIR'])
    }
    if (this.events.length) {
      tabDefs.push(['trace', 'Trace Events (' + this.events.length + ')'])
    }
    const firstTab = tabDefs[0]
    if (!tabDefs.some(([id]) => id === this.state.tab) && firstTab) {
      this.state.tab = firstTab[0]
    }

    this.tabsEl.innerHTML =
      '<div class="tab-list">' + tabDefs.map(([id, label]) => (
        '<div class="tab' + (id === this.state.tab ? ' active' : '') + '" data-tab="' + id + '">' + label + '</div>'
      )).join('') + '</div>' +
      '<div class="tab-actions">' +
        '<button class="btn' + (this.state.dimCold ? ' active' : '') + '" id="btn-cold">Dim .cold</button>' +
      '</div>'

    this.paneContentEl.className = 'content' + (this.state.dimCold ? ' hide-cold' : '')

    if (this.state.tab === 'trace') {
      this.paneContentEl.innerHTML = this.renderTraceTable()
      return
    }
    if (!v) {
      return
    }
    if (v.error) {
      this.paneContentEl.innerHTML = '<div class="empty-state">Capture error: ' + esc(v.error) + '</div>'
      return
    }

    if (this.state.tab === 'qbe-asm') {
      const qCount = (v.qbe_blocks || []).length
      const aCount = (v.asm_blocks || []).length
      this.paneContentEl.innerHTML =
        '<div class="split">' +
          '<div class="pane"><div class="pane-hdr"><span>QBE IL</span><span>' + qCount + ' blocks</span></div>' +
          '<div class="code-scroll">' + renderCodeLines(v.qbe_il, 'qbe', 1) + '</div></div>' +
          '<div class="pane"><div class="pane-hdr"><span>Native ASM (' + esc(v.arch) + ')</span><span>' +
          aCount + ' blocks &middot; ' + fmtBytes(v.code_bytes) + '</span></div>' +
          '<div class="code-scroll">' + renderCodeLines(v.asm, 'asm', 1) + '</div></div>' +
        '</div>'
    } else if (this.state.tab === 'fl-asm') {
      this.paneContentEl.innerHTML =
        '<div class="split">' +
          '<div class="pane"><div class="pane-hdr"><span>Frameless QBE IL</span><span>register-passing</span></div>' +
          '<div class="code-scroll">' + renderCodeLines(v.frameless_qbe_il, 'qbe', 1) + '</div></div>' +
          '<div class="pane"><div class="pane-hdr"><span>Frameless ASM (' + esc(v.arch) + ')</span><span>' +
          fmtBytes(v.frameless_bytes) + '</span></div>' +
          '<div class="code-scroll">' + renderCodeLines(v.frameless_asm, 'asm', 1) + '</div></div>' +
        '</div>'
    } else if (this.state.tab === 'src-hir') {
      const srcHtml = v.source
        ? renderCodeLines(v.source, 'py', v.source_lineno || 1)
        : '<div class="empty-state">Source unavailable (dynamic code)</div>'
      this.paneContentEl.innerHTML =
        '<div class="split">' +
          '<div class="pane"><div class="pane-hdr"><span>Python Source &amp; Bytecode</span><span>' +
          esc(v.filename) + ':' + v.lineno + '</span></div>' +
          '<div class="code-scroll">' +
            '<details class="sec-details" open><summary>Python Source</summary>' + srcHtml + '</details>' +
            '<details class="sec-details" open><summary>CPython Bytecode</summary>' +
            renderCodeLines(v.bytecode, 'bc', 1) + '</details>' +
          '</div></div>' +
          '<div class="pane"><div class="pane-hdr"><span>HIR (post-passes)</span><span>' +
          v.typed + ' typed / ' + v.generic + ' generic</span></div>' +
          '<div class="code-scroll">' + renderCodeLines(v.hir, 'hir', 1) + '</div></div>' +
        '</div>'
    } else if (this.state.tab === 'hir') {
      this.paneContentEl.innerHTML =
        '<div class="pane"><div class="pane-hdr"><span>HIR (post-passes)</span><span>' +
        v.typed + ' typed / ' + v.generic + ' generic</span></div>' +
        '<div class="code-scroll">' + renderCodeLines(v.hir, 'hir', 1) + '</div></div>'
    }

    this.state.pinnedKey = null
  }

  /** @returns {void} */
  renderTimeline() {
    if (!this.events.length) {
      this.timelineWrapEl.style.display = 'none'
      return
    }

    const maxT = Math.max(1, ...this.events.map(e => e.t_rel_ms || 0))
    const bars = this.events.map((e, idx) => {
      const left = ((e.t_rel_ms || 0) / maxT) * 97.5
      const w = Math.max(0.5, Math.min(8, ((e.compile_ms || 0.2) / maxT) * 100))

      let cls = 'tl-opt'
      if (e.kind === 'failed') {
        cls = 'tl-fail'
      } else if (e.kind === 'deopt_snapshot') {
        cls = 'tl-deopt'
      } else if (e.from_vault) {
        cls = 'tl-vault'
      } else if (e.tier === 'first') {
        cls = 'tl-first'
      }

      const tip = '#' + e.seq + ' +' + e.t_rel_ms.toFixed(2) + 'ms ' + e.kind + ' ' +
        e.qualname + ' (' + (e.tier || e.reason || 'snap') + ', ' +
        fmtBytes(e.code_bytes) + ', ' + (e.compile_ms || 0).toFixed(2) + 'ms)'

      return '<div class="tl-bar ' + cls + '" data-ev="' + idx + '" title="' + esc(tip) +
        '" style="left:' + left.toFixed(2) + '%;width:' + w.toFixed(2) + '%"></div>'
    }).join('')

    this.timelineWrapEl.innerHTML =
      '<details class="timeline-box" open>' +
      '<summary><span>Timeline (' + this.events.length + ' events, ' + maxT.toFixed(1) + ' ms)</span>' +
      '<span class="badge b-opt">optimizing</span>' +
      '<span class="badge b-first">first</span>' +
      '<span class="badge b-vault">vault</span>' +
      '<span class="badge b-deopt">failed</span></summary>' +
      '<div class="tl-track" id="tl-track">' + bars + '</div>' +
      '<div class="tl-axis"><span>0.0 ms</span><span>' + (maxT / 2).toFixed(1) + ' ms</span>' +
      '<span>' + maxT.toFixed(1) + ' ms</span></div></details>'

    const track = requireElement('tl-track')
    track.addEventListener('click', ev => {
      const bar = closestElement(ev.target, '.tl-bar')
      if (!bar) {
        return
      }
      const e = this.events[Number(bar.dataset.ev)]
      if (!e) {
        return
      }
      const vIdx = this.views.findIndex(v => v.qualname === e.qualname && v.lineno === e.lineno)
      if (vIdx >= 0) {
        this.state.selected = vIdx
        if (this.state.tab === 'trace') {
          this.state.tab = 'qbe-asm'
        }
        this.renderTree()
        this.renderMain()
      } else {
        this.state.tab = 'trace'
        this.renderMain()
      }
    })
  }

  /** @returns {void} */
  applyHighlight(
    /** @type {string | null} */ key,
    /** @type {boolean} */ pinned,
  ) {
    const cls = pinned ? 'pin' : 'hi'
    for (const el of this.paneContentEl.querySelectorAll('.cl.' + cls)) {
      el.classList.remove(cls)
    }
    if (!key) {
      return
    }
    const escKey = CSS.escape(key)
    for (const el of this.paneContentEl.querySelectorAll('.cl[data-key="' + escKey + '"]')) {
      el.classList.add(cls)
    }
  }

  /** @returns {void} */
  bindSync() {
    this.paneContentEl.addEventListener('mouseover', ev => {
      const row = closestElement(ev.target, '.cl[data-key]')
      this.applyHighlight(row ? (row.dataset.key ?? null) : null, false)
    })

    this.paneContentEl.addEventListener('mouseleave', () => {
      this.applyHighlight(null, false)
    })

    this.paneContentEl.addEventListener('click', ev => {
      const row = closestElement(ev.target, '.cl[data-key]')
      if (!row) {
        return
      }

      const key = row.dataset.key ?? null
      this.state.pinnedKey = (this.state.pinnedKey === key) ? null : key
      this.applyHighlight(this.state.pinnedKey, true)

      if (this.state.pinnedKey) {
        const myPane = row.closest('.pane')
        const escKey = CSS.escape(this.state.pinnedKey)
        for (const p of this.paneContentEl.querySelectorAll('.pane')) {
          if (p === myPane) {
            continue
          }
          const match = p.querySelector('.cl[data-key="' + escKey + '"]')
          if (match) {
            match.scrollIntoView({behavior: 'smooth', block: 'center'})
          }
        }
      }
    })
  }

  /** @returns {void} */
  bindEvents() {
    this.searchInputEl.addEventListener('input', () => {
      this.state.query = this.searchInputEl.value.trim()
      this.renderTree()
    })

    this.filterRowEl.addEventListener('click', ev => {
      const p = closestElement(ev.target, '.pill')
      if (!p || !p.dataset.filter) {
        return
      }
      this.state.filter = p.dataset.filter
      for (const el of this.filterRowEl.querySelectorAll('.pill')) {
        if (el instanceof HTMLElement) {
          el.classList.toggle('active', el.dataset.filter === this.state.filter)
        }
      }
      this.renderTree()
    })

    this.fnTreeEl.addEventListener('click', ev => {
      const item = closestElement(ev.target, '.fn-item')
      if (!item) {
        return
      }
      this.state.selected = Number(item.dataset.idx)
      if (this.state.tab === 'trace') {
        this.state.tab = 'qbe-asm'
      }
      this.renderTree()
      this.renderMain()
    })

    this.tabsEl.addEventListener('click', ev => {
      const t = closestElement(ev.target, '.tab')
      if (t && t.dataset.tab) {
        this.state.tab = t.dataset.tab
        this.renderMain()
        return
      }
      if (ev.target instanceof HTMLElement && ev.target.id === 'btn-cold') {
        this.state.dimCold = !this.state.dimCold
        this.renderMain()
      }
    })

    this.fnHeaderEl.addEventListener('click', ev => {
      const gp = closestElement(ev.target, '.guard-pill')
      if (!gp || !gp.dataset.guard) {
        return
      }
      const gname = gp.dataset.guard
      if (this.state.tab !== 'hir' && this.state.tab !== 'src-hir') {
        this.state.tab = 'src-hir'
        this.renderMain()
      }

      for (const el of this.paneContentEl.querySelectorAll('.cl.pin')) {
        el.classList.remove('pin')
      }

      /** @type {Element | null} */ let first = null
      for (const el of this.paneContentEl.querySelectorAll('.cl')) {
        if ((el.textContent ?? '').includes(gname)) {
          el.classList.add('pin')
          if (!first) {
            first = el
          }
        }
      }
      if (first) {
        first.scrollIntoView({behavior: 'smooth', block: 'center'})
      }
    })

    this.paneContentEl.addEventListener('click', ev => {
      const tr = closestElement(ev.target, 'tr[data-qn]')
      if (!tr) {
        return
      }
      const qn = tr.dataset.qn
      const ln = Number(tr.dataset.ln)
      const vIdx = this.views.findIndex(v => v.qualname === qn && v.lineno === ln)
      if (vIdx >= 0) {
        this.state.selected = vIdx
        this.state.tab = 'qbe-asm'
        this.renderTree()
        this.renderMain()
      }
    })

    this.exportBtnEl.addEventListener('click', () => {
      const blob = new Blob([JSON.stringify(this.data, null, 2)], {type: 'application/json'})
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'paal-jit-report.json'
      a.click()
      setTimeout(() => {
        URL.revokeObjectURL(url)
      }, 1000)
    })

    this.bindSync()
  }

  /** @returns {void} */
  mount() {
    this.bindEvents()
    this.renderKpis()
    this.renderTimeline()
    this.renderTree()
    this.renderMain()
  }
}


////


/** @returns {void} */
function main() {
  const dataEl = document.getElementById('paal-viz-data')
  if (!dataEl || !dataEl.textContent) {
    throw new Error('Missing required element: #paal-viz-data')
  }
  /** @type {VizPayload} */ const data = JSON.parse(dataEl.textContent)
  const app = new VizApp(data)
  app.mount()
}

main()
