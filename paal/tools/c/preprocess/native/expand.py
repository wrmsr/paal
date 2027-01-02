"""C11 §6.10.3 macro expander with hide-sets (blue-painting), `#` stringification, `##` pasting, and GNU varargs."""
import collections
import typing as ta

from .....utils import dataclasses as dc
from ...errors import PreprocessError
from ...errors import SourceLocation
from .pptok import PpKind
from .pptok import PpTok
from .pptok import tokenize_pp


##


@dc.dataclass(frozen=True, slots=True)
class MacroDef:
    name: str
    is_func: bool
    params: tuple[str, ...]
    variadic: bool
    va_name: str  # '__VA_ARGS__' or GNU named variadic param
    body: tuple[PpTok, ...]


def _stringify(toks: ta.Sequence[PpTok], line: int, space: bool) -> PpTok:
    # C11 6.10.3.2/2: insert `\` before `"` and `\` only inside string literals and character constants;
    # collapse any run of whitespace between tokens to a single space.
    parts: list[str] = []
    for idx, t in enumerate(toks):
        if idx > 0 and t.space:
            parts.append(' ')
        if t.kind in (PpKind.STRING, PpKind.CHAR):
            parts.append(t.text.replace('\\', '\\\\').replace('"', '\\"'))
        else:
            parts.append(t.text)
    escaped = ''.join(parts).strip()
    return PpTok(PpKind.STRING, f'"{escaped}"', line, space=space)


def _paste(lhs: PpTok, rhs: PpTok) -> list[PpTok]:
    combined = lhs.text + rhs.text
    if not combined:
        return []
    lexed = [t for t in tokenize_pp(combined, start_line=lhs.line) if t.kind is not PpKind.NEWLINE]
    merged_hide = lhs.hide & rhs.hide
    out: list[PpTok] = []
    for idx, t in enumerate(lexed):
        out.append(PpTok(t.kind, t.text, lhs.line, space=(lhs.space if idx == 0 else t.space), hide=merged_hide))
    return out


class MacroExpander:
    """Expands C11 + GNU C object-like and function-like macros over a token stream."""

    def __init__(
            self,
            macros: dict[str, MacroDef],
            *,
            cur_file: ta.Callable[[], str],
            line_offset: ta.Callable[[], int] | None = None,
            is_defined: ta.Callable[[str], bool] | None = None,
            has_builtin: ta.Callable[[str], bool] | None = None,
            has_attribute: ta.Callable[[str], bool] | None = None,
            has_include: ta.Callable[[str, bool], bool] | None = None,
    ) -> None:
        super().__init__()

        self._macros = macros
        self._cur_file = cur_file
        self._line_offset = line_offset
        self._is_defined = is_defined
        self._has_builtin = has_builtin
        self._has_attribute = has_attribute
        self._has_include = has_include
        self._counter = 0

    def expand(
            self,
            toks: ta.Sequence[PpTok],
            *,
            in_if_expr: bool = False,
            refill: ta.Callable[[], list[PpTok] | None] | None = None,
    ) -> list[PpTok]:
        """Expand macros in `toks`. When `refill` is given, may pull continuation lines for multi-line macro calls."""

        q: collections.deque[PpTok] = collections.deque(toks)
        out: list[PpTok] = []

        while q:
            tok = q.popleft()
            if tok.kind is not PpKind.IDENT:
                out.append(tok)
                continue

            name = tok.text

            # Special `#if` built-in operators (`defined`, `__has_builtin`, `__has_attribute`, `__has_include*`).
            if in_if_expr:
                special = self._try_eval_if_operator(tok, q)
                if special is not None:
                    out.append(special)
                    continue

            # Dynamic built-in macros.
            if name == '__LINE__':
                eff_line = tok.line + (self._line_offset() if self._line_offset is not None else 0)
                out.append(PpTok(PpKind.NUMBER, str(eff_line), tok.line, space=tok.space))
                continue
            if name == '__FILE__':
                fn = self._cur_file().replace('\\', '\\\\').replace('"', '\\"')
                out.append(PpTok(PpKind.STRING, f'"{fn}"', tok.line, space=tok.space))
                continue
            if name == '__COUNTER__':
                val = self._counter
                self._counter += 1
                out.append(PpTok(PpKind.NUMBER, str(val), tok.line, space=tok.space))
                continue

            if name == '_Pragma' and not in_if_expr and self._peek_lparen(q, refill):
                while q and q[0].kind is PpKind.NEWLINE:
                    q.popleft()
                q.popleft()  # consume '('
                inner: list[PpTok] = []
                depth = 1
                while depth > 0:
                    while not q:
                        if refill is None:
                            raise PreprocessError(
                                'unterminated _Pragma(...) operator',
                                location=SourceLocation(self._cur_file(), tok.line),
                            )
                        more = refill()
                        if more is None:
                            raise PreprocessError(
                                'unterminated _Pragma(...) operator',
                                location=SourceLocation(self._cur_file(), tok.line),
                            )
                        q.extend(more)
                    pt = q.popleft()
                    if pt.text == '(':
                        depth += 1
                    elif pt.text == ')':
                        depth -= 1
                        if depth == 0:
                            break
                    inner.append(pt)

                # Preserve C99 `_Pragma("pack(...)")` as a standalone `#pragma pack ...` directive line for the lexer.
                exp_inner = self.expand(inner)
                str_parts = [p.text for p in exp_inner if p.kind is PpKind.STRING]
                if str_parts:
                    unquoted = ''.join(
                        s[s.index('"') + 1:-1] for s in str_parts if '"' in s and len(s) >= 2
                    ).replace('\\"', '"').replace('\\\\', '\\').strip()
                    if (
                        unquoted.startswith('pack') and
                        '(' in unquoted and
                        unquoted[4:unquoted.index('(')].strip() == ''
                    ):
                        out.append(PpTok(PpKind.NEWLINE, '\n', tok.line, space=False))
                        out.append(PpTok(PpKind.OTHER, f'#pragma {unquoted}', tok.line, space=False))
                        out.append(PpTok(PpKind.NEWLINE, '\n', tok.line, space=False))
                continue

            if name in tok.hide:
                out.append(tok)
                continue

            mdef = self._macros.get(name)
            if mdef is None:
                out.append(tok)
                continue

            if not mdef.is_func:
                expanded = self._substitute_object(mdef, tok)
                for et in reversed(expanded):
                    q.appendleft(et)
                continue

            # Function-like macro: only invokes if next non-newline token is `(`.
            if not self._peek_lparen(q, refill):
                out.append(tok)
                continue

            # Consume `(` and collect macro arguments (crossing newlines if `refill` is supplied).
            while q and q[0].kind is PpKind.NEWLINE:
                q.popleft()
            q.popleft()  # consume '('
            args, close_tok = self._collect_args(mdef, tok, q, refill)
            expanded = self._substitute_func(mdef, tok, close_tok, args)
            for et in reversed(expanded):
                q.appendleft(et)

        return out

    def _peek_lparen(self, q: collections.deque[PpTok], refill: ta.Callable[[], list[PpTok] | None] | None) -> bool:
        idx = 0
        while True:
            while idx < len(q) and q[idx].kind is PpKind.NEWLINE:
                idx += 1
            if idx < len(q):
                return q[idx].text == '('
            if refill is None:
                return False
            more = refill()
            if more is None:
                return False
            q.extend(more)

    def _collect_args(
            self,
            mdef: MacroDef,
            call_tok: PpTok,
            q: collections.deque[PpTok],
            refill: ta.Callable[[], list[PpTok] | None] | None,
    ) -> tuple[list[list[PpTok]], PpTok]:
        args: list[list[PpTok]] = [[]]
        depth = 1
        while True:
            while not q:
                if refill is None:
                    raise PreprocessError(
                        f'unterminated invocation of macro {mdef.name!r}',
                        location=SourceLocation(self._cur_file(), call_tok.line),
                    )
                more = refill()
                if more is None:
                    raise PreprocessError(
                        f'unterminated invocation of macro {mdef.name!r}',
                        location=SourceLocation(self._cur_file(), call_tok.line),
                    )
                q.extend(more)

            t = q.popleft()
            if t.kind is PpKind.NEWLINE:
                # Newlines inside macro arguments act as whitespace (mark next token as spaced).
                if q and not q[0].space:
                    nxt = q.popleft()
                    q.appendleft(PpTok(nxt.kind, nxt.text, nxt.line, space=True, hide=nxt.hide))
                continue
            if t.text == '(':
                depth += 1
                args[-1].append(t)
                continue
            if t.text == ')':
                depth -= 1
                if depth == 0:
                    return args, t
                args[-1].append(t)
                continue
            if t.text == ',' and depth == 1:
                args.append([])
                continue
            args[-1].append(t)

    def _substitute_object(self, mdef: MacroDef, call_tok: PpTok) -> list[PpTok]:
        new_hide = call_tok.hide | {mdef.name}
        body = list(mdef.body)
        paste_indices = {idx for idx, tok in enumerate(body) if tok.text == '##'}
        res = self._apply_pasting(body, paste_indices, call_tok.line, new_hide)
        if res:
            res[0] = PpTok(res[0].kind, res[0].text, res[0].line, space=call_tok.space, hide=res[0].hide)
        return res

    def _substitute_func(
            self,
            mdef: MacroDef,
            call_tok: PpTok,
            close_tok: PpTok,
            raw_args: list[list[PpTok]],
    ) -> list[PpTok]:
        n_fixed = len(mdef.params)
        if n_fixed == 0 and not mdef.variadic:
            raw_args = []

        # Bind formal parameters -> raw token lists.
        arg_map: dict[str, list[PpTok]] = {}
        for i, pname in enumerate(mdef.params):
            arg_map[pname] = raw_args[i] if i < len(raw_args) else []

        va_present = False
        if mdef.variadic:
            if len(raw_args) > n_fixed:
                va_toks: list[PpTok] = []
                for idx, chunk in enumerate(raw_args[n_fixed:]):
                    if idx > 0:
                        va_toks.append(PpTok(PpKind.PUNCT, ',', call_tok.line, space=False))
                    va_toks.extend(chunk)
                arg_map[mdef.va_name] = va_toks
                va_present = bool(va_toks) or len(raw_args) > n_fixed + 1
            else:
                arg_map[mdef.va_name] = []

        exp_cache: dict[str, list[PpTok]] = {}

        def get_expanded(pname: str) -> list[PpTok]:
            if pname not in exp_cache:
                exp_cache[pname] = self.expand(arg_map[pname])
            return exp_cache[pname]

        # Substitution pass (handling `#param`, `##`, GNU `, ## __VA_ARGS__`, and C23 `__VA_OPT__`).
        sub, paste_indices = self._substitute_body(
            mdef.body,
            arg_map=arg_map,
            get_expanded=get_expanded,
            mdef=mdef,
            va_present=va_present,
            call_line=call_tok.line,
        )

        new_hide = (call_tok.hide & close_tok.hide) | {mdef.name}
        res = self._apply_pasting(sub, paste_indices, call_tok.line, new_hide)
        if res:
            res[0] = PpTok(res[0].kind, res[0].text, res[0].line, space=call_tok.space, hide=res[0].hide)
        return res

    def _substitute_body(
            self,
            body: ta.Sequence[PpTok],
            *,
            arg_map: ta.Mapping[str, list[PpTok]],
            get_expanded: ta.Callable[[str], list[PpTok]],
            mdef: MacroDef,
            va_present: bool,
            call_line: int,
    ) -> tuple[list[PpTok], set[int]]:
        blen = len(body)
        sub: list[PpTok] = []
        paste_indices: set[int] = set()
        i = 0
        while i < blen:
            t = body[i]

            # C23 `__VA_OPT__(content)`: emits `content` iff expanded variadic argument has >= 1 token.
            if (
                mdef.variadic and
                t.kind is PpKind.IDENT and
                t.text == '__VA_OPT__' and
                i + 1 < blen and
                body[i + 1].text == '('
            ):
                j = i + 2
                depth = 1
                while j < blen and depth > 0:
                    if body[j].text == '(':
                        depth += 1
                    elif body[j].text == ')':
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1

                prev_is_paste = i > 0 and body[i - 1].text == '##'
                next_is_paste = j + 1 < blen and body[j + 1].text == '##'
                va_exp = get_expanded(mdef.va_name)
                if va_exp:
                    inner_sub, inner_paste = self._substitute_body(
                        body[i + 2:j],
                        arg_map=arg_map,
                        get_expanded=get_expanded,
                        mdef=mdef,
                        va_present=va_present,
                        call_line=call_line,
                    )
                    if inner_sub:
                        base_idx = len(sub)
                        inner_sub[0] = PpTok(
                            inner_sub[0].kind,
                            inner_sub[0].text,
                            inner_sub[0].line,
                            space=t.space,
                            hide=inner_sub[0].hide,
                        )
                        sub.extend(inner_sub)
                        for p_idx in inner_paste:
                            paste_indices.add(base_idx + p_idx)
                    elif prev_is_paste or next_is_paste:
                        sub.append(PpTok(PpKind.OTHER, '', call_line, space=t.space))
                elif prev_is_paste or next_is_paste:
                    sub.append(PpTok(PpKind.OTHER, '', call_line, space=t.space))

                i = j + 1
                continue

            # Stringification `#param`.
            if t.text == '#' and i + 1 < blen and body[i + 1].kind is PpKind.IDENT and body[i + 1].text in arg_map:
                sub.append(_stringify(arg_map[body[i + 1].text], call_line, t.space))
                i += 2
                continue

            # GNU comma elision `, ## __VA_ARGS__` when variadic argument is omitted/empty.
            if (
                mdef.variadic and
                t.text == ',' and
                i + 2 < blen and
                body[i + 1].text == '##' and
                body[i + 2].kind is PpKind.IDENT and
                body[i + 2].text == mdef.va_name
            ):
                va_raw = arg_map[mdef.va_name]
                if not va_raw and not va_present:
                    i += 3
                    continue
                if not va_raw:
                    i += 3
                    continue
                va_exp = get_expanded(mdef.va_name)
                sub.append(PpTok(t.kind, t.text, call_line, space=t.space, hide=t.hide))
                for idx_v, vt in enumerate(va_exp):
                    sub.append(PpTok(
                        vt.kind, vt.text, call_line,
                        space=(True if idx_v == 0 else vt.space), hide=vt.hide,
                    ))
                i += 3
                continue

            # Check if this token participates in `##` pasting (raw unexpanded arg on either side of `##`).
            prev_is_paste = i > 0 and body[i - 1].text == '##'
            next_is_paste = i + 1 < blen and body[i + 1].text == '##'

            if t.kind is PpKind.IDENT and t.text in arg_map:
                chosen = arg_map[t.text] if (prev_is_paste or next_is_paste) else get_expanded(t.text)
                if not chosen:
                    if prev_is_paste or next_is_paste:
                        # Placemarker token for empty paste operand.
                        sub.append(PpTok(PpKind.OTHER, '', call_line, space=t.space))
                else:
                    for idx_c, ct in enumerate(chosen):
                        sub.append(PpTok(
                            ct.kind, ct.text, call_line,
                            space=(t.space if idx_c == 0 else ct.space),
                            hide=ct.hide,
                        ))
                i += 1
                continue

            # Only `##` tokens originally present in the macro replacement list act as paste operators (C11 §6.10.3.3).
            if t.text == '##':
                paste_indices.add(len(sub))
            sub.append(PpTok(t.kind, t.text, call_line, space=t.space, hide=t.hide))
            i += 1

        return sub, paste_indices

    def _apply_pasting(
            self,
            toks: list[PpTok],
            paste_indices: ta.AbstractSet[int],
            line: int,
            hide_add: frozenset[str],
    ) -> list[PpTok]:
        out: list[PpTok] = []
        i = 0
        n = len(toks)
        while i < n:
            t = toks[i]
            if i in paste_indices and t.text == '##' and out and i + 1 < n:
                lhs = out.pop()
                rhs = toks[i + 1]
                lhs_empty = lhs.kind is PpKind.OTHER and not lhs.text
                rhs_empty = rhs.kind is PpKind.OTHER and not rhs.text
                if lhs_empty and rhs_empty:
                    # Keep a placemarker so chained pastes like `EMPTY ## EMPTY ## x` remain well-formed.
                    out.append(PpTok(PpKind.OTHER, '', line, space=lhs.space))
                elif lhs_empty:
                    out.append(PpTok(rhs.kind, rhs.text, line, space=lhs.space, hide=rhs.hide | hide_add))
                elif rhs_empty:
                    out.append(PpTok(lhs.kind, lhs.text, line, space=lhs.space, hide=lhs.hide | hide_add))
                else:
                    for pt in _paste(lhs, rhs):
                        out.append(PpTok(pt.kind, pt.text, line, space=pt.space, hide=pt.hide | hide_add))
                i += 2
                continue
            if t.kind is PpKind.OTHER and not t.text:
                # Retain placemarker until pasting completes so `EMPTY ## x` or `prefix EMPTY ## x` never mis-pastes.
                out.append(PpTok(PpKind.OTHER, '', line, space=t.space))
                i += 1
                continue
            out.append(PpTok(t.kind, t.text, line, space=t.space, hide=t.hide | hide_add))
            i += 1
        return [t for t in out if not (t.kind is PpKind.OTHER and not t.text)]

    def _try_eval_if_operator(self, tok: PpTok, q: collections.deque[PpTok]) -> PpTok | None:
        name = tok.text
        if name == 'defined':
            if not q:
                return PpTok(PpKind.NUMBER, '0', tok.line, space=tok.space)
            has_paren = q[0].text == '('
            if has_paren:
                q.popleft()
            if not q or q[0].kind is not PpKind.IDENT:
                return PpTok(PpKind.NUMBER, '0', tok.line, space=tok.space)
            ident = q.popleft().text
            if has_paren and q and q[0].text == ')':
                q.popleft()
            found = self._is_defined(ident) if self._is_defined is not None else (ident in self._macros)
            return PpTok(PpKind.NUMBER, '1' if found else '0', tok.line, space=tok.space)

        if name in (
            '__has_builtin',
            '__has_attribute',
            '__has_c_attribute',
            '__has_feature',
            '__has_extension',
            '__has_declspec_attribute',
            '__has_include',
            '__has_include_next',
        ):
            if not q or q[0].text != '(':
                return None
            q.popleft()  # '('
            inner: list[PpTok] = []
            depth = 1
            while q and depth > 0:
                t = q.popleft()
                if t.text == '(':
                    depth += 1
                    inner.append(t)
                elif t.text == ')':
                    depth -= 1
                    if depth > 0:
                        inner.append(t)
                else:
                    inner.append(t)

            if name in ('__has_include', '__has_include_next'):
                if self._has_include is None:
                    val = False
                else:
                    exp_in = self.expand(inner) if inner and inner[0].text not in ('<', '"') else inner
                    hdr = ''.join(t.text for t in exp_in).strip()
                    val = self._has_include(hdr, name == '__has_include_next')
                return PpTok(PpKind.NUMBER, '1' if val else '0', tok.line, space=tok.space)

            arg_name = inner[0].text if inner else ''
            if name == '__has_builtin' and self._has_builtin is not None:
                val = self._has_builtin(arg_name)
            elif name == '__has_attribute' and self._has_attribute is not None:
                val = self._has_attribute(arg_name)
            else:
                val = False
            return PpTok(PpKind.NUMBER, '1' if val else '0', tok.line, space=tok.space)

        return None
