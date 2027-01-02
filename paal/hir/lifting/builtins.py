"""
Instructions on objects of the builtin types, typed: a truth test answered by a size or a sign, a subscript of a
tuple, a list or a str by an int.

The operand's type is what the lifter knows of it - or what the profile has seen, held by a guard that leaves to the
interpreter. What is then read is where the type keeps it: nothing is called that could run Python, so these forms
stand in a body spliced into its caller as well as anywhere else (where an instruction left to the interpreter's own
helper stops the splice).
"""
import array as _array
import collections
import io
import opcode
import re
import types
import typing as ta

from ... import _rt
from ...bytecode.codeattrs import code_bytes
from ...bytecode.codeattrs import has_cellvars
from ...bytecode.codeattrs import has_freevars
from ...bytecode.decoding import DecodedInstr
from ...utils import check
from ..ir.ops import ArrayDoubleItem
from ..ir.ops import ArrayIntItem
from ..ir.ops import BoolOf
from ..ir.ops import BoolToInt
from ..ir.ops import BuildTuple
from ..ir.ops import ByteArrayItem
from ..ir.ops import ByteArraySlice
from ..ir.ops import BytesItem
from ..ir.ops import BytesSlice
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import CheckBreaker
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Contains
from ..ir.ops import ContainsDictInt
from ..ir.ops import ContainsListInt
from ..ir.ops import ContainsSetInt
from ..ir.ops import DictItem
from ..ir.ops import DictLookupTuple2
from ..ir.ops import Dup
from ..ir.ops import FloatCompare
from ..ir.ops import GetIter
from ..ir.ops import GuardFunction
from ..ir.ops import GuardIs
from ..ir.ops import GuardTupleLen
from ..ir.ops import GuardVersionSet
from ..ir.ops import IntCompare
from ..ir.ops import IsNone
from ..ir.ops import IsTypeVersion
from ..ir.ops import Item
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import ListSlice
from ..ir.ops import MakeGen1
from ..ir.ops import Null
from ..ir.ops import StoreArrayDouble
from ..ir.ops import StoreArrayInt
from ..ir.ops import StoreByteArrayItem
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreListInt
from ..ir.ops import StrSlice
from ..ir.ops import Truth
from ..ir.ops import TupleItem
from ..ir.ops import TupleSlice
from ..ir.ops import UnboxIntIndex
from ..ir.ops import UnpackItem
from ..ir.ops import UnpackList
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualFunc
from ..ir.ops import VirtualTuple
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Phi
from ..ir.values import Value
from ..profiling.hints import InterpreterHints
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.profile import EmptyProfile
from .capabilities.branchpolicy import LandingBranchPolicy
from .capabilities.coercer import ValueCoercer
from .capabilities.effects import FrameEffects
from .capabilities.framemodel import FrameStateModel
from .capabilities.graphemit import GraphEmitter
from .capabilities.policy import CompilePolicy
from .capabilities.scopes import LiftScopeStack
from .inlining.common import LiftInstrFn
from .plans import exact_plain_params
from .plans import plan_dunder_method
from .plans import plan_special_method
from .subtypes import SubtypeDictPlan
from .subtypes import is_plain_dict_subclass
from .subtypes import plan_subtype_dict
from .tracking import Entry
from .tracking import TypeFact
from .tracking import type_in


if ta.TYPE_CHECKING:
    from .inlining.core import Splicer
    from .lifter.arrays import ArrayTypeInferrer


##


# the types whose truth is a word of the object's (ops.Truth), and those an int subscripts (ops.Item)
TRUTHS: frozenset[type] = frozenset({
    list,
    tuple,
    str,
    bytes,
    bytearray,
    _array.array,
    dict,
    frozendict,
    set,
    frozenset,
    collections.deque,
    int,
    float,
})

ITEMS: frozenset[type] = frozenset({
    tuple,
    list,
    str,
})

_ARRAY_TYPE: type = _array.array

# key types whose hash and equality are pure C and never invoke user Python
_PURE_KEYS: frozenset[type] = frozenset({
    str,
    int,
    bytes,
    type,
    bool,
    type(None),
    sentinel,
})


def is_pure_key_cls(cls: type | None) -> bool:
    if cls is None:
        return False
    if type_in(cls, _PURE_KEYS):
        return True
    if issubclass(cls, type):
        return cls.__hash__ is type.__hash__ and cls.__eq__ is object.__eq__
    if (
        issubclass(cls, int) and
        cls.__hash__ is int.__hash__ and
        cls.__eq__ is int.__eq__
    ):
        return True
    return (
        cls.__hash__ is object.__hash__ and
        cls.__eq__ is object.__eq__
    )


def is_pure_or_tuple_key_cls(cls: type | None) -> bool:
    return cls is tuple or is_pure_key_cls(cls)


def is_pure_eq_cls(cls: type | None) -> bool:
    if cls is None:
        return False
    if type_in(cls, _PURE_KEYS):
        return True
    if (
        issubclass(cls, int) and
        cls.__eq__ is int.__eq__ and
        cls.__ne__ is int.__ne__
    ):
        return True
    return (
        getattr(cls, '__eq__', None) is object.__eq__ and
        getattr(cls, '__ne__', None) is object.__ne__
    )


_DICT_ITEMS_TYPE: type = type({}.items())
_DICT_KEYS_TYPE: type = type({}.keys())
_DICT_VALUES_TYPE: type = type({}.values())
_LIST_ITER_TYPE: type = type(iter([]))
_TUPLE_ITER_TYPE: type = type(iter(()))
_RANGE_ITER_TYPE: type = type(iter(range(0)))
_DICT_KEYITER_TYPE: type = type(iter({}))
_STR_ITER_TYPE: type = type(iter(''))
_BYTES_ITER_TYPE: type = type(iter(b''))
_ARRAY_ITER_TYPE: type = type(iter(_array.array('i')))
_LIST_REV_ITER_TYPE: type = type(reversed([]))
_DICT_REV_KEYITER_TYPE: type = type(reversed({}))
_DICT_REV_VALITER_TYPE: type = type(reversed({}.values()))
_DICT_REV_ITEMITER_TYPE: type = type(reversed({}.items()))

_HEAPTYPE = 1 << 9

# Static C types whose instances are unconditionally truthy (no nb_bool, sq_length, or mp_length).
_ALWAYS_TRUE_STATIC: frozenset[type] = frozenset({
    object,
    re.Match,
    types.FunctionType,
    types.MethodType,
    types.BuiltinFunctionType,
    types.MethodDescriptorType,
    types.WrapperDescriptorType,
    types.ModuleType,
    io.StringIO,
    io.BytesIO,
    sentinel,
})


def _is_always_true(cls: type) -> bool:
    """Whether every exact instance of `cls` is guaranteed truthy (`bool(x) is True`, runs no Python)."""

    if type_in(cls, _ALWAYS_TRUE_STATIC):
        return True
    if not (cls.__flags__ & _HEAPTYPE):
        return False

    for k in cls.__mro__:
        if k is object:
            return True
        if not (k.__flags__ & _HEAPTYPE):
            return False
        d = k.__dict__
        if '__bool__' in d or '__len__' in d:
            return False

    return False


def _seq_subclass_base(cls: type | None, dunder: str) -> type | None:
    """Return `list` or `tuple` if `cls` is a strict subclass inheriting `base.<dunder>` unmodified."""

    if cls is None or cls is list or cls is tuple:
        return None
    if issubclass(cls, list) and getattr(cls, dunder, None) is getattr(list, dunder):
        return list
    if issubclass(cls, tuple) and getattr(cls, dunder, None) is getattr(tuple, dunder):
        return tuple
    return None


# built-in iterable types whose tp_iter is pure C and never runs Python
_PURE_ITERS: frozenset[type] = frozenset({
    list,
    tuple,
    range,
    dict,
    frozendict,
    str,
    bytes,
    bytearray,
    _ARRAY_TYPE,
    set,
    frozenset,
    collections.deque,
    types.GeneratorType,
    enumerate,
    zip,
    reversed,
    map,
    filter,
    _DICT_ITEMS_TYPE,
    _DICT_KEYS_TYPE,
    _DICT_VALUES_TYPE,
    _LIST_ITER_TYPE,
    _TUPLE_ITER_TYPE,
    _RANGE_ITER_TYPE,
    _DICT_KEYITER_TYPE,
    _STR_ITER_TYPE,
    _BYTES_ITER_TYPE,
    _LIST_REV_ITER_TYPE,
    _DICT_REV_KEYITER_TYPE,
    _DICT_REV_VALITER_TYPE,
    _DICT_REV_ITEMITER_TYPE,
})

_ITER_TYPES: ta.Mapping[type, type] = frozendict({
    list: _LIST_ITER_TYPE,
    tuple: _TUPLE_ITER_TYPE,
    range: _RANGE_ITER_TYPE,
    dict: _DICT_KEYITER_TYPE,
    frozendict: _DICT_KEYITER_TYPE,
    str: _STR_ITER_TYPE,
    bytes: _BYTES_ITER_TYPE,
    bytearray: type(iter(bytearray())),
    _ARRAY_TYPE: _ARRAY_ITER_TYPE,
    set: type(iter(set())),
    frozenset: type(iter(frozenset())),
    collections.deque: type(iter(collections.deque())),
    types.GeneratorType: types.GeneratorType,
    enumerate: enumerate,
    zip: zip,
    reversed: reversed,
    map: map,
    filter: filter,
    _DICT_ITEMS_TYPE: type(iter({}.items())),
    _DICT_KEYS_TYPE: type(iter({}.keys())),
    _DICT_VALUES_TYPE: type(iter({}.values())),
    _LIST_ITER_TYPE: _LIST_ITER_TYPE,
    _TUPLE_ITER_TYPE: _TUPLE_ITER_TYPE,
    _RANGE_ITER_TYPE: _RANGE_ITER_TYPE,
    _DICT_KEYITER_TYPE: _DICT_KEYITER_TYPE,
    _STR_ITER_TYPE: _STR_ITER_TYPE,
    _BYTES_ITER_TYPE: _BYTES_ITER_TYPE,
    _LIST_REV_ITER_TYPE: _LIST_REV_ITER_TYPE,
    _DICT_REV_KEYITER_TYPE: _DICT_REV_KEYITER_TYPE,
    _DICT_REV_VALITER_TYPE: _DICT_REV_VALITER_TYPE,
    _DICT_REV_ITEMITER_TYPE: _DICT_REV_ITEMITER_TYPE,
})

_SELF_ITERS: frozenset[type] = frozenset(cls for cls, it_cls in _ITER_TYPES.items() if cls is it_cls)

_RETURN_GENERATOR = opcode.opmap['RETURN_GENERATOR']
_CO_COROUTINE_MASK = 0x80 | 0x100  # CO_COROUTINE | CO_ITERABLE_COROUTINE
_PLAIN_GEN_MASK = 0x2AD  # CO_OPTIMIZED | CO_VARARGS | CO_VARKEYWORDS | CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR
_PLAIN_GEN_WANT = 0x21   # CO_OPTIMIZED | CO_GENERATOR


def _is_plain_gen1(fn: types.FunctionType) -> bool:
    code = fn.__code__
    cb = code_bytes(code)
    return (
        (code.co_flags & _PLAIN_GEN_MASK) == _PLAIN_GEN_WANT and
        code.co_argcount == 1 and code.co_kwonlyargcount == 0 and
        not has_freevars(code) and not has_cellvars(code) and
        fn.__defaults__ is None and fn.__kwdefaults__ is None and
        bool(cb) and cb[0] == _RETURN_GENERATOR
    )


# BINARY_OP's oparg for `x[i]` (NB_SUBSCR)
SUBSCR = 26


class BuiltinRules:
    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            branches: LandingBranchPolicy,
            arrays: ArrayTypeInferrer,
            splicer: Splicer,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._coercer = coercer
        self._effects = effects
        self._branches = branches
        self._arrays = arrays
        self._splicer = splicer

    def _exactly(self, v: Value, cls: type, state: FrameState) -> bool:
        """Hold `v` to being exactly a `cls` - by a guard, where it is not known to be. False: not here."""

        frames = self._frames
        if frames.known_type(v) is cls:
            return True
        version = _rt.type_version(cls)
        if not version:
            return False
        frames.guard_type(v, cls, version, state)
        return True

    def _guard_dict_container(
            self,
            container: Value,
            kind: type,
            dunder: str,
            state: FrameState,
            subtype_plan: SubtypeDictPlan | None = None,
    ) -> bool:
        if subtype_plan is not None:
            self._graph.pin(dict)
            self._graph.emit(GuardVersionSet(
                base=dict,
                attr='',
                kind=subtype_plan.kind,
                versions=subtype_plan.versions,
                mask=subtype_plan.mask,
                args=[container],
                state=state,
            ))
            return True

        if not self._exactly(container, kind, state):
            return False
        if kind is not dict and kind is not frozendict:
            self._graph.pin(kind)
            self._graph.record_class_assumption('plain_dict', kind, dunder)
        return True

    def truth(self, instr: DecodedInstr) -> bool:
        """TO_BOOL of a number, of None, or of an object whose type keeps its truth in a word."""

        frames = self._frames
        graph = self._graph
        scopes = self._scopes
        st = frames.state
        top = st.stack[-1]
        v = top.value
        if v.rep is Rep.INT:
            st.stack[-1] = Entry(graph.emit(IntCompare(
                cond='ne', args=[v, graph.emit(ConstInt(value=0))],
            )))
            return True

        if v.rep is Rep.FLOAT:
            graph.pin(0.0)
            st.stack[-1] = Entry(graph.emit(FloatCompare(
                cond='ne', args=[v, graph.emit(ConstFloat(obj=0.0))],
            )))
            return True

        if v.rep is not Rep.REF or top.local is not None:
            return False

        if isinstance(v, VirtualTuple):
            st.stack[-1] = Entry(graph.emit(ConstBool(value=bool(v.args))))
            return True

        if isinstance(v, VirtualEmptyDict):
            st.stack[-1] = Entry(graph.emit(ConstBool(value=False)))
            return True

        if (
            isinstance(v, Const) and
            type_in(type(v.obj), (
                int,
                float,
                bool,
                str,
                bytes,
                tuple,
                frozenset,
                frozendict,
                type(None),
            ))
        ):
            st.stack[-1] = Entry(graph.emit(ConstBool(value=bool(v.obj))))
            return True

        prof = scopes.profile
        seen = prof.operand_types(instr.offset)
        cls = frames.taken_for(top, seen[0] if seen else None)
        state = frames.frame_state(instr)
        flag: Value
        if cls is type(None):
            if not (isinstance(v, Const) and v.obj is None):
                graph.emit(GuardIs(args=[v], obj=None, state=state))
            flag = graph.emit(ConstBool(value=False))

        elif (
                cls is not None and
                cls is not bool and
                cls is not int and
                not isinstance(prof, InterpreterHints) and
                frames.known_type(v) is None and
                (type_in(cls, TRUTHS) or _is_always_true(cls)) and
                self._polymorphic_truth(instr, top, (type(None), cls))
        ):
            return True

        elif type_in(cls, TRUTHS) and self._exactly(v, cls, state):
            flag = graph.emit(Truth(kind=cls, args=[v]))

        elif (
                cls is not None and
                getattr(cls, '__bool__', None) is None and
                (sub_t := _seq_subclass_base(cls, '__len__')) is not None and
                self._exactly(v, cls, state)
        ):
            flag = graph.emit(Truth(kind=sub_t, args=[v]))

        elif cls is not None and _is_always_true(cls) and self._exactly(v, cls, state):
            flag = graph.emit(ConstBool(value=True))

        elif cls is None and (poly := prof.receiver_types(instr.offset)) is not None:
            return self._polymorphic_truth(instr, top, poly)

        else:
            return False

        st.stack[-1] = Entry(flag)
        if top.owned:
            self._effects.release(instr, [v])
        return True

    def _polymorphic_truth(self, instr: DecodedInstr, top: Entry, classes: tuple[type, ...]) -> bool:
        """Polymorphic inline cache (2..6 types) for TO_BOOL (e.g. `Tree | None`, `list | None`, `str | None`)."""

        if len(classes) < 2 or len({id(c) for c in classes}) != len(classes):
            return False
        if not all(c is type(None) or c is bool or type_in(c, TRUTHS) or _is_always_true(c) for c in classes):
            return False
        versions = tuple(_rt.type_version(c) for c in classes)
        if not all(versions):
            return False
        graph = self._graph
        frames = self._frames
        effects = self._effects
        val = top.value

        # Check NoneType first when present so `if x:` on nullable objects starts with a single pointer compare.
        order = sorted(range(len(classes)), key=lambda idx: 0 if classes[idx] is type(None) else 1)
        ordered_classes = tuple(classes[idx] for idx in order)
        ordered_versions = tuple(versions[idx] for idx in order)
        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        last_i = len(ordered_classes) - 1

        for i, (cls, ver) in enumerate(zip(ordered_classes, ordered_versions)):
            def make_cond(c: type = cls, v: int = ver) -> Value:
                if c is type(None):
                    return graph.emit(IsNone(args=[val]))
                graph.pin(c)
                return graph.emit(IsTypeVersion(args=[val], cls=c, version=v))

            def run_arm(c: type = cls, v: int = ver, checked: bool = i < last_i) -> bool:
                if checked:
                    frames.state.types[val] = TypeFact(c, v)
                st_now = frames.frame_state(instr)
                if c is type(None):
                    if not checked:
                        graph.emit(GuardIs(args=[val], obj=None, state=st_now))
                    flag: Value = graph.emit(ConstBool(value=False))

                elif c is bool:
                    flag = graph.emit(BoolOf(args=[val], state=st_now))

                elif type_in(c, TRUTHS):
                    if not checked:
                        frames.guard_type(val, c, v, st_now)
                    flag = graph.emit(Truth(kind=c, args=[val]))

                else:
                    if not checked:
                        frames.guard_type(val, c, v, st_now)
                    flag = graph.emit(ConstBool(value=True))

                frames.state.stack[-1] = Entry(flag)
                if top.owned:
                    effects.release(instr, [val])
                return True

            arms.append((make_cond if i < last_i else None, run_arm, f'truth {cls.__name__}'))

        return self._splicer.split_polymorphic(arms, join_note='truth join')

    def _make_gen_iter(self, instr: DecodedInstr, top: Entry, cls: type) -> bool:
        """Emit direct in-place generator creation for a class whose `__iter__` is a plain 1-arg generator."""

        spec = plan_special_method(cls, '__iter__')
        if spec is None or spec.receiver != 'self' or type(spec.member) is not types.FunctionType:
            return False

        fn = spec.member
        if not _is_plain_gen1(fn):
            return False

        code = fn.__code__
        state_addr = _rt.code_state_addr(code)
        if not state_addr:
            return False

        own = _rt.entry_mode() == 'vectorcall' or _rt.has_vectorcall_entry(fn)
        fver = _rt.code_version(code)
        if not own and not fver:
            return False

        frames = self._frames
        graph = self._graph
        st = frames.state
        v = top.value
        state = frames.frame_state(instr)

        frames.guard_type(v, cls, spec.version, state)
        graph.record_class_assumption('special', cls, '__iter__', spec.member, extra_str=spec.receiver)
        graph.emit(GuardFunction(
            func=fn,
            version=fver,
            code=code,
            defaults=None,
            kwdefaults=None,
            own=own,
            state=state,
        ))

        gen = graph.emit(MakeGen1(args=[v], func=fn, state_addr=state_addr, state=state))
        null_v = graph.emit(Null())

        graph.pin(cls)
        graph.pin(fn)
        graph.pin(code)
        st.stack[-1] = Entry(gen, owned=True)
        st.stack.append(Entry(null_v, owned=False))
        if top.owned:
            self._effects.release(instr, [v])

        return True

    def get_iter(self, instr: DecodedInstr) -> bool:
        """GET_ITER (including `yield from`, oparg != 0) of a pure C built-in iterable or 1-arg generator `__iter__`."""

        frames = self._frames
        graph = self._graph
        scopes = self._scopes
        st = frames.state
        top = st.stack[-1]
        v = top.value
        if v.rep is not Rep.REF or top.local is not None:
            return False

        if isinstance(v, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            top = st.stack[-1] = frames.as_object(top)
            v = top.value

        prof = scopes.profile
        seen = prof.operand_types(instr.offset)

        # `FOR_ITER_LIST` / `FOR_ITER_TUPLE` hints may come from a `GET_ITER` whose operand is a custom iterable
        # returning a list/tuple or a different branch; keep the hint for `ForIter.kind` only in `hir_first`.
        if isinstance(prof, InterpreterHints) and seen and (seen[0] is list or seen[0] is tuple):
            return False
        cls = frames.taken_for(top, seen[0] if seen else None)
        if cls is None:
            return False

        if instr.oparg != 0 and cls is types.CoroutineType:
            if not (scopes.code.co_flags & _CO_COROUTINE_MASK):
                return False
            state = frames.frame_state(instr)
            if not self._exactly(v, cls, state):
                return False
            if not top.owned:
                st.stack[-1] = Entry(graph.emit(Dup(args=[v], type=cls)), owned=True)
            st.stack.append(Entry(graph.emit(Null()), owned=False))
            return True

        iter_kind: type | None = cls if type_in(cls, _PURE_ITERS) else _seq_subclass_base(cls, '__iter__')
        if iter_kind is None:
            return self._make_gen_iter(instr, top, cls)
        state = frames.frame_state(instr)
        if not self._exactly(v, cls, state):
            return False

        if type_in(cls, _SELF_ITERS):
            if not top.owned:
                st.stack[-1] = Entry(graph.emit(Dup(args=[v], type=cls)), owned=True)
            st.stack.append(Entry(graph.emit(Null()), owned=False))
            return True

        it = graph.emit(GetIter(kind=iter_kind, args=[v], type=_ITER_TYPES[iter_kind]))
        null_v = graph.emit(Null())
        st.stack[-1] = Entry(it, owned=True)
        st.stack.append(Entry(null_v, owned=False))
        if top.owned:
            self._effects.release(instr, [v])
        return True

    def _guard_pure_key(self, v: Value, cls: type, state: FrameState) -> bool:
        if cls is type(None):
            if not (isinstance(v, Const) and v.obj is None):
                self._graph.emit(GuardIs(args=[v], obj=None, state=state))
            return True

        return self._exactly(v, cls, state)

    def _is_pure_frozenset_val(self, v: Value) -> bool:
        if isinstance(v, Const) and type(v.obj) is frozenset:
            return all(type_in(type(elem), _PURE_KEYS) for elem in v.obj)
        if isinstance(v, Phi) and 2 <= len(v.incoming) <= 4:
            return all(
                isinstance(inc, Const) and
                type(inc.obj) is frozenset and
                all(type_in(type(elem), _PURE_KEYS) for elem in inc.obj)
                for inc in v.incoming
            )
        return False

    def _subscript_dict(
            self,
            instr: DecodedInstr,
            container: Entry,
            index: Entry,
            kind: type,
            seen: ta.Sequence[type | None],
            subtype_plan: SubtypeDictPlan | None = None,
    ) -> bool:
        frames = self._frames
        scopes = self._scopes
        policy = self._policy
        branches = self._branches
        graph = self._graph
        st = frames.state
        reraise_only = (
            scopes.inline is None and
            instr.handler is not None and
            policy.speculates and
            branches.is_reraise_only_handler(instr)
        )
        cold_handler = (
            instr.handler is not None and
            (seen[0] is not None or subtype_plan is not None) and
            branches.is_cold_exc_handler(instr)
        )
        seen_raw = scopes.profile.read(OperandTypes, instr.offset)
        key_impure_tuple = bool(seen_raw is not None and len(seen_raw) >= 2 and seen_raw[1].impure_tuple)
        if (
            not key_impure_tuple and
            isinstance(index.value, VirtualTuple) and
            len(index.value.args) == 2 and
            (instr.handler is None or reraise_only or cold_handler) and
            all(
                a.rep is Rep.REF and not isinstance(a, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
                for a in index.value.args
            )
        ):
            k0_v, k1_v = index.value.args
            k0_cls = frames.known_type(k0_v)
            k1_cls = frames.known_type(k1_v)
            if (k0_cls is None or is_pure_key_cls(k0_cls)) and (k1_cls is None or is_pure_key_cls(k1_cls)):
                state = frames.frame_state(instr)
                if self._guard_dict_container(container.value, kind, '__getitem__', state, subtype_plan):
                    item = graph.emit(DictLookupTuple2(
                        mode='item',
                        frozen=kind is frozendict,
                        k0_cls=k0_cls,
                        k1_cls=k1_cls,
                        args=[container.value, k0_v, k1_v],
                        state=state,
                    ))
                    del st.stack[-2:]
                    st.stack.append(Entry(item, owned=True))
                    self._effects.release(instr, [container.value] if container.owned else [])
                    return True

        if isinstance(index.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            index = st.stack[-1] = frames.as_object(index)
        use_int_key = index.value.rep is Rep.INT
        if not use_int_key and (index.value.rep is not Rep.REF or index.local is not None):
            return False
        key_cls = int if use_int_key else frames.taken_for(index, seen[1])
        if key_impure_tuple and not use_int_key:
            return False
        if key_cls is not None and not is_pure_or_tuple_key_cls(key_cls):
            return False
        if key_cls is None:
            if (
                not policy.speculates or
                (scopes.inline is not None and isinstance(scopes.profile, EmptyProfile)) or
                (seen_raw is not None and len(seen_raw) >= 2 and seen_raw[1].types == 0)
            ):
                return False

        state = frames.frame_state(instr)
        landing = None
        if scopes.inline is None and instr.handler is not None:
            landing = branches.landing(instr, state, 'KeyError')
            if landing is None and not reraise_only and not cold_handler:
                return False
        elif scopes.inline is not None and instr.handler is not None:
            if not cold_handler:
                return False
        elif scopes.inline is not None and scopes.inline.parent_frame is None and instr.handler is None:
            landing = branches.landing(instr, state, 'KeyError')

        if not self._guard_dict_container(container.value, kind, '__getitem__', state, subtype_plan):
            return False
        if not use_int_key and key_cls is not None and not self._guard_pure_key(index.value, key_cls, state):
            return False
        item = graph.emit(DictItem(
            args=[container.value, index.value],
            frozen=kind is frozendict,
            landing=landing,
            state=state,
        ))
        del st.stack[-2:]
        st.stack.append(Entry(item, owned=True))
        self._effects.release(instr, [e.value for e in (container, index) if e.owned and e.value.rep is Rep.REF])
        return True

    def _subscript_bytes_or_ba(
            self,
            instr: DecodedInstr,
            container: Entry,
            index: Entry,
            kind: type,
    ) -> bool:
        frames = self._frames
        scopes = self._scopes
        st = frames.state
        state = frames.frame_state(instr)
        landing = None
        if scopes.inline is None and instr.handler is not None:
            landing = self._branches.landing(instr, state, 'IndexError')
        elif scopes.inline is not None and scopes.inline.parent_frame is None and instr.handler is None:
            landing = self._branches.landing(instr, state, 'IndexError')
        if not self._exactly(container.value, kind, state):
            return False
        op_cls = BytesItem if kind is bytes else ByteArrayItem
        val = self._graph.emit(op_cls(
            args=[container.value, self._coercer.int_of(index, state)],
            landing=landing,
            state=state,
        ))
        del st.stack[-2:]
        st.stack.append(Entry(val))
        self._effects.release(instr, [e.value for e in (container, index) if e.owned and e.value.rep is Rep.REF])
        return True

    def _subscript_array(
            self,
            instr: DecodedInstr,
            container: Entry,
            index: Entry,
    ) -> bool:
        frames = self._frames
        st = frames.state
        elem_cls = self._arrays.array_elem_kind(instr, container.value)
        if elem_cls is None:
            return False
        state = frames.frame_state(instr)
        if not self._exactly(container.value, _ARRAY_TYPE, state):
            return False
        idx_v = self._coercer.int_of(index, state)
        if elem_cls is int:
            tc = self._scopes.profile.operand_array_tc(instr.offset, 0)
            fmt = tc if tc in ('i', 'I', 'q', 'B', 'h', 'H') else ''
            item_v: Value = self._graph.emit(ArrayIntItem(fmt=fmt, args=[container.value, idx_v], state=state))
        else:
            tc_f = self._scopes.profile.operand_array_tc(instr.offset, 0)
            fmt_f = 'f' if tc_f == 'f' else 'd'
            item_v = self._graph.emit(ArrayDoubleItem(fmt=fmt_f, args=[container.value, idx_v], state=state))
        del st.stack[-2:]
        st.stack.append(Entry(item_v))
        self._effects.release(instr, [e.value for e in (container, index) if e.owned and e.value.rep is Rep.REF])
        return True

    def _subscript_const_slice(
            self,
            instr: DecodedInstr,
            container: Entry,
            index: Entry,
            kind: type,
    ) -> bool:
        frames = self._frames
        graph = self._graph
        st = frames.state
        sl = check.isinstance(index.value, Const).obj
        s_lo, s_hi = sl.start, sl.stop
        if not (
            (s_lo is None or (type(s_lo) is int and -(1 << 30) < s_lo < (1 << 30))) and
            (s_hi is None or (type(s_hi) is int and -(1 << 30) < s_hi < (1 << 30)))
        ):
            return False

        state = frames.frame_state(instr)
        if not self._exactly(container.value, kind, state):
            return False

        start_v = graph.emit(ConstInt(value=0 if s_lo is None else s_lo))
        if kind is str:
            stop_v = (
                graph.emit(Length(kind=str, args=[container.value], state=state))
                if s_hi is None else graph.emit(ConstInt(value=s_hi))
            )
            res_s: Value = graph.emit(StrSlice(args=[container.value, start_v, stop_v]))
        else:
            stop_v = graph.emit(ConstInt(value=0 if s_hi is None else s_hi))
            none_mask = (1 if s_lo is None else 0) | (2 if s_hi is None else 0)
            if kind is bytes:
                res_s = graph.emit(BytesSlice(
                    args=[container.value, start_v, stop_v], none_mask=none_mask, state=state,
                ))
            elif kind is bytearray:
                res_s = graph.emit(ByteArraySlice(
                    args=[container.value, start_v, stop_v], none_mask=none_mask, state=state,
                ))
            elif kind is tuple:
                res_s = graph.emit(TupleSlice(
                    args=[container.value, start_v, stop_v], none_mask=none_mask, state=state,
                ))
            else:
                res_s = graph.emit(ListSlice(
                    args=[container.value, start_v, stop_v], none_mask=none_mask,
                ))

        del st.stack[-2:]
        st.stack.append(Entry(res_s, owned=True))
        self._effects.release(instr, [e.value for e in (container, index) if e.owned and e.value.rep is Rep.REF])
        return True

    def _subscript_seq_item(
            self,
            instr: DecodedInstr,
            container: Entry,
            index: Entry,
            kind: type,
            item_kind: type,
            seen: ta.Sequence[type | None],
    ) -> bool:
        frames = self._frames
        scopes = self._scopes
        graph = self._graph
        st = frames.state
        idx_cls = frames.taken_for(index, seen[1])
        idx_val: Value
        state = frames.frame_state(instr)
        if idx_cls is int:
            if not self._exactly(container.value, kind, state):
                return False
            idx_val = self._coercer.int_of(index, state)
        elif (
            idx_cls is not None and
            issubclass(idx_cls, int) and
            getattr(idx_cls, '__index__', None) is int.__index__ and
            index.value.rep is Rep.REF and
            index.local is None and
            not isinstance(index.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
        ):
            if not self._exactly(container.value, kind, state) or not self._exactly(index.value, idx_cls, state):
                return False
            idx_val = graph.emit(UnboxIntIndex(cls=idx_cls, args=[index.value], state=state))
        elif (
            (item_kind is list or item_kind is tuple) and
            idx_cls is None and
            index.value.rep is Rep.REF and
            index.local is None and
            not isinstance(index.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)) and
            (ot_raw := scopes.profile.read(OperandTypes, instr.offset)) is not None and
            len(ot_raw) >= 2 and
            ot_raw[1].types == 2 and
            not ot_raw[1].number
        ):
            if not self._exactly(container.value, kind, state):
                return False
            idx_val = graph.emit(UnboxIntIndex(cls=None, args=[index.value], state=state))
        else:
            return False

        landing = None
        if scopes.inline is None and instr.handler is not None:
            landing = self._branches.landing(instr, state, 'IndexError')
        elif scopes.inline is not None and scopes.inline.parent_frame is None and instr.handler is None:
            landing = self._branches.landing(instr, state, 'IndexError')
        item = graph.emit(Item(
            kind=item_kind,
            args=[container.value, idx_val],
            landing=landing,
            type=str if item_kind is str else None,
            state=state,
        ))
        del st.stack[-2:]
        st.stack.append(Entry(item, owned=True))
        self._effects.release(instr, [e.value for e in (container, index) if e.owned and e.value.rep is Rep.REF])
        return True

    def subscript(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        """BINARY_OP `[]` of a tuple, a list or a str by an int, or a dict by a pure built-in key."""

        frames = self._frames
        graph = self._graph
        policy = self._policy
        st = frames.state
        container, index = st.stack[-2], st.stack[-1]
        if container.value.rep is not Rep.REF or container.local is not None:
            return False

        if isinstance(container.value, VirtualTuple):
            iv = index.value
            k: int | None = None
            if isinstance(iv, ConstInt):
                k = iv.value
            elif isinstance(iv, Const) and type(iv.obj) is int:
                k = iv.obj
            if k is not None and -len(container.value.args) <= k < len(container.value.args):
                elem = container.value.args[k]
                del st.stack[-2:]
                st.stack.append(Entry(elem, owned=False))
                return True
            container = st.stack[-2] = frames.as_object(container)
        elif isinstance(container.value, VirtualEmptyDict):
            container = st.stack[-2] = frames.as_object(container)

        raw_seen = self._scopes.profile.operand_types(instr.offset)
        seen: tuple[type | None, type | None] = (
            (raw_seen[0], raw_seen[1]) if raw_seen and len(raw_seen) >= 2 else
            (raw_seen[0], None) if raw_seen else
            (None, None)
        )
        kind = frames.taken_for(container, seen[0])
        if kind is dict or kind is frozendict or (kind is not None and is_plain_dict_subclass(kind, '__getitem__')):
            return self._subscript_dict(instr, container, index, kind, seen)

        if (
            kind is None and
            (samples := self._scopes.profile.receiver_sample_types(instr.offset)) is not None and
            (dplan := plan_subtype_dict(samples, 'dict_getitem')) is not None
        ):
            return self._subscript_dict(instr, container, index, dict, seen, subtype_plan=dplan)

        if (kind is bytes or kind is bytearray) and frames.taken_for(index, seen[1]) is int:
            return self._subscript_bytes_or_ba(instr, container, index, kind)

        if kind is _ARRAY_TYPE and frames.taken_for(index, seen[1]) is int:
            return self._subscript_array(instr, container, index)

        if (
            kind is not None and
            not type_in(kind, (dict, frozendict, bytes, bytearray, _ARRAY_TYPE)) and
            not type_in(kind, ITEMS) and
            policy.can_call_out(instr)
        ):
            dunder = plan_dunder_method(kind, '__getitem__')
            idx_cls = frames.taken_for(index, seen[1])
            guard_other = (
                (idx_cls, iver)
                if idx_cls is not None and
                index.value.rep is Rep.REF and
                not isinstance(index.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)) and
                frames.known_type(index.value) is None and
                (iver := _rt.type_version(idx_cls))
                else None
            )
            if dunder is not None and self._splicer.splice(
                instr,
                dunder.func,
                2,
                2,
                lift_instr=lift_instr,
                guard_self=(container.value, kind, dunder.version),
                guard_other=guard_other,
            ):
                graph.pin(kind)
                graph.record_class_assumption('dunder', kind, '__getitem__', dunder.func)
                return True

            if (
                dunder is not None and
                not policy.observed and
                exact_plain_params(dcode := dunder.func.__code__, 2) and
                (entered := _rt.code_state_addr(dcode)) != 0
            ):
                if (
                    index.local is not None or
                    index.value.rep is not Rep.REF or
                    isinstance(index.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
                ):
                    index = st.stack[-1] = frames.as_object(index)
                state = frames.frame_state(instr)
                frames.guard_type(container.value, kind, dunder.version, state)
                graph.record_class_assumption('dunder', kind, '__getitem__', dunder.func)
                self._effects.call_out()
                c_e, i_e = st.stack[-2], st.stack[-1]
                then = self._scopes.after(instr)
                res_gi = graph.emit(CallGetter(
                    args=[c_e.value, i_e.value],
                    instr=instr,
                    func_addr=id(dunder.func),
                    state_addr=entered,
                    code_addr=id(dcode),
                    window=2,
                    state=frames.frame_state(instr, next_instr=then),
                    observed=False,
                ))
                del st.stack[-2:]
                st.stack.append(Entry(res_gi, owned=True))
                for kept in (kind, dunder.func, dcode):
                    graph.pin(kept)
                if self._scopes.inline is not None:
                    self._effects.release(instr, [e.value for e in (c_e, i_e) if e.owned and e.value.rep is Rep.REF])
                else:
                    graph.emit(CheckBreaker(instr=instr, state=frames.frame_state(then)))
                self._effects.ran_python(then)
                return True

        if (
            type_in(kind, (list, str, bytes, bytearray, tuple)) and
            not policy.observed and
            isinstance(index.value, Const) and
            type(index.value.obj) is slice and
            index.value.obj.step is None and
            self._subscript_const_slice(instr, container, index, kind)
        ):
            return True

        item_kind: type | None = kind if type_in(kind, ITEMS) else _seq_subclass_base(kind, '__getitem__')
        if kind is None or item_kind is None:
            return False
        return self._subscript_seq_item(instr, container, index, kind, item_kind, seen)

    def _contains_unboxed_int(
            self,
            instr: DecodedInstr,
            needle: Entry,
            haystack: Entry,
            nt: type | None,
            ht: type | None,
            known_h: type | None,
            state: FrameState,
    ) -> bool:
        scopes = self._scopes
        graph = self._graph
        st = self._frames.state
        negate = bool(instr.oparg & 1)

        if nt is int and (known_h is list or ((scopes.inline is None or scopes.inline.resumed is None) and ht is list)):
            if known_h is list or self._exactly(haystack.value, list, state):
                nv = self._coercer.int_of(needle, state)
                flag = graph.emit(ContainsListInt(negate=negate, args=[nv, haystack.value], state=state))
                del st.stack[-2:]
                st.stack.append(Entry(flag))
                self._effects.release(
                    instr,
                    [e.value for e in (needle, haystack) if e.owned and e.value.rep is Rep.REF],
                )
                return True

        is_s59_const = (
            isinstance(needle.value, Const) and
            type(needle.value.obj) is int and
            -(1 << 59) <= needle.value.obj < (1 << 59)
        )
        if nt is int and (needle.value.rep is Rep.INT or is_s59_const):
            set_cls: type | None = None
            if known_h is set or known_h is frozenset:
                set_cls = known_h
            elif self._is_pure_frozenset_val(haystack.value):
                set_cls = frozenset
            elif scopes.inline is None and (ht is set or ht is frozenset) and self._exactly(haystack.value, ht, state):
                set_cls = ht

            if set_cls is not None:
                nv = self._coercer.int_of(needle, state)
                flag = graph.emit(ContainsSetInt(
                    negate=negate,
                    frozen=set_cls is frozenset,
                    args=[nv, haystack.value],
                    state=state,
                ))
                del st.stack[-2:]
                st.stack.append(Entry(flag))
                self._effects.release(
                    instr,
                    [e.value for e in (needle, haystack) if e.owned and e.value.rep is Rep.REF],
                )
                return True

        if needle.value.rep is Rep.INT or (needle.local is None and is_s59_const):
            dict_cls: type | None = None
            if known_h is dict or known_h is frozendict:
                dict_cls = known_h
            elif known_h is not None and is_plain_dict_subclass(known_h, '__contains__'):
                if self._guard_dict_container(haystack.value, known_h, '__contains__', state):
                    dict_cls = dict
            elif (
                scopes.inline is None and
                (
                    ht is dict or
                    ht is frozendict or
                    (ht is not None and is_plain_dict_subclass(ht, '__contains__'))
                ) and
                self._guard_dict_container(haystack.value, ht, '__contains__', state)
            ):
                dict_cls = frozendict if ht is frozendict else dict
            elif (
                scopes.inline is None and
                known_h is None and
                ht is None and
                (samples := scopes.profile.receiver_sample_types(instr.offset)) is not None and
                (dplan := plan_subtype_dict(samples, 'dict_contains')) is not None and
                self._guard_dict_container(haystack.value, dict, '__contains__', state, dplan)
            ):
                dict_cls = dict

            if dict_cls is not None:
                nv = self._coercer.int_of(needle, state)
                flag = graph.emit(ContainsDictInt(
                    negate=negate,
                    frozen=dict_cls is frozendict,
                    args=[nv, haystack.value],
                    state=state,
                ))
                del st.stack[-2:]
                st.stack.append(Entry(flag))
                self._effects.release(
                    instr,
                    [e.value for e in (needle, haystack) if e.owned and e.value.rep is Rep.REF],
                )
                return True

        return False

    def _resolve_contains_kind(
            self,
            instr: DecodedInstr,
            needle: Entry,
            haystack: Entry,
            known_n: type | None,
            known_h: type | None,
            nt: type | None,
            ht: type | None,
            poly_pure_key: bool,
            state: FrameState,
    ) -> tuple[bool, type | None]:
        inline = self._scopes.inline

        if known_h is str and nt is str:
            return (True, str) if self._exactly(needle.value, str, state) else (False, None)
        if inline is None and ht is str and nt is str:
            ok = self._exactly(haystack.value, str, state) and self._exactly(needle.value, str, state)
            return (True, str) if ok else (False, None)

        dict_key_ok = is_pure_or_tuple_key_cls(nt) or poly_pure_key
        if dict_key_ok:
            if known_h is dict or known_h is frozendict:
                ok = nt is None or self._guard_pure_key(needle.value, nt, state)
                return (True, known_h) if ok else (False, None)
            if known_h is not None and is_plain_dict_subclass(known_h, '__contains__'):
                ok = (
                    self._guard_dict_container(haystack.value, known_h, '__contains__', state) and
                    (nt is None or self._guard_pure_key(needle.value, nt, state))
                )
                return (True, dict) if ok else (False, None)
            if (
                (inline is None or ht is not None) and
                (
                    (inline is None and (ht is dict or ht is frozendict)) or
                    (ht is not None and is_plain_dict_subclass(ht, '__contains__'))
                )
            ):
                ok = (
                    self._guard_dict_container(haystack.value, ht, '__contains__', state) and
                    (nt is None or self._guard_pure_key(needle.value, nt, state))
                )
                return (True, frozendict if ht is frozendict else dict) if ok else (False, None)
            if (
                known_h is None and
                ht is None and
                (samples := self._scopes.profile.receiver_sample_types(instr.offset)) is not None and
                (dplan := plan_subtype_dict(samples, 'dict_contains')) is not None
            ):
                ok = (
                    self._guard_dict_container(haystack.value, dict, '__contains__', state, dplan) and
                    (nt is None or self._guard_pure_key(needle.value, nt, state))
                )
                return (True, dict) if ok else (False, None)

        if self._is_pure_frozenset_val(haystack.value) and is_pure_key_cls(nt):
            ok = self._guard_pure_key(needle.value, nt, state)  # type: ignore[arg-type]
            return (True, frozenset) if ok else (False, None)

        if (ht is set or ht is frozenset) and is_pure_or_tuple_key_cls(nt):
            if inline is not None:
                return True, None
            ok = (
                self._exactly(haystack.value, ht, state) and
                self._guard_pure_key(needle.value, nt, state)  # type: ignore[arg-type]
            )
            return (True, ht) if ok else (False, None)

        if ht is tuple and is_pure_eq_cls(nt):
            if (
                isinstance(haystack.value, Const) and
                type(haystack.value.obj) is tuple and
                all(is_pure_eq_cls(type(elem)) for elem in haystack.value.obj)
            ):
                ok = self._guard_pure_key(needle.value, nt, state)  # type: ignore[arg-type]
                return (True, None) if ok else (False, None)
            if (
                inline is None and
                self._exactly(haystack.value, tuple, state) and
                self._guard_pure_key(needle.value, nt, state)  # type: ignore[arg-type]
            ):
                return True, None
            return False, None

        if (
            known_h is tuple and
            isinstance(haystack.value, BuildTuple) and
            len(haystack.value.args) <= 4 and
            nt is None
        ):
            return True, None

        if ht is list and is_pure_eq_cls(nt):
            if known_h is list:
                ok = self._guard_pure_key(needle.value, nt, state)  # type: ignore[arg-type]
                return (True, list) if ok else (False, None)
            if (
                (inline is None or inline.resumed is None) and
                self._exactly(haystack.value, list, state) and
                self._guard_pure_key(needle.value, nt, state)  # type: ignore[arg-type]
            ):
                return True, list
            return False, None

        if (
            inline is not None and
            (known_n is None or is_pure_eq_cls(known_n)) and
            (known_h is None or type_in(known_h, (str, dict, frozendict, set, frozenset, tuple, list)))
        ):
            return True, None

        return False, None

    def contains(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        """CONTAINS_OP for pure built-in cases (`str in str`, pure key in exact `dict`/`set`/`frozenset`, or poly)."""

        frames = self._frames
        scopes = self._scopes
        policy = self._policy
        graph = self._graph
        st = frames.state
        needle, haystack = st.stack[-2], st.stack[-1]
        if haystack.value.rep is not Rep.REF or haystack.local is not None:
            return False
        if isinstance(haystack.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            haystack = st.stack[-1] = frames.as_object(haystack)

        raw_seen = scopes.profile.operand_types(instr.offset)
        if raw_seen is None:
            s0, s1 = None, None
        elif len(raw_seen) >= 2:
            s0, s1 = raw_seen[0], raw_seen[1]
        else:
            # Receivers-only reprofiling on CONTAINS_OP watches operand 1 (haystack), not operand 0 (needle).
            s0, s1 = None, raw_seen[0]
        known_n = frames.known_type(needle.value)
        known_h = frames.known_type(haystack.value)
        nt, ht = frames.taken_for(needle, s0), frames.taken_for(haystack, s1)
        state = frames.frame_state(instr)

        if self._contains_unboxed_int(instr, needle, haystack, nt, ht, known_h, state):
            return True

        if (
            not policy.observed and
            ht is not None and
            not type_in(ht, (str, dict, frozendict, set, frozenset, tuple, list)) and
            policy.can_call_out(instr)
        ):
            dunder = plan_dunder_method(ht, '__contains__')
            guard_other = (
                (nt, nver)
                if nt is not None and
                needle.value.rep is Rep.REF and
                needle.local is None and
                not isinstance(needle.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)) and
                frames.known_type(needle.value) is None and
                (nver := _rt.type_version(nt))
                else None
            )
            if dunder is not None and self._splicer.splice(
                instr,
                dunder.func,
                2,
                2,
                lift_instr=lift_instr,
                guard_self=(haystack.value, ht, dunder.version),
                guard_other=guard_other,
                swap_pair=True,
                forbid_not_implemented=True,
            ):
                graph.pin(ht)
                graph.record_class_assumption('dunder', ht, '__contains__', dunder.func)
                if guard_other is not None:
                    graph.pin(nt)
                return True

            if (
                dunder is not None and
                exact_plain_params(ccode := dunder.func.__code__, 2) and
                (c_entered := _rt.code_state_addr(ccode)) != 0
            ):
                if (
                    needle.local is not None or
                    needle.value.rep is not Rep.REF or
                    isinstance(needle.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
                ):
                    needle = st.stack[-2] = frames.as_object(needle)
                c_state = frames.frame_state(instr)
                frames.guard_type(haystack.value, ht, dunder.version, c_state)
                graph.record_class_assumption('dunder', ht, '__contains__', dunder.func)
                self._effects.call_out()
                n_e, h_e = st.stack[-2], st.stack[-1]
                then_c = scopes.after(instr)
                res_ct = graph.emit(CallGetter(
                    args=[h_e.value, n_e.value],
                    instr=instr,
                    func_addr=id(dunder.func),
                    state_addr=c_entered,
                    code_addr=id(ccode),
                    window=2,
                    result_kind='bool_not' if (instr.oparg & 1) else 'bool',
                    rep=Rep.BOOL,
                    state=frames.frame_state(instr, next_instr=then_c),
                    observed=False,
                ))
                del st.stack[-2:]
                st.stack.append(Entry(res_ct))
                for kept in (ht, dunder.func, ccode):
                    graph.pin(kept)
                if scopes.inline is not None:
                    self._effects.release(instr, [e.value for e in (n_e, h_e) if e.owned and e.value.rep is Rep.REF])
                else:
                    graph.emit(CheckBreaker(instr=instr, state=frames.frame_state(then_c)))
                self._effects.ran_python(then_c)
                return True

        if needle.value.rep is not Rep.REF or needle.local is not None:
            return False
        if isinstance(needle.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            needle = st.stack[-2] = frames.as_object(needle)
        seen_c_raw = scopes.profile.read(OperandTypes, instr.offset)
        if seen_c_raw is not None and len(seen_c_raw) >= 1 and seen_c_raw[0].impure_tuple:
            return False

        poly_pure_key = (
            nt is None and
            policy.speculates and
            not (scopes.inline is not None and isinstance(scopes.profile, EmptyProfile)) and
            seen_c_raw is not None and
            len(seen_c_raw) >= 1 and
            seen_c_raw[0].types > 0 and
            not seen_c_raw[0].impure_tuple
        )
        matched, kind = self._resolve_contains_kind(
            instr, needle, haystack, known_n, known_h, nt, ht, poly_pure_key, state,
        )
        if not matched:
            return False

        flag = graph.emit(Contains(
            kind=kind,
            negate=bool(instr.oparg & 1),
            key_type=nt if type_in(kind, (dict, frozendict, set, frozenset, list)) else None,
            args=[needle.value, haystack.value],
            state=state,
        ))
        del st.stack[-2:]
        st.stack.append(Entry(flag))
        self._effects.release(instr, [e.value for e in (needle, haystack) if e.owned and e.value.rep is Rep.REF])
        return True

    def classes_asked_about(self, instr: DecodedInstr) -> bool:
        """
        BUILD_TUPLE of constants that is, at once, `isinstance`'s second argument - `isinstance(x, (str, int))`,
        whose names are globals, so the tuple is made at every call. `isinstance` reads its items and lets it go:
        nothing else ever sees it, so nothing can tell one made now, once, from one made each time - and the
        tuple is a constant, of this code's own. (What the call can then keep of its answers: ops.IsInstance.)
        """

        st = self._frames.state
        n = instr.oparg
        call = self._scopes.next_in_block(instr)
        if not n or call is None or call.opinfo.name != 'CALL' or call.oparg != 2 or len(st.stack) < n + 3:
            return False
        callee, nothing = st.stack[-(n + 3)].value, st.stack[-(n + 2)].value
        if not (isinstance(callee, Const) and callee.obj in (isinstance, issubclass) and isinstance(nothing, Null)):
            return False
        items = st.stack[len(st.stack) - n:]
        if not all(isinstance(e.value, Const) for e in items):
            return False
        asked = tuple(e.value.obj for e in items)  # type: ignore[attr-defined]
        self._graph.pin_synth_tuple(asked)
        del st.stack[len(st.stack) - n:]
        st.stack.append(Entry(self._graph.emit(Const(obj=asked, type=tuple))))
        return True

    def unpack_sequence(self, instr: DecodedInstr) -> bool:
        """
        UNPACK_SEQUENCE of an exact tuple or list of length `oparg <= 8` (works both at top level and inside spliced
        bodies with zero frame sync and zero Python calls).
        """

        frames = self._frames
        graph = self._graph
        st = frames.state
        n = instr.oparg
        if n > 8 or not st.stack:
            return False
        seq = st.stack[-1]
        v = seq.value
        if v.rep is not Rep.REF or seq.local is not None:
            return False

        if isinstance(v, VirtualTuple):
            if len(v.args) == n:
                st.stack.pop()
                st.stack.extend(Entry(a, owned=False) for a in reversed(v.args))
                return True

            return False

        if isinstance(v, VirtualEmptyDict):
            return False
        seen = self._scopes.profile.operand_types(instr.offset)
        cls = frames.taken_for(seq, seen[0] if seen else None)
        if cls is not tuple and cls is not list:
            return False
        state = frames.frame_state(instr)
        if not self._exactly(v, cls, state):
            return False

        if cls is tuple:
            graph.emit(GuardTupleLen(args=[v], size=n, state=state))
            items = [Entry(graph.emit(TupleItem(
                args=[v], index=i,
            )), owned=True) for i in range(n - 1, -1, -1)]
            st.stack.pop()
            st.stack.extend(items)
            if seq.owned:
                # Every item now holds a fresh ref from TupleItem above, and `tuple` itself has no __del__.
                graph.emit(Close(args=[v]))

            return True

        graph.emit(UnpackList(args=[v], size=n, state=state))
        items = [Entry(graph.emit(UnpackItem(index=i)), owned=True) for i in range(n)]
        st.stack.pop()
        st.stack.extend(items)
        if seq.owned:
            self._effects.release(instr, [v])
        return True

    def list_append(self, instr: DecodedInstr) -> bool:
        """Pure LIST_APPEND into a known exact list (e.g. from BuildList 0 in an inline list comprehension)."""

        frames = self._frames
        st = frames.state
        depth = instr.oparg
        if len(st.stack) < depth + 1:
            return False
        lst_entry = st.stack[-(depth + 1)]
        if lst_entry.value.rep is not Rep.REF or lst_entry.local is not None:
            return False
        v = lst_entry.value
        if frames.known_type(v) is not list:
            if not self._exactly(v, list, frames.frame_state(instr)):
                return False

        item = frames.as_object(st.stack.pop())
        self._graph.emit(ListAppend(args=[v, item.value], owned=item.owned))
        return True

    def list_extend(self, instr: DecodedInstr) -> bool:
        """Pure LIST_EXTEND of a known exact list with an exact list or tuple (leaves if other iterable)."""

        frames = self._frames
        scopes = self._scopes
        policy = self._policy
        graph = self._graph
        st = frames.state
        if policy.observed or (scopes.inline is not None and scopes.inline.resumed is None):
            return False
        depth = instr.oparg
        if len(st.stack) < depth + 1:
            return False
        lst_entry = st.stack[-(depth + 1)]
        seq_entry = st.stack[-1]
        if (
            lst_entry.value.rep is not Rep.REF or
            lst_entry.local is not None or
            seq_entry.value.rep is not Rep.REF or
            seq_entry.local is not None or
            isinstance(seq_entry.value, VirtualEmptyDict)
        ):
            return False

        v = lst_entry.value
        state = frames.frame_state(instr)
        if frames.known_type(v) is not list:
            if not self._exactly(v, list, state):
                return False

        if isinstance(seq_entry.value, VirtualTuple):
            for elem in seq_entry.value.args:
                obj = frames.as_object(Entry(elem, owned=False))
                graph.emit(ListAppend(args=[v, obj.value], owned=obj.owned))

            st.stack.pop()
            if scopes.inline is not None:
                scopes.inline.done = True
            return True

        if isinstance(seq_entry.value, CallKnown) and seq_entry.value.is_generator:
            return False
        seen_ext = scopes.profile.operand_types(instr.offset)
        seq_cls = frames.taken_for(seq_entry, seen_ext[0] if seen_ext else None)
        if seq_cls is not None and seq_cls is not list and seq_cls is not tuple:
            return False
        if seq_cls is None:
            seen_ext_raw = scopes.profile.read(OperandTypes, instr.offset)
            if (
                not policy.speculates or
                (scopes.inline is not None and isinstance(scopes.profile, EmptyProfile)) or
                (seen_ext_raw is not None and len(seen_ext_raw) >= 1 and seen_ext_raw[0].types == 0)
            ):
                return False

        graph.emit(ListExtend(args=[v, seq_entry.value], state=state))
        st.stack.pop()
        if scopes.inline is not None:
            scopes.inline.done = True
        if seq_entry.owned:
            self._effects.release(instr, [seq_entry.value])
        return True

    def _store_subscript_dict(
            self,
            instr: DecodedInstr,
            value: Entry,
            container: Entry,
            index: Entry,
            kind: type,
            seen: ta.Sequence[type | None],
    ) -> bool:
        frames = self._frames
        scopes = self._scopes
        policy = self._policy
        st = frames.state
        use_int_key = index.value.rep is Rep.INT
        if not use_int_key and scopes.inline is not None and index.local is not None:
            return False
        key_cls = int if use_int_key else frames.taken_for(index, seen[2])
        seen_raw = scopes.profile.read(OperandTypes, instr.offset)
        if not use_int_key and seen_raw is not None and len(seen_raw) >= 3 and seen_raw[2].impure_tuple:
            return False
        if key_cls is not None and not is_pure_or_tuple_key_cls(key_cls):
            return False
        if key_cls is None:
            if (
                not policy.speculates or
                (scopes.inline is not None and isinstance(scopes.profile, EmptyProfile)) or
                (seen_raw is not None and len(seen_raw) >= 3 and seen_raw[2].types == 0)
            ):
                return False

        if (
            value.local is not None or
            value.value.rep is not Rep.REF or
            isinstance(value.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
        ):
            st.stack[-3] = value = frames.as_object(value)

        if (
            not use_int_key and
            (
                index.local is not None or
                index.value.rep is not Rep.REF or
                isinstance(index.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
            )
        ):
            st.stack[-1] = index = frames.as_object(index)

        # A dict store can mutate `globals['__builtins__']`; materialize any live `VirtualFunc` below the store first.
        for at_vf in range(len(st.stack) - 3):
            if isinstance(st.stack[at_vf].value, VirtualFunc):
                st.stack[at_vf] = frames.boxed(st.stack[at_vf])

        state = frames.frame_state(instr)
        if not self._guard_dict_container(container.value, kind, '__setitem__', state):
            return False
        if not use_int_key and key_cls is not None and not self._guard_pure_key(index.value, key_cls, state):
            return False
        steal = value.owned and value.value is not container.value and value.value is not index.value
        was = self._graph.emit(StoreDictItem(
            args=[container.value, index.value, value.value], owned=steal, state=state,
        ))
        del st.stack[-3:]
        if scopes.inline is not None:
            scopes.inline.done = True
        to_release: list[Value | None] = [was]
        if value.owned and not steal:
            to_release.append(value.value)
        to_release.extend(e.value for e in (container, index) if e.owned and e.value.rep is Rep.REF)
        self._effects.release(instr, to_release)
        return True

    def _store_subscript_array(
            self,
            instr: DecodedInstr,
            value: Entry,
            container: Entry,
            index: Entry,
            seen: ta.Sequence[type | None],
    ) -> bool:
        frames = self._frames
        scopes = self._scopes
        coercer = self._coercer
        st = frames.state
        val_t = frames.taken_for(value, seen[0])
        nums = scopes.profile.operand_numbers(instr.offset)
        val_num = bool(nums and len(nums) >= 1 and nums[0])
        if not (
            val_t is float or val_t is int or
            (
                val_num and
                value.local is None and
                not isinstance(value.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
            )
        ):
            return False
        state = frames.frame_state(instr)
        if not self._exactly(container.value, _ARRAY_TYPE, state):
            return False
        idx = coercer.int_of(index, state)
        if val_t is int and not val_num:
            ival = coercer.int_of(value, state)
            tc_s = scopes.profile.operand_array_tc(instr.offset, 1)
            fmt_s = tc_s if tc_s in ('i', 'I', 'q', 'B', 'h', 'H') else ''
            self._graph.emit(StoreArrayInt(fmt=fmt_s, args=[container.value, idx, ival], state=state))
        else:
            fval = (
                coercer.float_of(value, val_t, state) if (val_t is float or val_t is int) else
                coercer.number_val(value, val_t, state)
            )
            tc_sf = scopes.profile.operand_array_tc(instr.offset, 1)
            fmt_sf = 'f' if tc_sf == 'f' else 'd'
            self._graph.emit(StoreArrayDouble(fmt=fmt_sf, args=[container.value, idx, fval], state=state))

        del st.stack[-3:]
        if scopes.inline is not None:
            scopes.inline.done = True
        self._effects.release(instr, [e.value for e in (value, container, index) if e.owned and e.value.rep is Rep.REF])
        return True

    def _store_subscript_bytearray(
            self,
            instr: DecodedInstr,
            value: Entry,
            container: Entry,
            index: Entry,
            seen: ta.Sequence[type | None],
    ) -> bool:
        frames = self._frames
        graph = self._graph
        coercer = self._coercer
        st = frames.state
        ba_val_t = frames.taken_for(value, seen[0])
        if ba_val_t is not int and ba_val_t is not bool:
            return False
        state = frames.frame_state(instr)
        if not self._exactly(container.value, bytearray, state):
            return False
        idx = coercer.int_of(index, state)
        if ba_val_t is bool:
            bv = (
                value.value
                if value.value.rep is Rep.BOOL
                else graph.emit(BoolOf(args=[value.value], state=state))
            )
            ba_ival: Value = graph.emit(BoolToInt(args=[bv]))
        else:
            ba_ival = coercer.int_of(value, state)
        graph.emit(StoreByteArrayItem(args=[container.value, idx, ba_ival], state=state))
        del st.stack[-3:]
        if self._scopes.inline is not None:
            self._scopes.inline.done = True
        self._effects.release(instr, [e.value for e in (value, container, index) if e.owned and e.value.rep is Rep.REF])
        return True

    def _store_subscript_list(
            self,
            instr: DecodedInstr,
            value: Entry,
            container: Entry,
            index: Entry,
    ) -> bool:
        frames = self._frames
        st = frames.state
        if (
            value.local is not None or
            value.value.rep is not Rep.REF or
            isinstance(value.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
        ):
            st.stack[-3] = value = frames.as_object(value)

        state = frames.frame_state(instr)
        if not self._exactly(container.value, list, state):
            return False
        idx = self._coercer.int_of(index, state)
        steal = value.owned and value.value is not container.value and value.value is not index.value
        was = self._graph.emit(StoreListInt(
            args=[container.value, idx, value.value], owned=steal, state=state,
        ))
        del st.stack[-3:]
        if self._scopes.inline is not None:
            self._scopes.inline.done = True
        to_release: list[Value | None] = [was]
        if value.owned and not steal:
            to_release.append(value.value)
        to_release.extend(e.value for e in (container, index) if e.owned and e.value.rep is Rep.REF)
        self._effects.release(instr, to_release)
        return True

    def store_subscript(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        """
        STORE_SUBSCR into an exact `list` by an `int` index or an exact `dict` by a pure key (releases old outside).
        """

        frames = self._frames
        scopes = self._scopes
        graph = self._graph
        st = frames.state
        if len(st.stack) < 3:
            return False

        value, container, index = st.stack[-3], st.stack[-2], st.stack[-1]
        if container.value.rep is not Rep.REF or container.local is not None:
            return False
        if isinstance(container.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            return False
        if scopes.inline is not None and value.local is not None:
            return False

        seen = scopes.profile.operand_types(instr.offset) or (None, None, None)
        kind = frames.taken_for(container, seen[1])
        if kind is dict or (kind is not None and is_plain_dict_subclass(kind, '__setitem__')):
            return self._store_subscript_dict(instr, value, container, index, kind, seen)

        if kind is _ARRAY_TYPE and frames.taken_for(index, seen[2]) is int:
            return self._store_subscript_array(instr, value, container, index, seen)

        if kind is bytearray and frames.taken_for(index, seen[2]) is int:
            return self._store_subscript_bytearray(instr, value, container, index, seen)

        if (
                kind is not None and
                not type_in(kind, (dict, list, bytearray, _ARRAY_TYPE)) and
                self._policy.can_call_out(instr)
        ):
            dunder = plan_dunder_method(kind, '__setitem__')
            idx_cls = frames.taken_for(index, seen[2])
            guard_other = (
                (idx_cls, iver)
                if idx_cls is not None and
                index.value.rep is Rep.REF and
                not isinstance(index.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)) and
                frames.known_type(index.value) is None and
                (iver := _rt.type_version(idx_cls))
                else None
            )
            if (
                dunder is not None and
                self._splicer.splice(
                    instr,
                    dunder.func,
                    3,
                    3,
                    lift_instr=lift_instr,
                    rotate_setitem=True,
                    discard_result=True,
                    guard_self=(container.value, kind, dunder.version),
                    guard_other=guard_other,
                )
            ):
                graph.pin(kind)
                graph.record_class_assumption('dunder', kind, '__setitem__', dunder.func)
                return True

            if (
                dunder is not None and
                not self._policy.observed and
                exact_plain_params(scode := dunder.func.__code__, 3) and
                (s_entered := _rt.code_state_addr(scode)) != 0
            ):
                if (
                    value.local is not None or
                    value.value.rep is not Rep.REF or
                    isinstance(value.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
                ):
                    value = st.stack[-3] = frames.as_object(value)
                if (
                    index.local is not None or
                    index.value.rep is not Rep.REF or
                    isinstance(index.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc))
                ):
                    index = st.stack[-1] = frames.as_object(index)
                s_state = frames.frame_state(instr)
                frames.guard_type(container.value, kind, dunder.version, s_state)
                graph.record_class_assumption('dunder', kind, '__setitem__', dunder.func)
                self._effects.call_out()
                v_e, c_e, i_e = st.stack[-3], st.stack[-2], st.stack[-1]
                then_s = scopes.after(instr)
                graph.emit(CallGetter(
                    args=[c_e.value, i_e.value, v_e.value],
                    instr=instr,
                    func_addr=id(dunder.func),
                    state_addr=s_entered,
                    code_addr=id(scode),
                    window=3,
                    result_kind='discard',
                    rep=None,
                    state=frames.frame_state(instr, next_instr=then_s),
                    observed=False,
                ))
                del st.stack[-3:]
                for kept in (kind, dunder.func, scode):
                    graph.pin(kept)
                if scopes.inline is not None:
                    self._effects.release(
                        instr,
                        [e.value for e in (v_e, c_e, i_e) if e.owned and e.value.rep is Rep.REF],
                    )
                else:
                    graph.emit(CheckBreaker(instr=instr, state=frames.frame_state(then_s)))
                self._effects.ran_python(then_s)
                return True

        if kind is not list or frames.taken_for(index, seen[2]) is not int:
            return False
        return self._store_subscript_list(instr, value, container, index)
