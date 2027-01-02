"""
SSA fusion pass for round-trip wide integer chains (`FuseWideInts`, `#2`).

Recognizes two families of single-block, single-use integer arithmetic chains that may temporarily exceed signed
59-bit `Rep.INT` and reduce back into `Rep.INT`, replacing them with a single `IntWideChain` op:

1. Wrapping 64-bit mask chains (`mode='wrap_u64'`):
   Any sequence of `{add, sub, mul, lshift, and, or, xor}` (length 2..12) ending in `& mask` with non-negative `s59`
   `mask` (and no `>>` or `%`). Because two's-complement arithmetic mod `2**64` is a ring homomorphism, the chain
   lowers directly to unchecked 64-bit wrapping MIR ops with zero overflow checks, zero cold paths, and zero deopts.
2. Round-trip 2-word `i128` chains (`mode='wide_i128'`):
   Starts with `{mul, add, sub, lshift}`, continues through zero or more `{add, sub, or, xor, rshift}` (never a
   second `mul` or `lshift`, guaranteeing signed 128-bit headroom), and terminates in `% m`, `& mask` (after `>>`),
   or `>> k`. Lowers to a single-word `s59` hot path with an out-of-line 2-word `i128` cold path (or direct `i128`
   when `always_wide=True`, e.g. from already-boxed `big_ints` chains or 64-bit constants like LCG multipliers).

Matches both unboxed `IntBinary` chains AND already-`big_ints`-boxed `BoxInt`/`Const(i64)` -> `IntArithObj` /
`IntBitop` -> `IntMask`/`UnboxInt` chains (eliminating `PyLong` heap allocations in hot LCG/hash/modular-math loops).
"""
import typing as ta

from ...utils import check
from ..ir.graphs import STATE_TERM_TYPES
from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.ops import ArrayIntItem
from ..ir.ops import BoxInt
from ..ir.ops import BytesItem
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Dup
from ..ir.ops import IntArithObj
from ..ir.ops import IntBinary
from ..ir.ops import IntBitop
from ..ir.ops import IntListItem
from ..ir.ops import IntListLen
from ..ir.ops import IntMask
from ..ir.ops import IntWideChain
from ..ir.ops import LoadLocal
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import StoreLocal
from ..ir.ops import SwapLocal
from ..ir.ops import TupleIntItem
from ..ir.ops import UnboxInt
from ..ir.ops import is_exact_i64_val
from ..ir.reps import Rep
from ..ir.values import Value
from .base import Pass
from .escape.fusions.boxlocals import elide_dead_box_locals


##


_S59_MIN = -(1 << 59)
_S59_MAX = (1 << 59) - 1
_I64_MIN = -(1 << 63)
_I64_MAX = (1 << 63) - 1
_MAX_CHAIN_LEN = 12

_WRAP_OPS: frozenset[str] = frozenset(('add', 'sub', 'mul', 'lshift', 'and', 'or', 'xor'))
_EXACT_I64_OPS: frozenset[str] = frozenset(('lshift', 'rshift', 'and', 'or', 'xor', 'add', 'sub', 'mul'))
_EXACT_I64_OVF_OPS: frozenset[str] = frozenset(('lshift', 'add', 'sub', 'mul'))
_WIDE_START_OPS: frozenset[str] = frozenset(('mul', 'add', 'sub', 'lshift'))
_WIDE_MID_OPS: frozenset[str] = frozenset(('add', 'sub', 'or', 'xor', 'rshift'))
_WIDE_END_OPS: frozenset[str] = frozenset(('mod', 'and', 'rshift'))
_COMMUTATIVE_OPS: frozenset[str] = frozenset(('add', 'mul', 'and', 'or', 'xor'))
_OVERFLOW_OPS: frozenset[str] = frozenset(('mul', 'add', 'sub', 'lshift'))

# Intervening ops allowed between `chain[0]` and `chain[-1]` without violating deopt/refcount ordering.
_PURE_INTERVENING_OPS: tuple[type[Op], ...] = (
    Const,
    ConstInt,
    ConstBool,
    ConstFloat,
    LoadLocal,
    Null,
    IntListLen,
)

# Non-mutating `Rep.INT` loads that can be hoisted before `chain[0]` (and re-stated to `first_state` if checked)
# when no op in the chain can raise a Python exception before them.
_HOISTABLE_INT_LOAD_OPS: tuple[type[Op], ...] = (
    TupleIntItem,
    IntListItem,
    BytesItem,
    ArrayIntItem,
)

_NON_RAISING_INT_BINOPS: frozenset[str] = frozenset(('add', 'sub', 'mul', 'and', 'or', 'xor', 'min', 'max'))


def _strip_dup(v: Value) -> Value:
    while type(v) is Dup:
        v = v.args[0]
    return v


def _const_i64(v: Value) -> int | None:
    sv = _strip_dup(v)
    if type(sv) is ConstInt:
        return sv.value
    if type(sv) is Const and type(sv.obj) is int and _I64_MIN <= sv.obj <= _I64_MAX:
        return sv.obj
    return None


def _is_s59_const(c: int | None) -> bool:
    return c is not None and _S59_MIN <= c <= _S59_MAX


def _build_use_counts(
        order: ta.Sequence[Block],
) -> tuple[dict[Value, int], dict[Value, int], dict[Value, int], set[Value]]:
    """
    Compute across all reachable blocks:
    - `op_uses[v]`: number of times `v` appears in non-`Close` op `.args`
    - `close_uses[v]`: number of times `v` appears in `Close` op `.args`
    - `state_uses[v]`: number of times `v` appears in op/term `FrameState`s
    - `non_op_used`: values referenced by any `Phi` or `Term` operand (excluding `FrameState`s)
    """

    op_uses: dict[Value, int] = {}
    close_uses: dict[Value, int] = {}
    state_uses: dict[Value, int] = {}
    non_op_used: set[Value] = set()

    for blk in order:
        for phi in blk.phis:
            for inc in phi.incoming:
                non_op_used.add(inc)

        for op in blk.ops:
            if type(op) is Close:
                a0 = op.args[0]
                close_uses[a0] = close_uses.get(a0, 0) + 1
            else:
                for a in op.args:
                    op_uses[a] = op_uses.get(a, 0) + 1
            st = op.state
            if st is not None:
                for sv in st.values():
                    state_uses[sv] = state_uses.get(sv, 0) + 1

        term = blk.term
        if term is not None:
            if isinstance(term, STATE_TERM_TYPES):
                for sv in term.state.values():
                    state_uses[sv] = state_uses.get(sv, 0) + 1
                viter = getattr(term, 'viter', None)
                if viter is not None:
                    non_op_used.add(viter)
            else:
                for tv in term.operands():
                    non_op_used.add(tv)

    return op_uses, close_uses, state_uses, non_op_used


def _chain_state_uses_internal_only(
        chain_set: set[Op],
        intermediates: set[Value],
        state_uses: dict[Value, int],
) -> bool:
    """Verify no intermediate value is referenced by any `FrameState` outside `chain_set`."""

    internal_counts: dict[Value, int] = {}
    for op in chain_set:
        st = op.state
        if st is not None:
            for sv in st.values():
                if sv in intermediates:
                    internal_counts[sv] = internal_counts.get(sv, 0) + 1

    return all(state_uses.get(v, 0) == internal_counts.get(v, 0) for v in intermediates)


def _extract_unboxed_operand(
        v: Value,
        args_out: list[Value],
) -> tuple[int, int | None] | None:
    c = _const_i64(v)
    if c is not None:
        return -1, c
    if v.rep is Rep.INT:
        idx = len(args_out)
        args_out.append(v)
        return idx, None
    return None


def _try_fuse_unboxed_at(
        graph: Graph,
        block: Block,
        end_idx: int,
        op_pos: dict[Op, int],
        op_uses: dict[Value, int],
        state_uses: dict[Value, int],
        non_op_used: set[Value],
) -> tuple[int, int, int, list[Op], list[Op], list[IntBinary], set[Op]] | None:
    end_op = block.ops[end_idx]
    if type(end_op) is not IntBinary or end_op.op not in _WIDE_END_OPS:
        return None

    # Walk backward along single-use IntBinary chain in the same block.
    rev_chain: list[tuple[IntBinary, Value, bool]] = []
    cur: IntBinary = end_op

    # Validate final reducer op operand constraints first.
    if cur.op == 'and':
        c0, c1 = _const_i64(cur.args[0]), _const_i64(cur.args[1])
        # Prefer constant non-negative mask as RHS; allow dynamic `Rep.INT` mask (guarded `>= 0`).
        if c1 is not None and 0 <= c1 <= _S59_MAX:
            lhs_cand, other_v, rev_flag = cur.args[0], cur.args[1], False
        elif c0 is not None and 0 <= c0 <= _S59_MAX:
            lhs_cand, other_v, rev_flag = cur.args[1], cur.args[0], False
        elif isinstance(cur.args[0], IntBinary) and cur.args[0] in op_pos:
            lhs_cand, other_v, rev_flag = cur.args[0], cur.args[1], False
        elif isinstance(cur.args[1], IntBinary) and cur.args[1] in op_pos:
            lhs_cand, other_v, rev_flag = cur.args[1], cur.args[0], False
        else:
            return None
        if cur.op == 'and' and (c_mask := _const_i64(other_v)) is not None and not (0 <= c_mask <= _S59_MAX):
            return None
        rev_chain.append((cur, other_v, rev_flag))
    elif cur.op == 'mod':
        c_m = _const_i64(cur.args[1])
        if c_m is not None and (c_m == 0 or not _is_s59_const(c_m)):
            return None
        lhs_cand = cur.args[0]
        rev_chain.append((cur, cur.args[1], False))
    else:  # 'rshift'
        c_k = _const_i64(cur.args[1])
        if c_k is not None and not (0 <= c_k < 64):
            return None
        lhs_cand = cur.args[0]
        rev_chain.append((cur, cur.args[1], False))

    while len(rev_chain) < _MAX_CHAIN_LEN:
        if type(lhs_cand) is not IntBinary or lhs_cand not in op_pos:
            break
        if op_uses.get(lhs_cand, 0) != 1 or lhs_cand in non_op_used:
            break
        if lhs_cand.op not in _WRAP_OPS and lhs_cand.op != 'rshift':
            break
        if lhs_cand.op in ('lshift', 'rshift'):
            ck = _const_i64(lhs_cand.args[1])
            if ck is not None and not (0 <= ck < 64):
                break

        a0, a1 = lhs_cand.args[0], lhs_cand.args[1]
        a0_in = type(a0) is IntBinary and a0 in op_pos and op_uses.get(a0, 0) == 1 and a0 not in non_op_used
        a1_in = type(a1) is IntBinary and a1 in op_pos and op_uses.get(a1, 0) == 1 and a1 not in non_op_used

        if a0_in:
            rev_chain.append((lhs_cand, a1, False))
            lhs_cand = a0
        elif a1_in and (lhs_cand.op in _COMMUTATIVE_OPS or lhs_cand.op == 'sub'):
            rev_chain.append((lhs_cand, a0, lhs_cand.op == 'sub'))
            lhs_cand = a1
        else:
            # Start of chain reached: choose `a0` as accumulator, `a1` as step operand.
            rev_chain.append((lhs_cand, a1, False))
            lhs_cand = a0
            break

    if len(rev_chain) < 2:
        return None

    chain = list(reversed(rev_chain))
    # Trim any leading non-overflowing ops if we need `wide_i128`, or check `wrap_u64` eligibility first.
    ops_only = [c[0] for c in chain]

    # Classify mode:
    # 1. `wrap_u64`: ends in `and`, every op in `_WRAP_OPS`, at least one checked overflowable op.
    # For a dynamic mask (`and` RHS not constant), skip trivial 2-op `(x +/- y) & mask` chains so
    # `AnalyzeIntRanges` can prove `IntBinary add/sub unchecked` with zero dynamic `mask >= 0` guard.
    mode: str | None = None
    if (
        ops_only[-1].op == 'and' and
        all(o.op in _WRAP_OPS for o in ops_only) and
        any(o.op in _OVERFLOW_OPS and o.checked for o in ops_only) and (
            _const_i64(chain[-1][1]) is not None or
            len(ops_only) >= 3 or
            any(o.op in ('mul', 'lshift') for o in ops_only)
        )
    ):
        mode = 'wrap_u64'
    else:
        # 2. `wide_i128`: trim leading prefix until start op is in `_WIDE_START_OPS` and rest are in `_WIDE_MID_OPS`
        # + valid end op (`mod`, `rshift`, or `and` after an `rshift`).
        # Find the LAST op in `ops_only[:-1]` that is `mul` or `lshift` (or earliest `_WIDE_START_OPS`).
        start_idx: int | None = None
        for idx_c in range(len(ops_only) - 1):
            sub_ops = ops_only[idx_c:]
            if sub_ops[0].op not in _WIDE_START_OPS:
                continue
            if not sub_ops[0].checked and not any(o.op in _OVERFLOW_OPS and o.checked for o in sub_ops):
                continue
            if any(o.op not in _WIDE_MID_OPS for o in sub_ops[1:-1]):
                continue
            if sub_ops[-1].op == 'and' and not any(o.op == 'rshift' for o in sub_ops[1:-1]):
                continue
            start_idx = idx_c
            break

        if start_idx is not None:
            if start_idx > 0:
                lhs_cand = ops_only[start_idx - 1]
                chain = chain[start_idx:]
                ops_only = ops_only[start_idx:]
            mode = 'wide_i128'

    if mode is None or len(ops_only) < 2:
        return None

    # Verify ordering in block and safe intervening ops (no side effects / refcount mutations / leaving ops).
    positions = [op_pos[o] for o in ops_only]
    if any(positions[i] >= positions[i + 1] for i in range(len(positions) - 1)):
        return None

    first_pos, last_pos = positions[0], positions[-1]
    first_op = ops_only[0]
    first_state = first_op.state
    chain_set: set[Op] = set(ops_only)
    intermediates: set[Value] = set(ops_only[:-1])

    # Collect pure / `UnboxInt` / non-mutating int-load intervening ops to hoist cleanly right before `first_pos`.
    # Every hoisted leaving op gets `state = first_state` (deopting safely before the pure integer chain begins),
    # permitted only when no earlier op in the chain (`op_pos[o] < mid_i`) can raise a Python exception before it.
    # In `wrap_u64` mode, single-use wrapping side-operand `IntBinary` ops (e.g. `(c << 40)` in
    # `((a * b + (c << 40)) ^ d) & mask`) can also be hoisted and made unchecked mod-2**64.
    def _op_never_raises(o: IntBinary) -> bool:
        if o.op in _NON_RAISING_INT_BINOPS:
            return True
        if o.op in ('lshift', 'rshift'):
            ck_r = _const_i64(o.args[1])
            return ck_r is not None and ck_r >= 0
        if o.op == 'mod':
            cm_r = _const_i64(o.args[1])
            return cm_r is not None and cm_r != 0
        return False

    prior_never_raises = _op_never_raises(first_op)
    hoist_ops: list[Op] = []
    restate_ops: list[Op] = []
    unwrap_side_ops: list[IntBinary] = []
    unwrap_set_cur: set[Op] = set()
    for mid_i in range(first_pos + 1, last_pos):
        mid_op = block.ops[mid_i]
        if mid_op in chain_set:
            if isinstance(mid_op, IntBinary) and not _op_never_raises(mid_op):
                prior_never_raises = False
            continue
        if isinstance(mid_op, _PURE_INTERVENING_OPS):
            if any(a in chain_set or a in unwrap_set_cur for a in mid_op.args):
                return None
            hoist_ops.append(mid_op)
            continue
        if type(mid_op) is UnboxInt:
            if first_state is None or not prior_never_raises:
                return None
            if mid_op.args[0] in chain_set or mid_op.args[0] in unwrap_set_cur:
                return None
            hoist_ops.append(mid_op)
            restate_ops.append(mid_op)
            continue
        if isinstance(mid_op, _HOISTABLE_INT_LOAD_OPS):
            if any(a in chain_set or a in unwrap_set_cur for a in mid_op.args):
                return None
            if mid_op.state is not None:
                if first_state is None or not prior_never_raises:
                    return None
                restate_ops.append(mid_op)
            hoist_ops.append(mid_op)
            continue
        if type(mid_op) is IntBinary and all(a not in chain_set for a in mid_op.args):
            if not mid_op.checked and not mid_op.wrapping and not mid_op.u32_wrap and mid_op.state is None:
                if any(a in unwrap_set_cur for a in mid_op.args):
                    return None
                hoist_ops.append(mid_op)
                continue
            if (
                mode == 'wrap_u64' and
                mid_op.op in _WRAP_OPS and
                op_uses.get(mid_op, 0) == 1 and
                mid_op not in non_op_used and (
                    mid_op.op != 'lshift' or (
                        (ck_s := _const_i64(mid_op.args[1])) is not None and 0 <= ck_s < 64
                    )
                )
            ):
                hoist_ops.append(mid_op)
                unwrap_side_ops.append(mid_op)
                unwrap_set_cur.add(mid_op)
                continue
            if (
                first_state is not None and
                prior_never_raises and
                not any(a in unwrap_set_cur for a in mid_op.args) and (
                    mid_op.op in _NON_RAISING_INT_BINOPS or (
                        mid_op.op == 'rshift' and
                        (ck_m := _const_i64(mid_op.args[1])) is not None and
                        0 <= ck_m < 64
                    )
                )
            ):
                hoist_ops.append(mid_op)
                if mid_op.state is not None:
                    restate_ops.append(mid_op)
                continue
        return None

    # Every unwrapped side-op must feed solely into `chain_set | unwrap_side_ops` (never outside the wrapping mask).
    if unwrap_side_ops:
        unwrap_set: set[Op] = unwrap_set_cur
        wrap_consumers: set[Op] = chain_set | unwrap_set
        consumed_in_wrap: set[Value] = {a for co in wrap_consumers for a in co.args}
        if any(so not in consumed_in_wrap for so in unwrap_side_ops):
            return None
        intermediates = intermediates | unwrap_set
    else:
        unwrap_set = set()

    internal_state_ops: set[Op] = chain_set | set(restate_ops) | unwrap_set
    if not _chain_state_uses_internal_only(internal_state_ops, intermediates, state_uses):
        return None

    # Assemble `args` (all `Rep.INT`) and `steps`.
    if lhs_cand.rep is not Rep.INT:
        return None
    if lhs_cand in chain_set:
        return None

    args: list[Value] = [lhs_cand]
    steps: list[tuple[str, int, bool, int | None]] = []
    for op_i, other_v, rev_f in chain:
        if other_v in chain_set:
            return None
        ext = _extract_unboxed_operand(other_v, args)
        if ext is None:
            return None
        a_idx, c_val = ext
        steps.append((op_i.op, a_idx, rev_f, c_val))

    # Determine `can_leave`.
    can_leave = False
    if mode == 'wrap_u64':
        for s_op, s_idx, _s_rev, _s_c in steps:
            if s_op == 'lshift' and s_idx >= 0:
                can_leave = True
                break
        if steps[-1][1] >= 0:
            can_leave = True
    else:
        for s_op, s_idx, _s_rev, _s_c in steps:
            if s_op in ('lshift', 'rshift') and s_idx >= 0:
                can_leave = True
                break
        last_op, last_idx, _, _ = steps[-1]
        if last_op == 'rshift' or (last_op in ('mod', 'and') and last_idx >= 0):
            can_leave = True

    if can_leave and first_state is None:
        return None

    fused = IntWideChain(
        mode=check.not_none(mode),
        steps=tuple(steps),
        always_wide=False,
        can_leave=can_leave,
        args=args,
        state=first_state if can_leave else None,
    )
    graph.add(fused)
    emit_ops: list[Op] = [*hoist_ops, fused]
    remove_set: set[Op] = chain_set | set(hoist_ops)
    return first_pos, last_pos, first_pos, emit_ops, restate_ops, unwrap_side_ops, remove_set


##
# Pattern B: already-boxed `big_ints` chains -> unboxed `IntWideChain(always_wide=True)`


def _extract_boxed_leaf(
        v: Value,
        args_out: list[Value],
        owned_boxes: set[Op],
        op_pos: dict[Op, int],
        dom_unboxed: dict[Value, Value],
        *,
        allow_exact_i64: bool = False,
) -> tuple[int, int | None] | None:
    sv = _strip_dup(v)
    c = _const_i64(sv)
    if c is not None:
        return -1, c
    if type(sv) is BoxInt and sv.args[0].rep is Rep.INT:
        if not allow_exact_i64 and is_exact_i64_val(sv.args[0]):
            return None
        if sv in op_pos:
            owned_boxes.add(sv)
        idx = len(args_out)
        args_out.append(sv.args[0])
        return idx, None
    if type(sv) is MaterializeLocal and len(sv.args) == 1 and sv.args[0].rep is Rep.INT:
        if not allow_exact_i64 and is_exact_i64_val(sv.args[0]):
            return None
        idx = len(args_out)
        args_out.append(sv.args[0])
        return idx, None
    ub = dom_unboxed.get(sv)
    if ub is not None and (allow_exact_i64 or not is_exact_i64_val(ub)):
        idx = len(args_out)
        args_out.append(ub)
        return idx, None
    return None


def _plan_boxed_chain_cleanup(
        block: Block,
        all_chain_ops: list[Op],
        end_op: Op,
        owned_boxes: set[Op],
        op_pos: dict[Op, int],
        op_uses: dict[Value, int],
        close_uses: dict[Value, int],
        state_uses: dict[Value, int],
        non_op_used: set[Value],
        *,
        can_leave: bool,
) -> tuple[int, int, list[Op], list[Op], set[Op]] | None:
    """
    Validate and plan hoisting/cleanup for a boxed chain `[first_pos .. last_pos]` in `block`.
    Returns `(first_pos, last_pos, hoist_ops, restate_ops, remove_set)` or `None`.
    """

    chain_set: set[Op] = set(all_chain_ops)
    positions = sorted(op_pos[o] for o in chain_set)
    first_pos, last_pos = positions[0], positions[-1]
    if op_pos[end_op] != last_pos:
        return None

    first_op = block.ops[first_pos]
    first_state = first_op.state
    has_restate = any(
        type(o) is IntBinary and o.state is not None
        for o in block.ops[first_pos + 1:last_pos]
    )
    first_state_kept = can_leave or has_restate
    if first_state_kept and first_state is None:
        return None

    kept_state_vals: set[Value] = (
        set(first_state.values()) if (first_state_kept and first_state is not None) else set()
    )

    block_close_counts: dict[Value, int] = {}
    for o in block.ops:
        if type(o) is Close:
            a0 = o.args[0]
            block_close_counts[a0] = block_close_counts.get(a0, 0) + 1

    dead_boxes: set[Op] = {
        bx
        for bx in owned_boxes
        if (
            bx not in kept_state_vals and
            bx not in non_op_used and
            block_close_counts.get(bx, 0) == close_uses.get(bx, 0) and
            op_uses.get(bx, 0) == sum(
                1
                for co in chain_set
                for a in co.args
                if a is bx
            )
        )
    }
    boxed_interm: set[Value] = {o for o in all_chain_ops if o is not end_op} | dead_boxes

    for bi in boxed_interm:
        if block_close_counts.get(bi, 0) != close_uses.get(bi, 0):
            return None

    kill_closes: set[Op] = {o for o in block.ops if type(o) is Close and o.args[0] in boxed_interm}
    remove_set: set[Op] = chain_set | dead_boxes | kill_closes

    hoist_ops: list[Op] = []
    hoisted_set: set[Op] = set()
    restate_ops: list[Op] = []
    seen_hoisted_box = False
    for mid_i in range(first_pos + 1, last_pos):
        mid_op = block.ops[mid_i]
        if mid_op in remove_set:
            continue
        if isinstance(mid_op, _PURE_INTERVENING_OPS):
            hoist_ops.append(mid_op)
            hoisted_set.add(mid_op)
            continue
        if (
            type(mid_op) is IntBinary and
            all(
                a not in remove_set and (a not in op_pos or op_pos[a] < first_pos or a in hoisted_set)
                for a in mid_op.args
            )
        ):
            if mid_op.state is not None:
                if first_state is None or seen_hoisted_box:
                    return None
                restate_ops.append(mid_op)
            hoist_ops.append(mid_op)
            hoisted_set.add(mid_op)
            continue
        if (
            (
                type(mid_op) is BoxInt or
                (type(mid_op) is MaterializeLocal and len(mid_op.args) == 1)
            ) and
            not can_leave and
            mid_op.args[0] not in remove_set and
            (mid_op.args[0] not in op_pos or op_pos[mid_op.args[0]] < first_pos or mid_op.args[0] in hoisted_set)
        ):
            hoist_ops.append(mid_op)
            hoisted_set.add(mid_op)
            seen_hoisted_box = True
            continue
        return None

    dropped_state_ops: set[Op] = (remove_set - {first_op}) | set(restate_ops) if first_state_kept else (
        remove_set | set(restate_ops)
    )
    if not _chain_state_uses_internal_only(dropped_state_ops, boxed_interm, state_uses):
        return None

    return first_pos, last_pos, hoist_ops, restate_ops, remove_set | hoisted_set


def _try_fuse_boxed_at(
        graph: Graph,
        block: Block,
        end_idx: int,
        op_pos: dict[Op, int],
        op_uses: dict[Value, int],
        close_uses: dict[Value, int],
        state_uses: dict[Value, int],
        non_op_used: set[Value],
        dom_unboxed: dict[Value, Value],
) -> tuple[int, int, int, list[Op], list[Op], list[IntBinary], set[Op]] | None:
    """
    Collapse a `big_ints`-boxed chain ending at `IntMask(x, mask)` or `UnboxInt(IntArithObj('mod') | IntBitop)`
    whose leaf inputs are `BoxInt`/`MaterializeLocal`/unboxed or `i64` `Const(int)` into `IntWideChain`.
    """

    end_op = block.ops[end_idx]
    rev_chain: list[tuple[Op, str, Value | None, int | None, bool]] = []
    cur_ref: Value

    if type(end_op) is IntMask:
        if not (0 <= end_op.mask <= _S59_MAX):
            return None
        cur_ref = end_op.args[0]
        rev_chain.append((end_op, 'and', None, end_op.mask, False))
    elif type(end_op) is UnboxInt and not end_op.maybe_null:
        inner = end_op.args[0]
        if (
            isinstance(inner, IntArithObj) and
            inner.op == 'mod' and
            inner in op_pos and
            op_uses.get(inner, 0) == 1 and
            inner not in non_op_used
        ):
            cm = _const_i64(inner.args[1])
            if cm is not None and (cm == 0 or not _is_s59_const(cm)):
                return None
            rev_chain.append((end_op, '__unbox__', None, None, False))
            rev_chain.append((inner, 'mod', inner.args[1], None, False))
            cur_ref = inner.args[0]
        elif (
            isinstance(inner, IntBitop) and
            inner.op == 'rshift' and
            inner in op_pos and
            op_uses.get(inner, 0) == 1 and
            inner not in non_op_used
        ):
            ck = _const_i64(inner.args[1])
            if ck is not None and not (0 <= ck < 64):
                return None
            rev_chain.append((end_op, '__unbox__', None, None, False))
            rev_chain.append((inner, 'rshift', inner.args[1], None, False))
            cur_ref = inner.args[0]
        else:
            return None
    else:
        return None

    # Walk backward through single-use `IntArithObj` / `IntBitop` in the same block.
    while len(rev_chain) < _MAX_CHAIN_LEN + 1:
        if not isinstance(cur_ref, (IntArithObj, IntBitop)) or cur_ref not in op_pos:
            break
        if op_uses.get(cur_ref, 0) != 1 or cur_ref in non_op_used:
            break
        kop = cur_ref.op
        if kop not in _WRAP_OPS and kop != 'rshift':
            break
        if kop in ('lshift', 'rshift'):
            ck = _const_i64(cur_ref.args[1])
            if ck is not None and not (0 <= ck < 64):
                break

        a0, a1 = cur_ref.args[0], cur_ref.args[1]
        a0_in = (
            isinstance(a0, (IntArithObj, IntBitop)) and
            a0 in op_pos and
            op_uses.get(a0, 0) == 1 and
            a0 not in non_op_used
        )
        a1_in = (
            isinstance(a1, (IntArithObj, IntBitop)) and
            a1 in op_pos and
            op_uses.get(a1, 0) == 1 and
            a1 not in non_op_used
        )
        if a0_in:
            rev_chain.append((cur_ref, kop, a1, None, False))
            cur_ref = a0
        elif a1_in and (kop in _COMMUTATIVE_OPS or kop == 'sub'):
            rev_chain.append((cur_ref, kop, a0, None, kop == 'sub'))
            cur_ref = a1
        else:
            rev_chain.append((cur_ref, kop, a1, None, False))
            cur_ref = a0
            break

    # Drop synthetic `__unbox__` marker from step list while keeping `end_op` in `ops_only`.
    all_chain_ops = [item[0] for item in reversed(rev_chain)]
    step_items = [item for item in reversed(rev_chain) if item[1] != '__unbox__']
    if not step_items:
        return None

    step_names = [s[1] for s in step_items]
    mode: str | None = None
    exact_rshift_k: int | None = None
    if len(step_items) == 1:
        if step_names[0] == 'and':
            mode = 'wrap_u64'
        elif (
            step_names[0] == 'rshift' and
            (ck_e := _const_i64(check.not_none(step_items[0][2]))) is not None and
            5 <= ck_e < 64
        ):
            exact_rshift_k = ck_e
        else:
            return None
    elif step_names[-1] == 'and' and all(n in _WRAP_OPS for n in step_names):
        mode = 'wrap_u64'
    elif (
        step_names[0] in _WIDE_START_OPS and
        all(n in _WIDE_MID_OPS for n in step_names[1:-1]) and
        (step_names[-1] in ('mod', 'rshift') or (step_names[-1] == 'and' and 'rshift' in step_names[1:-1]))
    ):
        mode = 'wide_i128'
    else:
        return None

    allow_exact = mode == 'wrap_u64' or exact_rshift_k is not None
    # Extract leaf `Rep.INT` accumulator (`BoxInt`, 1-arg `MaterializeLocal`, or dominating `UnboxInt`).
    cur_box = _strip_dup(cur_ref)
    owned_boxes: set[Op] = set()
    if type(cur_box) is BoxInt and cur_box.args[0].rep is Rep.INT:
        if not allow_exact and is_exact_i64_val(cur_box.args[0]):
            return None
        if cur_box in op_pos:
            owned_boxes.add(cur_box)
        acc_int = cur_box.args[0]
    elif type(cur_box) is MaterializeLocal and len(cur_box.args) == 1 and cur_box.args[0].rep is Rep.INT:
        if not allow_exact and is_exact_i64_val(cur_box.args[0]):
            return None
        acc_int = cur_box.args[0]
    elif (ub_acc := dom_unboxed.get(cur_box)) is not None and (allow_exact or not is_exact_i64_val(ub_acc)):
        acc_int = ub_acc
    else:
        return None

    # 1-step `IntMask(BoxInt(exact_i64), mask)` and `UnboxInt(IntBitop('rshift', BoxInt(exact_i64), k >= 5))`
    # apply strictly to `exact_i64` accumulators (s59 values are already folded by `FoldConstants`).
    if len(step_items) == 1 and not is_exact_i64_val(acc_int):
        return None

    if exact_rshift_k is not None:
        cleaned_rs = _plan_boxed_chain_cleanup(
            block,
            all_chain_ops,
            end_op,
            owned_boxes,
            op_pos,
            op_uses,
            close_uses,
            state_uses,
            non_op_used,
            can_leave=False,
        )
        if cleaned_rs is None:
            return None
        first_pos, last_pos, hoist_ops, restate_ops, remove_set = cleaned_rs
        ck_op = ConstInt(value=exact_rshift_k)
        graph.add(ck_op)
        rs_op = IntBinary(op='rshift', checked=False, args=[acc_int, ck_op], state=None)
        graph.add(rs_op)
        emit_pos = first_pos if hoist_ops else last_pos
        return first_pos, last_pos, emit_pos, [*hoist_ops, ck_op, rs_op], restate_ops, [], remove_set

    args: list[Value] = [acc_int]
    steps: list[tuple[str, int, bool, int | None]] = []

    for _op_i, s_name, other_v, fixed_c, rev_f in step_items:
        if fixed_c is not None:
            steps.append((s_name, -1, rev_f, fixed_c))
            continue
        ext = _extract_boxed_leaf(
            check.not_none(other_v),
            args,
            owned_boxes,
            op_pos,
            dom_unboxed,
            allow_exact_i64=allow_exact,
        )
        if ext is None:
            return None
        a_idx, c_val = ext
        # For `mod`, dynamic divisor must be `s59` (guaranteed by `BoxInt(Rep.INT)`), and const must fit `s59` != 0.
        if s_name == 'mod' and a_idx < 0 and (c_val is None or c_val == 0 or not _is_s59_const(c_val)):
            return None
        steps.append((s_name, a_idx, rev_f, c_val))

    # Determine `can_leave` before finalizing dead-box cleanup (since `first_op.state` stays alive iff `can_leave`).
    can_leave = False
    if mode == 'wrap_u64':
        for s_op, s_idx, _s_rev, _s_c in steps:
            if s_op == 'lshift' and s_idx >= 0:
                can_leave = True
                break
        if steps[-1][1] >= 0:
            can_leave = True
    else:
        for s_op, s_idx, _s_rev, _s_c in steps:
            if s_op in ('lshift', 'rshift') and s_idx >= 0:
                can_leave = True
                break
        last_op, last_idx, _, _ = steps[-1]
        if last_op == 'rshift' or (last_op in ('mod', 'and') and last_idx >= 0):
            can_leave = True

    cleaned = _plan_boxed_chain_cleanup(
        block,
        all_chain_ops,
        end_op,
        owned_boxes,
        op_pos,
        op_uses,
        close_uses,
        state_uses,
        non_op_used,
        can_leave=can_leave,
    )
    if cleaned is None:
        return None
    first_pos, last_pos, hoist_ops, restate_ops, remove_set = cleaned
    first_state = block.ops[first_pos].state

    fused = IntWideChain(
        mode=check.not_none(mode),
        steps=tuple(steps),
        always_wide=True,
        can_leave=can_leave,
        args=args,
        state=first_state if can_leave else None,
    )
    graph.add(fused)
    emit_pos = first_pos if hoist_ops else last_pos
    emit_ops: list[Op] = [*hoist_ops, fused]
    return first_pos, last_pos, emit_pos, emit_ops, restate_ops, [], remove_set


def _try_fuse_boxed_exact_i64_at(
        graph: Graph,
        block: Block,
        end_idx: int,
        op_pos: dict[Op, int],
        op_uses: dict[Value, int],
        close_uses: dict[Value, int],
        state_uses: dict[Value, int],
        non_op_used: set[Value],
        dom_unboxed: dict[Value, Value],
) -> tuple[int, int, int, list[Op], list[Op], list[IntBinary], set[Op]] | None:
    """
    Collapse a `big_ints`-boxed `IntBitop`/`IntArithObj` chain over `_EXACT_I64_OPS` whose leaves are already unboxed
    s59 ints / i64 constants into `IntWideChain(mode='exact_i64')` + `BoxInt`. Downstream `wrap_u64` chains can
    consume the `exact_i64` value directly, and `elide_loop_scalar_local_boxes` eliminates the `BoxInt` + local swap
    when the intermediate local is only observed on deopt or loop exit.
    """

    end_op = block.ops[end_idx]
    if not isinstance(end_op, (IntArithObj, IntBitop)) or end_op.op not in _EXACT_I64_OPS:
        return None

    rev_chain: list[tuple[Op, str, Value, bool]] = []
    cur_ref: Value = end_op

    while len(rev_chain) < _MAX_CHAIN_LEN:
        if not isinstance(cur_ref, (IntArithObj, IntBitop)) or cur_ref not in op_pos:
            break
        if cur_ref is not end_op and (op_uses.get(cur_ref, 0) != 1 or cur_ref in non_op_used):
            break
        kop = cur_ref.op
        if kop not in _EXACT_I64_OPS:
            break
        if kop in ('lshift', 'rshift'):
            ck = _const_i64(cur_ref.args[1])
            if ck is not None and not (0 <= ck < 64):
                break

        a0, a1 = cur_ref.args[0], cur_ref.args[1]
        a0_in = (
            isinstance(a0, (IntArithObj, IntBitop)) and
            a0 in op_pos and
            a0.op in _EXACT_I64_OPS and
            op_uses.get(a0, 0) == 1 and
            a0 not in non_op_used
        )
        a1_in = (
            isinstance(a1, (IntArithObj, IntBitop)) and
            a1 in op_pos and
            a1.op in _EXACT_I64_OPS and
            op_uses.get(a1, 0) == 1 and
            a1 not in non_op_used
        )
        if a0_in:
            rev_chain.append((cur_ref, kop, a1, False))
            cur_ref = a0
        elif a1_in and (kop in _COMMUTATIVE_OPS or kop == 'sub'):
            rev_chain.append((cur_ref, kop, a0, kop == 'sub'))
            cur_ref = a1
        else:
            rev_chain.append((cur_ref, kop, a1, False))
            cur_ref = a0
            break

    if not rev_chain:
        return None

    # A 1-op `exact_i64` chain still emits `BoxInt(fused)`, so only fuse it when a downstream consumer in the same
    # block can eliminate that box (`StoreLocal`/`SwapLocal` dead-local elision, `IntMask`, or `IntBitop('rshift')`).
    if len(rev_chain) == 1:
        has_box_eliding_user = any(
            (
                isinstance(u, (StoreLocal, SwapLocal, IntMask)) or
                (type(u) is IntBitop and u.op == 'rshift')
            ) and any(a is end_op for a in u.args)
            for u in block.ops[end_idx + 1:]
        )
        if not has_box_eliding_user:
            return None

    step_items = list(reversed(rev_chain))
    all_chain_ops = [s[0] for s in step_items]

    # Extract leaf `s59` accumulator (`BoxInt`, 1-arg `MaterializeLocal`, or dominating `UnboxInt`).
    cur_box = _strip_dup(cur_ref)
    owned_boxes: set[Op] = set()
    if type(cur_box) is BoxInt and cur_box.args[0].rep is Rep.INT and not is_exact_i64_val(cur_box.args[0]):
        if cur_box in op_pos:
            owned_boxes.add(cur_box)
        acc_int = cur_box.args[0]
    elif (
        type(cur_box) is MaterializeLocal and
        len(cur_box.args) == 1 and
        cur_box.args[0].rep is Rep.INT and
        not is_exact_i64_val(cur_box.args[0])
    ):
        acc_int = cur_box.args[0]
    elif (ub_acc := dom_unboxed.get(cur_box)) is not None and not is_exact_i64_val(ub_acc):
        acc_int = ub_acc
    else:
        return None

    args: list[Value] = [acc_int]
    steps: list[tuple[str, int, bool, int | None]] = []
    for _op_i, s_name, other_v, rev_f in step_items:
        ext = _extract_boxed_leaf(
            other_v,
            args,
            owned_boxes,
            op_pos,
            dom_unboxed,
            allow_exact_i64=False,
        )
        if ext is None:
            return None
        a_idx, c_val = ext
        steps.append((s_name, a_idx, rev_f, c_val))

    can_leave = any(
        s_op in _EXACT_I64_OVF_OPS or (s_op == 'rshift' and s_idx >= 0)
        for s_op, s_idx, _rev, _c in steps
    )

    cleaned = _plan_boxed_chain_cleanup(
        block,
        all_chain_ops,
        end_op,
        owned_boxes,
        op_pos,
        op_uses,
        close_uses,
        state_uses,
        non_op_used,
        can_leave=can_leave,
    )
    if cleaned is None:
        return None
    first_pos, last_pos, hoist_ops, restate_ops, remove_set = cleaned
    first_state = block.ops[first_pos].state

    fused = IntWideChain(
        mode='exact_i64',
        steps=tuple(steps),
        always_wide=True,
        can_leave=can_leave,
        args=args,
        state=first_state if can_leave else None,
    )
    graph.add(fused)
    boxed = BoxInt(args=[fused])
    graph.add(boxed)
    emit_pos = first_pos if hoist_ops else last_pos
    emit_ops: list[Op] = [*hoist_ops, fused, boxed]
    return first_pos, last_pos, emit_pos, emit_ops, restate_ops, [], remove_set


class FuseWideInts(Pass):
    """Fuse round-trip wide-int, wrapping `u64` mask, and `exact_i64` arithmetic chains into `IntWideChain`."""

    @property
    def name(self) -> str:
        return 'fuse-wide-ints'

    def run(self, graph: Graph) -> bool:
        if graph.observed:
            return False

        order = graph.reachable()
        if not order:
            return False

        changed_any = False
        # Run up to 2 rounds so newly emitted `exact_i64` + `BoxInt` chains immediately unlock downstream
        # `wrap_u64` `IntArithObj -> IntMask` fusions in the same pass.
        for _round in range(2):
            op_uses, close_uses, state_uses, non_op_used = _build_use_counts(order)
            entry_unboxed: dict[Value, Value] = {}
            for eop in order[0].ops:
                if type(eop) is UnboxInt and not eop.maybe_null:
                    entry_unboxed.setdefault(_strip_dup(eop.args[0]), eop)

            repl: dict[Value, Value] = {}
            changed = False

            for blk in order:
                if len(blk.ops) < 2:
                    continue

                dom_unboxed = entry_unboxed if blk is not order[0] else {}
                # Scan from back to front so outer/longer chains fuse before inner sub-chains.
                op_pos = {o: i for i, o in enumerate(blk.ops)}
                removed_any: set[Op] = set()
                inserted: dict[int, list[Op]] = {}
                idx = len(blk.ops) - 1
                while idx >= 0:
                    op = blk.ops[idx]
                    if op in removed_any:
                        idx -= 1
                        continue

                    match: tuple[int, int, int, list[Op], ta.Sequence[Op], list[IntBinary], set[Op]] | None = None
                    if idx >= 1 and type(op) is IntBinary and op.op in _WIDE_END_OPS:
                        match = _try_fuse_unboxed_at(
                            graph,
                            blk,
                            idx,
                            op_pos,
                            op_uses,
                            state_uses,
                            non_op_used,
                        )
                    elif idx >= 1 and type(op) in (IntMask, UnboxInt):
                        match = _try_fuse_boxed_at(
                            graph,
                            blk,
                            idx,
                            op_pos,
                            op_uses,
                            close_uses,
                            state_uses,
                            non_op_used,
                            dom_unboxed,
                        )
                    elif isinstance(op, (IntArithObj, IntBitop)) and op.op in _EXACT_I64_OPS:
                        match = _try_fuse_boxed_exact_i64_at(
                            graph,
                            blk,
                            idx,
                            op_pos,
                            op_uses,
                            close_uses,
                            state_uses,
                            non_op_used,
                            dom_unboxed,
                        )

                    if match is not None:
                        first_pos, _last_pos, emit_pos, emit_ops, restate_ops, unwrap_side_ops, remove_set = match
                        if not (remove_set & removed_any) and emit_pos not in inserted:
                            first_state = blk.ops[first_pos].state
                            for rop in restate_ops:
                                rop.state = first_state
                            for side_op in unwrap_side_ops:
                                side_op.checked = False
                                side_op.wrapping = True
                                side_op.state = None
                            repl[op] = emit_ops[-1]
                            removed_any.update(remove_set)
                            inserted[emit_pos] = emit_ops
                            changed = True
                            idx = first_pos - 1
                            continue

                    idx -= 1

                if inserted:
                    new_ops: list[Op] = []
                    for i, op in enumerate(blk.ops):
                        if i in inserted:
                            new_ops.extend(inserted[i])
                        elif op not in removed_any:
                            new_ops.append(op)
                    blk.ops = new_ops

            if not changed:
                break
            graph.replace(repl)
            changed_any = True

        if changed_any:
            order = graph.reachable()
            elide_dead_box_locals(graph, order)

        return changed_any
