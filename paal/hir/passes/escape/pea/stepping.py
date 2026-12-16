"""Intra-block abstract transfer functions, folding, materialization, and snapshot planning for PEA."""
import typing as ta

from .....utils import check
from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import ForIter
from ....ir.graphs import Jump
from ....ir.graphs import Leave
from ....ir.graphs import Raise
from ....ir.graphs import Return
from ....ir.graphs import Send
from ....ir.graphs import Yield
from ....ir.ops import BackEdge
from ....ir.ops import BoolNot
from ....ir.ops import BoolOf
from ....ir.ops import BoolToInt
from ....ir.ops import BoxBool
from ....ir.ops import BoxFloat
from ....ir.ops import BoxInt
from ....ir.ops import BuildDict
from ....ir.ops import BuildList
from ....ir.ops import BuildTuple
from ....ir.ops import CallC
from ....ir.ops import CallRecord
from ....ir.ops import CheckBreaker
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Contains
from ....ir.ops import DictGet
from ....ir.ops import DictItem
from ....ir.ops import DictPop
from ....ir.ops import Dup
from ....ir.ops import FloatBinary
from ....ir.ops import FloatCompare
from ....ir.ops import GuardCell
from ....ir.ops import GuardCFunction
from ....ir.ops import GuardClassVersion
from ....ir.ops import GuardEmptyDict
from ....ir.ops import GuardFieldIs
from ....ir.ops import GuardFunction
from ....ir.ops import GuardGlobal
from ....ir.ops import GuardIs
from ....ir.ops import GuardListOrTuple
from ....ir.ops import GuardNoDict
from ....ir.ops import GuardNoFrameObject
from ....ir.ops import GuardNonNull
from ....ir.ops import GuardTupleLen
from ....ir.ops import GuardType
from ....ir.ops import GuardUnshadowed
from ....ir.ops import IntBinary
from ....ir.ops import IntCompare
from ....ir.ops import IsInstance
from ....ir.ops import IsInstanceKnown
from ....ir.ops import IsNone
from ....ir.ops import IsSame
from ....ir.ops import Item
from ....ir.ops import Length
from ....ir.ops import ListAppend
from ....ir.ops import ListExtend
from ....ir.ops import ListToTuple
from ....ir.ops import LoadField
from ....ir.ops import LoadLocal
from ....ir.ops import LoadMember
from ....ir.ops import MaterializeLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import Release
from ....ir.ops import Resumed
from ....ir.ops import StoreDictItem
from ....ir.ops import StoreField
from ....ir.ops import StoreListInt
from ....ir.ops import StoreLocal
from ....ir.ops import StoreMember
from ....ir.ops import SwapLocal
from ....ir.ops import Truth
from ....ir.ops import TupleCompare
from ....ir.ops import TupleEqual
from ....ir.ops import TypeOf
from ....ir.ops import UnboxFloat
from ....ir.ops import UnboxInt
from ....ir.ops import UnboxIntIndex
from ....ir.ops import UnboxNumber
from ....ir.ops import UnpackItem
from ....ir.ops import UnpackList
from ....ir.reps import Rep
from ....ir.states import CalleeFrame
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from ....lifting.tracking import IMMUTABLE_TYPES
from ....lifting.tracking import NO_FINALIZER
from ...guards import is_non_clobbering
from ..common import MEMBER_INT_BOUNDS
from ..common import VIRTUAL_OPS
from ..common import extract_tuple_index
from ..common import is_pending_safe_call
from ..common import state_has_ctor_inst
from ..common import term_state_of
from ..common import val_guaranteed_nofin
from .effects import FoldOp
from .effects import MatRequest
from .effects import SnapshotReq
from .effects import SyntheticPhi
from .model import MAX_VIRTUAL_DICT_ITEMS
from .model import MAX_VIRTUAL_LIST_LEN
from .model import AllocDesc
from .model import DictDesc
from .model import FieldKey
from .model import FieldSlot
from .model import ListDesc
from .model import LocalBinding
from .model import ObjState
from .model import RecordDesc
from .model import TupleDesc
from .model import VId
from .model import VirtualState
from .model import canon_dict_key
from .model import make_desc
from .model import make_field_slot


if ta.TYPE_CHECKING:
    from .analysis import _Analyzer


##


MAX_CANDIDATES: int = 128

_INIT_PURE_OPS: tuple[type[Op], ...] = (
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    BoxBool,
    BoxInt,
    BoxFloat,
    LoadLocal,
    GuardFunction,
    GuardCell,
    GuardGlobal,
    GuardClassVersion,
    GuardType,
    GuardNoDict,
    GuardNoFrameObject,
    GuardNonNull,
    GuardIs,
    GuardCFunction,
    GuardFieldIs,
    UnboxInt,
    UnboxIntIndex,
    UnboxFloat,
    UnboxNumber,
    BoolOf,
    BoolNot,
    BoolToInt,
    IntBinary,
    IntCompare,
    FloatBinary,
    FloatCompare,
    IsSame,
    IsNone,
    LoadMember,
    Dup, Close,
)

_SAFE_TUPLE2_KEY_TYPES: tuple[type, ...] = (
    str,
    int,
    bytes,
    bool,
    type(None),
)


def make_placeholder(rep: Rep, typ: type | None = None) -> Value:
    """Create a unique lightweight synthetic SSA placeholder value (never added to `graph` until commit)."""

    return Value(rep=rep, type=typ)


def is_const_none(v: Value) -> bool:
    return isinstance(v, Const) and v.obj is None


def _const_int_val(v: Value) -> int | None:
    if isinstance(v, ConstInt):
        return v.value
    if isinstance(v, Const) and isinstance(v.obj, int):
        return int(v.obj)
    return None


def _cls_always_truthy(cls: type) -> bool:
    return (
        '__bool__' not in cls.__dict__ and
        '__len__' not in cls.__dict__ and
        all(
            '__bool__' not in b.__dict__ and
            '__len__' not in b.__dict__
            for b in cls.__mro__
            if b is not object
        )
    )


class _Stepper:
    """Intra-block stepping, folding, materialization, and snapshot helper collaborating with `_Analyzer`."""

    def __init__(self, analyzer: _Analyzer) -> None:
        self._a = analyzer
    ##
    # Intra-block transfer function

    def analyze_block(self, blk: Block, st: VirtualState) -> None:
        self._a.in_states[blk] = st.clone()

        for op in blk.ops:
            self._step_op(blk, op, st)

        self._step_term(blk, st)
        self._a.out_states[blk] = st

    def _val_is_nofin_or_param(
            self,
            v: Value,
            st: VirtualState,
            _seen: set[Value] | None = None,
    ) -> bool:
        """
        True iff releasing a reference to `v` inside this frame can NEVER trigger a Python `__del__` / weakref callback:
        - scalars (`INT`/`FLOAT`/`BOOL`), `Const`/`Null`/`BoxBool`, unmodified parameters (caller keeps alive!),
        - `val_guaranteed_nofin(v)` (known no-finalizer, no-weakref class),
        - folded REF reads whose underlying field value satisfies this property,
        - `SyntheticPhi` placeholders whose incoming values all satisfy this property.
        """

        if v.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
            return True
        if isinstance(v, (Const, Null, BoxBool)) or v in self._a.unmod_param_vals:
            return True
        if val_guaranteed_nofin(v):
            return True
        seen = _seen if _seen is not None else set()
        if v in seen:
            return True
        seen.add(v)
        if v in st.read_origin:
            return self._val_is_nofin_or_param(st.read_origin[v], st, seen)
        if isinstance(v, Dup):
            return self._val_is_nofin_or_param(v.args[0], st, seen)
        if isinstance(v, LoadField) and v.args and v.args[0] in self._a.frozen_unmod_params:
            gblk = self._a.frozen_unmod_params[v.args[0]]
            vblk = self._a.def_block.get(v)
            if vblk is not None and self._a.doms(gblk, vblk):
                return True
        if isinstance(v, Phi) and v.incoming:
            return all(self._val_is_nofin_or_param(inc_v, st, seen) for inc_v in v.incoming)
        ph_o = self._a.placeholders.get(v)
        if isinstance(ph_o, SyntheticPhi) and ph_o.incoming:
            return all(self._val_is_nofin_or_param(inc_v, st, seen) for _, inc_v in ph_o.incoming)
        return False

    def _capture_ref_slot(
            self,
            vid: VId,
            blk: Block,
            op: Op,
            raw_val: Value,
            st: VirtualState,
            *,
            stolen: bool = False,
            meta: ta.Any = None,
    ) -> FieldSlot | None:
        """
        Build a `FieldSlot` for storing `raw_val` into virtual object `vid` at `op`.
        Returns `None` if `raw_val` is a locally-created potentially-finalizable ref whose `__del__` ordering
        could change under virtualization.
        """

        if raw_val in st.unboxed_loads:
            raw_scalar, src_vid = st.unboxed_loads[raw_val]
            if src_vid != vid:
                self._a.coupled_vids.append((vid, (src_vid,)))

            if stolen and isinstance(raw_val, Op):
                self._a.stolen_scalar_box_loads.add((vid, raw_val))

            return FieldSlot(
                val=raw_scalar,
                owned=False,
                stolen_from_alloc=stolen,
                meta=meta,
            )

        if raw_val in st.aliases:
            a_ost = st.objects.get(st.aliases[raw_val])
            if (
                    a_ost is not None and
                    a_ost.kind == 'escaped' and
                    (a_ost.mat_val is None or a_ost.mat_val.number >= 0)
            ):
                # Already a real heap SSA value on all paths (not virtual); capture as a normal REF so `vid`
                # never couples its virtualization to an already-escaped container.
                real_v = a_ost.mat_val if a_ost.mat_val is not None else raw_val
                slot = make_field_slot(real_v, {}, stolen_from_alloc=stolen, meta=meta)
            else:
                slot = make_field_slot(raw_val, st.aliases, stolen_from_alloc=stolen, meta=meta)
        else:
            slot = make_field_slot(raw_val, st.aliases, stolen_from_alloc=stolen, meta=meta)
        if slot.boxed_from is not None:
            self._a.unwrapped_boxes.setdefault(vid, []).append((blk, slot.boxed_from))
            return slot
        if slot.vid is not None:
            if stolen:
                in_ost = st.objects.get(slot.vid)
                if in_ost is not None and in_ost.kind in ('virtual', 'half_virtual'):
                    in_ost.live_refs.discard(raw_val)
                # If nested `slot.vid` ends up aborted while outer `vid` stays active, deleting outer `op`
                # leaves `raw_val` with 1 stolen ref that `commit.py` must close via `_owned_captures`!
                self._a.block_captures[blk].append((vid, blk, op, raw_val, raw_val))
            return slot
        v = slot.val
        if v.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
            return slot
        if isinstance(v, (Const, Null, BoxBool)) or v in self._a.unmod_param_vals:
            return slot
        # Check if `v` is backed by a frame local (`StoreLocal`/`SwapLocal`) that is never overwritten between `sop_b`
        # and `op` (and verified in `_finalize_plan` not to be overwritten while `vid` remains virtual!).
        if not stolen and not self._a.has_local_touch_generic and v in self._a.local_backed_vals:
            lidx_b, sblk_b, sop_b = self._a.local_backed_vals[v]
            if self._a.doms(sblk_b, blk) and (sblk_b is not blk or sblk_b.ops.index(sop_b) < blk.ops.index(op)):
                if self._a.local_write_counts.get(lidx_b, 0) == 1 and not self._a.block_loops.get(sblk_b):
                    self._a.vid_borrowed_locals.setdefault(vid, []).append((lidx_b, sblk_b, sop_b, blk, op))
                    return slot
                if self._a.local_intact_between(lidx_b, sblk_b, sop_b, blk, op):
                    blk_lps = self._a.block_loops.get(blk, set())
                    sblk_lps = self._a.block_loops.get(sblk_b, set())
                    if any(
                        self._a.local_write_blocks.get(lidx_b, set()).isdisjoint(self._a.loops_raw[lh])
                        for lh in blk_lps - sblk_lps
                    ):
                        self._a.vid_borrowed_locals.setdefault(vid, []).append((lidx_b, sblk_b, sop_b, blk, op))
                        return slot
        # Locally-created heap REF: if not guaranteed no-finalizer/param, allow ONLY for single-block non-escaping
        # objects whose death `Release(vid)`/`Close(vid)` will release the captured ref at the exact original site!
        is_dtor = not self._val_is_nofin_or_param(v, st)
        if stolen:
            # Original deleted op stole 1 owned ref from `v` -> register `v` directly (zero extra Dup!)
            self._a.block_captures[blk].append((vid, blk, op, v, v))
            slot.owned = True
            if is_dtor:
                self._a.vid_dtor_caps.setdefault(vid, []).append(v)
                self._a.dtor_cap_owners.setdefault(v, set()).add(vid)
            return slot

        # Borrowed ref that might be Closed/Released while `vid` lives -> emit Dup capture at `op`!
        cap_ph = make_placeholder(Rep.REF, v.type)
        self._a.def_block[cap_ph] = blk
        self._a.block_captures[blk].append((vid, blk, op, v, cap_ph))
        if is_dtor:
            self._a.vid_dtor_caps.setdefault(vid, []).append(cap_ph)
            self._a.dtor_cap_owners.setdefault(cap_ph, set()).add(vid)
        return FieldSlot(val=cap_ph, owned=True, meta=meta)

    @staticmethod
    def _is_uncond_from_alloc(alloc_blk: Block, cur_blk: Block) -> bool:
        """True if every normal non-deopting path from `alloc_blk` necessarily reaches `cur_blk`."""

        seen: set[Block] = set()
        b = cur_blk
        while b is not alloc_blk:
            if b in seen or len(b.preds) != 1:
                return False
            seen.add(b)
            p = b.preds[0]
            if isinstance(p.term, Jump) and p.term.target is b:
                b = p

            elif isinstance(p.term, Branch):
                other = p.term.orelse if p.term.then is b else p.term.then
                if isinstance(other.term, Leave) and not any(isinstance(o, BackEdge) for o in other.ops):
                    b = p
                else:
                    return False

            else:
                return False

        return True

    def _step_op(self, blk: Block, op: Op, st: VirtualState) -> None:
        # 0a. Consume `UnpackItem` immediately following a folded `UnpackList` on a virtual `ListDesc`.
        if isinstance(op, UnpackItem):
            if st.pending_unpack is not None:
                u_vid, u_slots = st.pending_unpack
                if 0 <= op.index < len(u_slots):
                    self._emit_slot_read_fold(blk, op, u_vid, u_slots[op.index], st, is_borrowed_read=False)
                    return
            st.pending_unpack = None
        else:
            st.pending_unpack = None

        # 0b. `Resumed` marks a cold resume block after an interpreter fallback of a spliced call: record which
        #     pre-existing virtual objects are live here.
        if isinstance(op, Resumed):
            self._a.resumed_blocks.add(blk)
            for vid_r, ost_r in st.objects.items():
                if ost_r.kind in ('virtual', 'half_virtual'):
                    self._a.vid_at_resumed.add((blk, vid_r))

        # 1. Allocation sites
        desc = None if op in self._a.skip_allocs else make_desc(blk, op)
        if desc is not None and self._a.next_vid < MAX_CANDIDATES:
            vid = self._a.alloc_vid(desc, op)
            if vid not in self._a.never_virtual_vids:
                fields: dict[FieldKey, FieldSlot] = {}
                capture_ok = True
                if isinstance(desc, RecordDesc):
                    for k, a in enumerate(op.args[2:]):
                        slot = self._capture_ref_slot(vid, blk, op, a, st, stolen=False)
                        if slot is None:
                            capture_ok = False
                            break
                        fields[('r', k)] = slot
                elif isinstance(desc, TupleDesc):
                    bt_op = check.isinstance(op, BuildTuple)
                    for k, (a, own) in enumerate(zip(bt_op.args, bt_op.owned)):
                        slot = self._capture_ref_slot(vid, blk, op, a, st, stolen=own)
                        if slot is None:
                            capture_ok = False
                            break
                        fields[('t', k)] = slot
                elif isinstance(desc, ListDesc):
                    bl_op = check.isinstance(op, BuildList)
                    for k, (a, own) in enumerate(zip(bl_op.args, bl_op.owned)):
                        slot = self._capture_ref_slot(vid, blk, op, a, st, stolen=own)
                        if slot is None:
                            capture_ok = False
                            break
                        fields[('l', k)] = slot
                elif isinstance(desc, DictDesc) and isinstance(op, BuildDict):
                    n_pairs = len(op.args) // 2
                    for k_i in range(n_pairs):
                        k_val = op.args[2 * k_i]
                        v_val = op.args[2 * k_i + 1]
                        v_own = op.owned[2 * k_i + 1]
                        ck = canon_dict_key(k_val)
                        if ck is None:
                            capture_ok = False
                            break
                        fk_d: FieldKey = ('d', ck)
                        orig_key_meta = fields[fk_d].meta if fk_d in fields else k_val
                        # Duplicate key in a dict literal overwriting a non-nofin value -> bail to preserve `__del__`.
                        if (
                            fk_d in fields and
                            vid in self._a.vid_dtor_caps and
                            fields[fk_d].val in self._a.vid_dtor_caps[vid]
                        ):
                            capture_ok = False
                            break
                        slot = self._capture_ref_slot(vid, blk, op, v_val, st, stolen=v_own, meta=orig_key_meta)
                        if slot is None:
                            capture_ok = False
                            break
                        fields[fk_d] = slot

                if capture_ok:
                    st.objects[vid] = ObjState(
                        vid=vid,
                        desc=desc,
                        kind='virtual',
                        fields=fields,
                        init_rewind_clean=(isinstance(desc, AllocDesc) and op.state is not None),
                        live_refs={op},
                    )
                    st.aliases[op] = vid
                    self._a.escaped_at_def_only.setdefault(vid, False)
                    # Patch `op.state` if any OTHER virtual object is live in `op.state`
                    self._record_state_snapshot(blk, op, st, exclude_vid=vid)
                    return
                self._a.never_virtual_vids.add(vid)

        # 2. Direct unbox folding on scalar `LoadField`s (`UnboxInt(lf)` -> raw scalar!)
        if isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber, BoolOf)) and op.args[0] in st.unboxed_loads:
            raw, u_vid = st.unboxed_loads[op.args[0]]
            if (
                (isinstance(op, UnboxInt) and raw.rep is Rep.INT) or
                (isinstance(op, (UnboxFloat, UnboxNumber)) and raw.rep is Rep.FLOAT) or
                (isinstance(op, BoolOf) and raw.rep is Rep.BOOL)
            ):
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=u_vid, val=raw))
                st.folded_vals[op] = (raw, u_vid)
                return

        # 2b. Post-capture immutable no-finalizer proof: if `GuardType(v, cls)` (immutable & no-finalizer) or a
        # non-nullable scalar unbox runs on a captured field along an unconditional path from `alloc_block` while
        # `cvid` is still virtual, any mismatch deopts before `cvid` dies (materializing `cvid` intact), so the
        # captured ref cannot trigger an out-of-order `__del__`.
        if (
                (isinstance(op, GuardType) and op.cls in IMMUTABLE_TYPES and op.cls in NO_FINALIZER) or
                (
                    isinstance(op, (UnboxInt, UnboxFloat, UnboxNumber, BoolOf)) and
                    not getattr(op, 'maybe_null', False)
                )
        ):
            g_arg = op.args[0]
            while isinstance(g_arg, Dup):
                g_arg = g_arg.args[0]
            g_orig = st.read_origin.get(g_arg, g_arg)
            if g_orig in self._a.dtor_cap_owners:
                for cvid in self._a.dtor_cap_owners[g_orig]:
                    c_ost = st.objects.get(cvid)
                    if (
                            c_ost is not None and
                            c_ost.kind == 'virtual' and
                            not self._a.vid_dtor_rel_blocks.get(cvid) and
                            self._is_uncond_from_alloc(self._a.descs[cvid].alloc_block, blk)
                    ):
                        self._a.vid_proven_nofin_caps.setdefault(cvid, set()).add(g_orig)

        # 3. `Dup` alias propagation
        if isinstance(op, Dup):
            src = op.args[0]
            if src in st.aliases:
                vid = st.aliases[src]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    st.aliases[op] = vid
                    ost.live_refs.add(op)
                    self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    self._a.folded_vids.add(vid)
                    return
            elif src in st.nullables:
                st.nullables[op] = st.nullables[src]
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.nullables[src].vid))
                return

        # 4. `Close` / `Release` of virtual or nullable values (or dead scalar-unboxed LoadField!)
        if isinstance(op, Close):
            arg = op.args[0]
            if arg in st.null_markers:
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.null_markers[arg]))
                return
            if arg in st.aliases:
                vid = st.aliases[arg]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    ost.live_refs.discard(arg)
                    dtor_caps = self._a.vid_dtor_caps.get(vid)
                    if (
                        dtor_caps and
                        ost.kind == 'virtual' and
                        self._a.doms(ost.desc.alloc_block, blk) and
                        self._a.block_loops.get(blk, set()) == self._a.block_loops.get(ost.desc.alloc_block, set()) and
                        blk not in self._a.vid_dtor_rel_blocks.get(vid, ())
                    ):
                        self._a.vid_dtor_rel_blocks.setdefault(vid, set()).add(blk)
                        self._a.block_folds[blk].append(
                            FoldOp(block=blk, op=op, kind='release_dtors', vid=vid, extra=list(dtor_caps)),
                        )
                    else:
                        self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    self._a.folded_vids.add(vid)
                    return
            if arg in st.nullables:
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=st.nullables[arg].vid))
                return

        if isinstance(op, Release) and not op.observed:
            strip: set[Value] = set()
            strip_vids: dict[Value, VId] = {}
            for a in op.args:
                if a in st.null_markers:
                    nm_vid = st.null_markers[a]
                    strip.add(a)
                    strip_vids[a] = nm_vid
                elif a in st.aliases:
                    vid = st.aliases[a]
                    ost = st.objects.get(vid)
                    if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                        strip.add(a)
                        strip_vids[a] = vid
                        self._a.folded_vids.add(vid)
                elif a in st.nullables:
                    nvid = st.nullables[a].vid
                    strip.add(a)
                    strip_vids[a] = nvid
                    self._a.folded_vids.add(nvid)
            if strip:
                # Only `op.args[0]` is released on the hot path (`op.args[1:]` are only closed on a cold leave).
                if op.args and op.args[0] in strip_vids and op.args[0] not in st.null_markers:
                    pvid = strip_vids[op.args[0]]
                    post = st.objects.get(pvid)
                    if post is not None and post.kind in ('virtual', 'half_virtual'):
                        post.live_refs.discard(op.args[0])
                    dtor_caps = self._a.vid_dtor_caps.get(pvid)
                    still_live_in_state = (
                        op.state is not None and
                        any(st.aliases.get(sv) == pvid for sv in op.state.values())
                    )
                    if (
                        dtor_caps and
                        post is not None and
                        post.kind == 'virtual' and
                        not still_live_in_state and
                        self._a.doms(post.desc.alloc_block, blk) and
                        self._a.block_loops.get(blk, set()) == self._a.block_loops.get(post.desc.alloc_block, set()) and
                        blk not in self._a.vid_dtor_rel_blocks.get(pvid, ())
                    ):
                        self._a.vid_dtor_rel_blocks.setdefault(pvid, set()).add(blk)
                        self._record_state_snapshot(blk, op, st, exclude_vid=pvid)
                        self._a.block_folds[blk].append(
                            FoldOp(
                                block=blk,
                                op=op,
                                kind='release_dtors',
                                vid=pvid,
                                strip_args=strip,
                                strip_arg_vids=strip_vids,
                                extra=list(dtor_caps),
                            ),
                        )
                        return
                self._record_state_snapshot(blk, op, st)
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='strip_release', strip_args=strip, strip_arg_vids=strip_vids),
                )
                return

        # 5. Frame local reads & writes (`LoadLocal`, `StoreLocal`, `SwapLocal`, `MaterializeLocal`)
        if isinstance(op, LoadLocal) and op.state is None and not self._a.has_local_touch_generic:
            lb = st.locals_.get(op.index)
            if lb is not None:
                if lb.vid is not None:
                    ost = st.objects.get(lb.vid)
                    if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                        st.aliases[op] = lb.vid
                        self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=lb.vid))
                        self._a.folded_vids.add(lb.vid)
                        return
                elif lb.nullable is not None:
                    st.nullables[op] = lb.nullable
                    self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=lb.nullable.vid))
                    return

        if isinstance(op, (StoreLocal, SwapLocal)):
            idx = op.index
            val = op.args[0]
            if not self._a.has_local_touch_generic:
                # Case A: storing a virtual object into a fresh (non-real-holding) local
                if val in st.aliases:
                    vid = st.aliases[val]
                    ost = st.objects.get(vid)
                    if ost is not None and ost.kind == 'virtual':
                        if idx not in st.slot_has_real:
                            # If `SwapLocal` previously held another virtual object `old_vid`, alias `op` to `old_vid`
                            # so the subsequent `Close(op)`/`Release(op)` strips cleanly!
                            ost.live_refs.discard(val)
                            prev_lb = st.locals_.get(idx)
                            if isinstance(op, SwapLocal) and prev_lb is not None and prev_lb.vid is not None:
                                st.aliases[op] = prev_lb.vid
                                prev_ost = st.objects.get(prev_lb.vid)
                                if prev_ost is not None and prev_ost.kind in ('virtual', 'half_virtual'):
                                    prev_ost.live_refs.add(op)
                            elif isinstance(op, SwapLocal):
                                # Slot was guaranteed NULL (fresh local) -> `SwapLocal` returned NULL
                                st.null_markers[op] = vid  # strip Close/Release of NULL swap cleanly
                            st.locals_[idx] = LocalBinding(vid=vid, store_op=op)
                            self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                            self._a.folded_vids.add(vid)
                            return
                # Case B: storing a `NullableEntry` into a fresh local
                elif val in st.nullables and idx not in st.slot_has_real:
                    entry = st.nullables[val]
                    # Emit `StoreLocal idx Const(None)` so deopt when `is_none == True` (`live == False`) finds
                    # `None` already in `localsplus[idx]` instead of an uninitialized NULL slot!
                    st.locals_[idx] = LocalBinding(nullable=entry, store_op=op)
                    if isinstance(op, SwapLocal):
                        st.nullables[op] = entry
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='store_none', vid=entry.vid, val=entry.none_val, extra=idx),
                    )
                    return

            # Non-virtual store (or local already holds a real object) -> clear virtual binding of `idx`
            if val in st.aliases:
                vid = st.aliases[val]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._escape_at_op(vid, blk, op, st)
                    ost = st.objects.get(vid)
                if ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    self._a.block_arg_rewrites[blk].append((vid, op, 0, ost.mat_val))
            elif val in st.nullables:
                self._a.never_virtual_vids.add(st.nullables[val].vid)
            st.locals_.pop(idx, None)
            st.slot_has_real.add(idx)
            self._record_state_snapshot(blk, op, st)
            return

        if isinstance(op, MaterializeLocal):
            st.locals_.pop(op.index, None)
            st.slot_has_real.add(op.index)
            self._record_state_snapshot(blk, op, st)
            return

        # 6. Guards, type/identity/truth/length folds on virtual or nullable values
        if self._try_fold_query_or_guard(blk, op, st):
            return

        # 7. Field & element reads (`LoadField`, `LoadMember`, `TupleItem`, `LoadTupleItem`, `Item`)
        if self._try_fold_read(blk, op, st):
            return

        # 8. Field & member writes (`StoreField`, `StoreMember`)
        if self._try_fold_write(blk, op, st):
            return

        # 9. Specialized 2-tuple consumers (`TupleEqual`, `TupleCompare`, `DictGet`, `DictItem`, `Contains`)
        if self._try_fold_tuple2_consumer(blk, op, st):
            return

        # 10. All remaining ops:
        # First check if any operand escapes a virtual/half_virtual/nullable object, or references an already-escaped
        # or folded value that must be rewritten to its materialized/folded SSA value!
        for ai, a in enumerate(op.args):
            if a in st.aliases:
                vid = st.aliases[a]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._escape_at_op(vid, blk, op, st)
                    ost = st.objects.get(vid)
                if ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    self._a.block_arg_rewrites[blk].append((vid, op, ai, ost.mat_val))
            elif a in st.nullables:
                self._a.never_virtual_vids.add(st.nullables[a].vid)
            elif a in st.folded_vals:
                fv, fvid = st.folded_vals[a]
                self._a.block_arg_rewrites[blk].append((fvid, op, ai, fv))

        # Update `init_rewind_clean` for any active `AllocDesc`
        is_clean_init_op = (
            isinstance(op, _INIT_PURE_OPS) and
            (
                op.rep is not Rep.REF or
                isinstance(op, (Const, Null, BoxBool, BoxInt, BoxFloat, Dup)) or
                (isinstance(op, LoadLocal) and op.state is None)
            )
        )
        if not is_clean_init_op:
            for ost in st.objects.values():
                if ost.init_rewind_clean:
                    ost.init_rewind_clean = False

        # Check clobbering effect on escaped objects' known fields and pending virtual locals!
        # (`Resumed`, `BackEdge`, `CheckBreaker`, `CallRecord(pure=True)`, and quiet `Release` never run Python;
        # non-observed non-quiet `Release` flushes `state.pending` & checks `frame_obj` on its slow path so virtual
        # locals stay safe in `state.pending`, though escaped heap objects may be mutated by a finalizer.)
        is_pure_safe = (
            is_non_clobbering(op) or
            isinstance(op, (Resumed, BackEdge, CheckBreaker)) or
            (isinstance(op, CallRecord) and op.pure) or
            (isinstance(op, Release) and not op.observed and op.quiet)
        )
        if not is_pure_safe:
            # Escaped mutable objects may be mutated by arbitrary calls / non-quiet finalizers
            for ost in st.objects.values():
                if ost.kind == 'escaped' and not isinstance(ost.desc, TupleDesc):
                    ost.clobbered = True
                    ost.fields = None

            # Pending virtual locals across side-effecting ops:
            # Non-observed `Release` always flushes `state.pending` on its slow path; other ops are allowed when
            # `is_pending_safe_call` classifies them as `'fl'` (anywhere) or `'framed'` (cold block).
            is_non_obs_rel = isinstance(op, Release) and not op.observed
            if not is_non_obs_rel and st.locals_:
                ps_fl = is_pending_safe_call(op, allow_framed=False)
                if ps_fl is None:
                    # Check `'framed'` safety per virtual local: never flush an outer loop-invariant object inside an
                    # inner loop body on every iteration (would turn 1 alloc into N allocs!).
                    can_framed_here = (
                        blk not in self._a.hot_dom and
                        is_pending_safe_call(op, allow_framed=True) == 'framed'
                    )
                    blk_loops = self._a.block_loops.get(blk, set())
                    for lidx, lb in list(st.locals_.items()):
                        if lb.vid is not None:
                            ost = st.objects.get(lb.vid)
                            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                                if op.state is not None and self._a.local_dead_at(lidx, op.state):
                                    continue
                                alloc_loops = self._a.block_loops.get(ost.desc.alloc_block, set())
                                if can_framed_here and (not blk_loops or blk_loops <= alloc_loops):
                                    continue

                                if ost.kind == 'half_virtual':
                                    self._materialize_half_virtual(lb.vid, ost, st)
                                    continue

                                if lb.live_flag is not None:
                                    # Conditional local binding: cannot emit unconditional `StoreLocal lidx` here
                                    # without clobbering the real object when `live_flag == False`!
                                    self._a.never_virtual_vids.add(lb.vid)
                                    st.locals_.pop(lidx, None)
                                    continue

                                self.materialize_object(lb.vid, blk, op, st, state=op.state, into_locals=(lidx,))
                                st.locals_.pop(lidx, None)
                                st.slot_has_real.add(lidx)
                        elif lb.nullable is not None:
                            if op.state is not None and self._a.local_dead_at(lidx, op.state):
                                continue
                            if can_framed_here and not blk_loops:
                                continue
                            self._a.never_virtual_vids.add(lb.nullable.vid)
                            st.locals_.pop(lidx, None)

        # Record cold FrameState snapshots for any virtual values / pending locals live at `op.state`
        self._record_state_snapshot(blk, op, st)

    def _try_fold_query_or_guard(self, blk: Block, op: Op, st: VirtualState) -> bool:
        if isinstance(op, GuardType) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                desc = ost.desc
                if desc.cls is op.cls:
                    if not op.version or op.version == desc.version or desc.cls in (tuple, list, dict):
                        self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    else:
                        self._record_state_snapshot(blk, op, st)
                        self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='guard_cls_ver', vid=vid))
                    self._a.folded_vids.add(vid)
                    return True
                return False

        if isinstance(op, GuardType) and op.args[0] in st.nullables and op.state is not None:
            arg_n = op.args[0]
            entry = st.nullables[arg_n]
            ost = st.objects.get(entry.vid)
            if (
                ost is not None and
                ost.kind == 'virtual' and
                ost.desc.cls is op.cls and
                op.cls is not type(None) and
                (not op.version or op.version == ost.desc.version or op.cls in (tuple, list, dict))
            ):
                self._record_state_snapshot(blk, op, st, exclude_vid=entry.vid)
                self._a.block_folds[blk].append(FoldOp(
                    block=blk,
                    op=op,
                    kind='guard_not_none',
                    vid=entry.vid,
                    val=entry.is_none,
                    extra=entry.none_val,
                ))
                # Narrow `arg_n` to non-null virtual `entry.vid` for the remainder of `blk`!
                del st.nullables[arg_n]
                st.aliases[arg_n] = entry.vid
                for li_n, lb_n in list(st.locals_.items()):
                    if lb_n.nullable is entry:
                        st.locals_[li_n] = LocalBinding(vid=entry.vid, live_flag=None)
                self._a.folded_vids.add(entry.vid)
                return True

        if isinstance(op, GuardNonNull) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                self._a.folded_vids.add(vid)
                return True

        if isinstance(op, GuardNoDict) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                (ost.desc.cls.__dictoffset__ == 0 or isinstance(ost.desc, RecordDesc))
            ):
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                self._a.folded_vids.add(vid)
                return True

        if isinstance(op, GuardUnshadowed) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual') and op.cls is ost.desc.cls and op.attr:
                if (
                    (isinstance(ost.desc, RecordDesc) and op.attr not in ost.desc.ctor.field_names) or
                    (isinstance(ost.desc, AllocDesc) and ost.desc.cls.__dictoffset__ == 0)
                ):
                    self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    self._a.folded_vids.add(vid)
                    return True

        if isinstance(op, GuardTupleLen) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual') and isinstance(ost.desc, TupleDesc):
                if op.size == ost.desc.size:
                    self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    self._a.folded_vids.add(vid)
                    return True

        if isinstance(op, GuardListOrTuple) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                isinstance(ost.desc, (TupleDesc, ListDesc))
            ):
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                self._a.folded_vids.add(vid)
                return True

        if isinstance(op, GuardEmptyDict) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                ost.fields is not None and
                isinstance(ost.desc, DictDesc) and
                len(ost.fields) == 0
            ):
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                self._a.folded_vids.add(vid)
                return True

        if isinstance(op, Contains) and len(op.args) == 2 and op.args[1] in st.aliases and op.kind in (None, dict):
            vid = st.aliases[op.args[1]]
            ost = st.objects.get(vid)
            if (
                ost is not None and
                ost.kind in ('virtual', 'half_virtual') and
                ost.fields is not None and
                isinstance(ost.desc, DictDesc) and
                (ck := canon_dict_key(op.args[0])) is not None
            ):
                present = ('d', ck) in ost.fields
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=(present ^ op.negate)),
                )
                self._a.folded_vids.add(vid)
                return True

        if isinstance(op, IsNone):
            arg = op.args[0]
            if arg in st.aliases:
                vid = st.aliases[arg]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=False),
                    )
                    self._a.folded_vids.add(vid)
                    return True
            if arg in st.nullables:
                entry = st.nullables[arg]
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none),
                )
                st.folded_vals[op] = (entry.is_none, entry.vid)
                self._a.folded_vids.add(entry.vid)
                return True

        if isinstance(op, IsSame):
            a, b = op.args[0], op.args[1]
            va = st.aliases.get(a)
            vb = st.aliases.get(b)

            # Check Nullable `is None`
            if a in st.nullables and is_const_none(b):
                entry = st.nullables[a]
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none),
                )
                st.folded_vals[op] = (entry.is_none, entry.vid)
                return True

            if b in st.nullables and is_const_none(a):
                entry = st.nullables[b]
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='replace_val', vid=entry.vid, val=entry.is_none),
                )
                st.folded_vals[op] = (entry.is_none, entry.vid)
                return True

            oa = st.objects.get(va) if va is not None else None
            ob = st.objects.get(vb) if vb is not None else None
            a_virt = oa is not None and oa.kind == 'virtual'
            b_virt = ob is not None and ob.kind == 'virtual'

            if a_virt and b_virt:
                va = check.not_none(va)
                vb = check.not_none(vb)
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='const_bool', vid=va, const_val=(va == vb)),
                )
                self._a.folded_vids.add(va)
                self._a.folded_vids.add(vb)
                return True

            if a_virt or b_virt:
                # Fresh unescaped virtual object can never be identical to any pre-existing/escaped object!
                v_hit = va if a_virt else vb
                v_hit = check.not_none(v_hit)
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='const_bool', vid=v_hit, const_val=False),
                )
                self._a.folded_vids.add(v_hit)
                return True

        if isinstance(op, TypeOf) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='const_ref', vid=vid, const_val=ost.desc.cls),
                )
                self._a.folded_vids.add(vid)
                return True

        if isinstance(op, (IsInstance, IsInstanceKnown)) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                if isinstance(op.args[1], Const) and isinstance(op.args[1].obj, type) and not op.abc_cached:
                    res = issubclass(ost.desc.cls, op.args[1].obj)
                    self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=res))
                    self._a.folded_vids.add(vid)
                    return True

        if isinstance(op, Length) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual') and ost.fields is not None:
                if isinstance(ost.desc, TupleDesc) and op.kind in (None, tuple):
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='const_int', vid=vid, const_val=ost.desc.size),
                    )
                    self._a.folded_vids.add(vid)
                    return True
                if isinstance(ost.desc, ListDesc) and op.kind in (None, list):
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='const_int', vid=vid, const_val=len(ost.fields)),
                    )
                    self._a.folded_vids.add(vid)
                    return True
                if isinstance(ost.desc, DictDesc) and op.kind in (None, dict):
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='const_int', vid=vid, const_val=len(ost.fields)),
                    )
                    self._a.folded_vids.add(vid)
                    return True

        if isinstance(op, Truth) and op.args[0] in st.aliases:
            vid = st.aliases[op.args[0]]
            ost = st.objects.get(vid)
            if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                if isinstance(ost.desc, TupleDesc):
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=bool(ost.desc.size)),
                    )
                    self._a.folded_vids.add(vid)
                    return True
                if isinstance(ost.desc, (ListDesc, DictDesc)) and ost.fields is not None:
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=bool(ost.fields)),
                    )
                    self._a.folded_vids.add(vid)
                    return True
                if _cls_always_truthy(ost.desc.cls):
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='const_bool', vid=vid, const_val=True),
                    )
                    self._a.folded_vids.add(vid)
                    return True

        return False

    def _emit_slot_read_fold(
            self,
            blk: Block,
            op: Op,
            vid: VId,
            slot: FieldSlot,
            st: VirtualState,
            *,
            is_borrowed_read: bool,
    ) -> bool:
        self._a.folded_vids.add(vid)

        # Nested virtual object! Propagate alias with zero allocation; if inner `slot.vid` ends up aborted during
        # finalize while outer `vid` stays active, `nested_alias` degrades cleanly to `replace_val` / `load_ref`!
        if slot.vid is not None:
            inner_ost = st.objects.get(slot.vid)

            if inner_ost is not None and inner_ost.kind in ('virtual', 'half_virtual'):
                st.aliases[op] = slot.vid
                if not is_borrowed_read:
                    inner_ost.live_refs.add(op)
                self._a.block_folds[blk].append(FoldOp(
                    block=blk,
                    op=op,
                    kind='nested_alias',
                    vid=vid,
                    val=slot.val,
                    extra=(slot.vid, is_borrowed_read),
                ))
                return True

            if inner_ost is not None and inner_ost.mat_val is not None:
                self._a.block_folds[blk].append(
                    FoldOp(
                        block=blk,
                        op=op,
                        kind='replace_val' if is_borrowed_read else 'load_ref',
                        vid=vid,
                        val=inner_ost.mat_val,
                    ),
                )
                return True

            return False

        # Exact-rep match (e.g. `LoadMember` reading scalar `INT`/`FLOAT`/`BOOL`)
        if op.rep is not Rep.REF:
            if slot.val.rep is op.rep:
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=slot.val))
                return True
            return False

        # `op.rep is Rep.REF` (`LoadField` / `TupleItem` / `LoadTupleItem` / `Item` / `DictItem` / `DictGet`)
        if slot.val.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
            st.unboxed_loads[op] = (slot.val, vid)
            self._a.block_folds[blk].append(
                FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=slot.val, extra=is_borrowed_read),
            )
            return True

        st.read_origin[op] = slot.val
        self._a.block_folds[blk].append(
            FoldOp(
                block=blk,
                op=op,
                kind='replace_val' if is_borrowed_read else 'load_ref',
                vid=vid,
                val=slot.val,
            ),
        )
        return True

    def _try_fold_read(self, blk: Block, op: Op, st: VirtualState) -> bool:
        if not op.args:
            return False

        recv = op.args[0]
        if recv not in st.aliases:
            return False

        vid = st.aliases[recv]
        ost = st.objects.get(vid)
        if ost is None or ost.kind not in ('virtual', 'half_virtual') or ost.fields is None:
            return False

        desc = ost.desc
        fk: FieldKey | None = None

        if isinstance(op, LoadField) and op.landing is None and not op.keys_version and not op.cold_attr:
            if isinstance(desc, AllocDesc):
                fk = ('f', op.offset)

            elif isinstance(desc, RecordDesc) and op.offset in desc.offset_to_idx:
                fk = ('r', desc.offset_to_idx[op.offset])

        elif isinstance(op, LoadMember) and isinstance(desc, AllocDesc):
            fk = ('m', op.offset, op.kind)

        elif isinstance(desc, TupleDesc) and (idx := extract_tuple_index(op, recv, desc.size)) is not None:
            if 0 <= idx < desc.size:
                fk = ('t', idx)

        elif isinstance(desc, ListDesc):
            n_lst = len(ost.fields)
            if isinstance(op, Item) and op.kind in (list, None) and len(op.args) == 2:
                idx_l = _const_int_val(op.args[1])
                if idx_l is not None:
                    if idx_l < 0:
                        idx_l += n_lst
                    if 0 <= idx_l < n_lst:
                        fk = ('l', idx_l)
            elif isinstance(op, UnpackList) and op.size == n_lst:
                # Reverse scratch order: `UnpackItem [0]` is `elem[size - 1]`, `UnpackItem [size - 1]` is `elem[0]`.
                st.pending_unpack = (vid, [ost.fields[('l', n_lst - 1 - k)].clone() for k in range(n_lst)])
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                self._a.folded_vids.add(vid)
                return True
            elif isinstance(op, ListToTuple) and n_lst <= 16 and self._a.next_vid < MAX_CANDIDATES:
                t_desc = TupleDesc(cls=tuple, alloc_op=op, alloc_block=blk, size=n_lst)
                t_vid = self._a.alloc_vid(t_desc, op)
                if t_vid not in self._a.never_virtual_vids:
                    t_fields: dict[FieldKey, FieldSlot] = {}
                    t_ok = True
                    for k in range(n_lst):
                        src_sl = ost.fields[('l', k)]
                        if src_sl.vid is not None:
                            t_fields[('t', k)] = FieldSlot(val=src_sl.val, vid=src_sl.vid, owned=False)
                        else:
                            t_sl = self._capture_ref_slot(t_vid, blk, op, src_sl.val, st, stolen=False)
                            if t_sl is None:
                                t_ok = False
                                break
                            t_fields[('t', k)] = t_sl
                    if t_ok:
                        st.objects[t_vid] = ObjState(
                            vid=t_vid,
                            desc=t_desc,
                            kind='virtual',
                            fields=t_fields,
                            live_refs={op},
                        )
                        st.aliases[op] = t_vid
                        self._a.escaped_at_def_only.setdefault(t_vid, False)
                        self._a.folded_vids.add(vid)
                        self._a.folded_vids.add(t_vid)
                        return True
                    self._a.never_virtual_vids.add(t_vid)

        elif isinstance(desc, DictDesc):
            if isinstance(op, DictItem) and not op.frozen and len(op.args) == 2:
                ck = canon_dict_key(op.args[1])
                if ck is not None and ('d', ck) in ost.fields:
                    fk = ('d', ck)
            elif isinstance(op, DictGet) and not op.frozen and len(op.args) == 3:
                ck = canon_dict_key(op.args[1])
                if ck is not None:
                    if ('d', ck) in ost.fields:
                        fk = ('d', ck)
                    else:
                        # Definite miss on virtual dict: return `default` (`op.args[2]`)!
                        dflt = op.args[2]
                        if dflt in st.aliases:
                            d_vid = st.aliases[dflt]
                            d_ost = st.objects.get(d_vid)
                            if d_ost is not None and d_ost.kind in ('virtual', 'half_virtual'):
                                st.aliases[op] = d_vid
                                self._a.block_folds[blk].append(FoldOp(
                                    block=blk, op=op, kind='nested_alias', vid=vid, val=dflt, extra=(d_vid, False),
                                ))
                                self._a.folded_vids.add(vid)
                                return True
                            if d_ost is not None and d_ost.mat_val is not None:
                                self._a.block_folds[blk].append(
                                    FoldOp(block=blk, op=op, kind='load_ref', vid=vid, val=d_ost.mat_val),
                                )
                                self._a.folded_vids.add(vid)
                                return True
                            return False
                        if dflt in st.nullables:
                            return False

                        if dflt in st.unboxed_loads:
                            raw_d, d_vid = st.unboxed_loads[dflt]
                            if d_vid != vid:
                                self._a.coupled_vids.append((vid, (d_vid,)))
                            st.unboxed_loads[op] = (raw_d, vid)
                            self._a.block_folds[blk].append(
                                FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=raw_d, extra=False),
                            )
                            self._a.folded_vids.add(vid)
                            return True

                        if isinstance(dflt, (BoxInt, BoxFloat, BoxBool)):
                            raw_d = dflt.args[0]
                            self._a.unwrapped_boxes.setdefault(vid, []).append((blk, dflt))
                            st.unboxed_loads[op] = (raw_d, vid)
                            self._a.block_folds[blk].append(
                                FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=raw_d, extra=False),
                            )
                            self._a.folded_vids.add(vid)
                            return True

                        st.read_origin[op] = st.read_origin.get(dflt, dflt)
                        self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='load_ref', vid=vid, val=dflt))
                        self._a.folded_vids.add(vid)
                        return True

        if fk is None or fk not in ost.fields:
            return False

        return self._emit_slot_read_fold(
            blk,
            op,
            vid,
            ost.fields[fk],
            st,
            is_borrowed_read=bool(getattr(op, 'borrowed', False)),
        )

    def _try_fold_write(self, blk: Block, op: Op, st: VirtualState) -> bool:
        # `list.pop([idx])` via pure `CallC`: receiver is `op.args[1]`!
        if (
            isinstance(op, CallC) and
            op.method and
            len(op.args) in (2, 3) and
            isinstance(op.args[0], Const) and
            op.args[0].obj is list.pop and
            op.args[1] in st.aliases
        ):
            vid_p = st.aliases[op.args[1]]
            ost_p = st.objects.get(vid_p)
            if ost_p is not None and ost_p.fields is not None and isinstance(ost_p.desc, ListDesc):
                if ost_p.kind == 'half_virtual':
                    self._escape_at_op(vid_p, blk, op, st)
                    return True
                if ost_p.kind == 'virtual':
                    n_p = len(ost_p.fields)
                    if n_p > 0:
                        idx_p = n_p - 1 if len(op.args) == 2 else _const_int_val(op.args[2])
                        if idx_p is not None:
                            if idx_p < 0:
                                idx_p += n_p
                            if 0 <= idx_p < n_p:
                                popped = ost_p.fields[('l', idx_p)]
                                for j in range(idx_p, n_p - 1):
                                    ost_p.fields[('l', j)] = ost_p.fields[('l', j + 1)]
                                del ost_p.fields[('l', n_p - 1)]
                                self._a.vid_mutated_blocks.setdefault(vid_p, set()).add(blk)
                                if vid_p in self._a.vid_dtor_caps and popped.val in self._a.vid_dtor_caps[vid_p]:
                                    self._a.vid_dtor_caps[vid_p].remove(popped.val)
                                    self._a.block_folds[blk].append(
                                        FoldOp(block=blk, op=op, kind='replace_val', vid=vid_p, val=popped.val),
                                    )
                                    self._a.folded_vids.add(vid_p)
                                    return True
                                return self._emit_slot_read_fold(blk, op, vid_p, popped, st, is_borrowed_read=False)
            return False

        if not isinstance(
            op, (StoreField, StoreMember, ListAppend, ListExtend, StoreListInt, StoreDictItem, DictPop),
        ) or not op.args or op.args[0] not in st.aliases:
            return False
        vid = st.aliases[op.args[0]]
        ost = st.objects.get(vid)
        if ost is None or ost.fields is None:
            return False

        # Writing to a `half_virtual` object requires materializing on the virtual edges first!
        if ost.kind == 'half_virtual':
            self._escape_at_op(vid, blk, op, st)
            return True
        if ost.kind != 'virtual':
            return False

        desc = ost.desc
        if isinstance(op, ListAppend) and isinstance(desc, ListDesc):
            n_cur = len(ost.fields)
            if n_cur >= MAX_VIRTUAL_LIST_LEN:
                return False
            val_la = op.args[1]
            if isinstance(val_la, Null) or (isinstance(val_la, VIRTUAL_OPS) and val_la not in st.aliases):
                return False
            new_slot_la = self._capture_ref_slot(vid, blk, op, val_la, st, stolen=op.owned)
            if new_slot_la is None:
                return False
            ost.fields[('l', n_cur)] = new_slot_la
            self._a.folded_vids.add(vid)
            self._a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
            self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            return True

        if isinstance(op, ListExtend) and isinstance(desc, ListDesc):
            other_v = op.args[1]
            n_cur = len(ost.fields)
            if other_v in st.aliases:
                ovid = st.aliases[other_v]
                if ovid == vid:
                    return False
                oost = st.objects.get(ovid)
                if (
                    oost is not None and
                    oost.kind in ('virtual', 'half_virtual') and
                    oost.fields is not None and
                    isinstance(oost.desc, (TupleDesc, ListDesc))
                ):
                    n_add = oost.desc.size if isinstance(oost.desc, TupleDesc) else len(oost.fields)
                    if n_cur + n_add > MAX_VIRTUAL_LIST_LEN:
                        return False
                    prefix = 't' if isinstance(oost.desc, TupleDesc) else 'l'
                    added_slots: list[FieldSlot] = []
                    for k in range(n_add):
                        src_s = oost.fields[(prefix, k)]
                        if src_s.vid is not None:
                            added_slots.append(FieldSlot(val=src_s.val, vid=src_s.vid, owned=False))
                        else:
                            cap_s = self._capture_ref_slot(vid, blk, op, src_s.val, st, stolen=False)
                            if cap_s is None:
                                return False
                            added_slots.append(cap_s)
                    for k, sl in enumerate(added_slots):
                        ost.fields[('l', n_cur + k)] = sl
                    self._a.folded_vids.add(vid)
                    self._a.folded_vids.add(ovid)
                    self._a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
                    self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    return True
            elif isinstance(other_v, Const) and type(other_v.obj) is tuple:
                tup_obj = other_v.obj
                if n_cur + len(tup_obj) <= MAX_VIRTUAL_LIST_LEN:
                    for k, elem_obj in enumerate(tup_obj):
                        c_el = Const(obj=elem_obj, type=type(elem_obj))
                        ost.fields[('l', n_cur + k)] = FieldSlot(val=c_el, owned=False)
                    self._a.folded_vids.add(vid)
                    self._a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
                    self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                    return True
            return False

        if isinstance(op, StoreListInt) and isinstance(desc, ListDesc):
            idx_s = _const_int_val(op.args[1])
            n_cur = len(ost.fields)
            if idx_s is None:
                return False
            if idx_s < 0:
                idx_s += n_cur
            if not (0 <= idx_s < n_cur):
                return False
            val_s = op.args[2]
            if isinstance(val_s, Null) or (isinstance(val_s, VIRTUAL_OPS) and val_s not in st.aliases):
                return False
            new_slot_s = self._capture_ref_slot(vid, blk, op, val_s, st, stolen=op.owned)
            if new_slot_s is None:
                return False
            fk_l: FieldKey = ('l', idx_s)
            prev_slot_l = ost.fields[fk_l]
            prev_is_dtor_l = (
                vid in self._a.vid_dtor_caps and
                prev_slot_l.val in self._a.vid_dtor_caps[vid]
            )
            ost.fields[fk_l] = new_slot_s
            self._a.folded_vids.add(vid)
            self._a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
            if prev_is_dtor_l:
                self._a.vid_dtor_caps[vid].remove(prev_slot_l.val)
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=prev_slot_l.val),
                )
            else:
                st.null_markers[op] = vid
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            return True

        if isinstance(op, StoreDictItem) and isinstance(desc, DictDesc):
            k_val = op.args[1]
            ck = canon_dict_key(k_val)
            if ck is None:
                return False
            fk_d: FieldKey = ('d', ck)
            if fk_d not in ost.fields and len(ost.fields) >= MAX_VIRTUAL_DICT_ITEMS:
                return False
            val_d = op.args[2]
            if isinstance(val_d, Null) or (isinstance(val_d, VIRTUAL_OPS) and val_d not in st.aliases):
                return False
            orig_k_meta = ost.fields[fk_d].meta if fk_d in ost.fields else k_val
            new_slot_d = self._capture_ref_slot(vid, blk, op, val_d, st, stolen=op.owned, meta=orig_k_meta)
            if new_slot_d is None:
                return False
            prev_slot_d = ost.fields.get(fk_d)
            prev_is_dtor_d = (
                prev_slot_d is not None and
                vid in self._a.vid_dtor_caps and
                prev_slot_d.val in self._a.vid_dtor_caps[vid]
            )
            ost.fields[fk_d] = new_slot_d
            self._a.folded_vids.add(vid)
            self._a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
            if prev_is_dtor_d and prev_slot_d is not None:
                self._a.vid_dtor_caps[vid].remove(prev_slot_d.val)
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=prev_slot_d.val),
                )
            else:
                st.null_markers[op] = vid
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            return True

        if isinstance(op, DictPop) and isinstance(desc, DictDesc):
            ck = canon_dict_key(op.args[1])
            if ck is None:
                return False
            fk_p: FieldKey = ('d', ck)
            if fk_p in ost.fields:
                popped_d = ost.fields.pop(fk_p)
                self._a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
                if vid in self._a.vid_dtor_caps and popped_d.val in self._a.vid_dtor_caps[vid]:
                    self._a.vid_dtor_caps[vid].remove(popped_d.val)
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=popped_d.val),
                    )
                    self._a.folded_vids.add(vid)
                    return True
                return self._emit_slot_read_fold(blk, op, vid, popped_d, st, is_borrowed_read=False)
            if op.has_default and len(op.args) == 3:
                dflt_p = op.args[2]
                if dflt_p in st.aliases:
                    dp_vid = st.aliases[dflt_p]
                    dp_ost = st.objects.get(dp_vid)
                    if dp_ost is not None and dp_ost.kind in ('virtual', 'half_virtual'):
                        st.aliases[op] = dp_vid
                        self._a.block_folds[blk].append(FoldOp(
                            block=blk, op=op, kind='nested_alias', vid=vid, val=dflt_p, extra=(dp_vid, False),
                        ))
                        self._a.folded_vids.add(vid)
                        return True
                    if dp_ost is not None and dp_ost.mat_val is not None:
                        self._a.block_folds[blk].append(
                            FoldOp(block=blk, op=op, kind='load_ref', vid=vid, val=dp_ost.mat_val),
                        )
                        self._a.folded_vids.add(vid)
                        return True
                    return False
                if dflt_p in st.nullables:
                    return False

                if dflt_p in st.unboxed_loads:
                    raw_dp, dp_vid = st.unboxed_loads[dflt_p]
                    if dp_vid != vid:
                        self._a.coupled_vids.append((vid, (dp_vid,)))
                    st.unboxed_loads[op] = (raw_dp, vid)
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=raw_dp, extra=False),
                    )
                    self._a.folded_vids.add(vid)
                    return True

                if isinstance(dflt_p, (BoxInt, BoxFloat, BoxBool)):
                    raw_dp = dflt_p.args[0]
                    self._a.unwrapped_boxes.setdefault(vid, []).append((blk, dflt_p))
                    st.unboxed_loads[op] = (raw_dp, vid)
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='load_scalar_box', vid=vid, val=raw_dp, extra=False),
                    )
                    self._a.folded_vids.add(vid)
                    return True

                st.read_origin[op] = st.read_origin.get(dflt_p, dflt_p)
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='load_ref', vid=vid, val=dflt_p))
                self._a.folded_vids.add(vid)
                return True
            return False
        if isinstance(op, StoreField):
            if isinstance(desc, AllocDesc):
                if desc.version and op.version and op.version != desc.version:
                    return False
                # Forbid overlapping member offset
                if any(fk[0] == 'm' and fk[1] == op.offset for fk in ost.fields):
                    return False
                fk: FieldKey = ('f', op.offset)
                meta: ta.Any = (op.attr, op.slot)
            elif isinstance(desc, RecordDesc) and op.offset in desc.offset_to_idx:
                fk = ('r', desc.offset_to_idx[op.offset])
                meta = None
            else:
                return False

            val = op.args[1]
            if isinstance(val, Null) or (isinstance(val, VIRTUAL_OPS) and val not in st.aliases):
                return False
            new_slot = self._capture_ref_slot(vid, blk, op, val, st, stolen=op.owned, meta=meta)
            if new_slot is None:
                return False

            prev_slot = ost.fields.get(fk)
            # If overwriting a non-nofin captured field, preserve exact `__del__` ordering!
            prev_is_dtor = (
                prev_slot is not None and
                vid in self._a.vid_dtor_caps and
                prev_slot.val in self._a.vid_dtor_caps[vid]
            )
            if prev_is_dtor and not op.keeps:
                # Top-level overwrite of a non-nofin field (e.g. `h.item = 0` on `_WithFinalizer`) -> abort `vid`
                # so the original `StoreField` runs `__del__` at the exact overwrite point!
                self._a.never_virtual_vids.add(vid)
                return False

            ost.fields[fk] = new_slot
            self._a.folded_vids.add(vid)
            self._a.vid_mutated_blocks.setdefault(vid, set()).add(blk)

            # Handle `op.keeps` (the previous field value returned by `StoreField` for subsequent `Close`/`Release`):
            if op.keeps:
                if prev_is_dtor and prev_slot is not None:
                    self._a.vid_dtor_caps[vid].remove(prev_slot.val)
                    self._a.block_folds[blk].append(
                        FoldOp(block=blk, op=op, kind='replace_val', vid=vid, val=prev_slot.val),
                    )
                elif prev_slot is None or prev_slot.vid is not None or prev_slot.val.rep is not Rep.REF or isinstance(
                        prev_slot.val, Const,
                ):
                    # Previous slot was uninitialized, scalar, const, or virtual -> no real old ref to release!
                    st.null_markers[op] = vid
                    self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
                else:
                    # Previous owned REF will be closed cleanly by `_close_owned_captures` when dead; delete `op`
                    # and mark it in `null_markers` so its `Release(op)` strips cleanly without double-freeing!
                    st.null_markers[op] = vid
                    self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            else:
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            return True

        # `StoreMember` on `AllocDesc`
        if isinstance(op, StoreMember) and isinstance(desc, AllocDesc):
            if ('f', op.offset) in ost.fields:
                return False
            mv = op.args[1]
            if isinstance(mv, VIRTUAL_OPS):
                return False
            m_infallible = (not op.checked) or op.kind in ('i64', 'f64', 'bool')
            if not m_infallible and (bounds := MEMBER_INT_BOUNDS.get(op.kind)) is not None:
                m_infallible = (
                    (isinstance(mv, ConstInt) and bounds[0] <= mv.value <= bounds[1]) or
                    (isinstance(mv, LoadMember) and mv.kind == op.kind)
                )
            if not m_infallible:
                if op.kind not in MEMBER_INT_BOUNDS or op.state is None:
                    return False
                self._record_state_snapshot(blk, op, st)
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='checked_member', vid=vid, val=mv, extra=op.kind),
                )
            else:
                self._a.block_folds[blk].append(FoldOp(block=blk, op=op, kind='delete', vid=vid))
            ost.fields[('m', op.offset, op.kind)] = FieldSlot(val=mv, owned=False, meta=op.attr)
            self._a.folded_vids.add(vid)
            self._a.vid_mutated_blocks.setdefault(vid, set()).add(blk)
            return True

        return False

    def _try_fold_tuple2_consumer(self, blk: Block, op: Op, st: VirtualState) -> bool:
        """Fold `TupleEqual`, `TupleCompare`, `DictGet`, `DictItem`, `Contains` on virtual 2-tuples."""

        def _slot_ref(s: FieldSlot) -> Value | None:
            if s.val.rep is Rep.REF:
                return s.val
            if s.boxed_from is not None and s.boxed_from.rep is Rep.REF:
                return s.boxed_from
            return None

        def _get_t2(v: Value) -> tuple[VId, Value, Value] | None:
            if v not in st.aliases:
                return None
            vid = st.aliases[v]
            ost = st.objects.get(vid)
            if (
                ost is None or
                ost.kind not in ('virtual', 'half_virtual') or
                not isinstance(ost.desc, TupleDesc) or
                ost.desc.size != 2 or ost.fields is None
            ):
                return None
            s0 = ost.fields.get(('t', 0))
            s1 = ost.fields.get(('t', 1))
            if s0 is None or s1 is None or s0.vid is not None or s1.vid is not None:
                return None
            r0 = _slot_ref(s0)
            r1 = _slot_ref(s1)
            if r0 is None or r1 is None:
                return None
            return vid, r0, r1

        if isinstance(op, TupleEqual):
            t0 = _get_t2(op.args[0])
            t1 = _get_t2(op.args[1])
            if (t0 is not None) != (t1 is not None):
                vid, r0, r1 = t0 if t0 is not None else t1  # type: ignore[misc]
                other = op.args[1] if t0 is not None else op.args[0]
                self._record_state_snapshot(blk, op, st)
                self._a.block_folds[blk].append(
                    FoldOp(block=blk, op=op, kind='tuple2_eq', vid=vid, extra=(r0, r1, other)),
                )
                self._a.folded_vids.add(vid)
                return True

        if isinstance(op, TupleCompare) and op.left_n == 0 and op.right_n == 0:
            t0 = _get_t2(op.args[0])
            t1 = _get_t2(op.args[1])
            if t0 is not None and t1 is not None and op.args[0] is not op.args[1]:
                v0, a0, a1 = t0
                v1, b0, b1 = t1
                self._record_state_snapshot(blk, op, st)
                self._a.block_folds[blk].append(FoldOp(
                    block=blk,
                    op=op,
                    kind='tuple2_cmp',
                    vid=v0,
                    extra=(2, 2, [a0, a1, b0, b1]),
                ))
                self._a.folded_vids.add(v0)
                self._a.folded_vids.add(v1)
                return True
            elif (t0 is not None) != (t1 is not None):
                if t0 is not None:
                    vid, r0, r1 = t0
                    self._record_state_snapshot(blk, op, st)
                    self._a.block_folds[blk].append(FoldOp(
                        block=blk, op=op, kind='tuple2_cmp', vid=vid, extra=(2, 0, [r0, r1, op.args[1]]),
                    ))
                    self._a.folded_vids.add(vid)
                    return True
                else:
                    t1 = check.not_none(t1)
                    vid, r0, r1 = t1
                    self._record_state_snapshot(blk, op, st)
                    self._a.block_folds[blk].append(FoldOp(
                        block=blk, op=op, kind='tuple2_cmp', vid=vid, extra=(0, 2, [op.args[0], r0, r1]),
                    ))
                    self._a.folded_vids.add(vid)
                    return True

        if isinstance(op, DictGet):
            t = _get_t2(op.args[1])
            if t is not None and op.args[0] is not op.args[1] and op.args[2] is not op.args[1]:
                vid, r0, r1 = t
                self._record_state_snapshot(blk, op, st)
                self._a.block_folds[blk].append(FoldOp(
                    block=blk, op=op, kind='tuple2_dict', vid=vid,
                    extra=('get', op.args[0], r0, r1, op.args[2], op.frozen, False),
                ))
                self._a.folded_vids.add(vid)
                return True

        if isinstance(op, DictItem) and op.landing is None:
            t = _get_t2(op.args[1])
            if t is not None and op.args[0] is not op.args[1]:
                vid, r0, r1 = t
                self._record_state_snapshot(blk, op, st)
                self._a.block_folds[blk].append(FoldOp(
                    block=blk, op=op, kind='tuple2_dict', vid=vid,
                    extra=('item', op.args[0], r0, r1, None, op.frozen, False),
                ))
                self._a.folded_vids.add(vid)
                return True

        if isinstance(op, Contains) and op.kind in (dict, frozendict):
            t = _get_t2(op.args[0])
            if t is not None and op.args[1] is not op.args[0]:
                vid, r0, r1 = t
                self._record_state_snapshot(blk, op, st)
                self._a.block_folds[blk].append(FoldOp(
                    block=blk, op=op, kind='tuple2_dict', vid=vid,
                    extra=('contains', op.args[1], r0, r1, None, op.kind is frozendict, op.negate),
                ))
                self._a.folded_vids.add(vid)
                return True

        return False

    def _step_term(self, blk: Block, st: VirtualState) -> None:
        term = blk.term
        if term is None:
            return

        if isinstance(term, Return):
            v = term.value
            if v in st.aliases:
                vid = st.aliases[v]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._escape_at_term(vid, blk, st)
                    ost = st.objects.get(vid)
                    if ost is not None and ost.mat_val is not None:
                        # Freshly materialized specifically for `Return`: transfer ownership directly!
                        self._a.block_term_rewrites[blk].append((vid, blk, ost.mat_val, True))
                elif ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    self._a.block_term_rewrites[blk].append((vid, blk, ost.mat_val, None))
            elif v in st.nullables:
                self._a.never_virtual_vids.add(st.nullables[v].vid)
            elif v in st.folded_vals:
                fv_r, fvid_r = st.folded_vals[v]
                self._a.block_term_rewrites[blk].append((fvid_r, blk, fv_r, False))
            return

        if isinstance(term, Branch):
            c = term.cond
            if c in st.folded_vals:
                fv_b, fvid_b = st.folded_vals[c]
                self._a.block_term_rewrites[blk].append((fvid_b, blk, fv_b, None))
            elif c in st.aliases:
                vid = st.aliases[c]
                ost = st.objects.get(vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                    self._escape_at_term(vid, blk, st)
                    ost = st.objects.get(vid)
                if ost is not None and ost.kind == 'escaped' and ost.mat_val is not None:
                    self._a.block_term_rewrites[blk].append((vid, blk, ost.mat_val, None))
            return

        if isinstance(term, (Yield, Send)):
            # Generators/coroutines suspend the entire frame: materialize all virtual locals & values
            for lidx, lb in list(st.locals_.items()):
                if lb.vid is not None:
                    ost = st.objects.get(lb.vid)
                    if ost is not None and ost.kind in ('virtual', 'half_virtual'):
                        if ost.kind == 'half_virtual':
                            self._materialize_half_virtual(lb.vid, ost, st)
                            continue
                        if lb.live_flag is not None:
                            self._a.never_virtual_vids.add(lb.vid)
                            st.locals_.pop(lidx, None)
                            continue
                        self.materialize_object(lb.vid, blk, None, st, state=term.state, into_locals=(lidx,))
                        st.locals_.pop(lidx, None)
                        st.slot_has_real.add(lidx)
                elif lb.nullable is not None:
                    self._a.never_virtual_vids.add(lb.nullable.vid)
                    st.locals_.pop(lidx, None)
            if isinstance(term, Send):
                for a in term.operands():
                    if a in st.aliases:
                        vid = st.aliases[a]
                        ost_s = st.objects.get(vid)
                        if ost_s is not None and ost_s.kind == 'half_virtual':
                            self._materialize_half_virtual(vid, ost_s, st)
                        elif ost_s is not None and ost_s.kind == 'virtual':
                            self.materialize_object(vid, blk, None, st, state=term.state)
            self._record_term_snapshot(blk, st)
            return

        if isinstance(term, (Leave, Raise, ForIter)):
            self._record_term_snapshot(blk, st)

    ##
    # Materialization & cold FrameState snapshots

    def _escape_at_op(self, vid: VId, blk: Block, op: Op, st: VirtualState) -> None:
        ost = st.objects.get(vid)
        if ost is None or ost.kind == 'escaped':
            return
        if ost.kind == 'half_virtual':
            self._materialize_half_virtual(vid, ost, st)
            return
        # If escaping inside its own defining block right after allocation with zero folds so far,
        # record so we can skip pointless churn during finalize if no other path stayed virtual!
        if blk is ost.desc.alloc_block and vid not in self._a.folded_vids:
            self._a.escaped_at_def_only[vid] = True

        # Check if any live local holds `vid` — if so, write materialized object into that local too
        # so `f_locals[idx] is escaped_obj` holds even on later deopt! Reject conditional (`live_flag`) locals
        # since an unconditional `StoreLocal` here would clobber the real object when `live_flag == False`.
        bound_entries = [(idx, lb) for idx, lb in st.locals_.items() if lb.vid == vid]
        if any(lb.live_flag is not None for _, lb in bound_entries):
            self._a.never_virtual_vids.add(vid)
            return

        bound_locals = tuple(sorted(idx for idx, _ in bound_entries))
        self.materialize_object(vid, blk, op, st, state=op.state, into_locals=bound_locals)
        for idx in bound_locals:
            st.locals_.pop(idx, None)
            st.slot_has_real.add(idx)

    def _escape_at_term(self, vid: VId, blk: Block, st: VirtualState) -> None:
        ost = st.objects.get(vid)
        if ost is None or ost.kind == 'escaped':
            return
        if ost.kind == 'half_virtual':
            self._materialize_half_virtual(vid, ost, st)
            return
        if blk is ost.desc.alloc_block and vid not in self._a.folded_vids:
            self._a.escaped_at_def_only[vid] = True

        if isinstance(blk.term, Return):
            bound_locals: tuple[int, ...] = ()
        else:
            bound_entries = [(idx, lb) for idx, lb in st.locals_.items() if lb.vid == vid]
            if any(lb.live_flag is not None for _, lb in bound_entries):
                self._a.never_virtual_vids.add(vid)
                return
            bound_locals = tuple(sorted(idx for idx, _ in bound_entries))

        self.materialize_object(vid, blk, None, st, state=None, into_locals=bound_locals)
        for idx in bound_locals:
            st.locals_.pop(idx, None)
            st.slot_has_real.add(idx)

    def _materialize_half_virtual(self, vid: VId, ost: ObjState, st: VirtualState) -> None:
        """
        Reject a `half_virtual` merge that ended up needing downstream materialization/writes/local flushes.

        Recording `(alloc_op, merge_block)` in `rejected_half_virtual` causes `analyze_graph` to re-run cleanly
        and materialize `vid` on `merge_block`'s incoming virtual edges BEFORE stepping `merge_block`, ensuring
        zero stale `pending_locals` snapshots or conditional `StoreLocal` clobbers in intervening blocks.
        """

        if ost.merge_block is not None:
            self._a.rejected_half_virtual.add((ost.desc.alloc_op, ost.merge_block))
        self._a.never_virtual_vids.add(vid)
        for idx, lb in list(st.locals_.items()):
            if lb.vid == vid:
                st.locals_.pop(idx, None)

    def materialize_on_preds(
            self,
            vid: VId,
            preds: list[Block],
            target_blk: Block,
            merged: VirtualState,
    ) -> None:
        """
        Materialize `vid` on every predecessor in `preds` where it is still virtual, writing each predecessor's
        own bound locals (`into_locals`) on that edge and merging into an `escaped` `ObjState` at `target_blk`.
        """

        inc_pairs: list[tuple[Block, Value]] = []
        desc = self._a.descs[vid]
        materialized_locals: set[int] = set()

        for p in preds:
            pst = self._a.out_states[p]
            post = pst.objects.get(vid)
            if post is None:
                self._a.never_virtual_vids.add(vid)
                return

            if post.kind == 'escaped' and post.mat_val is not None:
                inc_pairs.append((p, post.mat_val))

            elif post.kind == 'virtual':
                p_entries = [(li, lb) for li, lb in pst.locals_.items() if lb.vid == vid]
                if any(lb.live_flag is not None for _, lb in p_entries):
                    self._a.never_virtual_vids.add(vid)
                    return

                p_locs = tuple(sorted(li for li, _ in p_entries))
                mval = self.materialize_object(
                    vid,
                    p,
                    None,
                    pst,
                    state=None,
                    into_locals=p_locs,
                    is_edge_mat=True,
                    edge_target=target_blk,
                )
                for li in p_locs:
                    pst.locals_.pop(li, None)
                    pst.slot_has_real.add(li)
                    materialized_locals.add(li)
                inc_pairs.append((p, mval))

            else:
                if post.kind == 'half_virtual' and post.merge_block is not None:
                    self._a.rejected_half_virtual.add((desc.alloc_op, post.merge_block))
                self._a.never_virtual_vids.add(vid)
                return

        for li in materialized_locals:
            merged.slot_has_real.add(li)
            lb_m = merged.locals_.get(li)
            if lb_m is not None and lb_m.vid == vid:
                merged.locals_.pop(li, None)

        if len(inc_pairs) == 1:
            mat_val = inc_pairs[0][1]
        else:
            sp = self._a.add_synth_phi(target_blk, Rep.REF, desc.cls, inc_pairs, vid=vid)
            mat_val = sp.placeholder

        merged.objects[vid] = ObjState(
            vid=vid,
            desc=desc,
            kind='escaped',
            fields=None,
            mat_val=mat_val,
            clobbered=True,
        )

    def materialize_object(
            self,
            vid: VId,
            blk: Block,
            before_op: Op | None,
            st: VirtualState,
            *,
            state: FrameState | None,
            into_locals: tuple[int, ...] = (),
            is_edge_mat: bool = False,
            edge_target: Block | None = None,
            is_nested_mat: bool = False,
            _visiting: set[VId] | None = None,
    ) -> Value:
        """Record a `MatRequest` for `vid` (recursively materializing any nested virtual fields first)."""

        ost = st.objects[vid]
        if ost.kind == 'escaped' and ost.mat_val is not None:
            return ost.mat_val
        if ost.fields is None:
            self._a.never_virtual_vids.add(vid)
            return ost.desc.alloc_op

        visiting = _visiting if _visiting is not None else set()
        if vid in visiting:
            self._a.never_virtual_vids.add(vid)
            return ost.desc.alloc_op

        # Refcount multiplicity soundness check: `_emit_mat_request` allocates ONE real object (`refcnt == 1`) plus
        # `Dup`s only for `into_locals[1:]`. If multiple live owned references to `vid` coexist here (e.g. an elided
        # `Dup(orig)` stolen into a field while `orig` is still live for a later `Release`, or a live SSA alias
        # alongside a local binding or nested holder), abort `vid` so original refcounts remain exact!
        ssa_live = len(ost.live_refs)
        loc_live = len(into_locals)
        other_holders = sum(
            1
            for o_vid, o_st in st.objects.items()
            if (
                o_vid != vid and
                o_vid not in visiting and
                o_st.kind in ('virtual', 'half_virtual') and
                o_st.fields is not None and
                any(fsl.vid == vid for fsl in o_st.fields.values())
            )
        )
        if (
            ssa_live > 1 or
            (ssa_live >= 1 and (loc_live >= 1 or is_nested_mat)) or
            (is_nested_mat and loc_live >= 1) or
            other_holders > 0
        ):
            self._a.never_virtual_vids.add(vid)
            return ost.desc.alloc_op

        visiting.add(vid)

        # Build a clean patched SnapshotReq for `state` (BEFORE marking `vid` escaped!) so `AllocInstance` /
        # `StoreField(fresh)` never retain dangling deleted virtual SSA values in their OOM state!
        mat_snap = (
            self._build_snapshot_req(blk, before_op, state, st)
            if state is not None else None
        )

        # Recursively materialize any nested virtual objects held in `ost.fields`
        snap_fields: dict[FieldKey, FieldSlot] = {}
        for fk, slot in ost.fields.items():
            if slot.vid is not None:
                inner_ost = st.objects.get(slot.vid)
                if inner_ost is not None and inner_ost.kind == 'virtual':
                    inner_locs = tuple(sorted(li for li, lb in st.locals_.items() if lb.vid == slot.vid))
                    inner_val = self.materialize_object(
                        slot.vid,
                        blk,
                        before_op,
                        st,
                        state=state,
                        into_locals=inner_locs,
                        is_edge_mat=is_edge_mat,
                        edge_target=edge_target,
                        is_nested_mat=True,
                        _visiting=visiting,
                    )
                    for li in inner_locs:
                        st.locals_.pop(li, None)
                        st.slot_has_real.add(li)
                    snap_fields[fk] = FieldSlot(val=inner_val, owned=True, meta=slot.meta)
                elif inner_ost is not None and inner_ost.mat_val is not None:
                    snap_fields[fk] = FieldSlot(val=inner_ost.mat_val, owned=True, meta=slot.meta)
                else:
                    self._a.never_virtual_vids.add(vid)
                    snap_fields[fk] = slot.clone()
            else:
                snap_fields[fk] = slot.clone()

        ph = make_placeholder(Rep.REF, ost.desc.cls)
        self._a.def_block[ph] = blk
        req = MatRequest(
            vid=vid,
            block=blk,
            before_op=before_op,
            fields=snap_fields,
            state=state,
            placeholder=ph,
            into_locals=into_locals,
            is_edge_mat=is_edge_mat,
            edge_target=edge_target,
            mat_snap=mat_snap,
            is_nested_mat=is_nested_mat,
        )
        self._a.block_mats[blk].append(req)
        self._a.placeholders[ph] = req

        ost.kind = 'escaped'
        ost.mat_val = ph
        ost.init_rewind_clean = False
        return ph

    def _record_state_snapshot(
            self,
            blk: Block,
            op: Op,
            st: VirtualState,
            *,
            exclude_vid: VId | None = None,
    ) -> None:
        if op.state is None:
            return
        req = self._build_snapshot_req(blk, op, op.state, st, exclude_vid=exclude_vid)
        if req is not None:
            self._a.block_snaps[blk].append(req)

    def _record_term_snapshot(self, blk: Block, st: VirtualState) -> None:
        tstate = term_state_of(blk.term)
        if tstate is None:
            return
        req = self._build_snapshot_req(blk, None, tstate, st)
        if req is not None:
            self._a.block_snaps[blk].append(req)

    def _collect_nested_fields(
            self,
            fields: dict[FieldKey, FieldSlot],
            st: VirtualState,
            out_nested: dict[VId, dict[FieldKey, FieldSlot]],
            visiting: set[VId],
    ) -> None:
        for slot in fields.values():
            ivid = slot.vid
            if ivid is None:
                continue

            iost = st.objects.get(ivid)
            if iost is not None and iost.kind in ('virtual', 'half_virtual') and iost.fields is not None:
                if ivid in out_nested or ivid in visiting:
                    continue
                visiting.add(ivid)
                cloned = {fk: sl.clone() for fk, sl in iost.fields.items()}
                out_nested[ivid] = cloned
                self._collect_nested_fields(cloned, st, out_nested, visiting)

            elif iost is not None and iost.kind == 'escaped' and iost.mat_val is not None:
                # Inner object already materialized before this snapshot: point slot at its materialized value!
                slot.val = iost.mat_val
                slot.vid = None

            else:
                # Inner object escaped without a dominating `mat_val`: keep its original alloc op alive!
                self._a.never_virtual_vids.add(ivid)
                slot.vid = None

    def _build_snapshot_req(
            self,
            blk: Block,
            op: Op | None,
            fstate: FrameState,
            st: VirtualState,
            *,
            exclude_vid: VId | None = None,
    ) -> SnapshotReq | None:
        value_snaps: dict[Value, tuple[VId, dict[FieldKey, FieldSlot]]] = {}
        pending_locals: dict[int, tuple[VId, dict[FieldKey, FieldSlot], Value | None]] = {}
        nullable_snaps: dict[Value, tuple[VId, Value, dict[FieldKey, FieldSlot]]] = {}
        nested_fields: dict[VId, dict[FieldKey, FieldSlot]] = {}
        escaped_val_repl: dict[Value, Value] = {}
        escaped_val_vids: dict[Value, VId] = {}
        strip_drops: set[Value] = set()
        strip_drop_vids: dict[Value, VId] = {}
        rewind_state: FrameState | None = None
        rewound_vids: set[VId] = set()

        # First pass: iteratively unwind to the outermost clean pre-init `alloc_op.state` whenever any virtual
        # `AllocDesc` appears as `ctor_inst` in `eff_state` (handles nested constructor splicing cleanly!).
        def _callee_depth(cf: CalleeFrame | None) -> int:
            d = 0
            while cf is not None:
                d += 1
                cf = cf.parent
            return d

        eff_state = fstate
        for _ in range(8):
            cands: list[tuple[int, VId, FrameState]] = []
            for v in set(eff_state.values()):
                if v not in st.aliases:
                    continue
                vid = st.aliases[v]
                if vid == exclude_vid:
                    continue
                ost = st.objects.get(vid)
                if (
                    ost is not None and
                    ost.kind in ('virtual', 'half_virtual') and
                    isinstance(ost.desc, AllocDesc) and
                    state_has_ctor_inst(eff_state, v)
                ):
                    if ost.init_rewind_clean and ost.desc.alloc_op.state is not None:
                        cands.append((_callee_depth(ost.desc.alloc_op.state.callee), vid, ost.desc.alloc_op.state))
                    else:
                        # Cannot rewind after external side-effect inside `__init__` -> abort `vid`
                        self._a.never_virtual_vids.add(vid)
            if not cands:
                break
            cands.sort(key=lambda t: t[0])
            _, chosen_vid, chosen_st = cands[0]
            if chosen_st is eff_state:
                break
            rewind_state = chosen_st
            eff_state = chosen_st
            rewound_vids.add(chosen_vid)

        # Scan the EFFECTIVE FrameState (`rewind_state` if rewound, else `fstate`) so any OTHER virtual objects
        # referenced inside `rewind_state` (e.g. an outer `drops v_outer` or virtual arg) are handled cleanly!
        for v in set(eff_state.values()):
            if v in st.aliases:
                vid = st.aliases[v]
                if vid == exclude_vid or vid in rewound_vids:
                    continue
                ost = st.objects.get(vid)
                if ost is None:
                    continue
                if ost.kind == 'escaped' and ost.mat_val is not None:
                    escaped_val_repl[v] = ost.mat_val
                    escaped_val_vids[v] = vid
                    continue
                if ost.kind in ('virtual', 'half_virtual') and ost.fields is not None:
                    if isinstance(ost.desc, AllocDesc) and state_has_ctor_inst(eff_state, v):
                        self._a.never_virtual_vids.add(vid)
                        continue
                    if v in eff_state.drops and not any(
                            e.value is v for e in eff_state.stack
                    ) and not any(pv is v for _, pv in eff_state.pending) and (
                            eff_state.callee is None or not any(cv is v for cv in eff_state.callee.values())
                    ):
                        strip_drops.add(v)
                        strip_drop_vids[v] = vid
                    else:
                        cloned_f = {fk: sl.clone() for fk, sl in ost.fields.items()}
                        value_snaps[v] = (vid, cloned_f)
                        self._collect_nested_fields(cloned_f, st, nested_fields, {vid})
            elif v in st.nullables:
                entry_n = st.nullables[v]
                if entry_n.vid == exclude_vid:
                    continue
                ost_n = st.objects.get(entry_n.vid)
                if (
                    ost_n is not None and
                    ost_n.kind == 'virtual' and
                    ost_n.fields is not None and
                    isinstance(ost_n.desc, (AllocDesc, RecordDesc, ListDesc, DictDesc))
                ):
                    cloned_ns = {fk: sl.clone() for fk, sl in ost_n.fields.items()}
                    nullable_snaps[v] = (entry_n.vid, entry_n.is_none, cloned_ns)
                    self._collect_nested_fields(cloned_ns, st, nested_fields, {entry_n.vid})
                else:
                    self._a.never_virtual_vids.add(entry_n.vid)
            elif v in st.folded_vals:
                fv_s, fvid_s = st.folded_vals[v]
                escaped_val_repl[v] = fv_s
                escaped_val_vids[v] = fvid_s

            elif v in st.null_markers:
                nm_vid = st.null_markers[v]
                if nm_vid != exclude_vid and nm_vid not in rewound_vids:
                    if (
                        v in eff_state.drops and
                        not any(e.value is v for e in eff_state.stack) and
                        not any(pv is v for _, pv in eff_state.pending) and
                        (eff_state.callee is None or not any(cv is v for cv in eff_state.callee.values()))
                    ):
                        strip_drops.add(v)
                        strip_drop_vids[v] = nm_vid

        # Check virtual locals (`st.locals_`) that must be visible in `eff_state.pending`!
        for lidx, lb in st.locals_.items():
            if any(pi == lidx for pi, _ in eff_state.pending):
                continue
            if self._a.local_dead_at(lidx, eff_state):
                continue
            if lb.vid is not None:
                if lb.vid == exclude_vid or lb.vid in rewound_vids:
                    continue
                ost = st.objects.get(lb.vid)
                if ost is not None and ost.kind in ('virtual', 'half_virtual') and ost.fields is not None:
                    cloned_p = {fk: sl.clone() for fk, sl in ost.fields.items()}
                    pending_locals[lidx] = (lb.vid, cloned_p, lb.live_flag)
                    self._collect_nested_fields(cloned_p, st, nested_fields, {lb.vid})
            elif lb.nullable is not None:
                entry = lb.nullable
                ost = st.objects.get(entry.vid)
                if ost is not None and ost.kind == 'virtual' and ost.fields is not None:
                    # Conditional pending local: live when `not is_none`!
                    cloned_n = {fk: sl.clone() for fk, sl in ost.fields.items()}
                    pending_locals[lidx] = (
                        entry.vid,
                        cloned_n,
                        BoolNot(args=[entry.is_none], rep=Rep.BOOL),
                    )
                    self._collect_nested_fields(cloned_n, st, nested_fields, {entry.vid})

        if (
            value_snaps or
            pending_locals or
            nullable_snaps or
            escaped_val_repl or
            strip_drops or
            rewind_state is not None
        ):
            return SnapshotReq(
                block=blk,
                op=op,
                value_snaps=value_snaps,
                pending_locals=pending_locals,
                nullable_snaps=nullable_snaps,
                nested_fields=nested_fields,
                escaped_val_repl=escaped_val_repl,
                escaped_val_vids=escaped_val_vids,
                rewind_state=rewind_state,
                strip_drops=strip_drops,
                strip_drop_vids=strip_drop_vids,
            )
        return None
