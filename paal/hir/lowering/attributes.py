"""
The attribute instructions' rules: what is read off an object, or off a class, past the guards that say where it is.
"""
from ... import _rt
from ...cpy.layout import object_layout
from ...llpy import emit_inline
from ...llpy.lib.mappings import store_attr_slot_keep_fast_inline as _ll_store_attr_slot_keep_fast_inline
from ...llpy.lib.mappings import store_attr_values_fresh_inline as _ll_store_attr_values_fresh_inline
from ...llpy.lib.mappings import store_attr_values_keep_fast_inline as _ll_store_attr_values_keep_fast_inline
from ...llpy.types import MTYPES as _LL_MTYPES
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import BoxBool
from ..ir.ops import Const
from ..ir.ops import DeleteField
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardNoDict
from ..ir.ops import GuardVersionSet
from ..ir.ops import IsTypeVersion
from ..ir.ops import LoadClass
from ..ir.ops import LoadGetSet
from ..ir.ops import LoadMember
from ..ir.ops import LoadTupleItem
from ..ir.ops import LoadTypeName
from ..ir.ops import MakeBoundMethod
from ..ir.ops import Null
from ..ir.ops import StoreField
from ..ir.ops import StoreMember
from ..ir.reps import Rep
from ..lifting.tracking import IMMUTABLE_TYPES
from .rules import Emitter
from .rules import lowers


##


_OBJ = object_layout()
_TYPE = _rt.get_type_layout()
_S59_LIMIT = 1 << 59

_LOAD_MEMBER_SPEC: dict[str, tuple[Ty, str | None]] = {
    'i8': (Ty.L, 'loadsb'),
    'u8': (Ty.L, 'loadub'),
    'i16': (Ty.L, 'loadsh'),
    'u16': (Ty.L, 'loaduh'),
    'i32': (Ty.L, 'loadsw'),
    'u32': (Ty.L, 'loaduw'),
    'i64': (Ty.L, None),
    'u64': (Ty.L, None),
    'f64': (Ty.D, None),
}
# (bias, unsigned_limit, store_ty, store_op) for narrow integer StoreMember range checks.
_STORE_INT_RANGE: dict[str, tuple[int, int, Ty, str | None]] = {
    'i8': (128, 256, Ty.W, 'storeb'),
    'u8': (0, 256, Ty.W, 'storeb'),
    'i16': (32768, 65536, Ty.W, 'storeh'),
    'u16': (0, 65536, Ty.W, 'storeh'),
    'i32': (0x80000000, 0x100000000, Ty.W, None),
    'u32': (0, 0x100000000, Ty.W, None),
}


@lowers(IsTypeVersion)
def _is_type_version(e: Emitter, op: IsTypeVersion) -> MirValue | None:
    b = e.b
    tp = b.load(b.add(e.obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L)
    if op.cls in IMMUTABLE_TYPES or e.is_watched(op):
        return b.cmp('ceql', tp, id(op.cls), ty=Ty.W)
    version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
    return b.cmp('ceqw', version, op.version, ty=Ty.W)


@lowers(GuardClassVersion)
def _guard_class_version(e: Emitter, op: GuardClassVersion) -> MirValue | None:
    if e.is_watched(op):
        return None
    version = e.b.load_u32(e.b.add(e.obj(op.args[0]), _TYPE['version_offset']), atomic='relaxed')
    e.must(e.b.cmp('ceqw', version, op.version, ty=Ty.W), check.not_none(op.state))
    return None


@lowers(GuardVersionSet)
def _guard_version_set(e: Emitter, op: GuardVersionSet) -> MirValue | None:
    b = e.b
    tp = b.load(b.add(e.obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L)
    ver = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
    idx = b.extuw(b.and_(ver, op.mask, ty=Ty.W))
    table = e.subtype_table(op)
    slot = b.add(b.copy(table), b.shl(idx, 2, ty=Ty.L))
    got = b.load_u32(slot)
    e.must(b.cmp('ceqw', got, ver, ty=Ty.W), check.not_none(op.state))
    return None


@lowers(GuardNoDict)
def _guard_no_dict(e: Emitter, op: GuardNoDict) -> MirValue | None:
    b = e.b
    obj = e.obj(op.args[0])
    addr = b.sub(obj, -op.offset) if op.offset < 0 else b.add(obj, op.offset)
    held = b.load(addr, ty=Ty.L, op='ldarl')
    e.must(b.cmp('ceql', held, 0, ty=Ty.W), check.not_none(op.state))
    return None


@lowers(LoadTupleItem)
def _load_tuple_item(e: Emitter, op: LoadTupleItem) -> MirValue | None:
    # (a tuple subclass's instance can be made shorter than its fields: `_tuplegetter` answers that with IndexError,
    # which is the interpreter's to raise)
    b = e.b
    state = check.not_none(op.state)
    obj = e.obj(op.args[0])
    size = b.load(b.add(obj, _OBJ.var_size_offset), ty=Ty.L)
    e.must(b.cmp('csgtl', size, op.index, ty=Ty.W), state)
    slot = b.add(obj, _OBJ.tuple_items_offset + 8 * op.index)
    if op.borrowed:
        return b.sr_steal(b.load(slot, ty=Ty.L))
    # (a counted reference: the item is held where no collector looks, and outlives the tuple's own)
    out = b.sr_try_new_compare(slot, b.load(slot, ty=Ty.L), strong=True, owner=obj)
    e.must(b.cmp('cnel', out, 0, ty=Ty.W), state)
    return out


@lowers(LoadGetSet)
def _load_getset(e: Emitter, op: LoadGetSet) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        b.copy(op.getter_addr), [(Ty.L, e.obj(op.args[0])), (Ty.L, b.copy(op.closure_addr))], ty=Ty.L))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(LoadMember)
def _load_member(e: Emitter, op: LoadMember) -> MirValue | None:
    b = e.b
    addr = b.add(e.obj(op.args[0]), op.offset)
    kind = op.kind
    if kind == 'f32':
        return b.exts(b.load(addr, ty=Ty.S))
    if kind == 'bool':
        raw_b = b.load(addr, ty=Ty.W, op='loadub')
        return b.cmp('cnew', raw_b, 0, ty=Ty.W)

    ty, lop = _LOAD_MEMBER_SPEC[kind]
    val = b.load(addr, ty=ty, op=lop)
    if kind == 'i64':
        # Rep.INT invariant is signed 59-bit (`[-2**59, 2**59 - 1]`, matching `_check_s59` and 2-digit `_unbox_int`).
        e.must(b.cmp('ceql', b.sar(b.shl(val, 4, ty=Ty.L), 4, ty=Ty.L), val, ty=Ty.W), check.not_none(op.state))
    elif kind == 'u64':
        e.must(b.cmp('cultl', val, _S59_LIMIT, ty=Ty.W), check.not_none(op.state))
    return val


@lowers(StoreMember)
def _store_member(e: Emitter, op: StoreMember) -> MirValue | None:
    b = e.b
    addr = b.add(e.obj(op.args[0]), op.offset)
    val = e.val(op.args[1])
    kind = op.kind
    if kind == 'bool':
        b.store(val, addr, ty=Ty.W, op='storeb')
        return None
    if kind == 'f64':
        b.store(val, addr, ty=Ty.D)
        return None
    if kind == 'f32':
        b.store(b.truncd(val), addr, ty=Ty.S)
        return None
    if kind == 'i64':
        b.store(val, addr, ty=Ty.L)
        return None
    if kind == 'u64':
        if op.checked:
            e.must(b.cmp('csgel', val, 0, ty=Ty.W), check.not_none(op.state))
        b.store(val, addr, ty=Ty.L)
        return None

    bias, limit, sty, sop = _STORE_INT_RANGE[kind]
    if op.checked:
        shifted = b.add(val, bias) if bias else val
        e.must(b.cmp('cultl', shifted, limit, ty=Ty.W), check.not_none(op.state))
    b.store(val, addr, ty=sty, op=sop)
    return None


@lowers(LoadClass)
def _load_class(e: Emitter, op: LoadClass) -> MirValue | None:
    b = e.b
    cls = check.not_none(b.call(e.helper('paal_load_class'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.L))
    e.must(b.cmp('cnel', cls, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(cls)


@lowers(LoadTypeName)
def _load_type_name(e: Emitter, op: LoadTypeName) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_type_name'),
        [(Ty.L, e.obj(op.args[0])), (Ty.W, MirConst(1 if op.qualname else 0))],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(MakeBoundMethod)
def _make_bound_method(e: Emitter, op: MakeBoundMethod) -> MirValue | None:
    b = e.b
    made = check.not_none(b.call(
        e.helper('PyMethod_New'),
        [(Ty.L, b.copy(id(op.func))), (Ty.L, e.obj(op.args[0]))],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(StoreField)
def _store_field(e: Emitter, op: StoreField) -> MirValue | None:
    # CPython's STORE_ATTR_INSTANCE_VALUE / STORE_ATTR_SLOT, in a helper: they lock the object and publish with a
    # release store. It takes a reference of its own for the object (the value is lent to it), gives up what was
    # there after unlocking - a finalizer may run - and says whether it stored: a guard missed, nothing was touched.
    b = e.b
    state = check.not_none(op.state)
    owner, value = op.args
    if op.fresh:
        if op.owned or isinstance(value, (Const, Null, BoxBool)):
            stolen: MirValue = b.sr_as_obj_steal(e.val(value))
        else:
            stolen = e.obj(value)
            b.incref(stolen)

        if op.slot:
            b.store(stolen, b.add(e.obj(owner), op.offset), ty=Ty.L)
        else:
            emit_inline(
                _ll_store_attr_values_fresh_inline,
                b,
                {},
                [
                    (e.obj(owner), _LL_MTYPES['ptr']),
                    (stolen, _LL_MTYPES['ptr']),
                    (MirConst(op.offset), _LL_MTYPES['i64']),
                ],
                arch=e.arch,
                label_prefix=e.cont(),
            )

        return None

    if op.keeps:
        # (in a spliced body or top-level non-observed: nothing runs - what was there comes back to give up after)
        owner_o = e.obj(owner)
        val_sr = e.val(value) if (op.owned or isinstance(value, (Const, Null, BoxBool))) else b.sr_borrow(e.val(value))
        if op.slot:
            if e.inline_fast:
                fast_old = check.not_none(emit_inline(
                    _ll_store_attr_slot_keep_fast_inline,
                    b,
                    {'PyMutex_Unlock': e.address('PyMutex_Unlock')},
                    [
                        (owner_o, _LL_MTYPES['ptr']),
                        (val_sr, _LL_MTYPES['sr']),
                        (MirConst(op.version), _LL_MTYPES['u32']),
                        (MirConst(op.offset), _LL_MTYPES['i64']),
                        (e.tstate, _LL_MTYPES['ptr']),
                        (e.tid, _LL_MTYPES['u64']),
                    ],
                    arch=e.arch,
                    label_prefix=e.cont(),
                ))
                fast_blk = check.not_none(b.cur_block).label
                done, slow = e.cont(), e.cont(cold=True)
                b.jnz_nonnull(fast_old, done, slow)
                b.block(slow, cold=True)
                kept = check.not_none(b.call(
                    e.helper('ll_store_attr_slot_keep'),
                    [
                        (Ty.L, owner_o),
                        (Ty.L, val_sr),
                        (Ty.W, MirConst(op.version)),
                        (Ty.L, MirConst(op.offset)),
                        (Ty.L, e.scratch),
                        (Ty.L, e.tid),
                    ],
                    ty=Ty.W,
                ))
                e.must(kept, state)
                slow_old = b.load(e.scratch, ty=Ty.L)
                slow_blk = check.not_none(b.cur_block).label
                b.jmp(done)
                b.block(done)
                out = b.tmp()
                b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_old), (slow_blk, slow_old))))
                return out

            kept = check.not_none(b.call(
                e.helper('ll_store_attr_slot_keep'),
                [
                    (Ty.L, owner_o),
                    (Ty.L, val_sr),
                    (Ty.W, MirConst(op.version)),
                    (Ty.L, MirConst(op.offset)),
                    (Ty.L, e.scratch),
                    (Ty.L, e.tid),
                ],
                ty=Ty.W,
            ))
            e.must(kept, state)
            return b.load(e.scratch, ty=Ty.L)

        if e.inline_fast:
            fast_old = check.not_none(emit_inline(
                _ll_store_attr_values_keep_fast_inline,
                b,
                {'PyMutex_Unlock': e.address('PyMutex_Unlock')},
                [
                    (owner_o, _LL_MTYPES['ptr']),
                    (val_sr, _LL_MTYPES['sr']),
                    (MirConst(op.version), _LL_MTYPES['u32']),
                    (MirConst(op.offset), _LL_MTYPES['i64']),
                    (e.tstate, _LL_MTYPES['ptr']),
                    (e.tid, _LL_MTYPES['u64']),
                ],
                arch=e.arch,
                label_prefix=e.cont(),
            ))
            fast_blk = check.not_none(b.cur_block).label
            done, slow = e.cont(), e.cont(cold=True)
            b.jnz_nonnull(fast_old, done, slow)
            b.block(slow, cold=True)
            kept = check.not_none(b.call(
                e.helper('ll_store_attr_values_keep_named'),
                [
                    (Ty.L, owner_o),
                    (Ty.L, val_sr),
                    (Ty.W, MirConst(op.version)),
                    (Ty.L, MirConst(op.offset)),
                    (Ty.L, MirConst(id(op.attr) if op.attr else 0)),
                    (Ty.L, e.scratch),
                    (Ty.L, e.tid),
                ],
                ty=Ty.W,
            ))
            e.must(kept, state)
            slow_old = b.load(e.scratch, ty=Ty.L)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_old), (slow_blk, slow_old))))
            return out

        kept = check.not_none(b.call(
            e.helper('ll_store_attr_values_keep_named'),
            [
                (Ty.L, owner_o),
                (Ty.L, val_sr),
                (Ty.W, MirConst(op.version)),
                (Ty.L, MirConst(op.offset)),
                (Ty.L, MirConst(id(op.attr) if op.attr else 0)),
                (Ty.L, e.scratch),
                (Ty.L, e.tid),
            ],
            ty=Ty.W,
        ))
        e.must(kept, state)
        return b.load(e.scratch, ty=Ty.L)

    e.call_out(op.instr, state)
    if op.slot:
        stored = check.not_none(b.call(
            e.helper('ll_store_attr_slot'),
            [
                (Ty.L, e.obj(owner)),
                (Ty.L, b.sr_borrow(e.val(value))),
                (Ty.W, MirConst(op.version)),
                (Ty.L, MirConst(op.offset)),
                (Ty.L, e.tid),
            ],
            ty=Ty.W,
        ))
    else:
        stored = check.not_none(b.call(
            e.helper('ll_store_attr_values_named'),
            [
                (Ty.L, e.obj(owner)),
                (Ty.L, b.sr_borrow(e.val(value))),
                (Ty.W, MirConst(op.version)),
                (Ty.L, MirConst(op.offset)),
                (Ty.L, MirConst(id(op.attr) if op.attr else 0)),
                (Ty.L, e.tid),
            ],
            ty=Ty.W,
        ))

    e.must(stored, state)
    e.consumed(state, op.consumed)
    return None


@lowers(DeleteField)
def _delete_field(e: Emitter, op: DeleteField) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    obj = e.obj(op.args[0])
    e.must(b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed'), state)
    if op.landing is not None:
        there, absent = e.cont(), e.cont(cold=True)
        b.jnz(b.cmp('cnel', b.load(b.add(obj, op.offset), ty=Ty.L), 0, ty=Ty.W), there, absent)
        b.block(absent, cold=True)
        e.land(op.landing, state)
        b.block(there)

    # the interpreter's own delete (the type has the generic one, and nothing of the name: the plan's terms): it
    # gives the value up - a finalizer may run - or raises, where another thread took the value first
    e.call_out(op.instr, state)
    if op.via_object_delattr:
        failed = check.not_none(b.call(
            e.helper('PyObject_GenericSetAttr'),
            [(Ty.L, obj), (Ty.L, MirConst(id(op.attr))), (Ty.L, MirConst(0))],
            ty=Ty.W,
        ))
    else:
        failed = check.not_none(b.call(
            e.helper('PyObject_DelAttr'), [(Ty.L, obj), (Ty.L, MirConst(id(op.attr)))], ty=Ty.W))

    done = e.cont()
    b.jnz(failed, e.raised(op.instr, state), done)
    b.block(done)
    e.consumed(state, op.consumed, popped=state.callee is not None)
    return b.sr_pinned(id(None), immortal=True) if op.rep is Rep.REF else None
