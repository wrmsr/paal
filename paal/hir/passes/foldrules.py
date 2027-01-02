"""
Typed, composable rewrite rules and block fusions for `FoldConstants`.

Organized into small, independently testable rule groups (`identity`, `arith`, `box`, `guard`, `container`) built
with Layer 2C-on-2B `RuleBuilder` and compiled into a single clean-heap `CompiledMatcher`. Completely
injector-oblivious: `FoldConstants` accepts any custom `RuleSet`, `CompiledMatcher`, or `FusionRuleSet` via its
constructor.
"""
import math
import sys
import typing as ta

from ...utils.cached import locked_cached_nullary
from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.graphs import is_graph_immortal
from ..ir.ops import BoolNot
from ..ir.ops import BoolOf
from ..ir.ops import BoolToInt
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildTuple
from ..ir.ops import ByteArrayExtend
from ..ir.ops import ByteArrayExtendZero
from ..ir.ops import ByteArrayNew
from ..ir.ops import BytesConcat
from ..ir.ops import BytesItem
from ..ir.ops import BytesNew
from ..ir.ops import BytesSlice
from ..ir.ops import BytesSliceToInt
from ..ir.ops import BytesToInt
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Contains
from ..ir.ops import ContainsDictInt
from ..ir.ops import ContainsSetInt
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import Dup
from ..ir.ops import FloatAbs
from ..ir.ops import FloatCompare
from ..ir.ops import FloatToInt
from ..ir.ops import Generic
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardIs
from ..ir.ops import GuardListOrTuple
from ..ir.ops import GuardType
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import IntBitCount
from ..ir.ops import IntBitLength
from ..ir.ops import IntCompare
from ..ir.ops import IntMask
from ..ir.ops import IntToFloat
from ..ir.ops import IntToStr
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import IsTypeVersion
from ..ir.ops import Item
from ..ir.ops import Length
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import Ord
from ..ir.ops import SetAdd
from ..ir.ops import SetDiscard
from ..ir.ops import StoreDictItem
from ..ir.ops import StrConcat
from ..ir.ops import StrEqual
from ..ir.ops import StrOrdItem
from ..ir.ops import Truth
from ..ir.ops import TupleFloatItem
from ..ir.ops import TupleIntItem
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import UnboxIntIndex
from ..ir.ops import UnboxNumber
from ..ir.ops import is_exact_i64_val
from ..ir.optraits import FRESH_UNIQUE_ALLOC_OPS
from ..ir.optraits import NEVER_NONE_OPS
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from ..lifting.tracking import IMMUTABLE_TYPES
from ..lifting.tracking import type_in
from ..matching import STRIP_DUP
from ..matching import AttrIn
from ..matching import CompiledMatcher
from ..matching import ConstOf
from ..matching import FusionContext
from ..matching import FusionRule
from ..matching import FusionRuleSet
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import ValEq
from ..matching import define_matcher
from ..matching import in_pat
from ..matching import op_pat
from ..matching import remove_ops_in_order
from ..matching import scan_graph_uses
from ..matching import strip_dup
from ..matching import var


OpT = ta.TypeVar('OpT', bound=Op)


##


_COMPACT_LIMIT = 1 << 59
_EXACT_FLOAT_INT = 1 << 53

_NONE_TYPE = type(None)

_DISJOINT_IMMUTABLE_TYPES = (
    IMMUTABLE_TYPES |
    frozenset({object})
)

_TRUTH_CONST_TYPES: frozenset[type] = frozenset((
    int,
    float,
    bool,
    str,
    bytes,
    tuple,
    frozenset,
    _NONE_TYPE,
))

_LEN_CONST_TYPES: frozenset[type] = frozenset((
    str,
    bytes,
    tuple,
    frozenset,
))

_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

_INT_OPS: ta.Mapping[str, ta.Callable[[int, int], bool]] = frozendict({
    'lt': lambda a, b: a < b,
    'le': lambda a, b: a <= b,
    'eq': lambda a, b: a == b,
    'ne': lambda a, b: a != b,
    'gt': lambda a, b: a > b,
    'ge': lambda a, b: a >= b,
})

_FLOAT_OPS: ta.Mapping[str, ta.Callable[[float, float], bool]] = frozendict({
    'lt': lambda a, b: a < b,
    'le': lambda a, b: a <= b,
    'eq': lambda a, b: a == b,
    'ne': lambda a, b: a != b,
    'gt': lambda a, b: a > b,
    'ge': lambda a, b: a >= b,
})

_INT_ARITH: ta.Mapping[str, ta.Callable[[int, int], int]] = frozendict({
    'add': lambda a, b: a + b,
    'sub': lambda a, b: a - b,
    'mul': lambda a, b: a * b,
    'and': lambda a, b: a & b,
    'or': lambda a, b: a | b,
    'xor': lambda a, b: a ^ b,
    'lshift': lambda a, b: a << b,
    'rshift': lambda a, b: a >> b,
    'floordiv': lambda a, b: a // b,
    'mod': lambda a, b: a % b,
    'min': min,
    'max': max,
})


class _FoldSentinel:
    __slots__ = ('_name',)

    def __init__(self, name: str) -> None:
        super().__init__()

        self._name = name

    def __repr__(self) -> str:
        return self._name


DROP_OP: _FoldSentinel = _FoldSentinel('DROP_OP')
MUTATED_OP: _FoldSentinel = _FoldSentinel('MUTATED_OP')

FoldResult: ta.TypeAlias = Value | _FoldSentinel


@ta.final
class FoldCtx:
    """Per-block mutable context passed into compiled folding rules."""

    __slots__ = ('graph', 'new_ops', 'live_unboxes')

    def __init__(
            self,
            graph: Graph,
            new_ops: list[Op],
            live_unboxes: dict[Op, Value],
    ) -> None:
        super().__init__()

        self.graph = graph
        self.new_ops = new_ops
        self.live_unboxes = live_unboxes

    def emit(self, cls: type[OpT], **kwargs: ta.Any) -> OpT:
        op: OpT = cls(**kwargs)
        self.graph.add(op)
        self.new_ops.append(op)
        return op

    def emit_const_int(self, value: int) -> ConstInt:
        op: ConstInt = ConstInt(value=value)
        self.graph.add(op)
        self.new_ops.append(op)
        return op

    def emit_const_bool(self, value: bool) -> ConstBool:
        op: ConstBool = ConstBool(value=value)
        self.graph.add(op)
        self.new_ops.append(op)
        return op

    def emit_const_float(self, obj: float) -> ConstFloat:
        op: ConstFloat = ConstFloat(obj=obj)
        self.graph.add(op)
        self.new_ops.append(op)
        return op

    def emit_pinned_const(self, obj: object, typ: type) -> Const:
        self.graph.pins.append(obj)
        op: Const = Const(obj=obj, type=typ)
        self.graph.add(op)
        self.new_ops.append(op)
        return op

    def emit_pinned_float(self, obj: float) -> ConstFloat:
        self.graph.pins.append(obj)
        return self.emit_const_float(obj)


def _strip_dup(v: Value) -> Value:
    while type(v) is Dup:
        v = v.args[0]
    return v


# 1. Identity, boolean, and type rules


_v_x = var('x', Value)


def _fold_is_same_self(ctx: FoldCtx, x: Value) -> FoldResult:
    return ctx.emit_const_bool(True)


def _fold_is_same_const(
        ctx: FoldCtx,
        op: IsSame,
        a: ta.Annotated[Const, STRIP_DUP],
        b: ta.Annotated[Const, STRIP_DUP],
) -> FoldResult:
    return ctx.emit_const_bool(a.obj is b.obj)


def _fold_is_same_fresh_vs_const(
        ctx: FoldCtx,
        op: IsSame,
        a: ta.Annotated[Value, STRIP_DUP],
        b: ta.Annotated[Const, STRIP_DUP],
) -> FoldResult | None:
    if type(a) in FRESH_UNIQUE_ALLOC_OPS:
        return ctx.emit_const_bool(False)
    return None


def _fold_is_same_disjoint_types(
        ctx: FoldCtx,
        op: IsSame,
        a: ta.Annotated[Value, STRIP_DUP],
        b: ta.Annotated[Value, STRIP_DUP],
) -> FoldResult | None:
    ta_ = type(a.obj) if type(a) is Const else a.type
    tb_ = type(b.obj) if type(b) is Const else b.type
    if (
            ta_ is not None and
            tb_ is not None and
            ta_ is not tb_ and
            (type_in(ta_, _DISJOINT_IMMUTABLE_TYPES) or type_in(tb_, _DISJOINT_IMMUTABLE_TYPES))
    ):
        return ctx.emit_const_bool(False)
    return None


def _fold_is_none_const(ctx: FoldCtx, op: IsNone, a: ta.Annotated[Const, STRIP_DUP]) -> FoldResult:
    return ctx.emit_const_bool(a.obj is None)


def _fold_is_none_typed(ctx: FoldCtx, op: IsNone, a: ta.Annotated[Value, STRIP_DUP]) -> FoldResult | None:
    if type(a) in NEVER_NONE_OPS or (a.type is not None and a.type is not _NONE_TYPE):
        return ctx.emit_const_bool(False)
    if a.type is _NONE_TYPE:
        return ctx.emit_const_bool(True)
    return None


def _fold_is_true_box_bool(ctx: FoldCtx, op: IsTrue, a: BoxBool) -> FoldResult:
    return a.args[0]


def _fold_is_true_const(ctx: FoldCtx, op: IsTrue, a: Const) -> FoldResult:
    return ctx.emit_const_bool(a.obj is True)


def _fold_is_type_version_const(ctx: FoldCtx, op: IsTypeVersion, a: Const) -> FoldResult | None:
    tp = type(a.obj)
    if type_in(tp, IMMUTABLE_TYPES):
        return ctx.emit_const_bool(tp is op.cls)
    return None


def _fold_is_type_version_typed(ctx: FoldCtx, op: IsTypeVersion, a: Value) -> FoldResult | None:
    if type_in(a.type, IMMUTABLE_TYPES):
        return ctx.emit_const_bool(a.type is op.cls)
    return None


def _fold_type_of(ctx: FoldCtx, op: TypeOf, a: ta.Annotated[Value, STRIP_DUP]) -> FoldResult | None:
    t_of = a.type if a.type is not None else (type(a.obj) if isinstance(a, Const) else None)
    if type_in(t_of, IMMUTABLE_TYPES) and _is_immortal(t_of):
        return ctx.emit_pinned_const(t_of, type)
    return None


def _fold_bool_of_box(ctx: FoldCtx, op: BoolOf, a: BoxBool) -> FoldResult:
    return a.args[0]


def _fold_bool_of_const(ctx: FoldCtx, op: BoolOf, a: ta.Annotated[Const, ConstOf.of(bool)]) -> FoldResult:
    return ctx.emit_const_bool(bool(a.obj))


def _fold_bool_not_const(ctx: FoldCtx, op: BoolNot, a: ConstBool) -> FoldResult:
    return ctx.emit_const_bool(not a.value)


def _fold_bool_not_not(ctx: FoldCtx, op: BoolNot, a: BoolNot) -> FoldResult:
    return a.args[0]


def _fold_bool_to_int_const(ctx: FoldCtx, op: BoolToInt, a: ConstBool) -> FoldResult:
    return ctx.emit_const_int(1 if a.value else 0)


def _fold_truth_build_tuple(ctx: FoldCtx, op: Truth, a: ta.Annotated[BuildTuple, STRIP_DUP]) -> FoldResult:
    return ctx.emit_const_bool(bool(a.args))


def _fold_truth_box_int(ctx: FoldCtx, op: Truth, a: ta.Annotated[BoxInt, STRIP_DUP]) -> FoldResult | None:
    if is_exact_i64_val(a.args[0]):
        return None
    ci0 = ctx.emit_const_int(0)
    return ctx.emit(IntCompare, cond='ne', args=[a.args[0], ci0])


def _fold_truth_box_float(ctx: FoldCtx, op: Truth, a: ta.Annotated[BoxFloat, STRIP_DUP]) -> FoldResult:
    cf0 = ctx.emit_pinned_float(0.0)
    return ctx.emit(FloatCompare, cond='ne', args=[a.args[0], cf0])


def _fold_truth_const(ctx: FoldCtx, op: Truth, a: ta.Annotated[Const, STRIP_DUP]) -> FoldResult | None:
    if type_in(type(a.obj), _TRUTH_CONST_TYPES):
        return ctx.emit_const_bool(bool(a.obj))
    return None


def identity_fold_rules() -> RuleSet[FoldCtx, FoldResult]:
    rb = RuleBuilder[FoldCtx, FoldResult](name='fold-identity', group='identity')
    rb.match(op_pat(IsSame, strip_dup(_v_x), strip_dup(_v_x)), priority=20)(_fold_is_same_self)
    rb.on(priority=15)(_fold_is_same_const)
    rb.on(priority=10, commutative=True)(_fold_is_same_fresh_vs_const)
    rb.on(priority=0)(_fold_is_same_disjoint_types)
    rb.on(priority=10)(_fold_is_none_const)
    rb.on(_fold_is_none_typed)
    rb.on(_fold_is_true_box_bool)
    rb.on(_fold_is_true_const)
    rb.on(priority=10)(_fold_is_type_version_const)
    rb.on(_fold_is_type_version_typed)
    rb.on(_fold_type_of)
    rb.on(_fold_bool_of_box)
    rb.on(_fold_bool_of_const)
    rb.on(_fold_bool_not_const)
    rb.on(_fold_bool_not_not)
    rb.on(_fold_bool_to_int_const)
    rb.on(_fold_truth_build_tuple)
    rb.on(_fold_truth_box_int)
    rb.on(_fold_truth_box_float)
    rb.on(_fold_truth_const)
    return rb.build()


# 2. Numeric, string, and comparison folding rules


def _fold_int_binary_const(ctx: FoldCtx, op: IntBinary, a: ConstInt, b: ConstInt) -> FoldResult | None:
    if op.wrapping or op.u32_wrap:
        return None
    can_fold = (
        (op.op != 'lshift' or 0 <= b.value < 59) and
        (op.op != 'rshift' or 0 <= b.value < 63) and
        (op.op not in ('floordiv', 'mod') or b.value > 0)
    )
    if can_fold:
        res = _INT_ARITH[op.op](a.value, b.value)
        if -_COMPACT_LIMIT < res < _COMPACT_LIMIT:
            return ctx.emit_const_int(res)
    return None


def _fold_int_add_zero(
        ctx: FoldCtx,
        op: IntBinary,
        a: Value,
        b: ta.Annotated[ConstInt, ValEq(0)],
) -> FoldResult | None:
    if op.u32_wrap:
        return None
    return a


def _fold_int_sub_zero(
        ctx: FoldCtx,
        op: IntBinary,
        a: Value,
        b: ta.Annotated[ConstInt, ValEq(0)],
) -> FoldResult | None:
    if op.u32_wrap:
        return None
    return a


def _fold_int_sub_self(ctx: FoldCtx, x: Value) -> FoldResult:
    return ctx.emit_const_int(0)


def _fold_int_mul_one(
        ctx: FoldCtx,
        op: IntBinary,
        a: Value,
        b: ta.Annotated[ConstInt, ValEq(1)],
) -> FoldResult | None:
    if op.u32_wrap:
        return None
    return a


def _fold_int_mul_zero(
        ctx: FoldCtx,
        op: IntBinary,
        a: Value,
        b: ta.Annotated[ConstInt, ValEq(0)],
) -> FoldResult:
    return ctx.emit_const_int(0)


def _fold_int_minmax_self(ctx: FoldCtx, x: Value) -> FoldResult:
    return x


def _fold_int_abs_const(ctx: FoldCtx, op: IntAbs, a: ConstInt) -> FoldResult | None:
    av = abs(a.value)
    if -_COMPACT_LIMIT < av < _COMPACT_LIMIT:
        return ctx.emit_const_int(av)
    return None


def _fold_float_abs_const(ctx: FoldCtx, op: FloatAbs, a: ConstFloat) -> FoldResult:
    return ctx.emit_const_float(abs(a.obj))


def _fold_int_compare_const(ctx: FoldCtx, op: IntCompare, a: ConstInt, b: ConstInt) -> FoldResult:
    return ctx.emit_const_bool(_INT_OPS[op.cond](a.value, b.value))


def _fold_int_compare_self(ctx: FoldCtx, op: IntCompare, x: Value) -> FoldResult:
    return ctx.emit_const_bool(op.cond in ('le', 'eq', 'ge'))


def _fold_float_compare_const(ctx: FoldCtx, op: FloatCompare, a: ConstFloat, b: ConstFloat) -> FoldResult:
    return ctx.emit_const_bool(_FLOAT_OPS[op.cond](a.obj, b.obj))


def _fold_int_to_float_const(ctx: FoldCtx, op: IntToFloat, a: ConstInt) -> FoldResult | None:
    if not op.exact or abs(a.value) <= _EXACT_FLOAT_INT:
        return ctx.emit_pinned_float(float(a.value))
    return None


def _fold_float_to_int_const(ctx: FoldCtx, op: FloatToInt, a: ConstFloat) -> FoldResult | None:
    if math.isfinite(a.obj) and abs(a.obj) < _COMPACT_LIMIT:
        return ctx.emit_const_int(int(a.obj))
    return None


def _fold_ord_const(ctx: FoldCtx, op: Ord, a: ta.Annotated[Const, ConstOf.of(str, bytes)]) -> FoldResult | None:
    obj = a.obj
    if isinstance(obj, (str, bytes)) and len(obj) == 1:
        return ctx.emit_const_int(ord(obj))
    return None


def _fold_int_to_str_ci(ctx: FoldCtx, op: IntToStr, a: ta.Annotated[ConstInt, STRIP_DUP]) -> FoldResult:
    return ctx.emit_pinned_const(str(a.value), str)


def _fold_int_to_str_const(
        ctx: FoldCtx,
        op: IntToStr,
        a: ta.Annotated[Const, STRIP_DUP, ConstOf.of(int)],
) -> FoldResult | None:
    val = a.obj
    if isinstance(val, int) and abs(val) < (1 << 64):
        return ctx.emit_pinned_const(str(val), str)
    return None


def _fold_str_concat(ctx: FoldCtx, op: StrConcat) -> FoldResult | None:
    stripped = [_strip_dup(a) for a in op.args]
    if all(isinstance(a, Const) and type(a.obj) is str for a in stripped):
        parts = [ta.cast(str, ta.cast(Const, a).obj) for a in stripped]
        if sum(len(p) for p in parts) <= 64:
            return ctx.emit_pinned_const(''.join(parts), str)
    return None


def _fold_bytes_concat(ctx: FoldCtx, op: BytesConcat) -> FoldResult | None:
    stripped = [_strip_dup(a) for a in op.args]
    if all(isinstance(a, Const) and type(a.obj) is bytes for a in stripped):
        parts = [ta.cast(bytes, ta.cast(Const, a).obj) for a in stripped]
        if sum(len(p) for p in parts) <= 64:
            return ctx.emit_pinned_const(b''.join(parts), bytes)
    return None


def _fold_length_build_tuple(ctx: FoldCtx, op: Length, a: BuildTuple) -> FoldResult:
    return ctx.emit_const_int(len(a.args))


def _fold_length_const(ctx: FoldCtx, op: Length, a: Const) -> FoldResult | None:
    obj = a.obj
    if type_in(type(obj), _LEN_CONST_TYPES) and isinstance(obj, ta.Sized):
        n = len(obj)
        if n < _COMPACT_LIMIT:
            return ctx.emit_const_int(n)
    return None


def arith_fold_rules() -> RuleSet[FoldCtx, FoldResult]:
    rb = RuleBuilder[FoldCtx, FoldResult](name='fold-arith', group='arith')
    rb.on(priority=20)(_fold_int_binary_const)
    rb.on(attrs={'op': 'add'}, commutative=True, priority=10)(_fold_int_add_zero)
    rb.on(attrs={'op': 'sub'}, priority=10)(_fold_int_sub_zero)
    rb.match(op_pat(IntBinary, _v_x, _v_x, attrs={'op': 'sub'}), priority=5)(_fold_int_sub_self)
    rb.on(attrs={'op': 'mul'}, commutative=True, priority=10)(_fold_int_mul_one)
    rb.on(attrs={'op': 'mul'}, commutative=True, priority=5)(_fold_int_mul_zero)
    rb.match(op_pat(IntBinary, _v_x, _v_x, attrs={'op': in_pat('min', 'max')}), priority=5)(_fold_int_minmax_self)
    rb.on(_fold_int_abs_const)
    rb.on(_fold_float_abs_const)
    rb.on(priority=10)(_fold_int_compare_const)
    rb.match(op_pat(IntCompare, _v_x, _v_x))(_fold_int_compare_self)
    rb.on(_fold_float_compare_const)
    rb.on(_fold_int_to_float_const)
    rb.on(_fold_float_to_int_const)
    rb.on(_fold_ord_const)
    rb.on(_fold_int_to_str_ci)
    rb.on(_fold_int_to_str_const)
    rb.on(_fold_str_concat)
    rb.on(_fold_bytes_concat)
    rb.on(_fold_length_build_tuple)
    rb.on(_fold_length_const)
    return rb.build()


# 3. Box / Unbox cancellation and reuse rules


def _fold_unbox_int_box(ctx: FoldCtx, op: UnboxInt, a: BoxInt) -> FoldResult | None:
    if is_exact_i64_val(a.args[0]):
        return None
    return a.args[0]


def _fold_unbox_int_mat(ctx: FoldCtx, op: UnboxInt, a: MaterializeLocal) -> FoldResult | None:
    if len(a.args) == 1 and a.args[0].rep is Rep.INT and not is_exact_i64_val(a.args[0]):
        return a.args[0]
    return None


def _fold_unbox_int_const(ctx: FoldCtx, op: UnboxInt, a: ta.Annotated[Const, ConstOf.of(int)]) -> FoldResult | None:
    v = a.obj
    if isinstance(v, int) and -_COMPACT_LIMIT < v < _COMPACT_LIMIT:
        return ctx.emit_const_int(v)
    return None


def _track_unbox_int(ctx: FoldCtx, op: UnboxInt, a: Value) -> FoldResult | None:
    ctx.live_unboxes[op] = a
    return None


def _fold_unbox_int_index_box(ctx: FoldCtx, op: UnboxIntIndex, a: BoxInt) -> FoldResult | None:
    if is_exact_i64_val(a.args[0]):
        return None
    return a.args[0]


def _fold_unbox_int_index_mat(ctx: FoldCtx, op: UnboxIntIndex, a: MaterializeLocal) -> FoldResult | None:
    if len(a.args) == 1 and a.args[0].rep is Rep.INT and not is_exact_i64_val(a.args[0]):
        return a.args[0]
    return None


def _fold_unbox_int_index_const(
        ctx: FoldCtx,
        op: UnboxIntIndex,
        a: ta.Annotated[Const, ConstOf.of(int)],
) -> FoldResult | None:
    v = a.obj
    if isinstance(v, int) and -_COMPACT_LIMIT < v < _COMPACT_LIMIT:
        return ctx.emit_const_int(v)
    return None


def _fold_unbox_float_box(ctx: FoldCtx, op: UnboxFloat, a: BoxFloat) -> FoldResult:
    return a.args[0]


def _fold_unbox_float_mat(ctx: FoldCtx, op: UnboxFloat, a: MaterializeLocal) -> FoldResult | None:
    if len(a.args) == 1 and a.args[0].rep is Rep.FLOAT:
        return a.args[0]
    return None


def _track_unbox_float(ctx: FoldCtx, op: UnboxFloat, a: Value) -> FoldResult | None:
    ctx.live_unboxes[op] = a
    return None


def _fold_unbox_number_box_float(ctx: FoldCtx, op: UnboxNumber, a: BoxFloat) -> FoldResult:
    return a.args[0]


def _fold_unbox_number_box_int(ctx: FoldCtx, op: UnboxNumber, a: BoxInt) -> FoldResult | None:
    iv = a.args[0]
    if is_exact_i64_val(iv):
        return None
    if isinstance(iv, ConstInt):
        if abs(iv.value) <= _EXACT_FLOAT_INT:
            return ctx.emit_pinned_float(float(iv.value))
        return None
    return ctx.emit(IntToFloat, args=[iv], exact=True, state=op.state)


def _fold_unbox_number_mat(ctx: FoldCtx, op: UnboxNumber, a: MaterializeLocal) -> FoldResult | None:
    if len(a.args) != 1:
        return None
    iv = a.args[0]
    if iv.rep is Rep.FLOAT:
        return iv
    if iv.rep is Rep.INT:
        if is_exact_i64_val(iv):
            return None
        if isinstance(iv, ConstInt):
            if abs(iv.value) <= _EXACT_FLOAT_INT:
                return ctx.emit_pinned_float(float(iv.value))
            return None
        return ctx.emit(IntToFloat, args=[iv], exact=True, state=op.state)
    return None


def _fold_unbox_number_const_float(
        ctx: FoldCtx,
        op: UnboxNumber,
        a: ta.Annotated[Const, ConstOf.of(float)],
) -> FoldResult | None:
    v = a.obj
    if isinstance(v, float):
        return ctx.emit_const_float(v)
    return None


def _fold_unbox_number_const_int(
        ctx: FoldCtx,
        op: UnboxNumber,
        a: ta.Annotated[Const, ConstOf.of(int)],
) -> FoldResult | None:
    v = a.obj
    if isinstance(v, int) and abs(v) <= _EXACT_FLOAT_INT:
        return ctx.emit_pinned_float(float(v))
    return None


def _fold_box_int_unbox(ctx: FoldCtx, op: BoxInt, a: UnboxInt) -> FoldResult | None:
    src = ctx.live_unboxes.get(a)
    if src is not None:
        return ctx.emit(Dup, args=[src], type=int)
    return None


def _fold_box_float_unbox(ctx: FoldCtx, op: BoxFloat, a: UnboxFloat) -> FoldResult | None:
    src = ctx.live_unboxes.get(a)
    if src is not None:
        return ctx.emit(Dup, args=[src], type=float)
    return None


def box_fold_rules() -> RuleSet[FoldCtx, FoldResult]:
    rb = RuleBuilder[FoldCtx, FoldResult](name='fold-box', group='box')
    rb.on(attrs={'maybe_null': False}, priority=10)(_fold_unbox_int_box)
    rb.on(attrs={'maybe_null': False}, priority=10)(_fold_unbox_int_mat)
    rb.on(attrs={'maybe_null': False}, priority=10)(_fold_unbox_int_const)
    rb.on(attrs={'maybe_null': False}, priority=-10)(_track_unbox_int)

    rb.on(attrs={'cls': in_pat(None, int)})(_fold_unbox_int_index_box)
    rb.on(attrs={'cls': in_pat(None, int)})(_fold_unbox_int_index_mat)
    rb.on(attrs={'cls': in_pat(None, int)})(_fold_unbox_int_index_const)

    rb.on(attrs={'maybe_null': False}, priority=10)(_fold_unbox_float_box)
    rb.on(attrs={'maybe_null': False}, priority=10)(_fold_unbox_float_mat)
    rb.on(attrs={'maybe_null': False}, priority=-10)(_track_unbox_float)

    rb.on(_fold_unbox_number_box_float)
    rb.on(_fold_unbox_number_box_int)
    rb.on(_fold_unbox_number_mat)
    rb.on(_fold_unbox_number_const_float)
    rb.on(_fold_unbox_number_const_int)

    rb.on(_fold_box_int_unbox)
    rb.on(_fold_box_float_unbox)
    return rb.build()


# 4. Redundant Close and Guard elimination rules


def _fold_close_noop(ctx: FoldCtx, op: Close, a: Null | BoxBool) -> FoldResult:
    return DROP_OP


def _fold_close_immortal_const(ctx: FoldCtx, op: Close, a: Const) -> FoldResult | None:
    if is_graph_immortal(ctx.graph, a.obj):
        return DROP_OP
    return None


def _fold_guard_is_const(ctx: FoldCtx, op: GuardIs, a: Const) -> FoldResult | None:
    if a.obj is op.obj:
        return DROP_OP
    return None


def _fold_guard_type_known(ctx: FoldCtx, op: GuardType, a: Value) -> FoldResult | None:
    if type_in(op.cls, IMMUTABLE_TYPES) and (a.type is op.cls or _strip_dup(a).type is op.cls):
        return DROP_OP
    return None


def _fold_guard_list_or_tuple(ctx: FoldCtx, op: GuardListOrTuple, a: Value) -> FoldResult | None:
    if a.type is list or a.type is tuple:
        return DROP_OP
    st = _strip_dup(a).type
    if st is list or st is tuple:
        return DROP_OP
    return None


def guard_fold_rules() -> RuleSet[FoldCtx, FoldResult]:
    rb = RuleBuilder[FoldCtx, FoldResult](name='fold-guard', group='guard')
    rb.on(_fold_close_noop)
    rb.on(_fold_close_immortal_const)
    rb.on(_fold_guard_is_const)
    rb.on(_fold_guard_type_known)
    rb.on(_fold_guard_list_or_tuple)
    return rb.build()


# 5. Container / int-key / unboxed-bitop specialization rules


def _fold_contains_set_box_int(
        ctx: FoldCtx,
        op: ta.Annotated[Contains, AttrIn('kind', (set, frozenset))],
        a: ta.Annotated[BoxInt, STRIP_DUP],
        h: Value,
) -> FoldResult | None:
    if is_exact_i64_val(a.args[0]):
        return None
    return ctx.emit(
        ContainsSetInt,
        frozen=op.kind is frozenset,
        negate=op.negate,
        args=[a.args[0], h],
        state=op.state,
    )


def _fold_contains_dict_box_int(
        ctx: FoldCtx,
        op: ta.Annotated[Contains, AttrIn('kind', (dict, frozendict))],
        a: ta.Annotated[BoxInt, STRIP_DUP],
        h: Value,
) -> FoldResult | None:
    if is_exact_i64_val(a.args[0]):
        return None
    return ctx.emit(
        ContainsDictInt,
        frozen=op.kind is frozendict,
        negate=op.negate,
        args=[a.args[0], h],
        state=op.state,
    )


def _fold_container_box_int_key(
        ctx: FoldCtx,
        op: SetAdd | SetDiscard | DictItem | DictGet | StoreDictItem,
        _container: Value,
        a: ta.Annotated[BoxInt, STRIP_DUP],
) -> FoldResult | None:
    if op.args[1].rep is Rep.REF and not is_exact_i64_val(a.args[0]):
        op.args[1] = a.args[0]
        return MUTATED_OP
    return None


def _fold_int_bitop_box_int(
        ctx: FoldCtx,
        op: IntBitLength | IntBitCount,
        a: ta.Annotated[BoxInt, STRIP_DUP],
) -> FoldResult | None:
    if not op.unboxed and not is_exact_i64_val(a.args[0]):
        op.args[0] = a.args[0]
        op.unboxed = True
        return MUTATED_OP
    return None


def _fold_int_mask_const(
        ctx: FoldCtx,
        op: IntMask,
        a: ta.Annotated[Const, STRIP_DUP],
) -> FoldResult | None:
    if type(a.obj) is int:
        return ctx.emit_const_int(a.obj & op.mask)
    return None


def _fold_int_mask_box_int(
        ctx: FoldCtx,
        op: IntMask,
        a: ta.Annotated[BoxInt, STRIP_DUP],
) -> FoldResult | None:
    if is_exact_i64_val(a.args[0]):
        return None
    cm = ctx.emit_const_int(op.mask)
    return ctx.emit(IntBinary, op='and', args=[a.args[0], cm], checked=False, state=None)


def _fold_tuple_int_item_const(
        ctx: FoldCtx,
        op: TupleIntItem,
        tup: Const,
        idx: ConstInt,
) -> FoldResult | None:
    obj = tup.obj
    if type(obj) is tuple and -len(obj) <= idx.value < len(obj):
        val = obj[idx.value]
        if type(val) is int and -_COMPACT_LIMIT <= val < _COMPACT_LIMIT:
            return ctx.emit_const_int(val)
    return None


def _fold_tuple_float_item_const(
        ctx: FoldCtx,
        op: TupleFloatItem,
        tup: Const,
        idx: ConstInt,
) -> FoldResult | None:
    obj = tup.obj
    if type(obj) is tuple and -len(obj) <= idx.value < len(obj):
        val = obj[idx.value]
        if type(val) is float:
            return ctx.emit_pinned_float(val)
    return None


def _fold_bytes_item_const(
        ctx: FoldCtx,
        op: BytesItem,
        raw: Const,
        idx: ConstInt,
) -> FoldResult | None:
    if op.landing is not None:
        return None
    obj = raw.obj
    if type(obj) is bytes and -len(obj) <= idx.value < len(obj):
        return ctx.emit_const_int(obj[idx.value])
    return None


def container_fold_rules() -> RuleSet[FoldCtx, FoldResult]:
    rb = RuleBuilder[FoldCtx, FoldResult](name='fold-container', group='container')
    rb.on(_fold_contains_set_box_int)
    rb.on(_fold_contains_dict_box_int)
    rb.on(exact_args=False)(_fold_container_box_int_key)
    rb.on(_fold_int_bitop_box_int)
    rb.on(_fold_int_mask_const)
    rb.on(_fold_int_mask_box_int)
    rb.on(_fold_tuple_int_item_const)
    rb.on(_fold_tuple_float_item_const)
    rb.on(_fold_bytes_item_const)
    return rb.build()


def default_fold_rules() -> RuleSet[FoldCtx, FoldResult]:
    return RuleSet.of(
        identity_fold_rules(),
        arith_fold_rules(),
        box_fold_rules(),
        guard_fold_rules(),
        container_fold_rules(),
        name='fold_constants',
    )


default_fold_matcher: ta.Callable[[], CompiledMatcher[FoldCtx, FoldResult]] = define_matcher(
    default_fold_rules,
    module=__name__,
)


# 6. Effectful string/bytes block fusions (built on `paal.hir.matching.fusions`)


class BytesSliceToIntFusion(FusionRule):
    """Fuse `BytesSlice(b, lo, hi)` + optional `GuardCFunction` + `BytesToInt` + kills -> `BytesSliceToInt`."""

    @property
    def name(self) -> str:
        return 'bytes-slice-to-int'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (BytesSlice,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if not isinstance(op, BytesSlice) or op.state is None or op in ctx.uses.phi_or_term_used:
            return None

        j = idx + 1
        guards_between: list[GuardCFunction] = []
        bti: BytesToInt | None = None
        while j < len(block.ops):
            nxt = block.ops[j]
            if isinstance(nxt, GuardCFunction) and nxt.args[0] is not op:
                guards_between.append(nxt)
                j += 1
                continue
            if isinstance(nxt, BytesToInt) and nxt.args[0] is op:
                bti = nxt
                break
            break

        if bti is None:
            return None

        skip = frozenset((op, bti, *guards_between))
        scan = scan_graph_uses(ctx.order, op, skip_ops=skip)
        if scan is None:
            return None

        sl_state = op.state
        for g in guards_between:
            g.state = sl_state

        fused = ta.cast(Op, ctx.graph.add(BytesSliceToInt(
            big_endian=bti.big_endian,
            none_mask=op.none_mask,
            args=list(op.args),
            state=sl_state,
        )))
        ctx.repl[bti] = fused
        block.ops[idx:j + 1] = [*guards_between, fused]
        remove_ops_in_order(ctx.order, set(scan.kills))
        return idx + len(guards_between) + 1


def _is_str_ord_or_char_eq_consumer(producer: Op, o: Op) -> bool:
    if isinstance(o, Ord) and o.args[0] is producer:
        return True
    if isinstance(o, StrEqual):
        a0, a1 = o.args[0], o.args[1]
        other = a1 if a0 is producer else a0
        return (
            a0 is not a1 and
            isinstance(other, Const) and
            type(other.obj) is str and
            len(other.obj) == 1
        )
    return False


class TupleIntItemFusion(FusionRule):
    """Fuse `Item(tuple, Const(all_s59_ints), i)` consumed solely by `UnboxInt` + kills -> `TupleIntItem`."""

    @property
    def name(self) -> str:
        return 'tuple-int-item'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (Item,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if (
            not (isinstance(op, Item) and op.kind is tuple and op.state is not None and op.landing is None) or
            op in ctx.uses.phi_or_term_used
        ):
            return None

        tup_v = op.args[0]
        if not (isinstance(tup_v, Const) and type(tup_v.obj) is tuple and 0 < len(tup_v.obj) <= 256):
            return None
        if not all(type(x) is int and -_COMPACT_LIMIT <= x < _COMPACT_LIMIT for x in tup_v.obj):
            return None

        def _ok_state(o: Op) -> bool:
            st = o.state
            if st is None or isinstance(o, Generic) or st.callee is not None:
                return False
            return (
                not any(pv is op for _, pv in st.pending) and
                not any(lv is op for _, lv in st.live) and
                not any(dv is op for dv in st.drops) and
                not any(e.value is op and e.local is not None for e in st.stack)
            )

        scan = scan_graph_uses(
            ctx.order,
            op,
            match_consumer=lambda o: isinstance(o, UnboxInt) and not o.maybe_null and o.args[0] is op,
            allow_consumer_state=_ok_state,
        )
        if scan is None or not scan.consumers:
            return None

        ti_op = ta.cast(Op, ctx.graph.add(TupleIntItem(
            args=[tup_v, op.args[1]],
            non_neg=op.non_neg,
            state=op.state,
        )))
        block.ops[idx] = ti_op
        kill_set: set[Op] = set(scan.kills)
        for _ob, cons in scan.consumers:
            ctx.repl[cons] = ti_op
            kill_set.add(cons)

        for ob in ctx.order:
            for o in ob.ops:
                if o in kill_set or o is ti_op or o.state is None:
                    continue
                st = o.state
                if any(e.value is op for e in st.stack):
                    o.state = FrameState(
                        st.instr,
                        tuple(
                            StackEntry(ti_op, owned=False, local=None) if e.value is op else e
                            for e in st.stack
                        ),
                        st.pending,
                        st.live,
                        st.drops,
                        st.callee,
                    )

        remove_ops_in_order(ctx.order, kill_set)
        return idx + 1


class TupleFloatItemFusion(FusionRule):
    """Fuse `Item(tuple, Const(all_floats), i)` consumed solely by `UnboxFloat`/`UnboxNumber` + kills."""

    @property
    def name(self) -> str:
        return 'tuple-float-item'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (Item,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if (
            not (isinstance(op, Item) and op.kind is tuple and op.state is not None and op.landing is None) or
            op in ctx.uses.phi_or_term_used
        ):
            return None

        tup_v = op.args[0]
        if not (isinstance(tup_v, Const) and type(tup_v.obj) is tuple and 0 < len(tup_v.obj) <= 256):
            return None
        if not all(type(x) is float for x in tup_v.obj):
            return None

        def _ok_state(o: Op) -> bool:
            st = o.state
            if st is None or isinstance(o, Generic) or st.callee is not None:
                return False
            return (
                not any(pv is op for _, pv in st.pending) and
                not any(lv is op for _, lv in st.live) and
                not any(dv is op for dv in st.drops) and
                not any(e.value is op and e.local is not None for e in st.stack)
            )

        scan = scan_graph_uses(
            ctx.order,
            op,
            match_consumer=lambda o: (
                isinstance(o, (UnboxFloat, UnboxNumber)) and
                not getattr(o, 'maybe_null', False) and
                o.args[0] is op
            ),
            allow_consumer_state=_ok_state,
        )
        if scan is None or not scan.consumers:
            return None

        tf_op = ta.cast(Op, ctx.graph.add(TupleFloatItem(
            args=[tup_v, op.args[1]],
            non_neg=op.non_neg,
            state=op.state,
        )))
        block.ops[idx] = tf_op
        kill_set: set[Op] = set(scan.kills)
        for _ob, cons in scan.consumers:
            ctx.repl[cons] = tf_op
            kill_set.add(cons)

        for ob in ctx.order:
            for o in ob.ops:
                if o in kill_set or o is tf_op or o.state is None:
                    continue
                st = o.state
                if any(e.value is op for e in st.stack):
                    o.state = FrameState(
                        st.instr,
                        tuple(
                            StackEntry(tf_op, owned=False, local=None) if e.value is op else e
                            for e in st.stack
                        ),
                        st.pending,
                        st.live,
                        st.drops,
                        st.callee,
                    )

        remove_ops_in_order(ctx.order, kill_set)
        return idx + 1


class StrOrdItemFusion(FusionRule):
    """Fuse `Item(str, s, i)` consumed solely by `Ord` / `StrEqual(1-char)` + kills -> `StrOrdItem`."""

    @property
    def name(self) -> str:
        return 'str-ord-item'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (Item,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if (
            not (isinstance(op, Item) and op.kind is str and op.state is not None and op.landing is None) or
            op in ctx.uses.phi_or_term_used
        ):
            return None

        scan = scan_graph_uses(
            ctx.order,
            op,
            match_consumer=lambda o: _is_str_ord_or_char_eq_consumer(op, o),
            allow_consumer_state=lambda o: isinstance(o, Ord) and o.args[0] is op,
        )
        if scan is None or not scan.consumers:
            return None

        ord_op = ta.cast(Op, ctx.graph.add(StrOrdItem(args=list(op.args), state=op.state)))
        block.ops[idx] = ord_op
        kill_set: set[Op] = set(scan.kills)
        for ob, cons in scan.consumers:
            if isinstance(cons, Ord):
                ctx.repl[cons] = ord_op
                kill_set.add(cons)
            elif isinstance(cons, StrEqual):
                other = cons.args[1] if cons.args[0] is op else cons.args[0]
                if not isinstance(other, Const) or not isinstance(other.obj, str):
                    continue
                ci = ta.cast(Op, ctx.graph.add(ConstInt(value=ord(other.obj))))
                cmp_op = ta.cast(Op, ctx.graph.add(IntCompare(
                    cond='ne' if cons.negate else 'eq',
                    args=[ord_op, ci],
                )))
                c_idx = ob.ops.index(cons)
                ob.ops[c_idx:c_idx + 1] = [ci, cmp_op]
                ctx.repl[cons] = cmp_op

        remove_ops_in_order(ctx.order, kill_set)
        return idx + 1


class ByteArrayExtendZeroFusion(FusionRule):
    """Fuse `BytesNew(k)` + `ByteArrayExtend(ba, tmp)` + kills -> `ByteArrayExtendZero(ba, k)`."""

    @property
    def name(self) -> str:
        return 'bytearray-extend-zero'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (BytesNew, ByteArrayNew)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if not isinstance(op, (BytesNew, ByteArrayNew)) or op.state is None or op in ctx.uses.phi_or_term_used:
            return None

        j = idx + 1
        guards_between: list[Op] = []
        ext: ByteArrayExtend | None = None
        while j < len(block.ops):
            nxt = block.ops[j]
            if isinstance(nxt, GuardType) and nxt.args[0] is not op:
                guards_between.append(nxt)
                j += 1
                continue
            if isinstance(nxt, ByteArrayExtend) and nxt.args[1] is op and nxt.args[0] is not op:
                ext = nxt
                break
            break

        if ext is None:
            return None

        skip = frozenset((op, ext, *guards_between))
        scan = scan_graph_uses(ctx.order, op, skip_ops=skip)
        if scan is None:
            return None

        op_state = op.state
        for g in guards_between:
            g.state = op_state

        fused = ta.cast(Op, ctx.graph.add(ByteArrayExtendZero(
            args=[ext.args[0], op.args[0]],
            state=op_state,
        )))
        block.ops[idx:j + 1] = [*guards_between, fused]
        remove_ops_in_order(ctx.order, set(scan.kills))
        return idx + len(guards_between) + 1


@locked_cached_nullary
def default_fold_fusions() -> FusionRuleSet:
    return FusionRuleSet.of(
        BytesSliceToIntFusion(),
        ByteArrayExtendZeroFusion(),
        StrOrdItemFusion(),
        TupleIntItemFusion(),
        TupleFloatItemFusion(),
        name='fold_fusions',
    )
