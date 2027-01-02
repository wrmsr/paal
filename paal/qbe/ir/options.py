"""Typed compilation options, immutable debug flags, source location, and callback aliases for QBE."""
import typing as ta

from ...utils import dataclasses as dc
from ..lite.types import StackMapLoc


StackMapSink: ta.TypeAlias = ta.Callable[[str, int, tuple[StackMapLoc, ...]], None]


##


@dc.dataclass(frozen=True, slots=True)
class CompileOptions:
    """
    Strongly-typed QBE compilation flags (all default False so default CLI output stays byte-identical to upstream QBE).
    """

    # Caller promises every temp has a single dominating def (skips quadratic phi insertion).
    ssa_input: bool = False
    # Preserve IL `#` comments on blocks and write them after block labels in text assembly.
    comments: bool = False
    # Emit text-only code with no `.rodata` float-constant section (paal JIT mode).
    textonly: bool = False
    # Caller promises IL/records are already well-formed and well-typed (skips builder validation & ssacheck).
    trusted_ir: bool = False
    # Fast Tier-1 compile mode (skips alias/load_opt/coalesce/ifconvert/remat/cold-spill-sinking).
    fast: bool = False
    # Preserve frame pointer even on leaf functions.
    no_omit_fp: bool = False
    # Emit DWARF CFI `.eh_frame` unwind tables in binary `AsmOut` mode.
    emit_eh_frame: bool = False
    # Run differential verification snapshots inside `Analyses` on every reused fact.
    verify_analyses: bool = False
    # Enable loop auto-vectorization pass (off by default to preserve upstream QBE output).
    vectorize: bool = False
    # Allow reassociation of floating-point reductions during auto-vectorization.
    vectorize_fast_math: bool = False

    @classmethod
    def for_jit(
            cls,
            *,
            comments: bool = False,
            trusted_ir: bool = False,
            fast: bool = False,
            no_omit_fp: bool = False,
            emit_eh_frame: bool = False,
            verify_analyses: bool = False,
            vectorize: bool = False,
            vectorize_fast_math: bool = False,
    ) -> CompileOptions:
        return cls(
            ssa_input=True,
            comments=comments,
            textonly=True,
            trusted_ir=trusted_ir,
            fast=fast,
            no_omit_fp=no_omit_fp,
            emit_eh_frame=emit_eh_frame,
            verify_analyses=verify_analyses,
            vectorize=vectorize,
            vectorize_fast_math=vectorize_fast_math,
        )


DEFAULT_OPTIONS = CompileOptions()


@dc.dataclass(frozen=True, slots=True)
class DebugFlags:
    """Immutable per-pass debug-dump flags corresponding to QBE's `-d <letters>` CLI option."""

    parse: bool = False  # P
    cfg: bool = False    # C
    ssa: bool = False    # N
    mem: bool = False    # M
    gvn: bool = False    # G
    ifopt: bool = False  # K
    vect: bool = False   # V
    abi: bool = False    # A
    isel: bool = False   # I
    live: bool = False   # L
    spill: bool = False  # S
    rega: bool = False   # R
    other: frozenset[str] = frozenset()

    @classmethod
    def from_str(cls, spec: str) -> DebugFlags:
        letters = {c.upper() for c in spec if c.isalpha()}
        known = {'P', 'C', 'N', 'M', 'G', 'K', 'V', 'A', 'I', 'L', 'S', 'R'}
        return cls(
            parse='P' in letters,
            cfg='C' in letters,
            ssa='N' in letters,
            mem='M' in letters,
            gvn='G' in letters,
            ifopt='K' in letters,
            vect='V' in letters,
            abi='A' in letters,
            isel='I' in letters,
            live='L' in letters,
            spill='S' in letters,
            rega='R' in letters,
            other=frozenset(letters - known),
        )

    @property
    def any(self) -> bool:
        return bool(
            self.parse or
            self.cfg or
            self.ssa or
            self.mem or
            self.gvn or
            self.ifopt or
            self.vect or
            self.abi or
            self.isel or
            self.live or
            self.spill or
            self.rega or
            self.other,
        )


EMPTY_DEBUG = DebugFlags()


@dc.dataclass(slots=True)
class SourceLoc:
    """Frontend parse/build source location reported in `QbeParseError` messages."""

    path: str = '-'
    line: int = 0
