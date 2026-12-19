"""Guards, polymorphic equality, truthiness, and container length lowering."""
import array
import collections
import ctypes as ct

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
from ..rules import Emitter
from ..rules import lowers
from .common import FLOAT
from .common import LONG
from .common import OBJ
from .common import deque_len_call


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


@lowers(PolyEq)
def _poly_eq(e: Emitter, op: PolyEq) -> MirValue | None:
    b = e.b
    if op.mode == 'empty_list':
        res = check.not_none(b.call(e.helper('ll_poly_eq_empty_list'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.W))
    elif op.mode == 'empty_dict':
        res = check.not_none(b.call(e.helper('ll_poly_eq_empty_dict'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.W))
    elif op.mode == 'none':
        res = check.not_none(b.call(e.helper('ll_poly_eq_none'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.W))
    elif op.mode == 'str':
        res = check.not_none(b.call(
            e.helper('ll_poly_eq_str'), [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))], ty=Ty.W,
        ))
    else:
        res = check.not_none(b.call(
            e.helper('ll_poly_eq_obj'), [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))], ty=Ty.W,
        ))
    e.must(b.cmp('csgew', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.cmp('ceqw' if op.negate else 'cnew', res, 0, ty=Ty.W)


@lowers(GuardCell)
def _guard_cell(e: Emitter, op: GuardCell) -> MirValue | None:
    b = e.b
    held = b.load(b.copy(id(op.cell) + OBJ.cell_ref_offset), ty=Ty.L)
    e.must(b.cmp('ceql', held, id(op.obj), ty=Ty.W), check.not_none(op.state))
    return None


@lowers(GuardFieldIs)
def _guard_field_is(e: Emitter, op: GuardFieldIs) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    obj = e.obj(op.args[0])
    if op.valid_offset:
        e.must(b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed'), state)
    held = b.load(b.add(obj, op.offset), ty=Ty.L)
    e.must(b.cmp('ceql', held, id(op.obj), ty=Ty.W), state)
    return None


@lowers(GuardCFunction)
def _guard_cfunction(e: Emitter, op: GuardCFunction) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    obj = e.obj(op.args[0])
    tp = b.load(b.add(obj, OBJ.ob_type_offset), ty=Ty.L)
    e.must(b.cmp('ceql', tp, b.copy(OBJ.builtin_function_type_addr), ty=Ty.W), state)
    ml = ct.c_void_p.from_address(id(op.func) + OBJ.cfunction_ml_offset).value or 0
    cself = ct.c_void_p.from_address(id(op.func) + OBJ.cfunction_self_offset).value or 0
    e.must(b.cmp('ceql', b.load(b.add(obj, OBJ.cfunction_ml_offset), ty=Ty.L), b.copy(ml), ty=Ty.W), state)
    e.must(b.cmp('ceql', b.load(b.add(obj, OBJ.cfunction_self_offset), ty=Ty.L), b.copy(cself), ty=Ty.W), state)
    return None


@lowers(GuardEmptyDict)
def _guard_empty_dict(e: Emitter, op: GuardEmptyDict) -> MirValue | None:
    b = e.b
    obj = e.obj(op.args[0])
    state = check.not_none(op.state)
    e.must(b.cmp('ceql', b.load(b.add(obj, OBJ.ob_type_offset), ty=Ty.L), OBJ.dict_type_addr, ty=Ty.W), state)
    e.must(b.cmp('ceql', b.load(b.add(obj, OBJ.dict_used_offset), ty=Ty.L), 0, ty=Ty.W), state)
    return None


@lowers(GuardListOrTuple)
def _guard_list_or_tuple(e: Emitter, op: GuardListOrTuple) -> MirValue | None:
    b = e.b
    tp = b.load(b.add(e.obj(op.args[0]), OBJ.ob_type_offset), ty=Ty.L)
    ok = b.or_(
        b.cmp('ceql', tp, OBJ.list_type_addr, ty=Ty.W),
        b.cmp('ceql', tp, OBJ.tuple_type_addr, ty=Ty.W),
        ty=Ty.W,
    )
    e.must(ok, check.not_none(op.state))
    return None


@lowers(AbcToken)
def _abc_token(e: Emitter, op: AbcToken) -> MirValue | None:
    b = e.b
    val = b.load(b.copy(op.addr), ty=Ty.L)
    e.must(b.cmp('cultl', val, LONG['compact_value_limit'], ty=Ty.W), check.not_none(op.state))
    return val


@lowers(Truth)
def _truth(e: Emitter, op: Truth) -> MirValue | None:
    b = e.b
    obj = e.obj(op.args[0])
    if op.kind is int:
        sign = b.and_(b.load(b.add(obj, LONG['tag_offset']), ty=Ty.L), OBJ.long_sign_mask)
        return b.cmp('cnel', sign, OBJ.long_sign_zero, ty=Ty.W)

    if op.kind is float:
        bits = b.load(b.add(obj, FLOAT['fval_offset']), ty=Ty.L)
        return b.cmp('cnel', b.shl(bits, 1), 0, ty=Ty.W)

    if op.kind is collections.deque:
        size = deque_len_call(e, obj)
        return b.cmp('cnel', size, 0, ty=Ty.W)

    return b.cmp('cnel', b.load(b.add(obj, _SIZES[op.kind]), ty=Ty.L, atomic='relaxed'), 0, ty=Ty.W)


@lowers(Length)
def _length(e: Emitter, op: Length) -> MirValue | None:
    b = e.b
    obj = e.obj(op.args[0])
    if op.kind is collections.deque:
        size = deque_len_call(e, obj)
    elif op.kind is not None:
        size = b.load(b.add(obj, _SIZES[op.kind]), ty=Ty.L, atomic='relaxed')
    else:
        size = check.not_none(b.call(e.helper('ll_fast_len'), [(Ty.L, obj)], ty=Ty.L))

    e.must(b.cmp('cultl', size, LONG['compact_value_limit'], ty=Ty.W), check.not_none(op.state))
    return size


@lowers(GuardNonNull)
def _guard_non_null(e: Emitter, op: GuardNonNull) -> MirValue | None:
    if e.frameless is not None and e.frameless.is_unboxed_load(op.args[0]):
        return None
    b = e.b
    e.must(b.cmp('cnel', e.val(op.args[0]), OBJ.stackref_null, ty=Ty.W), check.not_none(op.state))
    return None


@lowers(GuardTupleLen)
def _guard_tuple_len(e: Emitter, op: GuardTupleLen) -> MirValue | None:
    b = e.b
    size = b.load(b.add(e.obj(op.args[0]), OBJ.var_size_offset), ty=Ty.L)
    e.must(b.cmp('ceql', size, op.size, ty=Ty.W), check.not_none(op.state))
    return None
