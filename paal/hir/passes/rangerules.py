"""
Typed, composable integer-interval transfer rules for `AnalyzeIntRanges`.

Each op family's interval transfer function and range-driven check-elision mutation is declared via Layer 2C
`RuleBuilder` rules grouped into `consts`, `structs`, `box`, `loops`, `arith`, and `stores`, then compiled into a
single clean-heap `CompiledMatcher`. Completely injector-oblivious: `AnalyzeIntRanges` accepts any custom `RuleSet`
or `CompiledMatcher` via its constructor.
"""
import enum
import typing as ta

from ... import _rt
from ..ir.graphs import Block
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.ops import MEMBER_STORE_LEAVES
from ..ir.ops import ArrayAppendInt
from ..ir.ops import ArrayIntItem
from ..ir.ops import ArrayLen
from ..ir.ops import BisectInt
from ..ir.ops import BoolToInt
from ..ir.ops import BoxInt
from ..ir.ops import BuildIntList
from ..ir.ops import ByteArrayItem
from ..ir.ops import BytesItem
from ..ir.ops import BytesSliceToInt
from ..ir.ops import BytesToInt
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstInt
from ..ir.ops import EnumIdx
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntBitCount
from ..ir.ops import IntBitLength
from ..ir.ops import IntCompare
from ..ir.ops import IntListItem
from ..ir.ops import IntListLen
from ..ir.ops import IntListPop
from ..ir.ops import IntListReduce
from ..ir.ops import IntListStore
from ..ir.ops import IntMask
from ..ir.ops import IntWideChain
from ..ir.ops import Item
from ..ir.ops import Length
from ..ir.ops import LoadMember
from ..ir.ops import MaterializeLocal
from ..ir.ops import Op
from ..ir.ops import Ord
from ..ir.ops import RangeIdx
from ..ir.ops import StoreArrayInt
from ..ir.ops import StoreByteArrayItem
from ..ir.ops import StoreMember
from ..ir.ops import StrOrdItem
from ..ir.ops import StructCheckOffset
from ..ir.ops import StructPack
from ..ir.ops import StructPackInto
from ..ir.ops import StructUnpackByteArray
from ..ir.ops import StructUnpackBytes
from ..ir.ops import TupleFloatItem
from ..ir.ops import TupleIntItem
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualZipIter
from ..ir.ops import ZipVal
from ..ir.ops import is_raw_float_list_val
from ..ir.ops import is_raw_int_list_val
from ..ir.reps import Rep
from ..ir.values import Value
from ..matching import AttrEq
from ..matching import AttrIn
from ..matching import CompiledMatcher
from ..matching import RepIs
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher


##


IntRange: ta.TypeAlias = tuple[int, int]

S59_MIN = -(1 << 59)
S59_MAX = (1 << 59) - 1

TOP_RANGE: IntRange = (S59_MIN, S59_MAX)

LENGTH_MAX: int = _rt.get_long_layout()['compact_value_limit'] - 1

MEMBER_RANGES: ta.Mapping[str, IntRange] = frozendict({
    'i8': (-128, 127),
    'u8': (0, 255),
    'i16': (-32768, 32767),
    'u16': (0, 65535),
    'i32': (-(1 << 31), (1 << 31) - 1),
    'u32': (0, (1 << 32) - 1),
    'u64': (0, S59_MAX),
    'i64': TOP_RANGE,
})

_MEMBER_STORE_KINDS: tuple[str, ...] = tuple(sorted(MEMBER_STORE_LEAVES))


def clamp_range(lo: int, hi: int) -> IntRange:
    lo = S59_MIN if lo < S59_MIN else (S59_MAX if lo > S59_MAX else lo)
    hi = S59_MIN if hi < S59_MIN else (S59_MAX if hi > S59_MAX else hi)
    return (lo, hi) if lo <= hi else TOP_RANGE


def is_pow2(n: int) -> bool:
    return n > 0 and (n & (n - 1)) == 0


def val_fits_mask(lo: int, hi: int) -> int:
    fits = 0
    if 0 <= lo and hi <= 255:
        fits |= 1
    if 0 <= lo and hi <= 0xFFFFFFFF:
        fits |= 2
    if -(1 << 31) <= lo and hi <= (1 << 31) - 1:
        fits |= 4
    if 0 <= lo and hi <= 65535:
        fits |= 8
    if -32768 <= lo and hi <= 32767:
        fits |= 16
    return fits


def eval_compare(cond: str, a: Value, ar: IntRange, b: Value, br: IntRange) -> bool | None:
    if a is b:
        return cond in ('eq', 'le', 'ge')
    alo, ahi = ar
    blo, bhi = br
    if cond == 'lt':
        if ahi < blo:
            return True
        if alo >= bhi:
            return False
    elif cond == 'le':
        if ahi <= blo:
            return True
        if alo > bhi:
            return False
    elif cond == 'gt':
        if alo > bhi:
            return True
        if ahi <= blo:
            return False
    elif cond == 'ge':
        if alo >= bhi:
            return True
        if ahi < blo:
            return False
    elif cond == 'eq':
        if alo == ahi == blo == bhi:
            return True
        if ahi < blo or bhi < alo:
            return False
    elif cond == 'ne':
        if alo == ahi == blo == bhi:
            return False
        if ahi < blo or bhi < alo:
            return True
    return None


def eval_int_binary(
        op: IntBinary,
        ar: IntRange,
        br: IntRange,
) -> tuple[IntRange, bool]:
    """Return `(interval, is_safe_unchecked)` for `IntBinary`."""

    kind = op.op
    alo, ahi = ar
    blo, bhi = br

    if kind == 'add':
        rlo, rhi = alo + blo, ahi + bhi
        safe = S59_MIN <= rlo and rhi <= S59_MAX
        return clamp_range(rlo, rhi), safe

    if kind == 'sub':
        rlo, rhi = alo - bhi, ahi - blo
        safe = S59_MIN <= rlo and rhi <= S59_MAX
        return clamp_range(rlo, rhi), safe

    if kind == 'mul':
        c0 = alo * blo
        c1 = alo * bhi
        c2 = ahi * blo
        c3 = ahi * bhi
        rlo = min(c0, c1, c2, c3)
        rhi = max(c0, c1, c2, c3)
        safe = S59_MIN <= rlo and rhi <= S59_MAX
        return clamp_range(rlo, rhi), safe

    if kind == 'min':
        return (min(alo, blo), min(ahi, bhi)), True

    if kind == 'max':
        return (max(alo, blo), max(ahi, bhi)), True

    if kind == 'and':
        if blo >= 0 and alo >= 0:
            hi_b = bhi if blo == bhi else (1 << bhi.bit_length()) - 1
            hi_a = ahi if alo == ahi else (1 << ahi.bit_length()) - 1
            return (0, min(S59_MAX, hi_a, hi_b)), True
        if blo >= 0:
            hi_b = bhi if blo == bhi else (1 << bhi.bit_length()) - 1
            return (0, min(S59_MAX, hi_b)), True
        if alo >= 0:
            hi_a = ahi if alo == ahi else (1 << ahi.bit_length()) - 1
            return (0, min(S59_MAX, hi_a)), True
        return TOP_RANGE, True

    if kind == 'or':
        if alo >= 0 and blo >= 0:
            bits = max(ahi.bit_length(), bhi.bit_length())
            return (max(alo, blo), min(S59_MAX, (1 << bits) - 1)), True
        return TOP_RANGE, True

    if kind == 'xor':
        if alo >= 0 and blo >= 0:
            bits = max(ahi.bit_length(), bhi.bit_length())
            return (0, min(S59_MAX, (1 << bits) - 1)), True
        return TOP_RANGE, True

    if kind == 'rshift':
        if 0 <= blo and bhi < 64:
            rlo = (alo >> blo) if alo < 0 else (alo >> bhi)
            rhi = (ahi >> bhi) if ahi < 0 else (ahi >> blo)
            return clamp_range(rlo, rhi), True
        return TOP_RANGE, False

    if kind == 'lshift':
        if 0 <= blo and bhi < 59:
            rlo = (alo << bhi) if alo < 0 else (alo << blo)
            rhi = (ahi << blo) if ahi < 0 else (ahi << bhi)
            safe = S59_MIN <= rlo and rhi <= S59_MAX
            return clamp_range(rlo, rhi), safe
        return TOP_RANGE, False

    if kind == 'floordiv':
        if blo >= 1:
            rlo = (alo // blo) if alo < 0 else (alo // bhi)
            rhi = (ahi // bhi) if ahi < 0 else (ahi // blo)
            pow2_c = isinstance(op.args[1], ConstInt) and is_pow2(op.args[1].value)
            safe = pow2_c or alo >= 0
            return clamp_range(rlo, rhi), safe
        return TOP_RANGE, False

    if kind == 'mod':
        if blo >= 1:
            rhi = min(ahi, bhi - 1) if alo >= 0 else bhi - 1
            pow2_c = isinstance(op.args[1], ConstInt) and is_pow2(op.args[1].value)
            safe = pow2_c or alo >= 0
            return clamp_range(0, rhi), safe
        return TOP_RANGE, False

    return TOP_RANGE, False


class RangeAction(enum.Enum):
    REPLACED = 'replaced'


REPLACED_OP: ta.Literal[RangeAction.REPLACED] = RangeAction.REPLACED

RangeResult: ta.TypeAlias = IntRange | ta.Literal[RangeAction.REPLACED]


@ta.final
class RangeCtx:
    """Mutable per-pass context updated per block and passed into compiled range rules."""

    __slots__ = (
        'graph',
        'block',
        'cur',
        'def_range',
        'new_ops',
        'repl',
        'sym_lt',
        'sym_ge',
        'sym_gt',
        'sym_le',
        'il_elem_ranges',
        'popped_ils',
        'changed',
    )

    def __init__(
            self,
            graph: Graph,
            block: Block,
            cur: dict[Value, IntRange],
            def_range: dict[Value, IntRange],
            new_ops: list[Op],
            repl: dict[Value, Value],
            sym_lt: dict[Value, set[Value]],
            sym_ge: dict[Value, set[Value]],
            sym_gt: dict[Value, set[Value]],
            sym_le: dict[Value, set[Value]],
            il_elem_ranges: ta.Mapping[Value, IntRange] = (),  # type: ignore[assignment]
            popped_ils: frozenset[Value] = frozenset(),
    ) -> None:
        super().__init__()

        self.graph = graph
        self.block = block
        self.cur = cur
        self.def_range = def_range
        self.new_ops = new_ops
        self.repl = repl
        self.sym_lt = sym_lt
        self.sym_ge = sym_ge
        self.sym_gt = sym_gt
        self.sym_le = sym_le
        self.il_elem_ranges: ta.Mapping[Value, IntRange] = il_elem_ranges or {}
        self.popped_ils = popped_ils
        self.changed = False

    def range_of(self, v: Value) -> IntRange:
        if type(v) is ConstInt:
            val = v.value
            return (val, val)
        r = self.cur.get(v)
        if r is not None:
            return r
        return self.def_range.get(v, TOP_RANGE)


# 1. Constant and bounded-producer range rules


_consts = RuleBuilder[RangeCtx, RangeResult](name='range_consts')


@_consts.on(group='consts')
def _range_const_int(ctx: RangeCtx, op: ConstInt) -> RangeResult:
    v = op.value
    return (v, v)


@_consts.on(group='consts')
def _range_bool_to_int(ctx: RangeCtx, op: BoolToInt) -> RangeResult:
    return (0, 1)


@_consts.on(group='consts')
def _range_length(ctx: RangeCtx, op: Length) -> RangeResult:
    return (0, LENGTH_MAX)


@_consts.on(group='consts')
def _range_nonneg_s59(ctx: RangeCtx, op: ArrayLen | EnumIdx | BisectInt | IntListLen) -> RangeResult:
    return (0, S59_MAX)


@_consts.on(group='consts')
def _range_bit_count(ctx: RangeCtx, op: IntBitCount) -> RangeResult:
    return (0, 59) if op.unboxed else (0, S59_MAX)


@_consts.on(group='consts')
def _range_bit_length(ctx: RangeCtx, op: IntBitLength) -> RangeResult:
    return (0, 60) if op.unboxed else (0, S59_MAX)


@_consts.on(group='consts')
def _range_int_mask(ctx: RangeCtx, op: IntMask) -> RangeResult:
    return (0, op.mask)


@_consts.on(group='consts')
def _range_int_wide_chain(ctx: RangeCtx, op: IntWideChain) -> RangeResult:
    if op.mode == 'exact_i64':
        return TOP_RANGE
    last_op, last_idx, _rev, last_c = op.steps[-1]
    if last_op == 'and':
        if last_idx < 0 and last_c is not None and 0 <= last_c <= S59_MAX:
            return (0, last_c)
        if last_idx >= 0:
            r = ctx.range_of(op.args[last_idx])
            if r[0] >= 0:
                return (0, min(S59_MAX, r[1]))
    elif last_op == 'mod':
        if last_idx < 0 and last_c is not None and 1 <= last_c <= S59_MAX:
            return (0, last_c - 1)
        if last_idx >= 0:
            r = ctx.range_of(op.args[last_idx])
            if r[0] >= 1:
                return (0, min(S59_MAX, r[1] - 1))
    return TOP_RANGE


@_consts.on(group='consts')
def _range_ord(ctx: RangeCtx, op: Ord) -> RangeResult:
    return (0, 255) if op.kind is bytes else (0, 0x10FFFF)


@_consts.on(group='consts')
def _range_str_ord_item(ctx: RangeCtx, op: StrOrdItem) -> RangeResult:
    return (0, 0x10FFFF)


@_consts.on(group='consts')
def _range_tuple_int_item(ctx: RangeCtx, op: TupleIntItem) -> RangeResult:
    tup = op.args[0].obj if isinstance(op.args[0], Const) and type(op.args[0].obj) is tuple else None
    if tup is not None:
        ilo, ihi = ctx.range_of(op.args[1])
        if ilo >= 0 and not op.non_neg:
            op.non_neg = True
            ctx.changed = True
        if op.checked and 0 <= ilo and ihi < len(tup):
            op.checked = False
            op.state = None
            ctx.changed = True
        return clamp_range(min(tup), max(tup))
    return TOP_RANGE


@_consts.on(group='consts')
def _range_tuple_float_item(ctx: RangeCtx, op: TupleFloatItem) -> RangeResult | None:
    tup = op.args[0].obj if isinstance(op.args[0], Const) and type(op.args[0].obj) is tuple else None
    if tup is not None:
        ilo, ihi = ctx.range_of(op.args[1])
        if ilo >= 0 and not op.non_neg:
            op.non_neg = True
            ctx.changed = True
        if op.checked and 0 <= ilo and ihi < len(tup):
            op.checked = False
            op.state = None
            ctx.changed = True
    return None


@_consts.on(group='consts')
def _range_item_nonneg(ctx: RangeCtx, op: Item) -> RangeResult | None:
    if not op.non_neg and (op.kind is list or op.kind is tuple or op.kind is str):
        ilo, _ = ctx.range_of(op.args[1])
        if ilo >= 0:
            op.non_neg = True
            ctx.changed = True
    return None


def _int_list_in_bounds(ctx: RangeCtx, il: Value, idx: Value, ilo: int, ihi: int) -> bool:
    """True if `0 <= idx < len(il)` holds monotonically (`RawIntList` without `pop` only grows, never shrinks)."""

    if ilo < 0 or il in ctx.popped_ils:
        return False
    if any(isinstance(u, IntListLen) and u.args[0] is il for u in ctx.sym_lt.get(idx, ())):
        return True
    if isinstance(il, BuildIntList):
        start_i = 1 if il.alt_slot >= 0 else 0
        if il.repeat:
            cnt = il.args[start_i + 1]
            if isinstance(cnt, ConstInt) and ihi < cnt.value:
                return True
            if cnt in ctx.sym_lt.get(idx, ()):
                return True
        elif ihi < len(il.args) - start_i:
            return True
    return False


@_consts.on(group='consts')
def _range_int_list_item(ctx: RangeCtx, op: IntListItem) -> RangeResult | None:
    ilo, ihi = ctx.range_of(op.args[1])
    if ilo >= 0 and not op.non_neg:
        op.non_neg = True
        ctx.changed = True
    if op.checked and _int_list_in_bounds(ctx, op.args[0], op.args[1], ilo, ihi):
        op.checked = False
        op.state = None
        ctx.changed = True
    if op.is_float:
        return None
    return ctx.il_elem_ranges.get(op.args[0], TOP_RANGE)


@_consts.on(group='consts')
def _range_int_list_pop(ctx: RangeCtx, op: IntListPop) -> RangeResult | None:
    if op.is_float:
        return None
    return ctx.il_elem_ranges.get(op.args[0], TOP_RANGE)


@_consts.on(group='consts')
def _range_int_list_reduce(ctx: RangeCtx, op: IntListReduce) -> RangeResult | None:
    if op.is_float:
        return None
    if op.kind == 'sum':
        return TOP_RANGE
    return ctx.il_elem_ranges.get(op.args[0], TOP_RANGE)


@_consts.on(group='consts')
def _range_int_list_store(ctx: RangeCtx, op: IntListStore) -> RangeResult | None:
    ilo, ihi = ctx.range_of(op.args[1])
    if ilo >= 0 and not op.non_neg:
        op.non_neg = True
        ctx.changed = True
    if op.checked and _int_list_in_bounds(ctx, op.args[0], op.args[1], ilo, ihi):
        op.checked = False
        op.state = None
        ctx.changed = True
    return None


@_consts.on(group='consts')
def _range_byte_item(ctx: RangeCtx, op: BytesItem | ByteArrayItem) -> RangeResult:
    if isinstance(op, BytesItem) and op.landing is None:
        ilo, ihi = ctx.range_of(op.args[1])
        if ilo >= 0 and not op.non_neg:
            op.non_neg = True
            ctx.changed = True
        if op.checked and ilo >= 0:
            b_arg = op.args[0]
            in_bounds = (
                (isinstance(b_arg, Const) and type(b_arg.obj) is bytes and ihi < len(b_arg.obj)) or
                any(
                    isinstance(u, Length) and u.kind is bytes and u.args[0] is b_arg
                    for u in ctx.sym_lt.get(op.args[1], ())
                )
            )
            if in_bounds:
                op.checked = False
                op.state = None
                ctx.changed = True
    return (0, 255)


@_consts.on(group='consts')
def _range_array_int_item(ctx: RangeCtx, op: ArrayIntItem) -> RangeResult:
    if op.fmt == 'B':
        return (0, 255)
    if op.fmt == 'H':
        return (0, 65535)
    if op.fmt == 'h':
        return (-32768, 32767)
    if op.fmt == 'I':
        return (0, 0xFFFFFFFF)
    if op.fmt == 'i':
        return (-(1 << 31), (1 << 31) - 1)
    return TOP_RANGE


@_consts.on(group='consts')
def _range_bytes_to_int(ctx: RangeCtx, op: BytesToInt | BytesSliceToInt) -> RangeResult:
    if isinstance(op, BytesSliceToInt) and op.none_mask == 0:
        start_v = op.args[1]
        stop_v = op.args[2]
        slo, _ = ctx.range_of(start_v)
        elo, _ = ctx.range_of(stop_v)
        if slo >= 0 and elo >= 0:
            span: int | None = None
            if isinstance(start_v, ConstInt) and isinstance(stop_v, ConstInt):
                span = max(0, stop_v.value - start_v.value)
            elif isinstance(stop_v, IntBinary) and stop_v.op == 'add' and not stop_v.wrapping and not stop_v.u32_wrap:
                if stop_v.args[0] is start_v and isinstance(stop_v.args[1], ConstInt):
                    span = max(0, stop_v.args[1].value)
                elif stop_v.args[1] is start_v and isinstance(stop_v.args[0], ConstInt):
                    span = max(0, stop_v.args[0].value)
            if span is not None and 0 <= span <= 7:
                return (0, (1 << (8 * span)) - 1)
    return (0, (1 << 56) - 1)


# 2. Struct and member-width range rules


_structs = RuleBuilder[RangeCtx, RangeResult](name='range_structs')


@_structs.on(group='structs')
def _range_load_member(ctx: RangeCtx, op: ta.Annotated[LoadMember, RepIs(Rep.INT)]) -> RangeResult:
    return MEMBER_RANGES.get(op.kind, TOP_RANGE)


@_structs.on(group='structs')
def _range_struct_check_offset(ctx: RangeCtx, op: StructCheckOffset) -> RangeResult:
    if not op.non_neg and not op.exact:
        olo, _ = ctx.range_of(op.args[1])
        if olo >= 0:
            op.non_neg = True
            ctx.changed = True
    return (0, 0) if op.exact else (0, S59_MAX)


@_structs.on(group='structs')
def _range_struct_unpack_bytes(ctx: RangeCtx, op: ta.Annotated[StructUnpackBytes, RepIs(Rep.INT)]) -> RangeResult:
    return MEMBER_RANGES.get(op.kind, TOP_RANGE)


@_structs.on(group='structs')
def _range_struct_unpack_bytearray(ctx: RangeCtx, op: StructUnpackByteArray) -> RangeResult | None:
    if not op.non_neg and not op.exact:
        olo, _ = ctx.range_of(op.args[1])
        if olo >= 0:
            op.non_neg = True
            ctx.changed = True
    if op.rep is Rep.INT:
        return MEMBER_RANGES.get(op.kind, TOP_RANGE)
    return None


def _narrow_pack_checked_mask(ctx: RangeCtx, op: StructPack | StructPackInto, fargs: ta.Sequence[Value]) -> None:
    mask = op.checked_mask
    for fi, (sf, fa) in enumerate(zip(op.plan.fields, fargs)):
        if not ((mask >> fi) & 1) or fa.rep is not Rep.INT:
            continue
        if sf.kind == 'i64':
            mask &= ~(1 << fi)
        elif (mr := MEMBER_RANGES.get(sf.kind)) is not None:
            vlo, vhi = ctx.range_of(fa)
            if mr[0] <= vlo and vhi <= mr[1]:
                mask &= ~(1 << fi)
    if mask != op.checked_mask:
        op.checked_mask = mask
        ctx.changed = True


@_structs.on(group='structs')
def _range_struct_pack(ctx: RangeCtx, op: StructPack) -> RangeResult | None:
    _narrow_pack_checked_mask(ctx, op, op.args)
    return None


@_structs.on(group='structs')
def _range_struct_pack_into(ctx: RangeCtx, op: StructPackInto) -> RangeResult | None:
    if not op.non_neg:
        olo, _ = ctx.range_of(op.args[1])
        if olo >= 0:
            op.non_neg = True
            ctx.changed = True
    _narrow_pack_checked_mask(ctx, op, op.args[2:2 + len(op.plan.fields)])
    return None


# 3. Unboxing passthrough rules


_box = RuleBuilder[RangeCtx, RangeResult](name='range_box')


@_box.on(group='box')
def _range_unbox_int_box(
        ctx: RangeCtx,
        op: ta.Annotated[UnboxInt, AttrEq('maybe_null', False)],
        src: BoxInt,
) -> RangeResult:
    return ctx.range_of(src.args[0])


@_box.on(group='box')
def _range_unbox_int_mat(
        ctx: RangeCtx,
        op: ta.Annotated[UnboxInt, AttrEq('maybe_null', False)],
        src: MaterializeLocal,
) -> RangeResult | None:
    if len(src.args) == 1 and src.args[0].rep is Rep.INT:
        return ctx.range_of(src.args[0])
    return None


# 4. Virtual loop index rules


_loops = RuleBuilder[RangeCtx, RangeResult](name='range_loops')


@_loops.on(group='loops')
def _range_range_idx(ctx: RangeCtx, op: RangeIdx) -> RangeResult:
    rr = TOP_RANGE
    block = ctx.block
    if len(block.preds) == 1:
        hdr = block.preds[0]
        if (
                isinstance(hdr.term, ForIter) and
                hdr.term.body is block and
                len(hdr.term.state.stack) >= 2
        ):
            it_v = hdr.term.state.stack[-2].value
            if isinstance(it_v, VirtualRangeIter):
                s_lo, s_hi = ctx.range_of(it_v.args[0])
                e_lo, e_hi = ctx.range_of(it_v.args[1])
                st_lo, st_hi = ctx.range_of(it_v.args[2])
                if st_lo >= 1 and s_lo <= e_hi - 1:
                    rr = clamp_range(s_lo, e_hi - 1)
                elif st_hi <= -1 and e_lo + 1 <= s_hi:
                    rr = clamp_range(e_lo + 1, s_hi)
                if st_lo >= 1:
                    ctx.sym_ge.setdefault(op, set()).add(it_v.args[0])
                    ctx.sym_lt.setdefault(op, set()).add(it_v.args[1])
                elif st_hi <= -1:
                    ctx.sym_le.setdefault(op, set()).add(it_v.args[0])
                    ctx.sym_gt.setdefault(op, set()).add(it_v.args[1])
            elif isinstance(it_v, VirtualSeqIter):
                if it_v.kind is bytes and it_v.unboxed_int:
                    rr = (0, 255)
                elif is_raw_int_list_val(it_v.args[0]) and not is_raw_float_list_val(it_v.args[0]):
                    rr = ctx.il_elem_ranges.get(it_v.args[0], TOP_RANGE)
    return rr


@_loops.on(group='loops')
def _range_zip_val(ctx: RangeCtx, op: ta.Annotated[ZipVal, RepIs(Rep.INT)]) -> RangeResult:
    block = ctx.block
    if len(block.preds) == 1:
        hdr = block.preds[0]
        if (
                isinstance(hdr.term, ForIter) and
                hdr.term.body is block and
                len(hdr.term.state.stack) >= 2 and
                isinstance(vzi := hdr.term.state.stack[-2].value, VirtualZipIter) and
                op.index < len(vzi.args)
        ):
            zkind = vzi.kinds[op.index]
            zarg = vzi.args[op.index]
            if zkind is bytes:
                return (0, 255)
            if is_raw_int_list_val(zarg) and not is_raw_float_list_val(zarg):
                return ctx.il_elem_ranges.get(zarg, TOP_RANGE)
            if isinstance(zarg, VirtualTuple) and zarg.args and all(e.rep is Rep.INT for e in zarg.args):
                lo = S59_MAX
                hi = S59_MIN
                for e in zarg.args:
                    elo, ehi = ctx.range_of(e)
                    if elo < lo:
                        lo = elo
                    if ehi > hi:
                        hi = ehi
                if lo <= hi:
                    return (lo, hi)
    return TOP_RANGE


# 5. Arithmetic and comparison transfer / elision rules


_arith = RuleBuilder[RangeCtx, RangeResult](name='range_arith')


@_arith.on(group='arith')
def _range_int_abs(ctx: RangeCtx, op: IntAbs) -> RangeResult:
    alo, ahi = ctx.range_of(op.args[0])
    if alo >= 0:
        r: IntRange = (alo, ahi)
    elif ahi <= 0:
        r = clamp_range(-ahi, -alo)
    else:
        r = clamp_range(0, max(-alo, ahi))
    if op.checked and alo > S59_MIN:
        op.checked = False
        op.state = None
        ctx.changed = True
    return r


@_arith.on(group='arith')
def _range_int_binary(ctx: RangeCtx, op: IntBinary) -> RangeResult:
    if op.wrapping:
        return TOP_RANGE
    if op.u32_wrap:
        return (0, 0xFFFFFFFF)
    ar = ctx.range_of(op.args[0])
    br = ctx.range_of(op.args[1])
    if op.op == 'and':
        if (
            isinstance(op.args[1], ConstInt) and
            0 < (m := op.args[1].value) <= S59_MAX and
            (m & (m + 1)) == 0 and
            0 <= ar[0] and
            ar[1] <= m
        ):
            ctx.repl[op] = op.args[0]
            ctx.changed = True
            return REPLACED_OP
        if (
            isinstance(op.args[0], ConstInt) and
            0 < (m := op.args[0].value) <= S59_MAX and
            (m & (m + 1)) == 0 and
            0 <= br[0] and
            br[1] <= m
        ):
            ctx.repl[op] = op.args[1]
            ctx.changed = True
            return REPLACED_OP
    r, safe = eval_int_binary(op, ar, br)
    if op.checked and safe and op.op not in ('min', 'max', 'and', 'or', 'xor'):
        op.checked = False
        op.state = None
        ctx.changed = True
    if (
        op.op == 'rshift' and
        not op.checked and
        not op.u32_shift and
        0 <= ar[0] and
        ar[1] <= 0xFFFFFFFF and
        0 <= br[0] == br[1] < 32
    ):
        op.u32_shift = True
        ctx.changed = True
    return r


@_arith.on(group='arith')
def _range_int_compare(ctx: RangeCtx, op: IntCompare) -> RangeResult | None:
    va, vb = op.args[0], op.args[1]
    const_b = eval_compare(op.cond, va, ctx.range_of(va), vb, ctx.range_of(vb))
    if const_b is None:
        cnd = op.cond
        if vb in ctx.sym_lt.get(va, ()) or va in ctx.sym_gt.get(vb, ()):
            const_b = cnd in ('lt', 'le', 'ne')
        elif va in ctx.sym_lt.get(vb, ()) or vb in ctx.sym_gt.get(va, ()):
            const_b = cnd in ('gt', 'ge', 'ne')
        elif vb in ctx.sym_ge.get(va, ()) or va in ctx.sym_le.get(vb, ()):
            if cnd == 'ge':
                const_b = True
            elif cnd == 'lt':
                const_b = False
        elif va in ctx.sym_ge.get(vb, ()) or vb in ctx.sym_le.get(va, ()):
            if cnd == 'le':
                const_b = True
            elif cnd == 'gt':
                const_b = False
    if const_b is not None:
        cb: Op = ConstBool(value=const_b)
        ctx.graph.add(cb)
        ctx.new_ops.append(cb)
        ctx.repl[op] = cb
        ctx.changed = True
        return REPLACED_OP
    return None


# 6. Store check-elision rules


_stores = RuleBuilder[RangeCtx, RangeResult](name='range_stores')


@_stores.on(group='stores')
def _range_store_member(
        ctx: RangeCtx,
        op: ta.Annotated[StoreMember, AttrEq('checked', True), AttrIn('kind', _MEMBER_STORE_KINDS)],
) -> RangeResult | None:
    mr = MEMBER_RANGES.get(op.kind)
    if mr is not None:
        vlo, vhi = ctx.range_of(op.args[1])
        if mr[0] <= vlo and vhi <= mr[1]:
            op.checked = False
            op.state = None
            ctx.changed = True
    return None


@_stores.on(group='stores')
def _range_store_array_int(ctx: RangeCtx, op: StoreArrayInt) -> RangeResult | None:
    vlo, vhi = ctx.range_of(op.args[2])
    fits = val_fits_mask(vlo, vhi)
    if fits != op.val_fits:
        op.val_fits = fits
        ctx.changed = True
    return None


@_stores.on(group='stores')
def _range_store_bytearray_item(ctx: RangeCtx, op: StoreByteArrayItem) -> RangeResult | None:
    vlo, vhi = ctx.range_of(op.args[2])
    fits = val_fits_mask(vlo, vhi)
    if fits != op.val_fits:
        op.val_fits = fits
        ctx.changed = True
    return None


@_stores.on(group='stores')
def _range_array_append_int(ctx: RangeCtx, op: ArrayAppendInt) -> RangeResult | None:
    vlo, vhi = ctx.range_of(op.args[1])
    fits = val_fits_mask(vlo, vhi)
    if fits != op.val_fits:
        op.val_fits = fits
        ctx.changed = True
    return None


# Public composable RuleSets & cached compiled matcher


CONST_RANGE_RULES: RuleSet[RangeCtx, RangeResult] = _consts.build()
STRUCT_RANGE_RULES: RuleSet[RangeCtx, RangeResult] = _structs.build()
BOX_RANGE_RULES: RuleSet[RangeCtx, RangeResult] = _box.build()
LOOP_RANGE_RULES: RuleSet[RangeCtx, RangeResult] = _loops.build()
ARITH_RANGE_RULES: RuleSet[RangeCtx, RangeResult] = _arith.build()
STORE_RANGE_RULES: RuleSet[RangeCtx, RangeResult] = _stores.build()


def default_range_rules() -> RuleSet[RangeCtx, RangeResult]:
    """Return the full immutable `RuleSet` used by `AnalyzeIntRanges`."""

    return RuleSet.of(
        *CONST_RANGE_RULES.rules,
        *STRUCT_RANGE_RULES.rules,
        *BOX_RANGE_RULES.rules,
        *LOOP_RANGE_RULES.rules,
        *ARITH_RANGE_RULES.rules,
        *STORE_RANGE_RULES.rules,
        name='analyze_int_ranges',
    )


default_range_matcher: ta.Callable[[], CompiledMatcher[RangeCtx, RangeResult]] = define_matcher(
    default_range_rules,
    module=__name__,
)
