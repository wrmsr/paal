"""Special-method (`LOAD_SPECIAL`) and `super()` (`LOAD_SUPER_ATTR`) lifting rules."""
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ..ir.ops import Const
from ..ir.ops import GuardIs
from ..ir.ops import IsTypeVersion
from ..ir.ops import Null
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualFunc
from ..ir.ops import VirtualTuple
from ..ir.reps import Rep
from ..ir.values import Phi
from ..ir.values import Value
from .capabilities.effects import FrameEffects
from .capabilities.framemodel import FrameStateModel
from .capabilities.graphemit import GraphEmitter
from .capabilities.policy import CompilePolicy
from .capabilities.scopes import LiftScopeStack
from .inlining.common import LiftInstrFn
from .plans import plan_special_method
from .plans import plan_super
from .plans import plan_super_attr
from .tracking import Entry
from .tracking import TypeFact
from .tracking import fixed_type


if ta.TYPE_CHECKING:
    from .inlining.core import Splicer


##


_SPECIAL_NAMES: tuple[str, ...] = (
    '__enter__',
    '__exit__',
    '__aenter__',
    '__aexit__',
)


class SpecialAttrRules:
    """`LOAD_SPECIAL` (`with`/`async with`) and `LOAD_SUPER_ATTR` (`super()`) attribute resolution."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            effects: FrameEffects,
            splicer: Splicer,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._effects = effects
        self._splicer = splicer

    # `with` / `async with` special methods (`LOAD_SPECIAL`)

    def load_special(self, instr: DecodedInstr) -> bool:
        """
        LOAD_SPECIAL (`__enter__`, `__exit__`, `__aenter__`, `__aexit__`): looked up on `Py_TYPE(self)` alone
        (never the instance dict). Pushes `(method, self_or_null)` behind `GuardType`, unlocking splicing of
        context manager `__enter__`/`__exit__`.
        """

        if not (0 <= instr.oparg < len(_SPECIAL_NAMES)):
            return False

        frames = self._frames
        scopes = self._scopes
        st = frames.state
        owner = st.stack[-1]
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False

        if isinstance(owner.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            owner = st.stack[-1] = frames.as_object(owner)

        name = _SPECIAL_NAMES[instr.oparg]
        v = owner.value
        known = frames.known_type(v)
        seen = scopes.profile.operand_types(instr.offset)
        cls = known if known is not None else seen[0] if seen else None
        if cls is None:
            poly = scopes.profile.receiver_types(instr.offset)
            if poly is not None:
                return self._polymorphic_special(instr, owner, name, poly)
            return False

        if not self._load_special_for(instr, owner, name, cls):
            return False

        if scopes.inline is not None and known is not None and (not seen or seen[0] is None):
            scopes.inline.monomorphized = True
        return True

    def _load_special_for(self, instr: DecodedInstr, owner: Entry, name: str, cls: type) -> bool:
        plan = plan_special_method(cls, name)
        if plan is None:
            return False

        graph = self._graph
        frames = self._frames
        st = frames.state
        state = frames.frame_state(instr)
        frames.guard_type(owner.value, cls, plan.version, state)
        graph.record_class_assumption('special', cls, name, plan.member, extra_str=plan.receiver)
        graph.pin(plan.member)
        st.stack[-1] = Entry(graph.emit(Const(obj=plan.member, type=fixed_type(plan.member))))
        if plan.receiver == 'self':
            st.stack.append(owner)

        elif plan.receiver == 'class':
            graph.pin(cls)
            st.stack.append(Entry(graph.emit(Const(obj=cls, type=fixed_type(cls)))))
            if owner.owned:
                self._effects.release(instr, [owner.value])

        else:
            st.stack.append(Entry(graph.emit(Null())))
            if owner.owned:
                self._effects.release(instr, [owner.value])

        return True

    def _polymorphic_special(self, instr: DecodedInstr, owner: Entry, name: str, classes: tuple[type, ...]) -> bool:
        if len(classes) < 2 or len({id(c) for c in classes}) != len(classes):
            return False
        versions = tuple(_rt.type_version(c) for c in classes)
        if not all(versions):
            return False

        graph = self._graph
        frames = self._frames
        owner_v = owner.value
        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        last_i = len(classes) - 1
        for i, (cls, ver) in enumerate(zip(classes, versions)):
            def make_cond(c: type = cls, v: int = ver) -> Value:
                graph.pin(c)
                return graph.emit(IsTypeVersion(args=[owner_v], cls=c, version=v))

            def run_arm(c: type = cls, v: int = ver, checked: bool = i < last_i) -> bool:
                if checked:
                    frames.state.types[owner_v] = TypeFact(c, v)
                return self._load_special_for(instr, frames.state.stack[-1], name, c)

            arms.append((make_cond if i < last_i else None, run_arm, f'special {cls.__name__}'))

        if not self._splicer.split_polymorphic(arms, join_note='special join'):
            return False

        fn_val = frames.state.stack[-2].value
        if (
            isinstance(fn_val, Phi) and
            len(fn_val.incoming) == len(classes) and
            all(isinstance(c, Const) for c in fn_val.incoming)
        ):
            frames.state.poly_types[fn_val] = tuple(
                (c.obj, owner_v, TypeFact(cls, ver))
                for c, cls, ver in zip(fn_val.incoming, classes, versions)
                if isinstance(c, Const)
            )

        return True

    # `super()`

    def load_super(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        """
        LOAD_SUPER_ATTR: method form (`super().m(...)` or `super(Cls, self).m(...)`) and non-method property/constant
        form (`super().prop`, `super().CONST`). Resolves directly at compile time for a monomorphic or 2..6-way
        polymorphic receiver `self` - zero `super` object, zero MRO walk, enabling splicing and `CallKnown`.
        """

        scopes = self._scopes
        st = self._frames.state
        if len(st.stack) < 3:
            return False

        named, cls, me = st.stack[-3], st.stack[-2], st.stack[-1]
        if not (isinstance(named.value, Const) and named.value.obj is super):
            return False
        if any(e.value.rep is not Rep.REF or e.local is not None for e in (cls, me)):
            return False

        explicit_owner = cls.value.obj if (isinstance(cls.value, Const) and isinstance(cls.value.obj, type)) else None
        if (instr.oparg & 2) and explicit_owner is None:
            return False

        fact = st.types.get(me.value)
        seen = scopes.profile.operand_types(instr.offset)
        prof_of = seen[2] if seen and len(seen) == 3 else seen[0] if seen and len(seen) == 1 else None
        of = fact.cls if fact is not None else prof_of
        if of is None:
            poly = scopes.profile.receiver_types(instr.offset)
            if poly is not None:
                return self._polymorphic_super(instr, poly, explicit_owner, lift_instr)
            return False

        if not (instr.oparg & 1):
            return self._load_super_attr_for(instr, of, explicit_owner, lift_instr)
        return self._load_super_for(instr, of, explicit_owner)

    def _load_super_attr_for(
            self,
            instr: DecodedInstr,
            of: type,
            explicit_owner: type | None,
            lift_instr: LiftInstrFn,
    ) -> bool:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        st = frames.state
        cls, me = st.stack[-2], st.stack[-1]
        name = scopes.code.co_names[instr.oparg >> 2]
        plan = plan_super_attr(
            of,
            scopes.code,
            name,
            explicit_owner=explicit_owner,
        )
        if plan is None:
            return False

        need_cls_guard = not (isinstance(cls.value, Const) and cls.value.obj is plan.owner)
        if plan.getter is not None:
            if not self._policy.can_call_out(instr) or not _rt.code_state_addr(plan.getter.__code__):
                return False

            if self._splicer.splice(
                instr,
                plan.getter,
                1,
                3,
                lift_instr=lift_instr,
                guard_self=(me.value, of, plan.version),
                guard_is=(cls.value, plan.owner) if need_cls_guard else None,
            ):
                graph.pin(of)
                graph.pin(plan.owner)
                graph.record_class_assumption('super_attr', of, name, plan.getter, flag=True, extra_obj=plan.owner)
                return True
            return False

        state = frames.frame_state(instr)
        if need_cls_guard:
            graph.emit(GuardIs(args=[cls.value], obj=plan.owner, state=state))
        frames.guard_type(me.value, of, plan.version, state)
        graph.record_class_assumption('super_attr', of, name, plan.found, flag=False, extra_obj=plan.owner)
        graph.pin(plan.owner)
        graph.pin(plan.found)
        del st.stack[-3:]
        st.stack.append(Entry(graph.emit(Const(obj=plan.found, type=fixed_type(plan.found)))))

        to_rel = [e.value for e in (cls, me) if e.owned]
        if to_rel:
            self._effects.release(instr, to_rel)
        return True

    def _load_super_for(
            self,
            instr: DecodedInstr,
            of: type,
            explicit_owner: type | None,
    ) -> bool:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        st = frames.state
        cls, me = st.stack[-2], st.stack[-1]
        name = scopes.code.co_names[instr.oparg >> 2]
        plan = plan_super(
            of,
            scopes.code,
            name,
            explicit_owner=explicit_owner,
        )
        if plan is None:
            return False

        state = frames.frame_state(instr)
        if not (isinstance(cls.value, Const) and cls.value.obj is plan.owner):
            graph.emit(GuardIs(args=[cls.value], obj=plan.owner, state=state))
        frames.guard_type(me.value, of, plan.version, state)
        graph.record_class_assumption('super', of, name, plan.found, extra_obj=plan.owner)
        graph.pin(plan.owner)
        graph.pin(plan.found)
        del st.stack[-3:]
        st.stack.append(Entry(graph.emit(Const(obj=plan.found, type=fixed_type(plan.found)))))
        st.stack.append(me)
        if cls.owned:
            self._effects.release(instr, [cls.value])
        return True

    def _polymorphic_super(
            self,
            instr: DecodedInstr,
            classes: tuple[type, ...],
            explicit_owner: type | None,
            lift_instr: LiftInstrFn,
    ) -> bool:
        """2..6-way polymorphic inline cache for `LOAD_SUPER_ATTR` method form across receiver subclasses."""

        if len(classes) < 2 or len({id(c) for c in classes}) != len(classes):
            return False
        versions = tuple(_rt.type_version(c) for c in classes)
        if not all(versions):
            return False

        graph = self._graph
        frames = self._frames
        me_v = frames.state.stack[-1].value
        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        last_i = len(classes) - 1
        for i, (cls_i, ver_i) in enumerate(zip(classes, versions)):
            def make_cond(c: type = cls_i, v: int = ver_i) -> Value:
                graph.pin(c)
                return graph.emit(IsTypeVersion(args=[me_v], cls=c, version=v))

            def run_arm(c: type = cls_i, v: int = ver_i, checked: bool = i < last_i) -> bool:
                if checked:
                    frames.state.types[me_v] = TypeFact(c, v)
                if not (instr.oparg & 1):
                    return self._load_super_attr_for(instr, c, explicit_owner, lift_instr)
                return self._load_super_for(instr, c, explicit_owner)

            arms.append((make_cond if i < last_i else None, run_arm, f'super {cls_i.__name__}'))

        if not self._splicer.split_polymorphic(arms, join_note='super join'):
            return False

        if instr.oparg & 1:
            fn_val = frames.state.stack[-2].value
            if (
                isinstance(fn_val, Phi) and
                len(fn_val.incoming) == len(classes) and
                all(isinstance(c, Const) for c in fn_val.incoming)
            ):
                frames.state.poly_types[fn_val] = tuple(
                    (c.obj, me_v, TypeFact(cls_i, ver_i))
                    for c, cls_i, ver_i in zip(fn_val.incoming, classes, versions)
                    if isinstance(c, Const)
                )

        return True
