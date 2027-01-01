"""
The attribute instructions' rules: what is read off an object, or off a class, past the guards that say where it is.
"""
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...llpy.lib.attrs import store_attr_slot_keep_fast_inline as _ll_store_attr_slot_keep_fast_inline
from ...llpy.lib.attrs import store_attr_slot_locked_inline as _ll_store_attr_slot_locked_inline
from ...llpy.lib.attrs import store_attr_values_fresh_inline as _ll_store_attr_values_fresh_inline
from ...llpy.lib.attrs import store_attr_values_keep_fast_inline as _ll_store_attr_values_keep_fast_inline
from ...llpy.lib.attrs import store_attr_values_locked_inline as _ll_store_attr_values_locked_inline
from ...llpy.types import MTYPES as _LL_MTYPES
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import ScalarConst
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
from ..ir.states import FrameState
from ..lifting.tracking import IMMUTABLE_TYPES
from ..lifting.tracking import type_in
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .callouts import CallOutCoordinator
from .depstracker import DepsTracker
from .excpads import ExceptionPads
from .framesync import FrameSync
from .guardsink import GuardDeoptSink
from .mirstate import MirEmitter
from .rules import lowers


if ta.TYPE_CHECKING:
    from .context import LowerRuleCtx


##


_OBJ = object_layout()
_TYPE = _rt.get_type_layout()
_S59_LIMIT = 1 << 59

_LOAD_MEMBER_SPEC: frozendict[str, tuple[Ty, str | None]] = frozendict({
    'i8': (Ty.L, 'loadsb'),
    'u8': (Ty.L, 'loadub'),
    'i16': (Ty.L, 'loadsh'),
    'u16': (Ty.L, 'loaduh'),
    'i32': (Ty.L, 'loadsw'),
    'u32': (Ty.L, 'loaduw'),
    'i64': (Ty.L, None),
    'u64': (Ty.L, None),
    'f64': (Ty.D, None),
})

# (bias, unsigned_limit, store_ty, store_op) for narrow integer StoreMember range checks.
_STORE_INT_RANGE: frozendict[str, tuple[int, int, Ty, str | None]] = frozendict({
    'i8': (128, 256, Ty.W, 'storeb'),
    'u8': (0, 256, Ty.W, 'storeb'),
    'i16': (32768, 65536, Ty.W, 'storeh'),
    'u16': (0, 65536, Ty.W, 'storeh'),
    'i32': (0x80000000, 0x100000000, Ty.W, None),
    'u32': (0, 0x100000000, Ty.W, None),
})


class AttributeLowering:
    """Capability-injected lowering collaborator for attribute/descriptor/member/class-guard ops."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            deps: DepsTracker,
            locks: ArrayLocks,
            frames: FrameSync,
            guards: GuardDeoptSink,
            exc: ExceptionPads,
            callouts: CallOutCoordinator,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._deps = deps
        self._locks = locks
        self._frames = frames
        self._guards = guards
        self._exc = exc
        self._callouts = callouts

    def is_type_version(self, op: IsTypeVersion) -> MirValue | None:
        mir = self._mir
        b = mir.b
        tp = b.load(b.add(mir.obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L)
        if type_in(op.cls, IMMUTABLE_TYPES) or self._deps.is_watched(op):
            return b.cmp('ceql', tp, id(op.cls), ty=Ty.W)
        version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
        return b.cmp('ceqw', version, op.version, ty=Ty.W)

    def guard_class_version(self, op: GuardClassVersion) -> MirValue | None:
        if self._deps.is_watched(op):
            return None
        mir = self._mir
        version = mir.b.load_u32(mir.b.add(mir.obj(op.args[0]), _TYPE['version_offset']), atomic='relaxed')
        self._guards.must(mir.b.cmp('ceqw', version, op.version, ty=Ty.W), check.not_none(op.state))
        return None

    def guard_version_set(self, op: GuardVersionSet) -> MirValue | None:
        mir = self._mir
        b = mir.b
        state = check.not_none(op.state)
        tp = b.load(b.add(mir.obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L)
        ver = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
        idx0 = b.and_(ver, op.mask, ty=Ty.W)
        table = b.copy(self._assets.subtype_table(op))
        got0 = b.load_u32(b.add(table, b.shl(b.extuw(idx0), 2, ty=Ty.L)))

        ok = mir.cont()
        probe_check = mir.cont(cold=True)
        b.jnz(b.cmp('ceqw', got0, ver, ty=Ty.W), ok, probe_check)

        # Cold open-addressed linear probe (entered only on hash collision or guard miss).
        # Empty slots in `1..mask` hold `0`; empty slot `0` holds sentinel `1`. Because
        # `len(versions) <= mask - 1`, at least one `0` exists in `1..mask`:
        # - `ver == 0` fails the fast path (slot 0 != 0) and leaves here immediately;
        # - `ver == 1` starts at slot 1 and terminates in `1..mask` before wrapping to slot 0;
        # - any `ver > 1` matches only an actual version in the table and stops on `0`.
        leave_lbl = self._guards.leave(state)
        probe_nz = mir.cont(cold=True)
        probe_loop = mir.cont(cold=True)
        probe_miss = mir.cont(cold=True)

        b.block(probe_check, cold=True)
        b.jnz(b.cmp('ceqw', ver, 0, ty=Ty.W), leave_lbl, probe_nz)

        b.block(probe_nz, cold=True)
        b.jnz(b.cmp('ceqw', got0, 0, ty=Ty.W), leave_lbl, probe_loop)

        b.block(probe_loop, cold=True)
        cur_idx = b.tmp()
        next_idx = b.and_(b.add(cur_idx, 1, ty=Ty.W), op.mask, ty=Ty.W)
        check.not_none(b.cur_block).insts.insert(0, MirPhi(cur_idx, Ty.W, ((probe_nz, idx0), (probe_miss, next_idx))))
        got = b.load_u32(b.add(table, b.shl(b.extuw(next_idx), 2, ty=Ty.L)))
        b.jnz(b.cmp('ceqw', got, ver, ty=Ty.W), ok, probe_miss)

        b.block(probe_miss, cold=True)
        b.jnz(b.cmp('ceqw', got, 0, ty=Ty.W), leave_lbl, probe_loop)

        b.block(ok)
        return None

    def guard_no_dict(self, op: GuardNoDict) -> MirValue | None:
        mir = self._mir
        b = mir.b
        obj = mir.obj(op.args[0])
        addr = b.sub(obj, -op.offset) if op.offset < 0 else b.add(obj, op.offset)
        held = b.load(addr, ty=Ty.L, op='ldarl')
        self._guards.must(b.cmp('ceql', held, 0, ty=Ty.W), check.not_none(op.state))
        return None

    def load_tuple_item(self, op: LoadTupleItem) -> MirValue | None:
        # (a tuple subclass's instance can be made shorter than its fields: `_tuplegetter` answers that with IndexError,
        # which is the interpreter's to raise)
        mir = self._mir
        b = mir.b
        state = check.not_none(op.state)
        obj = mir.obj(op.args[0])
        size = b.load(b.add(obj, _OBJ.var_size_offset), ty=Ty.L)
        self._guards.must(b.cmp('csgtl', size, op.index, ty=Ty.W), state)
        slot = b.add(obj, _OBJ.tuple_items_offset + 8 * op.index)
        if op.borrowed:
            return b.sr_steal(b.load(slot, ty=Ty.L))
        # (a counted reference: the item is held where no collector looks, and outlives the tuple's own)
        out = b.sr_try_new_compare(
            slot,
            b.load(slot, ty=Ty.L),
            strong=True,
            owner=None if (self._locks.array_cache_count > 0 and self._locks.array_lock_count == 0) else obj,
            lock_buf=self._locks.array_lock_buf,
            lock_count=self._locks.array_lock_count,
        )
        self._guards.must(b.cmp('cnel', out, 0, ty=Ty.W), state)
        return out

    def load_getset(self, op: LoadGetSet) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            b.copy(op.getter_addr), [(Ty.L, mir.obj(op.args[0])), (Ty.L, b.copy(op.closure_addr))], ty=Ty.L))
        ok = mir.cont()
        b.jnz_nonnull(res, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(res)

    def load_member(self, op: LoadMember) -> MirValue | None:
        mir = self._mir
        b = mir.b
        addr = b.add(mir.obj(op.args[0]), op.offset)
        kind = op.kind
        if kind == 'f32':
            return b.exts(b.load(addr, ty=Ty.S))
        if kind == 'bool':
            raw_b = b.load(addr, ty=Ty.W, op='loadub')
            return b.cmp('cnew', raw_b, 0, ty=Ty.W)

        ty, lop = _LOAD_MEMBER_SPEC[kind]
        val = b.load(addr, ty=ty, op=lop)
        if kind == 'i64':
            # Rep.INT invariant is signed 59-bit (`[-2**59, 2**59 - 1]`, matching `_check_s59` / 2-digit `_unbox_int`).
            self._guards.must(
                b.cmp('ceql', b.sar(b.shl(val, 4, ty=Ty.L), 4, ty=Ty.L), val, ty=Ty.W),
                check.not_none(op.state),
            )
        elif kind == 'u64':
            self._guards.must(b.cmp('cultl', val, ScalarConst(_S59_LIMIT), ty=Ty.W), check.not_none(op.state))
        return val

    def store_member(self, op: StoreMember) -> MirValue | None:
        mir = self._mir
        b = mir.b
        addr = b.add(mir.obj(op.args[0]), op.offset)
        val = mir.val(op.args[1])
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
                self._guards.must(b.cmp('csgel', val, 0, ty=Ty.W), check.not_none(op.state))
            b.store(val, addr, ty=Ty.L)
            return None

        bias, limit, sty, sop = _STORE_INT_RANGE[kind]
        if op.checked:
            shifted = b.add(val, ScalarConst(bias)) if bias else val
            self._guards.must(b.cmp('cultl', shifted, ScalarConst(limit), ty=Ty.W), check.not_none(op.state))
        b.store(val, addr, ty=sty, op=sop)
        return None

    def load_class(self, op: LoadClass) -> MirValue | None:
        mir = self._mir
        b = mir.b
        cls = check.not_none(b.call(self._assets.helper('ll_load_class'), [(Ty.L, mir.obj(op.args[0]))], ty=Ty.L))
        self._guards.must(b.cmp('cnel', cls, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(cls)

    def load_type_name(self, op: LoadTypeName) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_type_name'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.W, MirConst(1 if op.qualname else 0))],
            ty=Ty.L,
        ))
        ok = mir.cont()
        b.jnz_nonnull(res, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(res)

    def make_bound_method(self, op: MakeBoundMethod) -> MirValue | None:
        mir = self._mir
        b = mir.b
        made = check.not_none(b.call(
            self._assets.helper('PyMethod_New'),
            [(Ty.L, b.copy(id(op.func))), (Ty.L, mir.obj(op.args[0]))],
            ty=Ty.L,
        ))
        ok = mir.cont()
        b.jnz_nonnull(made, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(made)

    def _store_field_keep(
            self,
            op: StoreField,
            owner_o: MirValue,
            val_sr: MirValue,
            state: FrameState,
    ) -> MirValue:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        if op.locked:
            locked_fn = _ll_store_attr_slot_locked_inline if op.slot else _ll_store_attr_values_locked_inline
            fast_old = check.not_none(mir.emit_ll(
                locked_fn,
                [
                    (owner_o, _LL_MTYPES['ptr']),
                    (val_sr, _LL_MTYPES['sr']),
                    (MirConst(op.version), _LL_MTYPES['u32']),
                    (MirConst(op.offset), _LL_MTYPES['i64']),
                    (mir.tid, _LL_MTYPES['u64']),
                ],
            ))
            guards.must(b.cmp('cnel', fast_old, 0, ty=Ty.W), state)
            return fast_old

        inline_fn = _ll_store_attr_slot_keep_fast_inline if op.slot else _ll_store_attr_values_keep_fast_inline
        helper_name = 'll_store_attr_slot_keep' if op.slot else 'll_store_attr_values_keep_named'
        slow_args: list[tuple[Ty, MirValue]] = [
            (Ty.L, owner_o),
            (Ty.L, val_sr),
            (Ty.W, MirConst(op.version)),
            (Ty.L, MirConst(op.offset)),
        ]
        if not op.slot:
            name_addr = 0 if op.trylock_only else (id(op.attr) if op.attr else 0)
            slow_args.append((Ty.L, MirConst(name_addr)))
        slow_args.extend([(Ty.L, mir.scratch), (Ty.L, mir.tid)])

        # Keep heavy inline fast-path store expansion to hot loops and compact non-`__init__` methods; large functions
        # and straight-line `__init__` stores use the shared L1I-hot helper (`ll_store_attr_*_keep*`), avoiding ~1 KB
        # per site of code-size bloat and wasted mutex lock/unlock on fresh `__init__` attributes (slot starts NULL).
        is_init = (
            mir.code.co_name == '__init__' or
            (state.callee is not None and state.callee.func.__code__.co_name == '__init__')
        )
        if mir.inline_fast and (b.in_loop or not is_init):
            fast_old = check.not_none(mir.emit_ll(
                inline_fn,
                [
                    (owner_o, _LL_MTYPES['ptr']),
                    (val_sr, _LL_MTYPES['sr']),
                    (MirConst(op.version), _LL_MTYPES['u32']),
                    (MirConst(op.offset), _LL_MTYPES['i64']),
                    (mir.tid, _LL_MTYPES['u64']),
                ],
                syms={'PyMutex_Unlock': assets.address('PyMutex_Unlock')},
            ))
            fast_blk = check.not_none(b.cur_block).label
            done, slow = mir.cont(), mir.cont(cold=True)
            b.jnz_nonnull(fast_old, done, slow)
            b.block(slow, cold=True)
            kept = check.not_none(b.call(assets.helper(helper_name), slow_args, ty=Ty.W))
            guards.must(kept, state)
            slow_old = b.load(mir.scratch, ty=Ty.L)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_old), (slow_blk, slow_old))))
            return out

        kept = check.not_none(b.call(assets.helper(helper_name), slow_args, ty=Ty.W))
        guards.must(kept, state)
        return b.load(mir.scratch, ty=Ty.L)

    def store_field(self, op: StoreField) -> MirValue | None:
        # CPython's STORE_ATTR_INSTANCE_VALUE / STORE_ATTR_SLOT, in a helper: they lock the object and publish with a
        # release store. It takes a reference of its own for the object (the value is lent to it), gives up what was
        # there after unlocking - a finalizer may run - and says whether it stored: a guard missed, nothing was touched.
        mir = self._mir
        assets = self._assets
        b = mir.b
        state = check.not_none(op.state)
        owner, value = op.args
        if op.fresh:
            if op.owned or isinstance(value, (Const, Null, BoxBool)):
                stolen: MirValue = b.sr_as_obj_steal(mir.val(value))
            else:
                stolen = mir.obj(value)
                b.incref(stolen)

            if op.slot:
                b.store(stolen, b.add(mir.obj(owner), op.offset), ty=Ty.L)
            else:
                mir.emit_ll(
                    _ll_store_attr_values_fresh_inline,
                    [
                        (mir.obj(owner), _LL_MTYPES['ptr']),
                        (stolen, _LL_MTYPES['ptr']),
                        (MirConst(op.offset), _LL_MTYPES['i64']),
                    ],
                )

            return None

        if op.keeps:
            # (in a spliced body or top-level non-observed: nothing runs - what was there comes back to give up after)
            owner_o = mir.obj(owner)
            val_sr = (
                mir.val(value)
                if (op.owned or isinstance(value, (Const, Null, BoxBool)))
                else b.sr_borrow(mir.val(value))
            )
            return self._store_field_keep(op, owner_o, val_sr, state)

        self._callouts.call_out(op.instr, state)
        if op.slot:
            stored = check.not_none(b.call(
                assets.helper('ll_store_attr_slot'),
                [
                    (Ty.L, mir.obj(owner)),
                    (Ty.L, b.sr_borrow(mir.val(value))),
                    (Ty.W, MirConst(op.version)),
                    (Ty.L, MirConst(op.offset)),
                    (Ty.L, mir.tid),
                ],
                ty=Ty.W,
            ))
        else:
            stored = check.not_none(b.call(
                assets.helper('ll_store_attr_values_named'),
                [
                    (Ty.L, mir.obj(owner)),
                    (Ty.L, b.sr_borrow(mir.val(value))),
                    (Ty.W, MirConst(op.version)),
                    (Ty.L, MirConst(op.offset)),
                    (Ty.L, MirConst(id(op.attr) if op.attr else 0)),
                    (Ty.L, mir.tid),
                ],
                ty=Ty.W,
            ))

        self._guards.must(stored, state)
        self._frames.consumed(state, op.consumed)
        return None

    def delete_field(self, op: DeleteField) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        b = mir.b
        state = check.not_none(op.state)
        obj = mir.obj(op.args[0])
        self._guards.must(b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed'), state)
        if op.landing is not None:
            there, absent = mir.cont(), mir.cont(cold=True)
            b.jnz(b.cmp('cnel', b.load(b.add(obj, op.offset), ty=Ty.L), 0, ty=Ty.W), there, absent)
            b.block(absent, cold=True)
            callouts.land(op.landing, state)
            b.block(there)

        # the interpreter's own delete (the type has the generic one, and nothing of the name: the plan's terms): it
        # gives the value up - a finalizer may run - or raises, where another thread took the value first
        callouts.call_out(op.instr, state)
        if op.via_object_delattr:
            failed = check.not_none(b.call(
                assets.helper('PyObject_GenericSetAttr'),
                [(Ty.L, obj), (Ty.L, MirConst(id(op.attr))), (Ty.L, MirConst(0))],
                ty=Ty.W,
            ))
        else:
            failed = check.not_none(b.call(
                assets.helper('PyObject_DelAttr'), [(Ty.L, obj), (Ty.L, MirConst(id(op.attr)))], ty=Ty.W))

        done = mir.cont()
        b.jnz(failed, self._exc.raised(op.instr, state), done)
        b.block(done)
        self._frames.consumed(state, op.consumed, popped=state.callee is not None)
        return b.sr_pinned(id(None), immortal=True) if op.rep is Rep.REF else None


##
# Rule registrations


@lowers(IsTypeVersion)
def _is_type_version(lo: LowerRuleCtx, op: IsTypeVersion) -> MirValue | None:
    return lo.attributes.is_type_version(op)


@lowers(GuardClassVersion)
def _guard_class_version(lo: LowerRuleCtx, op: GuardClassVersion) -> MirValue | None:
    return lo.attributes.guard_class_version(op)


@lowers(GuardVersionSet)
def _guard_version_set(lo: LowerRuleCtx, op: GuardVersionSet) -> MirValue | None:
    return lo.attributes.guard_version_set(op)


@lowers(GuardNoDict)
def _guard_no_dict(lo: LowerRuleCtx, op: GuardNoDict) -> MirValue | None:
    return lo.attributes.guard_no_dict(op)


@lowers(LoadTupleItem)
def _load_tuple_item(lo: LowerRuleCtx, op: LoadTupleItem) -> MirValue | None:
    return lo.attributes.load_tuple_item(op)


@lowers(LoadGetSet)
def _load_getset(lo: LowerRuleCtx, op: LoadGetSet) -> MirValue | None:
    return lo.attributes.load_getset(op)


@lowers(LoadMember)
def _load_member(lo: LowerRuleCtx, op: LoadMember) -> MirValue | None:
    return lo.attributes.load_member(op)


@lowers(StoreMember)
def _store_member(lo: LowerRuleCtx, op: StoreMember) -> MirValue | None:
    return lo.attributes.store_member(op)


@lowers(LoadClass)
def _load_class(lo: LowerRuleCtx, op: LoadClass) -> MirValue | None:
    return lo.attributes.load_class(op)


@lowers(LoadTypeName)
def _load_type_name(lo: LowerRuleCtx, op: LoadTypeName) -> MirValue | None:
    return lo.attributes.load_type_name(op)


@lowers(MakeBoundMethod)
def _make_bound_method(lo: LowerRuleCtx, op: MakeBoundMethod) -> MirValue | None:
    return lo.attributes.make_bound_method(op)


@lowers(StoreField)
def _store_field(lo: LowerRuleCtx, op: StoreField) -> MirValue | None:
    return lo.attributes.store_field(op)


@lowers(DeleteField)
def _delete_field(lo: LowerRuleCtx, op: DeleteField) -> MirValue | None:
    return lo.attributes.delete_field(op)
