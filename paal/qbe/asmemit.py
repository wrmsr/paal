"""
Emission through asm - not in C. The target emitters' twins (amd64/asmemit.py, arm64/asmemit.py) assemble each
function with asm's assemblers instead of writing asm text, and ``AsmOut`` gathers those functions, the data
definitions and the float-constant stash into a asm Module: the module asm's text frontend builds from emit.py's
text, without the text.

Every function goes through one assembler, as the text frontend assembles the whole text section in one buffer, so
padding, branch relaxation and offsets come out the same. What differs is what a module records, not its bytes: a call
to a function stays a relocation here where the text frontend resolves a same-section local one in place, and only
functions, data and constants get symbols, not every label. Linked, the two are the same image (tests/test_asmemit.py).

Debug info (``dbgfile``/``dbgloc``) and comments have no code and are dropped. Thread-local storage, which asm does
not support, raises.
"""
import typing as ta

from ..asm.arches import Arch
from ..asm.assembling import AssemblerBase
from ..asm.errors import UnsupportedFeatureError
from ..asm.labels import Label
from ..asm.modules import Module
from ..asm.relocations import Relocation
from ..asm.relocations import RelocationKind
from ..asm.sections import Section
from ..asm.sections import SectionKind
from ..asm.symbols import SectionSymbolDef
from ..asm.symbols import Symbol
from ..asm.symbols import SymbolBinding
from ..asm.symbols import SymbolKind
from .bits import MASK64
from .check import check
from .check import die
from .check import err
from .emit import _stash  # noqa: PLC2701
from .types import CBITS
from .types import DB
from .types import DEND
from .types import DH
from .types import DL
from .types import DSTART
from .types import DW
from .types import DZ
from .types import RCON
from .types import Con
from .types import Dat
from .types import Lnk
from .types import StackMapLoc
from .util import Context
from .util import ContextKey


##


def symbol_name(ctx: Context, name: str) -> str:
    """A symbol's name as the asm text spells it: the target's prefix, unless quoted (then the quotes are syntax)."""

    if name.startswith('"'):
        return name[1:-1]
    return ctx.T.assym + name


def _section_kind(name: str) -> SectionKind:
    # an explicit `section "..."` (the text frontend's spellings; anything else is refused there too)
    base = name.split(',', maxsplit=1)[0].strip().strip('"')
    if base == '.text' or name.startswith('__TEXT,__text'):
        return SectionKind.TEXT
    if base == '.data' or name.startswith('__DATA,__data'):
        return SectionKind.DATA
    if base == '.bss' or name.startswith('__DATA,__bss'):
        return SectionKind.BSS
    if base.startswith('.rodata') or name.startswith(('__TEXT,__const', '__TEXT,__literal')):
        return SectionKind.RODATA
    raise UnsupportedFeatureError(f'unsupported section: {name!r}')


def _lnk_section(ctx: Context, lnk: Lnk, default: SectionKind) -> SectionKind:
    # emit.py's emitlnk, section choice
    if lnk.thread:
        raise UnsupportedFeatureError('thread-local storage is not supported')
    if lnk.sec is None:
        return default
    return _section_kind(lnk.sec if lnk.secf is None else f'{lnk.sec},{lnk.secf}')


_DAT_SIZES: ta.Mapping[int, int] = frozendict({
    DB: 1,
    DH: 2,
    DW: 4,
    DL: 8,
})


def _abs_kind(arch: Arch, size: int) -> RelocationKind:
    if arch is Arch.AMD64:
        from ..asm.amd64.relocationkinds import Amd64RelocationKind  # noqa: PLC0415
        if size == 8:
            return Amd64RelocationKind.ABS64
        if size == 4:
            return Amd64RelocationKind.ABS32

    elif arch is Arch.ARM64:
        from ..asm.arm64.fields import Arm64RelocationKind  # noqa: PLC0415
        if size == 8:
            return Arm64RelocationKind.ABS64

    raise UnsupportedFeatureError(f'no absolute relocation for a {size}-byte data item on {arch.value}')


def _decode_string(lit: str) -> bytes:
    # a data string as the text frontend reads `.ascii "..."`
    return lit[1:-1].encode('utf-8').decode('unicode_escape').encode('latin-1')


##
# The memo of assembled instructions the target emitters share.
#
# Jitted code repeats itself: the same instruction over the same registers, slots and constants recurs all through a
# function, and from one function to the next. So what a target's `_emitins` assembles for an Ins is kept, under a key
# holding everything of the Ins its emission reads, and an Ins met before costs a lookup - no template, no operands, no
# encoding. A memo is per flavor: whatever else, outside the Ins, the emission depends on (each emitter says what).
#
# A memo belongs to the Context. Independent compiles never mutate shared caches or keep one another's instruction
# keys alive. A memo that reaches INS_MEMO_MAX entries starts over, bounding a reused Context's storage too.


INS_MEMO_MAX = 1 << 15

InsMemo: ta.TypeAlias = dict[ta.Hashable, bytes]


class _ins_memos(ContextKey[dict[ta.Hashable, InsMemo]]):  # noqa: N801
    _default = ContextKey.Factory(lambda _: {})


# an instruction as asm's encoders hand it over: its bytes, its relocations
Encoded: ta.TypeAlias = tuple[bytes, ta.Sequence[Relocation]]


def ins_memo(ctx: Context, flavor: ta.Hashable) -> InsMemo:
    """A flavor's memo within this compilation context."""

    memos = ctx[_ins_memos]
    try:
        return memos[flavor]
    except KeyError:
        return memos.setdefault(flavor, {})


def forget_ins_memos(ctx: Context) -> None:
    """Empty this context's instruction memos."""

    for memo in ctx[_ins_memos].values():
        memo.clear()


def con_key(c: Con) -> ta.Hashable:
    """
    A constant operand's part of a memo key: its bits - or None for what is not to be keyed on: a symbol's address
    (which relocates, and whose name is the compile's own), and bits that are not exactly an int (asm tells a bool or
    a float from the int it equals, which a key would not).
    """

    if c.type == CBITS and type(c.bits) is int:
        return (RCON, c.bits)
    return None


def remember(memo: InsMemo, key: ta.Hashable, encoded: ta.Sequence[Encoded]) -> None:
    """Keep what an Ins assembled to - unless its key has a None in it (a ref not to be keyed on), or it relocates."""

    if type(key) is tuple and None in key:
        return

    for _, relocations in encoded:
        if relocations:
            return

    if len(memo) >= INS_MEMO_MAX:
        memo.clear()
    memo[key] = b''.join([data for data, _ in encoded])


##


def _make_assembler(arch: Arch) -> AssemblerBase:
    if arch is Arch.AMD64:
        from ..asm.amd64.assembler import Amd64Assembler  # noqa: PLC0415
        return Amd64Assembler()

    if arch is Arch.ARM64:
        from ..asm.arm64.assembler import Arm64Assembler  # noqa: PLC0415
        return Arm64Assembler()

    raise UnsupportedFeatureError(f'unsupported arch: {arch!r}')


class _Function(ta.NamedTuple):
    name: str
    start: Label
    end: Label
    export: bool


class AsmOut:
    """Where the asm emitters put a compile: functions through one assembler, data straight into module sections."""

    def __init__(self, arch: Arch) -> None:
        super().__init__()

        self._arch = arch
        self._module = Module()
        self._asm = _make_assembler(arch)
        self._text_alignment = 1
        self._functions: list[_Function] = []
        self._finished = False

        # the data definition being emitted (emit.py's emitdat state: the leading run of zeros, -1 once data started)
        self._zero = 0
        self._dsec: Section | None = None
        self._stackmaps: dict[str, dict[int, tuple[StackMapLoc, ...]]] = {}

    @property
    def arch(self) -> Arch:
        return self._arch

    @property
    def assembler(self) -> AssemblerBase:
        return self._asm

    @property
    def stackmaps(self) -> dict[str, dict[int, tuple[StackMapLoc, ...]]]:
        return self._stackmaps

    def record_stackmaps(self, fn_name: str, sites: dict[int, tuple[StackMapLoc, ...]]) -> None:
        self._stackmaps[fn_name] = sites

    # functions (emit.py's emitfnlnk / elf_emitfnfin)

    def begin_function(self, ctx: Context, name: str, lnk: Lnk) -> None:
        check(not self._finished)
        if _lnk_section(ctx, lnk, SectionKind.TEXT) is not SectionKind.TEXT:
            raise UnsupportedFeatureError(f'function {name} outside the text section')

        if lnk.align:
            self._asm.align(lnk.align)
            self._text_alignment = max(self._text_alignment, lnk.align)

        sym = symbol_name(ctx, name)
        self._functions.append(_Function(sym, self._asm.bind(name=sym), self._asm.label(), lnk.export))

    def end_function(self) -> None:
        self._asm.bind(self._functions[-1].end)

    # data (emit.py's emitdat)

    def _define(self, ctx: Context, d: Dat, kind: SectionKind) -> Section:
        lnk = ta.cast(Lnk, d.lnk)
        sec = self._module.section(kind)
        if lnk.align:
            sec.align_to(lnk.align)
        self._module.define_symbol(
            symbol_name(ctx, d.name),
            kind,
            sec.size,
            binding=SymbolBinding.GLOBAL if lnk.export else SymbolBinding.LOCAL,
        )
        return sec

    def emitdat(self, ctx: Context, d: Dat) -> None:
        check(not self._finished)
        if d.type == DSTART:
            self._zero = 0
            self._dsec = None

        elif d.type == DEND:
            lnk = ta.cast(Lnk, d.lnk)
            if lnk.common:
                if self._zero == -1:
                    die('invalid common data definition')
                self._module.define_common_symbol(symbol_name(ctx, d.name), self._zero, alignment=lnk.align or 1)

            elif self._zero != -1:
                kind = _lnk_section(ctx, lnk, SectionKind.BSS)
                sec = self._define(ctx, d, kind)
                if kind.is_zerofill:
                    sec.reserve(self._zero)
                else:
                    sec.put(bytes(self._zero))

        elif d.type == DZ:
            if self._zero != -1:
                self._zero += d.num
            else:
                ta.cast(Section, self._dsec).put(bytes(d.num))

        else:
            if self._zero != -1:
                self._dsec = self._define(ctx, d, _lnk_section(ctx, ta.cast(Lnk, d.lnk), SectionKind.DATA))
                if self._zero > 0:
                    self._dsec.put(bytes(self._zero))
                self._zero = -1

            sec = ta.cast(Section, self._dsec)
            size = _DAT_SIZES[d.type]
            if d.isstr:
                if d.type != DB:
                    err(ctx, "strings only supported for 'b' currently")
                sec.put(_decode_string(d.str_))

            elif d.isref:
                rel = Relocation(0, _abs_kind(self._arch, size), symbol_name(ctx, d.ref_name), d.ref_off)
                sec.put(bytes(size), [rel])

            else:
                sec.put((d.num & ((1 << (size * 8)) - 1)).to_bytes(size, 'little'))

    # the end (emit.py's emitfin)

    def _flush_stash(self, ctx: Context) -> None:
        stash = ctx[_stash]
        if not stash:
            return
        sec = self._module.section(SectionKind.RODATA)
        for lg in (4, 3, 2):
            for i, b in enumerate(stash):
                if b.size != 1 << lg:
                    continue
                sec.align_to(1 << lg)
                self._module.define_symbol(f'{ctx.T.asloc}fp{i}', SectionKind.RODATA, sec.size)
                if lg == 4:
                    sec.put((b.n & MASK64).to_bytes(8, 'little') + bytes(8))

                elif lg == 3:
                    sec.put((b.n & MASK64).to_bytes(8, 'little'))

                else:
                    sec.put((b.n & 0xFFFFFFFF).to_bytes(4, 'little'))

        stash.clear()

    def finish(self, ctx: Context) -> Module:
        """The float constants out, the functions placed: the module, complete."""

        check(not self._finished)
        self._finished = True
        self._flush_stash(ctx)
        if self._functions:
            frag = self._asm.finish()
            sec = self._module.section(SectionKind.TEXT)
            sec.request_alignment(self._text_alignment)
            base = sec.put(frag.data, frag.relocations)
            for f in self._functions:
                start = frag.label_offsets[f.start]
                self._module.add_symbol(Symbol(
                    f.name,
                    SymbolBinding.GLOBAL if f.export else SymbolBinding.LOCAL,
                    SymbolKind.FUNCTION,
                    SectionSymbolDef(sec, base + start),
                    frag.label_offsets[f.end] - start,
                ))

        return self._module
