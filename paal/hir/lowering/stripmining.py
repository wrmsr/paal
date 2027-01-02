"""
Loop strip-mining and preheader bounds-check hoisting for counted `range(..., 1)` loops over locked arrays/bytearrays.

Transforms eligible 2-block `VirtualRangeIter(start, stop, ConstInt(1))` loops over mutex-locked `array.array`
(`'d'`, `'i'`, `'I'`, `'B'`) and `bytearray` into a strip-mined chunk loop (`STRIP = 4096`):

    pre -> sm_guard --(fail)--> hdr (original unmodified scalar loop + BackEdge)
              |
            (pass)
              v
           sm_outer --(rem <= 1)--> hdr
              |
           (rem >= 2)
              v
           sm_inner  (pure single-block counted loop, zero bounds checks, zero BackEdge -> auto-vectorized by QBE)
              |
              v
           sm_after --> hdr --> body (runs 1 iter + real BackEdge) --(sm_ok)--> sm_outer

Because the original `hdr` + `body` + `BackEdge` are kept completely unmodified (no duplicated `FrameState` or
`BackEdge`), deoptimization, signals, `sys.monitoring`, `IndexError`/`OverflowError`, typecode mismatches, and
free-threaded contention all remain 100% identical to CPython while `sm_inner` vectorizes to SSE2/AVX2/NEON.
"""
import typing as ta

from ...mir.nodes import Conv
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import ScalarConst
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Block
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Jump
from ..ir.ops import ArrayBuf
from ..ir.ops import ArrayDoubleItem
from ..ir.ops import ArrayIntItem
from ..ir.ops import ArrayLen
from ..ir.ops import BackEdge
from ..ir.ops import ByteArrayItem
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import FloatBinary
from ..ir.ops import FloatNeg
from ..ir.ops import IntBinary
from ..ir.ops import IntWideChain
from ..ir.ops import Op
from ..ir.ops import RangeIdx
from ..ir.ops import StoreArrayDouble
from ..ir.ops import StoreArrayInt
from ..ir.ops import StoreByteArrayItem
from ..ir.ops import VirtualRangeIter
from ..ir.reps import Rep
from ..ir.values import Phi
from ..ir.values import Value
from .builtins.common import ARR
from .builtins.common import BA
from .mirstate import MirEmitter


##


STRIP_CHUNK: int = 4096

# Integer value domain bitmask tracked inside `sm_inner`.
_DOM_U8 = 1 << 0     # 0..255
_DOM_U32 = 1 << 1    # 0..0xFFFFFFFF
_DOM_S32 = 1 << 2    # -2**31..2**31 - 1
_DOM_MOD8 = 1 << 3   # low 8 bits exact
_DOM_MOD32 = 1 << 4  # low 32 bits exact

_WRAP_W4_OPS = frozenset({'add', 'sub', 'mul', 'and', 'or', 'xor', 'lshift'})
_WRAP_W1_OPS = frozenset({'add', 'sub', 'and', 'or', 'xor'})


class _PhiPlan:
    __slots__ = (
        'phi',
        'kind',
        'red_op',
        'red_kind',
        'red_rhs',
        'red_dom',
        'red_mask',
        'const_bool',
        'back_val',
        'back_dom',
    )

    def __init__(
            self,
            phi: Phi,
            kind: str,
            *,
            red_op: Op | None = None,
            red_kind: str = '',
            red_rhs: Value | None = None,
            red_dom: int = 0,
            red_mask: int = 0,
            const_bool: bool = False,
            back_val: Value | None = None,
            back_dom: int = 0,
    ) -> None:
        super().__init__()

        self.phi = phi
        self.kind = kind  # 'idx' | 'const_bool' | 'invariant' | 'reduction' | 'last_val'
        self.red_op = red_op
        self.red_kind = red_kind  # 'fadd' | 'add_wrap' | 'and' | 'or' | 'xor'
        self.red_rhs = red_rhs
        self.red_dom = red_dom
        self.red_mask = red_mask
        self.const_bool = const_bool
        self.back_val = back_val
        self.back_dom = back_dom


class StripMinedLoop:
    """Validated lowering plan for one strip-mined 2-block counted loop."""

    __slots__ = (
        'pre',
        'hdr',
        'body',
        'vri',
        'ridx',
        'width',
        'is_float',
        'body_ops',
        'phi_plans',
        'red_ops',
        'buf_lens',
        'disjoint_bufs',
        'nonzero_floats',
        'int_range_guards',
        'val_doms',
        'skip_u8_mask_ops',
        'ok_home',
        'guard_lbl',
        'outer_lbl',
    )

    def __init__(
            self,
            *,
            pre: Block,
            hdr: Block,
            body: Block,
            vri: VirtualRangeIter,
            ridx: RangeIdx,
            width: int,
            is_float: bool,
            body_ops: tuple[Op, ...],
            phi_plans: tuple[_PhiPlan, ...],
            red_ops: frozenset[Op],
            buf_lens: tuple[tuple[ArrayBuf, Value], ...],
            disjoint_bufs: tuple[tuple[ArrayBuf, ArrayBuf], ...],
            nonzero_floats: tuple[Value, ...],
            int_range_guards: tuple[tuple[Value, int], ...],
            val_doms: dict[Value, int],
            skip_u8_mask_ops: frozenset[Op],
    ) -> None:
        super().__init__()

        self.pre = pre
        self.hdr = hdr
        self.body = body
        self.vri = vri
        self.ridx = ridx
        self.width = width
        self.is_float = is_float
        self.body_ops = body_ops
        self.phi_plans = phi_plans
        self.red_ops = red_ops
        self.buf_lens = buf_lens
        self.disjoint_bufs = disjoint_bufs
        self.nonzero_floats = nonzero_floats
        self.int_range_guards = int_range_guards
        self.val_doms = val_doms
        self.skip_u8_mask_ops = skip_u8_mask_ops
        self.ok_home: Temp | None = None
        self.guard_lbl: str = ''
        self.outer_lbl: str = ''


class StripMiningPlan:
    """Per-function collection of strip-mined loops keyed by preheader and backedge transitions."""

    __slots__ = ('loops', 'hdrs', 'by_pre', 'by_backedge')

    def __init__(self, loops: list[StripMinedLoop]) -> None:
        super().__init__()

        self.loops = tuple(loops)
        self.hdrs: frozenset[Block] = frozenset(sm.hdr for sm in loops)
        self.by_pre: dict[tuple[Block, Block], StripMinedLoop] = {(sm.pre, sm.hdr): sm for sm in loops}
        self.by_backedge: dict[tuple[Block, Block], StripMinedLoop] = {(sm.body, sm.hdr): sm for sm in loops}

    def alloc_homes(self, mir: MirEmitter) -> None:
        for sm in self.loops:
            sm.ok_home = mir.b.alloc8(4)
            sm.guard_lbl = mir.cont()
            sm.outer_lbl = mir.cont()


EMPTY_STRIP_MINING_PLAN = StripMiningPlan([])


##
# Loop analysis


def _const_int_dom(c: int) -> int:
    dom = _DOM_MOD8 | _DOM_MOD32
    if 0 <= c <= 255:
        dom |= _DOM_U8
    if 0 <= c <= 0xFFFFFFFF:
        dom |= _DOM_U32
    if -(1 << 31) <= c <= (1 << 31) - 1:
        dom |= _DOM_S32
    return dom


def _for_iter_vri(term: ForIter) -> VirtualRangeIter | None:
    if term.state.callee is not None:
        return None
    if isinstance(term.viter, VirtualRangeIter):
        return term.viter
    if term.viter is None and len(term.state.stack) >= 2:
        v = term.state.stack[-2].value
        if isinstance(v, VirtualRangeIter):
            return v
    return None


def _try_match_reduction(
        phi: Phi,
        back_v: Value,
        body_ops: list[Op],
        width: int,
        is_float: bool,
) -> tuple[Op, str, Value, int] | None:
    if not isinstance(back_v, Op) or back_v not in body_ops:
        return None
    # `phi` may be used ONLY by `back_v` inside `body_ops`, and `back_v` may have zero in-body users.
    for op in body_ops:
        if op is not back_v and any(a is phi for a in op.args):
            return None
        if any(a is back_v for a in op.args):
            return None

    if is_float:
        if (
            phi.rep is Rep.FLOAT and
            isinstance(back_v, FloatBinary) and
            back_v.op == 'add'
        ):
            a0, a1 = back_v.args[0], back_v.args[1]
            if a0 is phi and a1 is not phi:
                return back_v, 'fadd', a1, 0
            if a1 is phi and a0 is not phi:
                return back_v, 'fadd', a0, 0
        return None

    if phi.rep is not Rep.INT:
        return None

    if isinstance(back_v, IntBinary):
        if back_v.op in ('and', 'or', 'xor'):
            a0, a1 = back_v.args[0], back_v.args[1]
            if a0 is phi and a1 is not phi:
                return back_v, back_v.op, a1, 0
            if a1 is phi and a0 is not phi:
                return back_v, back_v.op, a0, 0
        if width == 4 and back_v.u32_wrap and back_v.op == 'add':
            a0, a1 = back_v.args[0], back_v.args[1]
            if a0 is phi and a1 is not phi:
                return back_v, 'add_wrap', a1, 0xFFFFFFFF
            if a1 is phi and a0 is not phi:
                return back_v, 'add_wrap', a0, 0xFFFFFFFF
        return None

    if (
        isinstance(back_v, IntWideChain) and
        back_v.mode == 'wrap_u64' and
        not back_v.can_leave and
        len(back_v.steps) == 2 and
        len(back_v.args) == 2
    ):
        s0, s1 = back_v.steps
        want_mask = 0xFF if width == 1 else 0xFFFFFFFF
        if (
            s0 == ('add', 1, False, None) and
            s1 == ('and', -1, False, want_mask)
        ):
            a0, a1 = back_v.args[0], back_v.args[1]
            if a0 is phi and a1 is not phi:
                return back_v, 'add_wrap', a1, want_mask
            if a1 is phi and a0 is not phi:
                return back_v, 'add_wrap', a0, want_mask

    return None


def _analyze_loop(  # noqa: C901, PLR0911, PLR0912, PLR0915
        pre: Block,
        hdr: Block,
        body: Block,
        vri: VirtualRangeIter,
        body_set: set[Block],
        def_block: dict[Value, Block],
        order: list[Block],
) -> StripMinedLoop | None:
    if len(body.ops) < 3:
        return None
    ridx = body.ops[0]
    be = body.ops[-1]
    if not isinstance(ridx, RangeIdx) or not isinstance(be, BackEdge) or not be.deopt_on_pending:
        return None

    body_ops = body.ops[1:-1]
    if not body_ops:
        return None

    # Ensure no value defined in `body` escapes directly outside `body` except through `hdr.phis`.
    body_vals: set[Value] = {ridx, *body_ops}
    for blk in order:
        if blk is body:
            continue
        if blk is not hdr:
            for phi in blk.phis:
                if any(v in body_vals for v in phi.incoming):
                    return None
        for op in blk.ops:
            if any(a in body_vals for a in op.args):
                return None
        if blk.term is not None and not (blk is hdr and isinstance(blk.term, ForIter)):
            if any(a in body_vals for a in blk.term.operands()):
                return None

    # Determine uniform element width & float/int kind from memory accesses.
    width = 0
    is_float: bool | None = None
    buf_lens: list[tuple[ArrayBuf, Value]] = []
    seen_buf_lens: set[tuple[ArrayBuf, Value]] = set()
    write_bufs: list[ArrayBuf] = []
    seen_write_bufs: set[ArrayBuf] = set()

    def record_buf(abuf: Value, alen: Value, *, is_write: bool) -> ArrayBuf | None:
        if not isinstance(abuf, ArrayBuf) or abuf.lock_slot < 0:
            return None
        if def_block.get(abuf) in body_set or def_block.get(alen) in body_set:
            return None
        if not isinstance(alen, ArrayLen) or alen.args[1] is not abuf:
            return None
        pair = (abuf, alen)
        if pair not in seen_buf_lens:
            seen_buf_lens.add(pair)
            buf_lens.append(pair)
        if is_write and abuf not in seen_write_bufs:
            seen_write_bufs.add(abuf)
            write_bufs.append(abuf)
        return abuf

    for op in body_ops:
        if isinstance(op, ArrayDoubleItem):
            if not ARR.valid or len(op.args) != 4 or op.args[1] is not ridx:
                return None
            ab = record_buf(op.args[2], op.args[3], is_write=False)
            if ab is None or ab.typecode != 'd':
                return None
            cw, cf = 8, True
        elif isinstance(op, StoreArrayDouble):
            if not ARR.valid or len(op.args) != 5 or op.args[1] is not ridx:
                return None
            ab = record_buf(op.args[3], op.args[4], is_write=True)
            if ab is None or ab.typecode != 'd':
                return None
            cw, cf = 8, True
        elif isinstance(op, ArrayIntItem):
            if not ARR.valid or ARR.sizeof_c_int != 4 or len(op.args) != 4 or op.args[1] is not ridx:
                return None
            if op.fmt not in ('i', 'I', 'B'):
                return None
            ab = record_buf(op.args[2], op.args[3], is_write=False)
            if ab is None or ab.typecode != 'i' or ab.fmt != op.fmt:
                return None
            cw, cf = (1 if op.fmt == 'B' else 4), False
        elif isinstance(op, StoreArrayInt):
            if not ARR.valid or ARR.sizeof_c_int != 4 or len(op.args) != 5 or op.args[1] is not ridx:
                return None
            if op.fmt not in ('i', 'I', 'B'):
                return None
            ab = record_buf(op.args[3], op.args[4], is_write=True)
            if ab is None or ab.typecode != 'i' or ab.fmt != op.fmt:
                return None
            cw, cf = (1 if op.fmt == 'B' else 4), False
        elif isinstance(op, ByteArrayItem):
            if not BA.valid or len(op.args) != 4 or op.landing is not None or op.args[1] is not ridx:
                return None
            ab = record_buf(op.args[2], op.args[3], is_write=False)
            if ab is None or ab.typecode != 'ba':
                return None
            cw, cf = 1, False
        elif isinstance(op, StoreByteArrayItem):
            if not BA.valid or len(op.args) != 5 or op.args[1] is not ridx:
                return None
            ab = record_buf(op.args[3], op.args[4], is_write=True)
            if ab is None or ab.typecode != 'ba':
                return None
            cw, cf = 1, False
        else:
            continue

        if width == 0:
            width = cw
            is_float = cf
        elif width != cw or is_float != cf:
            return None

    if width == 0 or is_float is None or not buf_lens:
        return None

    # Classify `hdr.phis`.
    back_idx = hdr.preds.index(body)
    hdr_phi_set = set(hdr.phis)
    phi_plans: list[_PhiPlan] = []
    red_ops_map: dict[Op, _PhiPlan] = {}
    used_back_vals: set[Value] = set()

    for phi in hdr.phis:
        back_v = phi.incoming[back_idx]
        if back_v is ridx:
            if phi.rep is not Rep.INT or any(any(a is phi for a in op.args) for op in body_ops):
                return None
            phi_plans.append(_PhiPlan(phi, 'idx'))
            continue

        if isinstance(back_v, ConstBool):
            if phi.rep is not Rep.BOOL or any(any(a is phi for a in op.args) for op in body_ops):
                return None
            phi_plans.append(_PhiPlan(phi, 'const_bool', const_bool=back_v.value))
            continue

        if back_v is phi:
            if any(any(a is phi for a in op.args) for op in body_ops):
                return None
            phi_plans.append(_PhiPlan(phi, 'invariant'))
            continue

        rm = _try_match_reduction(phi, back_v, body_ops, width, is_float)
        if rm is not None:
            rop, rkind, rrhs, rmask = rm
            if rop in red_ops_map or rop in used_back_vals:
                return None
            pp = _PhiPlan(phi, 'reduction', red_op=rop, red_kind=rkind, red_rhs=rrhs, red_mask=rmask)
            phi_plans.append(pp)
            red_ops_map[rop] = pp
            used_back_vals.add(rop)
            continue

        # Dead-inside-body local variable written in `body` (e.g. `x = a[i]`): re-evaluate at `chunk_end - 1`
        # in `sm_after` as long as `phi` is not read by any op in `body` and `back_v` is an inner computed value.
        if (
            isinstance(back_v, Op) and
            back_v in body_ops and
            back_v not in red_ops_map and
            not any(any(a is phi for a in op.args) for op in body_ops) and
            ((is_float and phi.rep is Rep.FLOAT) or (not is_float and phi.rep is Rep.INT))
        ):
            phi_plans.append(_PhiPlan(phi, 'last_val', back_val=back_v))
            used_back_vals.add(back_v)
            continue

        return None

    # Make sure no `red_op` is ALSO a `last_val` phi target.
    for pp in phi_plans:
        if pp.kind == 'last_val' and pp.back_val in red_ops_map:
            return None

    # Validate every op in `body_ops` in topological order and infer exact integer domains.
    def is_invariant(v: Value) -> bool:
        if v is ridx or v in body_vals or v in hdr_phi_set:
            return False
        db = def_block.get(v)
        return db is None or db not in body_set

    val_doms: dict[Value, int] = {}
    nonzero_floats: list[Value] = []
    seen_nz_floats: set[Value] = set()
    int_range_guards: dict[Value, int] = {}
    op_read_bufs: dict[Value, set[ArrayBuf]] = {}

    def require_int_dom(v: Value, want: int) -> int | None:
        if v in val_doms:
            return val_doms[v] if (val_doms[v] & want) else None
        if not is_invariant(v) or v.rep is not Rep.INT:
            return None
        if isinstance(v, ConstInt):
            cd = _const_int_dom(v.value)
            return cd if (cd & want) else None
        if want & (_DOM_MOD32 | _DOM_MOD8):
            return _DOM_MOD32 | _DOM_MOD8
        # Non-const invariant integer: guard its range once in `sm_guard`.
        for bit in (_DOM_U8, _DOM_S32, _DOM_U32):
            if want & bit:
                prev = int_range_guards.get(v, 0)
                if prev == 0 or prev == bit:
                    int_range_guards[v] = bit
                    return bit | _DOM_MOD32 | _DOM_MOD8
        return None

    def inv_or_inner_float(v: Value) -> bool:
        if v in val_doms:
            return True
        return is_invariant(v) and v.rep is Rep.FLOAT

    def inv_or_inner_int_any(v: Value) -> bool:
        if v in val_doms:
            return True
        return is_invariant(v) and v.rep is Rep.INT

    def combine_read_bufs(*vs: Value) -> set[ArrayBuf]:
        res: set[ArrayBuf] = set()
        for v in vs:
            if (rb := op_read_bufs.get(v)) is not None:
                res.update(rb)
        return res

    for op in body_ops:
        if op in red_ops_map:
            pp = red_ops_map[op]
            rrhs = check.not_none(pp.red_rhs)
            if is_float:
                if not inv_or_inner_float(rrhs):
                    return None
                continue
            if pp.red_kind == 'add_wrap':
                if not inv_or_inner_int_any(rrhs):
                    return None
                pp.red_dom = _DOM_U8 if width == 1 else _DOM_U32
                continue
            # Bitwise reduction (`and` / `or` / `xor`).
            want = _DOM_U8 if width == 1 else (_DOM_U32 | _DOM_S32)
            rdom = require_int_dom(rrhs, want)
            if rdom is None:
                return None
            pp.red_dom = rdom
            continue

        if is_float:
            if isinstance(op, ArrayDoubleItem):
                val_doms[op] = 1
                op_read_bufs[op] = {ta.cast(ArrayBuf, op.args[2])}
            elif isinstance(op, StoreArrayDouble):
                if not inv_or_inner_float(op.args[2]):
                    return None
            elif isinstance(op, FloatBinary):
                if op.op not in ('add', 'sub', 'mul', 'div'):
                    return None
                if not (inv_or_inner_float(op.args[0]) and inv_or_inner_float(op.args[1])):
                    return None
                if op.op == 'div':
                    rhs = op.args[1]
                    if isinstance(rhs, ConstFloat):
                        if rhs.obj == 0.0:
                            return None
                    elif is_invariant(rhs):
                        if rhs not in seen_nz_floats:
                            seen_nz_floats.add(rhs)
                            nonzero_floats.append(rhs)
                    else:
                        return None
                val_doms[op] = 1
                op_read_bufs[op] = combine_read_bufs(op.args[0], op.args[1])
            elif isinstance(op, FloatNeg):
                if not inv_or_inner_float(op.args[0]):
                    return None
                val_doms[op] = 1
                op_read_bufs[op] = combine_read_bufs(op.args[0])
            else:
                return None
            continue

        # Integer ops (width 1 or width 4).
        if isinstance(op, ArrayIntItem):
            if op.fmt == 'B':
                val_doms[op] = _DOM_U8 | _DOM_U32 | _DOM_S32 | _DOM_MOD8 | _DOM_MOD32
            elif op.fmt == 'I':
                val_doms[op] = _DOM_U32 | _DOM_MOD8 | _DOM_MOD32
            else:  # 'i'
                val_doms[op] = _DOM_S32 | _DOM_MOD8 | _DOM_MOD32
            op_read_bufs[op] = {ta.cast(ArrayBuf, op.args[2])}

        elif isinstance(op, ByteArrayItem):
            val_doms[op] = _DOM_U8 | _DOM_U32 | _DOM_S32 | _DOM_MOD8 | _DOM_MOD32
            op_read_bufs[op] = {ta.cast(ArrayBuf, op.args[2])}

        elif isinstance(op, StoreArrayInt):
            want = _DOM_U8 if op.fmt == 'B' else (_DOM_U32 if op.fmt == 'I' else _DOM_S32)
            if require_int_dom(op.args[2], want) is None:
                return None

        elif isinstance(op, StoreByteArrayItem):
            if require_int_dom(op.args[2], _DOM_U8) is None:
                return None

        elif isinstance(op, ConstInt):
            val_doms[op] = _const_int_dom(op.value)
            op_read_bufs[op] = set()

        elif isinstance(op, IntWideChain):
            if op.mode != 'wrap_u64' or op.can_leave or not op.steps:
                return None
            last_op, last_idx, _lrev, last_c = op.steps[-1]
            max_mask = 0xFF if width == 1 else 0xFFFFFFFF
            if last_op != 'and' or last_idx >= 0 or last_c is None or not (0 <= last_c <= max_mask):
                return None
            allowed = _WRAP_W1_OPS if width == 1 else _WRAP_W4_OPS
            if not inv_or_inner_int_any(op.args[0]):
                return None
            for s_op, s_idx, _srev, s_c in op.steps[:-1]:
                if s_op not in allowed:
                    return None
                if s_op == 'lshift':
                    if s_idx >= 0 or s_c is None or not (0 <= s_c < 32):
                        return None
                if s_idx >= 0 and not inv_or_inner_int_any(op.args[s_idx]):
                    return None
            rdom = _DOM_MOD8 | _DOM_MOD32
            if last_c <= 255:
                rdom |= _DOM_U8 | _DOM_U32 | _DOM_S32
            elif last_c <= 0x7FFFFFFF:
                rdom |= _DOM_U32 | _DOM_S32
            else:
                rdom |= _DOM_U32
            val_doms[op] = rdom
            op_read_bufs[op] = combine_read_bufs(*op.args)

        elif isinstance(op, IntBinary):
            a0, a1 = op.args[0], op.args[1]
            if width == 4 and op.u32_wrap:
                if op.op not in _WRAP_W4_OPS:
                    return None
                if op.op == 'lshift' and not (isinstance(a1, ConstInt) and 0 <= a1.value < 32):
                    return None
                if not (inv_or_inner_int_any(a0) and inv_or_inner_int_any(a1)):
                    return None
                val_doms[op] = _DOM_U32 | _DOM_MOD8 | _DOM_MOD32
                op_read_bufs[op] = combine_read_bufs(a0, a1)

            elif op.op in ('and', 'or', 'xor'):
                max_m = 0xFF if width == 1 else 0xFFFFFFFF
                # Special case: `x & const_mask` narrows domain cleanly even if `x` is signed/wide.
                if op.op == 'and' and isinstance(a1, ConstInt) and 0 <= a1.value <= max_m:
                    if not inv_or_inner_int_any(a0):
                        return None
                    m = a1.value
                    rdom = _DOM_MOD8 | _DOM_MOD32
                    if m <= 255:
                        rdom |= _DOM_U8 | _DOM_U32 | _DOM_S32
                    elif m <= 0x7FFFFFFF:
                        rdom |= _DOM_U32 | _DOM_S32
                    else:
                        rdom |= _DOM_U32
                    val_doms[op] = rdom
                    op_read_bufs[op] = combine_read_bufs(a0)
                elif op.op == 'and' and isinstance(a0, ConstInt) and 0 <= a0.value <= max_m:
                    if not inv_or_inner_int_any(a1):
                        return None
                    m = a0.value
                    rdom = _DOM_MOD8 | _DOM_MOD32
                    if m <= 255:
                        rdom |= _DOM_U8 | _DOM_U32 | _DOM_S32
                    elif m <= 0x7FFFFFFF:
                        rdom |= _DOM_U32 | _DOM_S32
                    else:
                        rdom |= _DOM_U32
                    val_doms[op] = rdom
                    op_read_bufs[op] = combine_read_bufs(a1)
                else:
                    want = _DOM_U8 if width == 1 else (_DOM_U32 | _DOM_S32)
                    d0 = require_int_dom(a0, want)
                    if d0 is None:
                        return None
                    want1 = d0 & want
                    d1 = require_int_dom(a1, want1)
                    if d1 is None:
                        return None
                    shared = d0 & d1 & (_DOM_U8 | _DOM_U32 | _DOM_S32)
                    if not shared:
                        return None
                    if shared & _DOM_U8:
                        shared |= _DOM_U32 | _DOM_S32
                    val_doms[op] = shared | _DOM_MOD8 | _DOM_MOD32
                    op_read_bufs[op] = combine_read_bufs(a0, a1)

            elif op.op in ('min', 'max'):
                want = _DOM_U8 if width == 1 else (_DOM_S32 | _DOM_U32)
                d0 = require_int_dom(a0, want)
                if d0 is None:
                    return None
                want1 = d0 & want
                d1 = require_int_dom(a1, want1)
                if d1 is None:
                    return None
                shared = d0 & d1 & (_DOM_U8 | _DOM_U32 | _DOM_S32)
                if not shared:
                    return None
                if shared & _DOM_U8:
                    shared |= _DOM_U32 | _DOM_S32
                val_doms[op] = shared | _DOM_MOD8 | _DOM_MOD32
                op_read_bufs[op] = combine_read_bufs(a0, a1)

            elif (
                width == 4 and
                op.op == 'rshift' and
                not op.checked and
                isinstance(a1, ConstInt) and
                0 <= a1.value < 32
            ):
                d0 = require_int_dom(a0, _DOM_U32 | _DOM_S32)
                if d0 is None:
                    return None
                if d0 & _DOM_U32:
                    rdom = _DOM_U32 | _DOM_MOD8 | _DOM_MOD32
                    if a1.value >= 1:
                        rdom |= _DOM_S32
                else:
                    rdom = _DOM_S32 | _DOM_MOD8 | _DOM_MOD32
                val_doms[op] = rdom
                op_read_bufs[op] = combine_read_bufs(a0)

            else:
                return None

        else:
            return None

    # Validate `'last_val'` phis: ensure every buffer read to recompute `back_val` in `sm_after` is not overwritten
    # (either disjoint from `write_bufs`, or guarded `rb != wb` in `sm_guard`).
    disjoint_bufs: list[tuple[ArrayBuf, ArrayBuf]] = []
    seen_disjoint: set[tuple[ArrayBuf, ArrayBuf]] = set()
    for pp in phi_plans:
        if pp.kind != 'last_val':
            continue
        bv = check.not_none(pp.back_val)
        if not is_float:
            bdom = val_doms.get(bv, 0)
            if not (bdom & (_DOM_U8 | _DOM_U32 | _DOM_S32)):
                return None
            pp.back_dom = bdom
        rbs = op_read_bufs.get(bv, set())
        for rb in rbs:
            for wb in write_bufs:
                if rb is wb:
                    return None
                pair = (rb, wb)
                if pair not in seen_disjoint:
                    seen_disjoint.add(pair)
                    disjoint_bufs.append(pair)

    # Identify width-1 `IntWideChain(..., & 0xFF)` ops whose ONLY users are byte stores (`storeb` truncates to 8 bits),
    # saving a redundant `vpand 0xFF` in the vector loop.
    skip_u8_mask: set[Op] = set()
    if not is_float and width == 1:
        last_vals = {pp.back_val for pp in phi_plans if pp.kind == 'last_val'}
        for op in body_ops:
            if (
                isinstance(op, IntWideChain) and
                op not in red_ops_map and
                op not in last_vals and
                op.steps[-1] == ('and', -1, False, 0xFF)
            ):
                only_byte_stores = True
                for other in body_ops:
                    if other is op:
                        continue
                    if any(a is op for a in other.args):
                        if not (
                            (isinstance(other, StoreByteArrayItem) and other.args[2] is op) or
                            (isinstance(other, StoreArrayInt) and other.fmt == 'B' and other.args[2] is op)
                        ):
                            only_byte_stores = False
                            break
                if only_byte_stores:
                    skip_u8_mask.add(op)

    return StripMinedLoop(
        pre=pre,
        hdr=hdr,
        body=body,
        vri=vri,
        ridx=ridx,
        width=width,
        is_float=is_float,
        body_ops=tuple(body_ops),
        phi_plans=tuple(phi_plans),
        red_ops=frozenset(red_ops_map),
        buf_lens=tuple(buf_lens),
        disjoint_bufs=tuple(disjoint_bufs),
        nonzero_floats=tuple(nonzero_floats),
        int_range_guards=tuple(int_range_guards.items()),
        val_doms=val_doms,
        skip_u8_mask_ops=frozenset(skip_u8_mask),
    )


def plan_strip_mining(
        mir: MirEmitter,
        order: list[Block],
        *,
        entry_blk: Block | None = None,
) -> StripMiningPlan:
    """Discover all eligible 2-block counted array/bytearray loops in `order`."""

    if mir.fast or mir.is_forced or mir.graph.observed:
        return EMPTY_STRIP_MINING_PLAN

    fl_bailed = mir.fl_state.bailed_at if mir.fl_state is not None else {}
    order_set = set(order)
    index = {blk: i for i, blk in enumerate(order)}

    non_jump_targets: set[Block] = set(mir.handler_entries.values())
    if entry_blk is not None:
        non_jump_targets.add(entry_blk)
    root_term = mir.graph.entry.term
    if isinstance(root_term, Dispatch):
        non_jump_targets.add(root_term.start)
        for r in root_term.resumes:
            non_jump_targets.add(r.block)
        for h in root_term.handlers:
            non_jump_targets.add(h.block)

    def_block: dict[Value, Block] = {}
    for blk in order:
        for phi in blk.phis:
            def_block[phi] = blk
        for op in blk.ops:
            def_block[op] = blk

    loops: list[StripMinedLoop] = []
    used_pres: set[Block] = set()

    for hdr in order:
        if hdr in non_jump_targets or hdr in fl_bailed or hdr.ops:
            continue
        term = hdr.term
        if not isinstance(term, ForIter):
            continue
        vri = _for_iter_vri(term)
        if vri is None or vri not in def_block:
            continue
        if not (isinstance(vri.args[2], ConstInt) and vri.args[2].value == 1):
            continue
        body = term.body
        if (
            body is hdr or
            body not in order_set or
            body in fl_bailed or
            term.exhausted is hdr or
            term.exhausted is body or
            body.phis or
            body.preds != [hdr] or
            not isinstance(body.term, Jump) or
            body.term.target is not hdr
        ):
            continue
        if len(hdr.preds) != 2 or body not in hdr.preds:
            continue
        pre = hdr.preds[0] if hdr.preds[1] is body else hdr.preds[1]
        if (
            pre is hdr or
            pre is body or
            pre not in order_set or
            pre in fl_bailed or
            pre in used_pres or
            index[pre] >= index[hdr] or
            not isinstance(pre.term, Jump) or
            pre.term.target is not hdr
        ):
            continue

        sm = _analyze_loop(pre, hdr, body, vri, {hdr, body}, def_block, order)
        if sm is not None:
            used_pres.add(pre)
            loops.append(sm)

    return StripMiningPlan(loops) if loops else EMPTY_STRIP_MINING_PLAN


##
# MIR emission


def _emit_inner_body_ops(  # noqa: C901, PLR0912
        mir: MirEmitter,
        sm: StripMinedLoop,
        idx_val: MirValue,
        inv_w: dict[Value, MirValue],
        red_in: dict[Op, MirValue] | None,
        *,
        emit_stores: bool,
        stop_after: Value | None = None,
) -> tuple[dict[Value, MirValue], dict[Op, MirValue]]:
    """
    Emit `sm.body_ops` at index `idx_val` into the current MIR block(s).
    When `emit_stores=False` (used in `sm_after` to recompute `'last_val'` phis at `chunk_end - 1`), skips all
    stores and reductions.
    """

    b = mir.b
    vals: dict[Value, MirValue] = {}
    red_out: dict[Op, MirValue] = {}

    def get_flt(v: Value) -> MirValue:
        if v in vals:
            return vals[v]
        return mir.val(v)

    def get_w(v: Value) -> MirValue:
        if v in vals:
            return vals[v]
        if isinstance(v, ConstInt):
            return ScalarConst(v.value & 0xFFFFFFFF)
        if v in inv_w:
            return inv_w[v]
        return mir.val(v)

    def get_w_signed(v: Value) -> MirValue:
        if v in vals:
            return vals[v]
        if isinstance(v, ConstInt):
            return ScalarConst(v.value)
        if v in inv_w:
            return inv_w[v]
        return mir.val(v)

    def elem_addr(abuf: Value, shift: int) -> MirValue:
        base = mir.val(abuf)
        if shift == 0:
            return b.add(base, idx_val, ty=Ty.L)
        return b.add(base, b.shl(idx_val, shift, ty=Ty.L), ty=Ty.L)

    for op in sm.body_ops:
        if op in sm.red_ops:
            if not emit_stores or red_in is None:
                continue
            pp = next(p for p in sm.phi_plans if p.red_op is op)
            acc = red_in[op]
            rrhs = check.not_none(pp.red_rhs)
            if sm.is_float:
                red_out[op] = b.add(acc, get_flt(rrhs), ty=Ty.D)
            elif pp.red_kind == 'add_wrap':
                sum_w = b.add(acc, get_w(rrhs), ty=Ty.W)
                if sm.width == 1:
                    d = b.tmp()
                    b.emit(Conv(d, Ty.W, 'extub', sum_w))
                    red_out[op] = d
                else:
                    red_out[op] = sum_w
            elif pp.red_kind == 'and':
                red_out[op] = b.and_(acc, get_w(rrhs), ty=Ty.W)
            elif pp.red_kind == 'or':
                red_out[op] = b.or_(acc, get_w(rrhs), ty=Ty.W)
            else:  # 'xor'
                red_out[op] = b.xor(acc, get_w(rrhs), ty=Ty.W)
            continue

        if sm.is_float:
            if isinstance(op, ArrayDoubleItem):
                vals[op] = b.load(elem_addr(op.args[2], 3), ty=Ty.D)
            elif isinstance(op, StoreArrayDouble):
                if emit_stores:
                    b.store(get_flt(op.args[2]), elem_addr(op.args[3], 3), ty=Ty.D)
            elif isinstance(op, FloatBinary):
                lhs, rhs = get_flt(op.args[0]), get_flt(op.args[1])
                if op.op == 'add':
                    vals[op] = b.add(lhs, rhs, ty=Ty.D)
                elif op.op == 'sub':
                    vals[op] = b.sub(lhs, rhs, ty=Ty.D)
                elif op.op == 'mul':
                    vals[op] = b.mul(lhs, rhs, ty=Ty.D)
                else:  # 'div'
                    vals[op] = b.div(lhs, rhs, ty=Ty.D)
            elif isinstance(op, FloatNeg):
                d = b.tmp()
                b.emit(Conv(d, Ty.D, 'neg', get_flt(op.args[0])))
                vals[op] = d
            if op is stop_after:
                break
            continue

        # Integer ops (width 1 or width 4).
        if isinstance(op, ArrayIntItem):
            if op.fmt == 'B':
                vals[op] = b.load(elem_addr(op.args[2], 0), ty=Ty.W, op='loadub')
            elif op.fmt == 'I':
                vals[op] = b.load(elem_addr(op.args[2], 2), ty=Ty.W, op='loaduw')
            else:  # 'i'
                vals[op] = b.load(elem_addr(op.args[2], 2), ty=Ty.W, op='loadsw')

        elif isinstance(op, ByteArrayItem):
            vals[op] = b.load(elem_addr(op.args[2], 0), ty=Ty.W, op='loadub')

        elif isinstance(op, StoreArrayInt):
            if emit_stores:
                if op.fmt == 'B':
                    b.store(get_w(op.args[2]), elem_addr(op.args[3], 0), ty=Ty.W, op='storeb')
                else:
                    b.store(get_w(op.args[2]), elem_addr(op.args[3], 2), ty=Ty.W)

        elif isinstance(op, StoreByteArrayItem):
            if emit_stores:
                b.store(get_w(op.args[2]), elem_addr(op.args[3], 0), ty=Ty.W, op='storeb')

        elif isinstance(op, ConstInt):
            vals[op] = ScalarConst(op.value & 0xFFFFFFFF)

        elif isinstance(op, IntWideChain):
            cur = get_w(op.args[0])
            for s_op, s_idx, rev, cval in op.steps[:-1]:
                rhs = get_w(op.args[s_idx]) if s_idx >= 0 else ScalarConst(check.not_none(cval) & 0xFFFFFFFF)
                if s_op == 'add':
                    cur = b.add(cur, rhs, ty=Ty.W)
                elif s_op == 'sub':
                    cur = b.sub(rhs, cur, ty=Ty.W) if rev else b.sub(cur, rhs, ty=Ty.W)
                elif s_op == 'mul':
                    cur = b.mul(cur, rhs, ty=Ty.W)
                elif s_op == 'lshift':
                    cur = b.shl(cur, rhs, ty=Ty.W)
                elif s_op == 'and':
                    cur = b.and_(cur, rhs, ty=Ty.W)
                elif s_op == 'or':
                    cur = b.or_(cur, rhs, ty=Ty.W)
                else:  # 'xor'
                    cur = b.xor(cur, rhs, ty=Ty.W)
            last_c = check.not_none(op.steps[-1][3])
            if last_c != 0xFFFFFFFF and op not in sm.skip_u8_mask_ops:
                cur = b.and_(cur, ScalarConst(last_c), ty=Ty.W)
            vals[op] = cur

        elif isinstance(op, IntBinary):
            a0, a1 = op.args[0], op.args[1]
            if op.u32_wrap:
                lhs, rhs = get_w(a0), get_w(a1)
                if op.op == 'add':
                    vals[op] = b.add(lhs, rhs, ty=Ty.W)
                elif op.op == 'sub':
                    vals[op] = b.sub(lhs, rhs, ty=Ty.W)
                elif op.op == 'mul':
                    vals[op] = b.mul(lhs, rhs, ty=Ty.W)
                elif op.op == 'lshift':
                    sh = ta.cast(ConstInt, a1).value
                    vals[op] = b.shl(lhs, ScalarConst(sh), ty=Ty.W) if sh > 0 else lhs
                elif op.op == 'and':
                    vals[op] = b.and_(lhs, rhs, ty=Ty.W)
                elif op.op == 'or':
                    vals[op] = b.or_(lhs, rhs, ty=Ty.W)
                else:  # 'xor'
                    vals[op] = b.xor(lhs, rhs, ty=Ty.W)

            elif op.op in ('and', 'or', 'xor'):
                lhs, rhs = get_w(a0), get_w(a1)
                if op.op == 'and':
                    vals[op] = b.and_(lhs, rhs, ty=Ty.W)
                elif op.op == 'or':
                    vals[op] = b.or_(lhs, rhs, ty=Ty.W)
                else:
                    vals[op] = b.xor(lhs, rhs, ty=Ty.W)

            elif op.op in ('min', 'max'):
                dom = sm.val_doms[op]
                use_unsigned = bool(dom & _DOM_U8) or (bool(dom & _DOM_U32) and not (dom & _DOM_S32))
                if use_unsigned:
                    lhs, rhs = get_w(a0), get_w(a1)
                    cmp_op = 'cultw' if op.op == 'min' else 'cugtw'
                else:
                    lhs, rhs = get_w_signed(a0), get_w_signed(a1)
                    cmp_op = 'csltw' if op.op == 'min' else 'csgtw'
                take_r, take_l, done = mir.cont(), mir.cont(), mir.cont()
                b.jnz(b.cmp(cmp_op, rhs, lhs, ty=Ty.W), take_r, take_l)
                b.block(take_r)
                b.jmp(done)
                b.block(take_l)
                b.jmp(done)
                b.block(done)
                out_mm = b.tmp()
                b.emit(MirPhi(out_mm, Ty.W, ((take_r, rhs), (take_l, lhs))))
                vals[op] = out_mm

            elif op.op == 'rshift':
                sh = ta.cast(ConstInt, a1).value
                lhs = get_w(a0)
                if sh == 0:
                    vals[op] = lhs
                elif sm.val_doms[op] & _DOM_U32:
                    vals[op] = b.shr(lhs, ScalarConst(sh), ty=Ty.W)
                else:
                    vals[op] = b.sar(lhs, ScalarConst(sh), ty=Ty.W)

        if op is stop_after:
            break

    return vals, red_out


def _widen_to_i64(mir: MirEmitter, wval: MirValue, dom: int, width: int) -> MirValue:
    b = mir.b
    if (dom & _DOM_U8) or (dom & _DOM_U32):
        return b.extuw(wval)
    d = b.tmp()
    ext_op = 'extsb' if width == 1 else 'extsw'
    b.emit(Conv(d, Ty.L, ext_op, wval))
    return d


def emit_strip_mined_loop(mir: MirEmitter, sm: StripMinedLoop) -> None:  # noqa: C901
    """Emit `sm_guard`, `sm_outer`, `sm_inner`, and `sm_after` immediately after `sm.pre` jumps to `sm.guard_lbl`."""

    b = mir.b
    vi = mir.viter
    cur_home = vi.range_cur[sm.vri]
    rem_home = vi.range_rem[sm.vri]
    ok_home = check.not_none(sm.ok_home)
    hdr_lbl = mir.label(sm.hdr)

    prev_in_loop = b.in_loop
    b.in_loop = False

    # 1. `sm_guard`: check rem >= 2, cur >= 0, end <=u eff_len for every accessed buffer, plus optional guards.
    fail_lbl = mir.cont(cold=True)
    pass_lbl = mir.cont()

    b.heading('hir StripMineGuard')
    b.block(sm.guard_lbl)
    rem0 = b.load(rem_home, ty=Ty.L)
    chk_cur = mir.cont()
    b.jnz(b.cmp('csgtl', rem0, ScalarConst(1), ty=Ty.W), chk_cur, fail_lbl)

    b.block(chk_cur)
    cur0 = b.load(cur_home, ty=Ty.L)
    chk_bufs = mir.cont()
    b.jnz(b.cmp('csgel', cur0, ScalarConst(0), ty=Ty.W), chk_bufs, fail_lbl)

    b.block(chk_bufs)
    end0 = b.add(cur0, rem0, ty=Ty.L)
    for _abuf, alen in sm.buf_lens:
        nxt = mir.cont()
        b.jnz(b.cmp('culel', end0, mir.val(alen), ty=Ty.W), nxt, fail_lbl)
        b.block(nxt)

    for rb, wb in sm.disjoint_bufs:
        nxt = mir.cont()
        b.jnz(b.cmp('cnel', mir.val(rb), mir.val(wb), ty=Ty.W), nxt, fail_lbl)
        b.block(nxt)

    for fv in sm.nonzero_floats:
        nxt = mir.cont()
        abs_bits = b.and_(b.bits(mir.val(fv)), ScalarConst(0x7FFF_FFFF_FFFF_FFFF), ty=Ty.L)
        b.jnz(b.cmp('cnel', abs_bits, ScalarConst(0), ty=Ty.W), nxt, fail_lbl)
        b.block(nxt)

    for iv, dom_bit in sm.int_range_guards:
        nxt = mir.cont()
        iv_m = mir.val(iv)
        if dom_bit == _DOM_U8:
            ok_c = b.cmp('cultl', iv_m, ScalarConst(256), ty=Ty.W)
        elif dom_bit == _DOM_U32:
            ok_c = b.cmp('cultl', iv_m, ScalarConst(0x100000000), ty=Ty.W)
        else:  # _DOM_S32
            shifted = b.add(iv_m, ScalarConst(0x80000000), ty=Ty.L)
            ok_c = b.cmp('cultl', shifted, ScalarConst(0x100000000), ty=Ty.W)
        b.jnz(ok_c, nxt, fail_lbl)
        b.block(nxt)

    b.jmp(pass_lbl)

    b.block(fail_lbl, cold=True)
    b.store(ScalarConst(0), ok_home, ty=Ty.W)
    b.jmp(hdr_lbl)

    b.block(pass_lbl)
    b.store(ScalarConst(1), ok_home, ty=Ty.W)
    b.jmp(sm.outer_lbl)

    # 2. `sm_outer`: compute `chunk = min(rem - 1, STRIP_CHUNK)` and jump to `sm_inner` (or `hdr` when `rem <= 1`).
    sm_chunk = mir.cont()
    take_strip = mir.cont()
    take_avail = mir.cont()
    sm_pre = mir.cont()
    sm_inner = mir.cont()
    sm_after = mir.cont()

    b.heading('hir StripMineOuter')
    b.block(sm.outer_lbl)
    rem = b.load(rem_home, ty=Ty.L)
    cur = b.load(cur_home, ty=Ty.L)
    b.jnz(b.cmp('csgtl', rem, ScalarConst(1), ty=Ty.W), sm_chunk, hdr_lbl)

    b.block(sm_chunk)
    avail = b.sub(rem, ScalarConst(1), ty=Ty.L)
    b.jnz(b.cmp('csgtl', avail, ScalarConst(STRIP_CHUNK), ty=Ty.W), take_strip, take_avail)

    b.block(take_strip)
    c_strip = b.copy(ScalarConst(STRIP_CHUNK), ty=Ty.L)
    b.jmp(sm_pre)

    b.block(take_avail)
    b.jmp(sm_pre)

    # `sm_pre` is the single dedicated preheader of `sm_inner`.
    b.block(sm_pre)
    chunk = b.tmp()
    b.emit(MirPhi(chunk, Ty.L, ((take_strip, c_strip), (take_avail, avail))))
    chunk_end = b.add(cur, chunk, ty=Ty.L)

    # Pre-narrow non-const `Rep.INT` invariants to `Ty.W` once in `sm_pre` for clean `vsplatw`/`vsplatb`.
    inv_w: dict[Value, MirValue] = {}
    if not sm.is_float:
        body_set_ops = set(sm.body_ops)
        hdr_phis = set(sm.hdr.phis)
        for op in sm.body_ops:
            for a in op.args:
                if (
                    a.rep is Rep.INT and
                    a is not sm.ridx and
                    a not in body_set_ops and
                    a not in hdr_phis and
                    not isinstance(a, (ConstInt, ArrayBuf, ArrayLen)) and
                    a not in inv_w
                ):
                    inv_w[a] = b.copy(mir.val(a), ty=Ty.W)

    # Load outer reduction accumulators and prepare inner initial values in `sm_pre`.
    red_plans = [pp for pp in sm.phi_plans if pp.kind == 'reduction']
    outer_accs: dict[Op, MirValue] = {}
    inner_inits: dict[Op, MirValue] = {}
    inner_tys: dict[Op, Ty] = {}
    for pp in red_plans:
        rop = check.not_none(pp.red_op)
        home = mir.homes[pp.phi]
        if sm.is_float:
            oacc = b.load(home, ty=Ty.D)
            outer_accs[rop] = oacc
            inner_inits[rop] = oacc
            inner_tys[rop] = Ty.D
        else:
            oacc = b.load(home, ty=Ty.L)
            outer_accs[rop] = oacc
            inner_tys[rop] = Ty.W
            if pp.red_kind == 'and':
                if sm.width == 1 and (pp.red_dom & _DOM_U8):
                    init_c = 0xFF
                else:
                    init_c = 0xFFFFFFFF
                inner_inits[rop] = b.copy(ScalarConst(init_c), ty=Ty.W)
            else:
                inner_inits[rop] = b.copy(ScalarConst(0), ty=Ty.W)

    b.jmp(sm_inner)

    # 3. `sm_inner`: pure counted vectorizable loop over `[cur .. chunk_end - 1]`.
    b.in_loop = True
    b.heading('hir StripMineInner')
    b.block(sm_inner)
    inner_mir_blk = check.not_none(b.cur_block)
    i_val = b.tmp()
    red_in: dict[Op, MirValue] = {}
    for pp in red_plans:
        rop = check.not_none(pp.red_op)
        red_in[rop] = b.tmp()

    _, red_out = _emit_inner_body_ops(mir, sm, i_val, inv_w, red_in, emit_stores=True)
    i_next = b.add(i_val, ScalarConst(1), ty=Ty.L)
    cont_c = b.cmp('csltl', i_next, chunk_end, ty=Ty.W)
    back_lbl = check.not_none(b.cur_block).label
    b.jnz(cont_c, sm_inner, sm_after)

    # Prepend finalized `MirPhi` instructions to `sm_inner` now that `back_lbl` is known.
    phi_insts: list[ta.Any] = [MirPhi(i_val, Ty.L, ((sm_pre, cur), (back_lbl, i_next)))]
    for pp in red_plans:
        rop = check.not_none(pp.red_op)
        phi_insts.append(MirPhi(
            ta.cast(Temp, red_in[rop]),
            inner_tys[rop],
            ((sm_pre, inner_inits[rop]), (back_lbl, red_out[rop])),
        ))
    inner_mir_blk.insts[0:0] = phi_insts

    # 4. `sm_after`: commit updated `(cur, rem)` and `hdr.phis` homes, then jump to `hdr` for 1 iter + `BackEdge`.
    b.in_loop = False
    b.heading('hir StripMineAfter')
    b.block(sm_after)
    b.store(chunk_end, cur_home, ty=Ty.L)
    b.store(b.sub(rem, chunk, ty=Ty.L), rem_home, ty=Ty.L)

    last_idx: MirValue | None = None
    last_val_plans = [pp for pp in sm.phi_plans if pp.kind == 'last_val']
    last_vals_computed: dict[Value, MirValue] = {}
    if last_val_plans:
        last_idx = b.sub(chunk_end, ScalarConst(1), ty=Ty.L)
        last_vals_computed, _ = _emit_inner_body_ops(mir, sm, last_idx, inv_w, None, emit_stores=False)

    for pp in sm.phi_plans:
        home = mir.homes[pp.phi]
        if pp.kind == 'idx':
            if last_idx is None:
                last_idx = b.sub(chunk_end, ScalarConst(1), ty=Ty.L)
            b.store(last_idx, home, ty=Ty.L)
        elif pp.kind == 'const_bool':
            b.store(ScalarConst(1 if pp.const_bool else 0), home, ty=Ty.W)
        elif pp.kind == 'invariant':
            pass
        elif pp.kind == 'reduction':
            rop = check.not_none(pp.red_op)
            if sm.is_float:
                b.store(red_out[rop], home, ty=Ty.D)
            elif pp.red_kind == 'add_wrap':
                sum_w = b.add(outer_accs[rop], red_out[rop], ty=Ty.W)
                if pp.red_mask != 0xFFFFFFFF:
                    sum_w = b.and_(sum_w, ScalarConst(pp.red_mask), ty=Ty.W)
                b.store(b.extuw(sum_w), home, ty=Ty.L)
            else:
                fold = _widen_to_i64(mir, red_out[rop], pp.red_dom, sm.width)
                if pp.red_kind == 'and':
                    folded = b.and_(outer_accs[rop], fold, ty=Ty.L)
                elif pp.red_kind == 'or':
                    folded = b.or_(outer_accs[rop], fold, ty=Ty.L)
                else:  # 'xor'
                    folded = b.xor(outer_accs[rop], fold, ty=Ty.L)
                b.store(folded, home, ty=Ty.L)
        elif pp.kind == 'last_val':
            bv = check.not_none(pp.back_val)
            if sm.is_float:
                b.store(last_vals_computed[bv], home, ty=Ty.D)
            else:
                b.store(_widen_to_i64(mir, last_vals_computed[bv], pp.back_dom, sm.width), home, ty=Ty.L)

    b.jmp(hdr_lbl)
    b.in_loop = prev_in_loop
