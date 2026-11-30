"""
Zero-dependency (`depless`) single-file static HTML generator for `paal.viz`.

Embeds `FunctionView` snapshots and optional `JitTrace` timeline events as inline JSON rendered by self-contained
HTML, CSS, and vanilla JavaScript — zero external URLs, CDNs, fonts, or runtime libraries.
"""
import html as _html
import json
import os
import pathlib
import typing as ta

from .capture import FunctionView
from .trace import JitTrace


##


def _safe_json_for_script(obj: ta.Any) -> str:
    raw = json.dumps(obj, separators=(',', ':'))
    return (
        raw
        .replace('</', '<\\/')
        .replace('<!--', '<\\!--')
        .replace('\u2028', '\\u2028')
        .replace('\u2029', '\\u2029')
    )


_CSS = """
:root {
  color-scheme: dark;
  --bg: #0d1117;
  --bg2: #161b22;
  --bg3: #1c222b;
  --border: #30363d;
  --text: #e6edf3;
  --muted: #8b949e;
  --accent: #58a6ff;
  --green: #3fb950;
  --amber: #d29922;
  --red: #f85149;
  --purple: #bc8cff;
  --cyan: #56d4dd;
  --cold-bg: rgba(88, 166, 255, 0.045);
  --hi-bg: rgba(210, 153, 34, 0.22);
  --hi-border: #d29922;
  --pin-bg: rgba(88, 166, 255, 0.24);
  --pin-border: #58a6ff;
  --mono: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --sans: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif;
}
* { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0; height: 100%;
  background: var(--bg); color: var(--text);
  font-family: var(--sans); font-size: 13px; line-height: 1.45;
}
.app { display: flex; flex-direction: column; height: 100vh; overflow: hidden; }
.topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 8px 14px; background: var(--bg2); border-bottom: 1px solid var(--border);
  flex-shrink: 0;
}
.brand { display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: 14px; }
.brand-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--green); }
.kpis { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.kpi {
  background: var(--bg3); border: 1px solid var(--border); border-radius: 6px;
  padding: 3px 9px; font-size: 11px; color: var(--muted);
}
.kpi b { color: var(--text); font-family: var(--mono); margin-left: 4px; }
.btn {
  background: var(--bg3); color: var(--text); border: 1px solid var(--border);
  border-radius: 6px; padding: 4px 10px; font-size: 11px; cursor: pointer;
}
.btn:hover { border-color: var(--accent); color: var(--accent); }
.btn.active { background: rgba(88, 166, 255, 0.16); border-color: var(--accent); color: var(--accent); }
.timeline-box {
  background: var(--bg2); border-bottom: 1px solid var(--border);
  padding: 6px 14px; flex-shrink: 0;
}
.timeline-box > summary {
  cursor: pointer; font-size: 11px; color: var(--muted); user-select: none;
  display: flex; align-items: center; gap: 10px;
}
.tl-track {
  position: relative; height: 28px; margin-top: 6px;
  background: var(--bg); border: 1px solid var(--border); border-radius: 5px;
  overflow: hidden;
}
.tl-bar {
  position: absolute; top: 4px; height: 18px; min-width: 4px; border-radius: 3px;
  cursor: pointer; opacity: 0.88; transition: opacity 0.1s, transform 0.1s;
}
.tl-bar:hover { opacity: 1; transform: scaleY(1.18); z-index: 5; }
.tl-opt { background: var(--green); }
.tl-first { background: var(--amber); }
.tl-vault { background: var(--purple); }
.tl-fail { background: var(--red); }
.tl-deopt { background: var(--cyan); }
.tl-axis {
  display: flex; justify-content: space-between; font-size: 10px;
  color: var(--muted); font-family: var(--mono); margin-top: 3px;
}
.workspace { display: flex; flex: 1; min-height: 0; overflow: hidden; }
.sidebar {
  width: 300px; min-width: 220px; max-width: 440px;
  background: var(--bg2); border-right: 1px solid var(--border);
  display: flex; flex-direction: column; overflow: hidden; flex-shrink: 0;
}
.side-controls {
  padding: 8px; border-bottom: 1px solid var(--border);
  display: flex; flex-direction: column; gap: 6px;
}
.search {
  width: 100%; background: var(--bg); color: var(--text);
  border: 1px solid var(--border); border-radius: 6px; padding: 5px 8px;
  font-size: 12px; outline: none;
}
.search:focus { border-color: var(--accent); }
.filter-row { display: flex; flex-wrap: wrap; gap: 4px; }
.pill {
  font-size: 10px; padding: 2px 7px; border-radius: 10px; cursor: pointer;
  background: var(--bg3); border: 1px solid var(--border); color: var(--muted);
}
.pill.active { background: rgba(88, 166, 255, 0.18); border-color: var(--accent); color: var(--accent); }
.tree { flex: 1; overflow-y: auto; padding: 6px; }
.mod-group { margin-bottom: 4px; }
.mod-group > summary {
  cursor: pointer; padding: 4px 6px; border-radius: 5px; font-size: 11px;
  font-weight: 600; color: var(--muted); user-select: none;
  display: flex; align-items: center; justify-content: space-between;
}
.mod-group > summary:hover { background: var(--bg3); color: var(--text); }
.fn-item {
  display: flex; align-items: center; justify-content: space-between; gap: 6px;
  padding: 4px 8px 4px 16px; margin: 1px 0; border-radius: 5px; cursor: pointer;
  font-family: var(--mono); font-size: 11px; color: var(--text);
}
.fn-item:hover { background: var(--bg3); }
.fn-item.selected { background: rgba(88, 166, 255, 0.18); color: #fff; }
.fn-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fn-badges { display: flex; gap: 3px; flex-shrink: 0; }
.badge {
  display: inline-block; padding: 1px 5px; border-radius: 4px;
  font-size: 10px; font-family: var(--mono); font-weight: 600;
}
.b-opt { background: rgba(63, 185, 80, 0.18); color: var(--green); }
.b-first { background: rgba(210, 153, 34, 0.2); color: var(--amber); }
.b-fl { background: rgba(86, 212, 221, 0.18); color: var(--cyan); }
.b-vault { background: rgba(188, 140, 255, 0.2); color: var(--purple); }
.b-deopt { background: rgba(248, 81, 73, 0.2); color: var(--red); }
.b-loop { background: rgba(88, 166, 255, 0.16); color: var(--accent); }
.b-muted { background: var(--bg3); color: var(--muted); }
.main { flex: 1; display: flex; flex-direction: column; min-width: 0; overflow: hidden; }
.fn-header {
  padding: 10px 14px; background: var(--bg2); border-bottom: 1px solid var(--border);
  flex-shrink: 0;
}
.fn-title-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.fn-title { font-family: var(--mono); font-size: 15px; font-weight: 700; color: #fff; }
.fn-loc { font-family: var(--mono); font-size: 11px; color: var(--muted); margin-top: 2px; }
.meta-details { margin-top: 8px; }
.meta-details > summary { cursor: pointer; font-size: 11px; color: var(--muted); user-select: none; }
.meta-grid {
  display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; align-items: center;
}
.guard-pill {
  cursor: pointer; background: rgba(210, 153, 34, 0.13); border: 1px solid rgba(210, 153, 34, 0.35);
  color: var(--amber); border-radius: 5px; padding: 1px 6px; font-family: var(--mono); font-size: 10px;
}
.guard-pill:hover { border-color: var(--amber); }
.tabs {
  display: flex; align-items: center; justify-content: space-between;
  padding: 0 14px; background: var(--bg2); border-bottom: 1px solid var(--border);
  flex-shrink: 0; gap: 8px;
}
.tab-list { display: flex; gap: 2px; }
.tab {
  padding: 7px 12px; font-size: 12px; color: var(--muted); cursor: pointer;
  border-bottom: 2px solid transparent; user-select: none;
}
.tab:hover { color: var(--text); }
.tab.active { color: var(--accent); border-bottom-color: var(--accent); font-weight: 600; }
.tab-actions { display: flex; gap: 6px; align-items: center; }
.content { flex: 1; min-height: 0; overflow: hidden; display: flex; }
.split { display: flex; flex: 1; min-width: 0; height: 100%; }
.pane {
  flex: 1; min-width: 0; display: flex; flex-direction: column; height: 100%;
  border-right: 1px solid var(--border);
}
.pane:last-child { border-right: none; }
.pane-hdr {
  padding: 5px 10px; background: var(--bg3); border-bottom: 1px solid var(--border);
  font-size: 11px; font-weight: 600; color: var(--muted);
  display: flex; justify-content: space-between; align-items: center; flex-shrink: 0;
}
.code-scroll, .tree, .tbl-wrap {
  scrollbar-color: var(--border) var(--bg);
  scrollbar-width: thin;
}
.code-scroll {
  flex: 1; overflow: auto; font-family: var(--mono); font-size: 12px;
  line-height: 1.48; padding: 6px 0; tab-size: 4;
}
.cl {
  display: flex; padding: 0 10px 0 0; white-space: pre; cursor: default;
  border-left: 2px solid transparent;
}
.cl.has-tag { cursor: pointer; }
.cl:hover { background: rgba(255, 255, 255, 0.035); }
.cl.cold { background: var(--cold-bg); }
.hide-cold .cl.cold { opacity: 0.32; }
.cl.hi { background: var(--hi-bg); border-left-color: var(--hi-border); }
.cl.pin { background: var(--pin-bg); border-left-color: var(--pin-border); }
.ln {
  width: 44px; flex-shrink: 0; text-align: right; padding-right: 10px;
  color: #57606a; user-select: none;
}
.tx { flex: 1; min-width: 0; }
.tok-kw { color: #ff7b72; }
.tok-op { color: #79c0ff; }
.tok-lbl { color: #d2a8ff; font-weight: 600; }
.tok-lbl-cold { color: #8b949e; font-style: italic; }
.tok-tmp { color: #a5d6ff; }
.tok-reg { color: #ffa657; }
.tok-sym { color: #7ee787; }
.tok-num { color: #79c0ff; }
.tok-cmt { color: #6e7681; }
.tok-guard { color: #e3b341; font-weight: 600; }
.tok-leave { color: #ff7b72; font-weight: 600; }
.tok-ty { color: #56d4dd; }
.tok-str { color: #a5d6ff; }
.empty-state {
  flex: 1; display: flex; align-items: center; justify-content: center;
  color: var(--muted); font-size: 13px; padding: 24px; text-align: center;
}
.tbl-wrap { flex: 1; overflow: auto; padding: 10px 14px; }
table.ev-tbl { width: 100%; border-collapse: collapse; font-family: var(--mono); font-size: 11px; }
table.ev-tbl th, table.ev-tbl td {
  padding: 5px 8px; border-bottom: 1px solid var(--border); text-align: left;
}
table.ev-tbl th { color: var(--muted); position: sticky; top: 0; background: var(--bg2); }
table.ev-tbl tr:hover td { background: var(--bg3); cursor: pointer; }
.sec-details { border-bottom: 1px solid var(--border); }
.sec-details > summary {
  padding: 5px 10px; background: var(--bg3); font-size: 11px; font-weight: 600;
  color: var(--muted); cursor: pointer; user-select: none;
}
"""


_JS = r"""
(function() {
  const DATA = JSON.parse(document.getElementById('paal-viz-data').textContent);
  const views = DATA.views || [];
  const trace = DATA.trace || null;
  const events = (trace && trace.events) ? trace.events : [];

  const initHash = new URLSearchParams((location.hash || '').replace(/^#/, ''));
  const initFn = initHash.has('fn') ? Number(initHash.get('fn')) : 0;
  const state = {
    selected: views.length > 0 ? Math.max(0, Math.min(views.length - 1, Number.isFinite(initFn) ? initFn : 0)) : -1,
    tab: initHash.get('tab') || (views.length > 0 ? 'qbe-asm' : 'trace'),
    filter: 'all',
    query: '',
    dimCold: false,
    pinnedKey: null,
  };

  function esc(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function highlightTokens(raw, re, pick) {
    let out = '';
    let last = 0;
    re.lastIndex = 0;
    let m;
    while ((m = re.exec(raw)) !== null) {
      if (m.index > last) out += esc(raw.slice(last, m.index));
      const rendered = pick(m);
      out += rendered !== null ? rendered : esc(m[0]);
      last = re.lastIndex;
      if (m[0].length === 0) re.lastIndex++;
    }
    if (last < raw.length) out += esc(raw.slice(last));
    return out;
  }

  function tok(cls, text) {
    return '<span class="' + cls + '">' + esc(text) + '</span>';
  }

  function fmtBytes(n) {
    if (!n) return '0 B';
    if (n < 1024) return n + ' B';
    return (n / 1024).toFixed(1) + ' KB';
  }

  function extractTags(line) {
    const tags = [];
    const hm = line.match(/(?:#|\/\/)\s*(hir\s+\S+(?:\s+\S+)?\s+#\d+)/);
    if (hm) tags.push('hir:' + hm[1]);
    const bm = line.match(/(?:#|\/\/)\s*(\d+)\s+[A-Z0-9_]+/);
    if (bm) tags.push('bc:' + bm[1]);
    return tags;
  }

  const QBE_RE = new RegExp(
    '(#.*$)' +
    '|(@[A-Za-z0-9_.$]+)' +
    '|(%[A-Za-z0-9_.$]+)' +
    '|(\\$[A-Za-z0-9_.$]+)' +
    '|\\b(function|export|jmp|jnz|ret|hlt|call|phi|load[a-z]*|store[a-z]*|alloc\\d+' +
    '|add|sub|mul|u?div|u?rem|and|or|xor|shl|shr|sar|copy|ext[a-z]+|trunc[a-z]*' +
    '|swtof|uwtof|sltof|ultof|stosi|stoui|dtosi|dtoui|cast|c(?:eq|ne|[su]?[lg][te]|o|uo)[a-z])\\b' +
    '|(-?\\b(?:0x[0-9a-fA-F]+|\\d+)\\b)',
    'g'
  );

  function colorQbe(line) {
    const trimmed = line.trim();
    if (trimmed.startsWith('#')) return tok('tok-cmt', line);
    if (trimmed.startsWith('@')) {
      return tok(trimmed.endsWith('.cold') ? 'tok-lbl-cold' : 'tok-lbl', line);
    }
    return highlightTokens(line, QBE_RE, m => {
      if (m[1]) return tok('tok-cmt', m[1]);
      if (m[2]) return tok(m[2].endsWith('.cold') ? 'tok-lbl-cold' : 'tok-lbl', m[2]);
      if (m[3]) return tok('tok-tmp', m[3]);
      if (m[4]) return tok('tok-sym', m[4]);
      if (m[5]) return tok('tok-op', m[5]);
      if (m[6]) return tok('tok-num', m[6]);
      return null;
    });
  }

  const ASM_REST_RE = new RegExp(
    '(\\/\\/.*$|#(?:\\s.*|$))' +
    '|(\\.L[A-Za-z0-9_.$]+)' +
    '|(%[a-z][a-z0-9]*)' +
    '|\\b([xwdqvs]\\d{1,2}|sp|lr|fp|xzr|wzr)\\b' +
    '|([#$]-?(?:0x[0-9a-fA-F]+|\\d+)|-?\\b(?:0x[0-9a-fA-F]+|\\d+)\\b)',
    'g'
  );

  function colorAsm(line) {
    const trimmed = line.trim();
    if (trimmed.startsWith('#') || trimmed.startsWith('//')) {
      return tok('tok-cmt', line);
    }
    if (/^\.?[A-Za-z0-9_.$]+:$/.test(trimmed)) {
      return tok('tok-lbl', line);
    }
    const m = line.match(/^(\s*)(\.?[a-z][a-z0-9_.]*)(\s+.*)?$/i);
    if (!m) return esc(line);
    const opCls = m[2].startsWith('.') ? 'tok-kw' : 'tok-op';
    const rest = m[3] ? highlightTokens(m[3], ASM_REST_RE, r => {
      if (r[1]) return tok('tok-cmt', r[1]);
      if (r[2]) return tok('tok-lbl', r[2]);
      if (r[3]) return tok('tok-reg', r[3]);
      if (r[4]) return tok('tok-reg', r[4]);
      if (r[5]) return tok('tok-num', r[5]);
      return null;
    }) : '';
    return esc(m[1]) + tok(opCls, m[2]) + rest;
  }

  const HIR_RE = new RegExp(
    '(;.*$)' +
    '|(^[ \\t]*[A-Za-z0-9_]+:)' +
    '|(<[^>\\n]+>)' +
    '|\\b(Guard[A-Za-z0-9_]*|Check[A-Za-z0-9_]*)\\b' +
    '|\\b(leave|raise|return|branch|jump|for_iter|yield|send|dispatch)\\b' +
    '|(@\\d+)' +
    '|\\b(v\\d+)(:[a-z_]+)?\\b',
    'g'
  );

  function colorHir(line) {
    return highlightTokens(line, HIR_RE, m => {
      if (m[1]) return tok('tok-cmt', m[1]);
      if (m[2]) return tok('tok-lbl', m[2]);
      if (m[3]) return tok('tok-ty', m[3]);
      if (m[4]) return tok('tok-guard', m[4]);
      if (m[5]) return tok('tok-leave', m[5]);
      if (m[6]) return tok('tok-num', m[6]);
      if (m[7]) return tok('tok-tmp', m[7]) + (m[8] ? tok('tok-ty', m[8]) : '');
      return null;
    });
  }

  const PY_RE = new RegExp(
    '(#.*$)' +
    '|((?:[rRbBuUfF]{0,2})(?:\'(?:\\\\.|[^\'\\\\])*\'|"(?:\\\\.|[^"\\\\])*"))' +
    '|\\b(def|class|return|if|elif|else|for|while|in|not|and|or|is|None|True|False' +
    '|try|except|finally|with|as|yield|await|async|raise|pass|break|continue|lambda|import|from)\\b' +
    '|\\b(0x[0-9a-fA-F]+|\\d+(?:\\.\\d+)?)\\b',
    'g'
  );

  function colorPy(line) {
    return highlightTokens(line, PY_RE, m => {
      if (m[1]) return tok('tok-cmt', m[1]);
      if (m[2]) return tok('tok-str', m[2]);
      if (m[3]) return tok('tok-kw', m[3]);
      if (m[4]) return tok('tok-num', m[4]);
      return null;
    });
  }

  const BC_RE = /(>>)|\b([A-Z][A-Z0-9_]{2,})\b/g;

  function colorBc(line) {
    return highlightTokens(line, BC_RE, m => {
      if (m[1]) return tok('tok-guard', m[1]);
      if (m[2]) return tok('tok-op', m[2]);
      return null;
    });
  }

  function renderCodeLines(text, mode, startLine) {
    const lines = text ? text.split('\n') : [];
    if (lines.length && lines[lines.length - 1] === '') lines.pop();
    let inCold = false;
    let curHirTag = '';
    const html = [];
    for (let i = 0; i < lines.length; i++) {
      const raw = lines[i];
      const trimmed = raw.trim();
      if (mode === 'qbe' && trimmed.startsWith('@')) {
        inCold = trimmed.endsWith('.cold');
      }
      const tags = extractTags(raw);
      if (tags.length) {
        const ht = tags.find(t => t.startsWith('hir:'));
        if (ht) curHirTag = ht;
      }
      let key = '';
      if (mode === 'qbe' || mode === 'asm') {
        if (tags.length) {
          key = tags[0];
        } else if (mode === 'qbe' && trimmed.startsWith('@')) {
          key = 'qlbl:' + trimmed.slice(1);
        } else if (mode === 'asm' && /^\.L[A-Za-z0-9_.$]+:$/.test(trimmed)) {
          key = 'albl:' + trimmed.slice(0, -1);
        } else if (curHirTag) {
          key = curHirTag;
        }
      } else if (mode === 'hir') {
        const om = raw.match(/@(\d+)/);
        if (om) key = 'bc:' + om[1];
      } else if (mode === 'bc') {
        const bm = raw.match(/^\s*\d*\s*(?:>>)?\s*(\d+)\s+[A-Z]/);
        if (bm) key = 'bc:' + bm[1];
      }
      let colored = esc(raw);
      if (mode === 'qbe') colored = colorQbe(raw);
      else if (mode === 'asm') colored = colorAsm(raw);
      else if (mode === 'hir') colored = colorHir(raw);
      else if (mode === 'py') colored = colorPy(raw);
      else if (mode === 'bc') colored = colorBc(raw);

      const cls = ['cl'];
      if (inCold) cls.push('cold');
      if (key) cls.push('has-tag');
      const ln = (startLine || 1) + i;
      const attr = key ? ' data-key="' + esc(key) + '"' : '';
      html.push(
        '<div class="' + cls.join(' ') + '"' + attr + '>' +
        '<span class="ln">' + ln + '</span>' +
        '<span class="tx">' + colored + '</span></div>'
      );
    }
    return html.join('');
  }

  function applyHighlight(key, pinned) {
    const root = document.getElementById('pane-content');
    if (!root) return;
    const cls = pinned ? 'pin' : 'hi';
    root.querySelectorAll('.cl.' + cls).forEach(el => el.classList.remove(cls));
    if (!key) return;
    const escKey = CSS.escape(key);
    root.querySelectorAll('.cl[data-key="' + escKey + '"]').forEach(el => el.classList.add(cls));
  }

  function bindSync(container) {
    container.addEventListener('mouseover', ev => {
      const row = ev.target.closest('.cl[data-key]');
      applyHighlight(row ? row.dataset.key : null, false);
    });
    container.addEventListener('mouseleave', () => applyHighlight(null, false));
    container.addEventListener('click', ev => {
      const row = ev.target.closest('.cl[data-key]');
      if (!row) return;
      const key = row.dataset.key;
      state.pinnedKey = (state.pinnedKey === key) ? null : key;
      applyHighlight(state.pinnedKey, true);
      if (state.pinnedKey) {
        const myPane = row.closest('.pane');
        const escKey = CSS.escape(state.pinnedKey);
        container.querySelectorAll('.pane').forEach(p => {
          if (p === myPane) return;
          const match = p.querySelector('.cl[data-key="' + escKey + '"]');
          if (match) match.scrollIntoView({ behavior: 'smooth', block: 'center' });
        });
      }
    });
  }

  function renderKpis() {
    const totalBytes = views.reduce((a, v) => a + (v.code_bytes || 0), 0);
    const flCount = views.filter(v => v.frameless_bytes > 0 || v.frameless_qbe_il).length;
    const typed = views.reduce((a, v) => a + (v.typed || 0), 0);
    const gen = views.reduce((a, v) => a + (v.generic || 0), 0);
    const ratio = (typed + gen) > 0 ? Math.round((typed * 100) / (typed + gen)) + '%' : '-';
    const deopts = views.reduce((a, v) => a + (v.deopts || 0), 0);
    const compMs = events.length
      ? events.reduce((a, e) => a + (e.compile_ms || 0), 0)
      : views.reduce((a, v) => a + (v.compile_ms || 0), 0);
    const arch = (views[0] && views[0].arch) || (trace && trace.meta && trace.meta.arch) || '';
    const el = document.getElementById('kpis');
    el.innerHTML = [
      '<span class="kpi">arch<b>' + esc(arch || 'n/a') + '</b></span>',
      '<span class="kpi">funcs<b>' + views.length + '</b></span>',
      '<span class="kpi">code<b>' + fmtBytes(totalBytes) + '</b></span>',
      '<span class="kpi">frameless<b>' + flCount + '</b></span>',
      '<span class="kpi">typed<b>' + ratio + '</b></span>',
      '<span class="kpi">compile<b>' + compMs.toFixed(1) + 'ms</b></span>',
      '<span class="kpi">deopts<b>' + deopts + '</b></span>',
    ].join('');
  }

  function renderTimeline() {
    const box = document.getElementById('timeline-wrap');
    if (!events.length) {
      box.style.display = 'none';
      return;
    }
    const maxT = Math.max(1, ...events.map(e => e.t_rel_ms || 0));
    const bars = events.map((e, idx) => {
      const left = ((e.t_rel_ms || 0) / maxT) * 97.5;
      const w = Math.max(0.5, Math.min(8, ((e.compile_ms || 0.2) / maxT) * 100));
      let cls = 'tl-opt';
      if (e.kind === 'failed') cls = 'tl-fail';
      else if (e.kind === 'deopt_snapshot') cls = 'tl-deopt';
      else if (e.from_vault) cls = 'tl-vault';
      else if (e.tier === 'first') cls = 'tl-first';
      const tip = '#' + e.seq + ' +' + e.t_rel_ms.toFixed(2) + 'ms ' + e.kind + ' ' +
        e.qualname + ' (' + (e.tier || e.reason || 'snap') + ', ' +
        fmtBytes(e.code_bytes) + ', ' + (e.compile_ms || 0).toFixed(2) + 'ms)';
      return '<div class="tl-bar ' + cls + '" data-ev="' + idx + '" title="' + esc(tip) +
        '" style="left:' + left.toFixed(2) + '%;width:' + w.toFixed(2) + '%"></div>';
    }).join('');
    box.innerHTML =
      '<details class="timeline-box" open>' +
      '<summary><span>Timeline (' + events.length + ' events, ' + maxT.toFixed(1) + ' ms)</span>' +
      '<span class="badge b-opt">optimizing</span>' +
      '<span class="badge b-first">first</span>' +
      '<span class="badge b-vault">vault</span>' +
      '<span class="badge b-deopt">failed</span></summary>' +
      '<div class="tl-track" id="tl-track">' + bars + '</div>' +
      '<div class="tl-axis"><span>0.0 ms</span><span>' + (maxT / 2).toFixed(1) + ' ms</span>' +
      '<span>' + maxT.toFixed(1) + ' ms</span></div></details>';
    const track = document.getElementById('tl-track');
    track.addEventListener('click', ev => {
      const bar = ev.target.closest('.tl-bar');
      if (!bar) return;
      const e = events[Number(bar.dataset.ev)];
      const vIdx = views.findIndex(v => v.qualname === e.qualname && v.lineno === e.lineno);
      if (vIdx >= 0) {
        state.selected = vIdx;
        if (state.tab === 'trace') state.tab = 'qbe-asm';
        renderTree();
        renderMain();
      } else {
        state.tab = 'trace';
        renderMain();
      }
    });
  }

  function matchesFilter(v) {
    if (state.filter === 'frameless' && !(v.frameless_bytes > 0 || v.frameless_qbe_il)) return false;
    if (state.filter === 'deopts' && !(v.deopts > 0)) return false;
    if (state.filter === 'vault' && !v.from_vault) return false;
    if (state.filter === 'loops' && !v.has_loop) return false;
    if (state.query) {
      const q = state.query.toLowerCase();
      const hay = (v.qualname + ' ' + v.module + ' ' + v.filename).toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  }

  function renderTree() {
    const el = document.getElementById('fn-tree');
    const groups = new Map();
    views.forEach((v, idx) => {
      if (!matchesFilter(v)) return;
      const mod = v.module || '<unknown>';
      if (!groups.has(mod)) groups.set(mod, []);
      groups.get(mod).push({ v, idx });
    });
    if (!groups.size) {
      el.innerHTML = '<div class="empty-state">No matching functions.</div>';
      return;
    }
    const parts = [];
    for (const [mod, items] of groups.entries()) {
      parts.push('<details class="mod-group" open><summary><span>' + esc(mod) +
        '</span><span class="badge b-muted">' + items.length + '</span></summary>');
      for (const { v, idx } of items) {
        const sel = idx === state.selected ? ' selected' : '';
        const badges = [];
        if (v.from_vault) badges.push('<span class="badge b-vault">V</span>');
        if (v.frameless_bytes > 0 || v.frameless_qbe_il) badges.push('<span class="badge b-fl">FL</span>');
        if (v.deopts > 0) badges.push('<span class="badge b-deopt">' + v.deopts + 'd</span>');
        badges.push('<span class="badge ' + (v.tier === 'optimizing' ? 'b-opt' : 'b-first') + '">' +
          fmtBytes(v.code_bytes) + '</span>');
        parts.push('<div class="fn-item' + sel + '" data-idx="' + idx + '">' +
          '<span class="fn-name" title="' + esc(v.qualname) + '">' + esc(v.qualname) + '</span>' +
          '<span class="fn-badges">' + badges.join('') + '</span></div>');
      }
      parts.push('</details>');
    }
    el.innerHTML = parts.join('');
  }

  function renderTraceTable() {
    if (!events.length) {
      return '<div class="empty-state">No trace events captured in this report.</div>';
    }
    const rows = events.map(e => (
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
    )).join('');
    return '<div class="tbl-wrap"><table class="ev-tbl"><thead><tr>' +
      '<th>#</th><th>Time</th><th>Kind</th><th>Tier</th><th>Function</th>' +
      '<th>Code</th><th>Compile</th><th>Deopts</th><th>Reason</th></tr></thead>' +
      '<tbody>' + rows + '</tbody></table></div>';
  }

  function renderMain() {
    const hdr = document.getElementById('fn-header');
    const tabsEl = document.getElementById('tabs');
    const content = document.getElementById('pane-content');
    const v = views[state.selected];

    if (!v && state.tab !== 'trace') {
      hdr.innerHTML = '<div class="fn-title">No function selected</div>';
      tabsEl.innerHTML = '';
      content.innerHTML = '<div class="empty-state">Select a function or open Trace Events.</div>';
      return;
    }

    if (v) {
      const badges = [
        '<span class="badge ' + (v.tier === 'optimizing' ? 'b-opt' : 'b-first') + '">' +
          esc(v.tier || 'offline') + '</span>',
        '<span class="badge b-muted">' + esc(v.arch) + '</span>',
        '<span class="badge b-muted">' + fmtBytes(v.code_bytes) + '</span>',
      ];
      if (v.frameless_bytes > 0 || v.frameless_qbe_il) {
        badges.push('<span class="badge b-fl">frameless ' + fmtBytes(v.frameless_bytes) + '</span>');
      }
      if (v.from_vault) badges.push('<span class="badge b-vault">vault</span>');
      if (v.has_loop) badges.push('<span class="badge b-loop">loop</span>');
      if (v.deopts > 0) badges.push('<span class="badge b-deopt">deopts: ' + v.deopts + '</span>');

      const guardPills = Object.entries(v.guards || {}).map(([g, n]) => (
        '<span class="guard-pill" data-guard="' + esc(g) + '">' + esc(g) + ' &times;' + n + '</span>'
      )).join('');
      const deoptPills = Object.entries(v.deopt_sites || {}).map(([off, n]) => (
        '<span class="badge b-deopt">@' + esc(off) + ': ' + n + '</span>'
      )).join('');

      hdr.innerHTML =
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
        '</div></details>';
    }

    const tabDefs = [];
    if (v) {
      tabDefs.push(['qbe-asm', 'QBE IL &harr; Native ASM']);
      tabDefs.push(['src-hir', 'Source / Bytecode &harr; HIR']);
      if (v.frameless_qbe_il) tabDefs.push(['fl-asm', 'Frameless QBE &harr; ASM']);
      tabDefs.push(['hir', 'Full HIR']);
    }
    if (events.length) tabDefs.push(['trace', 'Trace Events (' + events.length + ')']);
    if (!tabDefs.some(([id]) => id === state.tab) && tabDefs.length) {
      state.tab = tabDefs[0][0];
    }

    tabsEl.innerHTML =
      '<div class="tab-list">' + tabDefs.map(([id, label]) => (
        '<div class="tab' + (id === state.tab ? ' active' : '') + '" data-tab="' + id + '">' + label + '</div>'
      )).join('') + '</div>' +
      '<div class="tab-actions">' +
        '<button class="btn' + (state.dimCold ? ' active' : '') + '" id="btn-cold">Dim .cold</button>' +
      '</div>';

    content.className = 'content' + (state.dimCold ? ' hide-cold' : '');
    if (state.tab === 'trace') {
      content.innerHTML = renderTraceTable();
      return;
    }
    if (v.error) {
      content.innerHTML = '<div class="empty-state">Capture error: ' + esc(v.error) + '</div>';
      return;
    }

    if (state.tab === 'qbe-asm') {
      const qCount = (v.qbe_blocks || []).length;
      const aCount = (v.asm_blocks || []).length;
      content.innerHTML =
        '<div class="split">' +
          '<div class="pane"><div class="pane-hdr"><span>QBE IL</span><span>' + qCount + ' blocks</span></div>' +
          '<div class="code-scroll">' + renderCodeLines(v.qbe_il, 'qbe', 1) + '</div></div>' +
          '<div class="pane"><div class="pane-hdr"><span>Native ASM (' + esc(v.arch) + ')</span><span>' +
          aCount + ' blocks &middot; ' + fmtBytes(v.code_bytes) + '</span></div>' +
          '<div class="code-scroll">' + renderCodeLines(v.asm, 'asm', 1) + '</div></div>' +
        '</div>';
    } else if (state.tab === 'fl-asm') {
      content.innerHTML =
        '<div class="split">' +
          '<div class="pane"><div class="pane-hdr"><span>Frameless QBE IL</span><span>register-passing</span></div>' +
          '<div class="code-scroll">' + renderCodeLines(v.frameless_qbe_il, 'qbe', 1) + '</div></div>' +
          '<div class="pane"><div class="pane-hdr"><span>Frameless ASM (' + esc(v.arch) + ')</span><span>' +
          fmtBytes(v.frameless_bytes) + '</span></div>' +
          '<div class="code-scroll">' + renderCodeLines(v.frameless_asm, 'asm', 1) + '</div></div>' +
        '</div>';
    } else if (state.tab === 'src-hir') {
      const srcHtml = v.source
        ? renderCodeLines(v.source, 'py', v.source_lineno || 1)
        : '<div class="empty-state">Source unavailable (dynamic code)</div>';
      content.innerHTML =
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
        '</div>';
    } else if (state.tab === 'hir') {
      content.innerHTML =
        '<div class="pane"><div class="pane-hdr"><span>HIR (post-passes)</span><span>' +
        v.typed + ' typed / ' + v.generic + ' generic</span></div>' +
        '<div class="code-scroll">' + renderCodeLines(v.hir, 'hir', 1) + '</div></div>';
    }
    state.pinnedKey = null;
  }

  document.getElementById('search-input').addEventListener('input', ev => {
    state.query = ev.target.value.trim();
    renderTree();
  });
  document.getElementById('filter-row').addEventListener('click', ev => {
    const p = ev.target.closest('.pill');
    if (!p) return;
    state.filter = p.dataset.filter;
    document.querySelectorAll('#filter-row .pill').forEach(el => {
      el.classList.toggle('active', el.dataset.filter === state.filter);
    });
    renderTree();
  });
  document.getElementById('fn-tree').addEventListener('click', ev => {
    const item = ev.target.closest('.fn-item');
    if (!item) return;
    state.selected = Number(item.dataset.idx);
    if (state.tab === 'trace') state.tab = 'qbe-asm';
    renderTree();
    renderMain();
  });
  document.getElementById('tabs').addEventListener('click', ev => {
    const t = ev.target.closest('.tab');
    if (t) {
      state.tab = t.dataset.tab;
      renderMain();
      return;
    }
    if (ev.target.id === 'btn-cold') {
      state.dimCold = !state.dimCold;
      renderMain();
    }
  });
  document.getElementById('fn-header').addEventListener('click', ev => {
    const gp = ev.target.closest('.guard-pill');
    if (!gp) return;
    const gname = gp.dataset.guard;
    if (state.tab !== 'hir' && state.tab !== 'src-hir') {
      state.tab = 'src-hir';
      renderMain();
    }
    const root = document.getElementById('pane-content');
    root.querySelectorAll('.cl.pin').forEach(el => el.classList.remove('pin'));
    let first = null;
    root.querySelectorAll('.cl').forEach(el => {
      if (el.textContent.includes(gname)) {
        el.classList.add('pin');
        if (!first) first = el;
      }
    });
    if (first) first.scrollIntoView({ behavior: 'smooth', block: 'center' });
  });
  document.getElementById('pane-content').addEventListener('click', ev => {
    const tr = ev.target.closest('tr[data-qn]');
    if (!tr) return;
    const qn = tr.dataset.qn;
    const ln = Number(tr.dataset.ln);
    const vIdx = views.findIndex(v => v.qualname === qn && v.lineno === ln);
    if (vIdx >= 0) {
      state.selected = vIdx;
      state.tab = 'qbe-asm';
      renderTree();
      renderMain();
    }
  });
  document.getElementById('btn-export').addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(DATA, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'paal-jit-report.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  bindSync(document.getElementById('pane-content'));

  renderKpis();
  renderTimeline();
  renderTree();
  renderMain();
})();
"""


def render_html(
        views: ta.Sequence[FunctionView] = (),
        *,
        trace: JitTrace | None = None,
        title: str = 'paal JIT Inspector',
) -> str:
    """Render a self-contained, zero-dependency static HTML report for `views` and optional `trace`."""

    payload = {
        'title': title,
        'views': [v.to_dict() for v in views],
        'trace': trace.to_dict() if trace is not None else None,
    }
    safe_title = _html.escape(title)
    safe_json = _safe_json_for_script(payload)
    return (
        '<!DOCTYPE html>\n'
        '<html lang="en">\n'
        '<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<title>{safe_title}</title>\n'
        f'<style>{_CSS}</style>\n'
        '</head>\n'
        '<body>\n'
        '<div class="app">\n'
        '  <div class="topbar">\n'
        f'    <div class="brand"><span class="brand-dot"></span><span>{safe_title}</span></div>\n'
        '    <div class="kpis" id="kpis"></div>\n'
        '    <div><button class="btn" id="btn-export">Export JSON</button></div>\n'
        '  </div>\n'
        '  <div id="timeline-wrap"></div>\n'
        '  <div class="workspace">\n'
        '    <aside class="sidebar">\n'
        '      <div class="side-controls">\n'
        '        <input class="search" id="search-input" type="search" placeholder="Filter functions / modules...">\n'
        '        <div class="filter-row" id="filter-row">\n'
        '          <span class="pill active" data-filter="all">All</span>\n'
        '          <span class="pill" data-filter="frameless">Frameless</span>\n'
        '          <span class="pill" data-filter="deopts">Deopts</span>\n'
        '          <span class="pill" data-filter="vault">Vault</span>\n'
        '          <span class="pill" data-filter="loops">Loops</span>\n'
        '        </div>\n'
        '      </div>\n'
        '      <div class="tree" id="fn-tree"></div>\n'
        '    </aside>\n'
        '    <main class="main">\n'
        '      <div class="fn-header" id="fn-header"></div>\n'
        '      <div class="tabs" id="tabs"></div>\n'
        '      <div class="content" id="pane-content"></div>\n'
        '    </main>\n'
        '  </div>\n'
        '</div>\n'
        f'<script id="paal-viz-data" type="application/json">{safe_json}</script>\n'
        f'<script>{_JS}</script>\n'
        '</body>\n'
        '</html>\n'
    )


def write_report(
        path: str | os.PathLike[str],
        views: ta.Sequence[FunctionView] = (),
        *,
        trace: JitTrace | None = None,
        title: str = 'paal JIT Inspector',
) -> pathlib.Path:
    """Write a self-contained static HTML JIT report to `path`."""

    out = pathlib.Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(views, trace=trace, title=title), encoding='utf-8')
    return out
