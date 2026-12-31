"""Guards, polymorphic equality, truthiness, and container length lowering."""
import array
import collections
import ctypes as ct
import typing as ta

from ....mir.nodes import ScalarConst
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import AbcToken
from ...ir.ops import GuardCell
from ...ir.ops import GuardCFunction
from ...ir.ops import GuardEmptyDict
from ...ir.ops import GuardFieldIs
from ...ir.ops import GuardListOrTuple
from ...ir.ops import GuardNonNull
from ...ir.ops import GuardTupleLen
from ...ir.ops import Length
from ...ir.ops import PolyEq
from ...ir.ops import Truth
from ..assets import RuntimeAssets
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter
from ..rules import lowers
from .common import FLOAT
from .common import LONG
from .common import OBJ
from .common import deque_len_call


if ta.TYPE_CHECKING:
    from ..context import LowerRuleCtx


##


_SIZES: frozendict[type, int] = frozendict({
    list: OBJ.var_size_offset,
    tuple: OBJ.var_size_offset,
    bytes: OBJ.var_size_offset,
    bytearray: OBJ.var_size_offset,
    array.array: OBJ.var_size_offset,
    str: OBJ.unicode_length_offset,
    dict: OBJ.dict_used_offset,
    frozendict: OBJ.dict_used_offset,
    set: OBJ.set_used_offset,
    frozenset: OBJ.set_used_offset,
})


class GuardLowering:
    """Narrow capability-injected lowering for type/cell/container guards, truthiness, and lengths."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            guards: GuardDeoptSink,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._guards = guards

    def poly_eq(self, op: PolyEq) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        if op.mode == 'empty_list':
            res = check.not_none(b.call(assets.helper('ll_poly_eq_empty_list'), [(Ty.L, mir.obj(op.args[0]))], ty=Ty.W))
        elif op.mode == 'empty_dict':
            res = check.not_none(b.call(assets.helper('ll_poly_eq_empty_dict'), [(Ty.L, mir.obj(op.args[0]))], ty=Ty.W))
        elif op.mode == 'none':
            res = check.not_none(b.call(assets.helper('ll_poly_eq_none'), [(Ty.L, mir.obj(op.args[0]))], ty=Ty.W))
        elif op.mode == 'str':
            res = check.not_none(b.call(
                assets.helper('ll_poly_eq_str'),
                [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
                ty=Ty.W,
            ))
        else:
            res = check.not_none(b.call(
                assets.helper('ll_poly_eq_obj'),
                [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
                ty=Ty.W,
            ))
        self._guards.must(b.cmp('csgew', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.cmp('ceqw' if op.negate else 'cnew', res, 0, ty=Ty.W)

    def guard_cell(self, op: GuardCell) -> MirValue | None:
        b = self._mir.b
        held = b.load(b.copy(id(op.cell) + OBJ.cell_ref_offset), ty=Ty.L)
        self._guards.must(b.cmp('ceql', held, id(op.obj), ty=Ty.W), check.not_none(op.state))
        return None

    def guard_field_is(self, op: GuardFieldIs) -> MirValue | None:
        mir = self._mir
        guards = self._guards
        b = mir.b
        state = check.not_none(op.state)
        obj = mir.obj(op.args[0])
        if op.valid_offset:
            guards.must(b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed'), state)
        held = b.load(b.add(obj, op.offset), ty=Ty.L)
        guards.must(b.cmp('ceql', held, id(op.obj), ty=Ty.W), state)
        return None

    def guard_cfunction(self, op: GuardCFunction) -> MirValue | None:
        mir = self._mir
        guards = self._guards
        b = mir.b
        state = check.not_none(op.state)
        obj = mir.obj(op.args[0])
        tp = b.load(b.add(obj, OBJ.ob_type_offset), ty=Ty.L)
        guards.must(b.cmp('ceql', tp, b.copy(OBJ.builtin_function_type_addr), ty=Ty.W), state)
        ml = ct.c_void_p.from_address(id(op.func) + OBJ.cfunction_ml_offset).value or 0
        cself = ct.c_void_p.from_address(id(op.func) + OBJ.cfunction_self_offset).value or 0
        guards.must(b.cmp('ceql', b.load(b.add(obj, OBJ.cfunction_ml_offset), ty=Ty.L), b.copy(ml), ty=Ty.W), state)
        guards.must(
            b.cmp('ceql', b.load(b.add(obj, OBJ.cfunction_self_offset), ty=Ty.L), b.copy(cself), ty=Ty.W),
            state,
        )
        return None

    def guard_empty_dict(self, op: GuardEmptyDict) -> MirValue | None:
        mir = self._mir
        guards = self._guards
        b = mir.b
        obj = mir.obj(op.args[0])
        state = check.not_none(op.state)
        guards.must(b.cmp('ceql', b.load(b.add(obj, OBJ.ob_type_offset), ty=Ty.L), OBJ.dict_type_addr, ty=Ty.W), state)
        guards.must(b.cmp('ceql', b.load(b.add(obj, OBJ.dict_used_offset), ty=Ty.L), 0, ty=Ty.W), state)
        return None

    def guard_list_or_tuple(self, op: GuardListOrTuple) -> MirValue | None:
        mir = self._mir
        b = mir.b
        tp = b.load(b.add(mir.obj(op.args[0]), OBJ.ob_type_offset), ty=Ty.L)
        ok = b.or_(
            b.cmp('ceql', tp, OBJ.list_type_addr, ty=Ty.W),
            b.cmp('ceql', tp, OBJ.tuple_type_addr, ty=Ty.W),
            ty=Ty.W,
        )
        self._guards.must(ok, check.not_none(op.state))
        return None

    def abc_token(self, op: AbcToken) -> MirValue | None:
        b = self._mir.b
        val = b.load(b.copy(op.addr), ty=Ty.L)
        self._guards.must(
            b.cmp('cultl', val, ScalarConst(LONG['compact_value_limit']), ty=Ty.W),
            check.not_none(op.state),
        )
        return val

    def truth(self, op: Truth) -> MirValue | None:
        mir = self._mir
        b = mir.b
        obj = mir.obj(op.args[0])
        if op.kind is int:
            sign = b.and_(b.load(b.add(obj, LONG['tag_offset']), ty=Ty.L), OBJ.long_sign_mask)
            return b.cmp('cnel', sign, OBJ.long_sign_zero, ty=Ty.W)

        if op.kind is float:
            bits = b.load(b.add(obj, FLOAT['fval_offset']), ty=Ty.L)
            return b.cmp('cnel', b.shl(bits, 1), 0, ty=Ty.W)

        if op.kind is collections.deque:
            size = deque_len_call(mir, obj)
            return b.cmp('cnel', size, 0, ty=Ty.W)

        return b.cmp('cnel', b.load(b.add(obj, _SIZES[op.kind]), ty=Ty.L, atomic='relaxed'), 0, ty=Ty.W)

    def length(self, op: Length) -> MirValue | None:
        mir = self._mir
        b = mir.b
        obj = mir.obj(op.args[0])
        if op.kind is collections.deque:
            size = deque_len_call(mir, obj)
        elif op.kind is not None:
            size = b.load(b.add(obj, _SIZES[op.kind]), ty=Ty.L, atomic='relaxed')
        else:
            size = check.not_none(b.call(self._assets.helper('ll_fast_len'), [(Ty.L, obj)], ty=Ty.L))

        self._guards.must(
            b.cmp('cultl', size, ScalarConst(LONG['compact_value_limit']), ty=Ty.W),
            check.not_none(op.state),
        )
        return size

    def guard_non_null(self, op: GuardNonNull) -> MirValue | None:
        mir = self._mir
        if (fl_st := mir.fl_state) is not None and fl_st.is_unboxed_load(op.args[0]):
            return None
        b = mir.b
        self._guards.must(b.cmp('cnel', mir.val(op.args[0]), OBJ.stackref_null, ty=Ty.W), check.not_none(op.state))
        return None

    def guard_tuple_len(self, op: GuardTupleLen) -> MirValue | None:
        mir = self._mir
        b = mir.b
        size = b.load(b.add(mir.obj(op.args[0]), OBJ.var_size_offset), ty=Ty.L)
        self._guards.must(b.cmp('ceql', size, op.size, ty=Ty.W), check.not_none(op.state))
        return None


##


@lowers(PolyEq)
def _poly_eq(lo: LowerRuleCtx, op: PolyEq) -> MirValue | None:
    return lo.builtins.guards.poly_eq(op)


@lowers(GuardCell)
def _guard_cell(lo: LowerRuleCtx, op: GuardCell) -> MirValue | None:
    return lo.builtins.guards.guard_cell(op)


@lowers(GuardFieldIs)
def _guard_field_is(lo: LowerRuleCtx, op: GuardFieldIs) -> MirValue | None:
    return lo.builtins.guards.guard_field_is(op)


@lowers(GuardCFunction)
def _guard_cfunction(lo: LowerRuleCtx, op: GuardCFunction) -> MirValue | None:
    return lo.builtins.guards.guard_cfunction(op)


@lowers(GuardEmptyDict)
def _guard_empty_dict(lo: LowerRuleCtx, op: GuardEmptyDict) -> MirValue | None:
    return lo.builtins.guards.guard_empty_dict(op)


@lowers(GuardListOrTuple)
def _guard_list_or_tuple(lo: LowerRuleCtx, op: GuardListOrTuple) -> MirValue | None:
    return lo.builtins.guards.guard_list_or_tuple(op)


@lowers(AbcToken)
def _abc_token(lo: LowerRuleCtx, op: AbcToken) -> MirValue | None:
    return lo.builtins.guards.abc_token(op)


@lowers(Truth)
def _truth(lo: LowerRuleCtx, op: Truth) -> MirValue | None:
    return lo.builtins.guards.truth(op)


@lowers(Length)
def _length(lo: LowerRuleCtx, op: Length) -> MirValue | None:
    return lo.builtins.guards.length(op)


@lowers(GuardNonNull)
def _guard_non_null(lo: LowerRuleCtx, op: GuardNonNull) -> MirValue | None:
    return lo.builtins.guards.guard_non_null(op)


@lowers(GuardTupleLen)
def _guard_tuple_len(lo: LowerRuleCtx, op: GuardTupleLen) -> MirValue | None:
    return lo.builtins.guards.guard_tuple_len(op)
