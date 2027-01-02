"""Shared refcount liveness, borrowing, and source-classification helpers."""
import sys
import typing as ta

from .... import _rt
from ...ir.graphs import Block
from ...ir.ops import BoxBool
from ...ir.ops import BuildDict
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import CallC
from ...ir.ops import CallLruCache
from ...ir.ops import CallRecord
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import CopyFreeVars
from ...ir.ops import Dup
from ...ir.ops import ListAppend
from ...ir.ops import LoadLocal
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import SetFuncAttr
from ...ir.ops import StoreDictItem
from ...ir.ops import StoreField
from ...ir.ops import StoreListInt
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import VirtualTupleIter
from ...ir.ops import VirtualZipIter
from ...ir.ops import is_raw_int_list_val
from ...ir.ops import viter_owned_ref_args
from ...ir.optraits import BORROWING_ARGS_OPS
from ...ir.optraits import FRESH_OWNED_OPS
from ...ir.optraits import is_virtual_ref_iter
from ...ir.reps import Rep
from ...ir.states import CalleeFrame
from ...ir.values import Value
from ..guards import is_non_clobbering


##


is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)


def is_pod_struct(cls: object) -> bool:
    return isinstance(cls, type) and _rt.is_pod_struct_type(cls)


# Exact types whose every instance is immortal in CPython 3.15.
IMMORTAL_TYPES: frozenset[type] = frozenset((
    bool,
    type(None),
))

# Non-None built-in scalar types with no finalizer: storing one into a field/list/dict slot almost always overwrites
# another scalar (or None/immortal), making its Release safe to mark `quiet=True` (cold path checks NO_FINALIZER).
SCALAR_NO_FIN: frozenset[type] = frozenset({
    int,
    float,
    str,
    bytes,
    bytearray,
    bool,
    complex,
    range,
})

PURE_NO_LEAVE = (
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    LoadLocal,
)


def strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


def strip_dup_cached(v: Value, cache: dict[Value, Value]) -> Value:
    """Amortized O(1) `strip_dup` with path compression over a per-pass cache."""

    if not isinstance(v, Dup):
        return v
    hit = cache.get(v)
    if hit is not None:
        return hit

    trail: list[Value] = []
    cur: Value = v
    while isinstance(cur, Dup):
        hit = cache.get(cur)
        if hit is not None:
            cur = hit
            break
        trail.append(cur)
        cur = cur.args[0]

    for node in trail:
        cache[node] = cur
    return cur


def op_has_ref(op: StoreField) -> bool:
    return op.keeps and not op.fresh and op.rep is Rep.REF


def op_borrows_arg(op: Op, v: Value) -> bool:
    """Whether every occurrence of `v` in `op.args` is strictly read-only / borrowed (never stolen or closed)."""

    if type(op) in BORROWING_ARGS_OPS:
        return True

    if isinstance(op, StoreField) and op.keeps:
        return not (op.owned and op.args[1] is v)

    if isinstance(op, CallC) and op.pure:
        return True

    if isinstance(op, CallLruCache):
        return True

    if isinstance(op, CallRecord) and op.pure:
        return True

    if isinstance(op, (ListAppend, SetFuncAttr)):
        return not (op.owned and op.args[1] is v)

    if isinstance(op, (StoreListInt, StoreDictItem)):
        return not (op.owned and op.args[2] is v)

    if isinstance(op, (BuildTuple, BuildList, BuildDict)):
        return all(not (owned and a is v) for a, owned in zip(op.args, op.owned))

    return False


def state_has_ctor_inst(op: Op, v: Value) -> bool:
    if op.state is None or op.state.callee is None:
        return False

    cf: CalleeFrame | None = op.state.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent

    return False


def state_has_live_stack_use(op: Op, v: Value) -> bool:
    return op.state is not None and any(e.value is v for e in op.state.stack)


def op_kills_src(op: Op, src: Value, src_kind: str | tuple[str, int]) -> bool:
    """Whether `op` could drop/steal/overwrite what keeps `src` alive."""

    if src_kind == 'borrowed':
        return True

    if isinstance(op, Close):
        return op.args[0] is src

    if isinstance(op, Release):
        return any(a is src for a in op.args)

    if isinstance(op, (StoreLocal, SwapLocal)):
        if op.args[0] is src and src_kind == 'ssa':
            return True
        if isinstance(src_kind, tuple) and op.index == src_kind[1]:
            return True
        return src_kind == 'any_local'

    if isinstance(op, MaterializeLocal):
        if isinstance(src_kind, tuple) and op.index == src_kind[1]:
            return True
        return src_kind == 'any_local'

    if isinstance(op, CopyFreeVars):
        if isinstance(src_kind, tuple) and op.base <= src_kind[1] < op.base + op.count:
            return True
        return src_kind == 'any_local'

    if isinstance(op, (BuildTuple, BuildList, BuildDict)):
        return any(owned and a is src for a, owned in zip(op.args, op.owned))

    if isinstance(op, (ListAppend, SetFuncAttr, StoreField)):
        return op.owned and op.args[1] is src

    if isinstance(op, (StoreListInt, StoreDictItem)):
        return op.owned and op.args[2] is src

    if is_virtual_ref_iter(op):
        return not is_raw_int_list_val(op.args[0]) and op.args[0] is src

    if isinstance(op, (VirtualTupleIter, VirtualZipIter)):
        return any(a is src for a in viter_owned_ref_args(op))

    if not is_non_clobbering(op):
        # Strictly SSA-owned values stay alive across clobbering ops as long as the op does not take them from
        # the caller's live frame stack or args.
        if src_kind == 'ssa':
            return any(a is src for a in op.args) or state_has_live_stack_use(op, src)
        return True

    return False


def classify_src(b: Block, i_def: int, src: Value) -> str | tuple[str, int]:
    """Determine what keeps `src` alive at `b.ops[i_def]`."""

    if isinstance(src, (Const, Null, BoxBool)):
        return 'const'

    if getattr(src, 'borrowed', False):
        return 'borrowed'

    if isinstance(src, (LoadLocal, MaterializeLocal)):
        return ('local', src.index)

    # Check if `src` is a fresh owned SSA op defined earlier in the same block and track any move to a local slot.
    if type(src) in FRESH_OWNED_OPS or (isinstance(src, StoreField) and op_has_ref(src)):
        for j in range(i_def - 1, -1, -1):
            if b.ops[j] is src:
                kind: str | tuple[str, int] = 'ssa'
                for k in range(j + 1, i_def):
                    mid = b.ops[k]
                    if not is_non_clobbering(mid):
                        if kind != 'ssa':
                            return 'any_local'
                        continue

                    if isinstance(mid, (StoreLocal, SwapLocal)) and mid.args[0] is src:
                        kind = ('local', mid.index)
                    elif op_kills_src(mid, src, kind):
                        return 'any_local'

                return kind

    return 'any_local'


def is_kill_op(op: Op, d: Value) -> bool:
    """Whether `op` solely consumes `d` via `Close(d)` or non-observed `Release(d, ...)`."""

    if isinstance(op, Close):
        return op.args[0] is d

    if isinstance(op, Release) and not op.observed:
        if op.args[0] is not d:
            return False
        if any(a is d for a in op.args[1:]):
            return False
        return op.state is None or not any(v is d for v in op.state.values())

    return False


def rewrite_op_dup(op: Op, d: Value, src: Value) -> None:
    if any(a is d for a in op.args):
        op.args = [src if a is d else a for a in op.args]
    if op.state is not None:
        op.state = op.state.replace_borrowed_dup(d, src)


def collect_use_blocks(order: list[Block]) -> dict[Value, set[Block]]:
    use_blocks: dict[Value, set[Block]] = {}
    for b in order:
        for phi in b.phis:
            for v in phi.incoming:
                use_blocks.setdefault(v, set()).add(b)
        for op in b.ops:
            for v in op.operands():
                use_blocks.setdefault(v, set()).add(b)
        if b.term is not None:
            for v in b.term.operands():
                use_blocks.setdefault(v, set()).add(b)
    return use_blocks
