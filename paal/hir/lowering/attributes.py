"""
The attribute instructions' rules: what is read off an object, or off a class, past the guards that say where it is.
"""
from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import DeleteField
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardNoDict
from ..ir.ops import IsTypeVersion
from ..ir.ops import LoadTupleItem
from ..ir.ops import StoreField
from .rules import Emitter
from .rules import lowers


##


_OBJ = object_layout()
_TYPE = _rt.get_type_layout()


@lowers(IsTypeVersion)
def _is_type_version(e: Emitter, op: IsTypeVersion) -> MirValue | None:
    b = e.b
    tp = b.load(b.add(e.obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L)
    version = b.load_u32(b.add(tp, _TYPE['version_offset']))
    return b.cmp('ceqw', version, op.version, ty=Ty.W)


@lowers(GuardClassVersion)
def _guard_class_version(e: Emitter, op: GuardClassVersion) -> MirValue | None:
    version = e.b.load_u32(e.b.add(e.obj(op.args[0]), _TYPE['version_offset']))
    e.must(e.b.cmp('ceqw', version, op.version, ty=Ty.W), check.not_none(op.state))
    return None


@lowers(GuardNoDict)
def _guard_no_dict(e: Emitter, op: GuardNoDict) -> MirValue | None:
    b = e.b
    held = b.load(b.add(e.obj(op.args[0]), op.offset), ty=Ty.L)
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
    # (a counted reference: the item is held where no collector looks, and outlives the tuple's own)
    out = b.sr_try_new_compare(slot, b.load(slot, ty=Ty.L), strong=True)
    e.must(b.cmp('cnel', out, 0, ty=Ty.W), state)
    return out


@lowers(StoreField)
def _store_field(e: Emitter, op: StoreField) -> MirValue | None:
    # CPython's STORE_ATTR_INSTANCE_VALUE / STORE_ATTR_SLOT, in a helper: they lock the object and publish with a
    # release store. It takes a reference of its own for the object (the value is lent to it), gives up what was
    # there after unlocking - a finalizer may run - and says whether it stored: a guard missed, nothing was touched.
    b = e.b
    state = check.not_none(op.state)
    owner, value = op.args
    if op.keeps:
        # (in a spliced body: nothing runs - what was there comes back, a reference to give up after the body)
        kept = check.not_none(b.call(
            e.helper('paal_store_attr_slot_keep' if op.slot else 'paal_store_attr_values_keep'),
            [
                (Ty.L, e.obj(owner)),
                (Ty.L, b.sr_borrow(e.val(value))),
                (Ty.W, MirConst(op.version)),
                (Ty.L, MirConst(op.offset)),
                (Ty.L, e.meet),
            ],
            ty=Ty.W,
        ))
        e.must(kept, state)
        return b.load(e.meet, ty=Ty.L)
    e.call_out(op.instr, state)
    stored = check.not_none(b.call(
        e.helper('paal_store_attr_slot' if op.slot else 'paal_store_attr_values'),
        [
            (Ty.L, e.obj(owner)),
            (Ty.L, b.sr_borrow(e.val(value))),
            (Ty.W, MirConst(op.version)),
            (Ty.L, MirConst(op.offset)),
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
    e.must(b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub'), state)
    if op.landing is not None:
        there, absent = e.cont(), e.cont(cold=True)
        b.jnz(b.cmp('cnel', b.load(b.add(obj, op.offset), ty=Ty.L), 0, ty=Ty.W), there, absent)
        b.block(absent, cold=True)
        e.land(op.landing, state)
        b.block(there)
    # the interpreter's own delete (the type has the generic one, and nothing of the name: the plan's terms): it
    # gives the value up - a finalizer may run - or raises, where another thread took the value first
    e.call_out(op.instr, state)
    failed = check.not_none(b.call(
        e.helper('PyObject_DelAttr'), [(Ty.L, obj), (Ty.L, MirConst(id(op.attr)))], ty=Ty.W))
    done = e.cont()
    b.jnz(failed, e.raised(op.instr, state), done)
    b.block(done)
    e.consumed(state, 1, popped=state.callee is not None)
    return None
