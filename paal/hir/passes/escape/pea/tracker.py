"""Cross-block escape, mutation, destructor-capture, and resumed-block tracking for PEA finalization."""
from ....ir.graphs import Block
from ....ir.ops import Op
from ....ir.values import Value
from .effects import ResumedCut
from .model import VId


##


class PeaEscapeTracker:
    """Global cross-block escape, coupling, destructor-capture, and resumed-block bookkeeping for one PEA round."""

    def __init__(self) -> None:
        super().__init__()

        self.resumed_cuts: dict[Block, ResumedCut] = {}
        self.skipped_cold_blocks: set[Block] = set()
        self.resumed_blocks: set[Block] = set()
        self.vid_at_resumed: set[tuple[Block, VId]] = set()
        self.vid_mutated_blocks: dict[VId, set[Block]] = {}
        self.vid_borrowed_locals: dict[VId, list[tuple[int, Block, Op, Block, Op]]] = {}

        self.unwrapped_boxes: dict[VId, list[tuple[Block, Op]]] = {}
        self.stolen_scalar_box_loads: set[tuple[VId, Op]] = set()

        self.folded_vids: set[VId] = set()
        self.escaped_at_def_only: dict[VId, bool] = {}
        self.never_virtual_vids: set[VId] = set()

        self.vid_dtor_caps: dict[VId, list[Value]] = {}
        self.dtor_cap_owners: dict[Value, set[VId]] = {}
        self.vid_proven_nofin_caps: dict[VId, set[Value]] = {}
        self.vid_dtor_rel_blocks: dict[VId, set[Block]] = {}
        self.coupled_vids: list[tuple[VId, tuple[VId, ...]]] = []
