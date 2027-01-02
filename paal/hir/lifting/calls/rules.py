"""
Calls as instructions of the graph (`CallRules`).

Coordinates specialized builtin/method lowering (`methodrules`, `builtinrules`, `builtinops`), constant-format
`struct` calls (`structcalls`), pure C call lowering (`purec`), pre-callout pure specializations, and general
`CALL` / `CALL_KW` instruction emission.
"""
import array
import bisect
import ctypes as ct
import opcode
import types
import typing as ta
import weakref

from .... import _rt
from ....bytecode.codeattrs import code_bytes
from ....bytecode.codeattrs import has_cellvars
from ....bytecode.codeattrs import has_freevars
from ....bytecode.decoding import DecodedInstr
from ....cpy.layout import lru_cache_layout
from ....cpy.layout import object_layout
from ....sites.caches import BuiltinCall
from ....sites.caches import KnownCall
from ....utils import dataclasses as dc
from ...ir.ops import UNBOXED_MULTI_RECORD
from ...ir.ops import UNBOXED_MULTI_TUPLE
from ...ir.ops import UNBOXED_RET_FLOAT
from ...ir.ops import UNBOXED_RET_INT
from ...ir.ops import UNBOXED_RET_MULTI
from ...ir.ops import AllocInstance
from ...ir.ops import BisectInt
from ...ir.ops import BoxFloat
from ...ir.ops import BoxInt
from ...ir.ops import Call
from ...ir.ops import CallBuiltin
from ...ir.ops import CallC
from ...ir.ops import CallKnown
from ...ir.ops import CallLruCache
from ...ir.ops import CallRecord
from ...ir.ops import CheckBreaker
from ...ir.ops import Const
from ...ir.ops import CTarget
from ...ir.ops import Dup
from ...ir.ops import GuardClassVersion
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadTupleItem
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import ReadGlobal
from ...ir.ops import TypeOf
from ...ir.ops import UnboxedRetShape
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualFunc
from ...ir.ops import VirtualTuple
from ...ir.ops import is_s59_int
from ...ir.ops import unpack_unboxed_sig_full
from ...ir.optraits import VIRTUAL_STATIC_VALUE_OPS
from ...ir.reps import Rep
from ...ir.values import Value
from ...matching import CompiledMatcher
from ...profiling.kinds.callees import Callees
from ..capabilities.branchpolicy import LandingBranchPolicy
from ..capabilities.cfgstate import CfgState
from ..capabilities.coercer import ValueCoercer
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..inlining.common import LiftInstrFn
from ..tracking import Entry
from ..tracking import TypeFact
from ..tracking import fixed_type
from ..tracking import may_be_null
from .builtinops import BuiltinOpEmitters
from .builtinrules import default_builtin_plain_matcher
from .methodrules import BuiltinCallSite
from .methodrules import default_builtin_method_matcher
from .purec import LL_BUILTIN_TYPES
from .purec import PURE_BOUND_ML_MAP
from .purec import ll_builtin_kind
from .purec import ll_kw_builtin_kind
from .purec import nonpure_c_ll_helper
from .purec import pure_c_info
from .purec import pure_c_ll_helper
from .structcalls import StructCallRules


if ta.TYPE_CHECKING:
    from ..inlining.core import Splicer


##


_OBJ = object_layout()

_ZIP_SPEC_TYPES: tuple[type, ...] = (bytes, str, range, array.array)

# The builtin plans this engine makes an instruction of (`isinstance` and `type(x)` have typed forms above; where
# those do not apply the call stays as it is).
BUILTIN_KINDS: frozenset[str] = frozenset({
    'len',
    'bool1',
    'weakref_new',
    'weakref_call',
    'object_init',
})

# Instructions whose value is never the NULL a self slot holds when there is no self.
_NEVER_NULL_TYPES = (
    Const,
    LoadLocal,
    LoadField,
    LoadTupleItem,
    Dup,
    MaterializeLocal,
    ReadGlobal,
    TypeOf,
    Call,
)

_C_ARGS_MAX = 8

_CO_CORO_SYNC_MASK = 0x2AF  # CO_OPTIMIZED | CO_NEWLOCALS | CO_VARARGS | CO_VARKEYWORDS | CO_GEN/CORO/ASYNC_GEN
_CO_CORO_SYNC_WANT = 0x83   # CO_OPTIMIZED | CO_NEWLOCALS | CO_COROUTINE
_OP_RETURN_GENERATOR = opcode.opmap['RETURN_GENERATOR']
_OP_POP_TOP = opcode.opmap['POP_TOP']


def _word(addr: int) -> int:
    return ct.c_void_p.from_address(addr).value or 0


def _is_coro_sync_candidate(code: types.CodeType) -> bool:
    cb = code_bytes(code)
    return (
        (code.co_flags & _CO_CORO_SYNC_MASK) == _CO_CORO_SYNC_WANT and
        code.co_kwonlyargcount == 0 and
        not has_cellvars(code) and
        not has_freevars(code) and
        0 <= code.co_argcount <= 5 and
        len(cb) >= 4 and
        cb[0] == _OP_RETURN_GENERATOR and
        cb[2] == _OP_POP_TOP
    )


def _lookup_dispatch(
        table: ta.Mapping[ta.Any, ta.Callable[..., ta.Any]],
        key: object,
) -> ta.Callable[..., ta.Any] | None:
    try:
        return table.get(key)
    except TypeError:
        return None


##


class CallRules:
    """Coordinator for specialized builtin/method, struct, pure-C, and general Python calls."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            branches: LandingBranchPolicy,
            cfg: CfgState,
            splicer: Splicer,
            *,
            method_matcher: CompiledMatcher[BuiltinOpEmitters, bool] | None = None,
            plain_matcher: CompiledMatcher[BuiltinOpEmitters, bool] | None = None,
            builtin_ops: BuiltinOpEmitters | None = None,
            struct_rules: StructCallRules | None = None,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._coercer = coercer
        self._effects = effects
        self._branches = branches
        self._cfg = cfg
        self._splicer = splicer
        self._ops = (
            builtin_ops
            if builtin_ops is not None else
            BuiltinOpEmitters(graph, scopes, policy, frames, coercer, effects, splicer)
        )
        self._struct = (
            struct_rules
            if struct_rules is not None else
            StructCallRules(graph, scopes, policy, frames, coercer, effects, self._ops.observed_call_args)
        )
        m_matcher = method_matcher if method_matcher is not None else default_builtin_method_matcher()
        p_matcher = plain_matcher if plain_matcher is not None else default_builtin_plain_matcher()
        self._method_dispatch = m_matcher.table
        self._plain_dispatch = p_matcher.table

    def has_record(self, offset: int) -> bool:
        return offset in self._scopes.call_plans.records

    # Inline specialized builtins & C method descriptors

    def builtin(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        """CALL of specialized builtins (`type`, `isinstance`, `len`, `abs`, ...) or C method descriptors."""

        frames = self._frames
        st = frames.state
        nargs = instr.oparg
        if len(st.stack) < nargs + 2:
            return False

        callee, nothing = frames.settle(nargs + 2), frames.settle(nargs + 1)

        if isinstance(callee, Const) and not may_be_null(nothing, st):
            mfn = _lookup_dispatch(self._method_dispatch, callee.obj)
            if mfn is not None and mfn(self._ops, BuiltinCallSite(callee.obj, instr, nargs, lift_instr)):
                return True

        if not isinstance(nothing, Null):
            return False

        if nargs == 0 and self._scopes.profile.called_instance(instr.offset) is weakref.ref:
            return self._ops.weakref_get(instr)

        if not isinstance(callee, Const):
            return self._ops.dynamic_callee(instr, callee)

        pfn = _lookup_dispatch(self._plain_dispatch, callee.obj)
        if pfn is not None:
            return bool(pfn(self._ops, BuiltinCallSite(callee.obj, instr, nargs, lift_instr)))
        return False

    # Keyword calls

    def call_kw(self, instr: DecodedInstr) -> bool:
        """CALL_KW: the runtime's call, which binds the keywords (the window's last entry is their names)."""

        frames = self._frames
        scopes = self._scopes
        policy = self._policy
        effects = self._effects
        graph = self._graph
        st = frames.state
        n_in = instr.oparg + 3
        if not policy.can_call_out(instr) or len(st.stack) < n_in:
            return False
        effects.call_out()
        window = st.stack[len(st.stack) - n_in:]
        then = scopes.after(instr)
        callee_kw, recv_kw, kw_names = window[0].value, window[1].value, window[-1].value
        has_self_kw = self._has_self(recv_kw)
        op_kw: Call
        if (
            not policy.observed and
            isinstance(callee_kw, Const) and
            has_self_kw is not None and
            isinstance(kw_names, Const) and
            (kw_kind := ll_kw_builtin_kind(callee_kw.obj, has_self_kw, instr.oparg, kw_names.obj)) is not None
        ):
            op_kw = CallBuiltin(
                kind=kw_kind,
                func_addr=id(callee_kw.obj),
                sure=True,
                kw=True,
                type=LL_BUILTIN_TYPES.get(kw_kind),
                args=[e.value for e in window],
                instr=instr,
                state=frames.frame_state(instr, next_instr=then),
                observed=False,
            )
        else:
            if (
                not policy.observed and
                scopes.inline is None and
                isinstance(callee_kw, Const) and
                callee_kw.obj is zip and
                isinstance(recv_kw, Null) and
                instr.oparg == 3 and
                isinstance(kw_names, Const) and
                kw_names.obj == ('strict',)
            ):
                zip_obs = self._ops.observed_call_args(instr.offset, 2)
                if zip_obs:
                    zip_st = frames.frame_state(instr)
                    for zj, zent in enumerate(window[2:4]):
                        if (
                            zj < len(zip_obs) and
                            (zseen := zip_obs[zj]) is not None and
                            zseen.one in _ZIP_SPEC_TYPES and
                            frames.known_type(zent.value) is None
                        ):
                            frames.guard_type(zent.value, zseen.one, 0, zip_st)
            op_kw = Call(
                args=[e.value for e in window],
                instr=instr,
                state=frames.frame_state(instr, next_instr=then),
                observed=policy.observed,
                kw=True,
            )

        result = graph.emit(op_kw)
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(result, owned=True))
        if scopes.inline is not None or isinstance(op_kw, CallBuiltin):
            effects.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        if scopes.inline is None:
            graph.emit(CheckBreaker(instr=instr, state=frames.frame_state(then)))
        effects.ran_python(then)
        return True

    # Pre-callout pure call specializations

    def _try_pure_c_call(
            self,
            instr: DecodedInstr,
            callee: Value,
            receiver: Value,
            target: CTarget | None,
            nargs: int,
            n_in: int,
            *,
            many: bool,
            speculate: bool,
    ) -> bool:
        frames = self._frames
        scopes = self._scopes
        policy = self._policy
        graph = self._graph
        st = frames.state
        pure_target = target
        if (
            pure_target is None and
            not many and
            isinstance(callee, Const) and
            isinstance(receiver, Null) and
            (
                callee.obj is array.array or
                callee.obj is bytes or
                callee.obj is bytearray or
                (callee.obj is range and scopes.inline is None)
            )
        ):
            pure_target = CTarget(0, _OBJ.meth_fastcall | _OBJ.meth_keywords, id(callee.obj), 0)

        if not (
            pure_target is not None and
            not policy.observed and
            isinstance(callee, Const) and
            (scopes.inline is None or scopes.inline.resumed is not None)
        ):
            return False

        arg_entries = st.stack[len(st.stack) - nargs:] if nargs else []
        arg_types = tuple(frames.taken_for(e, None) for e in arg_entries)
        arg_vals = tuple(e.value for e in arg_entries)
        allow_guards = speculate and policy.speculates
        obs_args = self._ops.observed_call_args(instr.offset, nargs) if allow_guards and nargs else ()
        info = pure_c_info(
            callee.obj,
            arg_types,
            arg_vals=arg_vals,
            allow_guards=allow_guards,
            observed_args=obs_args,
        )
        if info is None:
            return False

        mutates, ret_type, arg_guards = info
        base_idx = len(st.stack) - n_in
        for idx in range(base_idx, len(st.stack)):
            st.stack[idx] = frames.as_object(st.stack[idx])
        window = st.stack[base_idx:]
        then = scopes.after(instr)
        if target is None:
            graph.pin(callee.obj)
        ll_helper = pure_c_ll_helper(callee.obj, nargs)
        result = graph.emit(CallC(
            method=pure_target.self_addr is None,
            target=pure_target,
            pure=True,
            mutates=mutates,
            ll_helper=ll_helper,
            arg_guards=arg_guards,
            args=[e.value for e in window],
            instr=instr,
            state=frames.frame_state(instr, next_instr=then),
            observed=False,
            type=ret_type,
        ))
        del st.stack[base_idx:]
        st.stack.append(Entry(result, owned=True))
        if mutates and scopes.inline is not None:
            scopes.inline.done = True
        self._effects.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        return True

    def _try_bound_pure_c_call(
            self,
            instr: DecodedInstr,
            callee: Value,
            target: CTarget | None,
            nargs: int,
            n_in: int,
            *,
            many: bool,
            speculate: bool,
    ) -> bool:
        frames = self._frames
        scopes = self._scopes
        policy = self._policy
        graph = self._graph
        st = frames.state
        if not (
            target is None and
            not many and
            speculate and
            not policy.observed and
            not isinstance(callee, Const) and
            (scopes.inline is None or scopes.inline.resumed is not None)
        ):
            return False

        cal = scopes.profile.read(Callees, instr.offset)
        if not (
            cal is not None and
            cal.kind == 'builtin' and
            (bentry := PURE_BOUND_ML_MAP.get(cal.addr)) is not None
        ):
            return False

        bdescr, btarget = bentry
        bflags = btarget.flags
        if not (
            bflags in (
                _OBJ.meth_fastcall,
                _OBJ.meth_fastcall | _OBJ.meth_keywords,
                _OBJ.meth_method | _OBJ.meth_fastcall | _OBJ.meth_keywords,
            ) or
            (bflags == _OBJ.meth_o and nargs == 1) or
            (bflags == _OBJ.meth_noargs and nargs == 0)
        ):
            return False

        arg_entries = st.stack[len(st.stack) - nargs:] if nargs else []
        arg_types = tuple(frames.taken_for(e, None) for e in arg_entries)
        arg_vals = tuple(e.value for e in arg_entries)
        obs_args = self._ops.observed_call_args(instr.offset, nargs, cal=cal) if nargs else ()
        info = pure_c_info(bdescr, arg_types, arg_vals=arg_vals, allow_guards=True, observed_args=obs_args)
        if info is None:
            return False

        mutates, ret_type, arg_guards = info
        base_idx = len(st.stack) - n_in
        for idx in range(base_idx, len(st.stack)):
            st.stack[idx] = frames.as_object(st.stack[idx])
        window = st.stack[base_idx:]
        then = scopes.after(instr)
        graph.pin(bdescr)
        result = graph.emit(CallC(
            method=False,
            target=btarget,
            pure=True,
            mutates=mutates,
            ll_helper=pure_c_ll_helper(bdescr, nargs),
            arg_guards=arg_guards,
            bound_descr=bdescr,
            bound_ml=cal.addr,
            args=[e.value for e in window],
            instr=instr,
            state=frames.frame_state(instr, next_instr=then),
            observed=False,
            type=ret_type,
        ))
        del st.stack[base_idx:]
        st.stack.append(Entry(result, owned=True))
        if mutates and scopes.inline is not None:
            scopes.inline.done = True
        self._effects.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        return True

    def _try_object_new(self, instr: DecodedInstr, n_in: int) -> bool:
        frames = self._frames
        graph = self._graph
        st = frames.state
        cls_e = st.stack[-1]
        if not (isinstance(cls_e.value, Const) and type(cls_e.value.obj) is type):
            return False
        cls_t = cls_e.value.obj
        if not (_rt.plan_ctor_alloc(cls_t) and (ver := _rt.type_version(cls_t))):
            return False
        state = frames.frame_state(instr)
        graph.emit(GuardClassVersion(args=[cls_e.value], version=ver, state=state))
        graph.pin(cls_t)
        inst = graph.emit(AllocInstance(cls=cls_t, version=ver, instr=instr, state=state))
        del st.stack[-n_in:]
        st.stack.append(Entry(inst, owned=True))
        st.types[inst] = TypeFact(cls_t, ver)
        return True

    def _try_bisect(self, instr: DecodedInstr, callee: Const, n_in: int) -> bool:
        frames = self._frames
        st = frames.state
        base_idx = len(st.stack) - n_in
        lst_e = st.stack[-2]
        x_e = st.stack[-1]
        if not (
            lst_e.value.rep is Rep.REF and
            not isinstance(lst_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) and
            ((lst_kt := frames.known_type(lst_e.value)) is None or lst_kt is list or lst_kt is tuple) and
            (
                x_e.value.rep is Rep.INT or
                (
                    x_e.value.rep is Rep.REF and
                    not isinstance(x_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) and
                    ((x_kt := frames.known_type(x_e.value)) is None or x_kt is int)
                )
            )
        ):
            return False

        if lst_e.local is not None:
            lst_e = st.stack[-2] = frames.as_object(lst_e)
        if x_e.value.rep is not Rep.INT and x_e.local is not None:
            x_e = st.stack[-1] = frames.as_object(x_e)
        state = frames.frame_state(instr)
        x_i64 = self._coercer.int_of(x_e, state)
        window = st.stack[base_idx:]
        res = self._graph.emit(BisectInt(
            right=(callee.obj is bisect.bisect_right),
            args=[lst_e.value, x_i64],
            state=state,
        ))
        del st.stack[base_idx:]
        st.stack.append(Entry(res, owned=False))
        self._effects.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        return True

    def _try_lru_cache(self, instr: DecodedInstr, callee: Const, n_in: int) -> bool:
        frames = self._frames
        graph = self._graph
        st = frames.state
        lru_lay = lru_cache_layout()
        wobj = callee.obj
        w_any: ta.Any = wobj
        if not (
            lru_lay.valid and
            type(wobj) is lru_lay.wrapper_type and
            w_any.cache_info().maxsize is None and
            not w_any.cache_parameters().get('typed') and
            w_any.cache_info().hits > 0
        ):
            return False

        base_idx = len(st.stack) - n_in
        for idx in range(base_idx, len(st.stack)):
            st.stack[idx] = frames.as_object(st.stack[idx])
        window = st.stack[base_idx:]
        arg_cls = frames.known_type(window[2].value)
        if arg_cls is not str and arg_cls is not int:
            arg_cls = None
        then = self._scopes.after(instr)
        graph.pin(wobj)
        result = graph.emit(CallLruCache(
            wrapper=wobj,
            key_cls=arg_cls,
            args=[e.value for e in window],
            instr=instr,
            state=frames.frame_state(instr, next_instr=then),
            observed=False,
        ))
        del st.stack[base_idx:]
        st.stack.append(Entry(result, owned=True))
        self._effects.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        return True

    def _try_pure_record(
            self,
            instr: DecodedInstr,
            callee: Const,
            record: tuple[ta.Any, ta.Any],
            n_in: int,
    ) -> bool:
        frames = self._frames
        st = frames.state
        base_idx = len(st.stack) - n_in
        for idx in range(base_idx, len(st.stack)):
            st.stack[idx] = frames.as_object(st.stack[idx])
        window = st.stack[base_idx:]
        then = self._scopes.after(instr)
        result = self._graph.emit(CallRecord(
            ctor=record[0],
            cell=record[1],
            pure=True,
            type=callee.obj,
            args=[e.value for e in window],
            instr=instr,
            state=frames.frame_state(instr, next_instr=then),
            observed=False,
        ))
        del st.stack[base_idx:]
        st.stack.append(Entry(result, owned=True))
        st.types[result] = TypeFact(callee.obj, record[0].version)
        self._effects.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        return True

    # Post-callout helpers

    def _check_frameless_keep_locals(
            self,
            callee: Value,
            has_self_pre: bool | None,
            nargs: int,
            then: DecodedInstr | None,
            record: ta.Any,
            builtin: BuiltinCall | None,
            target: CTarget | None,
            known: KnownCall | None,
            *,
            many: bool,
    ) -> tuple[bool, int, int]:
        policy = self._policy
        st = self._frames.state
        if not (
            not many and
            not policy.observed and
            self._scopes.inline is None and
            policy.speculates and
            policy.direct_entries and
            then is not None and
            record is None and
            builtin is None and
            target is None and
            not (
                isinstance(callee, Const) and
                has_self_pre is True and
                nargs == 0 and
                (callee.obj is list.sort or callee.obj is list.clear)
            ) and
            not (
                isinstance(callee, Const) and
                has_self_pre is False and
                ll_builtin_kind(callee.obj, nargs, st.stack[-nargs].value if nargs >= 1 else None) is not None
            ) and
            known is not None and
            not known.is_generator and
            known.expected_self >= 0 and
            has_self_pre is not None and
            has_self_pre == (known.expected_self == 1) and
            0 <= nargs + known.expected_self <= 7 and
            not (
                isinstance(callee, Const) and
                (type(callee.obj) is not types.FunctionType or id(callee.obj.__code__) != known.code_addr)
            ) and
            _rt.state_frameless_status(known.state_addr) != -1
        ):
            return False, 0, 0

        cand_ub_pre = policy.state_unboxed_sig(known.state_addr)
        if cand_ub_pre > 0:
            info_pre = unpack_unboxed_sig_full(cand_ub_pre)
            if info_pre.nparams == nargs + known.expected_self and (info_pre.arg_int_mask or info_pre.arg_float_mask):
                return True, info_pre.arg_int_mask, info_pre.arg_float_mask
        return True, 0, 0

    def _try_coro_sync_call(
            self,
            instr: DecodedInstr,
            op: CallKnown,
            callee: Value,
            n_in: int,
    ) -> bool:
        scopes = self._scopes
        policy = self._policy
        cfg = self._cfg
        graph = self._graph
        st = self._frames.state
        if not (
            op.is_generator and
            op.exact and
            op.self_known and
            cfg.await_end is not None and
            scopes.inline is None and
            policy.speculates and
            policy.direct_entries and
            not policy.observed and
            0 <= instr.oparg + (1 if op.has_self else 0) <= 7
        ):
            return False

        target_code: types.CodeType | None = (
            scopes.code if op.code_addr == id(scopes.code) else
            callee.obj.__code__ if isinstance(callee, Const) and type(callee.obj) is types.FunctionType
            else None
        )
        if not (
            target_code is not None and
            _is_coro_sync_candidate(target_code) and
            (target_code is scopes.code or _rt.state_frameless_status(op.state_addr) == 1)
        ):
            return False

        sync_op = dc.replace(op, await_coro=True)
        result = graph.emit(sync_op)
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(graph.emit(Const(obj=None, type=type(None))), owned=False))
        st.stack.append(Entry(graph.emit(Null()), owned=False))
        st.stack.append(Entry(result, owned=True))
        st.clear_types()
        cfg.await_done = True
        return True

    def _try_specialize_unboxed_call(
            self,
            op: CallKnown,
            then: DecodedInstr | None,
    ) -> None:
        policy = self._policy
        if not (
            not op.is_generator and
            op.exact and
            op.self_known and
            not op.observed and
            self._scopes.inline is None and
            policy.speculates and
            policy.direct_entries and
            then is not None
        ):
            return

        ub_call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
        if not (0 <= len(ub_call_args) <= 7):
            return
        ub_sig = policy.state_unboxed_sig(op.state_addr)
        if ub_sig <= 0:
            return
        info = unpack_unboxed_sig_full(ub_sig)
        if info.nparams != len(ub_call_args) or op.state is None:
            return
        if info.ret_kind not in (UNBOXED_RET_INT, UNBOXED_RET_FLOAT, UNBOXED_RET_MULTI):
            return

        for arg_i, a in enumerate(ub_call_args):
            if (info.arg_int_mask >> arg_i) & 1:
                if not (
                    a.rep is Rep.INT or
                    isinstance(a, BoxInt) or
                    (isinstance(a, Const) and is_s59_int(a.obj)) or
                    (
                        isinstance(a, MaterializeLocal) and
                        len(a.args) == 1 and
                        a.args[0].rep is Rep.INT
                    ) or
                    (
                        a.rep is Rep.REF and
                        not isinstance(a, Null) and
                        type(a) not in VIRTUAL_STATIC_VALUE_OPS
                    )
                ):
                    return
            elif (info.arg_float_mask >> arg_i) & 1:
                if not (
                    a.rep is Rep.FLOAT or
                    isinstance(a, BoxFloat) or
                    (isinstance(a, Const) and type(a.obj) is float) or
                    (
                        isinstance(a, MaterializeLocal) and
                        len(a.args) == 1 and
                        a.args[0].rep is Rep.FLOAT
                    ) or
                    (
                        a.rep is Rep.REF and
                        not isinstance(a, Null) and
                        type(a) not in VIRTUAL_STATIC_VALUE_OPS
                    )
                ):
                    return

        if info.ret_kind == UNBOXED_RET_MULTI:
            shape: UnboxedRetShape | None
            if info.multi_kind == UNBOXED_MULTI_TUPLE:
                shape = UnboxedRetShape(kind='tuple', out_rep_codes=info.out_rep_codes)
            elif info.multi_kind == UNBOXED_MULTI_RECORD:
                shape = self._policy.lookup_unboxed_ret_shape(op.state_addr, ub_sig)
                if (
                    shape is None or
                    shape.kind != 'record' or
                    shape.shape_hash != info.shape_hash or
                    shape.cls is None
                ):
                    return
            else:
                return
            # Defer actual commitment to PEA (so unconditionally escaping calls stay on `fast_frameless_entry`
            # with zero regression and `op.type` stays None unless PEA commits!).
            op.ret_ub_sig = ub_sig
            op.ret_shape = shape
            return

        ub_state = op.state
        new_ub_args: list[Value] = []
        for arg_i, a in enumerate(ub_call_args):
            if (info.arg_int_mask >> arg_i) & 1:
                if a.rep is Rep.INT or (isinstance(a, Const) and is_s59_int(a.obj)):
                    new_ub_args.append(a)
                elif isinstance(a, BoxInt) or (
                    isinstance(a, MaterializeLocal) and
                    len(a.args) == 1 and
                    a.args[0].rep is Rep.INT
                ):
                    new_ub_args.append(a.args[0])
                else:
                    new_ub_args.append(self._graph.emit(UnboxInt(args=[a], state=ub_state)))
            elif (info.arg_float_mask >> arg_i) & 1:
                if a.rep is Rep.FLOAT or (isinstance(a, Const) and type(a.obj) is float):
                    new_ub_args.append(a)
                elif isinstance(a, BoxFloat) or (
                    isinstance(a, MaterializeLocal) and
                    len(a.args) == 1 and
                    a.args[0].rep is Rep.FLOAT
                ):
                    new_ub_args.append(a.args[0])
                else:
                    new_ub_args.append(self._graph.emit(UnboxFloat(args=[a], state=ub_state)))
            else:
                new_ub_args.append(a)

        op.args = [op.args[0], *new_ub_args] if op.has_self else [op.args[0], op.args[1], *new_ub_args]
        op.unboxed_sig = ub_sig
        if info.ret_kind == UNBOXED_RET_INT:
            op.rep = Rep.INT
            op.type = int
        else:
            op.rep = Rep.FLOAT
            op.type = float

    def _select_call_op(
            self,
            instr: DecodedInstr,
            callee: Value,
            receiver: Value,
            has_self: bool | None,
            window: list[Entry],
            common: dict[str, ta.Any],
            *,
            nargs: int,
            many: bool,
            record: ta.Any,
            builtin: BuiltinCall | None,
            target: CTarget | None,
            known: KnownCall | None,
            known_fn: types.FunctionType | None,
            c_plan: ta.Any,
    ) -> Call | None:
        policy = self._policy
        scopes = self._scopes
        if record is not None and has_self is not True and (
            not isinstance(callee, Const) or id(callee.obj) == record[0].type_addr
        ):
            return CallRecord(ctor=record[0], cell=record[1], **common)

        if builtin is not None:
            return self._builtin(builtin, callee, has_self, common)

        if (
            not many and
            isinstance(callee, Const) and
            not policy.observed and
            has_self is True and
            nargs == 0 and
            callee.obj is list.sort
        ):
            return CallBuiltin(
                kind='list_sort',
                func_addr=id(list.sort),
                sure=True,
                type=type(None),
                **common,
            )

        if (
            not many and
            isinstance(callee, Const) and
            not policy.observed and
            has_self is True and
            nargs == 0 and
            callee.obj is list.clear and
            (recv_cls_clr := self._frames.known_type(receiver)) is not None and
            issubclass(recv_cls_clr, list)
        ):
            return CallBuiltin(
                kind='list_clear',
                func_addr=id(list.clear),
                sure=True,
                type=type(None),
                **common,
            )

        if (
            not many and
            isinstance(callee, Const) and
            has_self is False and
            not policy.observed and
            callee.obj is len and
            nargs == 1 and
            (cal_len := scopes.profile.read(Callees, instr.offset)) is not None and
            cal_len.kind != 'never'
        ):
            return CallBuiltin(
                kind='len',
                func_addr=id(len),
                sure=True,
                type=int,
                **common,
            )

        if (
            not many and
            isinstance(callee, Const) and
            has_self is False and
            not policy.observed and
            (ll_kind := ll_builtin_kind(callee.obj, nargs, window[2].value if nargs >= 1 else None)) is not None
        ):
            landing_b = (
                self._branches.landing(instr, common['state'], 'StopIteration')
                if ll_kind == 'next1' and scopes.inline is None and instr.handler is not None else None
            )
            return CallBuiltin(
                kind=ll_kind,
                func_addr=id(callee.obj),
                sure=True,
                landing=landing_b,
                type=LL_BUILTIN_TYPES.get(ll_kind),
                **common,
            )

        if target is not None:
            np_helper = (
                nonpure_c_ll_helper(callee.obj, nargs)
                if (isinstance(callee, Const) and target.self_addr is None) else None
            )
            landing_c = (
                self._branches.landing(instr, common['state'], 'StopIteration')
                if (
                    np_helper == 'll_gen_send' and
                    scopes.inline is None and
                    not policy.observed and
                    instr.handler is not None
                ) else None
            )
            return CallC(
                method=target.self_addr is None,
                target=target,
                ll_helper=np_helper,
                landing=landing_c,
                **common,
            )

        if known is not None:
            return self._known(known, callee, has_self, common, force_is_function=known_fn is not None)

        if c_plan is not None and (
            not isinstance(callee, Const) or
            type(callee.obj) is types.MethodDescriptorType or
            type(callee.obj) is types.BuiltinFunctionType
        ):
            return CallC(method=c_plan.kind == 'method', **common)

        return None

    # Main CALL entrypoint

    def call(
            self,
            instr: DecodedInstr,
            lift_instr: LiftInstrFn,
            *,
            speculate: bool = True,
            known_fn: types.FunctionType | None = None,
    ) -> bool:
        """
        CALL with positional arguments, as a call instruction of the graph's own. `speculate` False: at a site a
        storm named - nothing that leaves where the callable is not the one it was.
        """

        scopes = self._scopes
        policy = self._policy
        frames = self._frames
        graph = self._graph
        effects = self._effects
        plans = scopes.call_plans
        st = frames.state
        nargs = instr.oparg
        n_in = nargs + 2
        many = nargs > _C_ARGS_MAX
        if len(st.stack) < n_in:
            return False

        callee, receiver = frames.settle(n_in), frames.settle(n_in - 1)

        if (
            speculate and
            not policy.observed and
            isinstance(callee, Const) and
            (scopes.inline is None or scopes.inline.resumed is not None) and
            self._struct.try_lower(instr, callee, receiver)
        ):
            return True

        target = None if many else self._c_target(callee, receiver, nargs)
        if self._try_pure_c_call(instr, callee, receiver, target, nargs, n_in, many=many, speculate=speculate):
            return True
        if self._try_bound_pure_c_call(instr, callee, target, nargs, n_in, many=many, speculate=speculate):
            return True

        if (
            speculate and
            not policy.observed and
            isinstance(callee, Const) and
            isinstance(receiver, Null)
        ):
            if nargs == 1 and callee.obj is object.__new__ and self._try_object_new(instr, n_in):
                return True
            if (
                nargs == 2 and
                (callee.obj is bisect.bisect_right or callee.obj is bisect.bisect_left) and
                (scopes.inline is None or scopes.inline.resumed is not None) and
                self._try_bisect(instr, callee, n_in)
            ):
                return True
            if (
                nargs == 1 and
                (scopes.inline is None or scopes.inline.resumed is not None) and
                self._try_lru_cache(instr, callee, n_in)
            ):
                return True

        record = plans.records.get(instr.offset) if speculate and not many else None
        if (
            record is not None and
            (scopes.inline is None or scopes.inline.resumed is not None) and
            not policy.observed and
            isinstance(callee, Const) and
            id(callee.obj) == record[0].type_addr and
            isinstance(receiver, Null)
        ):
            return self._try_pure_record(instr, callee, record, n_in)

        if not policy.can_call_out(instr):
            return False

        if (
            isinstance(callee, Const) and
            type(callee.obj) is types.MethodType and
            type(callee.obj.__func__) is types.FunctionType and
            isinstance(receiver, Null)
        ):
            m_func = callee.obj.__func__
            m_self = callee.obj.__self__
            graph.pin(m_func)
            graph.pin(m_self)
            st.stack[-n_in] = Entry(graph.emit(Const(obj=m_func, type=fixed_type(m_func))))
            st.stack[-n_in + 1] = Entry(graph.emit(Const(obj=m_self, type=fixed_type(m_self))))
            callee, receiver = st.stack[-n_in].value, st.stack[-n_in + 1].value

        builtin = plans.builtin.get(instr.offset) if speculate else None
        if builtin is not None and builtin.kind not in BUILTIN_KINDS:
            builtin = None
        dunder = plans.dunder.get(instr.offset) if speculate else None
        if dunder is not None and isinstance(receiver, Null):
            cls, version, func = dunder
            frames.guard_type(callee, cls, version, frames.frame_state(instr))
            graph.record_class_assumption('dunder', cls, '__call__', func)
            graph.pin(cls)
            graph.pin(func)
            st.stack[-n_in + 1] = st.stack[-n_in]
            st.stack[-n_in] = Entry(graph.emit(Const(obj=func, type=fixed_type(func))))
            callee, receiver = st.stack[-n_in].value, st.stack[-n_in + 1].value
            if self._splicer.splice(instr, func, nargs + 1, n_in, lift_instr=lift_instr):
                return True
            target = None if many else self._c_target(callee, receiver, nargs)

        has_self_pre = self._has_self(receiver)
        then = scopes.after(instr)
        known = plans.known.get(instr.offset) if speculate and not many else None
        if known is None and not many and known_fn is not None:
            known = self._known_for_func(known_fn, nargs)
        if known is None and not many and (speculate or isinstance(callee, Const)):
            known = self._known_function(callee, nargs)

        # Keep a statically known target, but use the ordinary boxed call window at a despecialized site.
        # A missing unboxed or synchronous coroutine entry would otherwise force another side exit.
        fl_keep_locals, fl_skip_int_mask, fl_skip_float_mask = self._check_frameless_keep_locals(
            callee,
            has_self_pre,
            nargs,
            then,
            record,
            builtin,
            target,
            known if speculate else None,
            many=many,
        )

        if fl_skip_int_mask or fl_skip_float_mask:
            effects.call_out(keep_locals=True, skip_top=n_in)
            base_w = len(st.stack) - n_in
            arg_start = 1 if has_self_pre else 2
            for j in range(n_in):
                ent = st.stack[base_w + j]
                arg_i = j - arg_start
                if arg_i >= 0 and (
                    (((fl_skip_int_mask >> arg_i) & 1) and ent.value.rep is Rep.INT) or
                    (((fl_skip_float_mask >> arg_i) & 1) and ent.value.rep is Rep.FLOAT)
                ):
                    continue
                st.stack[base_w + j] = frames.as_object(ent)
        else:
            effects.call_out(keep_locals=fl_keep_locals)

        window = st.stack[len(st.stack) - n_in:]
        callee, receiver = window[0].value, window[1].value
        has_self = has_self_pre if has_self_pre is not None else self._has_self(receiver)
        common: dict[str, ta.Any] = dict(
            args=[e.value for e in window],
            instr=instr,
            state=frames.frame_state(instr, next_instr=then),
            observed=policy.observed,
        )

        c_plan = plans.c.get(instr.offset) if speculate else None
        if many:
            builtin = known = c_plan = None

        op = self._select_call_op(
            instr,
            callee,
            receiver,
            has_self,
            window,
            common,
            nargs=nargs,
            many=many,
            record=record,
            builtin=builtin,
            target=target,
            known=known,
            known_fn=known_fn,
            c_plan=c_plan,
        )
        if speculate and isinstance(op, CallKnown):
            if self._try_coro_sync_call(instr, op, callee, n_in):
                return True
            self._try_specialize_unboxed_call(op, then)

        if op is None:
            if (
                not policy.observed and
                speculate and
                scopes.inline is None and
                not many and
                isinstance(callee, Const) and
                callee.obj is zip and
                isinstance(receiver, Null) and
                2 <= nargs <= 4
            ):
                zip_obs = self._ops.observed_call_args(instr.offset, nargs)
                if zip_obs:
                    zip_st = frames.frame_state(instr)
                    for zj, zent in enumerate(window[2:2 + nargs]):
                        if (
                            zj < len(zip_obs) and
                            (zseen := zip_obs[zj]) is not None and
                            zseen.one in _ZIP_SPEC_TYPES and
                            frames.known_type(zent.value) is None
                        ):
                            frames.guard_type(zent.value, zseen.one, 0, zip_st)

            vc = (
                _rt.immutable_vectorcall(callee.obj)
                if not policy.observed and isinstance(callee, Const) and has_self is False else 0
            )
            py_hint = False
            if not vc and not policy.observed and isinstance(receiver, Null):
                if callee.type is types.FunctionType or callee.type is types.MethodType:
                    py_hint = True
                elif (cal_h := scopes.profile.read(Callees, instr.offset)) is not None:
                    py_hint = (
                        cal_h.kind in ('function', 'bound', 'poly') or
                        (cal_h.kind == 'several' and bool(cal_h.funcs))
                    )
            op = Call(vectorcall=vc, python_call=py_hint, **common)
        elif scopes.inline is not None and isinstance(callee, Const):
            seen_callee = scopes.profile.read(Callees, instr.offset)
            if seen_callee is None or seen_callee.kind == 'several':
                scopes.inline.monomorphized = True

        result = graph.emit(op)
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(result, owned=result.rep is Rep.REF))
        if scopes.inline is not None or isinstance(op, (CallC, CallBuiltin, CallRecord)):
            effects.release(instr, [e.value for e in window if e.owned and e.value.rep is Rep.REF])
        if scopes.inline is None:
            graph.emit(CheckBreaker(instr=instr, state=frames.frame_state(then)))
        effects.ran_python(then, defer_frame_guard=fl_keep_locals and isinstance(op, CallKnown))
        return True

    # Call classification helpers

    def _has_self(self, receiver: Value) -> bool | None:
        if isinstance(receiver, Null):
            return False
        if isinstance(receiver, MaterializeLocal) and len(receiver.args) > 1:
            return None
        if isinstance(receiver, _NEVER_NULL_TYPES) or not may_be_null(receiver, self._frames.state):
            return True
        return None

    def _known_for_func(self, func: types.FunctionType, nargs: int) -> KnownCall | None:
        code = func.__code__
        if (code.co_flags & 0x0D) != 0x01 or code.co_kwonlyargcount:
            return None
        expected_self = code.co_argcount - nargs
        if expected_self < 0:
            return None
        if expected_self > 1:
            expected_self = -1
        addr = _rt.code_state_addr(code)
        if not addr:
            return None
        self._graph.pin(code)
        return KnownCall(id(code), addr, expected_self, bool(code.co_flags & 0x2A0))

    def _known_function(self, callee: Value, nargs: int) -> KnownCall | None:
        if not isinstance(callee, Const) or type(callee.obj) is not types.FunctionType:
            return None
        return self._known_for_func(callee.obj, nargs)

    def _known(
            self,
            plan: KnownCall,
            callee: Value,
            has_self: bool | None,
            common: dict[str, ta.Any],
            *,
            force_is_function: bool = False,
    ) -> Call | None:
        is_function = force_is_function
        if isinstance(callee, Const):
            func = callee.obj
            if type(func) is not types.FunctionType or id(func.__code__) != plan.code_addr:
                return None
            is_function = True

        exact = plan.expected_self >= 0
        expects_self = plan.expected_self == 1
        self_known = False
        if exact and has_self is not None:
            exact = self_known = has_self == expects_self

        return CallKnown(
            code_addr=plan.code_addr,
            state_addr=plan.state_addr,
            exact=exact,
            has_self=expects_self,
            is_function=is_function,
            self_known=self_known,
            is_generator=plan.is_generator,
            **common,
        )

    def _builtin(
            self,
            plan: BuiltinCall,
            callee: Value,
            has_self: bool | None,
            common: dict[str, ta.Any],
    ) -> Call | None:
        with_self = plan.kind == 'object_init'
        if has_self is not None and has_self != with_self:
            return None
        sure = (
            plan.kind != 'weakref_call' and
            has_self is not None and
            isinstance(callee, Const) and
            id(callee.obj) == plan.func_addr
        )
        if isinstance(callee, Const) and not sure and plan.kind != 'weakref_call':
            return None
        return CallBuiltin(kind=plan.kind, func_addr=plan.func_addr, sure=sure, **common)

    def _c_target(self, callee: Value, receiver: Value, nargs: int) -> CTarget | None:
        if not isinstance(callee, Const):
            return None
        obj = callee.obj
        tp = type(obj)
        self_addr: int | None
        cls_addr = 0
        if (tp is types.BuiltinFunctionType or id(tp) == _OBJ.cmethod_type_addr) and isinstance(receiver, Null):
            ml = _word(id(obj) + _OBJ.cfunction_ml_offset)
            self_addr = _word(id(obj) + _OBJ.cfunction_self_offset)
            if id(tp) == _OBJ.cmethod_type_addr:
                cls_addr = _word(id(obj) + _OBJ.cmethod_class_offset)
        elif (
            tp is types.MethodDescriptorType and
            (recv_cls := self._frames.known_type(receiver)) is not None and
            issubclass(recv_cls, obj.__objclass__)
        ):
            ml = _word(id(obj) + _OBJ.method_descr_method_offset)
            self_addr = None
            cls_addr = id(obj.__objclass__)
        elif (
            tp is types.ClassMethodDescriptorType and
            isinstance(receiver, Const) and
            isinstance(receiver.obj, type) and
            issubclass(receiver.obj, obj.__objclass__)
        ):
            ml = _word(id(obj) + _OBJ.method_descr_method_offset)
            self_addr = None
            cls_addr = 0
        else:
            return None

        flags = ct.c_int.from_address(ml + _OBJ.methoddef_flags_offset).value
        if tp is types.ClassMethodDescriptorType:
            flags &= ~0x10  # strip METH_CLASS (calling convention matches plain method on `cls` receiver)
        meth = _word(ml + _OBJ.methoddef_meth_offset)
        fast = flags in (_OBJ.meth_fastcall, _OBJ.meth_fastcall | _OBJ.meth_keywords)
        meth_fast = cls_addr != 0 and flags == (_OBJ.meth_method | _OBJ.meth_fastcall | _OBJ.meth_keywords)
        if not (
            fast or meth_fast or
            (flags == _OBJ.meth_o and nargs == 1) or
            (flags == _OBJ.meth_noargs and nargs == 0)
        ):
            return None

        self._graph.pin(obj)
        return CTarget(meth, flags, self_addr, cls_addr if meth_fast else 0)
