"""
The gas-dialect text frontend: parses the assembly qbe emits into a Module. It is intentionally scoped to the
directives and forms qbe produces - anything else raises (fail closed).

Each output section is assembled into a single CodeBuffer so that intra-section branches and references resolve and
relax exactly as a real assembler would; cross-section and external references become relocations. Two passes are used:
the first records which section each label lives in (so a branch can tell a same-section label from an external symbol),
the second assembles.
"""
import re
import typing as ta

from ...utils import check
from ...utils import dataclasses as dc
from ..arch.amd64.assembler import nop_fill
from ..arches import Arch
from ..buffers import CodeBuffer
from ..dialects import AsmDialect
from ..errors import AsmParseError
from ..errors import UnsupportedFeatureError
from ..labels import Label
from ..modules import Module
from ..relocations import Relocation
from ..sections import SectionKind
from ..symbols import SectionSymbolDef
from ..symbols import Symbol
from ..symbols import SymbolBinding
from ..symbols import SymbolKind
from .amd64ops import _parse_symbol
from .amd64ops import unquote_name
from .backends import Amd64TextBackend
from .backends import Arm64TextBackend
from .backends import TextBackend
from .datakinds import abs_kind
from .datakinds import data_item_size
from .lexing import lex
from .lexing import split_head


##


_LABEL_DIFF_RE = re.compile(r'^([^\s+-]+)\s*-\s*([^\s+-]+)(?:\s*([+-])\s*(.+))?$')


_BACKENDS: ta.Mapping[Arch, ta.Callable[[], TextBackend]] = frozendict({
    Arch.AMD64: Amd64TextBackend,
    Arch.ARM64: Arm64TextBackend,
})


def _section_kind(name: str) -> SectionKind | None:
    """Maps a gas/Mach-O section spelling to a SectionKind, or None for sections we deliberately ignore."""

    base = name.split(',', maxsplit=1)[0].strip()
    if base == '.text' or name.startswith('__TEXT,__text'):
        return SectionKind.TEXT
    if base == '.data' or name.startswith('__DATA,__data'):
        return SectionKind.DATA
    if base == '.bss' or name.startswith('__DATA,__bss'):
        return SectionKind.BSS
    if base == '.tdata' or name.startswith('__DATA,__thread_data'):
        return SectionKind.TDATA
    if base == '.tbss' or name.startswith('__DATA,__thread_bss'):
        return SectionKind.TBSS
    if name.startswith('__DATA,__thread_vars'):
        return SectionKind.TLV_VARS
    if base.startswith('.init_array') or name.startswith('__DATA,__mod_init_func'):
        return SectionKind.INIT_ARRAY
    if base.startswith('.fini_array') or name.startswith('__DATA,__mod_term_func'):
        return SectionKind.FINI_ARRAY
    if base.startswith('.rodata') or name.startswith(('__TEXT,__const', '__TEXT,__literal')):
        return SectionKind.RODATA
    if base == '.note.GNU-stack' or base.startswith(('.debug', '.comment')):
        return None
    raise UnsupportedFeatureError(f'unsupported section: {name!r}')


@dc.dataclass(slots=True)
class _SecState:
    kind: SectionKind
    buffer: CodeBuffer = dc.field() | dc.field_options(repr_fn='short')
    labels: dict[str, Label] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')


class TextAssembler:
    def __init__(self, arch: Arch, *, dialect: AsmDialect = AsmDialect.ELF) -> None:
        super().__init__()

        self._arch = arch
        self._dialect = dialect
        self._backend = _BACKENDS[arch]()
        self._module = Module()
        self._secs: dict[SectionKind, _SecState] = {}
        self._cur: _SecState | None = None
        self._globals: set[str] = set()
        self._kinds: dict[str, SymbolKind] = {}
        self._sizes: dict[str, int] = {}
        self._label_section: dict[str, SectionKind] = {}
        self._sec_alignment: dict[SectionKind, int] = {}
        self._ignoring = False

    # section management

    def _section(self, kind: SectionKind) -> _SecState:
        st = self._secs.get(kind)
        if st is None:
            st = _SecState(kind, CodeBuffer())
            self._secs[kind] = st
        return st

    def _label(self, st: _SecState, name: str) -> Label:
        lbl = st.labels.get(name)
        if lbl is None:
            lbl = st.buffer.new_label(name)
            st.labels[name] = lbl
        return lbl

    # passes

    def _collect_labels(self, lines: ta.Sequence[ta.Any]) -> list[tuple[str, str, int, str]]:
        cur: SectionKind | None = None
        parsed: list[tuple[str, str, int, str]] = []
        append = parsed.append
        label_section = self._label_section
        for line in lines:
            text = line.text
            parts = text.split(None, 1)
            if len(parts) == 2:
                head, rest = parts[0], parts[1]
            elif parts:
                head, rest = parts[0], ''
            else:
                head, rest = '', ''
            append((head, rest, line.lineno, text))
            if head.endswith(':'):
                name = unquote_name(head[:-1])
                if cur is not None:
                    label_section.setdefault(name, cur)
            elif head.startswith('.'):
                k = self._directive_section(head, rest)
                if k is not False:
                    cur = k
        # reset for the real pass
        self._cur = None
        return parsed

    def _directive_section(self, head: str, rest: str) -> ta.Any:
        if head in ('.text', '.data', '.bss'):
            return _section_kind(head)
        if head == '.section':
            return _section_kind(rest)
        return False

    def assemble(self, src: str) -> Module:
        # '#' is the immediate prefix on arm64, where line comments are '//' instead
        lines = lex(src, line_comment='//' if self._arch is Arch.ARM64 else '#')
        parsed = self._collect_labels(lines)

        backend = self._backend
        is_amd64 = self._arch is Arch.AMD64
        same_sec = self._same_section_label
        for head, rest, lineno, text in parsed:
            try:
                if head.endswith(':'):
                    self._bind_label(unquote_name(head[:-1]))
                elif head.startswith('.'):
                    self._directive(head, rest)
                else:
                    if self._ignoring or self._cur is None:
                        raise AsmParseError(f'instruction outside a known section: {text!r}')
                    if is_amd64 and head == 'lock':
                        head2, rest = split_head(rest)
                        head = 'lock ' + head2
                    operands = backend.parse_operands(rest)
                    backend.emit(self._cur.buffer, head, operands, same_sec)
            except (AsmParseError, UnsupportedFeatureError):
                raise
            except Exception as e:
                raise AsmParseError(f'line {lineno}: {text!r}: {e}') from e

        self._finish()
        return self._module

    def _same_section_label(self, name: str) -> Label | None:
        # a branch to a same-section *local* label resolves directly; a global symbol (even if defined in this
        # section) relocates, since it could be interposed at link time - matching gas/llvm.
        # On Mach-O, the subsections-via-symbols model keeps each non-atom-internal symbol (anything not L-prefixed,
        # i.e. functions) as its own relocatable atom, so only the L-prefixed atom-internal labels resolve directly.
        st = self._cur
        if st is None:
            raise RuntimeError('no active section')
        if name in self._globals or self._label_section.get(name) is not st.kind:
            return None
        # amd64 Mach-O keeps each function as its own subsection atom, so a call to a non-atom-internal symbol
        # (anything not L-prefixed) relocates; arm64 Mach-O resolves such intra-section branches directly, as ELF does
        if self._dialect is AsmDialect.MACHO and self._arch is Arch.AMD64 and not name.startswith('L'):
            return None
        return self._label(st, name)

    def _bind_label(self, name: str) -> None:
        if self._ignoring or self._cur is None:
            return
        self._cur.buffer.bind(self._label(self._cur, name))

    # directives

    def _directive(self, head: str, rest: str) -> None:  # noqa: C901
        if head in (
                '.text',
                '.data',
                '.bss',
        ):
            self._switch(_section_kind(head))
        elif head == '.section':
            self._switch(_section_kind(rest))
        elif head in (
                '.globl',
                '.global',
        ):
            self._globals.add(unquote_name(rest.strip()))
        elif head in (
                '.balign',
                '.align',
        ):
            self._align(int(rest.split(',', maxsplit=1)[0], 0))
        elif head == '.p2align':
            p2 = int(rest.split(',', maxsplit=1)[0], 0)
            if p2 < 0 or p2 > 24:
                raise AsmParseError(f'invalid .p2align exponent: {p2}')
            self._align(1 << p2)
        elif head == '.type':
            self._type(rest)
        elif head == '.size':
            self._size(rest)
        elif head in (
                '.byte',
                '.short',
                '.hword',
                '.value',
                '.word',
                '.int',
                '.long',
                '.quad',
        ):
            self._data_items(head, rest)
        elif head == '.ascii':
            self._ascii(rest, terminate=False)
        elif head == '.asciz' or head == '.string':
            self._ascii(rest, terminate=True)
        elif head == '.fill':
            self._fill(rest)
        elif head == '.zero' or head == '.space' or head == '.skip':
            self._zero(rest)
        elif head == '.comm':
            self._comm(rest)
        elif head in (
                '.file',
                '.loc',
                '.cfi_startproc',
                '.cfi_endproc',
                '.cfi_def_cfa_offset',
                '.cfi_offset',
                '.ident',
                '.weak',
                '.hidden',
                '.local',
                '.set',
                '.addrsig',
                '.addrsig_sym',
                '.subsections_via_symbols',
                '.build_version',
                '.p2alignw',
        ):
            pass  # debug/cfi/misc directives consciously dropped
        else:
            raise UnsupportedFeatureError(f'unsupported directive: {head}')

    def _switch(self, kind: SectionKind | None) -> None:
        if kind is None:
            self._ignoring = True
            self._cur = None
            return
        self._ignoring = False
        self._cur = self._section(kind)

    def _align(self, alignment: int) -> None:
        if alignment <= 0 or (alignment & (alignment - 1)) != 0 or alignment > (1 << 24):
            raise AsmParseError(f'invalid alignment: {alignment}')
        if self._ignoring or self._cur is None:
            return
        self._cur.buffer.align(alignment, self._align_filler())
        # the section's own alignment is the strongest alignment it requests - this drives its address in the Mach-O
        # layout (and thus the displacements baked into section-relative relocations)
        self._sec_alignment[self._cur.kind] = max(self._sec_alignment.get(self._cur.kind, 1), alignment)

    def _align_filler(self) -> ta.Callable[[int], bytes]:
        if self._cur is not None and self._cur.kind is SectionKind.TEXT:
            if self._arch is Arch.AMD64:
                return nop_fill
            if self._arch is Arch.ARM64:
                return _arm64_nop_fill
        return bytes

    def _type(self, rest: str) -> None:
        name, _, kind = (p.strip() for p in rest.partition(','))
        if '@function' in kind or '%function' in kind:
            self._kinds[name] = SymbolKind.FUNCTION
        elif '@object' in kind or '%object' in kind:
            self._kinds[name] = SymbolKind.OBJECT

    def _size(self, rest: str) -> None:
        name, _, expr = (p.strip() for p in rest.partition(','))
        # qbe emits `.size name, .-name`; we only record literal sizes, ignoring the dot-expression form
        try:
            self._sizes[name] = int(expr, 0)
        except ValueError:
            pass

    def _data_items(self, head: str, rest: str) -> None:
        if self._ignoring or self._cur is None:
            return
        size = data_item_size(self._arch, head)
        for item in _split_top(rest):
            self._data_item(item.strip(), size)

    def _try_emit_label_diff(self, st: _SecState, item: str, size: int) -> bool:
        m = _LABEL_DIFF_RE.match(item)
        if m is None:
            return False
        lhs = unquote_name(m.group(1))
        rhs = unquote_name(m.group(2))
        try:
            int(rhs, 0)
            return False  # `sym - imm` is a symbol-plus-offset relocation, not a label difference.
        except ValueError:
            pass
        if self._label_section.get(lhs) is not st.kind or self._label_section.get(rhs) is not st.kind:
            return False
        addend = 0
        if m.group(3) is not None and m.group(4) is not None:
            try:
                imm = int(m.group(4).strip(), 0)
            except ValueError:
                return False
            addend = imm if m.group(3) == '+' else -imm
        la = self._label(st, lhs)
        lb = self._label(st, rhs)
        mask = (1 << (size * 8)) - 1

        def _patch_diff(
                _pc: int,
                resolve: ta.Callable[[Label], int],
                _la: Label = la,
                _lb: Label = lb,
                _add: int = addend,
                _sz: int = size,
                _mask: int = mask,
        ) -> bytes:
            return ((resolve(_la) - resolve(_lb) + _add) & _mask).to_bytes(_sz, 'little')

        st.buffer.put_patch(size, _patch_diff)
        return True

    def _data_item(self, item: str, size: int) -> None:
        st = check.not_none(self._cur)
        try:
            value = int(item, 0)
            st.buffer.put((value & ((1 << (size * 8)) - 1)).to_bytes(size, 'little'))
            return
        except ValueError:
            pass
        if self._try_emit_label_diff(st, item, size):
            return
        # a symbol reference (sym, sym+off) -> an absolute relocation of this width
        ref = _parse_symbol(item)
        kind = abs_kind(self._arch, size)
        st.buffer.put(bytes(size), [Relocation(0, kind, ref.name, ref.addend)])

    def _ascii(self, rest: str, *, terminate: bool) -> None:
        if self._ignoring or self._cur is None:
            return
        data = b''.join(_decode_string(s) for s in _split_top(rest))
        if terminate:
            data += b'\x00'
        self._cur.buffer.put(data)

    def _fill(self, rest: str) -> None:
        if self._ignoring or self._cur is None:
            return
        parts = [p.strip() for p in rest.split(',')]
        repeat = int(parts[0], 0)
        size = int(parts[1], 0) if len(parts) > 1 else 1
        value = int(parts[2], 0) if len(parts) > 2 else 0
        if repeat < 0 or size < 0 or size > 8 or repeat * size > (256 * 1024 * 1024):
            raise AsmParseError(f'invalid .fill arguments: repeat={repeat}, size={size}')
        if repeat == 0 or size == 0:
            return
        unit = (value & ((1 << (size * 8)) - 1)).to_bytes(size, 'little')
        self._cur.buffer.put(unit * repeat)

    def _zero(self, rest: str) -> None:
        if self._ignoring or self._cur is None:
            return
        count = int(rest.split(',', maxsplit=1)[0], 0)
        if count < 0 or count > (256 * 1024 * 1024):
            raise AsmParseError(f'invalid zero/space size: {count}')
        if count:
            self._cur.buffer.put(bytes(count))

    def _comm(self, rest: str) -> None:
        parts = [p.strip() for p in rest.split(',')]
        name = parts[0]
        size = int(parts[1], 0)
        align = int(parts[2], 0) if len(parts) > 2 else 1
        if size < 0 or align <= 0 or (align & (align - 1)) != 0 or align > (1 << 24):
            raise AsmParseError(f'invalid .comm arguments: size={size}, align={align}')
        self._module.define_common_symbol(name, size, alignment=align)

    # finalization

    def _finish(self) -> None:
        for kind in SectionKind:
            st = self._secs.get(kind)
            if st is None:
                continue
            frag = st.buffer.finish()
            sec = self._module.section(kind)
            if (al := self._sec_alignment.get(kind)) is not None:
                sec.request_alignment(al)
            if kind.is_zerofill:
                base = sec.reserve(len(frag.data)) if frag.data else 0
            else:
                base = sec.put(frag.data, self._section_relocations(frag))
            for name, off in self._sorted_labels(frag, st):
                self._module.add_symbol(self._make_symbol(name, kind, base + off))

    def _section_relocations(self, frag: ta.Any) -> list[Relocation]:
        out = []
        for r in frag.relocations:
            if isinstance(r.target, Label):
                raise AsmParseError(f'unresolved local label in relocation: {r.target!r}')
            out.append(r)
        return out

    def _sorted_labels(self, frag: ta.Any, st: _SecState) -> list[tuple[str, int]]:
        return sorted(
            ((n, frag.label_offsets[l]) for n, l in st.labels.items() if l in frag.label_offsets),
            key=lambda x: x[1],
        )

    def _make_symbol(self, name: str, kind: SectionKind, offset: int) -> ta.Any:
        binding = SymbolBinding.GLOBAL if name in self._globals else SymbolBinding.LOCAL
        return Symbol(
            name,
            binding,
            self._kinds.get(name, SymbolKind.NONE),
            SectionSymbolDef(
                self._module.section(kind),
                offset,
            ),
            self._sizes.get(name, 0),
        )


def _split_top(text: str) -> list[str]:
    out: list[str] = []
    depth = 0
    start = 0
    in_str = False
    for i, c in enumerate(text):
        if c == '"':
            in_str = not in_str
        elif c == '(' and not in_str:
            depth += 1
        elif c == ')' and not in_str:
            depth -= 1
        elif c == ',' and depth == 0 and not in_str:
            out.append(text[start:i])
            start = i + 1
    out.append(text[start:])
    return [o for o in out if o.strip()]


def _decode_string(tok: str) -> bytes:
    tok = tok.strip()
    if not (tok.startswith('"') and tok.endswith('"')):
        raise AsmParseError(f'expected a string literal: {tok!r}')
    body = tok[1:-1]
    return body.encode('utf-8').decode('unicode_escape').encode('latin-1')


def assemble_text(src: str, arch: Arch, *, dialect: AsmDialect = AsmDialect.ELF) -> Module:
    return TextAssembler(arch, dialect=dialect).assemble(src)


def _arm64_nop_fill(size: int) -> bytes:
    check.arg(size % 4 == 0, 'arm64 code alignment must be a multiple of 4')
    return b'\x1f\x20\x03\xd5' * (size // 4)  # nop
