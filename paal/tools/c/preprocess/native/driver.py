"""In-house pure-Python C11 + GNU C preprocessor (`NativePreprocessor`) operating exclusively over `VirtualFs`."""
import os
import posixpath
import typing as ta

from .....utils import dataclasses as dc
from ...builtins.headers import BUILTIN_INCLUDE_DIR
from ...builtins.headers import build_builtin_headers_fs
from ...configs import PreprocessConfig
from ...errors import PreprocessError
from ...errors import SourceLocation
from ...targets import TargetSpec
from ...vfs import OverlayFs
from ...vfs import VirtualFs
from ..interfaces import Preprocessor
from ..interfaces import PreprocessResult
from .expand import MacroDef
from .expand import MacroExpander
from .ppexpr import eval_pp_expr
from .pptok import PpKind
from .pptok import PpTok
from .pptok import render_pp_tokens
from .pptok import tokenize_pp


##


_MAX_INCLUDE_DEPTH: int = 200

_SUPPORTED_BUILTINS: frozenset[str] = frozenset({
    '__builtin_expect',
    '__builtin_expect_with_probability',
    '__builtin_unreachable',
    '__builtin_constant_p',
    '__builtin_prefetch',
    '__builtin___clear_cache',
    '__builtin_trap',
    '__builtin_choose_expr',
    '__builtin_va_start',
    '__builtin_va_end',
    '__builtin_va_copy',
    '__builtin_va_arg',
    '__builtin_offsetof',
    '__builtin_types_compatible_p',
    '__builtin_thread_pointer',
    '__builtin_frame_address',
    '__builtin_alloca',
    '__builtin_inf',
    '__builtin_inff',
    '__builtin_infl',
    '__builtin_huge_val',
    '__builtin_huge_valf',
    '__builtin_huge_vall',
    '__builtin_nan',
    '__builtin_nanf',
    '__builtin_nanl',
    '__builtin_signbit',
    '__builtin_signbitf',
    '__builtin_signbitl',
    '__builtin_memcpy',
    '__builtin_memmove',
    '__builtin_memset',
    '__builtin_memcmp',
    '__builtin_strlen',
    '__builtin_bswap16',
    '__builtin_bswap32',
    '__builtin_bswap64',
    '__builtin_clz',
    '__builtin_clzl',
    '__builtin_clzll',
    '__builtin_ctz',
    '__builtin_ctzl',
    '__builtin_ctzll',
    '__builtin_popcount',
    '__builtin_popcountl',
    '__builtin_popcountll',
    '__builtin_fabsf',
    '__builtin_fabs',
    '__builtin_fabsl',
    '__builtin_copysignf',
    '__builtin_copysign',
    '__builtin_copysignl',
    '__builtin_isnan',
    '__builtin_isinf',
    '__builtin_isfinite',
    '__builtin_object_size',
    '__builtin_add_overflow',
    '__builtin_sub_overflow',
    '__builtin_mul_overflow',
})

_SUPPORTED_ATTRIBUTES: frozenset[str] = frozenset({
    'aligned',
    'always_inline',
    'cleanup',
    'cold',
    'const',
    'constructor',
    'deprecated',
    'destructor',
    'fallthrough',
    'format',
    'gnu_inline',
    'hot',
    'malloc',
    'may_alias',
    'maybe_unused',
    'nodiscard',
    'noinline',
    'nonnull',
    'noreturn',
    'packed',
    'pure',
    'section',
    'unused',
    'used',
    'visibility',
    'warn_unused_result',
    'weak',
})


_BUILTIN_PP_OPERATORS: frozenset[str] = frozenset({
    '__has_builtin',
    '__has_attribute',
    '__has_c_attribute',
    '__has_feature',
    '__has_extension',
    '__has_declspec_attribute',
    '__has_include',
    '__has_include_next',
    '__LINE__',
    '__FILE__',
    '__COUNTER__',
})


@dc.dataclass(slots=True)
class _IfState:
    parent_active: bool
    active: bool
    taken: bool
    seen_else: bool = False


def _split_lines(toks: ta.Sequence[PpTok]) -> list[list[PpTok]]:
    lines: list[list[PpTok]] = []
    cur: list[PpTok] = []
    for t in toks:
        if t.kind is PpKind.NEWLINE:
            lines.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        lines.append(cur)
    return lines


def _detect_include_guard(lines: ta.Sequence[list[PpTok]]) -> str | None:
    """Detect classic `#ifndef GUARD / #define GUARD ... #endif` header guards so repeat includes are O(1)."""

    non_empty = [ln for ln in lines if ln]
    if len(non_empty) < 3:
        return None
    first, second, last = non_empty[0], non_empty[1], non_empty[-1]
    if len(first) != 3 or first[0].text != '#' or first[1].text != 'ifndef' or first[2].kind is not PpKind.IDENT:
        return None
    guard = first[2].text
    if len(second) < 3 or second[0].text != '#' or second[1].text != 'define' or second[2].text != guard:
        return None
    if len(last) != 2 or last[0].text != '#' or last[1].text != 'endif':
        return None

    # Verify nesting depth never returns to 0 before the very last non-empty line.
    depth = 0
    for idx, ln in enumerate(non_empty):
        if len(ln) >= 2 and ln[0].text == '#':
            d = ln[1].text
            if d in ('if', 'ifdef', 'ifndef'):
                depth += 1
            elif d == 'endif':
                depth -= 1
                if depth == 0 and idx != len(non_empty) - 1:
                    return None
    return guard if depth == 0 else None


class _PpSession:
    def __init__(
            self,
            *,
            vfs: VirtualFs,
            quote_dirs: ta.Sequence[str],
            angle_dirs: ta.Sequence[str],
            target: TargetSpec,
            config: PreprocessConfig,
    ) -> None:
        super().__init__()

        self._vfs = vfs
        self._quote_dirs = tuple(dict.fromkeys(quote_dirs))
        self._angle_dirs = tuple(dict.fromkeys(angle_dirs))
        self._macros: dict[str, MacroDef] = {}
        self._pragma_once: set[str] = set()
        self._guard_cache: dict[str, str | None] = {}
        self._tok_cache: dict[str, list[list[PpTok]]] = {}
        self._included: list[str] = []
        self._out: list[str] = []
        self._file_stack: list[tuple[str, int]] = []  # (path, search_dir_index)
        self._cur_file = '<stdin>'
        self._line_offset = 0

        self._expander = MacroExpander(
            self._macros,
            cur_file=lambda: self._cur_file,
            line_offset=lambda: self._line_offset,
            is_defined=self._is_macro_defined,
            has_builtin=lambda nm: nm in _SUPPORTED_BUILTINS,
            has_attribute=lambda nm: (
                nm[2:-2] if (len(nm) > 4 and nm.startswith('__') and nm.endswith('__')) else nm
            ) in _SUPPORTED_ATTRIBUTES,
            has_include=self._check_has_include,
        )

        # Standard C11 date/time defaults.
        self._define_simple('__DATE__', '"Jan  1 2026"')
        self._define_simple('__TIME__', '"00:00:00"')

        for k, v in target.builtin_defines().items():
            self._define_from_pair(k, v)
        for k, v in config.defines:
            self._define_from_pair(k, v)
        for u in config.undefines:
            self._macros.pop(u, None)

    @property
    def included_files(self) -> tuple[str, ...]:
        return tuple(self._included)

    def output_text(self) -> str:
        return ''.join(self._out)

    def _define_simple(self, name: str, value: str) -> None:
        body = tuple(t for t in tokenize_pp(value) if t.kind is not PpKind.NEWLINE)
        self._macros[name] = MacroDef(name, False, (), False, '__VA_ARGS__', body)

    def _define_from_pair(self, key: str, val: str) -> None:
        if '(' in key:
            toks = [t for t in tokenize_pp(f'{key} {val}') if t.kind is not PpKind.NEWLINE]
            self._handle_define(toks, 0)
        else:
            self._define_simple(key, val)

    def process_file(self, source: str, filename: str, *, dir_index: int = -1) -> None:
        if len(self._file_stack) >= _MAX_INCLUDE_DEPTH:
            raise PreprocessError(
                f'#include nested too deeply ({_MAX_INCLUDE_DEPTH})',
                location=SourceLocation(self._cur_file, 1),
            )
        prev_file = self._cur_file
        prev_line_offset = self._line_offset
        self._cur_file = filename
        self._line_offset = 0
        self._file_stack.append((filename, dir_index))
        try:
            lines = self._tok_cache.get(filename)
            if lines is None:
                toks = tokenize_pp(source.removeprefix('\ufeff'), start_line=1)
                lines = _split_lines(toks)
                if not filename.startswith('<'):
                    self._tok_cache[filename] = lines
                    self._guard_cache[filename] = _detect_include_guard(lines)
            self._emit_line_marker(1, filename)
            self._process_lines(lines, filename)
        finally:
            self._file_stack.pop()
            self._cur_file = prev_file
            self._line_offset = prev_line_offset

    def _emit_line_marker(self, line: int, filename: str) -> None:
        esc = filename.replace('\\', '\\\\').replace('"', '\\"')
        self._out.append(f'# {line} "{esc}"\n')

    def _process_lines(self, lines: list[list[PpTok]], filename: str) -> None:
        if_stack: list[_IfState] = []
        n = len(lines)
        idx = 0
        emitted_line = 1
        logical_file = filename

        while idx < n:
            ln = lines[idx]
            idx += 1
            active = all(st.active for st in if_stack) if if_stack else True

            if not ln:
                if active:
                    self._out.append('\n')
                    emitted_line += 1
                continue

            if ln[0].text == '#':
                if len(ln) == 1:
                    if active:
                        self._out.append('\n')
                        emitted_line += 1
                    continue
                dname = ln[1].text
                dline = ln[0].line
                dline_end = ln[-1].line
                rest = ln[2:]

                if dname in ('if', 'ifdef', 'ifndef', 'elif', 'elifdef', 'elifndef', 'else', 'endif'):
                    self._handle_conditional(dname, rest, dline + self._line_offset, if_stack)
                    if active:
                        self._out.append('\n')
                        emitted_line += 1
                    continue

                if not active:
                    continue

                if dname == 'define':
                    self._handle_define(rest, dline + self._line_offset)
                    self._out.append('\n')
                    emitted_line += 1
                elif dname == 'undef':
                    if rest and rest[0].kind is PpKind.IDENT:
                        self._macros.pop(rest[0].text, None)
                    self._out.append('\n')
                    emitted_line += 1
                elif dname in ('include', 'include_next'):
                    self._handle_include(rest, dline + self._line_offset, is_next=(dname == 'include_next'))
                    after_line = dline_end + 1 + self._line_offset
                    self._emit_line_marker(after_line, logical_file)
                    emitted_line = after_line
                elif dname == 'pragma':
                    if rest and rest[0].text == 'once':
                        self._pragma_once.add(filename)
                        self._out.append('\n')
                    elif rest and rest[0].text == 'pack':
                        exp = self._expander.expand(rest[1:])
                        self._out.append(f'#pragma pack {render_pp_tokens(exp)}\n')
                    else:
                        self._out.append('\n')
                    emitted_line += 1
                elif dname == 'error':
                    msg = render_pp_tokens(rest)
                    raise PreprocessError(
                        f'#error {msg}',
                        location=SourceLocation(logical_file, dline + self._line_offset),
                    )
                elif dname == 'line':
                    exp = self._expander.expand(rest)
                    if exp and exp[0].kind is PpKind.NUMBER:
                        try:
                            new_ln = int(exp[0].text, 10)
                        except ValueError as exc:
                            raise PreprocessError(
                                f'invalid #line number: {exp[0].text!r}',
                                location=SourceLocation(logical_file, dline + self._line_offset),
                            ) from exc
                        if len(exp) > 1 and exp[1].kind is PpKind.STRING:
                            logical_file = exp[1].text[1:-1]
                            self._cur_file = logical_file
                        self._line_offset = new_ln - (dline_end + 1)
                        self._emit_line_marker(new_ln, logical_file)
                        emitted_line = new_ln
                else:
                    # `#warning`, `#ident`, etc.
                    self._out.append('\n')
                    emitted_line += 1
                continue

            if not active:
                continue

            cur_line = ln[0].line + self._line_offset
            if cur_line != emitted_line:
                self._emit_line_marker(cur_line, logical_file)
                emitted_line = cur_line

            # Provide a refill callback so multi-line function-like macro invocations can consume following lines.
            def refill() -> list[PpTok] | None:
                nonlocal idx
                while idx < n:
                    nxt_ln = lines[idx]
                    idx += 1
                    if nxt_ln and nxt_ln[0].text == '#':
                        # Rare directive inside macro args - execute conditionals/defines cleanly.
                        if (
                            len(nxt_ln) >= 2 and
                            nxt_ln[1].text in ('if', 'ifdef', 'ifndef', 'elif', 'elifdef', 'elifndef', 'else', 'endif')
                        ):
                            self._handle_conditional(nxt_ln[1].text, nxt_ln[2:], nxt_ln[0].line, if_stack)
                        continue
                    if if_stack and not all(st.active for st in if_stack):
                        continue
                    return [PpTok(PpKind.NEWLINE, '\n', nxt_ln[0].line if nxt_ln else cur_line), *nxt_ln]
                return None

            expanded = self._expander.expand(ln, refill=refill)
            if expanded:
                rendered = render_pp_tokens(expanded)
                self._out.append(rendered)
                emitted_line += rendered.count('\n')
            self._out.append('\n')
            emitted_line += 1

        if if_stack:
            raise PreprocessError('unterminated #if directive', location=SourceLocation(filename, emitted_line))

    def _is_macro_defined(self, name: str) -> bool:
        return name in self._macros or name in _BUILTIN_PP_OPERATORS

    def _handle_conditional(self, dname: str, rest: list[PpTok], line: int, stack: list[_IfState]) -> None:
        parent_active = all(st.active for st in stack) if stack else True
        if dname == 'ifdef':
            cond = parent_active and bool(rest) and self._is_macro_defined(rest[0].text)
            stack.append(_IfState(parent_active, cond, cond))
            return
        if dname == 'ifndef':
            cond = parent_active and bool(rest) and not self._is_macro_defined(rest[0].text)
            stack.append(_IfState(parent_active, cond, cond))
            return
        if dname == 'if':
            if not parent_active:
                stack.append(_IfState(False, False, False))
                return
            exp = self._expander.expand(rest, in_if_expr=True)
            cond = eval_pp_expr(exp, filename=self._cur_file, line=line) != 0
            stack.append(_IfState(True, cond, cond))
            return
        if dname == 'elif':
            if not stack:
                raise PreprocessError('#elif without matching #if', location=SourceLocation(self._cur_file, line))
            top = stack[-1]
            if not top.parent_active or top.taken:
                top.active = False
            else:
                exp = self._expander.expand(rest, in_if_expr=True)
                cond = eval_pp_expr(exp, filename=self._cur_file, line=line) != 0
                top.active = cond
                if cond:
                    top.taken = True
            return
        if dname in ('elifdef', 'elifndef'):
            if not stack:
                raise PreprocessError(f'#{dname} without matching #if', location=SourceLocation(self._cur_file, line))
            top = stack[-1]
            if not top.parent_active or top.taken:
                top.active = False
            else:
                defined = bool(rest) and self._is_macro_defined(rest[0].text)
                cond = defined if dname == 'elifdef' else not defined
                top.active = cond
                if cond:
                    top.taken = True
            return
        if dname == 'else':
            if not stack:
                raise PreprocessError('#else without matching #if', location=SourceLocation(self._cur_file, line))
            top = stack[-1]
            top.seen_else = True
            top.active = top.parent_active and not top.taken
            if top.active:
                top.taken = True
            return
        if dname == 'endif':
            if not stack:
                raise PreprocessError('#endif without matching #if', location=SourceLocation(self._cur_file, line))
            stack.pop()

    def _handle_define(self, rest: list[PpTok], line: int) -> None:
        if not rest or rest[0].kind is not PpKind.IDENT:
            raise PreprocessError('expected macro name after #define', location=SourceLocation(self._cur_file, line))
        name = rest[0].text
        # Function-like macro iff `(` IMMEDIATELY follows macro name with NO whitespace (`not rest[1].space`).
        if len(rest) >= 2 and rest[1].text == '(' and not rest[1].space:
            params: list[str] = []
            variadic = False
            va_name = '__VA_ARGS__'
            i = 2
            while i < len(rest) and rest[i].text != ')':
                t = rest[i]
                if t.text == '...':
                    variadic = True
                    i += 1
                    continue
                if t.text == ',':
                    i += 1
                    continue
                if t.kind is PpKind.IDENT:
                    if i + 1 < len(rest) and rest[i + 1].text == '...':
                        variadic = True
                        va_name = t.text
                        i += 2
                        continue
                    params.append(t.text)
                    i += 1
                    continue
                i += 1
            body = tuple(rest[i + 1:])
            if body:
                body = (PpTok(body[0].kind, body[0].text, body[0].line, space=False), *body[1:])
            self._macros[name] = MacroDef(name, True, tuple(params), variadic, va_name, body)
        else:
            body = tuple(rest[1:])
            if body:
                body = (PpTok(body[0].kind, body[0].text, body[0].line, space=False), *body[1:])
            self._macros[name] = MacroDef(name, False, (), False, '__VA_ARGS__', body)

    def _parse_header_spec(self, rest: list[PpTok], line: int) -> tuple[str, bool]:
        if not rest:
            raise PreprocessError('empty #include directive', location=SourceLocation(self._cur_file, line))
        if rest[0].kind is PpKind.STRING:
            return rest[0].text[1:-1], False
        if rest[0].text == '<':
            parts: list[str] = []
            for t in rest[1:]:
                if t.text == '>':
                    break
                parts.append(t.text)
            return ''.join(parts), True
        # Computed include `#include MACRO`.
        exp = self._expander.expand(rest)
        if not exp:
            raise PreprocessError('empty computed #include', location=SourceLocation(self._cur_file, line))
        if exp[0].kind is PpKind.STRING:
            return exp[0].text[1:-1], False
        if exp[0].text == '<':
            parts = []
            for t in exp[1:]:
                if t.text == '>':
                    break
                parts.append(t.text)
            return ''.join(parts), True
        raise PreprocessError(
            f'malformed #include: {render_pp_tokens(exp)!r}',
            location=SourceLocation(self._cur_file, line),
        )

    def _resolve_include(self, header: str, *, is_angle: bool, is_next: bool) -> tuple[str, int] | None:
        if os.path.isabs(header):
            return (header, -1) if self._vfs.is_file(header) else None

        cur_file, cur_dir_idx = self._file_stack[-1] if self._file_stack else ('', -1)

        if is_next:
            # Start searching strictly after the directory that provided the current file.
            start = cur_dir_idx + 1
            for idx in range(start, len(self._angle_dirs)):
                cand = posixpath.normpath(posixpath.join(self._angle_dirs[idx], header))
                if self._vfs.is_file(cand):
                    return cand, idx
            return None

        if not is_angle:
            if cur_file and not cur_file.startswith('<'):
                cdir = posixpath.dirname(cur_file)
                if cdir:
                    cand = posixpath.normpath(posixpath.join(cdir, header))
                    if self._vfs.is_file(cand):
                        d_idx = self._angle_dirs.index(cdir) if cdir in self._angle_dirs else -1
                        return cand, d_idx
            for d in self._quote_dirs:
                cand = posixpath.normpath(posixpath.join(d, header))
                if self._vfs.is_file(cand):
                    d_idx = self._angle_dirs.index(d) if d in self._angle_dirs else -1
                    return cand, d_idx

        for idx, d in enumerate(self._angle_dirs):
            cand = posixpath.normpath(posixpath.join(d, header))
            if self._vfs.is_file(cand):
                return cand, idx
        return None

    def _check_has_include(self, raw_hdr: str, is_next: bool) -> bool:
        if len(raw_hdr) >= 2 and raw_hdr[0] == '<' and raw_hdr[-1] == '>':
            return self._resolve_include(raw_hdr[1:-1], is_angle=True, is_next=is_next) is not None
        if len(raw_hdr) >= 2 and raw_hdr[0] == '"' and raw_hdr[-1] == '"':
            return self._resolve_include(raw_hdr[1:-1], is_angle=False, is_next=is_next) is not None
        return False

    def _handle_include(self, rest: list[PpTok], line: int, *, is_next: bool) -> None:
        header, is_angle = self._parse_header_spec(rest, line)
        found = self._resolve_include(header, is_angle=is_angle, is_next=is_next)
        if found is None:
            raise PreprocessError(
                f'include file not found: {header!r}',
                location=SourceLocation(self._cur_file, line),
            )
        path, dir_idx = found
        if path in self._pragma_once:
            return
        guard = self._guard_cache.get(path)
        if guard is not None and guard in self._macros:
            return
        text = self._vfs.read_text(path)
        self._included.append(path)
        self.process_file(text, path, dir_index=dir_idx)

    def include_prelude(self, header: str) -> None:
        if self._vfs.is_file(header):
            path, dir_idx = header, -1
        else:
            found = self._resolve_include(header, is_angle=False, is_next=False)
            if found is None:
                raise PreprocessError(f'prelude include file not found: {header!r}')
            path, dir_idx = found
        if path in self._pragma_once:
            return
        guard = self._guard_cache.get(path)
        if guard is not None and guard in self._macros:
            return
        text = self._vfs.read_text(path)
        self._included.append(path)
        self.process_file(text, path, dir_index=dir_idx)


class NativePreprocessor(Preprocessor):
    """Zero-dependency pure-Python C11 + GNU C preprocessor operating over `VirtualFs`."""

    def preprocess(
            self,
            source: str,
            *,
            filename: str,
            target: TargetSpec,
            config: PreprocessConfig,
            vfs: VirtualFs,
    ) -> PreprocessResult:
        eff_vfs: VirtualFs = vfs
        if config.include_builtin_headers:
            eff_vfs = OverlayFs([build_builtin_headers_fs(target), vfs])

        angle_dirs: list[str] = []
        angle_dirs.extend(config.include_dirs)
        if config.include_builtin_headers:
            angle_dirs.append(BUILTIN_INCLUDE_DIR)
        angle_dirs.extend(config.system_include_dirs)

        src_dir = os.path.dirname(os.path.abspath(filename)) if filename and not filename.startswith('<') else ''
        quote_dirs: list[str] = []
        if src_dir:
            quote_dirs.append(src_dir)
        quote_dirs.extend(config.quote_include_dirs)

        sess = _PpSession(
            vfs=eff_vfs,
            quote_dirs=quote_dirs,
            angle_dirs=angle_dirs,
            target=target,
            config=config,
        )
        for inc in config.prelude_includes:
            sess.include_prelude(inc)
        sess.process_file(source, filename)
        return PreprocessResult(
            source=sess.output_text(),
            filename=filename,
            included_files=sess.included_files,
        )
