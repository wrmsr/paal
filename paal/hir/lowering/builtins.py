"""
Instructions on objects of the builtin types: strs compared, a dict known to be empty, a truth read off the object,
an item of a sequence by a machine int, a cell that holds what it held.
"""
import collections

from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import AllocInstance
from ..ir.ops import BoxBool
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import BytesItem
from ..ir.ops import Const
from ..ir.ops import Contains
from ..ir.ops import CopyFreeVars
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import GuardCell
from ..ir.ops import GuardEmptyDict
from ..ir.ops import GuardTupleLen
from ..ir.ops import Item
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import Null
from ..ir.ops import StoreListInt
from ..ir.ops import StrEqual
from ..ir.ops import Truth
from ..ir.ops import TupleItem
from ..ir.ops import UnpackItem
from ..ir.ops import UnpackList
from .rules import Emitter
from .rules import lowers


##


_OBJ = object_layout()
_LONG = _rt.get_long_layout()


@lowers(StrEqual)
def _str_equal(e: Emitter, op: StrEqual) -> MirValue | None:
    # _PyUnicode_Equal: 1 where the two are the same str or hold the same text - the object first, so the one-
    # character strs the interpreter keeps one of are settled there - else 0.
    b = e.b
    equal = check.not_none(b.call(
        e.helper('_PyUnicode_Equal'), [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))], ty=Ty.W))
    return b.cmp('ceqw' if op.negate else 'cnew', equal, 0, ty=Ty.W)


@lowers(GuardCell)
def _guard_cell(e: Emitter, op: GuardCell) -> MirValue | None:
    b = e.b
    held = b.load(b.copy(id(op.cell) + _OBJ.cell_ref_offset), ty=Ty.L)
    e.must(b.cmp('ceql', held, id(op.obj), ty=Ty.W), check.not_none(op.state))
    return None


@lowers(GuardEmptyDict)
def _guard_empty_dict(e: Emitter, op: GuardEmptyDict) -> MirValue | None:
    # exactly a dict (a subclass may say anything of its keys), holding nothing - read as the interpreter's own
    # merge would read it, at some moment
    b = e.b
    obj = e.obj(op.args[0])
    state = check.not_none(op.state)
    e.must(b.cmp('ceql', b.load(b.add(obj, _OBJ.ob_type_offset), ty=Ty.L), _OBJ.dict_type_addr, ty=Ty.W), state)
    e.must(b.cmp('ceql', b.load(b.add(obj, _OBJ.dict_used_offset), ty=Ty.L), 0, ty=Ty.W), state)
    return None


# where each type keeps what its truth is: a size that is nothing or something
_SIZES: dict[type, int] = {
    list: _OBJ.var_size_offset,
    tuple: _OBJ.var_size_offset,
    bytes: _OBJ.var_size_offset,
    bytearray: _OBJ.var_size_offset,
    str: _OBJ.unicode_length_offset,
    dict: _OBJ.dict_used_offset,
    set: _OBJ.set_used_offset,
    frozenset: _OBJ.set_used_offset,
}


@lowers(Truth)
def _truth(e: Emitter, op: Truth) -> MirValue | None:
    b = e.b
    obj = e.obj(op.args[0])
    if op.kind is int:
        # (!_PyLong_IsZero: the tag's sign bits)
        sign = b.and_(b.load(b.add(obj, _LONG['tag_offset']), ty=Ty.L), _OBJ.long_sign_mask)
        return b.cmp('cnel', sign, _OBJ.long_sign_zero, ty=Ty.W)
    if op.kind is collections.deque:
        size = check.not_none(b.call(e.helper('paal_deque_len'), [(Ty.L, obj)], ty=Ty.L))
        return b.cmp('cnel', size, 0, ty=Ty.W)
    return b.cmp('cnel', b.load(b.add(obj, _SIZES[op.kind]), ty=Ty.L), 0, ty=Ty.W)


@lowers(Length)
def _length(e: Emitter, op: Length) -> MirValue | None:
    b = e.b
    obj = e.obj(op.args[0])
    if op.kind is collections.deque:
        size = check.not_none(b.call(e.helper('paal_deque_len'), [(Ty.L, obj)], ty=Ty.L))
    elif op.kind is not None:
        size = b.load(b.add(obj, _SIZES[op.kind]), ty=Ty.L)
    else:
        size = check.not_none(b.call(e.helper('paal_fast_len'), [(Ty.L, obj)], ty=Ty.L))
    # Unsigned < compact_value_limit rejects both -1 (not a built-in sized container) and huge >= 2**30 lengths.
    e.must(b.cmp('cultl', size, _LONG['compact_value_limit'], ty=Ty.W), check.not_none(op.state))
    return size


@lowers(DictItem)
def _dict_item(e: Emitter, op: DictItem) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    if op.landing is not None:
        item = check.not_none(b.call(
            e.helper('paal_dict_get_status'), [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))], ty=Ty.L))
        e.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
        there, absent = e.cont(), e.cont(cold=True)
        b.jnz_nonnull(item, there, absent)
        b.block(absent, cold=True)
        e.land(op.landing, state)
        b.block(there)
        return b.sr_steal(item)
    item = check.not_none(b.call(
        e.helper('paal_dict_get_exact'), [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))], ty=Ty.L))
    e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
    return b.sr_steal(item)


@lowers(DictGet)
def _dict_get(e: Emitter, op: DictGet) -> MirValue | None:
    b = e.b
    item = check.not_none(b.call(
        e.helper('paal_dict_get_default_exact'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(item)


@lowers(Contains)
def _contains(e: Emitter, op: Contains) -> MirValue | None:
    b = e.b
    needle, haystack = e.obj(op.args[0]), e.obj(op.args[1])
    if op.kind is str:
        rc = check.not_none(b.call(e.helper('paal_contains_str'), [(Ty.L, haystack), (Ty.L, needle)], ty=Ty.W))
    elif op.kind is frozenset:
        rc = check.not_none(b.call(
            e.helper('paal_contains_frozenset_pure'), [(Ty.L, haystack), (Ty.L, needle)], ty=Ty.W))
    elif op.kind is dict:
        rc = check.not_none(b.call(e.helper('paal_contains_dict_exact'), [(Ty.L, haystack), (Ty.L, needle)], ty=Ty.W))
        e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
    else:
        check.state(op.kind is None)
        rc = check.not_none(b.call(e.helper('paal_contains_pure'), [(Ty.L, haystack), (Ty.L, needle)], ty=Ty.W))
        e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
    return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)


_ITEMS: dict[type, str] = {tuple: 'paal_tuple_item', list: 'paal_list_item', str: 'paal_str_item'}


@lowers(Item)
def _item(e: Emitter, op: Item) -> MirValue | None:
    # The runtime's (helpers.cc): the bounds, the index from the end, and - a list's - the read another thread may
    # be racing, in one place for every site; a counted reference, or nothing where the interpreter is to answer.
    b = e.b
    item = check.not_none(b.call(
        e.helper(_ITEMS[op.kind]), [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1]))], ty=Ty.L))
    e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(item)


@lowers(BytesItem)
def _bytes_item(e: Emitter, op: BytesItem) -> MirValue | None:
    b = e.b
    val = check.not_none(b.call(
        e.helper('paal_bytes_item'), [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1]))], ty=Ty.L))
    e.must(b.cmp('csgel', val, 0, ty=Ty.W), check.not_none(op.state))
    return val


def _steal_ref(e: Emitter, arg: object, owned: bool) -> MirValue:
    # Owned stackrefs (or already deferred Const/Null/BoxBool) pass straight through; borrowed locals/refs are tagged
    # borrowed so PyStackRef_AsPyObjectSteal takes a fresh ref without touching the caller's borrow.
    v = e.val(arg)  # type: ignore[arg-type]
    if owned or isinstance(arg, (Const, Null, BoxBool)):
        return v
    return e.b.sr_borrow(v)


@lowers(BuildTuple)
def _build_tuple(e: Emitter, op: BuildTuple) -> MirValue | None:
    b = e.b
    n = len(op.args)
    for i, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
        b.store(_steal_ref(e, arg, owned), b.add(e.scratch, 8 * i), ty=Ty.L)
    made = check.not_none(b.call(
        e.helper('paal_make_tuple_steal'), [(Ty.L, e.scratch), (Ty.L, MirConst(n))], ty=Ty.L))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(BuildList)
def _build_list(e: Emitter, op: BuildList) -> MirValue | None:
    b = e.b
    n = len(op.args)
    if n == 0:
        made = check.not_none(b.call(e.helper('PyList_New'), [(Ty.L, MirConst(0))], ty=Ty.L))
    else:
        for i, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
            b.store(_steal_ref(e, arg, owned), b.add(e.scratch, 8 * i), ty=Ty.L)
        made = check.not_none(b.call(
            e.helper('paal_make_list_steal'), [(Ty.L, e.scratch), (Ty.L, MirConst(n))], ty=Ty.L))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(ListAppend)
def _list_append(e: Emitter, op: ListAppend) -> MirValue | None:
    b = e.b
    lst, item = op.args
    rc = check.not_none(b.call(
        e.helper('paal_list_append_steal'),
        [(Ty.L, e.obj(lst)), (Ty.L, _steal_ref(e, item, op.owned))],
        ty=Ty.W,
    ))
    ok = e.cont()
    b.jnz(b.cmp('csltw', rc, 0, ty=Ty.W), e.oom(), ok)
    b.block(ok)
    return None


@lowers(StoreListInt)
def _store_list_int(e: Emitter, op: StoreListInt) -> MirValue | None:
    b = e.b
    lst, idx, val = op.args
    old = check.not_none(b.call(
        e.helper('paal_store_subscr_list_int_keep'),
        [(Ty.L, e.obj(lst)), (Ty.L, e.val(idx)), (Ty.L, _steal_ref(e, val, op.owned))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', old, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(old)


@lowers(GuardTupleLen)
def _guard_tuple_len(e: Emitter, op: GuardTupleLen) -> MirValue | None:
    b = e.b
    size = b.load(b.add(e.obj(op.args[0]), _OBJ.var_size_offset), ty=Ty.L)
    e.must(b.cmp('ceql', size, op.size, ty=Ty.W), check.not_none(op.state))
    return None


@lowers(TupleItem)
def _tuple_item(e: Emitter, op: TupleItem) -> MirValue | None:
    b = e.b
    return b.sr_new(b.load(b.add(e.obj(op.args[0]), _OBJ.tuple_items_offset + 8 * op.index), ty=Ty.L))


@lowers(UnpackList)
def _unpack_list(e: Emitter, op: UnpackList) -> MirValue | None:
    b = e.b
    ok = check.not_none(b.call(
        e.helper('paal_unpack_list'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, MirConst(op.size)), (Ty.L, e.scratch)],
        ty=Ty.W,
    ))
    e.must(ok, check.not_none(op.state))
    return None


@lowers(UnpackItem)
def _unpack_item(e: Emitter, op: UnpackItem) -> MirValue | None:
    b = e.b
    return b.load(b.add(e.scratch, 8 * op.index), ty=Ty.L)


@lowers(BuildEmptyDict)
def _build_empty_dict(e: Emitter, op: BuildEmptyDict) -> MirValue | None:
    b = e.b
    made = check.not_none(b.call(e.helper('PyDict_New'), [], ty=Ty.L))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(AllocInstance)
def _alloc_instance(e: Emitter, op: AllocInstance) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    obj = check.not_none(b.call(e.helper('paal_alloc_instance'), [(Ty.L, MirConst(id(op.cls)))], ty=Ty.L))
    ok, err = e.cont(), e.cont(cold=True)
    b.jnz_nonnull(obj, ok, err)
    b.block(err, cold=True)
    if state.callee is not None:
        e.emit_pure_callee_raised(op.instr, state)
    else:
        exc = check.not_none(b.call(e.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
        e.call_out_aside(op.instr, state)
        b.call(e.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
        b.jmp(e.raised(op.instr, state))
    b.block(ok)
    return b.sr_steal(obj)


@lowers(CopyFreeVars)
def _copy_free_vars(e: Emitter, op: CopyFreeVars) -> MirValue | None:
    b = e.b
    func = b.sr_as_obj_borrow(b.load(b.add(e.frame, _OBJ.frame_funcobj_offset), ty=Ty.L))
    closure = b.load(b.add(func, _OBJ.function_closure_offset), ty=Ty.L)
    for i in range(op.count):
        cell = b.load(b.add(closure, _OBJ.tuple_items_offset + 8 * i), ty=Ty.L)
        b.store(b.sr_new(cell), e.local_slot(op.base + i), ty=Ty.L)
    return None
