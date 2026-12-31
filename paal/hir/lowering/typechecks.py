"""
Type-predicate and weakref lowering rules (`TypeOf`, `IsInstance*`, `IsSubclass*`, `WeakrefGet`, `WeakrefNew`).

Extracted from `calls.py` so runtime type-check caching strategies (ABC packed counter cache, leaf plain-class
global cache, single-class pair cache, and 4-word LRU site cache) live in one focused module.
"""
import ctypes as ct
import typing as ta

from ... import _rt
from ...llpy.lib.typechecks import _CACHE_HASH_MUL as _PLAIN_CLASS_HASH_MUL
from ...llpy.lib.typechecks import INST_NO_ADDR as _INST_NO_ADDR
from ...llpy.lib.typechecks import INST_SHIFT as _INST_SHIFT
from ...llpy.lib.typechecks import INST_YES_ADDR as _INST_YES_ADDR
from ...llpy.lib.typechecks import PLAIN_CLASS_CACHE_ADDR as _PLAIN_CLASS_CACHE_ADDR
from ...llpy.lib.typechecks import PLAIN_CLASS_SHIFT as _PLAIN_CLASS_SHIFT
from ...mir.nodes import Const as MirConst
from ...mir.nodes import ScalarConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsSubclass
from ..ir.ops import IsSubclassKnown
from ..ir.ops import TypeOf
from ..ir.ops import WeakrefGet
from ..ir.ops import WeakrefNew
from ..ir.values import Value
from .assets import RuntimeAssets
from .callouts import CallOutCoordinator
from .excpads import ExceptionPads
from .framesync import FrameSync
from .guardsink import GuardDeoptSink
from .mirstate import MirEmitter
from .rules import lowers


if ta.TYPE_CHECKING:
    from .context import LowerRuleCtx


##


_TYPE = _rt.get_type_layout()

# A site's cached answers (ops.IsInstance.cached): 4 words - [no0, no1, yes0, yes1] - and what each holds while empty.
_NO_VERSION = 1 << 40


def _is_leaf_exact_type(c: type) -> bool:
    """True when `c` cannot have subclasses (non-basetype) or is a heap type with `tp_subclasses == NULL`."""

    flags = c.__flags__
    if not (flags & _TYPE['basetype_flag']):
        return True

    if not (flags & _TYPE['heaptype_flag']):
        return False

    return ct.c_void_p.from_address(id(c) + _TYPE['subclasses_offset']).value in (None, 0)


class TypecheckLowering:
    """Capability-injected lowering collaborator for `TypeOf`, `IsInstance*`, `IsSubclass*`, and `Weakref*`."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            frames: FrameSync,
            guards: GuardDeoptSink,
            exc: ExceptionPads,
            callouts: CallOutCoordinator,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._frames = frames
        self._guards = guards
        self._exc = exc
        self._callouts = callouts

    #
    # Remembered isinstance fast-path strategies

    def _remembered_abc(
            self,
            obj: MirValue,
            tp: MirValue,
            cls_val: Value,
            counter_addr: int,
            yes: str,
            asked: str,
            done: str,
    ) -> MirValue:
        """Single-word atomic packed `(abc_counter << 32) | tp_version_tag` against 3 site words `[yes0, no0, no1]`."""

        mir = self._mir
        assets = self._assets
        b = mir.b
        words = assets.site_words(3, 0)
        at = b.copy(words)
        tok = b.load(b.copy(counter_addr), ty=Ty.L, op='ldarl')
        tok_ok = mir.cont()
        b.jnz(b.cmp('cultl', tok, ScalarConst(1 << 31), ty=Ty.W), tok_ok, asked)
        b.block(tok_ok)

        version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
        key = b.or_(b.mul(tok, ScalarConst(1 << 32)), version)
        chk_no0, chk_no1, no = mir.cont(), mir.cont(), mir.cont()
        b.jnz(b.cmp('ceql', b.load(at, ty=Ty.L, atomic='relaxed'), key, ty=Ty.W), yes, chk_no0)
        b.block(chk_no0)
        b.jnz(b.cmp('ceql', b.load(b.add(at, 8), ty=Ty.L, atomic='relaxed'), key, ty=Ty.W), no, chk_no1)
        b.block(chk_no1)
        b.jnz(b.cmp('ceql', b.load(b.add(at, 16), ty=Ty.L, atomic='relaxed'), key, ty=Ty.W), no, asked)

        b.block(no)
        b.store(0, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(yes)
        b.store(1, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(asked)
        cls = mir.obj(cls_val)
        return check.not_none(b.call(
            assets.helper('ll_isinstance_abc_site'),
            [(Ty.L, obj), (Ty.L, cls), (Ty.L, at), (Ty.L, b.copy(counter_addr))],
            ty=Ty.W,
        ))

    def _remembered_leaf_plain(
            self,
            obj: MirValue,
            tp: MirValue,
            cls_val: Value,
            exact_types: tuple[type, ...],
            yes: str,
            done: str,
    ) -> MirValue:
        """
        Subclass-free target classes: verify no heap target gained subclasses, then probe the process-wide direct-mapped
        plain-`__class__` cache (`PLAIN_CLASS_CACHE_ADDR`).
        """

        mir = self._mir
        b = mir.b
        no = mir.cont()
        asked_cold = mir.cont(cold=True)
        for c in exact_types:
            if c.__flags__ & _TYPE['basetype_flag']:
                sub_ok = mir.cont()
                sub_p = b.load(b.add(b.copy(id(c)), _TYPE['subclasses_offset']), ty=Ty.L)
                b.jnz(b.cmp('ceql', sub_p, 0, ty=Ty.W), sub_ok, asked_cold)
                b.block(sub_ok)

        version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
        ver_ok, ent_ok = mir.cont(), mir.cont()
        b.jnz(b.cmp('cnel', version, 0, ty=Ty.W), ver_ok, asked_cold)
        b.block(ver_ok)
        idx = b.shr(b.mul(tp, b.copy(ScalarConst(int(_PLAIN_CLASS_HASH_MUL)))), _PLAIN_CLASS_SHIFT)
        ent = b.add(b.copy(_PLAIN_CLASS_CACHE_ADDR), b.shl(idx, 4))
        b.jnz(b.cmp('ceql', b.load(ent, ty=Ty.L, atomic='relaxed'), tp, ty=Ty.W), ent_ok, asked_cold)
        b.block(ent_ok)
        b.jnz(
            b.cmp('ceql', b.load_u32(b.add(ent, 8), atomic='relaxed'), version, ty=Ty.W),
            no,
            asked_cold,
        )

        b.block(no)
        b.store(0, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(yes)
        b.store(1, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(asked_cold, cold=True)
        cls = mir.obj(cls_val)
        return check.not_none(b.call(
            self._assets.helper('ll_isinstance_remembered'),
            [(Ty.L, obj), (Ty.L, cls)],
            ty=Ty.W,
        ))

    def _remembered_pair_cache(
            self,
            obj: MirValue,
            tp: MirValue,
            cls_val: Value,
            target_cls: type,
            yes: str,
            done: str,
    ) -> MirValue:
        """
        Single non-leaf plain class: probe the lock-free 1024-entry `(tp_ver << 32) | cls_ver` direct-mapped cache
        (`INST_YES_ADDR` / `INST_NO_ADDR`) with zero site words and zero thrashing across 100+ subclasses.
        """

        mir = self._mir
        b = mir.b
        no = mir.cont()
        asked_cold = mir.cont(cold=True)
        tv = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
        cv = b.load_u32(b.add(b.copy(id(target_cls)), _TYPE['version_offset']), atomic='relaxed')
        tv_ok, cv_ok, chk_no = mir.cont(), mir.cont(), mir.cont()
        b.jnz(b.cmp('cnel', tv, 0, ty=Ty.W), tv_ok, asked_cold)
        b.block(tv_ok)
        b.jnz(b.cmp('cnel', cv, 0, ty=Ty.W), cv_ok, asked_cold)
        b.block(cv_ok)

        key = b.or_(b.shl(tv, 32), cv)
        off = b.shl(b.shr(b.mul(key, b.copy(ScalarConst(int(_PLAIN_CLASS_HASH_MUL)))), _INST_SHIFT), 3)
        b.jnz(
            b.cmp('ceql', b.load(b.add(b.copy(_INST_YES_ADDR), off), ty=Ty.L, atomic='relaxed'), key, ty=Ty.W),
            yes,
            chk_no,
        )
        b.block(chk_no)
        b.jnz(
            b.cmp('ceql', b.load(b.add(b.copy(_INST_NO_ADDR), off), ty=Ty.L, atomic='relaxed'), key, ty=Ty.W),
            no,
            asked_cold,
        )

        b.block(no)
        b.store(0, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(yes)
        b.store(1, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(asked_cold, cold=True)
        cls = mir.obj(cls_val)
        return check.not_none(b.call(
            self._assets.helper('ll_isinstance_pair_cache'),
            [(Ty.L, obj), (Ty.L, cls)],
            ty=Ty.W,
        ))

    def _remembered_site4(
            self,
            obj: MirValue,
            tp: MirValue,
            cls_val: Value,
            *,
            had_exact_types: bool,
            yes: str,
            asked: str,
            done: str,
    ) -> MirValue:
        """4-word 2-NO + 2-YES (or 2-NO + 1-subclass-YES) LRU site cache backed by `ll_isinstance_site4`."""

        mir = self._mir
        assets = self._assets
        b = mir.b
        words = assets.site_words(4, _NO_VERSION)
        version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
        at = b.copy(words)

        if had_exact_types:
            chk_no1, chk_yes_sub, no = mir.cont(), mir.cont(), mir.cont()
            b.jnz(b.cmp('ceql', b.load(at, ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), no, chk_no1)
            b.block(chk_no1)
            b.jnz(b.cmp('ceql', b.load(b.add(at, 8), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), no, chk_yes_sub)
            b.block(chk_yes_sub)
            b.jnz(b.cmp('ceql', b.load(b.add(at, 16), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), yes, asked)
        else:
            chk_yes1, chk_no0, chk_no1, no = mir.cont(), mir.cont(), mir.cont(), mir.cont()
            b.jnz(b.cmp('ceql', b.load(b.add(at, 16), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), yes, chk_yes1)
            b.block(chk_yes1)
            b.jnz(b.cmp('ceql', b.load(b.add(at, 24), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), yes, chk_no0)
            b.block(chk_no0)
            b.jnz(b.cmp('ceql', b.load(at, ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), no, chk_no1)
            b.block(chk_no1)
            b.jnz(b.cmp('ceql', b.load(b.add(at, 8), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), no, asked)

        b.block(no)
        b.store(0, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(yes)
        b.store(1, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(asked)
        cls = mir.obj(cls_val)
        return check.not_none(b.call(
            assets.helper('ll_isinstance_site4'),
            [(Ty.L, obj), (Ty.L, cls), (Ty.L, at)],
            ty=Ty.W,
        ))

    def _remembered(
            self,
            obj: MirValue,
            cls_val: Value,
            cached: bool,
            abc_cached: bool,
            exact_types: tuple[type, ...],
            done: str,
    ) -> MirValue:
        """
        `isinstance`'s answer where it is to be had without running Python: dispatches between ABC site cache,
        exact-type direct checks + leaf/pair global caches, 4-word LRU site cache, or uncached `ob_type == cls`.
        """

        mir = self._mir
        b = mir.b
        tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
        yes, asked = mir.cont(), mir.cont()

        if abc_cached and (counter_addr := _rt.abc_counter_addr()):
            return self._remembered_abc(obj, tp, cls_val, counter_addr, yes, asked, done)

        if cached:
            if exact_types:
                for c in exact_types:
                    nxt = mir.cont()
                    b.jnz(b.cmp('ceql', tp, id(c), ty=Ty.W), yes, nxt)
                    b.block(nxt)

                if all(_is_leaf_exact_type(c) for c in exact_types):
                    return self._remembered_leaf_plain(obj, tp, cls_val, exact_types, yes, done)

                if len(exact_types) == 1 and type(exact_types[0]) is type:
                    return self._remembered_pair_cache(obj, tp, cls_val, exact_types[0], yes, done)

            return self._remembered_site4(
                obj,
                tp,
                cls_val,
                had_exact_types=bool(exact_types),
                yes=yes,
                asked=asked,
                done=done,
            )

        cls = mir.obj(cls_val)
        b.jnz(b.cmp('ceql', tp, cls, ty=Ty.W), yes, asked)
        b.block(yes)
        b.store(1, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(asked)
        return check.not_none(b.call(
            self._assets.helper('ll_isinstance_remembered'),
            [(Ty.L, obj), (Ty.L, cls)],
            ty=Ty.W,
        ))

    #
    # Lowering methods

    def type_of(self, op: TypeOf) -> MirValue | None:
        mir = self._mir
        b = mir.b
        return b.sr_new(b.load(b.add(mir.obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L))

    def is_instance(self, op: IsInstance) -> MirValue | None:
        mir = self._mir
        callouts = self._callouts
        b = mir.b
        state = check.not_none(op.state)
        obj = mir.obj(op.args[0])
        known, full, done = mir.cont(), mir.cont(cold=True), mir.cont()
        remembered = self._remembered(obj, op.args[1], op.cached, op.abc_cached, op.exact_types, done)
        b.jnz(b.cmp('csltw', remembered, 0, ty=Ty.W), full, known)
        b.block(known)
        b.store(remembered, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(full, cold=True)

        if callouts.frameless is not None:
            b.jmp(self._guards.leave(state))
        else:
            made = callouts.call_out_aside(op.instr, state)
            check.state(not made)  # (the lifter made every stack entry an object before this instruction)
            cls = mir.obj(op.args[1])
            answer = check.not_none(b.call(self._assets.helper('ll_isinstance'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))
            answered = mir.cont(cold=True)
            b.jnz(b.cmp('csltw', answer, 0, ty=Ty.W), self._exc.raised(op.instr, state), answered)
            b.block(answered, cold=True)
            b.store(b.cmp('cnew', answer, 0, ty=Ty.W), mir.meet_w, ty=Ty.W)
            b.jmp(done)

        b.block(done)
        self._frames.consumed(state, 4)
        return b.cmp('cnew', b.load(mir.meet_w, ty=Ty.W), 0, ty=Ty.W)

    def is_instance_known(self, op: IsInstanceKnown) -> MirValue | None:
        mir = self._mir
        b = mir.b
        state = check.not_none(op.state)
        obj = mir.obj(op.args[0])
        done = mir.cont()
        remembered = self._remembered(obj, op.args[1], op.cached, op.abc_cached, op.exact_types, done)
        self._guards.must(b.cmp('csgew', remembered, 0, ty=Ty.W), state)  # (not known: the interpreter's to find out)
        b.store(remembered, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(done)
        return b.cmp('cnew', b.load(mir.meet_w, ty=Ty.W), 0, ty=Ty.W)

    def is_subclass(self, op: IsSubclass) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        b = mir.b
        state = check.not_none(op.state)
        derived, cls = mir.obj(op.args[0]), mir.obj(op.args[1])
        remembered = check.not_none(b.call(
            assets.helper('ll_issubclass_remembered'),
            [(Ty.L, derived), (Ty.L, cls)],
            ty=Ty.W,
        ))
        if callouts.frameless is not None:
            known = mir.cont()
            b.jnz(b.cmp('csltw', remembered, 0, ty=Ty.W), self._guards.leave(state), known)
            b.block(known)
            return b.cmp('cnew', remembered, 0, ty=Ty.W)

        known, full, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('csltw', remembered, 0, ty=Ty.W), full, known)
        b.block(known)
        b.store(remembered, mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(full, cold=True)
        made = callouts.call_out_aside(op.instr, state)
        check.state(not made)
        answer = check.not_none(b.call(assets.helper('ll_issubclass'), [(Ty.L, derived), (Ty.L, cls)], ty=Ty.W))
        answered = mir.cont(cold=True)
        b.jnz(b.cmp('csltw', answer, 0, ty=Ty.W), self._exc.raised(op.instr, state), answered)
        b.block(answered, cold=True)
        b.store(b.cmp('cnew', answer, 0, ty=Ty.W), mir.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(done)
        self._frames.consumed(state, 4)
        return b.cmp('cnew', b.load(mir.meet_w, ty=Ty.W), 0, ty=Ty.W)

    def is_subclass_known(self, op: IsSubclassKnown) -> MirValue | None:
        mir = self._mir
        b = mir.b
        state = check.not_none(op.state)
        derived, cls = mir.obj(op.args[0]), mir.obj(op.args[1])
        remembered = check.not_none(b.call(
            self._assets.helper('ll_issubclass_remembered'),
            [(Ty.L, derived), (Ty.L, cls)],
            ty=Ty.W,
        ))
        self._guards.must(b.cmp('csgew', remembered, 0, ty=Ty.W), state)
        return b.cmp('cnew', remembered, 0, ty=Ty.W)

    def weakref_get(self, op: WeakrefGet) -> MirValue | None:
        mir = self._mir
        b = mir.b
        return b.sr_steal(check.not_none(b.call(
            self._assets.helper('ll_weakref_call'),
            [(Ty.L, mir.obj(op.args[0]))],
            ty=Ty.L,
        )))

    def weakref_new(self, op: WeakrefNew) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        b = mir.b
        state = check.not_none(op.state)
        ref = check.not_none(b.call(
            assets.helper('PyWeakref_NewRef'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, MirConst(0))],
            ty=Ty.L,
        ))
        ok, err = mir.cont(), mir.cont(cold=True)
        b.jnz_nonnull(ref, ok, err)
        b.block(err, cold=True)

        if callouts.frameless is not None:
            callouts.emit_frameless_throw(op.instr, state)

        elif state.callee is not None:
            callouts.emit_pure_callee_raised(op.instr, state)

        else:
            exc = check.not_none(b.call(assets.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
            callouts.call_out_aside(op.instr, state)
            b.call(assets.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
            b.jmp(self._exc.raised(op.instr, state))

        b.block(ok)
        return b.sr_steal(ref)


##
# Rule registrations


@lowers(TypeOf)
def _type_of(lo: LowerRuleCtx, op: TypeOf) -> MirValue | None:
    return lo.typechecks.type_of(op)


@lowers(IsInstance)
def _is_instance(lo: LowerRuleCtx, op: IsInstance) -> MirValue | None:
    return lo.typechecks.is_instance(op)


@lowers(IsInstanceKnown)
def _is_instance_known(lo: LowerRuleCtx, op: IsInstanceKnown) -> MirValue | None:
    return lo.typechecks.is_instance_known(op)


@lowers(IsSubclass)
def _is_subclass(lo: LowerRuleCtx, op: IsSubclass) -> MirValue | None:
    return lo.typechecks.is_subclass(op)


@lowers(IsSubclassKnown)
def _is_subclass_known(lo: LowerRuleCtx, op: IsSubclassKnown) -> MirValue | None:
    return lo.typechecks.is_subclass_known(op)


@lowers(WeakrefGet)
def _weakref_get(lo: LowerRuleCtx, op: WeakrefGet) -> MirValue | None:
    return lo.typechecks.weakref_get(op)


@lowers(WeakrefNew)
def _weakref_new(lo: LowerRuleCtx, op: WeakrefNew) -> MirValue | None:
    return lo.typechecks.weakref_new(op)
