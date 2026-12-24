"""Virtual-object allocation table, loop convergence metadata, and localized PEA configuration."""
from .....utils import dataclasses as dc
from ....ir.graphs import Block
from ....ir.ops import Op
from ....ir.reps import Rep
from ....ir.values import Phi
from ....ir.values import Value
from .cfgindex import PeaCfgIndex
from .model import FieldKey
from .model import ObjectDesc
from .model import VId


##


MAX_LOOP_ITERS: int = 6
MAX_ANALYSIS_ROUNDS: int = 4
MAX_CANDIDATES: int = 128


@dc.dataclass(frozen=True, slots=True)
class PeaConfig:
    """Localized tuning knobs for Partial Escape Analysis."""

    max_rounds: int = MAX_ANALYSIS_ROUNDS
    max_loop_iters: int = MAX_LOOP_ITERS
    max_candidates: int = MAX_CANDIDATES


DEFAULT_PEA_CONFIG = PeaConfig()


@dc.dataclass(slots=True)
class LoopMeta:
    """Per-natural-loop convergence metadata tracked across bounded speculative fixpoint iterations."""

    header: Block = dc.field() | dc.field_options(repr_fn='short')
    body: set[Block] = dc.field() | dc.field_options(repr_fn='short')
    entry_preds: list[Block] = dc.field() | dc.field_options(repr_fn='short')
    back_preds: list[Block] = dc.field() | dc.field_options(repr_fn='short')
    # Objects forced to escape before entering `header` on re-iteration
    forced_escape_vids: set[VId] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    # Locals forced to materialize before entering `header`
    forced_escape_locals: set[int] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    # Refined loop-header field reps from prior pass: (tag, vid_or_local_idx, field_key) -> Rep
    refined_reps: dict[tuple[str, int, FieldKey], Rep] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    # Loop-header synthetic vid allocated for rebound locals: local_idx -> (vid, desc)
    rebound_locals: dict[int, tuple[VId, ObjectDesc]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    # Loop-header IR Phis rebound across back-edges (sharing `syn_vid` with a matching rebound local if present!)
    rebound_phis: dict[Phi, tuple[VId, ObjectDesc, bool]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    # Loop-header IR Phis forced to materialize on entry/back-edges
    forced_escape_phis: set[Phi] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    # Local slots that may hold a real Python object on >=1 back-edge (so loop body cannot assume slot is NULL/virtual)
    real_slots: set[int] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')


class VirtualObjectTable:
    """Allocation registry, round constraints, loop metadata, and pure value caches for one PEA round."""

    def __init__(
            self,
            cfg: PeaCfgIndex,
            *,
            skip_allocs: frozenset[Op] = frozenset(),
            no_half_virtual: frozenset[tuple[Op, Block]] = frozenset(),
            config: PeaConfig = DEFAULT_PEA_CONFIG,
    ) -> None:
        super().__init__()

        self.config = config
        self.skip_allocs = skip_allocs
        self.no_half_virtual = no_half_virtual
        self.rejected_half_virtual: set[tuple[Op, Block]] = set()

        self.nofin_cache: dict[Value, bool] = {}
        self.dup_base_cache: dict[Value, Value] = {}

        self.loop_meta: dict[Block, LoopMeta] = {}
        for hdr, body in cfg.loops_raw.items():
            entry_preds = [p for p in hdr.preds if p in cfg.rpo_idx and p not in body]
            back_preds = [p for p in hdr.preds if p in body]
            if entry_preds and back_preds:
                self.loop_meta[hdr] = LoopMeta(
                    header=hdr,
                    body=body,
                    entry_preds=entry_preds,
                    back_preds=back_preds,
                )

        self.next_vid: int = 0
        self._alloc_to_vid: dict[Op, VId] = {}
        self.descs: dict[VId, ObjectDesc] = {}
        self.vid_def_block: dict[VId, Block] = {}

    def alloc_vid(self, desc: ObjectDesc, op: Op | None = None, *, def_block: Block | None = None) -> VId:
        if op is not None and op in self._alloc_to_vid:
            vid = self._alloc_to_vid[op]
            self.descs[vid] = desc
            self.vid_def_block[vid] = def_block if def_block is not None else desc.alloc_block
            return vid

        vid = self.next_vid
        self.next_vid += 1
        self.descs[vid] = desc
        self.vid_def_block[vid] = def_block if def_block is not None else desc.alloc_block
        if op is not None:
            self._alloc_to_vid[op] = vid
        return vid
