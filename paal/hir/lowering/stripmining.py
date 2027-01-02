"""
Loop strip-mining and preheader bounds-check hoisting for counted `range(..., 1)`, `VirtualSeqIter`, and
`VirtualZipIter` loops over arrays (`'d'`, `'f'`, `'i'`, `'I'`, `'h'`, `'H'`, `'B'`, `'q'`), `bytearray`, `bytes`,
private `RawIntList`/`RawFloatList`, and `@dataclass(soa=True)` (`dc.Soa[T]`) column & row loops.

Transforms eligible single-chain counted loops into a strip-mined chunk loop (`STRIP = 4096`):

    pre -> sm_guard --(fail)--> hdr (original unmodified scalar loop + BackEdge)
              |
            (pass)
              v
           sm_outer --(rem <= 1 / lock busy / headroom fail)--> hdr
              |
           (rem >= 2)
              v
           sm_pre  [optional FloatSqrt chunk pre-scan -> hdr on any x < 0.0]
              |
              v
           sm_inner  (pure single-block counted loop, zero bounds checks, zero BackEdge -> auto-vectorized by QBE)
              |
              v
           sm_after --> hdr --> body (runs 1 iter + real BackEdge) --(sm_ok)--> sm_outer

Because the original `hdr` + `body` + `BackEdge` are kept completely unmodified (no duplicated `FrameState` or
`BackEdge`), deoptimization, signals, `sys.monitoring`, `IndexError`/`OverflowError`/`ValueError`,
`zip(..., strict=True)`, typecode mismatches, and free-threaded contention all remain 100% identical to CPython while
`sm_inner` vectorizes to SSE2/AVX2/NEON (mixed-width, widening, narrowing, `math.sqrt`, `abs`, sums, and stencils).
"""
import array
import itertools
import typing as ta

from ...mir.nodes import Conv
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import ScalarConst
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.ops import ArrayBuf
from ..ir.ops import ArrayDoubleItem
from ..ir.ops import ArrayIntItem
from ..ir.ops import ArrayLen
from ..ir.ops import BackEdge
from ..ir.ops import ByteArrayItem
from ..ir.ops import BytesItem
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import FloatAbs
from ..ir.ops import FloatBinary
from ..ir.ops import FloatIterVal
from ..ir.ops import FloatNeg
from ..ir.ops import FloatSqrt
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntCompare
from ..ir.ops import IntListItem
from ..ir.ops import IntListStore
from ..ir.ops import IntToFloat
from ..ir.ops import IntWideChain
from ..ir.ops import Length
from ..ir.ops import Op
from ..ir.ops import RangeIdx
from ..ir.ops import StoreArrayDouble
from ..ir.ops import StoreArrayInt
from ..ir.ops import StoreByteArrayItem
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import ZipVal
from ..ir.ops import is_raw_float_list_val
from ..ir.ops import is_raw_int_list_val
from ..ir.reps import Rep
from ..ir.values import Phi
from ..ir.values import Value
from .builtins.common import ARR
from .builtins.common import BA
from .builtins.common import LL
from .builtins.common import OBJ
from .mirstate import MirEmitter


if ta.TYPE_CHECKING:
    from .context import LowerRuleCtx


##


STRIP_CHUNK: int = 4096
_MAX_STENCIL_OFF: int = 64

_S59_MIN: int = -(1 << 58)
_S59_MAX: int = (1 << 58) - 1
_I64_MIN: int = -(1 << 63)
_I64_MAX: int = (1 << 63) - 1
_I32_MIN: int = -(1 << 31)
_I32_MAX: int = (1 << 31) - 1
_U32_MAX: int = 0xFFFFFFFF
_I16_MIN: int = -32768
_I16_MAX: int = 32767
_U16_MAX: int = 65535
_U8_MAX: int = 255
_F64_EXACT_INT_MAX: int = 1 << 53

_FMT_RANGES: ta.Mapping[str, tuple[int, int]] = frozendict({
    'B': (0, _U8_MAX),
    'ba': (0, _U8_MAX),
    'bytes': (0, _U8_MAX),
    'h': (_I16_MIN, _I16_MAX),
    'H': (0, _U16_MAX),
    'i': (_I32_MIN, _I32_MAX),
    'I': (0, _U32_MAX),
    'q': (_I64_MIN, _I64_MAX),
    'raw_i': (_S59_MIN, _S59_MAX),
})

_FMT_SHIFT: ta.Mapping[str, int] = frozendict({
    'B': 0,
    'ba': 0,
    'bytes': 0,
    'h': 1,
    'H': 1,
    'i': 2,
    'I': 2,
    'f': 2,
    'q': 3,
    'd': 3,
    'raw_i': 3,
    'raw_d': 3,
})

_FMT_BYTES: ta.Mapping[str, int] = frozendict({k: 1 << v for k, v in _FMT_SHIFT.items()})

_WRAP_W4_OPS = frozenset({'add', 'sub', 'mul', 'and', 'or', 'xor', 'lshift'})
_WRAP_W1_OPS = frozenset({'add', 'sub', 'and', 'or', 'xor'})
_WIDE_STEP_OPS = frozenset({'add', 'sub', 'mul', 'and', 'or', 'xor', 'lshift', 'rshift'})


##
# Plan data structures


class _IntInfo:
    """Exact mathematical integer range `[lo, hi]` (or `None` when only exact modulo `2**mod_bits`)."""

    __slots__ = ('lo', 'hi', 'mod_bits')

    def __init__(self, lo: int | None, hi: int | None, mod_bits: int = 64) -> None:
        super().__init__()

        self.lo = lo
        self.hi = hi
        self.mod_bits = mod_bits

    @property
    def exact(self) -> bool:
        return self.lo is not None and self.hi is not None

    def fits(self, lo: int, hi: int) -> bool:
        return self.lo is not None and self.hi is not None and self.lo >= lo and self.hi <= hi

    def fits_w(self) -> bool:
        return self.fits(_I32_MIN, _I32_MAX) or self.fits(0, _U32_MAX)

    def fits_l(self) -> bool:
        return self.fits(_I64_MIN, _I64_MAX)

    def fits_s59(self) -> bool:
        return self.fits(_S59_MIN, _S59_MAX)

    def is_nonneg(self) -> bool:
        return self.lo is not None and self.lo >= 0

    def needs_unsigned_w(self) -> bool:
        return self.lo is not None and self.lo >= 0 and self.hi is not None and self.hi > _I32_MAX


class _BufAccess:
    """A single memory buffer accessed or length-guarded by the strip-mined loop."""

    __slots__ = (
        'key',
        'kind',
        'val',
        'alen',
        'arr_val',
        'min_off',
        'max_off',
        'is_write',
    )

    def __init__(
            self,
            *,
            key: ta.Any,
            kind: str,
            val: Value,
            alen: Value | None = None,
            arr_val: Value | None = None,
            min_off: int = 0,
            max_off: int = 0,
            is_write: bool = False,
    ) -> None:
        super().__init__()

        self.key = key
        self.kind = kind  # 'abuf' | 'bytes' | 'raw_list' | 'iter_arr'
        self.val = val
        self.alen = alen
        self.arr_val = arr_val
        self.min_off = min_off
        self.max_off = max_off
        self.is_write = is_write


class _PhiPlan:
    __slots__ = (
        'phi',
        'kind',
        'red_op',
        'red_kind',
        'red_rhs',
        'red_info',
        'red_mask',
        'red_ty',
        'red_headroom',
        'const_bool',
        'back_val',
        'back_info',
        'is_float',
    )

    def __init__(
            self,
            phi: Phi,
            kind: str,
            *,
            red_op: Op | None = None,
            red_kind: str = '',
            red_rhs: Value | None = None,
            red_info: _IntInfo | None = None,
            red_mask: int = 0,
            red_ty: Ty = Ty.W,
            red_headroom: int = 0,
            const_bool: bool = False,
            back_val: Value | None = None,
            back_info: _IntInfo | None = None,
            is_float: bool = False,
    ) -> None:
        super().__init__()

        self.phi = phi
        self.kind = kind  # 'idx' | 'const_bool' | 'invariant' | 'reduction' | 'last_val'
        self.red_op = red_op
        self.red_kind = red_kind  # 'fadd' | 'add_wrap' | 'add_widen' | 'sub_widen' | 'and' | 'or' | 'xor'
        self.red_rhs = red_rhs
        self.red_info = red_info
        self.red_mask = red_mask
        self.red_ty = red_ty
        self.red_headroom = red_headroom
        self.const_bool = const_bool
        self.back_val = back_val
        self.back_info = back_info
        self.is_float = is_float


class _LoopVariant:
    """Validated MIR-emission plan for one concrete runtime typecode assignment."""

    __slots__ = (
        'tc_reqs',
        'iter_op_fmts',
        'int_ir_ty',
        'phi_plans',
        'red_ops',
        'disjoint_bufs',
        'nonzero_floats',
        'int_range_guards',
        'int_infos',
        'float_vals',
        'skip_mask_ops',
        'sqrt_prescan_ops',
        'sqrt_prescan_needed',
        'wide_step_unsigned',
        'inv_int_args',
    )

    def __init__(
            self,
            *,
            tc_reqs: tuple[tuple[Value, str], ...],
            iter_op_fmts: dict[Op, tuple[ta.Any, str]],
            int_ir_ty: Ty,
            phi_plans: tuple[_PhiPlan, ...],
            red_ops: frozenset[Op],
            disjoint_bufs: tuple[tuple[ta.Any, ta.Any], ...],
            nonzero_floats: tuple[Value, ...],
            int_range_guards: tuple[tuple[Value, int, int], ...],
            int_infos: dict[Value, _IntInfo],
            float_vals: frozenset[Value],
            skip_mask_ops: frozenset[Op],
            sqrt_prescan_ops: tuple[FloatSqrt, ...],
            sqrt_prescan_needed: frozenset[Op],
            wide_step_unsigned: dict[tuple[Op, int], bool],
            inv_int_args: tuple[Value, ...],
    ) -> None:
        super().__init__()

        self.tc_reqs = tc_reqs
        self.iter_op_fmts = iter_op_fmts
        self.int_ir_ty = int_ir_ty
        self.phi_plans = phi_plans
        self.red_ops = red_ops
        self.disjoint_bufs = disjoint_bufs
        self.nonzero_floats = nonzero_floats
        self.int_range_guards = int_range_guards
        self.int_infos = int_infos
        self.float_vals = float_vals
        self.skip_mask_ops = skip_mask_ops
        self.sqrt_prescan_ops = sqrt_prescan_ops
        self.sqrt_prescan_needed = sqrt_prescan_needed
        self.wide_step_unsigned = wide_step_unsigned
        self.inv_int_args = inv_int_args


class StripMinedLoop:
    """Validated lowering plan for one strip-mined counted loop (single or guard-chain body)."""

    __slots__ = (
        'pre',
        'hdr',
        'tail',
        'driver_kind',
        'viter',
        'ridx',
        'body_ops',
        'skip_ops',
        'op_mem_info',
        'bufs',
        'temp_lock_arrs',
        'locked_arrs',
        'iter_len_bufs',
        'variants',
        'ok_home',
        'did_lock_homes',
        'guard_lbl',
        'outer_lbl',
    )

    def __init__(
            self,
            *,
            pre: Block,
            hdr: Block,
            tail: Block,
            driver_kind: str,
            viter: VirtualRangeIter | VirtualSeqIter | VirtualZipIter,
            ridx: RangeIdx | None,
            body_ops: tuple[Op, ...],
            skip_ops: frozenset[Op],
            op_mem_info: dict[Op, tuple[ta.Any, int, str]],
            bufs: dict[ta.Any, _BufAccess],
            temp_lock_arrs: tuple[Value, ...],
            locked_arrs: tuple[Value, ...],
            iter_len_bufs: tuple[_BufAccess, ...],
            variants: tuple[_LoopVariant, ...],
    ) -> None:
        super().__init__()

        self.pre = pre
        self.hdr = hdr
        self.tail = tail
        self.driver_kind = driver_kind  # 'range' | 'seq' | 'zip'
        self.viter = viter
        self.ridx = ridx
        self.body_ops = body_ops
        self.skip_ops = skip_ops
        self.op_mem_info = op_mem_info  # op -> (buf_key, elem_offset, static_fmt_or_empty)
        self.bufs = bufs
        self.temp_lock_arrs = temp_lock_arrs
        self.locked_arrs = locked_arrs
        self.iter_len_bufs = iter_len_bufs
        self.variants = variants
        self.ok_home: Temp | None = None
        self.did_lock_homes: tuple[Temp, ...] = ()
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
        self.by_backedge: dict[tuple[Block, Block], StripMinedLoop] = {(sm.tail, sm.hdr): sm for sm in loops}

    def alloc_homes(self, mir: MirEmitter) -> None:
        for sm in self.loops:
            sm.ok_home = mir.b.alloc8(4)
            if sm.temp_lock_arrs:
                sm.did_lock_homes = tuple(mir.b.alloc8(4) for _ in sm.temp_lock_arrs)
            sm.guard_lbl = mir.cont()
            sm.outer_lbl = mir.cont()


EMPTY_STRIP_MINING_PLAN = StripMiningPlan([])


##
# Interval helpers


def _const_info(c: int) -> _IntInfo:
    return _IntInfo(c, c, 64)


def _fmt_info(fmt: str) -> _IntInfo:
    lo, hi = _FMT_RANGES[fmt]
    return _IntInfo(lo, hi, 64)


def _info_fits_ir(info: _IntInfo, ir_ty: Ty) -> bool:
    return info.fits_w() if ir_ty is Ty.W else info.fits_l()


def _bitop_info(op_name: str, a: _IntInfo, b: _IntInfo) -> _IntInfo | None:
    if not (a.exact and b.exact):
        return None
    lo0, hi0 = check.not_none(a.lo), check.not_none(a.hi)
    lo1, hi1 = check.not_none(b.lo), check.not_none(b.hi)
    if lo0 >= 0 and lo1 >= 0:
        if op_name == 'and':
            return _IntInfo(0, min(hi0, hi1), 64)
        mx = max(hi0, hi1)
        ub = (1 << mx.bit_length()) - 1 if mx > 0 else 0
        return _IntInfo(0, ub, 64)
    for slo, shi in (
        (_I16_MIN, _I16_MAX),
        (_I32_MIN, _I32_MAX),
        (_S59_MIN, _S59_MAX),
        (_I64_MIN, _I64_MAX),
    ):
        if a.fits(slo, shi) and b.fits(slo, shi):
            return _IntInfo(slo, shi, 64)
    return None


def _mul_bounds(lo0: int, hi0: int, lo1: int, hi1: int) -> tuple[int, int]:
    ps = (lo0 * lo1, lo0 * hi1, hi0 * lo1, hi0 * hi1)
    return min(ps), max(ps)


def _abs_bounds(lo: int, hi: int) -> tuple[int, int]:
    if lo <= 0 <= hi:
        return 0, max(-lo, hi)
    a0, a1 = abs(lo), abs(hi)
    return (a0, a1) if a0 <= a1 else (a1, a0)


def _for_iter_viter(term: ForIter) -> VirtualRangeIter | VirtualSeqIter | VirtualZipIter | None:
    if term.state.callee is not None:
        return None
    v = term.viter
    if v is None and len(term.state.stack) >= 2:
        v = term.state.stack[-2].value
    if isinstance(v, (VirtualRangeIter, VirtualSeqIter, VirtualZipIter)):
        return v
    return None


def _stencil_offset(idx_v: Value, ridx: RangeIdx | None) -> tuple[int, Op | None] | None:
    if ridx is None:
        return None
    if idx_v is ridx:
        return 0, None
    if isinstance(idx_v, IntBinary) and idx_v.op in ('add', 'sub') and not idx_v.u32_wrap:
        a0, a1 = idx_v.args[0], idx_v.args[1]
        if a0 is ridx and isinstance(a1, ConstInt):
            c = a1.value if idx_v.op == 'add' else -a1.value
            if -_MAX_STENCIL_OFF <= c <= _MAX_STENCIL_OFF:
                return c, idx_v
        if idx_v.op == 'add' and a1 is ridx and isinstance(a0, ConstInt):
            c = a0.value
            if -_MAX_STENCIL_OFF <= c <= _MAX_STENCIL_OFF:
                return c, idx_v
    return None


def _try_match_reduction(
        phi: Phi,
        back_v: Value,
        body_ops: list[Op],
        int_ir_ty: Ty,
) -> tuple[Op, str, Value, int] | None:
    if not isinstance(back_v, Op) or back_v not in body_ops:
        return None
    # `phi` may be used ONLY by `back_v` inside `body_ops`, and `back_v` may have zero in-body users.
    for op in body_ops:
        if op is not back_v and any(a is phi for a in op.args):
            return None
        if any(a is back_v for a in op.args):
            return None

    if phi.rep is Rep.FLOAT:
        if isinstance(back_v, FloatBinary) and back_v.op == 'add':
            a0, a1 = back_v.args[0], back_v.args[1]
            if a0 is phi and a1 is not phi:
                return back_v, 'fadd', a1, 0
            if a1 is phi and a0 is not phi:
                return back_v, 'fadd', a0, 0
        return None

    if phi.rep is not Rep.INT:
        return None

    if isinstance(back_v, IntBinary):
        a0, a1 = back_v.args[0], back_v.args[1]
        if back_v.op in ('and', 'or', 'xor'):
            if a0 is phi and a1 is not phi:
                return back_v, back_v.op, a1, 0
            if a1 is phi and a0 is not phi:
                return back_v, back_v.op, a0, 0
        if int_ir_ty is Ty.W and back_v.u32_wrap and back_v.op == 'add':
            if a0 is phi and a1 is not phi:
                return back_v, 'add_wrap', a1, _U32_MAX
            if a1 is phi and a0 is not phi:
                return back_v, 'add_wrap', a0, _U32_MAX
        if not back_v.u32_wrap and back_v.op == 'add':
            if a0 is phi and a1 is not phi:
                return back_v, 'add_widen', a1, 0
            if a1 is phi and a0 is not phi:
                return back_v, 'add_widen', a0, 0
        if not back_v.u32_wrap and back_v.op == 'sub':
            if a0 is phi and a1 is not phi:
                return back_v, 'sub_widen', a1, 0
        return None

    if (
        isinstance(back_v, IntWideChain) and
        back_v.mode == 'wrap_u64' and
        not back_v.can_leave and
        len(back_v.steps) == 2 and
        len(back_v.args) == 2
    ):
        s0, s1 = back_v.steps
        if (
            s0 == ('add', 1, False, None) and
            s1[0] == 'and' and
            s1[1] == -1 and
            s1[3] in (0xFF, 0xFFFF, _U32_MAX) and
            int_ir_ty is Ty.W
        ):
            mask = check.not_none(s1[3])
            a0, a1 = back_v.args[0], back_v.args[1]
            if a0 is phi and a1 is not phi:
                return back_v, 'add_wrap', a1, mask
            if a1 is phi and a0 is not phi:
                return back_v, 'add_wrap', a0, mask

    return None


def _is_valid_seq_iter(vsi: VirtualSeqIter) -> bool:
    if vsi.sliced or vsi.reverse:
        return False
    arg = vsi.args[0]
    if is_raw_int_list_val(arg):
        return True
    if vsi.kind is bytes and vsi.unboxed_int:
        return True
    if vsi.kind is array.array and ARR.valid and (vsi.unboxed_int or vsi.unboxed_float):
        return True
    return False


def _is_valid_zip_iter(vzi: VirtualZipIter) -> bool:
    k = len(vzi.args)
    if not (2 <= k <= 4) or len(vzi.unboxed_reps) != k:
        return False
    for j in range(k):
        ur = vzi.unboxed_reps[j]
        if ur not in (Rep.INT, Rep.FLOAT):
            return False
        arg = vzi.args[j]
        kind = vzi.kinds[j]
        if is_raw_int_list_val(arg):
            continue
        if kind is bytes and ur is Rep.INT:
            continue
        if kind is array.array and ARR.valid:
            continue
        return False
    return True


def _collect_guard_chain(
        hdr: Block,
        first_body: Block,
        order_set: set[Block],
        fl_bailed: ta.Mapping[Block, Op],
) -> tuple[list[Block], set[Block], list[tuple[IntCompare, Length]]] | None:
    """
    Follow straight-line loop body blocks `b_0 -> b_1 -> ... -> b_m -> hdr`, accepting intermediate `Branch`
    guards of the form `IntCompare('lt', idx_expr, Length(array.array, arr))` whose false arm is an empty `Leave`.
    """

    chain: list[Block] = []
    leave_blocks: set[Block] = set()
    guard_cmps: list[tuple[IntCompare, Length]] = []
    seen: set[Block] = set()
    cur = first_body
    prev = hdr

    while True:
        if (
            cur is hdr or
            cur in seen or
            cur not in order_set or
            cur in fl_bailed or
            cur.phis or
            cur.preds != [prev]
        ):
            return None
        seen.add(cur)
        chain.append(cur)
        term = cur.term
        if isinstance(term, Jump):
            if term.target is not hdr:
                return None
            return chain, leave_blocks, guard_cmps
        if isinstance(term, Branch):
            cond = term.cond
            if not (isinstance(cond, IntCompare) and cond.cond == 'lt'):
                return None
            len_op = cond.args[1]
            if not (isinstance(len_op, Length) and len_op.kind is array.array):
                return None
            orelse = term.orelse
            if (
                orelse is hdr or
                orelse in seen or
                orelse not in order_set or
                orelse.phis or
                orelse.ops or
                orelse.preds != [cur] or
                not isinstance(orelse.term, Leave)
            ):
                return None
            leave_blocks.add(orelse)
            guard_cmps.append((cond, len_op))
            prev = cur
            cur = term.then
            continue
        return None


def _analyze_variant(  # noqa: C901, PLR0911, PLR0912, PLR0915
        *,
        hdr: Block,
        tail: Block,
        driver_kind: str,
        ridx: RangeIdx | None,
        body_ops: list[Op],
        skip_ops: set[Op],
        op_mem_info: dict[Op, tuple[ta.Any, int, str]],
        bufs: dict[ta.Any, _BufAccess],
        iter_op_fmts: dict[Op, tuple[ta.Any, str]],
        tc_reqs: tuple[tuple[Value, str], ...],
        int_ir_ty: Ty,
        body_set: set[Block],
        body_vals: set[Value],
        def_block: dict[Value, Block],
) -> _LoopVariant | None:
    back_idx = hdr.preds.index(tail)
    hdr_phi_set = set(hdr.phis)
    phi_plans: list[_PhiPlan] = []
    red_ops_map: dict[Op, _PhiPlan] = {}
    used_back_vals: set[Value] = set()

    for phi in hdr.phis:
        back_v = phi.incoming[back_idx]
        if driver_kind == 'range' and back_v is ridx:
            if phi.rep is not Rep.INT or any(any(a is phi for a in op.args) for op in body_ops if op not in skip_ops):
                return None
            phi_plans.append(_PhiPlan(phi, 'idx'))
            continue

        if isinstance(back_v, ConstBool):
            if phi.rep is not Rep.BOOL or any(any(a is phi for a in op.args) for op in body_ops if op not in skip_ops):
                return None
            phi_plans.append(_PhiPlan(phi, 'const_bool', const_bool=back_v.value))
            continue

        if back_v is phi:
            if any(any(a is phi for a in op.args) for op in body_ops if op not in skip_ops):
                return None
            phi_plans.append(_PhiPlan(phi, 'invariant'))
            continue

        rm = _try_match_reduction(phi, back_v, body_ops, int_ir_ty)
        if rm is not None:
            rop, rkind, rrhs, rmask = rm
            if rop in red_ops_map or rop in used_back_vals:
                return None
            pp = _PhiPlan(
                phi,
                'reduction',
                red_op=rop,
                red_kind=rkind,
                red_rhs=rrhs,
                red_mask=rmask,
                is_float=(phi.rep is Rep.FLOAT),
            )
            phi_plans.append(pp)
            red_ops_map[rop] = pp
            used_back_vals.add(rop)
            continue

        if (
            isinstance(back_v, Op) and
            back_v in body_ops and
            back_v not in skip_ops and
            back_v not in red_ops_map and
            not any(any(a is phi for a in op.args) for op in body_ops if op not in skip_ops) and
            phi.rep in (Rep.INT, Rep.FLOAT)
        ):
            phi_plans.append(_PhiPlan(phi, 'last_val', back_val=back_v, is_float=(phi.rep is Rep.FLOAT)))
            used_back_vals.add(back_v)
            continue

        return None

    for pp in phi_plans:
        if pp.kind == 'last_val' and pp.back_val in red_ops_map:
            return None

    def is_invariant(v: Value) -> bool:
        if v is ridx or v in body_vals or v in hdr_phi_set:
            return False
        db = def_block.get(v)
        return db is None or db not in body_set

    # Inspect integer store formats to guide non-const invariant range guards for `add`/`sub`.
    narrow_int_stores = True
    has_int_store = False
    for op in body_ops:
        if op in skip_ops:
            continue
        if isinstance(op, StoreArrayInt):
            has_int_store = True
            if op.fmt not in ('B', 'h', 'H'):
                narrow_int_stores = False
        elif isinstance(op, StoreByteArrayItem):
            has_int_store = True
        elif isinstance(op, IntListStore) and not op.is_float:
            has_int_store = True
            narrow_int_stores = False

    int_infos: dict[Value, _IntInfo] = {}
    float_vals: set[Value] = set()
    nonneg_floats: set[Value] = set()
    nonzero_floats: list[Value] = []
    seen_nz_floats: set[Value] = set()
    int_guards: dict[Value, tuple[int, int]] = {}
    op_read_bufs: dict[Value, set[tuple[ta.Any, int]]] = {}
    prior_writes: list[tuple[ta.Any, int]] = []
    all_writes: list[tuple[ta.Any, int]] = []
    disjoint_bufs: list[tuple[ta.Any, ta.Any]] = []
    seen_disjoint: set[tuple[ta.Any, ta.Any]] = set()
    sqrt_prescan_ops: list[FloatSqrt] = []
    wide_step_unsigned: dict[tuple[Op, int], bool] = {}

    def add_disjoint(bk0: ta.Any, bk1: ta.Any) -> bool:
        if bk0 == bk1:
            return False
        pair = (bk0, bk1)
        if pair not in seen_disjoint:
            seen_disjoint.add(pair)
            disjoint_bufs.append(pair)
        return True

    def get_int_info(v: Value, *, guard_lo: int | None = None, guard_hi: int | None = None) -> _IntInfo | None:
        if v in int_infos:
            return int_infos[v]
        if not is_invariant(v) or v.rep is not Rep.INT:
            return None
        if isinstance(v, ConstInt):
            return _const_info(v.value)
        if guard_lo is not None and guard_hi is not None:
            # Clamp to s59 (guaranteed by `Rep.INT` invariant).
            glo = max(guard_lo, _S59_MIN)
            ghi = min(guard_hi, _S59_MAX)
            if glo > ghi:
                return None
            if glo == _S59_MIN and ghi == _S59_MAX:
                return _IntInfo(_S59_MIN, _S59_MAX, 64)
            prev = int_guards.get(v)
            if prev is not None:
                nlo = max(prev[0], glo)
                nhi = min(prev[1], ghi)
                if nlo > nhi:
                    return None
                int_guards[v] = (nlo, nhi)
                return _IntInfo(nlo, nhi, 64)
            int_guards[v] = (glo, ghi)
            return _IntInfo(glo, ghi, 64)
        # No range requested: still exact mod 32/64 (and exact s59 in Ty.L).
        if int_ir_ty is Ty.L:
            return _IntInfo(_S59_MIN, _S59_MAX, 64)
        return _IntInfo(None, None, 32)

    def require_int_range(v: Value, lo: int, hi: int) -> _IntInfo | None:
        info = get_int_info(v, guard_lo=lo, guard_hi=hi)
        if info is None or not info.fits(lo, hi):
            return None
        return info

    def is_float_ok(v: Value) -> bool:
        if v in float_vals:
            return True
        return is_invariant(v) and v.rep is Rep.FLOAT

    def is_nonneg_float_val(v: Value) -> bool:
        if v in nonneg_floats:
            return True
        if isinstance(v, ConstFloat):
            return v.obj >= 0.0
        return False

    def inv_or_inner_int_mod(v: Value) -> bool:
        if v in int_infos:
            return True
        return is_invariant(v) and v.rep is Rep.INT

    def combine_reads(*vs: Value) -> set[tuple[ta.Any, int]]:
        res: set[tuple[ta.Any, int]] = set()
        for v in vs:
            if (rb := op_read_bufs.get(v)) is not None:
                res.update(rb)
        return res

    # Record all writes upfront so FloatSqrt pre-scan can verify no offset-carried alias.
    for op in body_ops:
        if op in skip_ops:
            continue
        if isinstance(op, (StoreArrayDouble, StoreArrayInt, StoreByteArrayItem, IntListStore)):
            bk, off, _ = op_mem_info[op]
            all_writes.append((bk, off))

    for op in body_ops:
        if op in skip_ops:
            continue

        # 1. Reduction ops.
        if op in red_ops_map:
            pp = red_ops_map[op]
            rrhs = check.not_none(pp.red_rhs)
            if pp.is_float:
                if not is_float_ok(rrhs):
                    return None
                pp.red_ty = Ty.D
                continue
            if pp.red_kind == 'add_wrap':
                if int_ir_ty is not Ty.W or not inv_or_inner_int_mod(rrhs):
                    return None
                pp.red_info = _IntInfo(0, pp.red_mask, 32)
                pp.red_ty = Ty.W
                continue
            if pp.red_kind in ('add_widen', 'sub_widen'):
                max_elem = 65536 if int_ir_ty is Ty.W else (1 << 32)
                rinfo = require_int_range(rrhs, -max_elem, max_elem)
                if rinfo is None or not rinfo.exact:
                    return None
                rlo, rhi = check.not_none(rinfo.lo), check.not_none(rinfo.hi)
                max_abs = max(abs(rlo), abs(rhi))
                if max_abs > max_elem:
                    return None
                headroom = _S59_MAX - STRIP_CHUNK * max_abs
                if headroom <= 0:
                    return None
                pp.red_info = rinfo
                pp.red_ty = int_ir_ty
                pp.red_headroom = headroom
                continue
            # Bitwise reduction (`and` / `or` / `xor`).
            if int_ir_ty is Ty.W:
                rinfo = get_int_info(rrhs, guard_lo=_I32_MIN, guard_hi=_I32_MAX)
                if rinfo is None or not rinfo.fits_w():
                    return None
                pp.red_info = rinfo
                pp.red_ty = Ty.W
            else:
                rinfo = require_int_range(rrhs, _S59_MIN, _S59_MAX)
                if rinfo is None:
                    return None
                pp.red_info = rinfo
                pp.red_ty = Ty.L
            continue

        # 2. Iterator-yielded element loads (`RangeIdx` for seq, `FloatIterVal`, `ZipVal`).
        if op in iter_op_fmts:
            bk, fmt = iter_op_fmts[op]
            if fmt in ('d', 'f', 'raw_d'):
                float_vals.add(op)
            else:
                info = _fmt_info(fmt)
                if not _info_fits_ir(info, int_ir_ty):
                    return None
                int_infos[op] = info
            op_read_bufs[op] = {(bk, 0)}
            continue

        # 3. Memory loads.
        if isinstance(op, ArrayDoubleItem):
            bk, off, _ = op_mem_info[op]
            float_vals.add(op)
            op_read_bufs[op] = {(bk, off)}
            continue

        if isinstance(op, ArrayIntItem):
            bk, off, fmt = op_mem_info[op]
            info = _fmt_info(fmt)
            if not _info_fits_ir(info, int_ir_ty):
                return None
            int_infos[op] = info
            op_read_bufs[op] = {(bk, off)}
            continue

        if isinstance(op, (ByteArrayItem, BytesItem)):
            bk, off, fmt = op_mem_info[op]
            int_infos[op] = _fmt_info(fmt)
            op_read_bufs[op] = {(bk, off)}
            continue

        if isinstance(op, IntListItem):
            bk, off, fmt = op_mem_info[op]
            if op.is_float:
                float_vals.add(op)
            else:
                if int_ir_ty is not Ty.L:
                    return None
                int_infos[op] = _fmt_info(fmt)
            op_read_bufs[op] = {(bk, off)}
            continue

        # 4. Memory stores.
        if isinstance(op, StoreArrayDouble):
            if not is_float_ok(op.args[2]):
                return None
            bk, off, _ = op_mem_info[op]
            prior_writes.append((bk, off))
            continue

        if isinstance(op, StoreArrayInt):
            bk, off, fmt = op_mem_info[op]
            slo, shi = _FMT_RANGES[fmt]
            if fmt == 'q' and int_ir_ty is not Ty.L:
                return None
            if require_int_range(op.args[2], slo, shi) is None:
                return None
            prior_writes.append((bk, off))
            continue

        if isinstance(op, StoreByteArrayItem):
            bk, off, _ = op_mem_info[op]
            if require_int_range(op.args[2], 0, _U8_MAX) is None:
                return None
            prior_writes.append((bk, off))
            continue

        if isinstance(op, IntListStore):
            bk, off, _ = op_mem_info[op]
            if op.is_float:
                if not is_float_ok(op.args[2]):
                    return None
            else:
                if int_ir_ty is not Ty.L:
                    return None
                if require_int_range(op.args[2], _S59_MIN, _S59_MAX) is None:
                    return None
            prior_writes.append((bk, off))
            continue

        # 5. Float operations.
        if isinstance(op, FloatBinary):
            if op.op not in ('add', 'sub', 'mul', 'div'):
                return None
            a0, a1 = op.args[0], op.args[1]
            if not (is_float_ok(a0) and is_float_ok(a1)):
                return None
            if op.op == 'div':
                if isinstance(a1, ConstFloat):
                    if a1.obj == 0.0:
                        return None
                elif is_invariant(a1):
                    if a1 not in seen_nz_floats:
                        seen_nz_floats.add(a1)
                        nonzero_floats.append(a1)
                else:
                    return None
            float_vals.add(op)
            if (
                (op.op == 'mul' and (a0 is a1 or (is_nonneg_float_val(a0) and is_nonneg_float_val(a1)))) or
                (op.op == 'add' and is_nonneg_float_val(a0) and is_nonneg_float_val(a1))
            ):
                nonneg_floats.add(op)
            op_read_bufs[op] = combine_reads(a0, a1)
            continue

        if isinstance(op, FloatNeg):
            if not is_float_ok(op.args[0]):
                return None
            float_vals.add(op)
            op_read_bufs[op] = combine_reads(op.args[0])
            continue

        if isinstance(op, FloatAbs):
            if not is_float_ok(op.args[0]):
                return None
            float_vals.add(op)
            nonneg_floats.add(op)
            op_read_bufs[op] = combine_reads(op.args[0])
            continue

        if isinstance(op, FloatSqrt):
            arg = op.args[0]
            if not is_float_ok(arg):
                return None
            rbs = combine_reads(arg)
            if not is_nonneg_float_val(arg):
                # Pre-scan requires no prior store to alias `rbs` and no stencil offset-carried write to `rbs`.
                for rbk, roff in rbs:
                    for wbk, _woff in prior_writes:
                        if not add_disjoint(rbk, wbk):
                            return None
                    for wbk, woff in all_writes:
                        if woff != roff:
                            if not add_disjoint(rbk, wbk):
                                return None
                sqrt_prescan_ops.append(op)
            float_vals.add(op)
            nonneg_floats.add(op)
            op_read_bufs[op] = rbs
            continue

        if isinstance(op, IntToFloat):
            arg = op.args[0]
            if int_ir_ty is Ty.W:
                ainfo = require_int_range(arg, _I32_MIN, _I32_MAX)
                if ainfo is None:
                    return None
            else:
                lim = _F64_EXACT_INT_MAX if op.exact else _S59_MAX
                ainfo = require_int_range(arg, -lim, lim)
                if ainfo is None:
                    return None
            float_vals.add(op)
            if ainfo.is_nonneg():
                nonneg_floats.add(op)
            op_read_bufs[op] = combine_reads(arg)
            continue

        # 6. Integer operations.
        if isinstance(op, ConstInt):
            info = _const_info(op.value)
            if not _info_fits_ir(info, int_ir_ty):
                return None
            int_infos[op] = info
            op_read_bufs[op] = set()
            continue

        if isinstance(op, IntAbs):
            arg = op.args[0]
            if int_ir_ty is Ty.W:
                ainfo = require_int_range(arg, _I32_MIN, _I32_MAX)
            else:
                ainfo = require_int_range(arg, _I64_MIN + 1, _I64_MAX)
            if ainfo is None or not ainfo.exact:
                return None
            rlo, rhi = _abs_bounds(check.not_none(ainfo.lo), check.not_none(ainfo.hi))
            if op.checked and rhi > _S59_MAX:
                return None
            out_info = _IntInfo(rlo, rhi, 64)
            if not _info_fits_ir(out_info, int_ir_ty):
                return None
            int_infos[op] = out_info
            op_read_bufs[op] = combine_reads(arg)
            continue

        if isinstance(op, IntWideChain):
            if op.mode == 'wrap_u64':
                if op.can_leave or not op.steps:
                    return None
                last_op, last_idx, _lrev, last_c = op.steps[-1]
                max_mask = _U32_MAX if int_ir_ty is Ty.W else _S59_MAX
                if last_op != 'and' or last_idx >= 0 or last_c is None or not (0 <= last_c <= max_mask):
                    return None
                allowed = _WRAP_W4_OPS
                if not inv_or_inner_int_mod(op.args[0]):
                    return None
                max_sh = 32 if int_ir_ty is Ty.W else 64
                for s_op, s_idx, _srev, s_c in op.steps[:-1]:
                    if s_op not in allowed:
                        return None
                    if s_op == 'lshift':
                        if s_idx >= 0 or s_c is None or not (0 <= s_c < max_sh):
                            return None
                    if s_idx >= 0 and not inv_or_inner_int_mod(op.args[s_idx]):
                        return None
                int_infos[op] = _IntInfo(0, last_c, 64)
                op_read_bufs[op] = combine_reads(*op.args)
                continue

            if op.mode == 'wide_i128':
                if not op.steps:
                    return None
                g_lim = _I16_MAX if (int_ir_ty is Ty.W and has_int_store and narrow_int_stores) else (
                    (1 << 30) - 1 if int_ir_ty is Ty.W else _S59_MAX
                )
                cur_info = get_int_info(op.args[0], guard_lo=-g_lim - 1, guard_hi=g_lim)
                if cur_info is None or not cur_info.exact or not _info_fits_ir(cur_info, int_ir_ty):
                    return None
                max_sh = 32 if int_ir_ty is Ty.W else 64
                step_ok = True
                for si, (s_op, s_idx, rev, s_c) in enumerate(op.steps):
                    if s_op not in _WIDE_STEP_OPS:
                        step_ok = False
                        break
                    clo, chi = check.not_none(cur_info.lo), check.not_none(cur_info.hi)
                    if s_op in ('rshift', 'lshift'):
                        if s_idx >= 0 or s_c is None or not (0 <= s_c < max_sh):
                            step_ok = False
                            break
                        if s_op == 'rshift':
                            wide_step_unsigned[(op, si)] = (int_ir_ty is Ty.W and cur_info.is_nonneg())
                            cur_info = _IntInfo(clo >> s_c, chi >> s_c, 64)
                        else:
                            cur_info = _IntInfo(clo << s_c, chi << s_c, 64)
                    else:
                        if s_idx >= 0:
                            rinfo = get_int_info(op.args[s_idx], guard_lo=-g_lim - 1, guard_hi=g_lim)
                        else:
                            rinfo = _const_info(check.not_none(s_c))
                        if rinfo is None or not rinfo.exact or not _info_fits_ir(rinfo, int_ir_ty):
                            step_ok = False
                            break
                        rlo, rhi = check.not_none(rinfo.lo), check.not_none(rinfo.hi)
                        if s_op == 'add':
                            cur_info = _IntInfo(clo + rlo, chi + rhi, 64)
                        elif s_op == 'sub':
                            cur_info = _IntInfo(rlo - chi, rhi - clo, 64) if rev else _IntInfo(clo - rhi, chi - rlo, 64)
                        elif s_op == 'mul':
                            mlo, mhi = _mul_bounds(clo, chi, rlo, rhi)
                            cur_info = _IntInfo(mlo, mhi, 64)
                        elif s_op == 'and' and s_idx < 0 and s_c is not None and s_c >= 0:
                            cur_info = _IntInfo(0, min(chi, s_c) if clo >= 0 else s_c, 64)
                        else:
                            bi = _bitop_info(s_op, cur_info, rinfo)
                            if bi is None:
                                step_ok = False
                                break
                            cur_info = bi
                    if not _info_fits_ir(cur_info, int_ir_ty):
                        step_ok = False
                        break
                if not step_ok or not cur_info.fits_s59():
                    return None
                int_infos[op] = cur_info
                op_read_bufs[op] = combine_reads(*op.args)
                continue

            return None

        if isinstance(op, IntBinary):
            a0, a1 = op.args[0], op.args[1]
            if int_ir_ty is Ty.W and op.u32_wrap:
                if op.op not in _WRAP_W4_OPS:
                    return None
                if op.op == 'lshift' and not (isinstance(a1, ConstInt) and 0 <= a1.value < 32):
                    return None
                if not (inv_or_inner_int_mod(a0) and inv_or_inner_int_mod(a1)):
                    return None
                int_infos[op] = _IntInfo(0, _U32_MAX, 32)
                op_read_bufs[op] = combine_reads(a0, a1)
                continue

            if op.op in ('add', 'sub', 'mul'):
                g_lim = _I16_MAX if (int_ir_ty is Ty.W and has_int_store and narrow_int_stores) else (
                    (1 << 30) - 1 if int_ir_ty is Ty.W else _S59_MAX
                )
                d0 = get_int_info(a0, guard_lo=-g_lim - 1, guard_hi=g_lim)
                d1 = get_int_info(a1, guard_lo=-g_lim - 1, guard_hi=g_lim)
                if (
                    d0 is None or d1 is None or
                    not (d0.exact and d1.exact) or
                    not (_info_fits_ir(d0, int_ir_ty) and _info_fits_ir(d1, int_ir_ty))
                ):
                    return None
                lo0, hi0 = check.not_none(d0.lo), check.not_none(d0.hi)
                lo1, hi1 = check.not_none(d1.lo), check.not_none(d1.hi)
                if op.op == 'add':
                    rlo, rhi = lo0 + lo1, hi0 + hi1
                elif op.op == 'sub':
                    rlo, rhi = lo0 - hi1, hi0 - lo1
                else:
                    rlo, rhi = _mul_bounds(lo0, hi0, lo1, hi1)
                out_info = _IntInfo(rlo, rhi, 64)
                if not _info_fits_ir(out_info, int_ir_ty):
                    return None
                if op.checked and not out_info.fits_s59():
                    return None
                int_infos[op] = out_info
                op_read_bufs[op] = combine_reads(a0, a1)
                continue

            if op.op in ('and', 'or', 'xor'):
                max_m = _U32_MAX if int_ir_ty is Ty.W else _S59_MAX
                if op.op == 'and' and isinstance(a1, ConstInt) and 0 <= a1.value <= max_m:
                    if not inv_or_inner_int_mod(a0):
                        return None
                    a0_i = int_infos.get(a0)
                    hi = min(check.not_none(a0_i.hi), a1.value) if (a0_i is not None and a0_i.is_nonneg()) else a1.value
                    int_infos[op] = _IntInfo(0, hi, 64)
                    op_read_bufs[op] = combine_reads(a0)
                    continue
                if op.op == 'and' and isinstance(a0, ConstInt) and 0 <= a0.value <= max_m:
                    if not inv_or_inner_int_mod(a1):
                        return None
                    a1_i = int_infos.get(a1)
                    hi = min(check.not_none(a1_i.hi), a0.value) if (a1_i is not None and a1_i.is_nonneg()) else a0.value
                    int_infos[op] = _IntInfo(0, hi, 64)
                    op_read_bufs[op] = combine_reads(a1)
                    continue
                # Infer tighter guard range from the known operand if the other is an unguarded invariant.
                if a0 in int_infos and is_invariant(a1) and not isinstance(a1, ConstInt):
                    d0 = int_infos[a0]
                    glo, ghi = (check.not_none(d0.lo), check.not_none(d0.hi)) if d0.exact else (_I32_MIN, _I32_MAX)
                    d1 = get_int_info(a1, guard_lo=glo, guard_hi=ghi)
                elif a1 in int_infos and is_invariant(a0) and not isinstance(a0, ConstInt):
                    d1 = int_infos[a1]
                    glo, ghi = (check.not_none(d1.lo), check.not_none(d1.hi)) if d1.exact else (_I32_MIN, _I32_MAX)
                    d0 = get_int_info(a0, guard_lo=glo, guard_hi=ghi)
                else:
                    glo, ghi = (_I32_MIN, _I32_MAX) if int_ir_ty is Ty.W else (_S59_MIN, _S59_MAX)
                    d0 = get_int_info(a0, guard_lo=glo, guard_hi=ghi)
                    d1 = get_int_info(a1, guard_lo=glo, guard_hi=ghi)
                if d0 is None or d1 is None or not (_info_fits_ir(d0, int_ir_ty) and _info_fits_ir(d1, int_ir_ty)):
                    return None
                bi = _bitop_info(op.op, d0, d1)
                if bi is None or not _info_fits_ir(bi, int_ir_ty):
                    return None
                int_infos[op] = bi
                op_read_bufs[op] = combine_reads(a0, a1)
                continue

            if op.op in ('min', 'max'):
                if a0 in int_infos and is_invariant(a1) and not isinstance(a1, ConstInt):
                    d0 = int_infos[a0]
                    glo, ghi = (check.not_none(d0.lo), check.not_none(d0.hi)) if d0.exact else (_I32_MIN, _I32_MAX)
                    d1 = get_int_info(a1, guard_lo=glo, guard_hi=ghi)
                elif a1 in int_infos and is_invariant(a0) and not isinstance(a0, ConstInt):
                    d1 = int_infos[a1]
                    glo, ghi = (check.not_none(d1.lo), check.not_none(d1.hi)) if d1.exact else (_I32_MIN, _I32_MAX)
                    d0 = get_int_info(a0, guard_lo=glo, guard_hi=ghi)
                else:
                    glo, ghi = (_I32_MIN, _I32_MAX) if int_ir_ty is Ty.W else (_S59_MIN, _S59_MAX)
                    d0 = get_int_info(a0, guard_lo=glo, guard_hi=ghi)
                    d1 = get_int_info(a1, guard_lo=glo, guard_hi=ghi)
                if d0 is None or d1 is None or not (d0.exact and d1.exact):
                    return None
                if int_ir_ty is Ty.W:
                    # Must share signed or unsigned 32-bit representation.
                    both_s = d0.fits(_I32_MIN, _I32_MAX) and d1.fits(_I32_MIN, _I32_MAX)
                    both_u = d0.fits(0, _U32_MAX) and d1.fits(0, _U32_MAX)
                    if not (both_s or both_u):
                        return None
                elif not (d0.fits_l() and d1.fits_l()):
                    return None
                lo0, hi0 = check.not_none(d0.lo), check.not_none(d0.hi)
                lo1, hi1 = check.not_none(d1.lo), check.not_none(d1.hi)
                out_info = (
                    _IntInfo(min(lo0, lo1), min(hi0, hi1), 64)
                    if op.op == 'min' else
                    _IntInfo(max(lo0, lo1), max(hi0, hi1), 64)
                )
                int_infos[op] = out_info
                op_read_bufs[op] = combine_reads(a0, a1)
                continue

            if op.op == 'rshift' and not op.checked and isinstance(a1, ConstInt):
                max_sh = 32 if int_ir_ty is Ty.W else 64
                if not (0 <= a1.value < max_sh):
                    return None
                glo, ghi = (_I32_MIN, _I32_MAX) if int_ir_ty is Ty.W else (_S59_MIN, _S59_MAX)
                d0 = get_int_info(a0, guard_lo=glo, guard_hi=ghi)
                if d0 is None or not d0.exact or not _info_fits_ir(d0, int_ir_ty):
                    return None
                sh = a1.value
                int_infos[op] = _IntInfo(check.not_none(d0.lo) >> sh, check.not_none(d0.hi) >> sh, 64)
                op_read_bufs[op] = combine_reads(a0)
                continue

            if op.op == 'lshift' and isinstance(a1, ConstInt):
                max_sh = 32 if int_ir_ty is Ty.W else 64
                if not (0 <= a1.value < max_sh):
                    return None
                glo, ghi = (_I32_MIN, _I32_MAX) if int_ir_ty is Ty.W else (_S59_MIN, _S59_MAX)
                d0 = get_int_info(a0, guard_lo=glo, guard_hi=ghi)
                if d0 is None or not d0.exact:
                    return None
                sh = a1.value
                out_info = _IntInfo(check.not_none(d0.lo) << sh, check.not_none(d0.hi) << sh, 64)
                if not _info_fits_ir(out_info, int_ir_ty):
                    return None
                if op.checked and not out_info.fits_s59():
                    return None
                int_infos[op] = out_info
                op_read_bufs[op] = combine_reads(a0)
                continue

            return None

        return None

    # Validate `'last_val'` phis: every read buffer needed to recompute `back_val` in `sm_after` must not be written.
    write_buf_keys = [bk for bk, _ in all_writes]
    for pp in phi_plans:
        if pp.kind != 'last_val':
            continue
        bv = check.not_none(pp.back_val)
        if pp.is_float:
            if bv not in float_vals:
                return None
        else:
            binfo = int_infos.get(bv)
            if binfo is None or not binfo.fits_s59():
                return None
            pp.back_info = binfo
        for rbk, _ in op_read_bufs.get(bv, ()):
            for wbk in write_buf_keys:
                if not add_disjoint(rbk, wbk):
                    return None

    # Identify redundant `& 0xFF` (byte-store-only) and `& 0xFFFF` (16-bit-store-only) masks in `Ty.W`.
    skip_mask_ops: set[Op] = set()
    if int_ir_ty is Ty.W:
        last_vals = {pp.back_val for pp in phi_plans if pp.kind == 'last_val'}
        for op in body_ops:
            if op in skip_ops or op in red_ops_map or op in last_vals:
                continue
            mask_val: int | None = None
            if (
                isinstance(op, IntWideChain) and
                op.mode == 'wrap_u64' and
                op.steps[-1][0] == 'and' and
                op.steps[-1][1] == -1 and
                op.steps[-1][3] in (0xFF, 0xFFFF)
            ):
                mask_val = op.steps[-1][3]
            if mask_val is None:
                continue
            only_matching_stores = True
            for other in body_ops:
                if other is op or other in skip_ops:
                    continue
                if any(a is op for a in other.args):
                    if mask_val == 0xFF:
                        ok_st = (
                            (isinstance(other, StoreByteArrayItem) and other.args[2] is op) or
                            (isinstance(other, StoreArrayInt) and other.fmt == 'B' and other.args[2] is op)
                        )
                    else:
                        ok_st = (
                            isinstance(other, StoreArrayInt) and
                            other.fmt in ('h', 'H') and
                            other.args[2] is op
                        )
                    if not ok_st:
                        only_matching_stores = False
                        break
            if only_matching_stores:
                skip_mask_ops.add(op)

    # Compute minimal op slice needed for FloatSqrt chunk pre-scan (if any).
    sqrt_needed: set[Op] = set()
    if sqrt_prescan_ops:
        body_op_set = set(body_ops)
        stack: list[Value] = [sq.args[0] for sq in sqrt_prescan_ops]
        while stack:
            v = stack.pop()
            if isinstance(v, Op) and v in body_op_set and v not in sqrt_needed and v not in skip_ops:
                sqrt_needed.add(v)
                stack.extend(v.args)

    # Collect non-const invariant `Rep.INT` operands to pre-narrow to `Ty.W` in `sm_pre`.
    inv_int_args: list[Value] = []
    if int_ir_ty is Ty.W:
        seen_inv: set[Value] = set()
        body_op_set = set(body_ops)
        for op in body_ops:
            if op in skip_ops:
                continue
            for a in op.args:
                if (
                    a.rep is Rep.INT and
                    a is not ridx and
                    a not in body_op_set and
                    a not in hdr_phi_set and
                    not isinstance(a, (ConstInt, ArrayBuf, ArrayLen)) and
                    a not in seen_inv
                ):
                    seen_inv.add(a)
                    inv_int_args.append(a)

    return _LoopVariant(
        tc_reqs=tc_reqs,
        iter_op_fmts=iter_op_fmts,
        int_ir_ty=int_ir_ty,
        phi_plans=tuple(phi_plans),
        red_ops=frozenset(red_ops_map),
        disjoint_bufs=tuple(disjoint_bufs),
        nonzero_floats=tuple(nonzero_floats),
        int_range_guards=tuple((v, lo, hi) for v, (lo, hi) in int_guards.items()),
        int_infos=int_infos,
        float_vals=frozenset(float_vals),
        skip_mask_ops=frozenset(skip_mask_ops),
        sqrt_prescan_ops=tuple(sqrt_prescan_ops),
        sqrt_prescan_needed=frozenset(sqrt_needed),
        wide_step_unsigned=wide_step_unsigned,
        inv_int_args=tuple(inv_int_args),
    )


def _analyze_loop(  # noqa: C901, PLR0911, PLR0912, PLR0915
        pre: Block,
        hdr: Block,
        chain: list[Block],
        leave_blocks: set[Block],
        guard_cmps: list[tuple[IntCompare, Length]],
        viter: VirtualRangeIter | VirtualSeqIter | VirtualZipIter,
        def_block: dict[Value, Block],
        order: list[Block],
        *,
        can_unlock: bool,
) -> StripMinedLoop | None:
    tail = chain[-1]
    if not tail.ops or not isinstance(tail.ops[-1], BackEdge):
        return None

    # Flatten chain ops (excluding trailing `BackEdge`).
    all_chain_ops: list[Op] = []
    for blk in chain:
        all_chain_ops.extend(blk.ops)
    all_chain_ops.pop()  # remove trailing `BackEdge`
    if not all_chain_ops:
        return None

    body_set: set[Block] = {hdr, *chain, *leave_blocks}
    chain_set: set[Block] = set(chain)
    body_vals: set[Value] = set(all_chain_ops)

    # Ensure no value defined in `chain` escapes outside `chain` except via `hdr.phis` or `leave_blocks`.
    for blk in order:
        if blk in chain_set or blk in leave_blocks:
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

    # Classify driver & head iterator ops.
    ridx: RangeIdx | None = None
    driver_kind: str
    iter_slot_ops: dict[Op, tuple[int, Value, type | None, Rep]] = {}  # op -> (slot, seq_val, kind, rep)
    if isinstance(viter, VirtualRangeIter):
        driver_kind = 'range'
        if not isinstance(all_chain_ops[0], RangeIdx):
            return None
        ridx = all_chain_ops[0]
        body_ops = all_chain_ops[1:]
    elif isinstance(viter, VirtualSeqIter):
        driver_kind = 'seq'
        if guard_cmps:
            return None
        head_op = all_chain_ops[0]
        arg0 = viter.args[0]
        if is_raw_float_list_val(arg0) or viter.unboxed_float:
            if not isinstance(head_op, FloatIterVal):
                return None
            irep = Rep.FLOAT
        else:
            if not isinstance(head_op, RangeIdx):
                return None
            irep = Rep.INT
        iter_slot_ops[head_op] = (0, arg0, viter.kind, irep)
        body_ops = all_chain_ops
    else:
        driver_kind = 'zip'
        if guard_cmps:
            return None
        k = len(viter.args)
        found_slots: set[int] = set()
        for op in all_chain_ops:
            if isinstance(op, ZipVal) and 0 <= op.index < k:
                if op.index in found_slots:
                    return None
                found_slots.add(op.index)
                ur = check.not_none(viter.unboxed_reps[op.index])
                if op.rep is not ur:
                    return None
                iter_slot_ops[op] = (op.index, viter.args[op.index], viter.kinds[op.index], ur)
        if not found_slots:
            return None
        body_ops = all_chain_ops

    if not body_ops:
        return None

    # Find hoisted `(ArrayBuf, ArrayLen)` pairs defined outside the loop so `dc.Soa` guard chains reuse them.
    arr_to_abuf_len: dict[Value, tuple[ArrayBuf, ArrayLen]] = {}
    abuf_to_len: dict[ArrayBuf, ArrayLen] = {}
    for blk in order:
        if blk in body_set:
            continue
        for op in blk.ops:
            if isinstance(op, ArrayLen) and isinstance(op.args[1], ArrayBuf):
                ab = op.args[1]
                if ab.lock_slot >= 0 and def_block.get(ab) not in body_set:
                    abuf_to_len[ab] = op
                    arr_to_abuf_len[ab.args[0]] = (ab, op)

    bufs: dict[ta.Any, _BufAccess] = {}
    locked_arrs_list: list[Value] = []
    seen_locked_arrs: set[Value] = set()
    temp_lock_list: list[Value] = []
    seen_temp_locks: set[Value] = set()

    def reg_buf(
            key: ta.Any,
            kind: str,
            val: Value,
            *,
            alen: Value | None = None,
            arr_val: Value | None = None,
            off: int = 0,
            is_write: bool = False,
    ) -> _BufAccess:
        existing = bufs.get(key)
        if existing is None:
            existing = _BufAccess(
                key=key,
                kind=kind,
                val=val,
                alen=alen,
                arr_val=arr_val,
                min_off=off,
                max_off=off,
                is_write=is_write,
            )
            bufs[key] = existing
        else:
            if off < existing.min_off:
                existing.min_off = off
            if off > existing.max_off:
                existing.max_off = off
            if is_write:
                existing.is_write = True
        if kind == 'abuf' and arr_val is not None and arr_val not in seen_locked_arrs:
            seen_locked_arrs.add(arr_val)
            locked_arrs_list.append(arr_val)
        if kind == 'iter_arr' and val not in seen_temp_locks:
            seen_temp_locks.add(val)
            temp_lock_list.append(val)
        return existing

    # Register skip ops (dead `VirtualRecord`, guard `Length` + `IntCompare`, index-only stencil offset ops).
    skip_ops: set[Op] = set()
    op_mem_info: dict[Op, tuple[ta.Any, int, str]] = {}
    stencil_offset_ops: set[Op] = set()

    # Validate guard chain compares (`dc.Soa` row bounds checks).
    guard_op_set: set[Op] = set()
    for cmp_op, len_op in guard_cmps:
        st_off = _stencil_offset(cmp_op.args[0], ridx)
        if st_off is None:
            return None
        off, off_op = st_off
        if off_op is not None:
            stencil_offset_ops.add(off_op)
        arr = len_op.args[0]
        if def_block.get(arr) in body_set:
            return None
        if arr in arr_to_abuf_len:
            ab, al = arr_to_abuf_len[arr]
            reg_buf(ab, 'abuf', ab, alen=al, arr_val=arr, off=off)
        elif can_unlock and ARR.valid:
            reg_buf(('arr', arr), 'iter_arr', arr, arr_val=arr, off=off)
        else:
            return None
        guard_op_set.add(cmp_op)
        guard_op_set.add(len_op)
        skip_ops.add(cmp_op)
        skip_ops.add(len_op)

    # Ensure guard `Length` and `IntCompare` ops have NO other users inside `body_ops` or `hdr.phis`.
    for op in body_ops:
        if op in guard_op_set:
            continue
        if any(a in guard_op_set for a in op.args):
            return None
    for phi in hdr.phis:
        if any(v in guard_op_set for v in phi.incoming):
            return None

    # Identify dead `VirtualRecord` ops (only referenced by `FrameState`s, never by op `.args` or `hdr.phis`).
    for op in body_ops:
        if isinstance(op, VirtualRecord):
            if any(any(a is op for a in o.args) for o in body_ops if o is not op):
                return None
            if any(any(v is op for v in phi.incoming) for phi in hdr.phis):
                return None
            skip_ops.add(op)

    # Register iterator-yielded sequences for `seq` and `zip`.
    iter_len_bufs: list[_BufAccess] = []
    iter_slot_bufs: dict[Op, tuple[_BufAccess, Rep, bool]] = {}  # op -> (buf, rep, is_runtime_arr)
    if driver_kind in ('seq', 'zip'):
        if isinstance(viter, VirtualSeqIter):
            s_rep0 = Rep.FLOAT if (is_raw_float_list_val(viter.args[0]) or viter.unboxed_float) else Rep.INT
            seqs_list: list[tuple[Value, type | None, Rep]] = [(viter.args[0], viter.kind, s_rep0)]
        else:
            vzi_it = ta.cast(VirtualZipIter, viter)
            seqs_list = [
                (vzi_it.args[j], vzi_it.kinds[j], check.not_none(vzi_it.unboxed_reps[j]))
                for j in range(len(vzi_it.args))
            ]
        slot_buf_list: list[tuple[_BufAccess, Rep, bool]] = []
        for s_val, s_kind, s_rep in seqs_list:
            if def_block.get(s_val) in body_set:
                return None
            if is_raw_int_list_val(s_val):
                ba = reg_buf(('raw', s_val), 'raw_list', s_val)
                slot_buf_list.append((ba, s_rep, False))
                iter_len_bufs.append(ba)
            elif s_kind is bytes:
                ba = reg_buf(('bytes', s_val), 'bytes', s_val)
                slot_buf_list.append((ba, s_rep, False))
                iter_len_bufs.append(ba)
            elif s_kind is array.array:
                if not can_unlock:
                    return None
                ba = reg_buf(('arr', s_val), 'iter_arr', s_val, arr_val=s_val)
                slot_buf_list.append((ba, s_rep, True))
                iter_len_bufs.append(ba)
            else:
                return None
        for op, (slot, _sv, _sk, _sr) in iter_slot_ops.items():
            iter_slot_bufs[op] = slot_buf_list[slot]

    def record_abuf_op(abuf: Value, alen: Value, off: int, *, is_write: bool) -> ArrayBuf | None:
        if not isinstance(abuf, ArrayBuf) or abuf.lock_slot < 0:
            return None
        if def_block.get(abuf) in body_set or def_block.get(alen) in body_set:
            return None
        if not isinstance(alen, ArrayLen) or alen.args[1] is not abuf:
            return None
        reg_buf(abuf, 'abuf', abuf, alen=alen, arr_val=abuf.args[0], off=off, is_write=is_write)
        return abuf

    # Scan memory ops in `body_ops` to record buffers & stencil offsets.
    has_mem = bool(iter_slot_bufs)
    for op in body_ops:
        if op in skip_ops or op in iter_slot_bufs:
            continue
        if isinstance(op, ArrayDoubleItem):
            if not ARR.valid or len(op.args) != 4 or (op.fmt == 'f' and ARR.sizeof_c_float != 4):
                return None
            if op.fmt not in ('d', 'f'):
                return None
            st_off = _stencil_offset(op.args[1], ridx)
            if st_off is None:
                return None
            off, off_op = st_off
            if off_op is not None:
                stencil_offset_ops.add(off_op)
            ab_m = record_abuf_op(op.args[2], op.args[3], off, is_write=False)
            if ab_m is None or ab_m.typecode != op.fmt:
                return None
            op_mem_info[op] = (ab_m, off, op.fmt)
            has_mem = True

        elif isinstance(op, StoreArrayDouble):
            if not ARR.valid or len(op.args) != 5 or (op.fmt == 'f' and ARR.sizeof_c_float != 4):
                return None
            if op.fmt not in ('d', 'f'):
                return None
            st_off = _stencil_offset(op.args[1], ridx)
            if st_off is None:
                return None
            off, off_op = st_off
            if off_op is not None:
                stencil_offset_ops.add(off_op)
            ab_m = record_abuf_op(op.args[3], op.args[4], off, is_write=True)
            if ab_m is None or ab_m.typecode != op.fmt:
                return None
            op_mem_info[op] = (ab_m, off, op.fmt)
            has_mem = True

        elif isinstance(op, ArrayIntItem):
            if not ARR.valid or len(op.args) != 4:
                return None
            if op.fmt not in ('B', 'h', 'H', 'i', 'I', 'q'):
                return None
            if op.fmt in ('h', 'H') and ARR.sizeof_c_short != 2:
                return None
            if op.fmt in ('i', 'I') and ARR.sizeof_c_int != 4:
                return None
            if op.fmt == 'q' and ARR.sizeof_c_long_long != 8:
                return None
            st_off = _stencil_offset(op.args[1], ridx)
            if st_off is None:
                return None
            off, off_op = st_off
            if off_op is not None:
                stencil_offset_ops.add(off_op)
            ab_m = record_abuf_op(op.args[2], op.args[3], off, is_write=False)
            if ab_m is None or ab_m.typecode != 'i' or ab_m.fmt != op.fmt:
                return None
            op_mem_info[op] = (ab_m, off, op.fmt)
            has_mem = True

        elif isinstance(op, StoreArrayInt):
            if not ARR.valid or len(op.args) != 5:
                return None
            if op.fmt not in ('B', 'h', 'H', 'i', 'I', 'q'):
                return None
            if op.fmt in ('h', 'H') and ARR.sizeof_c_short != 2:
                return None
            if op.fmt in ('i', 'I') and ARR.sizeof_c_int != 4:
                return None
            if op.fmt == 'q' and ARR.sizeof_c_long_long != 8:
                return None
            st_off = _stencil_offset(op.args[1], ridx)
            if st_off is None:
                return None
            off, off_op = st_off
            if off_op is not None:
                stencil_offset_ops.add(off_op)
            ab_m = record_abuf_op(op.args[3], op.args[4], off, is_write=True)
            if ab_m is None or ab_m.typecode != 'i' or ab_m.fmt != op.fmt:
                return None
            op_mem_info[op] = (ab_m, off, op.fmt)
            has_mem = True

        elif isinstance(op, ByteArrayItem):
            if not BA.valid or len(op.args) != 4 or op.landing is not None:
                return None
            st_off = _stencil_offset(op.args[1], ridx)
            if st_off is None:
                return None
            off, off_op = st_off
            if off_op is not None:
                stencil_offset_ops.add(off_op)
            ab_m = record_abuf_op(op.args[2], op.args[3], off, is_write=False)
            if ab_m is None or ab_m.typecode != 'ba':
                return None
            op_mem_info[op] = (ab_m, off, 'ba')
            has_mem = True

        elif isinstance(op, StoreByteArrayItem):
            if not BA.valid or len(op.args) != 5:
                return None
            st_off = _stencil_offset(op.args[1], ridx)
            if st_off is None:
                return None
            off, off_op = st_off
            if off_op is not None:
                stencil_offset_ops.add(off_op)
            ab_m = record_abuf_op(op.args[3], op.args[4], off, is_write=True)
            if ab_m is None or ab_m.typecode != 'ba':
                return None
            op_mem_info[op] = (ab_m, off, 'ba')
            has_mem = True

        elif isinstance(op, BytesItem):
            if op.landing is not None or def_block.get(op.args[0]) in body_set:
                return None
            st_off = _stencil_offset(op.args[1], ridx)
            if st_off is None:
                return None
            off, off_op = st_off
            if off_op is not None:
                stencil_offset_ops.add(off_op)
            bk = ('bytes', op.args[0])
            reg_buf(bk, 'bytes', op.args[0], off=off)
            op_mem_info[op] = (bk, off, 'bytes')
            has_mem = True

        elif isinstance(op, IntListItem):
            if def_block.get(op.args[0]) in body_set or not is_raw_int_list_val(op.args[0]):
                return None
            st_off = _stencil_offset(op.args[1], ridx)
            if st_off is None:
                return None
            off, off_op = st_off
            if off_op is not None:
                stencil_offset_ops.add(off_op)
            bk = ('raw', op.args[0])
            reg_buf(bk, 'raw_list', op.args[0], off=off)
            op_mem_info[op] = (bk, off, 'raw_d' if op.is_float else 'raw_i')
            has_mem = True

        elif isinstance(op, IntListStore):
            if def_block.get(op.args[0]) in body_set or not is_raw_int_list_val(op.args[0]):
                return None
            st_off = _stencil_offset(op.args[1], ridx)
            if st_off is None:
                return None
            off, off_op = st_off
            if off_op is not None:
                stencil_offset_ops.add(off_op)
            bk = ('raw', op.args[0])
            reg_buf(bk, 'raw_list', op.args[0], off=off, is_write=True)
            op_mem_info[op] = (bk, off, 'raw_d' if op.is_float else 'raw_i')
            has_mem = True

    if not has_mem or not bufs:
        return None

    # Mark stencil offset ops as `skip_ops` ONLY if every use is an index of a memory op or guard compare.
    for off_op in stencil_offset_ops:
        used_non_idx = False
        for phi in hdr.phis:
            if any(v is off_op for v in phi.incoming):
                used_non_idx = True
                break
        if not used_non_idx:
            for op in body_ops:
                if op is off_op or op in guard_op_set:
                    continue
                if op in op_mem_info:
                    # Arg 1 is always the index for all supported memory ops; verify it's not ALSO the stored value!
                    for ai, a in enumerate(op.args):
                        if a is off_op and ai != 1:
                            used_non_idx = True
                            break
                elif any(a is off_op for a in op.args):
                    used_non_idx = True
                if used_non_idx:
                    break
        if used_non_idx:
            return None
        skip_ops.add(off_op)

    # Build runtime typecode candidate assignments for unlocked `array.array` iterator slots.
    runtime_flt_ops: list[tuple[Op, _BufAccess]] = []
    runtime_int_ops: list[tuple[Op, _BufAccess]] = []
    static_iter_fmts: dict[Op, tuple[ta.Any, str]] = {}
    for op, (ba, rep, is_rt_arr) in iter_slot_bufs.items():
        if not is_rt_arr:
            if ba.kind == 'bytes':
                static_iter_fmts[op] = (ba.key, 'bytes')
            else:
                static_iter_fmts[op] = (ba.key, 'raw_d' if rep is Rep.FLOAT else 'raw_i')
        elif rep is Rep.FLOAT:
            runtime_flt_ops.append((op, ba))
        else:
            runtime_int_ops.append((op, ba))

    flt_cands: list[str] = (
        (['d', 'f'] if ARR.sizeof_c_float == 4 else ['d']) if runtime_flt_ops else ['']
    )
    int_cands: list[str] = []
    if runtime_int_ops:
        if ARR.sizeof_c_int == 4:
            int_cands.extend(('i', 'I'))
        if ARR.sizeof_c_short == 2:
            int_cands.extend(('h', 'H'))
        int_cands.append('B')
    else:
        int_cands = ['']

    # Cap combinatorial explosion if a zip mixes both float and int runtime arrays.
    cand_pairs = list(itertools.product(flt_cands, int_cands))
    if len(cand_pairs) > 6:
        cand_pairs = [(f, i) for f, i in cand_pairs if f in ('', 'd') and i in ('', 'i', 'I', 'B')]

    variants: list[_LoopVariant] = []
    for f_fmt, i_fmt in cand_pairs:
        cur_iter_fmts = dict(static_iter_fmts)
        tc_reqs_map: dict[Value, str] = {}
        tc_conflict = False
        for op, ba in runtime_flt_ops:
            cur_iter_fmts[op] = (ba.key, f_fmt)
            prev_tc = tc_reqs_map.get(ba.val)
            if prev_tc is not None and prev_tc != f_fmt:
                tc_conflict = True
                break
            tc_reqs_map[ba.val] = f_fmt
        if tc_conflict:
            continue
        for op, ba in runtime_int_ops:
            cur_iter_fmts[op] = (ba.key, i_fmt)
            prev_tc = tc_reqs_map.get(ba.val)
            if prev_tc is not None and prev_tc != i_fmt:
                tc_conflict = True
                break
            tc_reqs_map[ba.val] = i_fmt
        if tc_conflict:
            continue

        # Try 32-bit `Ty.W` first (enables 1/2/4-byte SIMD lanes), then fall back to 64-bit `Ty.L` (8-byte lanes).
        v_plan: _LoopVariant | None = None
        for ir_ty in (Ty.W, Ty.L):
            v_plan = _analyze_variant(
                hdr=hdr,
                tail=tail,
                driver_kind=driver_kind,
                ridx=ridx,
                body_ops=body_ops,
                skip_ops=skip_ops,
                op_mem_info=op_mem_info,
                bufs=bufs,
                iter_op_fmts=cur_iter_fmts,
                tc_reqs=tuple(tc_reqs_map.items()),
                int_ir_ty=ir_ty,
                body_set=body_set,
                body_vals=body_vals,
                def_block=def_block,
            )
            if v_plan is not None:
                break
        if v_plan is not None:
            variants.append(v_plan)

    if not variants:
        return None

    return StripMinedLoop(
        pre=pre,
        hdr=hdr,
        tail=tail,
        driver_kind=driver_kind,
        viter=viter,
        ridx=ridx,
        body_ops=tuple(body_ops),
        skip_ops=frozenset(skip_ops),
        op_mem_info=op_mem_info,
        bufs=bufs,
        temp_lock_arrs=tuple(temp_lock_list),
        locked_arrs=tuple(locked_arrs_list),
        iter_len_bufs=tuple(iter_len_bufs),
        variants=tuple(variants),
    )


def plan_strip_mining(
        mir: MirEmitter,
        order: list[Block],
        *,
        entry_blk: Block | None = None,
        can_unlock: bool = True,
) -> StripMiningPlan:
    """Discover all eligible counted `range(..., 1)`, `VirtualSeqIter`, and `VirtualZipIter` loops in `order`."""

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
        viter = _for_iter_viter(term)
        if viter is None or viter not in def_block:
            continue
        if isinstance(viter, VirtualRangeIter):
            if not (isinstance(viter.args[2], ConstInt) and viter.args[2].value == 1):
                continue
        elif isinstance(viter, VirtualSeqIter):
            if not _is_valid_seq_iter(viter):
                continue
        elif isinstance(viter, VirtualZipIter):
            if not _is_valid_zip_iter(viter):
                continue

        chain_res = _collect_guard_chain(hdr, term.body, order_set, fl_bailed)
        if chain_res is None:
            continue
        chain, leave_blocks, guard_cmps = chain_res
        tail = chain[-1]
        if (
            term.exhausted is hdr or
            term.exhausted in chain or
            term.exhausted in leave_blocks or
            len(hdr.preds) != 2 or
            tail not in hdr.preds
        ):
            continue
        pre = hdr.preds[0] if hdr.preds[1] is tail else hdr.preds[1]
        if (
            pre is hdr or
            pre in chain or
            pre in leave_blocks or
            pre not in order_set or
            pre in fl_bailed or
            pre in used_pres or
            index[pre] >= index[hdr] or
            not isinstance(pre.term, Jump) or
            pre.term.target is not hdr
        ):
            continue

        sm = _analyze_loop(
            pre,
            hdr,
            chain,
            leave_blocks,
            guard_cmps,
            viter,
            def_block,
            order,
            can_unlock=can_unlock,
        )
        if sm is not None:
            used_pres.add(pre)
            loops.append(sm)

    return StripMiningPlan(loops) if loops else EMPTY_STRIP_MINING_PLAN


##
# MIR emission


def _emit_load_by_fmt(mir: MirEmitter, addr: MirValue, fmt: str, int_ir_ty: Ty) -> MirValue:
    b = mir.b
    if fmt in ('d', 'raw_d'):
        return b.load(addr, ty=Ty.D)
    if fmt == 'f':
        return b.exts(b.load(addr, ty=Ty.S, op='loads'))
    if fmt in ('B', 'ba', 'bytes'):
        return b.load(addr, ty=int_ir_ty, op='loadub')
    if fmt == 'h':
        return b.load(addr, ty=int_ir_ty, op='loadsh')
    if fmt == 'H':
        return b.load(addr, ty=int_ir_ty, op='loaduh')
    if fmt == 'i':
        return b.load(addr, ty=int_ir_ty, op='loadsw')
    if fmt == 'I':
        return b.load(addr, ty=int_ir_ty, op='loaduw')
    # 'q' | 'raw_i'
    return b.load(addr, ty=Ty.L)


def _emit_store_by_fmt(mir: MirEmitter, val: MirValue, addr: MirValue, fmt: str) -> None:
    b = mir.b
    if fmt in ('d', 'raw_d'):
        b.store(val, addr, ty=Ty.D)
    elif fmt == 'f':
        b.store(b.truncd(val), addr, ty=Ty.S, op='stores')
    elif fmt in ('B', 'ba'):
        b.store(val, addr, ty=Ty.W, op='storeb')
    elif fmt in ('h', 'H'):
        b.store(val, addr, ty=Ty.W, op='storeh')
    elif fmt in ('i', 'I'):
        b.store(val, addr, ty=Ty.W)
    else:  # 'q' | 'raw_i'
        b.store(val, addr, ty=Ty.L)


def _emit_int_const(val: int, ir_ty: Ty) -> ScalarConst:
    if ir_ty is Ty.W:
        return ScalarConst(val & 0xFFFFFFFF)
    return ScalarConst(val)


def _widen_to_i64(mir: MirEmitter, val: MirValue, info: _IntInfo | None, ir_ty: Ty) -> MirValue:
    if ir_ty is Ty.L:
        return val
    b = mir.b
    if info is not None and info.is_nonneg():
        return b.extuw(val)
    d = b.tmp()
    b.emit(Conv(d, Ty.L, 'extsw', val))
    return d


def _emit_inner_body_ops(  # noqa: C901, PLR0912, PLR0915
        mir: MirEmitter,
        sm: StripMinedLoop,
        var: _LoopVariant,
        idx_val: MirValue,
        base_ptrs: dict[tuple[ta.Any, int], MirValue],
        inv_w: dict[Value, MirValue],
        red_in: dict[Op, MirValue] | None,
        *,
        emit_stores: bool,
        only_ops: frozenset[Op] | None = None,
) -> tuple[dict[Value, MirValue], dict[Op, MirValue]]:
    """
    Emit `sm.body_ops` at index `idx_val` into the current MIR block(s).
    - `emit_stores=False`: skip stores and reductions (used for `last_val` recomputation in `sm_after` and pre-scan).
    - `only_ops`: when set, emit only the ops in `only_ops` (used for `FloatSqrt` chunk pre-scan).
    """

    b = mir.b
    ir_ty = var.int_ir_ty
    vals: dict[Value, MirValue] = {}
    red_out: dict[Op, MirValue] = {}

    def get_flt(v: Value) -> MirValue:
        if v in vals:
            return vals[v]
        return mir.val(v)

    def get_int(v: Value) -> MirValue:
        if v in vals:
            return vals[v]
        if isinstance(v, ConstInt):
            return _emit_int_const(v.value, ir_ty)
        if ir_ty is Ty.W and v in inv_w:
            return inv_w[v]
        return mir.val(v)

    def elem_addr(bk: ta.Any, off: int, fmt: str) -> MirValue:
        base = base_ptrs[(bk, off * _FMT_BYTES[fmt])]
        shift = _FMT_SHIFT[fmt]
        if shift == 0:
            return b.add(base, idx_val, ty=Ty.L)
        return b.add(base, b.shl(idx_val, shift, ty=Ty.L), ty=Ty.L)

    for op in sm.body_ops:
        if op in sm.skip_ops:
            continue
        if only_ops is not None and op not in only_ops:
            continue

        if op in var.red_ops:
            if not emit_stores or red_in is None:
                continue
            pp = next(p for p in var.phi_plans if p.red_op is op)
            acc = red_in[op]
            rrhs = check.not_none(pp.red_rhs)
            if pp.is_float:
                red_out[op] = b.add(acc, get_flt(rrhs), ty=Ty.D)
            elif pp.red_kind == 'add_wrap':
                sum_w = b.add(acc, get_int(rrhs), ty=Ty.W)
                if pp.red_mask == 0xFF:
                    d = b.tmp()
                    b.emit(Conv(d, Ty.W, 'extub', sum_w))
                    red_out[op] = d
                elif pp.red_mask == 0xFFFF:
                    d = b.tmp()
                    b.emit(Conv(d, Ty.W, 'extuh', sum_w))
                    red_out[op] = d
                else:
                    red_out[op] = sum_w
            elif pp.red_kind == 'add_widen':
                red_out[op] = b.add(acc, get_int(rrhs), ty=pp.red_ty)
            elif pp.red_kind == 'sub_widen':
                red_out[op] = b.add(acc, get_int(rrhs), ty=pp.red_ty)  # sum rhs, subtract chunk sum in sm_after
            elif pp.red_kind == 'and':
                red_out[op] = b.and_(acc, get_int(rrhs), ty=pp.red_ty)
            elif pp.red_kind == 'or':
                red_out[op] = b.or_(acc, get_int(rrhs), ty=pp.red_ty)
            else:  # 'xor'
                red_out[op] = b.xor(acc, get_int(rrhs), ty=pp.red_ty)
            continue

        # Iterator-yielded loads (`RangeIdx` / `FloatIterVal` / `ZipVal`).
        if op in var.iter_op_fmts:
            bk, fmt = var.iter_op_fmts[op]
            vals[op] = _emit_load_by_fmt(mir, elem_addr(bk, 0, fmt), fmt, ir_ty)
            continue

        # Indexed loads.
        if isinstance(op, (ArrayDoubleItem, ArrayIntItem, ByteArrayItem, BytesItem, IntListItem)):
            bk, off, fmt = sm.op_mem_info[op]
            vals[op] = _emit_load_by_fmt(mir, elem_addr(bk, off, fmt), fmt, ir_ty)
            continue

        # Indexed stores.
        if isinstance(op, (StoreArrayDouble, StoreArrayInt, StoreByteArrayItem, IntListStore)):
            if emit_stores:
                bk, off, fmt = sm.op_mem_info[op]
                src = get_flt(op.args[2]) if fmt in ('d', 'f', 'raw_d') else get_int(op.args[2])
                _emit_store_by_fmt(mir, src, elem_addr(bk, off, fmt), fmt)
            continue

        # Float ops.
        if isinstance(op, FloatBinary):
            lhs, rhs = get_flt(op.args[0]), get_flt(op.args[1])
            if op.op == 'add':
                vals[op] = b.add(lhs, rhs, ty=Ty.D)
            elif op.op == 'sub':
                vals[op] = b.sub(lhs, rhs, ty=Ty.D)
            elif op.op == 'mul':
                vals[op] = b.mul(lhs, rhs, ty=Ty.D)
            else:  # 'div'
                vals[op] = b.div(lhs, rhs, ty=Ty.D)
            continue

        if isinstance(op, FloatNeg):
            d = b.tmp()
            b.emit(Conv(d, Ty.D, 'neg', get_flt(op.args[0])))
            vals[op] = d
            continue

        if isinstance(op, FloatAbs):
            vals[op] = b.from_bits(b.and_(b.bits(get_flt(op.args[0])), ScalarConst(0x7FFF_FFFF_FFFF_FFFF), ty=Ty.L))
            continue

        if isinstance(op, FloatSqrt):
            vals[op] = b.sqrtd(get_flt(op.args[0]))
            continue

        if isinstance(op, IntToFloat):
            if ir_ty is Ty.W:
                d = b.tmp()
                b.emit(Conv(d, Ty.D, 'swtof', get_int(op.args[0])))
                vals[op] = d
            else:
                vals[op] = b.sltof(get_int(op.args[0]))
            continue

        # Integer ops.
        if isinstance(op, ConstInt):
            vals[op] = _emit_int_const(op.value, ir_ty)
            continue

        if isinstance(op, IntAbs):
            xv = get_int(op.args[0])
            sh_bits = 31 if ir_ty is Ty.W else 63
            mask = b.sar(xv, ScalarConst(sh_bits), ty=ir_ty)
            vals[op] = b.sub(b.xor(xv, mask, ty=ir_ty), mask, ty=ir_ty)
            continue

        if isinstance(op, IntWideChain):
            cur = get_int(op.args[0])
            steps = op.steps[:-1] if op.mode == 'wrap_u64' else op.steps
            for si, (s_op, s_idx, rev, cval) in enumerate(steps):
                rhs = get_int(op.args[s_idx]) if s_idx >= 0 else _emit_int_const(check.not_none(cval), ir_ty)
                if s_op == 'add':
                    cur = b.add(cur, rhs, ty=ir_ty)
                elif s_op == 'sub':
                    cur = b.sub(rhs, cur, ty=ir_ty) if rev else b.sub(cur, rhs, ty=ir_ty)
                elif s_op == 'mul':
                    cur = b.mul(cur, rhs, ty=ir_ty)
                elif s_op == 'lshift':
                    sh_c = check.not_none(cval)
                    if sh_c > 0:
                        cur = b.shl(cur, ScalarConst(sh_c), ty=ir_ty)
                elif s_op == 'rshift':
                    sh_c = check.not_none(cval)
                    if sh_c > 0:
                        if var.wide_step_unsigned.get((op, si), False):
                            cur = b.shr(cur, ScalarConst(sh_c), ty=ir_ty)
                        else:
                            cur = b.sar(cur, ScalarConst(sh_c), ty=ir_ty)
                elif s_op == 'and':
                    cur = b.and_(cur, rhs, ty=ir_ty)
                elif s_op == 'or':
                    cur = b.or_(cur, rhs, ty=ir_ty)
                else:  # 'xor'
                    cur = b.xor(cur, rhs, ty=ir_ty)
            if op.mode == 'wrap_u64':
                last_c = check.not_none(op.steps[-1][3])
                full_mask = _U32_MAX if ir_ty is Ty.W else -1
                if last_c != full_mask and op not in var.skip_mask_ops:
                    cur = b.and_(cur, _emit_int_const(last_c, ir_ty), ty=ir_ty)
            vals[op] = cur
            continue

        if isinstance(op, IntBinary):
            a0, a1 = op.args[0], op.args[1]
            lhs, rhs = get_int(a0), get_int(a1)
            if op.op == 'add':
                vals[op] = b.add(lhs, rhs, ty=ir_ty)
            elif op.op == 'sub':
                vals[op] = b.sub(lhs, rhs, ty=ir_ty)
            elif op.op == 'mul':
                vals[op] = b.mul(lhs, rhs, ty=ir_ty)
            elif op.op == 'and':
                vals[op] = b.and_(lhs, rhs, ty=ir_ty)
            elif op.op == 'or':
                vals[op] = b.or_(lhs, rhs, ty=ir_ty)
            elif op.op == 'xor':
                vals[op] = b.xor(lhs, rhs, ty=ir_ty)
            elif op.op == 'lshift':
                sh = ta.cast(ConstInt, a1).value
                vals[op] = b.shl(lhs, ScalarConst(sh), ty=ir_ty) if sh > 0 else lhs
            elif op.op == 'rshift':
                sh = ta.cast(ConstInt, a1).value
                if sh == 0:
                    vals[op] = lhs
                else:
                    info0 = var.int_infos.get(a0)
                    use_shr = ir_ty is Ty.W and (info0 is not None and info0.is_nonneg())
                    vals[op] = (
                        b.shr(lhs, ScalarConst(sh), ty=ir_ty)
                        if use_shr else
                        b.sar(lhs, ScalarConst(sh), ty=ir_ty)
                    )
            elif op.op in ('min', 'max'):
                out_info = var.int_infos[op]
                if ir_ty is Ty.W:
                    use_u = out_info.needs_unsigned_w() or (
                        out_info.is_nonneg() and (
                            (a0 in var.int_infos and var.int_infos[a0].needs_unsigned_w()) or
                            (a1 in var.int_infos and var.int_infos[a1].needs_unsigned_w())
                        )
                    )
                    if use_u:
                        cmp_op = 'cultw' if op.op == 'min' else 'cugtw'
                    else:
                        cmp_op = 'csltw' if op.op == 'min' else 'csgtw'
                else:
                    cmp_op = 'csltl' if op.op == 'min' else 'csgtl'
                take_r, take_l, done = mir.cont(), mir.cont(), mir.cont()
                b.jnz(b.cmp(cmp_op, rhs, lhs, ty=Ty.W), take_r, take_l)
                b.block(take_r)
                b.jmp(done)
                b.block(take_l)
                b.jmp(done)
                b.block(done)
                out_mm = b.tmp()
                b.emit(MirPhi(out_mm, ir_ty, ((take_r, rhs), (take_l, lhs))))
                vals[op] = out_mm

    return vals, red_out


def _emit_unlock_temp_arrs(
        lo: LowerRuleCtx,
        sm: StripMinedLoop,
        count: int,
        *,
        cold: bool = False,
) -> None:
    """Release `sm.temp_lock_arrs[:count]` conditionally based on `sm.did_lock_homes`."""

    mir = lo.mir
    b = mir.b
    for j in range(count - 1, -1, -1):
        did = b.load(sm.did_lock_homes[j], ty=Ty.W)
        do_rel, slow_rel, nxt = mir.cont(cold=cold), mir.cont(cold=True), mir.cont(cold=cold)
        b.jnz(did, do_rel, nxt)
        b.block(do_rel, cold=cold)
        maddr = b.add(mir.obj(sm.temp_lock_arrs[j]), LL['ob_mutex_offset'], ty=Ty.L)
        b.jnz(b.casb(maddr, 1, 0), nxt, slow_rel)
        b.block(slow_rel, cold=True)
        b.call(lo.assets.helper('PyMutex_Unlock'), [(Ty.L, maddr)], ty=None)
        b.jmp(nxt)
        b.block(nxt, cold=cold)


def _emit_range_check_l(mir: MirEmitter, iv_m: MirValue, lo_v: int, hi_v: int, ok_lbl: str, fail_lbl: str) -> None:
    b = mir.b
    span = hi_v - lo_v + 1
    if lo_v == 0:
        b.jnz(b.cmp('cultl', iv_m, ScalarConst(span), ty=Ty.W), ok_lbl, fail_lbl)
    else:
        shifted = b.sub(iv_m, ScalarConst(lo_v), ty=Ty.L)
        b.jnz(b.cmp('cultl', shifted, ScalarConst(span), ty=Ty.W), ok_lbl, fail_lbl)


def _emit_buf_base_and_len(
        mir: MirEmitter,
        ba: _BufAccess,
) -> tuple[MirValue, MirValue]:
    b = mir.b
    if ba.kind == 'abuf':
        return mir.val(ba.val), mir.val(check.not_none(ba.alen))
    if ba.kind == 'bytes':
        obj = mir.obj(ba.val)
        return (
            b.add(obj, LL['bytes_sval_offset'], ty=Ty.L),
            b.load(b.add(obj, OBJ.var_size_offset), ty=Ty.L),
        )
    if ba.kind == 'raw_list':
        hdr = mir.val(ba.val)
        return (
            b.load(hdr, ty=Ty.L),
            b.load(b.add(hdr, 8), ty=Ty.L),
        )
    # 'iter_arr' (caller holds temporary mutex lock!)
    obj = mir.obj(ba.val)
    return (
        b.load(b.add(obj, ARR.ob_item_offset), ty=Ty.L),
        b.load(b.add(obj, ARR.ob_size_offset), ty=Ty.L),
    )


def emit_strip_mined_loop(lo: LowerRuleCtx, sm: StripMinedLoop) -> None:  # noqa: C901, PLR0912, PLR0915
    """Emit `sm_guard`, `sm_outer`, `sm_pre`, `sm_inner`, and `sm_after` immediately after `sm.pre` jumps."""

    mir = lo.mir
    b = mir.b
    vi = mir.viter
    ok_home = check.not_none(sm.ok_home)
    hdr_lbl = mir.label(sm.hdr)

    prev_in_loop = b.in_loop
    b.in_loop = False

    fail_lbl = mir.cont(cold=True)
    pass_lbl = mir.cont()

    # 1. `sm_guard`: one-time preheader checks (invariant float/int guards + static range bounds).
    b.heading('hir StripMineGuard')
    b.block(sm.guard_lbl)

    if sm.driver_kind == 'range':
        vri = ta.cast(VirtualRangeIter, sm.viter)
        cur_home = vi.range_cur[vri]
        rem_home = vi.range_rem[vri]
        rem0 = b.load(rem_home, ty=Ty.L)
        chk_max = mir.cont()
        b.jnz(b.cmp('csgtl', rem0, ScalarConst(1), ty=Ty.W), chk_max, fail_lbl)
        b.block(chk_max)
        # Cap `rem0` so `cur0 + rem0 + max_off` never overflows 64-bit signed arithmetic.
        chk_cur = mir.cont()
        b.jnz(b.cmp('cultl', rem0, ScalarConst(1 << 56), ty=Ty.W), chk_cur, fail_lbl)
        b.block(chk_cur)
        cur0 = b.load(cur_home, ty=Ty.L)
        end0 = b.add(cur0, rem0, ty=Ty.L)

        # Static bounds checks for all non-temp-locked buffers (`abuf`, `bytes`, `raw_list`).
        for ba in sm.bufs.values():
            if ba.kind == 'iter_arr':
                continue
            _, blen = _emit_buf_base_and_len(mir, ba)
            chk_hi = mir.cont()
            min_cur = -ba.min_off if ba.min_off < 0 else 0
            b.jnz(b.cmp('csgel', cur0, ScalarConst(min_cur), ty=Ty.W), chk_hi, fail_lbl)
            b.block(chk_hi)
            hi_end = b.add(end0, ScalarConst(ba.max_off), ty=Ty.L) if ba.max_off != 0 else end0
            nxt = mir.cont()
            b.jnz(b.cmp('culel', hi_end, blen, ty=Ty.W), nxt, fail_lbl)
            b.block(nxt)

    # Check guards common to all variants when there's a single variant (multiple variants check in their own pre).
    if len(sm.variants) == 1:
        v0 = sm.variants[0]
        for fv in v0.nonzero_floats:
            nxt = mir.cont()
            abs_bits = b.and_(b.bits(mir.val(fv)), ScalarConst(0x7FFF_FFFF_FFFF_FFFF), ty=Ty.L)
            b.jnz(b.cmp('cnel', abs_bits, ScalarConst(0), ty=Ty.W), nxt, fail_lbl)
            b.block(nxt)
        for iv, glo, ghi in v0.int_range_guards:
            nxt = mir.cont()
            _emit_range_check_l(mir, mir.val(iv), glo, ghi, nxt, fail_lbl)
            b.block(nxt)

    b.jmp(pass_lbl)

    b.block(fail_lbl, cold=True)
    b.store(ScalarConst(0), ok_home, ty=Ty.W)
    b.jmp(hdr_lbl)

    b.block(pass_lbl)
    b.store(ScalarConst(1), ok_home, ty=Ty.W)
    b.jmp(sm.outer_lbl)

    # 2. `sm_outer`: acquire temporary iterator mutex locks (if any), compute `chunk`, dispatch variant.
    b.heading('hir StripMineOuter')
    b.block(sm.outer_lbl)

    unlock_abort_lbl = mir.cont(cold=True) if sm.temp_lock_arrs else hdr_lbl

    # Acquire temporary non-blocking mutex locks for unlocked `array.array`s (`VirtualSeqIter`/`VirtualZipIter`/SoA).
    if sm.temp_lock_arrs:
        n_tl = len(sm.temp_lock_arrs)
        for j in range(n_tl):
            obj_j = mir.obj(sm.temp_lock_arrs[j])
            skip_lock_lbl = mir.cont()
            try_cas_lbl = mir.cont()
            done_j = mir.cont()
            # Skip locking if `obj_j` aliases an already-locked `ArrayBuf` array or an earlier temp-lock array.
            for la in sm.locked_arrs:
                nxt_c = mir.cont()
                b.jnz(b.cmp('ceql', obj_j, mir.obj(la), ty=Ty.W), skip_lock_lbl, nxt_c)
                b.block(nxt_c)
            for m in range(j):
                nxt_c = mir.cont()
                b.jnz(b.cmp('ceql', obj_j, mir.obj(sm.temp_lock_arrs[m]), ty=Ty.W), skip_lock_lbl, nxt_c)
                b.block(nxt_c)
            b.jmp(try_cas_lbl)

            b.block(try_cas_lbl)
            maddr = b.add(obj_j, LL['ob_mutex_offset'], ty=Ty.L)
            cas_ok = mir.cont()
            cas_fail = mir.cont(cold=True) if j > 0 else hdr_lbl
            b.jnz(b.casb(maddr, 0, 1), cas_ok, cas_fail)
            if j > 0:
                b.block(cas_fail, cold=True)
                _emit_unlock_temp_arrs(lo, sm, j, cold=True)
                b.jmp(hdr_lbl)
            b.block(cas_ok)
            b.store(ScalarConst(1), sm.did_lock_homes[j], ty=Ty.W)
            b.jmp(done_j)

            b.block(skip_lock_lbl)
            b.store(ScalarConst(0), sm.did_lock_homes[j], ty=Ty.W)
            b.jmp(done_j)

            b.block(done_j)

    # Load live base pointers and lengths for all buffers (reloaded per chunk for unlocked arrays & RawLists).
    live_bases: dict[ta.Any, MirValue] = {}
    live_lens: dict[ta.Any, MirValue] = {}
    for bk, ba in sm.bufs.items():
        base_v, len_v = _emit_buf_base_and_len(mir, ba)
        live_bases[bk] = base_v
        live_lens[bk] = len_v

    # Compute `(cur, rem)` and validate bounds for `iter_arr` / `seq` / `zip`.
    if sm.driver_kind == 'range':
        vri = ta.cast(VirtualRangeIter, sm.viter)
        cur_home = vi.range_cur[vri]
        rem_home = vi.range_rem[vri]
        rem = b.load(rem_home, ty=Ty.L)
        cur = b.load(cur_home, ty=Ty.L)
        chk_rem = mir.cont()
        b.jnz(b.cmp('csgtl', rem, ScalarConst(1), ty=Ty.W), chk_rem, unlock_abort_lbl)
        b.block(chk_rem)
        # Re-check dynamic lengths of any unlocked `iter_arr` length guards (e.g. unlocked SoA col-0).
        end_cur = b.add(cur, rem, ty=Ty.L)
        for bk, ba in sm.bufs.items():
            if ba.kind != 'iter_arr':
                continue
            chk_hi = mir.cont()
            min_cur = -ba.min_off if ba.min_off < 0 else 0
            b.jnz(b.cmp('csgel', cur, ScalarConst(min_cur), ty=Ty.W), chk_hi, unlock_abort_lbl)
            b.block(chk_hi)
            hi_end = b.add(end_cur, ScalarConst(ba.max_off), ty=Ty.L) if ba.max_off != 0 else end_cur
            nxt = mir.cont()
            b.jnz(b.cmp('culel', hi_end, live_lens[bk], ty=Ty.W), nxt, unlock_abort_lbl)
            b.block(nxt)
    else:
        idx_home = vi.idx[ta.cast(VirtualSeqIter | VirtualZipIter, sm.viter)]
        cur = b.load(idx_home, ty=Ty.L)
        chk_nn = mir.cont()
        b.jnz(b.cmp('csgel', cur, ScalarConst(0), ty=Ty.W), chk_nn, unlock_abort_lbl)
        b.block(chk_nn)
        # Compute `min_len` across all iterator sequences.
        min_len: MirValue = live_lens[sm.iter_len_bufs[0].key]
        for ba in sm.iter_len_bufs[1:]:
            bl = live_lens[ba.key]
            take_b, take_a, done_m = mir.cont(), mir.cont(), mir.cont()
            b.jnz(b.cmp('cultl', bl, min_len, ty=Ty.W), take_b, take_a)
            b.block(take_b)
            b.jmp(done_m)
            b.block(take_a)
            b.jmp(done_m)
            b.block(done_m)
            mn = b.tmp()
            b.emit(MirPhi(mn, Ty.L, ((take_b, bl), (take_a, min_len))))
            min_len = mn
        rem = b.sub(min_len, cur, ty=Ty.L)
        chk_rem = mir.cont()
        b.jnz(b.cmp('csgtl', rem, ScalarConst(1), ty=Ty.W), chk_rem, unlock_abort_lbl)
        b.block(chk_rem)
        # Also validate any extra indexed buffers (if any) against `min_len`.
        for bk, ba in sm.bufs.items():
            if ba in sm.iter_len_bufs:
                continue
            hi_end_seq: MirValue = b.add(min_len, ScalarConst(ba.max_off), ty=Ty.L) if ba.max_off != 0 else min_len
            nxt = mir.cont()
            b.jnz(b.cmp('culel', hi_end_seq, live_lens[bk], ty=Ty.W), nxt, unlock_abort_lbl)
            b.block(nxt)

    # Compute `chunk = min(rem - 1, STRIP_CHUNK)` and `chunk_end = cur + chunk`.
    avail = b.sub(rem, ScalarConst(1), ty=Ty.L)
    take_strip, take_avail, chunk_ready = mir.cont(), mir.cont(), mir.cont()
    b.jnz(b.cmp('csgtl', avail, ScalarConst(STRIP_CHUNK), ty=Ty.W), take_strip, take_avail)
    b.block(take_strip)
    c_strip = b.copy(ScalarConst(STRIP_CHUNK), ty=Ty.L)
    b.jmp(chunk_ready)
    b.block(take_avail)
    b.jmp(chunk_ready)
    b.block(chunk_ready)
    chunk = b.tmp()
    b.emit(MirPhi(chunk, Ty.L, ((take_strip, c_strip), (take_avail, avail))))
    chunk_end = b.add(cur, chunk, ty=Ty.L)

    # Load runtime typecodes for any unlocked `array.array`s referenced by variant dispatch.
    loaded_tcs: dict[Value, MirValue] = {}
    for var in sm.variants:
        for arr_v, _tc_ch in var.tc_reqs:
            if arr_v not in loaded_tcs:
                aobj = mir.obj(arr_v)
                descr = b.load(b.add(aobj, ARR.ob_descr_offset), ty=Ty.L)
                loaded_tcs[arr_v] = b.load(b.add(descr, ARR.descr_typecode_offset), ty=Ty.W, op='loadub')

    # Dispatch to the matching variant's `sm_pre_v`.
    var_pre_lbls = [mir.cont() for _ in sm.variants]
    if len(sm.variants) == 1 and not sm.variants[0].tc_reqs:
        b.jmp(var_pre_lbls[0])
    else:
        for vi_idx, var in enumerate(sm.variants):
            nxt_var = mir.cont() if vi_idx + 1 < len(sm.variants) else unlock_abort_lbl
            for arr_v, tc_ch in var.tc_reqs:
                ok_tc = mir.cont()
                b.jnz(b.cmp('ceqw', loaded_tcs[arr_v], ScalarConst(ord(tc_ch)), ty=Ty.W), ok_tc, nxt_var)
                b.block(ok_tc)
            b.jmp(var_pre_lbls[vi_idx])
            if vi_idx + 1 < len(sm.variants):
                b.block(nxt_var)

    # Emit each variant (`sm_pre_v` -> optional `FloatSqrt` pre-scan -> `sm_inner_v` -> `sm_after_v`).
    for vi_idx, var in enumerate(sm.variants):
        b.in_loop = False
        b.block(var_pre_lbls[vi_idx])

        # Variant-specific invariant checks (when >1 variant) + disjointness + widening reduction headroom checks.
        if len(sm.variants) > 1:
            for fv in var.nonzero_floats:
                nxt = mir.cont()
                abs_bits = b.and_(b.bits(mir.val(fv)), ScalarConst(0x7FFF_FFFF_FFFF_FFFF), ty=Ty.L)
                b.jnz(b.cmp('cnel', abs_bits, ScalarConst(0), ty=Ty.W), nxt, unlock_abort_lbl)
                b.block(nxt)
            for iv, glo, ghi in var.int_range_guards:
                nxt = mir.cont()
                _emit_range_check_l(mir, mir.val(iv), glo, ghi, nxt, unlock_abort_lbl)
                b.block(nxt)

        for bk0, bk1 in var.disjoint_bufs:
            nxt = mir.cont()
            b.jnz(b.cmp('cnel', live_bases[bk0], live_bases[bk1], ty=Ty.W), nxt, unlock_abort_lbl)
            b.block(nxt)

        # Load outer reduction accumulators and check s59 headroom BEFORE entering `sm_inner`!
        red_plans = [pp for pp in var.phi_plans if pp.kind == 'reduction']
        outer_accs: dict[Op, MirValue] = {}
        inner_inits: dict[Op, MirValue] = {}
        for pp in red_plans:
            rop = check.not_none(pp.red_op)
            home = mir.homes[pp.phi]
            if pp.is_float:
                oacc = b.load(home, ty=Ty.D)
                outer_accs[rop] = oacc
                inner_inits[rop] = oacc
            else:
                oacc = b.load(home, ty=Ty.L)
                outer_accs[rop] = oacc
                if pp.red_kind in ('add_widen', 'sub_widen'):
                    nxt = mir.cont()
                    _emit_range_check_l(mir, oacc, -pp.red_headroom, pp.red_headroom, nxt, unlock_abort_lbl)
                    b.block(nxt)
                if pp.red_kind == 'and':
                    init_c = _U32_MAX if pp.red_ty is Ty.W else -1
                    inner_inits[rop] = b.copy(ScalarConst(init_c), ty=pp.red_ty)
                else:
                    inner_inits[rop] = b.copy(ScalarConst(0), ty=pp.red_ty)

        # Pre-narrow non-const `Rep.INT` invariants to `Ty.W` once in `sm_pre`.
        inv_w: dict[Value, MirValue] = {}
        if var.int_ir_ty is Ty.W:
            for a in var.inv_int_args:
                inv_w[a] = b.copy(mir.val(a), ty=Ty.W)

        # Hoist constant-offset adjusted base pointers `(bk, byte_off)` once in `sm_pre`.
        base_ptrs: dict[tuple[ta.Any, int], MirValue] = {}
        for bk, bv in live_bases.items():
            base_ptrs[(bk, 0)] = bv
        for op in sm.body_ops:
            if op in sm.skip_ops:
                continue
            if op in sm.op_mem_info:
                bk, off, fmt = sm.op_mem_info[op]
                boff = off * _FMT_BYTES[fmt]
                if (bk, boff) not in base_ptrs:
                    base_ptrs[(bk, boff)] = b.add(live_bases[bk], ScalarConst(boff), ty=Ty.L)

        # Optional `FloatSqrt` chunk pre-scan: checks `any(arg < 0.0)` before mutating any memory!
        if var.sqrt_prescan_ops:
            zero_d = b.from_bits(ScalarConst(0))
            ps_pre_lbl = check.not_none(b.cur_block).label
            ps_hdr = mir.cont()
            ps_done = mir.cont()
            b.jmp(ps_hdr)

            b.in_loop = True
            b.block(ps_hdr)
            ps_mir_blk = check.not_none(b.cur_block)
            ps_i = b.tmp()
            ps_vals, _ = _emit_inner_body_ops(
                mir,
                sm,
                var,
                ps_i,
                base_ptrs,
                inv_w,
                None,
                emit_stores=False,
                only_ops=var.sqrt_prescan_needed,
            )
            for sq_op in var.sqrt_prescan_ops:
                sq_ok = mir.cont()
                arg_v = ps_vals[sq_op.args[0]] if sq_op.args[0] in ps_vals else mir.val(sq_op.args[0])
                b.jnz(b.cmp('cltd', arg_v, zero_d, ty=Ty.W), unlock_abort_lbl, sq_ok)
                b.block(sq_ok)
            ps_next = b.add(ps_i, ScalarConst(1), ty=Ty.L)
            ps_back_lbl = check.not_none(b.cur_block).label
            b.jnz(b.cmp('csltl', ps_next, chunk_end, ty=Ty.W), ps_hdr, ps_done)
            ps_mir_blk.insts.insert(0, MirPhi(ps_i, Ty.L, ((ps_pre_lbl, cur), (ps_back_lbl, ps_next))))

            b.in_loop = False
            b.block(ps_done)

        inner_pre_lbl = check.not_none(b.cur_block).label
        sm_inner = mir.cont()
        sm_after = mir.cont()
        b.jmp(sm_inner)

        # 3. `sm_inner`: pure single-block counted loop over `[cur .. chunk_end - 1]` -> QBE auto-vectorized!
        b.in_loop = True
        b.heading('hir StripMineInner')
        b.block(sm_inner)
        inner_mir_blk = check.not_none(b.cur_block)
        i_val = b.tmp()
        red_in: dict[Op, MirValue] = {}
        for pp in red_plans:
            rop = check.not_none(pp.red_op)
            red_in[rop] = b.tmp()

        _, red_out = _emit_inner_body_ops(mir, sm, var, i_val, base_ptrs, inv_w, red_in, emit_stores=True)
        i_next = b.add(i_val, ScalarConst(1), ty=Ty.L)
        cont_c = b.cmp('csltl', i_next, chunk_end, ty=Ty.W)
        back_lbl = check.not_none(b.cur_block).label
        b.jnz(cont_c, sm_inner, sm_after)

        phi_insts: list[ta.Any] = [MirPhi(i_val, Ty.L, ((inner_pre_lbl, cur), (back_lbl, i_next)))]
        for pp in red_plans:
            rop = check.not_none(pp.red_op)
            phi_insts.append(MirPhi(
                ta.cast(Temp, red_in[rop]),
                pp.red_ty,
                ((inner_pre_lbl, inner_inits[rop]), (back_lbl, red_out[rop])),
            ))
        inner_mir_blk.insts[0:0] = phi_insts

        # 4. `sm_after`: compute `'last_val'` phis (while temp locks are still held!), release temp locks, commit state.
        b.in_loop = False
        b.heading('hir StripMineAfter')
        b.block(sm_after)

        last_idx: MirValue | None = None
        last_val_plans = [pp for pp in var.phi_plans if pp.kind == 'last_val']
        last_vals_computed: dict[Value, MirValue] = {}
        if last_val_plans:
            last_idx = b.sub(chunk_end, ScalarConst(1), ty=Ty.L)
            last_vals_computed, _ = _emit_inner_body_ops(
                mir,
                sm,
                var,
                last_idx,
                base_ptrs,
                inv_w,
                None,
                emit_stores=False,
            )

        if sm.temp_lock_arrs:
            _emit_unlock_temp_arrs(lo, sm, len(sm.temp_lock_arrs), cold=False)

        if sm.driver_kind == 'range':
            vri = ta.cast(VirtualRangeIter, sm.viter)
            b.store(chunk_end, vi.range_cur[vri], ty=Ty.L)
            b.store(b.sub(rem, chunk, ty=Ty.L), vi.range_rem[vri], ty=Ty.L)
        else:
            b.store(chunk_end, vi.idx[ta.cast(VirtualSeqIter | VirtualZipIter, sm.viter)], ty=Ty.L)

        for pp in var.phi_plans:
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
                if pp.is_float:
                    b.store(red_out[rop], home, ty=Ty.D)
                elif pp.red_kind == 'add_wrap':
                    sum_w = b.add(outer_accs[rop], red_out[rop], ty=Ty.W)
                    if pp.red_mask != _U32_MAX:
                        sum_w = b.and_(sum_w, ScalarConst(pp.red_mask), ty=Ty.W)
                    b.store(b.extuw(sum_w), home, ty=Ty.L)
                elif pp.red_kind in ('add_widen', 'sub_widen'):
                    chunk_sum = _widen_to_i64(mir, red_out[rop], pp.red_info, pp.red_ty)
                    folded = (
                        b.add(outer_accs[rop], chunk_sum, ty=Ty.L)
                        if pp.red_kind == 'add_widen' else
                        b.sub(outer_accs[rop], chunk_sum, ty=Ty.L)
                    )
                    b.store(folded, home, ty=Ty.L)
                else:
                    fold = _widen_to_i64(mir, red_out[rop], pp.red_info, pp.red_ty)
                    if pp.red_kind == 'and':
                        folded = b.and_(outer_accs[rop], fold, ty=Ty.L)
                    elif pp.red_kind == 'or':
                        folded = b.or_(outer_accs[rop], fold, ty=Ty.L)
                    else:  # 'xor'
                        folded = b.xor(outer_accs[rop], fold, ty=Ty.L)
                    b.store(folded, home, ty=Ty.L)
            elif pp.kind == 'last_val':
                lv_hir = check.not_none(pp.back_val)
                if pp.is_float:
                    b.store(last_vals_computed[lv_hir], home, ty=Ty.D)
                else:
                    b.store(
                        _widen_to_i64(mir, last_vals_computed[lv_hir], pp.back_info, var.int_ir_ty),
                        home,
                        ty=Ty.L,
                    )

        b.jmp(hdr_lbl)

    if sm.temp_lock_arrs:
        b.in_loop = False
        b.block(unlock_abort_lbl, cold=True)
        _emit_unlock_temp_arrs(lo, sm, len(sm.temp_lock_arrs), cold=True)
        b.jmp(hdr_lbl)

    b.in_loop = prev_in_loop
