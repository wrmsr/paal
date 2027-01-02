"""List and `ctor(map(...))` peephole fusion rules."""
import typing as ta

from ....ir.graphs import Block
from ....ir.ops import BuildList
from ....ir.ops import Call
from ....ir.ops import CallMapCtor
from ....ir.ops import CheckBreaker
from ....ir.ops import Const
from ....ir.ops import ConstInt
from ....ir.ops import GuardType
from ....ir.ops import IntBinary
from ....ir.ops import ListExtend
from ....ir.ops import ListReversePrefix
from ....ir.ops import ListSliceStep
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import StoreListSlice
from ....ir.ops import VirtualBoundMethod
from ....ir.ops import VirtualEmptyDict
from ....ir.ops import VirtualFunc
from ....ir.ops import VirtualTuple
from ....ir.reps import Rep
from ....ir.values import Value
from ....matching import FusionContext
from ....matching import FusionRule
from ...guards import is_non_clobbering
from ..common import is_single_kill


##


class EmptyListExtendFusion(FusionRule):
    """Delete no-op `ListExtend(lst, BuildList 0)` when the empty list has no other uses."""

    @property
    def name(self) -> str:
        return 'empty-list-extend'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (BuildList,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if not isinstance(op, BuildList) or op.args or not ctx.uses.is_block_local(op, block):
            return None

        uses = [j for j in range(idx + 1, len(block.ops)) if any(v is op for v in block.ops[j].operands())]
        if len(uses) != 2:
            return None

        j_ext, j_kill = uses
        ext = block.ops[j_ext]
        kill = block.ops[j_kill]
        if not isinstance(ext, ListExtend) or ext.args[1] is not op or ext.args[0] is op:
            return None
        if not is_single_kill(kill, op):
            return None

        # Delete highest index first to preserve indices.
        del block.ops[j_kill]
        del block.ops[j_ext]
        del block.ops[idx]
        ctx.uses.drop(op)
        return idx


class MapCtorFusion(FusionRule):
    """
    Fuse `ctor(map(fn, seq))` (`Call 2 map` immediately followed by `Call 1 ctor` consuming the map iterator)
    into `CallMapCtor(ctor, fn, seq)` so `rt_call_map_ctor` can loop directly over exact `list`/`tuple`
    inputs and invoke compiled functions (including `functools.partial` / bound methods) via direct frames.
    """

    @property
    def name(self) -> str:
        return 'map-ctor'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (Call,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if not (
            type(op) is Call and
            not op.kw and
            not op.observed and
            op.instr.oparg == 2 and
            len(op.args) == 4 and
            isinstance(op.args[0], Const) and
            op.args[0].obj is map and
            isinstance(op.args[1], Null) and
            op.state is not None and
            op.state.callee is None and
            len(op.state.stack) >= 6 and
            ctx.uses.is_block_local(op, block)
        ):
            return None

        k = idx + 1
        if k < len(block.ops) and isinstance(block.ops[k], CheckBreaker):
            k += 1
        if k >= len(block.ops):
            return None

        ctor_op = block.ops[k]
        if (
            type(ctor_op) is not Call or
            ctor_op.kw or
            ctor_op.observed or
            ctor_op.instr.oparg != 1 or
            len(ctor_op.args) != 3 or
            not isinstance(ctor_op.args[1], Null) or
            ctor_op.args[2] is not op or
            ctor_op.state is None or
            ctor_op.state.callee is not None
        ):
            return None

        if op.instr.handler != ctor_op.instr.handler:
            return None

        for j, other in enumerate(block.ops):
            if j in (idx, k) or (k == idx + 2 and j == idx + 1):
                continue
            if any(v is op for v in other.operands()):
                return None

        st_map = op.state
        ctor_e, null0_e, map_e, null1_e, fn_e, seq_e = st_map.stack[-6:]
        if (
            ctor_e.value is not ctor_op.args[0] or
            null0_e.value is not ctor_op.args[1] or
            map_e.value is not op.args[0] or
            null1_e.value is not op.args[1] or
            fn_e.value is not op.args[2] or
            seq_e.value is not op.args[3]
        ):
            return None

        if null0_e.owned or map_e.owned or null1_e.owned:
            return None

        for ent in (ctor_e, fn_e, seq_e):
            if (
                ent.local is not None or
                ent.dup or
                ent.value.rep is not Rep.REF or
                isinstance(ent.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc))
            ):
                return None

        fused = ta.cast(Op, ctx.graph.add(CallMapCtor(
            args=[ctor_e.value, fn_e.value, seq_e.value],
            owned=(ctor_e.owned, fn_e.owned, seq_e.owned),
            instr=ctor_op.instr,
            state=st_map,
        )))
        block.ops[idx:k + 1] = [fused]
        ctx.graph.replace({ctor_op: fused})
        ctx.uses.drop(op)
        ctx.uses.transfer(ctor_op, fused)
        return idx + 1


def _is_k_plus_one(stop_v: Value, k_val: Value) -> bool:
    if not isinstance(stop_v, IntBinary) or stop_v.op != 'add' or stop_v.wrapping or stop_v.u32_wrap:
        return False
    return (
        (
            stop_v.args[0] is k_val and
            isinstance(stop_v.args[1], ConstInt) and
            stop_v.args[1].value == 1
        ) or
        (
            stop_v.args[1] is k_val and
            isinstance(stop_v.args[0], ConstInt) and
            stop_v.args[0].value == 1
        )
    )


def _scan_reverse_prefix_uses(
        block: Block,
        idx: int,
        op: ListSliceStep,
        lst: Value,
        k_val: Value,
) -> tuple[int, int, IntBinary] | None:
    store_idx = -1
    kill_idx = -1
    add_op: IntBinary | None = None

    for j in range(idx + 1, len(block.ops)):
        mid = block.ops[j]
        if any(a is op for a in mid.args):
            if (
                store_idx < 0 and
                isinstance(mid, StoreListSlice) and
                mid.none_mask == 1 and
                mid.args[0] is lst and
                mid.args[3] is op
            ):
                stop_v = mid.args[2]
                if not _is_k_plus_one(stop_v, k_val):
                    return None
                store_idx = j
                add_op = ta.cast(IntBinary, stop_v)

            elif store_idx >= 0 and kill_idx < 0 and is_single_kill(mid, op):
                kill_idx = j

            else:
                return None

        elif mid.state is not None and any(v is op for v in mid.state.values()):
            if store_idx >= 0 or not is_non_clobbering(mid):
                return None
            # Only allow `mid` to be the `k + 1` IntBinary or a pure GuardType(lst, list).
            if not (isinstance(mid, IntBinary) or (isinstance(mid, GuardType) and mid.args[0] is lst)):
                return None

        elif store_idx < 0 and not is_non_clobbering(mid):
            return None

    if store_idx <= idx or kill_idx <= store_idx or add_op is None:
        return None
    return store_idx, kill_idx, add_op


class ListReversePrefixFusion(FusionRule):
    """
    Fuse `lst[:k + 1] = lst[k::-1]` (`ListSliceStep(lst, k, _, -1, mask=2)` -> `IntBinary add k, 1` ->
    `StoreListSlice(lst, _, k+1, tmp, mask=1)` -> `Close(tmp)`) into zero-allocation in-place
    `ListReversePrefix(lst, k)`.
    """

    @property
    def name(self) -> str:
        return 'list-reverse-prefix'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (ListSliceStep,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if not (
            isinstance(op, ListSliceStep) and
            op.none_mask == 2 and
            isinstance(op.args[3], ConstInt) and
            op.args[3].value == -1 and
            op.state is not None and
            ctx.uses.is_block_local(op, block)
        ):
            return None

        lst, k_val = op.args[0], op.args[1]
        scanned = _scan_reverse_prefix_uses(block, idx, op, lst, k_val)
        if scanned is None:
            return None
        store_idx, kill_idx, add_op = scanned

        add_idx = -1
        for m in range(idx + 1, store_idx):
            if block.ops[m] is add_op:
                add_idx = m
                break

        if (
            add_idx <= idx or
            not ctx.uses.is_block_local(add_op, block) or
            not all(
                m == store_idx or not any(v is add_op for v in block.ops[m].operands())
                for m in range(len(block.ops))
            )
        ):
            return None

        for m in range(idx + 1, kill_idx):
            if m in (add_idx, store_idx):
                continue
            if (mst := block.ops[m].state) is not None and any(v is op for v in mst.values()):
                return None

        rev = ta.cast(Op, ctx.graph.add(ListReversePrefix(
            args=[lst, k_val], state=op.state,
        )))
        drop_idxs = {idx, add_idx, store_idx, kill_idx}
        new_ops = [o for m, o in enumerate(block.ops) if m not in drop_idxs]
        new_ops.insert(idx, rev)
        block.ops = new_ops
        ctx.uses.drop(op)
        ctx.uses.drop(add_op)
        return idx + 1
