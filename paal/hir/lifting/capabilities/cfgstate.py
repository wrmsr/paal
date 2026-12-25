"""
Layer-0 outer-function CFG state shared only by `JoinAndLoopLifter`, `ControlLifter`, `LandingBranchPolicy`, and
`Lifter`.
"""
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....sites.handlers import HandlerLandingInfo
from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.graphs import Dispatch
from ...ir.ops import Null
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ..tracking import Inline
from ..tracking import State
from .constants import _INTERPRETED
from .constants import _Join


##


@dc.dataclass(slots=True, weakref_slot=True)
class CfgState:
    """Mutable outer-function CFG block/join/loop/handler/landing state (zero collaborator references)."""

    by_label: dict[str, DecodedBlock] = dc.field() | dc.field_options(repr_fn='short')
    blocks: dict[str, Block] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    preds: dict[str, int] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    phi_home: dict[Phi, str] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    typed_loop_phis: dict[Phi, type] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    entry_states: dict[str, State] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    joins: dict[str, _Join] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    loops: dict[str, dict[int, Rep | None]] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    loop_unprofiled_ints: dict[str, set[int]] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    loop_members: dict[str, frozenset[str]] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    loop_reentered: set[str] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    loop_number_locals: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    handlers: set[str] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    in_handler: bool = False
    no_frameless_attrs: set[int] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    landings: dict[int, tuple[str, frozenset[str], HandlerLandingInfo]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    landing_pop_except_offsets: set[int] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    in_stopval_landing: bool = False
    landing_entries: dict[str, Block] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    dispatch: Dispatch | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    dispatch_at: Block | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    resumed: bool = False
    await_end: DecodedInstr | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    await_done: bool = False

    @classmethod
    def for_decoded(cls, decoded: DecodedCode) -> CfgState:
        return cls(by_label={b.label: b for b in decoded.blocks})

    @staticmethod
    def cut(block: DecodedBlock) -> int | None:
        """
        Where in a block the interpreter takes the frame for good: at an instruction this code never runs
        (_INTERPRETED) - the index of the first, if the block has one.
        """

        for at, instr in enumerate(block.instrs):
            if instr.opinfo.name in _INTERPRETED:
                return at
        return None

    def block_ways(self, block: DecodedBlock) -> tuple[str, ...]:
        """Where a block can go: bytecode edges plus exception handlers protecting its instructions."""

        cut = self.cut(block)
        ways = list(block.successors) if cut is None else []
        for instr in block.instrs if cut is None else block.instrs[:cut + 1]:
            if instr.handler is not None:
                label = f'bb{instr.handler.target}'
                if label in self.by_label and label not in ways:
                    ways.append(label)
        return tuple(ways)

    def is_static_null(self, v: Value, inline: Inline | None) -> bool:
        """
        Whether `v` is guaranteed to remain `Null` across loop iterations. In a generator (`self.resumed`), a
        `YIELD_VALUE` resume point added after lifting `FOR_ITER` can re-enter the loop with a CPython virtual
        iterator's tagged int in `stack[-1]`, so a loop-header `Phi` is only statically `Null` when `not self.resumed`.
        """

        if isinstance(v, Null):
            return True
        if self.resumed and inline is None:
            return False
        return isinstance(v, Phi) and bool(v.incoming) and all(isinstance(x, Null) for x in v.incoming)
