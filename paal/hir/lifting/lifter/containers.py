"""Container building, global loading, and small single-opcode lifting helpers."""
import struct
import types
import typing as ta

from .... import _rt
from ....bytecode.codeattrs import code_bytes
from ....bytecode.codeattrs import has_cellvars
from ....bytecode.decoding import DecodedInstr
from ....opinfo.intrinsics import BuildContainer
from ...ir.ops import BoolNot
from ...ir.ops import BoolOf
from ...ir.ops import BuildDict
from ...ir.ops import BuildEmptyDict
from ...ir.ops import BuildEmptySet
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstInt
from ...ir.ops import FloatNeg
from ...ir.ops import GuardEmptyDict
from ...ir.ops import GuardGlobal
from ...ir.ops import GuardIs
from ...ir.ops import IntBinary
from ...ir.ops import IntToStr
from ...ir.ops import IntUnary
from ...ir.ops import IsNone
from ...ir.ops import IsSame
from ...ir.ops import ListSliceStep
from ...ir.ops import ListToTuple
from ...ir.ops import MakeContainer
from ...ir.ops import Null
from ...ir.ops import PolyEq
from ...ir.ops import ReadGlobal
from ...ir.ops import SetFuncAttr
from ...ir.ops import StrConcat
from ...ir.ops import VirtualDict
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualFunc
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.values import Value
from ...profiling.kinds.empty_dicts import EmptyDicts
from ..builtins import SUBSCR
from ..calls import is_truthy_or_none
from ..capabilities.coercer import ValueCoercer
from ..capabilities.constants import _CO_VARARGS
from ..capabilities.constants import _CO_VARKEYWORDS
from ..capabilities.constants import _COMPACT_LIMIT
from ..capabilities.constants import _COMPARE
from ..capabilities.constants import _LIST_TO_TUPLE
from ..capabilities.constants import _VIRTUAL_CONTAINER_OPS
from ..capabilities.constants import _VIRTUAL_STACK_OPS
from ..capabilities.constants import _build_dict_has_unique_str_keys
from ..capabilities.constants import is_plain_ref_entry
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.inliningstate import InliningState
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..inlining.common import is_plain_code
from ..tracking import IMMUTABLE_TYPES
from ..tracking import NUMBERS
from ..tracking import Entry
from ..tracking import fixed_type
from ..tracking import is_definition
from ..tracking import type_in
from .arith import ArithLifter
from .locals import LocalsLifter


if ta.TYPE_CHECKING:
    from ..builtins import BuiltinRules
    from ..leaves import LeafRules


##


class ContainerAndOpLifter:
    """Lifts container construction, globals, unary/format/is/bool ops, and function setup."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            inlining_state: InliningState,
            locals_lifter: LocalsLifter,
            builtins: BuiltinRules,
            leaves: LeafRules,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._coercer = coercer
        self._effects = effects
        self._inlining_state = inlining_state
        self._locals = locals_lifter
        self._builtins = builtins
        self._leaves = leaves

    # globals

    def load_global(self, instr: DecodedInstr) -> bool:
        """
        LOAD_GLOBAL of a name that is, as the compile finds it, a definition or plain function: watched-cell guard
        or read, else generic load + identity guard.
        """

        scopes = self._scopes
        policy = self._policy
        graph = self._graph
        frames = self._frames
        if scopes.inline is not None or policy.dicts is None:
            return False

        name = scopes.code.co_names[instr.oparg >> 1]
        globals_, builtins_ = policy.dicts
        in_globals = name in globals_
        found = globals_[name] if in_globals else builtins_.get(name)
        if type(found) is types.LazyImportType:
            return False

        const_range = (
            type(found) is range and
            (nxt_g := scopes.next_in_block(instr)) is not None and
            nxt_g.opinfo.name == 'GET_ITER' and
            found.step != 0 and
            -_COMPACT_LIMIT < found.start < _COMPACT_LIMIT and
            -_COMPACT_LIMIT < found.stop < _COMPACT_LIMIT and
            -_COMPACT_LIMIT < found.step < _COMPACT_LIMIT
        )
        const_ascii_frozenset = (
            type(found) is frozenset and
            len(found) <= 128 and
            all(type(c) is str and len(c) == 1 and ord(c) < 128 for c in found)
        )
        const_int_frozenset = (
            type(found) is frozenset and
            len(found) <= 256 and
            all(type(x) is int and -_COMPACT_LIMIT <= x < _COMPACT_LIMIT for x in found)
        )
        const_bytes = (
            type(found) is bytes and
            0 < len(found) <= 4096
        )
        const_scalar_tuple = (
            type(found) is tuple and
            len(found) <= 256 and
            all(type_in(type(x), (int, float, str, bytes, bool, type(None))) for x in found)
        )
        const_struct = type(found) is struct.Struct
        if (
                policy.watched and
                (
                    is_definition(found) or
                    const_range or
                    const_ascii_frozenset or
                    const_int_frozenset or
                    const_bytes or
                    const_scalar_tuple or
                    const_struct
                ) and
                type(globals_) is dict and
                type(builtins_) is dict and
                _rt.global_watch_available()
        ):
            st = frames.state
            graph.emit(GuardGlobal(
                global_name=name,
                obj=found,
                globals=globals_,
                builtins=builtins_,
                own=True,
                state=frames.frame_state(instr),
            ))
            graph.pin(found)
            st.stack.append(Entry(graph.emit(Const(obj=found, type=fixed_type(found)))))
            if instr.oparg & 1:
                st.stack.append(Entry(graph.emit(Null())))
            return True

        if (
                policy.watched and
                (name in globals_ or name in builtins_) and
                type(globals_) is dict and
                type(builtins_) is dict and
                _rt.global_watch_available()
        ):
            st = frames.state
            value = graph.emit(ReadGlobal(
                global_name=name,
                globals=globals_,
                builtins=builtins_,
                own=True,
                state=frames.frame_state(instr),
            ))
            st.stack.append(Entry(value, owned=True))
            if instr.oparg & 1:
                st.stack.append(Entry(graph.emit(Null())))
            return True

        if type(found) is not types.FunctionType or not is_plain_code(found.__code__):
            return False

        self._leaves.as_itself(instr)
        st = frames.state
        with_null = instr.oparg & 1
        at = len(st.stack) - 1 - with_null
        loaded = st.stack[at].value
        graph.emit(GuardIs(args=[loaded], obj=found, state=frames.frame_state(scopes.after(instr))))
        graph.pin(found)
        graph.emit(Close(args=[loaded]))
        st.stack[at] = Entry(graph.emit(Const(obj=found, type=type(found))))
        if with_null:
            st.stack[at + 1] = Entry(graph.emit(Null()))
        return True

    # kwargs elision & DICT_MERGE

    def no_keywords(self, instr: DecodedInstr) -> bool:
        """
        `f(*args, **kwargs)` where `kwargs` holds nothing (docs/86): BUILD_MAP 0, the local, DICT_MERGE - elide
        empty dict allocation and pass `Null` (or forward unmutated spliced `BuildDict` as `VirtualDict`).
        """

        scopes = self._scopes
        frames = self._frames
        graph = self._graph
        if not self._policy.speculates or instr.oparg != 0:
            return False
        site = scopes.site(instr)
        if site is None or site[1] + 3 >= len(site[0].instrs):
            return False
        load, merge, call = site[0].instrs[site[1] + 1:site[1] + 4]
        if (
                load.opinfo.name not in ('LOAD_FAST', 'LOAD_FAST_BORROW') or
                (merge.opinfo.name, merge.oparg) != ('DICT_MERGE', 1) or
                call.opinfo.name != 'CALL_FUNCTION_EX'
        ):
            return False

        st = frames.state
        state = frames.frame_state(instr)
        if scopes.inline is not None:
            cur = st.locals[load.oparg]
            if isinstance(cur, BuildDict) and cur in self._inlining_state.fresh_varkw_dicts:
                st.stack.append(Entry(graph.emit(VirtualDict(args=list(cur.args)))))
                scopes.take(load)
                scopes.take(merge)
                return True
            if not isinstance(cur, VirtualEmptyDict):
                return False
        else:
            code = scopes.code
            if not (code.co_flags & _CO_VARKEYWORDS):
                return False
            varkw_idx = code.co_argcount + code.co_kwonlyargcount + bool(code.co_flags & _CO_VARARGS)
            if load.oparg != varkw_idx:
                return False
            seen_kw = scopes.profile.read(EmptyDicts, merge.offset)
            if seen_kw is not None and (seen_kw & 2):
                return False

        self._locals.load_fast(load.oparg, borrow=True, instr=instr)
        entry = st.stack.pop()
        if entry.value.rep is not Rep.REF or entry.local is not None or isinstance(entry.value, VirtualTuple):
            return False
        if not isinstance(entry.value, VirtualEmptyDict):
            graph.emit(GuardEmptyDict(args=[entry.value], state=state))
        st.stack.append(Entry(graph.emit(Null())))
        scopes.take(load)
        scopes.take(merge)
        return True

    def dict_merge(self, instr: DecodedInstr) -> bool:
        st = self._frames.state
        if len(st.stack) < 2:
            return False
        if isinstance(st.stack[-1].value, VirtualEmptyDict):
            st.stack.pop()
            return True
        if (
                st.stack[-2].owned and
                isinstance(st.stack[-2].value, BuildEmptyDict) and
                st.stack[-1].owned and
                isinstance(st.stack[-1].value, BuildDict) and
                (nxt_dm := self._scopes.next_in_block(instr)) is not None and
                nxt_dm.opinfo.name == 'CALL_FUNCTION_EX' and
                _build_dict_has_unique_str_keys(st.stack[-1].value)
        ):
            src_e = st.stack.pop()
            dst_e = st.stack.pop()
            self._graph.emit(Close(args=[dst_e.value]))
            st.stack.append(src_e)
            return True
        return False

    # container building

    def _try_empty_container_cmp(self, instr: DecodedInstr, opname: str) -> bool:
        scopes = self._scopes
        policy = self._policy
        frames = self._frames
        st = frames.state
        despec = scopes.despecialized
        if (
                instr.oparg != 0 or
                len(st.stack) < 1 or
                policy.observed or
                not policy.speculates or
                policy.is_recording or
                instr.offset in despec
        ):
            return False

        nxt = scopes.next_in_block(instr)
        if (
                nxt is None or
                nxt.opinfo.name != 'COMPARE_OP' or
                (cmp_cond := _COMPARE.get(nxt.oparg >> 5)) not in ('eq', 'ne') or
                nxt.offset in despec
        ):
            return False

        lhs = st.stack[-1]
        if not is_plain_ref_entry(lhs):
            return False

        prof_cmp = scopes.profile.operand_types(nxt.offset) or (None, None)
        lhs_t = frames.taken_for(lhs, prof_cmp[0])
        if lhs_t is not None and not ArithLifter.is_poly_eq_safe_cls(lhs_t):
            return False

        state = frames.frame_state(instr)
        res = self._graph.emit(PolyEq(
            mode='empty_list' if opname == 'BUILD_LIST' else 'empty_dict',
            negate=cmp_cond == 'ne',
            args=[lhs.value],
            state=state,
        ))
        st.stack[-1] = Entry(res)
        if lhs.owned:
            self._effects.release(nxt, [lhs.value])
        scopes.take(nxt)
        return True

    def _build_small_seq(self, instr: DecodedInstr, opname: str) -> bool:
        scopes = self._scopes
        frames = self._frames
        graph = self._graph
        st = frames.state
        n = instr.oparg
        if n > 8 or len(st.stack) < n:
            return False

        want_bl_state = False
        if opname == 'BUILD_LIST' and not self._policy.observed and scopes.inline is None:
            site = scopes.site(instr)
            if site is not None and any(
                    bi.opinfo.name == 'CALL_INTRINSIC_1' and bi.oparg == _LIST_TO_TUPLE
                    for bi in site[0].instrs[site[1] + 1:]
            ):
                want_bl_state = True

        if n == 0:
            bl_state = frames.frame_state(instr) if want_bl_state else None
            made = graph.emit(BuildList(args=[], owned=(), state=bl_state))
            st.stack.append(Entry(made, owned=True))
            return True

        taken = [frames.boxed(e) for e in st.stack[len(st.stack) - n:]]
        st.stack[len(st.stack) - n:] = taken
        bl_state = frames.frame_state(instr) if want_bl_state else None
        del st.stack[len(st.stack) - n:]
        op_cls = BuildTuple if opname == 'BUILD_TUPLE' else BuildList
        made = graph.emit(op_cls(
            args=[e.value for e in taken],
            owned=tuple(e.owned for e in taken),
            state=bl_state,
        ))
        st.stack.append(Entry(made, owned=True))
        return True

    def make_container_fallback(self, instr: DecodedInstr) -> bool:
        scopes = self._scopes
        if scopes.inline is None or not self._policy.can_call_out(instr):
            return False
        shape = next((i for i in instr.opinfo.recipe if isinstance(i, BuildContainer)), None)
        if shape is None:
            return False
        frames = self._frames
        effects = self._effects
        st = frames.state
        n_in = instr.opinfo.pops(instr.oparg)
        if len(st.stack) < n_in:
            return False

        effects.call_out()
        taken = st.stack[len(st.stack) - n_in:]
        then = scopes.after(instr)
        made = self._graph.emit(MakeContainer(
            args=[e.value for e in taken],
            instr=instr,
            shim=shape.shim,
            state=frames.frame_state(instr, next_instr=then),
        ))
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(made, owned=True))
        effects.release(instr, [e.value for e in taken if e.owned and e.value.rep is Rep.REF])
        effects.ran_python(then)
        return True

    def build_string(self, instr: DecodedInstr) -> bool:
        frames = self._frames
        st = frames.state
        n = instr.oparg
        if 2 <= n <= 16 and len(st.stack) >= n:
            pieces = st.stack[len(st.stack) - n:]
            if all(is_plain_ref_entry(e) and frames.known_type(e.value) is str for e in pieces):
                del st.stack[len(st.stack) - n:]
                res = self._graph.emit(StrConcat(args=[e.value for e in pieces], type=str))
                st.stack.append(Entry(res, owned=True))
                self._effects.release(instr, [e.value for e in pieces if e.owned])
                return True

        return self.make_container_fallback(instr)

    @staticmethod
    def _is_virtualizable_code(co: types.CodeType) -> bool:
        return is_plain_code(co) or (
            (co.co_flags & 0x2AF) == 0x23 and
            co.co_argcount == 1 and
            co.co_kwonlyargcount == 0 and
            not has_cellvars(co) and
            len(code_bytes(co)) >= 4
        )

    def _can_virtualize_closure_tuple(self, nxt: DecodedInstr) -> bool:
        scopes = self._scopes
        if scopes.inline is not None or not (scopes.code.co_flags & 0x0001):
            return False
        if nxt.opinfo.name != 'LOAD_CONST':
            return False
        co = scopes.code.co_consts[nxt.oparg]
        if type(co) is not types.CodeType or not self._is_virtualizable_code(co):
            return False
        site = scopes.site(nxt)
        if site is None or site[1] + 2 >= len(site[0].instrs):
            return False
        mk, sfa = site[0].instrs[site[1] + 1:site[1] + 3]
        return mk.opinfo.name == 'MAKE_FUNCTION' and (sfa.opinfo.name, sfa.oparg) == ('SET_FUNCTION_ATTRIBUTE', 8)

    def _can_virtualize_call_ex_args(self, nxt: DecodedInstr) -> bool:
        if nxt.opinfo.name != 'BUILD_MAP' or not self._frames.can_elide_empty_kwargs(nxt):
            return False
        site = self._scopes.site(nxt)
        if site is None or site[1] + 3 >= len(site[0].instrs):
            return False
        if self._scopes.inline is None:
            merge = site[0].instrs[site[1] + 2]
            seen_kw = self._scopes.profile.read(EmptyDicts, merge.offset)
            if seen_kw is not None and (seen_kw & 2):
                return False
        return True

    def build_tuple(self, instr: DecodedInstr) -> bool:
        graph = self._graph
        policy = self._policy
        if self._builtins.classes_asked_about(instr):
            return True

        st = self._frames.state
        n = instr.oparg
        if n == 0:
            st.stack.append(Entry(graph.emit(Const(obj=(), type=tuple))))
            return True

        if 1 <= n <= 8 and len(st.stack) >= n and not policy.observed and not policy.is_recording:
            nxt = self._scopes.next_in_block(instr)
            if (
                    nxt is not None and
                    (
                        (nxt.opinfo.name == 'BINARY_OP' and nxt.oparg == SUBSCR) or
                        nxt.opinfo.name == 'STORE_SUBSCR' or
                        (nxt.opinfo.name == 'UNPACK_SEQUENCE' and nxt.oparg == n) or
                        self._can_virtualize_call_ex_args(nxt) or
                        self._can_virtualize_closure_tuple(nxt)
                    )
            ):
                elems = st.stack[len(st.stack) - n:]
                if all(not e.owned and type(e.value) not in _VIRTUAL_STACK_OPS for e in elems):
                    del st.stack[len(st.stack) - n:]
                    st.stack.append(Entry(graph.emit(VirtualTuple(args=[e.value for e in elems]))))
                    return True

        if self._build_small_seq(instr, 'BUILD_TUPLE'):
            return True
        return self.make_container_fallback(instr)

    def build_list(self, instr: DecodedInstr) -> bool:
        if self._try_empty_container_cmp(instr, 'BUILD_LIST'):
            return True
        if self._build_small_seq(instr, 'BUILD_LIST'):
            return True
        return self.make_container_fallback(instr)

    def build_map(self, instr: DecodedInstr) -> bool:
        if self.no_keywords(instr):
            return True
        if self._try_empty_container_cmp(instr, 'BUILD_MAP'):
            return True

        frames = self._frames
        graph = self._graph
        st = frames.state
        n = instr.oparg
        if n == 0:
            st.stack.append(Entry(graph.emit(BuildEmptyDict()), owned=True))
            return True

        if 1 <= n <= 8 and len(st.stack) >= 2 * n:
            raw_kv = st.stack[len(st.stack) - 2 * n:]
            if all(type_in(frames.type_of(raw_kv[2 * ki]), (str, int, bytes, bool, type(None))) for ki in range(n)):
                taken_kv = [frames.boxed(e) for e in raw_kv]
                del st.stack[len(st.stack) - 2 * n:]
                made_bd = graph.emit(BuildDict(
                    args=[e.value for e in taken_kv],
                    owned=tuple(e.owned for e in taken_kv),
                ))
                st.stack.append(Entry(made_bd, owned=True))
                return True

        return self.make_container_fallback(instr)

    def build_set(self, instr: DecodedInstr) -> bool:
        if instr.oparg == 0 and not self._policy.observed:
            self._frames.state.stack.append(Entry(self._graph.emit(BuildEmptySet()), owned=True))
            return True
        return self.make_container_fallback(instr)

    def build_slice(self, instr: DecodedInstr) -> bool:
        scopes = self._scopes
        policy = self._policy
        frames = self._frames
        graph = self._graph
        coercer = self._coercer
        st = frames.state
        if (
                instr.oparg == 3 and
                len(st.stack) >= 4 and
                not policy.observed and
                scopes.inline is None and
                not policy.is_recording and
                instr.offset not in scopes.despecialized
        ):
            nxt = scopes.next_in_block(instr)
            if (
                    nxt is not None and
                    nxt.opinfo.name == 'BINARY_OP' and
                    nxt.oparg == SUBSCR and
                    nxt.offset not in scopes.despecialized
            ):
                container, start, stop, step = st.stack[-4], st.stack[-3], st.stack[-2], st.stack[-1]
                if is_plain_ref_entry(container):
                    prof_sub = scopes.profile.operand_types(nxt.offset) or (None, None)
                    c_cls = frames.taken_for(container, prof_sub[0])
                    start_none = isinstance(start.value, Const) and start.value.obj is None
                    stop_none = isinstance(stop.value, Const) and stop.value.obj is None
                    st_t = None if start_none else frames.taken_for(start, None)
                    sp_t = None if stop_none else frames.taken_for(stop, None)
                    step_t = frames.taken_for(step, None)
                    if (
                            c_cls is list and
                            (start_none or st_t is None or st_t is int) and
                            (stop_none or sp_t is None or sp_t is int) and
                            (step_t is None or step_t is int) and
                            (ver := _rt.type_version(list))
                    ):
                        state = frames.frame_state(instr)
                        if frames.type_of(container) is not list:
                            frames.guard_type(container.value, list, ver, state)
                        start_v = graph.emit(ConstInt(value=0)) if start_none else coercer.int_of(start, state)
                        stop_v = graph.emit(ConstInt(value=0)) if stop_none else coercer.int_of(stop, state)
                        step_v = coercer.int_of(step, state)
                        none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
                        res = graph.emit(ListSliceStep(
                            args=[container.value, start_v, stop_v, step_v],
                            none_mask=none_mask,
                            state=state,
                        ))
                        del st.stack[-4:]
                        st.stack.append(Entry(res, owned=True))
                        if container.owned:
                            self._effects.release(nxt, [container.value])
                        if not start_none:
                            coercer.release_number(start)
                        if not stop_none:
                            coercer.release_number(stop)
                        coercer.release_number(step)
                        scopes.take(nxt)
                        return True

        return self.make_container_fallback(instr)

    # small single-opcode helpers

    def copy_slot(self, instr: DecodedInstr) -> None:
        frames = self._frames
        st = frames.state
        arg = instr.oparg
        entry = st.stack[-arg]
        nxt = self._scopes.next_in_block(instr)
        value_only = nxt is not None and nxt.opinfo.name == 'COMPARE_OP' and (nxt.oparg >> 5) in _COMPARE
        if entry.value.rep is Rep.BOOL or (entry.value.rep in NUMBERS and entry.local is None and value_only):
            st.stack.append(Entry(entry.value))
        else:
            st.stack[-arg] = entry = frames.boxed(entry)
            st.stack.append(Entry(frames.owned(Entry(entry.value, owned=False)), owned=True))

    def make_function(self, instr: DecodedInstr) -> None:
        st = self._frames.state
        policy = self._policy
        code_entry = st.stack[-1] if st.stack else None
        code_top = code_entry.value if code_entry is not None else None
        if (
                self._scopes.inline is None and
                not policy.observed and
                not policy.is_recording and
                bool(self._scopes.code.co_flags & 0x0001) and
                code_entry is not None and
                not code_entry.owned and
                isinstance(code_top, Const) and
                type(code_top.obj) is types.CodeType and
                self._is_virtualizable_code(code_top.obj)
        ):
            co = code_top.obj
            st.stack.pop()
            vf = self._graph.emit(VirtualFunc(args=[code_top]))
            st.stack.append(Entry(vf, owned=False))
            if is_plain_code(co):
                self._inlining_state.local_funcs[vf] = (co, None)
            else:
                self._inlining_state.local_genexprs[vf] = (co, None)
            return

        self._leaves.as_itself(instr)
        if (
                self._scopes.inline is None and
                isinstance(code_top, Const) and
                type(code_top.obj) is types.CodeType and
                st.stack
        ):
            fn_val = st.stack[-1].value
            co = code_top.obj
            if is_plain_code(co):
                self._inlining_state.local_funcs[fn_val] = (co, None)
            elif (
                    (co.co_flags & 0x2AF) == 0x23 and
                    co.co_argcount == 1 and
                    co.co_kwonlyargcount == 0 and
                    not has_cellvars(co) and
                    len(code_bytes(co)) >= 4
            ):
                self._inlining_state.local_genexprs[fn_val] = (co, None)

    def unary_not(self, instr: DecodedInstr) -> bool:
        st = self._frames.state
        top_v = st.stack[-1].value
        if top_v.rep is not Rep.BOOL:
            return False
        if isinstance(top_v, ConstBool):
            st.stack[-1] = Entry(self._graph.emit(ConstBool(value=not top_v.value)))
        else:
            st.stack[-1] = Entry(self._graph.emit(BoolNot(args=[top_v])))
        return True

    def list_to_tuple(self, instr: DecodedInstr) -> bool:
        """CALL_INTRINSIC_1 6 (INTRINSIC_LIST_TO_TUPLE): exact `list` -> `ListToTuple`."""

        frames = self._frames
        st = frames.state
        if self._policy.observed or not st.stack:
            return False
        top = st.stack[-1]
        if not is_plain_ref_entry(top):
            return False
        v = top.value
        state = frames.frame_state(instr)
        if frames.type_of(top) is not list:
            ver = _rt.type_version(list)
            if not ver:
                return False
            frames.guard_type(v, list, ver, state)
        res = self._graph.emit(ListToTuple(args=[v], state=state))
        st.stack.pop()
        st.stack.append(Entry(res, owned=True))
        if top.owned:
            self._effects.release(instr, [v])
        return True

    def unary_negative(self, instr: DecodedInstr) -> bool:
        scopes = self._scopes
        frames = self._frames
        graph = self._graph
        coercer = self._coercer
        st = frames.state
        top = st.stack[-1]
        profiled = scopes.profile.operand_types(instr.offset) or (None,)
        lt = frames.taken_for(top, profiled[0])
        state = frames.frame_state(instr)
        if lt is int:
            force_big = instr.offset in scopes.big_ints or scopes.profile.operand_big_int(instr.offset)
            if (
                    not force_big and
                    not ArithLifter.is_big_int_val(top.value) and
                    ArithLifter.is_compact_entry(top, st)
            ):
                zero = graph.emit(ConstInt(value=0))
                res = graph.emit(IntBinary(op='sub', args=[zero, coercer.int_of(top, state)], state=state))
                st.stack.pop()
                coercer.release_number(top)
                st.stack.append(Entry(res))
                return True

            if type(top.value) not in _VIRTUAL_STACK_OPS:
                tb = frames.boxed(top)
                res_u = graph.emit(IntUnary(op='neg', args=[tb.value], state=state))
                st.stack.pop()
                coercer.release_number(tb)
                st.stack.append(Entry(res_u, owned=True))
                return True

        if lt is float:
            res_f = graph.emit(FloatNeg(args=[coercer.float_of(top, lt, state)]))
            st.stack.pop()
            coercer.release_number(top)
            st.stack.append(Entry(res_f))
            return True

        return False

    def unary_invert(self, instr: DecodedInstr) -> bool:
        scopes = self._scopes
        frames = self._frames
        graph = self._graph
        coercer = self._coercer
        st = frames.state
        top = st.stack[-1]
        profiled = scopes.profile.operand_types(instr.offset) or (None,)
        lt = frames.taken_for(top, profiled[0])
        if lt is not int:
            return False

        state = frames.frame_state(instr)
        force_big = instr.offset in scopes.big_ints or scopes.profile.operand_big_int(instr.offset)
        if not force_big and not ArithLifter.is_big_int_val(top.value):
            neg1 = graph.emit(ConstInt(value=-1))
            res = graph.emit(IntBinary(op='xor', args=[coercer.int_of(top, state), neg1], state=state))
            st.stack.pop()
            coercer.release_number(top)
            st.stack.append(Entry(res))
            return True

        if type(top.value) not in _VIRTUAL_STACK_OPS:
            tb = frames.boxed(top)
            res_u = graph.emit(IntUnary(op='invert', args=[tb.value], state=state))
            st.stack.pop()
            coercer.release_number(tb)
            st.stack.append(Entry(res_u, owned=True))
            return True

        return False

    def end_send(self, instr: DecodedInstr) -> bool:
        """END_SEND (receiver, index_or_null, value -- value): close the finished sub-iterator and keep value on top."""

        st = self._frames.state
        if len(st.stack) < 3:
            return False
        recv = st.stack[-3]
        if recv.value.rep is not Rep.REF or recv.local is not None:
            return False
        val = st.stack.pop()
        st.stack.pop()
        st.stack.pop()
        st.stack.append(val)
        if recv.owned:
            self._effects.release(instr, [recv.value])
        return True

    def set_func_attr(self, instr: DecodedInstr) -> bool:
        """SET_FUNCTION_ATTRIBUTE (attr, func -- func): pure C install of closure/defaults/kwdefaults/annotations."""

        frames = self._frames
        ist = self._inlining_state
        st = frames.state
        if len(st.stack) < 2:
            return False
        func = st.stack[-1]
        if func.value.rep is not Rep.REF or func.local is not None:
            return False
        orig_attr = st.stack[-2].value
        if isinstance(func.value, VirtualFunc):
            old_vf = func.value
            if (
                    instr.oparg == 8 and
                    len(old_vf.args) == 1 and
                    isinstance(orig_attr, VirtualTuple) and
                    all(a.rep is Rep.REF and type(a) not in _VIRTUAL_STACK_OPS for a in orig_attr.args)
            ):
                new_vf = self._graph.emit(VirtualFunc(args=[old_vf.args[0], *orig_attr.args]))
                if old_vf in ist.local_funcs:
                    co_f = ist.local_funcs.pop(old_vf)[0]
                    ist.local_funcs[new_vf] = (co_f, tuple(orig_attr.args))
                if old_vf in ist.local_genexprs:
                    co_g = ist.local_genexprs.pop(old_vf)[0]
                    ist.local_genexprs[new_vf] = (co_g, tuple(orig_attr.args))
                del st.stack[-2:]
                st.stack.append(Entry(new_vf, owned=False))
                return True

            func = frames.boxed(func)
            st.stack[-1] = func
            if old_vf in ist.local_funcs:
                co_f = ist.local_funcs.pop(old_vf)[0]
                if instr.oparg == 8 and isinstance(orig_attr, (VirtualTuple, BuildTuple)):
                    ist.local_funcs[func.value] = (co_f, None)
            if old_vf in ist.local_genexprs:
                co_g = ist.local_genexprs.pop(old_vf)[0]
                if instr.oparg == 8 and isinstance(orig_attr, (VirtualTuple, BuildTuple)):
                    ist.local_genexprs[func.value] = (co_g, None)

        attr = frames.boxed(st.stack[-2])
        self._graph.emit(SetFuncAttr(
            args=[func.value, attr.value],
            oparg=instr.oparg,
            owned=attr.owned,
        ))
        if func.value in ist.local_funcs:
            if instr.oparg == 8 and isinstance(orig_attr, (VirtualTuple, BuildTuple)):
                ist.local_funcs[func.value] = (ist.local_funcs[func.value][0], tuple(orig_attr.args))
            else:
                del ist.local_funcs[func.value]

        if func.value in ist.local_genexprs:
            if instr.oparg == 8 and isinstance(orig_attr, (VirtualTuple, BuildTuple)):
                lgen = ist.local_genexprs
                lgen[func.value] = (lgen[func.value][0], tuple(orig_attr.args))
            else:
                del ist.local_genexprs[func.value]

        del st.stack[-2:]
        st.stack.append(func)
        return True

    def format_str_noop(self, instr: DecodedInstr) -> bool:
        """FORMAT_SIMPLE / CONVERT_VALUE 1 (`!s`) on an exact `str` is a pure identity no-op."""

        frames = self._frames
        top = frames.state.stack[-1]
        if not is_plain_ref_entry(top):
            return False

        v = top.value
        if frames.known_type(v) is str:
            return True
        seen = self._scopes.profile.operand_types(instr.offset)
        if seen and seen[0] is str and (version := _rt.type_version(str)):
            frames.guard_type(v, str, version, frames.frame_state(instr))
            return True

        return False

    def format_int(self, instr: DecodedInstr) -> bool:
        """FORMAT_SIMPLE / CONVERT_VALUE 1 (`!s`) on an exact `int` -> pure `IntToStr` (no frame sync, frameless)."""

        frames = self._frames
        graph = self._graph
        st = frames.state
        top = st.stack[-1]
        v = top.value
        if v.rep is Rep.INT:
            res = graph.emit(IntToStr(args=[v]))
            st.stack.pop()
            self._coercer.release_number(top)
            st.stack.append(Entry(res, owned=True))
            return True

        if not is_plain_ref_entry(top):
            return False

        if frames.known_type(v) is not int:
            seen = self._scopes.profile.operand_types(instr.offset)
            if not (seen and seen[0] is int and (version := _rt.type_version(int))):
                return False
            frames.guard_type(v, int, version, frames.frame_state(instr))

        res = graph.emit(IntToStr(args=[v]))
        st.stack[-1] = Entry(res, owned=True)
        if top.owned:
            self._effects.release(instr, [v])
        return True

    def _is_exact_type(self, entry: Entry) -> type | None:
        v = entry.value
        if v.rep is Rep.INT:
            return int
        if v.rep is Rep.FLOAT:
            return float
        if v.rep is Rep.BOOL:
            return bool
        if isinstance(v, VirtualTuple):
            return tuple
        if isinstance(v, VirtualEmptyDict):
            return dict
        return self._frames.known_type(v)

    @staticmethod
    def _types_disjoint(
            lt: type | None,
            rt: type | None,
            lv: Value,
            rv: Value,
            *,
            include_object_const: bool,
    ) -> bool:
        if lt is not None and rt is not None and lt is not rt:
            return True
        if (type_in(lt, IMMUTABLE_TYPES) or lt is object) and isinstance(rv, Const) and type(rv.obj) is not lt:
            return True
        if (type_in(rt, IMMUTABLE_TYPES) or rt is object) and isinstance(lv, Const) and type(lv.obj) is not rt:
            return True
        if include_object_const:
            if lt is not None and lt is not object and isinstance(rv, Const) and type(rv.obj) is object:
                return True
            if rt is not None and rt is not object and isinstance(lv, Const) and type(lv.obj) is object:
                return True
        return False

    def is_op(self, instr: DecodedInstr) -> bool:
        """IS_OP of two references: which objects they are, compared; then each given up as the instruction does."""

        frames = self._frames
        graph = self._graph
        effects = self._effects
        st = frames.state
        left, right = st.stack[-2], st.stack[-1]

        pre_disjoint = self._types_disjoint(
            self._is_exact_type(left),
            self._is_exact_type(right),
            left.value,
            right.value,
            include_object_const=False,
        )
        if (
                pre_disjoint and
                (
                    left.value.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL) or
                    right.value.rep in (Rep.INT, Rep.FLOAT, Rep.BOOL)
                ) and
                type(left.value) not in _VIRTUAL_CONTAINER_OPS and
                type(right.value) not in _VIRTUAL_CONTAINER_OPS
        ):
            del st.stack[-2:]
            flag = graph.emit(ConstBool(value=bool(instr.oparg & 1)))
            st.stack.append(Entry(flag))
            rels = [entry.value for entry in (left, right) if entry.owned and entry.value.rep is Rep.REF]
            if rels:
                effects.release(instr, rels)
            return True

        if left.value.rep is Rep.BOOL or type(left.value) in _VIRTUAL_CONTAINER_OPS:
            left = frames.boxed(left)
        if right.value.rep is Rep.BOOL or type(right.value) in _VIRTUAL_CONTAINER_OPS:
            right = frames.boxed(right)
        if left.value.rep is not Rep.REF or right.value.rep is not Rep.REF:
            return False

        del st.stack[-2:]
        disjoint = self._types_disjoint(
            frames.known_type(left.value),
            frames.known_type(right.value),
            left.value,
            right.value,
            include_object_const=True,
        )
        if isinstance(left.value, Const) and isinstance(right.value, Const):
            flag = graph.emit(ConstBool(
                value=(left.value.obj is right.value.obj) ^ bool(instr.oparg & 1),
            ))
        elif disjoint:
            flag = graph.emit(ConstBool(value=bool(instr.oparg & 1)))
        else:
            flag = graph.emit(IsSame(args=[left.value, right.value]))
            if instr.oparg & 1:
                flag = graph.emit(BoolNot(args=[flag]))

        st.stack.append(Entry(flag))
        effects.release(instr, [entry.value for entry in (left, right) if entry.owned])
        return True

    def to_bool(self, instr: DecodedInstr) -> bool:
        """TO_BOOL of what is a bool already (TO_BOOL_BOOL): known to be one, or seen to be and asked."""

        frames = self._frames
        graph = self._graph
        st = frames.state
        top = st.stack[-1]
        if isinstance(top.value, Const) and type(top.value.obj) is bool:
            st.stack[-1] = Entry(graph.emit(ConstBool(value=top.value.obj)))
            return True

        if frames.type_of(top) is bool:
            return True
        if is_truthy_or_none(top.value):
            flag = graph.emit(BoolNot(args=[graph.emit(IsNone(args=[top.value]))]))
            st.stack[-1] = Entry(flag)
            if top.owned:
                self._effects.release(instr, [top.value])
            return True

        seen = self._scopes.profile.operand_types(instr.offset)
        if not seen or seen[0] is not bool or top.value.rep is not Rep.REF or top.local is not None:
            return False
        flag = graph.emit(BoolOf(args=[top.value], state=frames.frame_state(instr)))
        st.stack[-1] = Entry(flag)
        return True
