"""
Emission through asm - not in C. The target emitters' twins (amd64/asmemit.py, arm64/asmemit.py) assemble each
function with asm's assemblers instead of writing asm text, and ``AsmOut`` gathers those functions, the data
definitions and the float-constant stash into a asm Module: the module asm's text frontend builds from emit.py's
text, without the text.

Every function goes through one assembler, as the text frontend assembles the whole text section in one buffer, so
padding, branch relaxation and offsets come out the same. What differs is what a module records, not its bytes: a call
to a function stays a relocation here where the text frontend resolves a same-section local one in place, and only
functions, data and constants get symbols, not every label. Linked, the two are the same image (tests/test_asmemit.py).

Debug info (``dbgfile``/``dbgloc``) is recorded into a DWARF v4 ``.debug_line`` section when present; comments have no
code and are dropped. Thread-local storage is lowered directly to native ELF/Mach-O TLS relocations.
"""
import typing as ta

from ...asm.arches import Arch
from ...asm.assembling import AssemblerBase
from ...asm.errors import UnsupportedFeatureError
from ...asm.labels import Label
from ...asm.lite.relocations import RelocationKind
from ...asm.modules import Module
from ...asm.objfmts.dwarf import CfiOp
from ...asm.objfmts.dwarf import FdeSpec
from ...asm.objfmts.dwarf import LineRow
from ...asm.objfmts.dwarf import SubprogramInfo
from ...asm.objfmts.dwarf import encode_debug_info
from ...asm.objfmts.dwarf import encode_debug_line
from ...asm.objfmts.dwarf import encode_eh_frame
from ...asm.relocations import Relocation
from ...asm.sections import Section
from ...asm.sections import SectionKind
from ...asm.symbols import SectionSymbolDef
from ...asm.symbols import Symbol
from ...asm.symbols import SymbolBinding
from ...asm.symbols import SymbolKind
from ...asm.warming import get_cache_warmer
from ..ir.bits import MASK64
from ..ir.check import check
from ..ir.check import die
from ..ir.check import err
from ..ir.emitstate import EmitKey
from ..ir.emitstate import EmitState
from ..ir.options import DEFAULT_OPTIONS
from ..ir.options import CompileOptions
from ..ir.types import CBITS
from ..ir.types import DB
from ..ir.types import DEND
from ..ir.types import DH
from ..ir.types import DL
from ..ir.types import DSTART
from ..ir.types import DW
from ..ir.types import DZ
from ..ir.types import RCON
from ..ir.types import Con
from ..ir.types import Dat
from ..ir.types import Lnk
from ..ir.types import Target
from ..lite.types import StackMapLoc
from .text import STASH_KEY


##


def symbol_name(target: Target, name: str) -> str:
    """A symbol's name as the asm text spells it: the target's prefix, unless quoted (then the quotes are syntax)."""

    if name.startswith('"'):
        return name[1:-1]
    return target.assym + name


def _section_kind(name: str) -> SectionKind:
    # an explicit `section "..."` (the text frontend's spellings; anything else is refused there too)
    clean = name.strip().strip('"')
    base = clean.split(',', maxsplit=1)[0].strip().strip('"')
    if base == '.text' or clean.startswith('__TEXT,__text'):
        return SectionKind.TEXT
    if base == '.data' or clean.startswith('__DATA,__data'):
        return SectionKind.DATA
    if base == '.bss' or clean.startswith('__DATA,__bss'):
        return SectionKind.BSS
    if base == '.tdata' or clean.startswith('__DATA,__thread_data'):
        return SectionKind.TDATA
    if base == '.tbss' or clean.startswith('__DATA,__thread_bss'):
        return SectionKind.TBSS
    if clean.startswith('__DATA,__thread_vars'):
        return SectionKind.TLV_VARS
    if base.startswith('.init_array') or clean.startswith('__DATA,__mod_init_func'):
        return SectionKind.INIT_ARRAY
    if base.startswith('.fini_array') or clean.startswith('__DATA,__mod_term_func'):
        return SectionKind.FINI_ARRAY
    if base.startswith('.rodata') or clean.startswith(('__TEXT,__const', '__TEXT,__literal')):
        return SectionKind.RODATA
    raise UnsupportedFeatureError(f'unsupported section: {name!r}')


def _section_priority(name: str) -> int | None:
    clean = name.strip().strip('"')
    base = clean.split(',', maxsplit=1)[0].strip().strip('"')
    for prefix in ('.init_array.', '.fini_array.'):
        if base.startswith(prefix):
            tail = base[len(prefix):]
            if tail.isdigit():
                return int(tail)
    return None


def _lnk_section(target: Target, lnk: Lnk, default: SectionKind) -> SectionKind:
    # emit.py's emitlnk, section choice
    if lnk.thread:
        if default is SectionKind.TEXT:
            raise UnsupportedFeatureError('thread-local functions are not supported')
        if target.apple:
            return SectionKind.TDATA
        return SectionKind.TDATA if default is SectionKind.DATA else SectionKind.TBSS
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
        from ...asm.arch.amd64.relocationkinds import Amd64RelocationKind  # noqa: PLC0415
        if size == 8:
            return Amd64RelocationKind.ABS64
        if size == 4:
            return Amd64RelocationKind.ABS32

    elif arch is Arch.ARM64:
        from ...asm.arch.arm64.lite.fields import Arm64RelocationKind  # noqa: PLC0415
        if size == 8:
            return Arm64RelocationKind.ABS64
        if size == 4:
            return Arm64RelocationKind.ABS32

    raise UnsupportedFeatureError(f'no absolute relocation for a {size}-byte data item on {arch.value}')


def _pcrel32_kind(arch: Arch) -> RelocationKind:
    if arch is Arch.AMD64:
        from ...asm.arch.amd64.relocationkinds import Amd64RelocationKind  # noqa: PLC0415
        return Amd64RelocationKind.PC32
    if arch is Arch.ARM64:
        from ...asm.arch.arm64.lite.fields import Arm64RelocationKind  # noqa: PLC0415
        return Arm64RelocationKind.PREL32
    raise UnsupportedFeatureError(f'no 32-bit PC-relative relocation on {arch.value}')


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
InsMemoMap: ta.TypeAlias = dict[ta.Hashable, InsMemo]


class _ins_memos(EmitKey[InsMemoMap]):  # noqa: N801
    _default = EmitKey.Factory(lambda _: {})


def ins_memo(emit_state: EmitState, flavor: ta.Hashable) -> InsMemo:
    """A flavor's memo within this compilation's emission state."""

    memos = emit_state[_ins_memos]
    try:
        return memos[flavor]
    except KeyError:
        return memos.setdefault(flavor, {})


def set_ins_memos(emit_state: EmitState, memos: InsMemoMap) -> None:
    """Attach an externally owned flavor -> memo table to `emit_state` for cross-function reuse."""

    emit_state[_ins_memos] = memos


def forget_ins_memos(emit_state: EmitState) -> None:
    """Empty this emission state's instruction memos."""

    for memo in emit_state[_ins_memos].values():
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


def remember(memo: InsMemo, key: ta.Hashable, data: bytes) -> None:
    """Keep the relocation-free bytes of an instruction if all its operands can be keyed."""

    if type(key) is tuple and None in key:
        return
    if len(memo) >= INS_MEMO_MAX:
        memo.clear()
    memo[key] = data


T = ta.TypeVar('T')


class TemplateCache(ta.Generic[T]):
    """Compiled emission-template cache honoring `paal.asm.warming`'s deferred-warming policy."""

    __slots__ = (
        '_compile',
        'entries',
    )

    def __init__(self, compile_fn: ta.Callable[[str], T]) -> None:
        super().__init__()

        self._compile = compile_fn
        self.entries: dict[str, T] = {}

    def _warm(self, key: str) -> None:
        if key not in self.entries:
            self.entries.setdefault(key, self._compile(key))

    def populate(self, key: str) -> T:
        built = self._compile(key)
        warmer = get_cache_warmer()
        if warmer.should_defer():
            warmer.defer(self._warm, key)
            return built
        return self.entries.setdefault(key, built)

    def get(self, key: str) -> T:
        val = self.entries.get(key)
        if val is not None:
            return val
        return self.populate(key)


##


def _make_assembler(arch: Arch) -> AssemblerBase:
    if arch is Arch.AMD64:
        from ...asm.arch.amd64.assembler import Amd64Assembler  # noqa: PLC0415
        return Amd64Assembler()

    if arch is Arch.ARM64:
        from ...asm.arch.arm64.assembler import Arm64Assembler  # noqa: PLC0415
        return Arm64Assembler()

    raise UnsupportedFeatureError(f'unsupported arch: {arch!r}')


class _Function(ta.NamedTuple):
    name: str
    start: Label
    end: Label
    export: bool
    cfi: list[tuple[Label, CfiOp]]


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
        self._dbg_files: list[str] = []
        self._dbg_locs: list[tuple[Label, int, int, int]] = []

    def dbgfile(self, name: str) -> None:
        """Record a QBE `dbgfile` source filename (1-based index for subsequent `dbgloc` records)."""

        clean = name.strip()
        if len(clean) >= 2 and clean[0] == '"' and clean[-1] == '"':
            clean = clean[1:-1]
        self._dbg_files.append(clean)

    def dbgloc(self, line: int, col: int = 0) -> None:
        """Record a QBE `dbgloc` line/column position bound to the current machine-code offset."""

        if not self._dbg_files or line <= 0:
            return
        lbl = self._asm.bind()
        self._dbg_locs.append((lbl, len(self._dbg_files), line, max(0, col)))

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

    def record_cfi(self, op: CfiOp) -> None:
        """Record a DWARF CFI unwind operation bound to the current machine-code offset of the active function."""

        if not self._functions:
            return
        lbl = self._asm.bind()
        self._functions[-1].cfi.append((lbl, op))

    # functions (emit.py's emitfnlnk / elf_emitfnfin)

    def begin_function(self, target: Target, name: str, lnk: Lnk) -> None:
        check(not self._finished)
        if _lnk_section(target, lnk, SectionKind.TEXT) is not SectionKind.TEXT:
            raise UnsupportedFeatureError(f'function {name} outside the text section')

        if lnk.align:
            self._asm.align(lnk.align)
            self._text_alignment = max(self._text_alignment, lnk.align)

        sym = symbol_name(target, name)
        self._functions.append(_Function(sym, self._asm.bind(name=sym), self._asm.label(), lnk.export, []))

    def end_function(self) -> None:
        self._asm.bind(self._functions[-1].end)

    # data (emit.py's emitdat)

    def _define(self, target: Target, d: Dat, kind: SectionKind) -> Section:
        lnk = ta.cast(Lnk, d.lnk)
        if target.apple and lnk.thread:
            # Matches emit.py's emitlnk: descriptor in __thread_vars + data in __thread_data under sym$tlv$init.
            sym = symbol_name(target, d.name)
            init_sym = f'{sym}$tlv$init'
            vsec = self._module.section(SectionKind.TLV_VARS)
            self._module.define_symbol(
                sym,
                SectionKind.TLV_VARS,
                vsec.size,
                binding=SymbolBinding.GLOBAL if lnk.export else SymbolBinding.LOCAL,
            )
            abs8 = _abs_kind(self._arch, 8)
            vsec.put(bytes(8), [Relocation(0, abs8, '__tlv_bootstrap', 0)])
            vsec.put(bytes(8))
            vsec.put(bytes(8), [Relocation(0, abs8, init_sym, 0)])

            sec = self._module.section(SectionKind.TDATA)
            if lnk.align:
                sec.align_to(lnk.align)
            self._module.define_symbol(
                init_sym,
                SectionKind.TDATA,
                sec.size,
                binding=SymbolBinding.LOCAL,
            )
            return sec

        sec = self._module.section(kind)
        if lnk.align:
            sec.align_to(lnk.align)
        if kind in (SectionKind.INIT_ARRAY, SectionKind.FINI_ARRAY) and lnk.sec is not None:
            prio = _section_priority(lnk.sec)
            if prio is not None:
                sec.set_entry_priority(sec.size, prio)
        self._module.define_symbol(
            symbol_name(target, d.name),
            kind,
            sec.size,
            binding=SymbolBinding.GLOBAL if (lnk.export or lnk.common) else SymbolBinding.LOCAL,
        )
        return sec

    def emitdat(self, target: Target, d: Dat) -> None:
        check(not self._finished)
        if d.type == DSTART:
            self._zero = 0
            self._dsec = None

        elif d.type == DEND:
            lnk = ta.cast(Lnk, d.lnk)
            if lnk.common:
                if self._zero == -1:
                    die('invalid common data definition')
                if self._zero > 0:
                    self._module.define_common_symbol(symbol_name(target, d.name), self._zero, alignment=lnk.align or 1)
                else:
                    self._define(target, d, _lnk_section(target, lnk, SectionKind.BSS))

            elif self._zero != -1:
                kind = _lnk_section(target, lnk, SectionKind.BSS)
                sec = self._define(target, d, kind)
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
                self._dsec = self._define(target, d, _lnk_section(target, ta.cast(Lnk, d.lnk), SectionKind.DATA))
                if self._zero > 0:
                    self._dsec.put(bytes(self._zero))
                self._zero = -1

            sec = ta.cast(Section, self._dsec)
            size = _DAT_SIZES[d.type]
            if d.isstr:
                if d.type != DB:
                    err("strings only supported for 'b' currently")
                sec.put(_decode_string(d.str_))

            elif d.isref:
                rel = Relocation(0, _abs_kind(self._arch, size), symbol_name(target, d.ref_name), d.ref_off)
                sec.put(bytes(size), [rel])

            else:
                sec.put((d.num & ((1 << (size * 8)) - 1)).to_bytes(size, 'little'))

    # the end (emit.py's emitfin)

    def _flush_stash(self, target: Target, emit_state: EmitState) -> None:
        stash = emit_state[STASH_KEY]
        if not stash:
            return
        sec = self._module.section(SectionKind.RODATA)
        for lg in (4, 3, 2):
            for i, b in enumerate(stash):
                if b.size != 1 << lg:
                    continue
                sec.align_to(1 << lg)
                self._module.define_symbol(f'{target.asloc}fp{i}', SectionKind.RODATA, sec.size)
                if lg == 4:
                    sec.put((b.n & MASK64).to_bytes(8, 'little') + bytes(8))

                elif lg == 3:
                    sec.put((b.n & MASK64).to_bytes(8, 'little'))

                else:
                    sec.put((b.n & 0xFFFFFFFF).to_bytes(4, 'little'))

        stash.clear()

    def finish(
            self,
            target: Target,
            emit_state: EmitState,
            *,
            options: CompileOptions = DEFAULT_OPTIONS,
    ) -> Module:
        """The float constants out, the functions placed: the module, complete."""

        check(not self._finished)
        self._finished = True
        self._flush_stash(target, emit_state)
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

            if self._dbg_files and self._dbg_locs:
                first_fn = self._functions[0]
                first_start = frag.label_offsets[first_fn.start]
                raw_rows = sorted(
                    (
                        LineRow(base + frag.label_offsets[lbl], fidx, line, col)
                        for lbl, fidx, line, col in self._dbg_locs
                    ),
                    key=lambda r: r.offset,
                )
                # Anchor each function's prologue start and mark its first body dbgloc as `prologue_end` so
                # gdb/lldb land breakpoints cleanly on the first statement and step line-by-line!
                pref = target.assym
                subprogs: list[SubprogramInfo] = []
                rows: list[LineRow] = []
                for f in self._functions:
                    fstart = base + frag.label_offsets[f.start]
                    fend = base + frag.label_offsets[f.end]
                    src_name = f.name[len(pref):] if pref and f.name.startswith(pref) else f.name
                    fn_rows = [r for r in raw_rows if fstart <= r.offset < fend]
                    if fn_rows:
                        first_r = fn_rows[0]
                        dfile, dline = first_r.file_index, first_r.line
                        if first_r.offset > fstart:
                            rows.append(LineRow(fstart, dfile, dline, 0))
                        rows.append(LineRow(
                            first_r.offset,
                            first_r.file_index,
                            first_r.line,
                            first_r.column,
                            prologue_end=True,
                        ))
                        rows.extend(fn_rows[1:])
                    else:
                        dfile, dline = 1, 1
                    subprogs.append(SubprogramInfo(
                        symbol=f.name,
                        name=src_name,
                        size=max(0, fend - fstart),
                        low_pc=fstart if target.apple else 0,
                        decl_file=dfile,
                        decl_line=dline,
                        is_external=f.export,
                    ))

                cu_end = base + len(frag.data)
                dl_bytes, addr_off = encode_debug_line(
                    self._dbg_files,
                    rows,
                    end_offset=cu_end,
                    base_address=0,
                )
                abs8 = _abs_kind(self._arch, 8)
                dsec = self._module.section(SectionKind.DEBUG_LINE)
                dsec.put(dl_bytes, [Relocation(addr_off, abs8, first_fn.name, -first_start)])

                di = encode_debug_info(
                    self._dbg_files[0],
                    cu_size=cu_end - base,
                    subprograms=subprogs,
                    cu_low_pc=base if target.apple else 0,
                )
                asec = self._module.section(SectionKind.DEBUG_ABBREV)
                asec.put(di.abbrev_bytes)

                isec = self._module.section(SectionKind.DEBUG_INFO)
                if target.apple:
                    # Mach-O `.o` `__DWARF,__debug_info` carries in-place `__TEXT,__text` offsets (no relocs).
                    isec.put(di.info_bytes)
                else:
                    abs4 = _abs_kind(self._arch, 4)
                    info_relocs: list[Relocation] = [
                        Relocation(di.cu_low_pc_patch, abs8, first_fn.name, -first_start),
                        *(Relocation(poff, abs8, psym, 0) for psym, poff in di.subprogram_low_pc_patches),
                        Relocation(di.abbrev_off_patch, abs4, '$section$DEBUG_ABBREV', 0),
                        Relocation(di.stmt_list_patch, abs4, '$section$DEBUG_LINE', 0),
                    ]
                    isec.put(di.info_bytes, info_relocs)

            if options.emit_eh_frame:
                pcrel = not target.apple
                fdes: list[FdeSpec] = []
                fstarts: dict[str, int] = {}
                for f in self._functions:
                    fstart = frag.label_offsets[f.start]
                    fend = frag.label_offsets[f.end]
                    fstarts[f.name] = fstart
                    evs = [(frag.label_offsets[lbl] - fstart, op) for lbl, op in f.cfi]
                    fdes.append(FdeSpec(symbol=f.name, size=max(0, fend - fstart), events=evs))
                eh = encode_eh_frame(self._arch, fdes, pcrel_sdata4=pcrel)
                if eh.data:
                    rkind = _pcrel32_kind(self._arch) if pcrel else _abs_kind(self._arch, 8)
                    if pcrel:
                        # Reference the local `.text` STT_SECTION symbol + offset (matching GCC/Clang) so ELF
                        # `ld -shared` never rejects PC32 `.eh_frame` relocs against interposable global functions.
                        eh_relocs = [
                            Relocation(off, rkind, '$section$TEXT', fstarts[sym])
                            for off, sym in eh.pc_begin_relocs
                        ]
                    else:
                        eh_relocs = [Relocation(off, rkind, sym, 0) for off, sym in eh.pc_begin_relocs]
                    esec = self._module.section(SectionKind.EH_FRAME)
                    esec.request_alignment(8)
                    esec.put(eh.data, eh_relocs)

        return self._module
