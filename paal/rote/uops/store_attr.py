"""
STORE_ATTR's forms: an attribute stored where the interpreter stored it last time.

A store into an object is made with the object locked, and published with a release store - neither of which the IR
has. Both are the runtime's (ll_store_attr_values, ll_store_attr_slot_locked: _rt/helpers.cc), each of which is a whole
specialized instruction but for the owner's close: it locks, makes the instruction's guards under the lock, stores,
unlocks and releases the old value - or answers 0 having done nothing. So the micro-ops that guard under the lock
emit little or nothing here, and the one that stores makes the call.
"""
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ..layout import L
from ..site import Site
from ..site import uop
from .attr import form_cache


##


def _store(s: Site, helper: str, version: Temp, offset: Temp) -> None:
    # (value, owner --): the store, or - the helper's answer 0: the owner locked by another thread, a guard missed
    # under the lock - nothing, which is the instruction's last guard.
    #
    # The helper releases the old value, which can run anything: the frame is in place for it first, as `sync` puts
    # it - but not by `sync`, after which there is no guarding. And the frame's reference to the value stays the
    # frame's until the stack is settled: the helper is handed a borrowed one and takes its own (a reference the
    # interpreter moves instead), so that nothing run by that release - which could store to the attribute again,
    # and drop the object's reference - finds the stack holding a value no longer alive.
    owner = s.peek(0)
    value = s.peek(1)
    s.lo.sync_sp(s.depth)
    s.lo.set_instr_ptr(s.instr)
    stored = s.lo.call(
        helper, [(Ty.L, s.obj(owner)), (Ty.L, s.b.sr_borrow(value)), (Ty.W, version), (Ty.L, offset)], ty=Ty.W)
    s.exit_unless(stored)
    s.pop()
    s.pop()
    s.push(owner)
    s.close(value)


@uop('_LOCK_OBJECT')
def _lock_object(s: Site) -> None:
    # (value -- value): the lock is taken inside ll_store_attr_values
    pass


@uop('_GUARD_TYPE_VERSION_LOCKED')
def _guard_type_version_locked(s: Site, type_version: Temp) -> None:
    # (owner -- owner): the lock is taken, and the version compared under it, where the store is made. Here the
    # version is compared without it: an owner of another type leaves before anything is called.
    tp = s.type_of(s.obj(s.peek()))
    version = s.b.load_u32(s.b.add(tp, L.type_version_offset), atomic='relaxed')
    s.exit_if(s.b.cmp('cnel', version, type_version, ty=Ty.W))


@uop('_GUARD_DORV_NO_DICT')
def _guard_dorv_no_dict(s: Site) -> None:
    # (owner -- owner): no dict made for the instance, its inline values valid - under the lock, where the store is
    pass


@uop('_STORE_ATTR_INSTANCE_VALUE')
def _store_attr_instance_value(s: Site, offset: Temp) -> None:
    _store(s, 'll_store_attr_values', form_cache(s, '_GUARD_TYPE_VERSION_LOCKED', 'type_version'), offset)


@uop('_STORE_ATTR_SLOT')
def _store_attr_slot(s: Site, index: Temp) -> None:
    _store(s, 'll_store_attr_slot_locked', form_cache(s, '_GUARD_TYPE_VERSION', 'type_version'), index)
