"""
Per-function / per-inline-frame MIR emission state (`MirEmitState`) replacing ad-hoc attribute save/restore tuples.
"""
import typing as ta

from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Alloc
from paal.mir.nodes import Phi as MirPhi
from paal.mir.nodes import Temp
from paal.mir.nodes import Value
from paal.utils import dataclasses as dc

from ...sema.nodes import SFn
from ...sema.types import SType


##


@dc.dataclass(frozen=True, slots=True)
class MirRaiiEntry:
    guard_slot: Temp
    exit_fn: str


@dc.dataclass(slots=True)
class MirEmitState:
    b: FunctionBuilder
    mod_fns: ta.Mapping[str, SFn]
    lbl_prefix: str
    cur_lbl: str
    ret_ty: SType
    inline_exit: str | None
    exact_types: dict[str, int]
    lbl_seq: int = 0
    terminated: bool = False
    inline_rets: list[tuple[str, Value]] = dc.field(default_factory=list)
    locals: dict[str, tuple[Temp, SType]] = dc.field(default_factory=dict)
    break_stack: list[tuple[str, int]] = dc.field(default_factory=list)
    continue_stack: list[tuple[str, int]] = dc.field(default_factory=list)
    raii_scopes: list[list[MirRaiiEntry]] = dc.field(default_factory=lambda: [[]])
    block_stack: list[tuple[str, str, int]] = dc.field(default_factory=list)

    def fresh_lbl(self, base: str) -> str:
        idx = self.lbl_seq
        self.lbl_seq += 1
        return f'{self.lbl_prefix}{base}{idx}'

    def switch(self, lbl: str, *, cold: bool = False) -> None:
        self.b.block(lbl, cold=cold)
        self.cur_lbl = lbl
        self.terminated = False

    def alloc_entry(self, size: int) -> Temp:
        dst = self.b.tmp()
        entry = self.b.fn.blocks[0]
        idx = 0
        while idx < len(entry.insts) and isinstance(entry.insts[idx], MirPhi):
            idx += 1
        entry.insts.insert(idx, Alloc(dst, max(size, 8)))
        return dst
