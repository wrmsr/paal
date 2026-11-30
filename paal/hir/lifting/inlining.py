"""
Call dispatch, polymorphic splitting, constructor/bound-call lifting, and CFG-level function splicing (docs/79).

Extracted from `lifter.py` so `Lifter` stays focused on single-function bytecode lifting and SSA construction while
all inlining, polymorphic dispatch, and callee-body CFG splicing live in one cohesive collaborator.
"""
import dataclasses as dc
import sys
import types
import typing as ta

from ... import _rt
from ...bytecode.decoding import Block as DecodedBlock
from ...bytecode.decoding import DecodedCode
from ...bytecode.decoding import DecodedInstr
from ...bytecode.decoding import UnsupportedError
from ...bytecode.decoding import decode
from ...cpy.layout import object_layout
from ...utils import check
from ...utils.dataclasses import replace
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import ForIter
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.ops import AllocInstance
from ..ir.ops import BackEdge
from ..ir.ops import BoolOf
from ..ir.ops import BoxBool
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallEx
from ..ir.ops import CheckBreaker
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import IsNone
from ..ir.ops import IsSame
from ..ir.ops import IsTrue
from ..ir.ops import IterItem
from ..ir.ops import LoadField
from ..ir.ops import Null
from ..ir.ops import Resumed
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualTuple
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Phi
from ..ir.values import Value
from ..profiling.kinds.callees import Callees
from ..profiling.profile import EmptyProfile
from ..profiling.profile import Profile
from .calls import CallRules
from .errors import HirUnsupportedError
from .plans import NO_CALL_PLANS
from .plans import CallPlans
from .tracking import IMMUTABLE_TYPES
from .tracking import NO_FINALIZER
from .tracking import NUMBERS
from .tracking import UNBOUND
from .tracking import Entry
from .tracking import Inline
from .tracking import Local
from .tracking import NotInlinedError
from .tracking import State
from .tracking import TypeFact
from .tracking import fixed_type
from .tracking import may_be_null


if ta.TYPE_CHECKING:
    from .lifter import Lifter


##


_ITER_LOOP_KINDS: ta.Mapping[type, str] = {
    type(iter([])): 'list',
    type(iter(())): 'tuple',
    type(iter(range(0))): 'range',
    types.GeneratorType: 'generator',
}

_COMPACT_LIMIT = 1 << 59
_METHOD_FUNC = object_layout().method_func_offset
_METHOD_SELF = object_layout().method_self_offset
_CMETHOD_TYPE_ADDR = object_layout().cmethod_type_addr
NO_BOUND_SELF = object()
_NO_BOUND_SELF = NO_BOUND_SELF

_CO_OPTIMIZED = 0x01
_CO_VARARGS = 0x04
_CO_VARKEYWORDS = 0x08
_CO_GENERATOR_FLAGS = 0x2A0  # CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR
_CO_NOT_PLAIN = 0x20 | 0x80 | 0x100 | 0x200  # generators, coroutines of each kind
_MAX_BOUND_PARAMS = 16

_MAX_INLINE_DEPTH = 4
_MAX_INLINE_INSTRS = 84
_MAX_INLINE_INSTRS_WRAPPER = 130
_MAX_INLINE_SOFT_INSTRS = 48
_MAX_INLINE_LIFTED_OPS = 85

_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

_SLOT_WRITERS = frozenset({
    'LOAD_FAST_AND_CLEAR',
    'DELETE_FAST',
})
_LOCAL_WRITERS = _SLOT_WRITERS | frozenset({
    'MAKE_CELL',
    'COPY_FREE_VARS',
    'DELETE_DEREF',
})
_STORES: ta.Mapping[str, ta.Callable[[int], int]] = {
    'STORE_FAST': lambda arg: arg,
    'STORE_FAST_LOAD_FAST': lambda arg: arg >> 4,
    'STORE_FAST_STORE_FAST': lambda arg: arg >> 4,
}
_SPECULATED = frozenset({
    'LOAD_ATTR',
    'LOAD_SPECIAL',
    'LOAD_SUPER_ATTR',
    'STORE_ATTR',
    'DELETE_ATTR',
    'STORE_SUBSCR',
    'LOAD_GLOBAL',
    'CALL',
    'CALL_KW',
    'BINARY_OP',
    'COMPARE_OP',
    'CONTAINS_OP',
    'BUILD_MAP',
    'LIST_EXTEND',
    'TO_BOOL',
    'UNARY_INVERT',
    'UNARY_NEGATIVE',
    'UNPACK_SEQUENCE',
})


def _called_as_type(cls: type) -> bool:
    """Whether `cls`'s metaclass calls it as `type` does (no custom `__call__` above `type`)."""

    meta_mro = ta.cast('tuple[type, ...]', type(cls).__mro__)
    return all('__call__' not in k.__dict__ for k in meta_mro if k is not type and k is not object)


def _returns_only_none(decoded: DecodedCode, code: types.CodeType) -> bool:
    """Whether every RETURN_VALUE in `decoded` is immediately preceded in its block by `LOAD_CONST None`."""

    consts = code.co_consts
    for block in decoded.blocks:
        for i, ins in enumerate(block.instrs):
            if ins.opinfo.name != 'RETURN_VALUE':
                continue
            if i == 0:
                return False
            prev = block.instrs[i - 1]
            if prev.opinfo.name != 'LOAD_CONST' or consts[prev.oparg] is not None:
                return False
    return True


class _Exit(ta.NamedTuple):
    """One way out of a spliced body: where it returns."""

    block: Block    # the block it has got to
    state: State    # the body's state there
    held: Inline    # what the body holds there
    result: Entry


@dc.dataclass()
class _BodyArrival:
    block: Block
    state: State
    ctx: Inline


@dc.dataclass()
class _BodyJoin:
    arrivals: list[_BodyArrival] = dc.field(default_factory=list)
    stack_phis: list[Phi | None] = dc.field(default_factory=list)
    local_phis: dict[int, Phi] = dc.field(default_factory=dict)
    deferred_phis: list[Phi | None] = dc.field(default_factory=list)
    entry_locals: list[Local] = dc.field(default_factory=list)
    opened: bool = False


class Inliner:
    """Call specialization, polymorphic dispatch, and CFG-level function splicing on top of a `Lifter`."""

    def __init__(self, lifter: Lifter) -> None:
        super().__init__()

        self._lf = lifter

    @staticmethod
    def plain(code: types.CodeType) -> bool:
        """A function's code is of the kind whose call can be spliced at all (no generator/coroutine, no cellvars)."""

        # (a closure's is: its free variables are read from the cells of the function the body is of - which is
        # known as an object wherever a body is spliced. One that makes cells of its own is not.)
        return not (code.co_flags & _CO_NOT_PLAIN or code.co_cellvars)

    def _splice_profiled_call(
            self,
            instr: DecodedInstr,
            callee: Value,
            recv: Value,
            nargs: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
    ) -> bool:
        """
        Speculatively splice a dynamic callable (e.g. a callback or cached bound method loaded via `LoadField`)
        when `Callees` recorded a single `PyFunctionObject` (directly or as `im_func` of a `PyMethodObject`).
        Rolls back every emitted guard cleanly if the callee is not profitable to splice.
        """

        if isinstance(callee, (Const, Null, VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or \
                callee.rep is not Rep.REF:
            return False
        cal = self._lf.profile.read(Callees, instr.offset)
        if cal is None or cal.func is None:
            return False
        fn = ta.cast(types.FunctionType, cal.func)
        if any(c is fn.__code__ for c in self._lf.code.co_consts) or not self.plain(fn.__code__):
            return False
        st = self._lf.state
        start = self._lf.cur
        ops_mark = len(start.ops)
        pins_mark = len(self._lf.graph.pins)
        blocks_mark = len(self._lf.graph.blocks)
        saved_types = dict(st.types)
        if cal.kind == 'function':
            if not isinstance(recv, Null) and may_be_null(recv, st):
                return False
            nparams = nargs if isinstance(recv, Null) else nargs + 1
            self._lf.emit_at(GuardIs(args=[callee], obj=fn, state=self._lf.frame_state(instr)))
            self._lf.pin(fn)
            if self._lf.call_splice_function(instr, fn, nparams, window, kwnames=kwnames):
                return True
        elif cal.kind == 'bound' and isinstance(recv, Null):
            m_ver = _rt.type_version(types.MethodType)
            if m_ver:
                gstate = self._lf.frame_state(instr)
                self._lf.guard_type(callee, types.MethodType, m_ver, gstate)
                im_func = self._lf.emit_at(LoadField(args=[callee], offset=_METHOD_FUNC, valid_offset=0, state=gstate))
                self._lf.emit_at(GuardIs(
                    args=[im_func], obj=fn, state=replace(gstate, drops=(*gstate.drops, im_func)),
                ))
                self._lf.pin(fn)
                self._lf.emit_at(Close(args=[im_func]))
                im_self = self._lf.emit_at(LoadField(args=[callee], offset=_METHOD_SELF, valid_offset=0, state=gstate))
                if self._lf.call_splice_function(
                        instr, fn, nargs + 1, window, kwnames=kwnames,
                        bound_self_val=im_self, extra_drop=im_self,
                ):
                    return True
        del start.ops[ops_mark:]
        del self._lf.graph.pins[pins_mark:]
        del self._lf.graph.blocks[blocks_mark:]
        st.types = saved_types
        return False

    def call(self, instr: DecodedInstr) -> bool:
        """CALL of a known function, bound method, or heap class with positional arguments: splice or bind."""

        if not self._lf.can_call_out(instr):
            return False
        st = self._lf.state
        nargs = instr.oparg
        if len(st.stack) < nargs + 2:
            return False
        recv = self._lf.settle(nargs + 1)
        callee = self._lf.settle(nargs + 2)
        if isinstance(callee, VirtualBoundMethod) and isinstance(recv, Null):
            n_in = nargs + 2
            st.stack[-n_in] = Entry(callee.args[0], owned=True)
            st.stack[-n_in + 1] = Entry(callee.args[1], owned=callee.obj_owned)
            return False  # (falls through to CallRules.call -> CALL_FOUND with [func, self, args...])
        if not isinstance(callee, Const):
            return self._splice_profiled_call(instr, callee, recv, nargs, nargs + 2)
        obj = callee.obj
        if type(obj) is types.FunctionType:
            # (callable, self or nothing, the arguments: with a self - a method read off its receiver - it is the first)
            if not isinstance(recv, Null) and may_be_null(recv, st):
                return False
            nparams = nargs if isinstance(recv, Null) else nargs + 1
            if self._lf.call_splice_function(instr, obj, nparams, nargs + 2):
                return True
            code = obj.__code__
            if nparams < code.co_argcount or code.co_kwonlyargcount > 0:
                return self._call_bound(instr, obj, nparams, nargs + 2)
            return False
        if type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType and isinstance(recv, Null):
            fn = obj.__func__
            if self._lf.call_splice_function(instr, fn, nargs + 1, nargs + 2, bound_self=obj.__self__):
                return True
            code = fn.__code__
            if nargs + 1 < code.co_argcount or code.co_kwonlyargcount > 0:
                return self._call_bound(instr, fn, nargs + 1, nargs + 2, bound_self=obj.__self__)
            return False
        if isinstance(obj, type) and isinstance(recv, Null) and not self._lf.calls.has_record(instr.offset):
            return self._call_ctor(instr, callee, obj, nargs, nargs + 2)
        return False

    def call_kw(self, instr: DecodedInstr) -> bool:
        """CALL_KW of a known function, bound method, or heap class with constant keyword names: splice or bind."""

        if not self._lf.can_call_out(instr):
            return False
        st = self._lf.state
        nargs = instr.oparg
        if len(st.stack) < nargs + 3:
            return False
        kwnames_v = self._lf.settle(1)
        if not isinstance(kwnames_v, Const) or type(kwnames_v.obj) is not tuple:
            return False
        recv = self._lf.settle(nargs + 2)
        callee = self._lf.settle(nargs + 3)
        if not isinstance(callee, Const):
            return self._splice_profiled_call(instr, callee, recv, nargs, nargs + 3, kwnames=kwnames_v.obj)
        obj = callee.obj
        if type(obj) is types.FunctionType:
            if not isinstance(recv, Null) and may_be_null(recv, st):
                return False
            nparams = nargs if isinstance(recv, Null) else nargs + 1
            return (
                self._lf.call_splice_function(instr, obj, nparams, nargs + 3, kwnames=kwnames_v.obj) or
                self._call_bound(instr, obj, nparams, nargs + 3, kwnames=kwnames_v.obj)
            )
        if type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType and isinstance(recv, Null):
            fn = obj.__func__
            return (
                self._lf.call_splice_function(
                    instr, fn, nargs + 1, nargs + 3, kwnames=kwnames_v.obj, bound_self=obj.__self__,
                ) or
                self._call_bound(instr, fn, nargs + 1, nargs + 3, kwnames=kwnames_v.obj, bound_self=obj.__self__)
            )
        if isinstance(obj, type) and isinstance(recv, Null):
            return self._call_ctor(instr, callee, obj, nargs, nargs + 3, kwnames=kwnames_v.obj)
        return False

    def call_ex(self, instr: DecodedInstr) -> bool:
        """
        CALL_FUNCTION_EX:
        - With VirtualTuple `*args` and empty `**kwargs` (Null or VirtualEmptyDict): splice, compile-time bind,
          or unpack directly into `CallEx(virtual=True)` (zero tuple/dict allocation via `paal_rt_call_vec`).
        - Otherwise: lower to `CallEx(virtual=False)` (`paal_rt_call_ex` fast direct-entry path).
        """

        if not self._lf.can_call_out(instr):
            return False
        st = self._lf.state
        if len(st.stack) < 4:
            return False
        kw_v = self._lf.settle(1)
        args_v = self._lf.settle(2)
        recv_v = self._lf.settle(3)
        func_v = self._lf.settle(4)
        if (
                isinstance(kw_v, (Null, VirtualEmptyDict)) and
                isinstance(args_v, VirtualTuple) and
                isinstance(recv_v, Null)
        ):
            explicit = tuple(args_v.args)
            if isinstance(func_v, Const):
                obj = func_v.obj
                if type(obj) is types.FunctionType:
                    if self._lf.call_splice_function(instr, obj, len(explicit), 4, explicit_args=explicit):
                        return True
                    if all(a.rep not in NUMBERS for a in explicit) and self._call_bound(
                            instr, obj, len(explicit), 4, explicit_args=explicit):
                        return True
                elif type(obj) is types.MethodType and type(obj.__func__) is types.FunctionType:
                    fn = obj.__func__
                    if self._lf.call_splice_function(
                            instr, fn, len(explicit) + 1, 4, explicit_args=explicit, bound_self=obj.__self__):
                        return True
                    if all(a.rep not in NUMBERS for a in explicit) and self._call_bound(
                            instr, fn, len(explicit) + 1, 4, explicit_args=explicit, bound_self=obj.__self__):
                        return True
                elif isinstance(obj, type):
                    if self._call_ctor(instr, func_v, obj, len(explicit), 4, explicit_args=explicit):
                        return True
            if (
                    isinstance(func_v, VirtualBoundMethod) and
                    len(explicit) <= 8 and
                    all(a.rep not in NUMBERS for a in explicit)
            ):
                self._lf.call_out(skip_top=4)
                arg_refs = [
                    self._lf.emit_at(BoxBool(args=[a])) if a.rep is Rep.BOOL else a
                    for a in explicit
                ]
                window = st.stack[len(st.stack) - 4:]
                then = self._lf.after(instr)
                result = self._lf.emit_at(CallEx(
                    args=[func_v.args[0], func_v.args[1], *arg_refs],
                    instr=instr,
                    state=self._lf.frame_state(instr, next_instr=then),
                    observed=self._lf.observed,
                    virtual=True,
                ))
                del st.stack[len(st.stack) - 4:]
                st.stack.append(Entry(result, owned=True))
                to_release: list[Value] = [func_v.args[0]]
                if func_v.obj_owned:
                    to_release.append(func_v.args[1])
                to_release.extend(
                    e.value for e in window[1:]
                    if e.owned and e.value.rep is Rep.REF and not isinstance(
                        e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                )
                self._lf.release_at(instr, to_release)
                if self._lf.inline is None:
                    self._lf.emit_at(CheckBreaker(instr=instr, state=self._lf.frame_state(then)))
                self._lf.ran_python(then)
                return True
            if (
                    len(explicit) <= 8 and
                    all(a.rep not in NUMBERS for a in explicit) and
                    not isinstance(func_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                    func_v.rep is Rep.REF and st.stack[-4].local is None
            ):
                self._lf.call_out(skip_top=4)
                arg_refs = [
                    self._lf.emit_at(BoxBool(args=[a])) if a.rep is Rep.BOOL else a
                    for a in explicit
                ]
                window = st.stack[len(st.stack) - 4:]
                then = self._lf.after(instr)
                result = self._lf.emit_at(CallEx(
                    args=[window[0].value, *arg_refs],
                    instr=instr,
                    state=self._lf.frame_state(instr, next_instr=then),
                    observed=self._lf.observed,
                    virtual=True,
                ))
                del st.stack[len(st.stack) - 4:]
                st.stack.append(Entry(result, owned=True))
                self._lf.release_at(instr, [
                    e.value for e in window
                    if e.owned and e.value.rep is Rep.REF and not isinstance(
                        e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
                ])
                if self._lf.inline is None:
                    self._lf.emit_at(CheckBreaker(instr=instr, state=self._lf.frame_state(then)))
                self._lf.ran_python(then)
                return True
        if self._lf.observed:
            return False
        if isinstance(func_v, VirtualBoundMethod):
            if (
                    not isinstance(recv_v, Null) or
                    isinstance(args_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or
                    isinstance(kw_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
            ):
                return False
            self._lf.call_out(skip_top=4)
            window = st.stack[len(st.stack) - 4:]
            then = self._lf.after(instr)
            result = self._lf.emit_at(CallEx(
                args=[func_v.args[0], func_v.args[1], window[2].value, window[3].value],
                instr=instr,
                state=self._lf.frame_state(instr, next_instr=then),
                observed=False,
                virtual=False,
                bound=True,
            ))
            del st.stack[len(st.stack) - 4:]
            st.stack.append(Entry(result, owned=True))
            to_release = [func_v.args[0]]
            if func_v.obj_owned:
                to_release.append(func_v.args[1])
            to_release.extend(e.value for e in window[2:] if e.owned and e.value.rep is Rep.REF)
            self._lf.release_at(instr, to_release)
            if self._lf.inline is None:
                self._lf.emit_at(CheckBreaker(instr=instr, state=self._lf.frame_state(then)))
            self._lf.ran_python(then)
            return True
        self._lf.call_out()
        window = st.stack[len(st.stack) - 4:]
        then = self._lf.after(instr)
        result = self._lf.emit_at(CallEx(
            args=[e.value for e in window],
            instr=instr,
            state=self._lf.frame_state(instr, next_instr=then),
            observed=False,
            virtual=False,
        ))
        del st.stack[len(st.stack) - 4:]
        st.stack.append(Entry(result, owned=True))
        self._lf.release_at(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        if self._lf.inline is None:
            self._lf.emit_at(CheckBreaker(instr=instr, state=self._lf.frame_state(then)))
        self._lf.ran_python(then)
        return True

    def _call_bound(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
            bound_self: object = _NO_BOUND_SELF,
            ctor_cls: type | None = None,
            ctor_ver: int = 0,
            ctor_meta_ver: int = 0,
            ctor_callee: Value | None = None,
    ) -> bool:
        """
        Compile-time argument binding for an un-spliced plain function (or heap-class `__init__`): guard function
        version/defaults/kwdefaults (and class version if `ctor_cls`), allocate instance if constructor, then emit
        `CallBound` to enter `CALL_BOUND` direct entry with zero runtime keyword/default binding.
        """

        if not self._lf.can_call_out(instr):
            return False
        if ctor_cls is not None and self._lf.observed:
            return False
        code = func.__code__
        if (code.co_flags & (_CO_VARARGS | _CO_VARKEYWORDS | _CO_OPTIMIZED)) != _CO_OPTIMIZED:
            return False
        if code.co_flags & _CO_GENERATOR_FLAGS:
            return False
        argcount = code.co_argcount
        posonly = code.co_posonlyargcount
        kwonly = code.co_kwonlyargcount
        total_params = argcount + kwonly
        if total_params > _MAX_BOUND_PARAMS:
            return False
        version = _rt.code_version(code)
        state_addr = _rt.code_state_addr(code)
        if not version or not state_addr:
            return False
        nkw = len(kwnames)
        if nkw > nparams or any(type(k) is not str for k in kwnames) or len(set(kwnames)) != nkw:
            return False
        npos = nparams - nkw
        if npos > argcount:
            return False

        func_defaults = func.__defaults__
        defaults = func_defaults or ()
        func_kwdefaults = func.__kwdefaults__
        kw_slots: list[int] = []
        param_names = code.co_varnames
        filled = [False] * total_params
        for i in range(npos):
            filled[i] = True
        for k_obj in kwnames:
            k_name = ta.cast(str, k_obj)
            idx = -1
            for cand in range(posonly, total_params):
                if param_names[cand] == k_name:
                    idx = cand
                    break
            if idx < 0 or filled[idx]:
                return False
            filled[idx] = True
            kw_slots.append(idx)

        first_default = argcount - len(defaults)
        pos_defaults: list[tuple[int, object]] = []
        for i in range(argcount):
            if not filled[i]:
                if i < first_default:
                    return False
                pos_defaults.append((i, defaults[i - first_default]))
        kw_defaults: list[tuple[int, str, object]] = []
        for i in range(argcount, total_params):
            if not filled[i]:
                pname = param_names[i]
                if (
                        type(func_kwdefaults) is not dict or pname not in func_kwdefaults or
                        not _rt.global_watch_available() or not _is_immortal(pname)
                ):
                    return False
                kw_defaults.append((i, pname, func_kwdefaults[pname]))

        # Emit all guards BEFORE call_out or AllocInstance so any miss leaves cleanly at `instr`.
        st = self._lf.state
        guard_state = self._lf.frame_state(instr)
        if ctor_cls is not None:
            callee_v = check.not_none(ctor_callee)
            self._lf.emit_at(GuardClassVersion(args=[callee_v], version=ctor_ver, state=guard_state))
            if ctor_meta_ver:
                self._lf.guard_type(callee_v, type(ctor_cls), ctor_meta_ver, guard_state)
            self._lf.pin(ctor_cls)
        self._lf.emit_at(GuardFunction(
            func=func, version=version, code=code, defaults=func_defaults, kwdefaults=func_kwdefaults,
            state=guard_state, own=_rt.entry_mode() == 'vectorcall',
        ))
        self._lf.pin(func)
        self._lf.pin(code)
        if func_defaults is not None:
            self._lf.pin(func_defaults)
        if func_kwdefaults is not None:
            self._lf.pin(func_kwdefaults)
        if kw_defaults:
            kw_dict = check.not_none(func_kwdefaults)
            for _, pname, kw_val in kw_defaults:
                self._lf.emit_at(GuardGlobal(
                    global_name=pname, obj=kw_val, globals=kw_dict, builtins=kw_dict,
                    own=False, state=guard_state,
                ))

        self._lf.call_out(skip_top=window if explicit_args is not None else 0)
        inst: Value | None = None
        if ctor_cls is not None:
            inst = self._lf.emit_at(AllocInstance(cls=ctor_cls, instr=instr, state=self._lf.frame_state(instr)))

        arg_vals: list[Value] = []
        has_prefix = inst is not None or bound_self is not _NO_BOUND_SELF
        if inst is not None:
            arg_vals.append(inst)
        elif bound_self is not _NO_BOUND_SELF:
            self._lf.pin(bound_self)
            arg_vals.append(self._lf.emit_at(Const(obj=bound_self, type=fixed_type(bound_self))))
        if explicit_args is not None:
            for a in explicit_args:
                arg_vals.append(self._lf.emit_at(BoxBool(args=[a])) if a.rep is Rep.BOOL else a)
        else:
            args_end = len(st.stack) - (1 if kwnames else 0)
            n_stack_args = nparams - (1 if has_prefix else 0)
            for at in range(args_end - n_stack_args, args_end):
                arg_vals.append(st.stack[at].value)

        bound_vals: list[Value | None] = [None] * total_params
        for i in range(npos):
            bound_vals[i] = arg_vals[i]
        for j, slot in enumerate(kw_slots):
            bound_vals[slot] = arg_vals[npos + j]
        for i, default in pos_defaults:
            self._lf.pin(default)
            bound_vals[i] = self._lf.emit_at(Const(obj=default, type=fixed_type(default)))
        for i, _, kw_val in kw_defaults:
            self._lf.pin(kw_val)
            bound_vals[i] = self._lf.emit_at(Const(obj=kw_val, type=fixed_type(kw_val)))

        func_const = self._lf.emit_at(Const(obj=func, type=fixed_type(func)))
        then = self._lf.after(instr)
        win_entries = st.stack[len(st.stack) - window:]
        result = self._lf.emit_at(CallBound(
            args=[func_const, *(check.not_none(v) for v in bound_vals)],
            instr=instr,
            state=self._lf.frame_state(instr, next_instr=then),
            observed=self._lf.observed,
            window_size=window,
            state_addr=state_addr,
            ctor=ctor_cls is not None,
        ))
        del st.stack[len(st.stack) - window:]
        st.stack.append(Entry(result, owned=True))
        self._lf.release_at(instr, [
            e.value for e in win_entries
            if e.owned and e.value.rep is Rep.REF and not isinstance(e.value, (VirtualTuple, VirtualEmptyDict))
        ])
        if self._lf.inline is None:
            self._lf.emit_at(CheckBreaker(instr=instr, state=self._lf.frame_state(then)))
        self._lf.ran_python(then)
        return True

    def _call_ctor(
            self,
            instr: DecodedInstr,
            callee: Value,
            cls: type,
            nargs: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
    ) -> bool:
        """
        Heap-class constructor splicing (or direct `CallBound` fallback when `__init__` is too large to splice):
        guard class (+ metaclass) version, allocate with `AllocInstance`, and either return directly (0-arg
        `object.__init__`), splice `cls.__init__`, or call `cls.__init__` through `CALL_BOUND`.
        """

        if self._lf.observed:
            return False
        list_sub = not _rt.plan_ctor_alloc(cls)
        if list_sub:
            if kwnames or nargs != 0 or not _rt.plan_list_subclass_alloc(cls):
                return False
        ver = _rt.type_version(cls)
        if not ver:
            return False
        meta_ver = 0
        if type(cls) is not type:
            if not _called_as_type(cls):
                return False
            meta_ver = _rt.type_version(type(cls))
            if not meta_ver:
                return False
        st = self._lf.state
        if list_sub:
            state = self._lf.frame_state(instr)
            self._lf.emit_at(GuardClassVersion(args=[callee], version=ver, state=state))
            if meta_ver:
                self._lf.guard_type(callee, type(cls), meta_ver, state)
            self._lf.pin(cls)
            inst = self._lf.emit_at(AllocInstance(cls=cls, version=ver, instr=instr, state=state))
            del st.stack[len(st.stack) - window:]
            st.stack.append(Entry(inst, owned=True))
            st.types[inst] = TypeFact(cls, ver)
            return True
        init: object = None
        for k in cls.__mro__:
            if '__init__' in k.__dict__:
                init = k.__dict__['__init__']
                break
        if init is object.__init__ and not kwnames and nargs == 0:
            state = self._lf.frame_state(instr)
            self._lf.emit_at(GuardClassVersion(args=[callee], version=ver, state=state))
            if meta_ver:
                self._lf.guard_type(callee, type(cls), meta_ver, state)
            self._lf.pin(cls)
            inst = self._lf.emit_at(AllocInstance(cls=cls, version=ver, instr=instr, state=state))
            del st.stack[len(st.stack) - window:]
            st.stack.append(Entry(inst, owned=True))
            st.types[inst] = TypeFact(cls, ver)
            return True
        if (self._lf.inline is not None and self._lf.inline.resumed is None) or type(init) is not types.FunctionType:
            return False
        if self.plain(init.__code__):
            start = self._lf.cur
            ops_mark = len(start.ops)
            pins_mark = len(self._lf.graph.pins)
            blocks_mark = len(self._lf.graph.blocks)
            saved_types = dict(st.types)
            state = self._lf.frame_state(instr)
            self._lf.emit_at(GuardClassVersion(args=[callee], version=ver, state=state))
            if meta_ver:
                self._lf.guard_type(callee, type(cls), meta_ver, state)
            self._lf.pin(cls)
            inst = self._lf.emit_at(AllocInstance(cls=cls, version=ver, instr=instr, state=state))
            st.types[inst] = TypeFact(cls, ver)
            if self._lf.call_splice_function(
                    instr, init, nargs + 1, window,
                    kwnames=kwnames, explicit_args=explicit_args, bound_self_val=inst, ctor_inst=inst,
            ):
                return True
            del start.ops[ops_mark:]
            del self._lf.graph.pins[pins_mark:]
            del self._lf.graph.blocks[blocks_mark:]
            st.types = saved_types
        if explicit_args is not None and any(a.rep in NUMBERS for a in explicit_args):
            return False
        return self._call_bound(
            instr, init, nargs + 1, window,
            kwnames=kwnames, explicit_args=explicit_args,
            ctor_cls=cls, ctor_ver=ver, ctor_meta_ver=meta_ver, ctor_callee=callee,
        )

    @staticmethod
    def _is_dispatchable_callable(fn: object, *, kw: bool = False) -> bool:
        tp = type(fn)
        if isinstance(fn, type) or tp is types.FunctionType or (
                tp is types.MethodType and type(ta.cast(types.MethodType, fn).__func__) is types.FunctionType
        ):
            return True
        if kw:
            return False
        return (
            tp is types.BuiltinFunctionType or
            tp is types.MethodDescriptorType or
            id(tp) == _CMETHOD_TYPE_ADDR
        )

    def call_polymorphic(self, instr: DecodedInstr, *, kw: bool = False) -> bool:
        """
        CALL / CALL_KW whose callable is a 2..4-way Phi of constant callables (e.g. from polymorphic method LOAD_ATTR):
        branch on identity across unique callables and dispatch/splice each arm with its constant callable and, where
        unambiguous, its restored receiver type fact.
        """

        if not self._lf.can_call_out(instr):
            return False
        st = self._lf.state
        nargs = instr.oparg
        n_in = nargs + (3 if kw else 2)
        if len(st.stack) < n_in:
            return False
        if kw:
            kwnames_v = self._lf.settle(1)
            if not isinstance(kwnames_v, Const) or type(kwnames_v.obj) is not tuple:
                return False
        self._lf.settle(n_in - 1)
        callee = self._lf.settle(n_in)
        if not isinstance(callee, Phi) or not 2 <= len(callee.incoming) <= 6:
            return False
        if not all(isinstance(c, Const) for c in callee.incoming):
            return False
        unique_fns: list[object] = []
        for c in callee.incoming:
            fn_obj = ta.cast(Const, c).obj
            if not any(fn_obj is u for u in unique_fns):
                unique_fns.append(fn_obj)
        if len(unique_fns) < 2 or not any(self._is_dispatchable_callable(fn, kw=kw) for fn in unique_fns):
            return False
        poly_info = st.poly_types.get(callee)

        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        last_i = len(unique_fns) - 1
        for i, fn_obj in enumerate(unique_fns):
            def make_cond(target: object = fn_obj) -> Value:
                self._lf.pin(target)
                const = self._lf.emit_at(Const(obj=target, type=fixed_type(target)))
                return self._lf.emit_at(IsSame(args=[callee, const]))

            def run_arm(target: object = fn_obj) -> bool:
                arm_st = self._lf.state
                self._lf.pin(target)
                arm_st.stack[-n_in] = Entry(self._lf.emit_at(Const(obj=target, type=fixed_type(target))))
                if poly_info is not None:
                    matches = [(owner_v, tf) for obj_m, owner_v, tf in poly_info if obj_m is target]
                    if len(matches) == 1:
                        arm_st.types[matches[0][0]] = matches[0][1]
                if kw:
                    return self.call_kw(instr) or self._lf.calls.call_kw(instr)
                return self._lf.calls.builtin(instr) or self.call(instr) or self._lf.calls.call(instr)

            arms.append((make_cond if i < last_i else None, run_arm, f'call poly {i + 1}'))

        return self.split_polymorphic(arms, join_note='call poly join')

    @staticmethod
    def _copy_inline(c: Inline) -> Inline:
        return replace(
            c,
            owned_locals=set(c.owned_locals),
            maybe_unbound=set(c.maybe_unbound),
            deferred=list(c.deferred),
        )

    def split_polymorphic(
            self,
            arms: ta.Sequence[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]],
            *,
            join_note: str = 'poly join',
    ) -> bool:
        if len(arms) < 2:
            return False
        start = self._lf.cur
        base_state = self._lf.state
        base_inline = self._lf.inline
        ops_mark = len(start.ops)
        pins_mark = len(self._lf.graph.pins)
        blocks_mark = len(self._lf.graph.blocks)
        saved_null_done = self._lf.null_done
        saved_taken = set(self._lf.taken)
        saved_spliced = set(self._lf.graph.spliced)
        saved_held_back = self._lf.graph.held_back

        def rollback() -> bool:
            self._lf.cur = start
            self._lf.state = base_state
            self._lf.inline = base_inline
            start.term = None
            del start.ops[ops_mark:]
            del self._lf.graph.pins[pins_mark:]
            del self._lf.graph.blocks[blocks_mark:]
            self._lf.null_done = saved_null_done
            self._lf.taken = saved_taken
            self._lf.graph.spliced = saved_spliced
            self._lf.graph.held_back = saved_held_back
            return False

        try:
            dispatch = start
            ends: list[tuple[Block, State, Inline | None]] = []
            last_i = len(arms) - 1
            for i, (make_cond, arm_fn, note) in enumerate(arms):
                if i < last_i:
                    if make_cond is None:
                        return rollback()
                    self._lf.cur = dispatch
                    self._lf.state = base_state
                    self._lf.inline = base_inline
                    cond = make_cond()
                    arm_blk = self._lf.graph.new_block(note)
                    arm_blk.preds = [dispatch]
                    arm_blk.loop = start.loop
                    next_blk = self._lf.graph.new_block(arms[last_i][2] if i + 1 == last_i else f'check {i + 1}')
                    next_blk.preds = [dispatch]
                    next_blk.loop = start.loop
                    dispatch.term = Branch(cond=cond, then=arm_blk, orelse=next_blk)
                    dispatch = next_blk
                else:
                    arm_blk = dispatch

                self._lf.cur = arm_blk
                self._lf.state = base_state.copy()
                self._lf.inline = self._copy_inline(base_inline) if base_inline is not None else None
                if not arm_fn() or self._lf.cur.term is not None:
                    return rollback()
                ends.append((self._lf.cur, self._lf.state, self._lf.inline))

            depth = len(ends[0][1].stack)
            if any(len(s.stack) != depth for _, s, _ in ends):
                return rollback()

            join_blk = self._lf.graph.new_block(join_note)
            join_blk.loop = start.loop
            self._lf.cur = join_blk
            if base_inline is None:
                self._lf.inline = None
                self._lf.state = self._lf.meet(join_blk, [(b, s) for b, s, _ in ends])
            else:
                self._lf.state, self._lf.inline = self._meet_inline(
                    join_blk,
                    [(b, s, check.not_none(c)) for b, s, c in ends],
                )
            return True
        except (NotInlinedError, HirUnsupportedError):
            return rollback()

    def _meet_inline(
            self,
            block: Block,
            ends: ta.Sequence[tuple[Block, State, Inline]],
    ) -> tuple[State, Inline]:
        _, first_s, first_c = ends[0]
        st = State(
            [],
            [],
            {k: v for k, v in first_s.ints.items() if all(s.ints.get(k) is v for _, s, _ in ends)},
            {k: v for k, v in first_s.floats.items() if all(s.floats.get(k) is v for _, s, _ in ends)},
            {k: v for k, v in first_s.types.items() if all(s.types.get(k) == v for _, s, _ in ends)},
            {},
            {k: v for k, v in first_s.poly_types.items() if all(s.poly_types.get(k) == v for _, s, _ in ends)},
        )
        ctx = self._copy_inline(first_c)
        ctx.owned_locals = set()
        ctx.maybe_unbound = set()
        ctx.deferred = []
        ctx.done = any(c.done for _, _, c in ends)
        ctx.ran_python = any(c.ran_python for _, _, c in ends)
        ctx.callouts = max(c.callouts for _, _, c in ends)
        ctx.loop_callouts = max(c.loop_callouts for _, _, c in ends)
        ctx.monomorphized = any(c.monomorphized for _, _, c in ends)

        max_def = max(len(c.deferred) for _, _, c in ends)
        for j in range(max_def):
            vals = [c.deferred[j] if j < len(c.deferred) else None for _, _, c in ends]
            if vals[0] is not None and all(v is vals[0] for v in vals):
                ctx.deferred.append(vals[0])
            else:
                phi = ta.cast(Phi, self._lf.graph.add(Phi(rep=Rep.REF)))
                phi.incoming = [
                    v if v is not None else self._lf.emit_at(Null(), block=blk)
                    for (blk, _, _), v in zip(ends, vals)
                ]
                block.phis.append(phi)
                ctx.deferred.append(phi)

        for index in range(len(first_s.locals)):
            lvs = [s.locals[index] for _, s, _ in ends]
            owns = [index in c.owned_locals for _, _, c in ends]
            unbs = [lv is UNBOUND or index in c.maybe_unbound for (_, _, c), lv in zip(ends, lvs)]
            if all(lv is lvs[0] for lv in lvs) and all(o == owns[0] for o in owns) and all(u == unbs[0] for u in unbs):
                st.locals.append(lvs[0])
                if owns[0]:
                    ctx.owned_locals.add(index)
                if unbs[0]:
                    ctx.maybe_unbound.add(index)
                continue
            if not any(unbs) and not any(owns) and all(isinstance(lv, Value) for lv in lvs):
                reps = {ta.cast(Value, lv).rep for lv in lvs}
                if len(reps) == 1 and next(iter(reps)) is not Rep.REF:
                    phi = ta.cast(Phi, self._lf.graph.add(Phi(rep=next(iter(reps)))))
                    phi.incoming = [ta.cast(Value, lv) for lv in lvs]
                    block.phis.append(phi)
                    st.locals.append(phi)
                    continue
            phi = ta.cast(Phi, self._lf.graph.add(Phi(rep=Rep.REF)))
            incoming: list[Value] = []
            for blk, s, c in ends:
                cur = s.locals[index]
                if cur is UNBOUND:
                    incoming.append(self._lf.emit_at(Null(), block=blk))
                elif index in c.owned_locals:
                    incoming.append(ta.cast(Value, cur))
                else:
                    incoming.append(self._lf.owned(Entry(ta.cast(Value, cur), owned=False), block=blk, state=s))
            phi.incoming = incoming
            block.phis.append(phi)
            st.locals.append(phi)
            ctx.owned_locals.add(index)
            if any(unbs):
                ctx.maybe_unbound.add(index)

        for depth in range(len(first_s.stack)):
            entries = [s.stack[depth] for _, s, _ in ends]
            head = entries[0]
            if all(e.value is head.value and e.owned == head.owned and e.local == head.local for e in entries):
                st.stack.append(replace(head))
                continue
            if isinstance(head.value, Const) and all(
                    isinstance(e.value, Const) and e.value.obj is head.value.obj and e.local is None for e in entries):
                st.stack.append(Entry(self._lf.emit_at(Const(obj=head.value.obj, type=head.value.type), block=block)))
                continue
            if isinstance(head.value, Null) and all(isinstance(e.value, Null) and e.local is None for e in entries):
                st.stack.append(Entry(self._lf.emit_at(Null(), block=block)))
                continue
            reps = {e.value.rep for e in entries}
            phi = ta.cast(Phi, self._lf.graph.add(Phi(rep=Rep.REF)))
            if len(reps) == 1 and head.value.rep is not Rep.REF and all(e.local is None for e in entries):
                phi.rep = head.value.rep
                phi.incoming = [e.value for e in entries]
                st.stack.append(Entry(phi))
            else:
                phi.incoming = [self._lf.owned(e, block=blk, state=s) for (blk, s, _), e in zip(ends, entries)]
                st.stack.append(Entry(phi, owned=True))
            kinds = {v.type for v in phi.incoming}
            if len(kinds) == 1:
                phi.type = next(iter(kinds))
            block.phis.append(phi)

        for blk, _, _ in ends:
            blk.term = Jump(target=block)
            block.preds.append(blk)
        return st, ctx

    def splice(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            forbid_not_implemented: bool = False,
    ) -> bool:
        return self._lf.call_splice_function(
            instr, func, nparams, window, swap_pair=swap_pair, rotate_setitem=rotate_setitem,
            discard_result=discard_result, guard_self=guard_self, guard_other=guard_other,
            guard_prop=guard_prop, forbid_not_implemented=forbid_not_implemented)

    def _get_callee_plans(
            self,
            code: types.CodeType,
            profile: Profile,
            decoded: DecodedCode,
    ) -> tuple[CallPlans, tuple[object, ...]]:
        if self._lf.plan_callee is None:
            return NO_CALL_PLANS, ()
        cached = self._lf.callee_plans.get(code)
        if cached is None:
            cached = self._lf.callee_plans[code] = self._lf.plan_callee(code, profile, decoded)
        return cached

    def splice_function(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
            bound_self: object = _NO_BOUND_SELF,
            bound_self_val: Value | None = None,
            ctor_inst: Value | None = None,
            extra_drop: Value | None = None,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            forbid_not_implemented: bool = False,
    ) -> bool:
        """
        The body of `func` in place of `instr`, which takes the top `window` entries of the stack - the last
        `nparams` of them (before `kwnames` for `CALL_KW`, or `explicit_args` for `CALL_FUNCTION_EX`) the function's
        arguments - and leaves the function's result. Supports positional, keyword, default, kwonly, `*args`, and
        empty `**kwargs` binding with virtual `*args`/`**kwargs` elision.
        """

        st = self._lf.state
        code = func.__code__
        depth = self._lf.inline.depth + 1 if self._lf.inline is not None else 1
        version = _rt.code_version(code)
        if depth > _MAX_INLINE_DEPTH or not version or not self.plain(code):
            return False
        argcount = code.co_argcount
        posonly = code.co_posonlyargcount
        kwonly = code.co_kwonlyargcount
        has_varargs = bool(code.co_flags & _CO_VARARGS)
        has_varkw = bool(code.co_flags & _CO_VARKEYWORDS)
        nkw = len(kwnames)
        if nkw > nparams or any(type(k) is not str for k in kwnames) or len(set(kwnames)) != nkw:
            return False
        npos = nparams - nkw
        if npos > argcount and not has_varargs:
            return False
        if has_varargs and npos - argcount > 8:
            return False

        # Pre-validate positional, keyword, default, and kwdefault binding before touching the graph.
        func_defaults = func.__defaults__
        defaults = func_defaults or ()
        func_kwdefaults = func.__kwdefaults__
        kw_slots: list[int] = []
        param_names = code.co_varnames
        filled = [False] * (argcount + kwonly)
        for i in range(min(npos, argcount)):
            filled[i] = True
        for k_obj in kwnames:
            k_name = ta.cast(str, k_obj)
            idx = -1
            for cand in range(posonly, argcount + kwonly):
                if param_names[cand] == k_name:
                    idx = cand
                    break
            if idx < 0 or filled[idx]:
                return False  # (unknown/posonly/duplicate kwarg or non-empty **kwargs: runtime handles)
            filled[idx] = True
            kw_slots.append(idx)

        first_default = argcount - len(defaults)
        pos_defaults: list[tuple[int, object]] = []
        for i in range(argcount):
            if not filled[i]:
                if i < first_default:
                    return False
                pos_defaults.append((i, defaults[i - first_default]))
        kw_defaults: list[tuple[int, str, object]] = []
        for i in range(argcount, argcount + kwonly):
            if not filled[i]:
                pname = param_names[i]
                if (
                        type(func_kwdefaults) is not dict or pname not in func_kwdefaults or
                        not _rt.global_watch_available() or not _is_immortal(pname)
                ):
                    return False
                kw_defaults.append((i, pname, func_kwdefaults[pname]))

        try:
            decoded = decode(code, refuse_instrumented=True)
        except UnsupportedError:
            return False
        if ctor_inst is not None and not _returns_only_none(decoded, code):
            return False
        max_instrs = _MAX_INLINE_INSTRS_WRAPPER if (kwonly or has_varargs or has_varkw) else _MAX_INLINE_INSTRS
        order = self._body_of(decoded, handlers=True, max_instrs=max_instrs)
        if order is None:
            return False
        raw_instrs = sum(len(b.instrs) for b in order)

        # everything below is undone if the body turns out not to be one to splice
        outer = (
            self._lf.state, self._lf.code, self._lf.profile, self._lf.inline,
            self._lf.at, self._lf.ordered, self._lf.decoded, self._lf.calls,
        )
        outer_big_ints = self._lf.big_ints
        outer_inline = self._lf.inline
        start = self._lf.cur
        mark, pins, blocks_mark = len(start.ops), len(self._lf.graph.pins), len(self._lf.graph.blocks)
        taken_mark = set(self._lf.taken)
        caller = st.copy()
        self._lf.state = caller
        exits: list[_Exit] = []
        callee_kept: tuple[object, ...] = ()
        cfg_loop_callouts = 0
        cfg_mono = False
        try:
            # the arguments, as values: a borrow of a pending local as its object
            arg_vals: list[Value] = []
            has_bound = bound_self_val is not None or bound_self is not _NO_BOUND_SELF
            if bound_self_val is not None:
                arg_vals.append(bound_self_val)
            elif bound_self is not _NO_BOUND_SELF:
                self._lf.graph.pins.append(bound_self)
                arg_vals.append(self._lf.emit_at(Const(obj=bound_self, type=fixed_type(bound_self))))
            if explicit_args is not None:
                arg_vals.extend(explicit_args)
            else:
                args_end = len(caller.stack) - (1 if kwnames else 0)
                n_stack_args = nparams - (1 if has_bound else 0)
                for at in range(args_end - n_stack_args, args_end):
                    entry = caller.stack[at]
                    if entry.local is not None:
                        caller.stack[at] = entry = self._lf.boxed(entry)
                    arg_vals.append(entry.value)
                if swap_pair and len(arg_vals) == 2:
                    arg_vals[0], arg_vals[1] = arg_vals[1], arg_vals[0]
                elif rotate_setitem and len(arg_vals) == 3:
                    arg_vals[0], arg_vals[1], arg_vals[2] = arg_vals[1], arg_vals[2], arg_vals[0]
            call_state = self._lf.frame_state(instr)
            if ctor_inst is not None:
                call_state = replace(call_state, drops=(*call_state.drops, ctor_inst))
            if extra_drop is not None:
                call_state = replace(call_state, drops=(*call_state.drops, extra_drop))
            if guard_self is not None:
                self._lf.guard_type(guard_self[0], guard_self[1], guard_self[2], call_state)
            if guard_other is not None and len(arg_vals) >= 2 and arg_vals[1].rep is Rep.REF:
                self._lf.guard_type(arg_vals[1], guard_other[0], guard_other[1], call_state)
            if guard_prop is not None:
                p_obj, p_ver, fget_off, fget_valid, p_getter = guard_prop
                held = self._lf.emit_at(Const(obj=p_obj))
                self._lf.guard_type(held, type(p_obj), p_ver, call_state)
                fget_val = self._lf.emit_at(LoadField(
                    args=[held], offset=fget_off, valid_offset=fget_valid, state=call_state))
                self._lf.emit_at(GuardIs(
                    args=[fget_val], obj=p_getter, state=replace(call_state, drops=(*call_state.drops, fget_val))))
                self._lf.emit_at(Close(args=[fget_val]))
                self._lf.graph.pins.append(p_obj)
            self._lf.emit_at(GuardFunction(
                func=func, version=version, code=code, defaults=func_defaults, kwdefaults=func_kwdefaults,
                state=call_state,
                # (a session with no hook: compiled functions are given this runtime's vectorcall)
                own=_rt.entry_mode() == 'vectorcall'))
            if func_defaults is not None:
                self._lf.graph.pins.append(func_defaults)  # (compared by address: it must not be another's)
            if func_kwdefaults is not None:
                self._lf.graph.pins.append(func_kwdefaults)

            params: list[Local] = [UNBOUND] * (argcount + kwonly)
            for i in range(min(npos, argcount)):
                params[i] = arg_vals[i]
            for j, slot in enumerate(kw_slots):
                params[slot] = arg_vals[npos + j]
            for i, default in pos_defaults:
                params[i] = self._lf.emit_at(Const(obj=default, type=fixed_type(default)))
                self._lf.graph.pins.append(default)
            if kw_defaults:
                kw_dict = check.not_none(func_kwdefaults)
                for i, pname, kw_val in kw_defaults:
                    self._lf.emit_at(GuardGlobal(
                        global_name=pname, obj=kw_val, globals=kw_dict, builtins=kw_dict,
                        own=False, state=call_state))
                    params[i] = self._lf.emit_at(Const(obj=kw_val, type=fixed_type(kw_val)))
                    self._lf.graph.pins.append(kw_val)
            if has_varargs:
                extra = arg_vals[argcount:npos]
                # Never nest a VirtualTuple/VirtualEmptyDict inside another VirtualTuple.
                clean_extra = [
                    self._lf.boxed(Entry(v, owned=False)).value
                    if isinstance(v, (VirtualTuple, VirtualEmptyDict)) else v
                    for v in extra
                ]
                params.append(self._lf.emit_at(VirtualTuple(args=clean_extra)))
            if has_varkw:
                params.append(self._lf.emit_at(VirtualEmptyDict()))

            total_params = len(params)
            if outer_inline is None:
                ctx = Inline(call_state, total_params, depth, func, window=window, ctor_inst=ctor_inst)
                # (the engine's say of this site - docs/81: its ways out are not counted any more)
                ctx.quiet = instr.offset in self._lf.spliced.quiet
                # (the block the caller goes on at when the interpreter has finished the callee: reached, as the
                # graph has it, by a branch never taken - the ways there are the body's ways out, which are no
                # edges of the graph)
                resumed = self._lf.graph.new_block('resumed')
                first = self._lf.graph.new_block('spliced')
                for made in (resumed, first):
                    made.preds = [start]
                    made.loop = start.loop
                start.term = Branch(cond=self._lf.emit_at(ConstBool(value=True)), then=first, orelse=resumed)
                self._lf.cur = first
                ctx.resumed = resumed
            else:
                parent_cal = check.not_none(call_state.callee)
                parent_frame = replace(
                    parent_cal,
                    stack=parent_cal.stack[:len(parent_cal.stack) - window],
                    next_offset=self._lf.after(instr).resume_offset,
                    push_null=instr.opinfo.name == 'LOAD_ATTR' and bool(instr.oparg & 1),
                    discard_result=discard_result,
                )
                ctx = Inline(
                    replace(call_state, callee=None),
                    total_params,
                    depth,
                    func,
                    in_loop=outer_inline.in_loop,
                    resumed=outer_inline.resumed,
                    done=parent_frame.done,
                    window=window,
                    quiet=outer_inline.quiet,
                    parent_frame=parent_frame,
                    ctor_inst=ctor_inst,
                )
            inner = State(
                [],
                params + [UNBOUND] * (len(code.co_varnames) - total_params),
                dict(caller.ints),
                dict(caller.floats),
                dict(caller.types),
            )
            profile = self._lf.profiles(code) if self._lf.profiles is not None else None
            if profile is None:
                self._lf.graph.held_back += 1  # (the callee has not run compiled yet: a later compile may splice it)
                callee_calls = NO_CALL_PLANS
            else:
                callee_calls, callee_kept = self._get_callee_plans(code, profile, decoded)
            self._lf.state, self._lf.code, self._lf.inline = inner, code, ctx
            self._lf.profile = profile if profile is not None else EmptyProfile()
            self._lf.big_ints = profile.big_int_sites() if profile is not None else frozenset()
            self._lf.calls = CallRules(self._lf, callee_calls)
            self._lf.ordered = sorted(decoded.instrs, key=lambda i: i.offset)
            self._lf.at = {i.offset: n for n, i in enumerate(self._lf.ordered)}
            self._lf.decoded = decoded
            cfg_loop_callouts, cfg_mono = self._splice_cfg(order, exits, outer_in_loop=ctx.in_loop)
            if not exits:
                raise NotInlinedError('no way through it returns')
            if forbid_not_implemented:
                if any(w.held.ran_python for w in exits) or any(
                        isinstance(b.term, Leave) and b.term.state is not None and
                        b.term.state.callee is not None and b.term.state.callee.done
                        for b in self._lf.graph.blocks[blocks_mark:]
                ):
                    raise NotInlinedError('dunder binop ran python / done leave')
                for way in exits:
                    val = way.result.value
                    if val.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL):
                        continue
                    if isinstance(val, Const) and val.obj is not NotImplemented:
                        continue
                    vtype = val.type
                    if vtype is None:
                        tf = way.state.types.get(val)
                        if tf is not None:
                            vtype = tf.cls
                    if vtype is None or vtype is type(NotImplemented):
                        raise NotInlinedError('dunder binop may return NotImplemented')
            if profile is None and self._lf.profiles is not None and any(
                    isinstance(b.term, Leave) and
                    b.term.state is not None and
                    b.term.state.callee is not None and
                    b.term.state.callee.instr.opinfo.name in _SPECULATED
                    for b in self._lf.graph.blocks[blocks_mark:]
            ):
                # Callee has not profiled yet (`held_back` was incremented so caller will re-tier once callee
                # profiles): do not splice a body containing speculative Leave traps that would storm and
                # permanently despecialize the call site before re-tiering.
                raise NotInlinedError('unprofiled callee has unlifted leave')
            lifted_ops = sum(len(b.ops) for b in self._lf.graph.blocks[blocks_mark:])
            if raw_instrs > _MAX_INLINE_SOFT_INSTRS and lifted_ops > _MAX_INLINE_LIFTED_OPS:
                raise NotInlinedError('body too large after folding')
            if outer_inline is None:
                max_uncond, max_mono, max_cond, max_loop, max_varargs = self._lf.inlining_limits()
                if self._lf.observed and any(w.held.ran_python for w in exits):
                    raise NotInlinedError('observed')
                if cfg_loop_callouts > max_loop:
                    raise NotInlinedError('loop call-outs')
                max_co = max(w.held.callouts for w in exits)
                if max_co > 0:
                    any_mono = cfg_mono or any(w.held.monomorphized for w in exits)
                    varargs_wrapper = (has_varargs or has_varkw) and lifted_ops <= max_varargs
                    if all(w.held.callouts > 0 for w in exits):
                        # Don't pay paal_hir_push_callee for a 1-callout wrapper whose call-out stayed an
                        # unspecialized generic `Call` (e.g. `PartTransform.__call__` -> `self._transform(part)`).
                        has_unspec_call = any(
                            type(op) is Call and not op.vectorcall
                            for b in self._lf.graph.blocks[blocks_mark:]
                            for op in b.ops
                        )
                        mono_ok = any_mono and not has_unspec_call
                        limit = max(
                            max_uncond,
                            max_mono if mono_ok else 0,
                            1 if varargs_wrapper else 0,
                        )
                        if max_co > limit:
                            raise NotInlinedError('unconditional call-outs')
                    elif max_co > max_cond:
                        raise NotInlinedError('too many call-outs')
        except (NotInlinedError, HirUnsupportedError):
            self._lf.cur = start
            self._lf.null_done = None
            start.term = None
            del start.ops[mark:]
            del self._lf.graph.pins[pins:]
            del self._lf.graph.blocks[blocks_mark:]
            self._lf.taken = taken_mark
            (
                self._lf.state, self._lf.code, self._lf.profile, self._lf.inline,
                self._lf.at, self._lf.ordered, self._lf.decoded, self._lf.calls,
            ) = outer
            self._lf.big_ints = outer_big_ints
            return False
        (
            _, self._lf.code, self._lf.profile, self._lf.inline,
            self._lf.at, self._lf.ordered, self._lf.decoded, self._lf.calls,
        ) = outer
        self._lf.big_ints = outer_big_ints
        self._lf.graph.pins += [func, code, *callee_kept]
        resumed_at: Block | None = ctx.resumed if outer_inline is None else None
        if resumed_at is not None and not self._resumes_at(resumed_at):
            # (nothing of the body can fail to go on: the block is not one, and the body simply follows)
            start.term = Jump(target=check.not_none(start.term).successors()[0])
            resumed_at = None
        if resumed_at is not None:
            self._lf.graph.spliced.add(instr.offset)  # (a leave counted at this instruction is a way out of the body)

        # each way out of the body, back in the caller: the call's operands gone, its result in their place
        ends: list[tuple[Block, State]] = []
        added_deferred: list[list[Value]] = []
        for way in exits:
            after = caller.copy()
            # (what the body learned of the caller's values holds after it; if Python ran, drop caller's type facts)
            after.ints.update(way.state.ints)
            after.floats.update(way.state.floats)
            if way.held.ran_python:
                after.clear_types()
                after.types.update(way.state.types)
            else:
                after.types.update(way.state.types)
                after.poly_types.update(way.state.poly_types)
            self._lf.cur, self._lf.state = way.block, after
            operands = after.stack[len(after.stack) - window:]
            del after.stack[len(after.stack) - window:]
            if discard_result:
                extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []
            elif ctor_inst is not None:
                after.stack.append(Entry(ctor_inst, owned=True))
                extra_ret = [way.result.value] if way.result.owned and way.result.value.rep is Rep.REF else []
            else:
                after.stack.append(way.result)
                extra_ret = []
            leftovers = [
                *way.held.deferred,
                *(ta.cast(Value, way.state.locals[i]) for i in sorted(way.held.owned_locals)),
                *extra_ret,
                *([extra_drop] if extra_drop is not None else []),
            ]
            owned_ops = [*(e.value for e in operands if e.owned and e.value.rep is Rep.REF), *leftovers]
            if outer_inline is not None:
                mark_def = len(outer_inline.deferred)
                self._lf.release_at(instr, owned_ops)
                added_deferred.append(outer_inline.deferred[mark_def:])
                del outer_inline.deferred[mark_def:]
            else:
                self._lf.release_at(instr, owned_ops)
            ends.append((self._lf.cur, self._lf.state))
        if resumed_at is not None:
            # ... and the way the interpreter finished the callee: its result, where the call's would be - Python
            # has run, as in any call
            after = caller.copy()
            self._lf.cur, self._lf.state = resumed_at, after
            operands = after.stack[len(after.stack) - window:]
            del after.stack[len(after.stack) - window:]
            after.clear_types()
            res_obs = self._lf.observed and not discard_result
            result = self._lf.emit_at(Resumed(depth=len(after.stack), observed=res_obs))
            if not discard_result:
                after.stack.append(Entry(result, owned=True))
            res_drops = [result] if discard_result else []
            self._lf.release_at(instr, [*res_drops, *(e.value for e in operands if e.owned and e.value.rep is Rep.REF)])
            then = self._lf.after(instr)
            if instr.opinfo.name in ('CALL', 'CALL_KW', 'CALL_FUNCTION_EX', 'BINARY_OP'):
                self._lf.emit_at(CheckBreaker(instr=instr, state=self._lf.frame_state(then)))
            self._lf.ran_python_at(then)
            # Where every other way out of the body leaves a machine number, this one's object is taken for one too
            # - a guard, with the interpreter going on past the call where it is not - so that the ways meet as
            # numbers: the body's own result is not made an object for the sake of the way seldom taken.
            if not discard_result:
                reps = {Rep.REF} if ctor_inst is not None else {way.result.value.rep for way in exits}
                rep = next(iter(reps)) if len(reps) == 1 else Rep.REF
                if rep is not Rep.REF:
                    st = self._lf.state
                    top = st.stack[-1]
                    state = self._lf.frame_state(then)
                    number: Value
                    if rep is Rep.INT:
                        number = self._lf.int_of(top, state)
                    elif rep is Rep.FLOAT:
                        number = self._lf.float_of(top, float, state)
                    else:
                        number = self._lf.emit_at(BoolOf(args=[top.value], state=state))
                    st.stack[-1] = Entry(number)
                    self._lf.release_number(top)
            ends.append((self._lf.cur, self._lf.state))
        if len(ends) == 1:
            self._lf.cur, self._lf.state = ends[0]
            if outer_inline is not None:
                outer_inline.deferred.extend(added_deferred[0])
                outer_inline.done = outer_inline.done or exits[0].held.done
                outer_inline.ran_python = outer_inline.ran_python or exits[0].held.ran_python
                outer_inline.callouts += exits[0].held.callouts
                outer_inline.loop_callouts += max(
                    cfg_loop_callouts, exits[0].held.callouts if outer_inline.in_loop else 0)
                outer_inline.monomorphized = outer_inline.monomorphized or cfg_mono or exits[0].held.monomorphized
        else:
            self._lf.cur = self._lf.graph.new_block('after call')
            self._lf.cur.loop = start.loop
            if outer_inline is not None:
                max_def = max((len(a) for a in added_deferred), default=0)
                for j in range(max_def):
                    incoming = [
                        added[j] if j < len(added) else self._lf.emit_at(Null(), block=end_blk)
                        for (end_blk, _), added in zip(ends, added_deferred)
                    ]
                    if all(v is incoming[0] for v in incoming):
                        outer_inline.deferred.append(incoming[0])
                    else:
                        phi = ta.cast(Phi, self._lf.graph.add(Phi(rep=Rep.REF)))
                        phi.incoming.extend(incoming)
                        self._lf.cur.phis.append(phi)
                        outer_inline.deferred.append(phi)
                outer_inline.done = outer_inline.done or any(w.held.done for w in exits)
                outer_inline.ran_python = outer_inline.ran_python or any(w.held.ran_python for w in exits)
                max_exit_co = max(w.held.callouts for w in exits)
                outer_inline.callouts += max_exit_co
                outer_inline.loop_callouts += max(
                    cfg_loop_callouts, max_exit_co if outer_inline.in_loop else 0)
                outer_inline.monomorphized = (
                    outer_inline.monomorphized or cfg_mono or any(w.held.monomorphized for w in exits))
            self._lf.state = self._lf.meet(self._lf.cur, ends)
        return True

    def _resumes_at(self, block: Block) -> bool:
        """Whether any frame state made so far says the interpreter may finish a callee and go on at `block`."""

        def there(state: FrameState | None) -> bool:
            return state is not None and state.callee is not None and state.callee.resumed is block

        for b in self._lf.graph.blocks[block.number:]:
            if any(there(op.state) for op in b.ops) or (isinstance(b.term, (Leave, ForIter)) and there(b.term.state)):
                return True
        return False

    def _body_instr(self, instr: DecodedInstr) -> bool:
        """
        Lift one instruction of a body being spliced in. False: this way through the body ends here - `instr` is
        one this code has no form for in a body, and the interpreter goes on: from `instr`, in the callee, where
        the body can say where it has got to (docs/79); else from the body's call, which it makes itself.
        """

        ctx = self._lf.inline
        if ctx is None:
            self._lf.lift_instr(instr)
            return True
        cur, mark = self._lf.cur, len(self._lf.cur.ops)
        before = self._lf.state.copy()
        held = (
            set(ctx.owned_locals),
            set(ctx.maybe_unbound),
            list(ctx.deferred),
            ctx.done,
            ctx.ran_python,
            ctx.callouts,
            ctx.loop_callouts,
            ctx.monomorphized,
        )
        try:
            self._lf.lift_instr(instr)
        except NotInlinedError:
            if self._lf.cur is not cur or self._lf.inline is not ctx:
                raise  # (not undone from here)
            del cur.ops[mark:]
            self._lf.state = before
            (
                ctx.owned_locals,
                ctx.maybe_unbound,
                ctx.deferred,
                ctx.done,
                ctx.ran_python,
                ctx.callouts,
                ctx.loop_callouts,
                ctx.monomorphized,
            ) = held
            cur.term = Leave(state=self._lf.frame_state(instr))
            return False
        return True

    def _body_of(
            self,
            decoded: DecodedCode,
            *,
            handlers: bool = False,
            max_instrs: int = _MAX_INLINE_INSTRS,
    ) -> list[DecodedBlock] | None:
        """
        The reachable blocks of a body that may be spliced, in reverse postorder: supports diamonds without
        duplicating shared tails and supports `while` and `for` loops. Rejects generators/coroutines and bodies
        whose non-raise instruction count exceeds `max_instrs`.
        """

        by_label = {b.label: b for b in decoded.blocks}
        entry = by_label[decoded.entry_label]
        seen = {entry.label}
        post: list[DecodedBlock] = []
        stack: list[tuple[DecodedBlock, int]] = [(entry, 0)]
        while stack:
            block, i = stack.pop()
            if i < len(block.successors):
                stack.append((block, i + 1))
                nxt = by_label[block.successors[i]]
                if nxt.label not in seen:
                    seen.add(nxt.label)
                    stack.append((nxt, 0))
            else:
                post.append(block)
        post.reverse()
        live_count = 0
        total_count = 0
        for block in post:
            n = len(block.instrs)
            total_count += n
            if total_count > max_instrs * 3:
                return None
            if not self._only_raises(by_label, block):
                live_count += n
                if live_count > max_instrs:
                    return None
            control = block.instrs[-1].opinfo.control
            if control not in ('next', 'jump', 'branch', 'return', 'for_iter', 'raise', 'reraise'):
                return None
            if not handlers and any(i.handler is not None for i in block.instrs):
                return None
        return post

    def _only_raises(
            self,
            body: ta.Mapping[str, DecodedBlock],
            block: DecodedBlock,
            seen: frozenset[str] = frozenset(),
    ) -> bool:
        if block.label in seen:
            return False
        control = block.instrs[-1].opinfo.control
        if control in ('raise', 'reraise'):
            return True
        if control not in ('next', 'jump', 'branch') or not block.successors:
            return False
        next_seen = seen | {block.label}
        return all(self._only_raises(body, body[s], next_seen) for s in block.successors)

    def _body_number_of(self, index: int, rep: Rep, arrival: _BodyArrival, first: DecodedInstr) -> Value:
        st, blk, ctx = arrival.state, arrival.block, arrival.ctx
        cur = st.locals[index]
        if isinstance(cur, Value) and cur.rep is rep:
            return cur
        if not isinstance(cur, Value):
            raise NotInlinedError('unbound numeric local in body')
        if cur.rep is not Rep.REF:
            raise NotInlinedError('mismatched numeric local rep in body')
        twins = st.ints if rep is Rep.INT else st.floats
        twin = twins.get(cur)
        if twin is None:
            if rep is Rep.INT and isinstance(cur, Const) and type(cur.obj) is int and \
                    -_COMPACT_LIMIT < cur.obj < _COMPACT_LIMIT:
                twin = self._lf.emit_at(ConstInt(value=cur.obj), block=blk)
            elif rep is Rep.FLOAT and isinstance(cur, Const) and type(cur.obj) is float:
                twin = self._lf.emit_at(ConstFloat(obj=cur.obj), block=blk)
            else:
                unbox = UnboxInt if rep is Rep.INT else UnboxFloat
                twin = self._lf.emit_at(unbox(args=[cur], state=self._lf.frame_state_at(first, st)), block=blk)
            twins[cur] = twin
        if index in ctx.owned_locals:
            if any(e.value is cur and not e.owned for e in st.stack):
                raise NotInlinedError('borrowed numeric local on stack')
            self._lf.emit_at(Close(args=[cur]), block=blk)
            ctx.owned_locals.discard(index)
        return twin

    def _scan_body_loops(
            self,
            order: list[DecodedBlock],
            by_label: ta.Mapping[str, DecodedBlock],
    ) -> tuple[dict[str, set[str]], set[str], dict[str, dict[int, Rep | None]]]:
        pos = {b.label: i for i, b in enumerate(order)}
        preds: dict[str, list[str]] = {}
        for b in order:
            for s in b.successors:
                preds.setdefault(s, []).append(b.label)
        members: dict[str, set[str]] = {}
        for b in order:
            for s in b.successors:
                if pos[s] > pos[b.label]:
                    continue
                loop_body = members.setdefault(s, {s})
                work = [b.label]
                while work:
                    lbl = work.pop()
                    if lbl in loop_body:
                        continue
                    loop_body.add(lbl)
                    work.extend(preds.get(lbl, ()))
        in_loop = {lbl for m in members.values() for lbl in m}
        stores: dict[str, dict[int, Rep | None]] = {}
        for header, loop_body in members.items():
            found: dict[int, Rep | None] = {}

            def note(index: int, rep: Rep | None) -> None:
                found[index] = rep if found.get(index, rep) is rep else None  # noqa: B023

            for lbl in loop_body:
                for instr in by_label[lbl].instrs:
                    name = instr.opinfo.name
                    if name in _STORES:
                        note(_STORES[name](instr.oparg), self._lf.number_fed(instr))
                        if name == 'STORE_FAST_STORE_FAST':
                            note(instr.oparg & 15, None)
                    elif name in _SLOT_WRITERS:
                        note(instr.oparg, None)
                    elif name in _LOCAL_WRITERS:
                        for index in range(len(self._lf.code.co_varnames)):
                            note(index, None)
            stores[header] = found
        return members, in_loop, stores

    def _splice_cfg(
            self,
            order: list[DecodedBlock],
            exits: list[_Exit],
            *,
            outer_in_loop: bool,
    ) -> tuple[int, bool]:
        """
        Lift a spliced body's CFG in reverse postorder into the caller's graph. Shared tails meet at SSA joins
        instead of duplicating paths, and `while`/`for` loops keep their loop headers with local/stack phis,
        in-place `Release`, `BackEdge`, and `ForIter`.
        """

        by_label = {b.label: b for b in order}
        loop_members, in_loop_blocks, loop_stores = self._scan_body_loops(order, by_label)
        entry_label = order[0].label
        start = self._lf.cur
        preds: dict[str, int] = {}
        for b in order:
            for s in b.successors:
                preds[s] = preds.get(s, 0) + 1
        entry_looped = entry_label in loop_members or preds.get(entry_label, 0) > 0
        if entry_looped:
            preds[entry_label] = preds.get(entry_label, 0) + 1

        body_blocks: dict[str, Block] = {}
        for b in order:
            if b.label == entry_label and not entry_looped:
                hb = start
                hb.loop = start.loop or (b.label in in_loop_blocks)
            else:
                hb = self._lf.graph.new_block(f'spliced {b.label}')
                hb.loop = start.loop or (b.label in in_loop_blocks)
            body_blocks[b.label] = hb

        entry_states: dict[str, tuple[State, Inline]] = {}
        joins: dict[str, _BodyJoin] = {}
        max_loop_co = 0
        any_mono = False

        def copy_ctx(c: Inline) -> Inline:
            return replace(
                c,
                owned_locals=set(c.owned_locals),
                maybe_unbound=set(c.maybe_unbound),
                deferred=list(c.deferred),
            )

        def body_feed(label: str, join: _BodyJoin, arrival: _BodyArrival) -> None:
            nonlocal max_loop_co, any_mono
            if arrival.ctx.loop_callouts > max_loop_co:
                max_loop_co = arrival.ctx.loop_callouts
            if arrival.ctx.monomorphized:
                any_mono = True
            saved = (self._lf.cur, self._lf.state, self._lf.inline)
            self._lf.cur, self._lf.state, self._lf.inline = arrival.block, arrival.state, arrival.ctx
            try:
                target = body_blocks[label]
                first_instr = by_label[label].instrs[0]
                target.preds.append(arrival.block)
                for at, phi in enumerate(join.stack_phis):
                    if phi is not None:
                        if phi.rep is Rep.REF:
                            owned_v = self._lf.owned(arrival.state.stack[at], block=arrival.block, state=arrival.state)
                            arrival.state.stack[at] = Entry(owned_v, owned=True)
                        phi.incoming.append(arrival.state.stack[at].value)
                for j, dphi in enumerate(join.deferred_phis):
                    if dphi is not None:
                        val = (
                            arrival.ctx.deferred[j]
                            if j < len(arrival.ctx.deferred)
                            else self._lf.emit_at(Null(), block=arrival.block)
                        )
                        dphi.incoming.append(val)
                for index, local_phi in join.local_phis.items():
                    cur = arrival.state.locals[index]
                    if local_phi.rep is not Rep.REF:
                        rep = check.not_none(local_phi.rep)
                        local_phi.incoming.append(self._body_number_of(index, rep, arrival, first_instr))
                    elif cur is UNBOUND:
                        local_phi.incoming.append(self._lf.emit_at(Null(), block=arrival.block))
                    elif index in arrival.ctx.owned_locals:
                        local_phi.incoming.append(ta.cast(Value, cur))
                    else:
                        owned_l = self._lf.owned(
                            Entry(ta.cast(Value, cur), owned=False), block=arrival.block, state=arrival.state)
                        local_phi.incoming.append(owned_l)
                for index, want in enumerate(join.entry_locals):
                    if index not in join.local_phis:
                        cur = arrival.state.locals[index]
                        if cur is not want:
                            raise NotInlinedError(f'body join invariant local {index}')
            finally:
                self._lf.cur, self._lf.state, self._lf.inline = saved

        def body_edge(source: Block, label: str, state: State, ctx: Inline, *, two_way: bool) -> Block:
            target = body_blocks[label]
            needs_join = preds.get(label, 0) > 1 or label in loop_members
            if not needs_join:
                if label in entry_states:
                    raise NotInlinedError('irreducible body cfg')
                entry_states[label] = (state.copy(), copy_ctx(ctx))
                target.preds = [source]
                return target
            join = joins.setdefault(label, _BodyJoin())
            if two_way:
                edge = self._lf.graph.new_block('edge')
                edge.preds = [source]
                edge.loop = source.loop
                edge.term = Jump(target=target)
            else:
                edge = source
            arrival = _BodyArrival(edge, state.copy(), copy_ctx(ctx))
            join.arrivals.append(arrival)
            if join.opened:
                body_feed(label, join, arrival)
            return edge if two_way else target

        def body_open(block: DecodedBlock) -> tuple[State, Inline]:
            join = joins[block.label]
            target = body_blocks[block.label]
            looping = block.label in loop_members
            stores = loop_stores.get(block.label, {}) if looping else {}
            if not looping and len(join.arrivals) == 1:
                a = join.arrivals[0]
                target.preds = [a.block]
                join.opened = True
                return a.state.copy(), copy_ctx(a.ctx)

            first_a = join.arrivals[0]
            st = State(
                [],
                [],
                {k: v for k, v in first_a.state.ints.items() if all(a.state.ints.get(k) is v for a in join.arrivals)},
                {
                    k: v for k, v in first_a.state.floats.items()
                    if all(a.state.floats.get(k) is v for a in join.arrivals)
                },
                {
                    k: v for k, v in first_a.state.types.items()
                    if (v.cls in IMMUTABLE_TYPES if looping else True) and
                    all(a.state.types.get(k) == v for a in join.arrivals)
                },
            )
            ctx = copy_ctx(first_a.ctx)
            ctx.owned_locals = set()
            ctx.maybe_unbound = set()
            ctx.deferred = []
            ctx.done = looping or any(a.ctx.done for a in join.arrivals)
            ctx.ran_python = looping or any(a.ctx.ran_python for a in join.arrivals)
            ctx.callouts = max(a.ctx.callouts for a in join.arrivals)
            ctx.loop_callouts = max(a.ctx.loop_callouts for a in join.arrivals)
            ctx.monomorphized = any(a.ctx.monomorphized for a in join.arrivals)

            def phi_of(rep: Rep) -> Phi:
                phi = ta.cast(Phi, self._lf.graph.add(Phi(rep=rep)))
                target.phis.append(phi)
                return phi

            for depth in range(len(first_a.state.stack)):
                entries = [a.state.stack[depth] for a in join.arrivals]
                head = entries[0]
                if not looping and all(
                        e.value is head.value and e.owned == head.owned and e.local == head.local for e in entries):
                    join.stack_phis.append(None)
                    st.stack.append(replace(head))
                    continue
                reps = {e.value.rep for e in entries}
                plain = (
                    not looping and len(reps) == 1 and head.value.rep is not Rep.REF and
                    all(e.local is None for e in entries)
                )
                phi = phi_of(check.not_none(head.value.rep) if plain else Rep.REF)
                join.stack_phis.append(phi)
                st.stack.append(Entry(phi, owned=phi.rep is Rep.REF))

            max_def = max((len(a.ctx.deferred) for a in join.arrivals), default=0)
            for j in range(max_def):
                vals_d = [a.ctx.deferred[j] if j < len(a.ctx.deferred) else None for a in join.arrivals]
                if vals_d[0] is not None and all(v is vals_d[0] for v in vals_d):
                    join.deferred_phis.append(None)
                    ctx.deferred.append(vals_d[0])
                else:
                    dphi = phi_of(Rep.REF)
                    join.deferred_phis.append(dphi)
                    ctx.deferred.append(dphi)

            for index in range(len(first_a.state.locals)):
                vals = [a.state.locals[index] for a in join.arrivals]
                owned_flags = [index in a.ctx.owned_locals for a in join.arrivals]
                unbound_flags = [
                    a.state.locals[index] is UNBOUND or index in a.ctx.maybe_unbound for a in join.arrivals]
                stored = index in stores
                if (
                        not stored and
                        all(v is vals[0] for v in vals) and
                        all(o == owned_flags[0] for o in owned_flags) and
                        all(u == unbound_flags[0] for u in unbound_flags)
                ):
                    st.locals.append(vals[0])
                    if owned_flags[0]:
                        ctx.owned_locals.add(index)
                    if unbound_flags[0]:
                        ctx.maybe_unbound.add(index)
                    continue
                all_bound = not any(unbound_flags)
                reps = {v.rep for v in vals if isinstance(v, Value)}
                predicted = stores.get(index) if looping else None
                if predicted is not None and any(
                        a.state.number(a.state.locals[index]) not in (None, predicted) for a in join.arrivals):
                    predicted = None
                if predicted is not None and any(
                        isinstance(a.state.locals[index], Value) and
                        index in a.ctx.owned_locals and
                        any(e.value is a.state.locals[index] and not e.owned for e in a.state.stack)
                        for a in join.arrivals
                ):
                    predicted = None
                if not looping and all_bound and len(reps) == 1 and next(iter(reps)) is not Rep.REF and \
                        not any(owned_flags):
                    phi = join.local_phis[index] = phi_of(check.not_none(next(iter(reps))))
                    st.locals.append(phi)
                elif predicted is not None and all_bound:
                    phi = join.local_phis[index] = phi_of(predicted)
                    st.locals.append(phi)
                else:
                    phi = join.local_phis[index] = phi_of(Rep.REF)
                    st.locals.append(phi)
                    ctx.owned_locals.add(index)
                    if any(unbound_flags):
                        ctx.maybe_unbound.add(index)

            join.entry_locals = list(st.locals)
            join.opened = True
            for arrival in join.arrivals:
                body_feed(block.label, join, arrival)
            if not looping:
                for phi in target.phis:
                    types_ = {v.type for v in phi.incoming}
                    if len(types_) == 1:
                        phi.type = next(iter(types_))
            return st, ctx

        init_ctx = check.not_none(self._lf.inline)
        if entry_looped:
            start.term = Jump(target=body_edge(start, entry_label, self._lf.state, init_ctx, two_way=False))
        else:
            entry_states[entry_label] = (self._lf.state, init_ctx)

        for block in order:
            if block.label in joins:
                st, ctx = body_open(block)
            elif block.label in entry_states:
                st, ctx = entry_states.pop(block.label)
            else:
                continue  # (unreachable: every predecessor left via Leave or _only_raises)
            self._lf.cur = body_blocks[block.label]
            self._lf.state = st
            self._lf.inline = ctx
            ctx.in_loop = outer_in_loop or (block.label in in_loop_blocks)
            if len(st.stack) != block.entry_depth:
                raise NotInlinedError('body stack depth mismatch')

            if self._only_raises(by_label, block):
                self._lf.cur.term = Leave(state=self._lf.frame_state(block.instrs[0]))
                continue

            left_early = False
            for instr in block.instrs[:-1]:
                if not self._body_instr(instr):
                    left_early = True
                    break
            if left_early:
                continue

            st = self._lf.state
            ctx = check.not_none(self._lf.inline)
            if ctx.loop_callouts > max_loop_co:
                max_loop_co = ctx.loop_callouts
            if ctx.monomorphized:
                any_mono = True
            last = block.instrs[-1]
            control = last.opinfo.control
            resumable = ctx.resumed is not None

            if control == 'return':
                if len(st.stack) != 1:
                    raise NotInlinedError('stack')
                entry = st.stack.pop()
                if isinstance(entry.value, (VirtualTuple, VirtualEmptyDict)):
                    result = self._lf.boxed(entry)
                elif entry.value.rep is not Rep.REF or entry.local is not None:
                    result = Entry(entry.value)
                elif entry.owned:
                    result = entry
                else:
                    result = Entry(self._lf.owned(entry), owned=True)
                exits.append(_Exit(self._lf.cur, st, ctx, result))
            elif control == 'next':
                if not self._body_instr(last):
                    continue
                ctx = check.not_none(self._lf.inline)
                if ctx.loop_callouts > max_loop_co:
                    max_loop_co = ctx.loop_callouts
                if ctx.monomorphized:
                    any_mono = True
                self._lf.cur.term = Jump(
                    target=body_edge(self._lf.cur, block.successors[0], self._lf.state, ctx, two_way=False))
            elif control == 'jump':
                if last.opinfo.name == 'JUMP_BACKWARD':
                    self._lf.emit_at(BackEdge(instr=last, state=self._lf.frame_state(last, next_instr=last)))
                    ctx.done = True
                    ctx.ran_python = True
                self._lf.cur.term = Jump(target=body_edge(self._lf.cur, block.successors[0], st, ctx, two_way=False))
            elif control == 'for_iter':
                if not resumable:
                    raise NotInlinedError('FOR_ITER')
                st.clear_types()
                ctx.done = True
                ctx.ran_python = True
                source = self._lf.cur
                state = self._lf.frame_state(last)
                kind = self._lf.loop_kind(last)
                if kind is None:
                    it_v = st.stack[-1].value
                    if it_v.type is not None and it_v.type in _ITER_LOOP_KINDS:
                        kind = _ITER_LOOP_KINDS[it_v.type]
                    elif isinstance(it_v, Phi) and it_v.incoming and (in_t := it_v.incoming[0].type) is not None:
                        kind = _ITER_LOOP_KINDS.get(in_t)
                exhausted_label, body_label = block.successors
                body_state = st.copy()
                body_edge_blk = self._lf.graph.new_block('for body')
                body_edge_blk.preds = [source]
                body_edge_blk.loop = source.loop
                body_state.stack.append(Entry(self._lf.emit_at(IterItem(), block=body_edge_blk), owned=True))
                body_edge_blk.term = Jump(
                    target=body_edge(body_edge_blk, body_label, body_state, ctx, two_way=False))
                exh_edge_blk = self._lf.graph.new_block('for exhausted')
                exh_edge_blk.preds = [source]
                exh_edge_blk.loop = start.loop or (exhausted_label in in_loop_blocks)
                exh_edge_blk.term = Jump(
                    target=body_edge(exh_edge_blk, exhausted_label, st.copy(), ctx, two_way=False))
                source.term = ForIter(
                    instr=last,
                    state=state,
                    exhausted=exh_edge_blk,
                    body=body_edge_blk,
                    exhausted_at=by_label[exhausted_label].instrs[0],
                    body_at=by_label[body_label].instrs[0],
                    kind=kind,
                )
            elif control == 'branch':
                taken, fall = block.successors
                name = last.opinfo.name
                top = st.stack[-1]
                cond: Value
                ways = (taken, fall)
                given_up: Value | None = None
                if name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') and top.value.rep in (Rep.BOOL, Rep.REF):
                    st.stack.pop()
                    if top.value.rep is Rep.BOOL:
                        cond = top.value
                    elif isinstance(top.value, Const) and type(top.value.obj) is bool:
                        cond = self._lf.emit_at(ConstBool(value=top.value.obj))
                    else:
                        cond = self._lf.emit_at(IsTrue(args=[top.value]))
                    if name == 'POP_JUMP_IF_FALSE':
                        ways = (fall, taken)
                elif name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE') and top.value.rep is Rep.REF and \
                        top.local is None:
                    st.stack.pop()
                    if isinstance(top.value, Const):
                        cond = self._lf.emit_at(ConstBool(value=top.value.obj is None))
                    elif isinstance(top.value, (VirtualTuple, VirtualEmptyDict)):
                        cond = self._lf.emit_at(ConstBool(value=False))
                    else:
                        cond = self._lf.emit_at(IsNone(args=[top.value]))
                    if top.owned:
                        if self._lf.type_of(top) in NO_FINALIZER:
                            self._lf.emit_at(Close(args=[top.value]))
                        else:
                            given_up = top.value
                    if name == 'POP_JUMP_IF_NOT_NONE':
                        ways = (fall, taken)
                elif resumable:
                    self._lf.cur.term = Leave(state=self._lf.frame_state(last))
                    continue
                else:
                    raise NotInlinedError(name)
                source = self._lf.cur
                if isinstance(cond, ConstBool):
                    way_i = 0 if cond.value else 1
                    chosen = ways[way_i]
                    if given_up is not None and way_i == 1:
                        self._lf.release_at(last, [given_up], then=by_label[chosen].instrs[0])
                    source.term = Jump(target=body_edge(source, chosen, self._lf.state, ctx, two_way=False))
                else:
                    targets: list[Block] = []
                    for way_i, label in enumerate(ways):
                        if given_up is not None and way_i == 1:
                            edge = self._lf.graph.new_block('edge')
                            edge.preds = [source]
                            edge.loop = source.loop
                            edge_st = st.copy()
                            edge_ctx = copy_ctx(ctx)
                            saved = (self._lf.cur, self._lf.state, self._lf.inline)
                            self._lf.cur, self._lf.state, self._lf.inline = edge, edge_st, edge_ctx
                            try:
                                self._lf.release_at(last, [given_up], then=by_label[label].instrs[0])
                                self._lf.cur.term = Jump(
                                    target=body_edge(self._lf.cur, label, self._lf.state, edge_ctx, two_way=False))
                            finally:
                                self._lf.cur, self._lf.state, self._lf.inline = saved
                            targets.append(edge)
                        else:
                            targets.append(body_edge(source, label, st, ctx, two_way=True))
                    source.term = Branch(cond=cond, then=targets[0], orelse=targets[1])
            else:
                if not resumable:
                    raise NotInlinedError(last.opinfo.name)
                self._lf.cur.term = Leave(state=self._lf.frame_state(last))

        return max_loop_co, any_mono
