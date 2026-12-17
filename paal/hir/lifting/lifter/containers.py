"""Container building and small single-opcode lifting helpers."""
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
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstInt
from ...ir.ops import FloatNeg
from ...ir.ops import GuardEmptyDict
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
from ...ir.ops import SetFuncAttr
from ...ir.ops import StrConcat
from ...ir.ops import VirtualDict
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.values import Value
from ...profiling.kinds.empty_dicts import EmptyDicts
from ..builtins import SUBSCR
from ..calls import is_truthy_or_none
from ..tracking import IMMUTABLE_TYPES
from ..tracking import NUMBERS
from ..tracking import SAFE
from ..tracking import Entry
from .constants import _CO_VARARGS
from .constants import _CO_VARKEYWORDS
from .constants import _COMPARE
from .constants import _LIST_TO_TUPLE
from .constants import _VIRTUAL_CONTAINER_OPS
from .constants import _VIRTUAL_STACK_OPS
from .constants import _build_dict_has_unique_str_keys
from .constants import is_plain_ref_entry


if ta.TYPE_CHECKING:
    from .core import Lifter


##


class ContainerAndOpLifter:
    """Lifts container construction, unary/format/is/bool ops, and function setup for `Lifter`."""

    def __init__(self, lifter: Lifter) -> None:
        super().__init__()
        self._lf = lifter

    # kwargs elision & DICT_MERGE

    def can_elide_empty_kwargs(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        if not lf._speculates or instr.oparg != 0:  # noqa: SLF001
            return False
        if lf._inline is None and instr.offset in lf._despecialized:  # noqa: SLF001
            return False
        site = lf._site(instr)  # noqa: SLF001
        if site is None or site[1] + 3 >= len(site[0].instrs):
            return False
        load, merge, call = site[0].instrs[site[1] + 1:site[1] + 4]
        if (
                load.opinfo.name not in ('LOAD_FAST', 'LOAD_FAST_BORROW') or
                (merge.opinfo.name, merge.oparg) != ('DICT_MERGE', 1) or
                call.opinfo.name != 'CALL_FUNCTION_EX'
        ):
            return False

        lv = lf._state.locals[load.oparg]  # noqa: SLF001
        if lf._inline is not None:  # noqa: SLF001
            return isinstance(lv, VirtualEmptyDict) or (isinstance(lv, BuildDict) and lv in lf.fresh_varkw_dicts)
        if not (lf._code.co_flags & _CO_VARKEYWORDS):  # noqa: SLF001
            return False
        varkw_idx = lf.code.co_argcount + lf.code.co_kwonlyargcount + bool(lf.code.co_flags & _CO_VARARGS)
        return (
            load.oparg == varkw_idx and
            (
                lv is None or
                lv is SAFE or
                (
                    isinstance(lv, Value) and
                    lv.rep is Rep.REF and
                    not isinstance(lv, VirtualTuple)
                )
            )
        )

    def no_keywords(self, instr: DecodedInstr) -> bool:
        """
        `f(*args, **kwargs)` where `kwargs` holds nothing (docs/86): BUILD_MAP 0, the local, DICT_MERGE - a dict
        made and the local's keys copied into it, for CALL_FUNCTION_EX to take apart again. Where the local is
        an empty dict - no keyword was given: a wrapper's usual call - nothing is made: the three are a guard
        that it is, and the call's keywords are none at all, which is what an empty dict says to whatever is
        called. A local that does hold something leaves, and the interpreter makes the dict.
        """

        lf = self._lf
        if not lf._speculates or instr.oparg != 0:  # noqa: SLF001
            return False
        site = lf._site(instr)  # noqa: SLF001
        if site is None or site[1] + 3 >= len(site[0].instrs):
            return False  # (not three more instructions of this block)
        load, merge, call = site[0].instrs[site[1] + 1:site[1] + 4]
        if (
                load.opinfo.name not in ('LOAD_FAST', 'LOAD_FAST_BORROW') or
                (merge.opinfo.name, merge.oparg) != ('DICT_MERGE', 1) or
                call.opinfo.name != 'CALL_FUNCTION_EX'
        ):
            return False

        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        state = lf._frame_state(instr)  # noqa: SLF001
        if lf._inline is not None:  # noqa: SLF001
            cur = st.locals[load.oparg]
            if isinstance(cur, BuildDict) and cur in lf.fresh_varkw_dicts:
                # Unmutated spliced `**kwargs` `BuildDict` forwarded directly into `CALL_FUNCTION_EX`:
                # push a `VirtualDict` snapshot of its `(k, v)` pairs so `call_ex` can splice directly (or
                # materialize an exact fresh copy if the callee is not spliced).
                st.stack.append(Entry(lf._emit(ar.alloc(VirtualDict, args=list(cur.args)))))  # noqa: SLF001
                lf.take(load)
                lf.take(merge)
                return True
            if not isinstance(cur, VirtualEmptyDict):
                return False
        else:
            if not (lf._code.co_flags & _CO_VARKEYWORDS):  # noqa: SLF001
                return False
            varkw_idx = lf.code.co_argcount + lf.code.co_kwonlyargcount + bool(lf.code.co_flags & _CO_VARARGS)
            if load.oparg != varkw_idx:
                return False
            seen_kw = lf._profile.read(EmptyDicts, merge.offset)  # noqa: SLF001
            if seen_kw is not None and (seen_kw & 2):
                return False

        lf._load_fast(load.oparg, borrow=True, instr=instr)  # noqa: SLF001
        entry = st.stack.pop()
        if entry.value.rep is not Rep.REF or entry.local is not None or isinstance(entry.value, VirtualTuple):
            return False
        if not isinstance(entry.value, VirtualEmptyDict):
            lf._emit(ar.alloc(GuardEmptyDict, args=[entry.value], state=state))  # noqa: SLF001
        st.stack.append(Entry(lf._emit(ar.alloc(Null))))  # noqa: SLF001
        lf.take(load)
        lf.take(merge)
        return True

    def dict_merge(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        st = lf._state  # noqa: SLF001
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
                (nxt_dm := lf.next_in_block(instr)) is not None and
                nxt_dm.opinfo.name == 'CALL_FUNCTION_EX' and
                _build_dict_has_unique_str_keys(st.stack[-1].value)
        ):
            src_e = st.stack.pop()
            dst_e = st.stack.pop()
            lf._emit(lf._arena.alloc(Close, args=[dst_e.value]))  # noqa: SLF001
            st.stack.append(src_e)
            return True
        return False

    # container building

    def _try_empty_container_cmp(self, instr: DecodedInstr, opname: str) -> bool:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        despec = lf._callee_despecialized if lf._inline is not None else lf._despecialized  # noqa: SLF001
        if (
                instr.oparg != 0 or
                len(st.stack) < 1 or
                lf._observed or  # noqa: SLF001
                not lf._speculates or  # noqa: SLF001
                lf._recorder is not None or  # noqa: SLF001
                instr.offset in despec
        ):
            return False

        nxt = lf.next_in_block(instr)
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

        prof_cmp = lf._profile.operand_types(nxt.offset) or (None, None)  # noqa: SLF001
        lhs_t = lf._guess(lhs, prof_cmp[0])  # noqa: SLF001
        if lhs_t is not None and not lf._arith.is_poly_eq_safe_cls(lhs_t):  # noqa: SLF001
            return False

        state = lf._frame_state(instr)  # noqa: SLF001
        res = lf._emit(lf._arena.alloc(  # noqa: SLF001
            PolyEq,
            mode='empty_list' if opname == 'BUILD_LIST' else 'empty_dict',
            negate=cmp_cond == 'ne',
            args=[lhs.value],
            state=state,
        ))
        st.stack[-1] = Entry(res)
        if lhs.owned:
            lf._release(nxt, [lhs.value])  # noqa: SLF001
        lf.take(nxt)
        return True

    def _build_small_seq(self, instr: DecodedInstr, opname: str) -> bool:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        n = instr.oparg
        if n > 8 or len(st.stack) < n:
            return False

        want_bl_state = False
        if opname == 'BUILD_LIST' and not lf._observed and lf._inline is None:  # noqa: SLF001
            site = lf._site(instr)  # noqa: SLF001
            if site is not None and any(
                    bi.opinfo.name == 'CALL_INTRINSIC_1' and bi.oparg == _LIST_TO_TUPLE
                    for bi in site[0].instrs[site[1] + 1:]
            ):
                want_bl_state = True

        if n == 0:
            bl_state = lf._frame_state(instr) if want_bl_state else None  # noqa: SLF001
            made = lf._emit(lf._arena.alloc(BuildList, args=[], owned=(), state=bl_state))  # noqa: SLF001
            st.stack.append(Entry(made, owned=True))
            return True

        taken = [lf._boxed(e) for e in st.stack[len(st.stack) - n:]]  # noqa: SLF001
        st.stack[len(st.stack) - n:] = taken
        bl_state = lf._frame_state(instr) if want_bl_state else None  # noqa: SLF001
        del st.stack[len(st.stack) - n:]
        op_cls = BuildTuple if opname == 'BUILD_TUPLE' else BuildList
        made = lf._emit(op_cls(  # noqa: SLF001
            args=[e.value for e in taken],
            owned=tuple(e.owned for e in taken),
            state=bl_state,
        ))
        st.stack.append(Entry(made, owned=True))
        return True

    def make_container_fallback(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        if lf._inline is None or not lf.can_call_out(instr):  # noqa: SLF001
            return False
        shape = next((i for i in instr.opinfo.recipe if isinstance(i, BuildContainer)), None)
        if shape is None:
            return False
        st = lf._state  # noqa: SLF001
        n_in = instr.opinfo.pops(instr.oparg)
        if len(st.stack) < n_in:
            return False
        lf.call_out()
        taken = st.stack[len(st.stack) - n_in:]
        then = lf._after(instr)  # noqa: SLF001
        made = lf._emit(lf._arena.alloc(  # noqa: SLF001
            MakeContainer,
            args=[e.value for e in taken],
            instr=instr,
            shim=shape.shim,
            state=lf._frame_state(instr, next_instr=then),  # noqa: SLF001
        ))
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(made, owned=True))
        lf._release(instr, [e.value for e in taken if e.owned and e.value.rep is Rep.REF])  # noqa: SLF001
        lf.ran_python(then)
        return True

    def build_string(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        n = instr.oparg
        if 2 <= n <= 16 and len(st.stack) >= n:
            pieces = st.stack[len(st.stack) - n:]
            if all(is_plain_ref_entry(e) and lf.known_type(e.value) is str for e in pieces):
                del st.stack[len(st.stack) - n:]
                res = lf._emit(lf._arena.alloc(StrConcat, args=[e.value for e in pieces], type=str))  # noqa: SLF001
                st.stack.append(Entry(res, owned=True))
                lf._release(instr, [e.value for e in pieces if e.owned])  # noqa: SLF001
                return True

        return self.make_container_fallback(instr)

    def build_tuple(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        if lf._builtins.classes_asked_about(instr):  # noqa: SLF001
            return True

        st = lf._state  # noqa: SLF001
        n = instr.oparg
        if n == 0:
            st.stack.append(Entry(lf._emit(lf._arena.alloc(Const, obj=(), type=tuple))))  # noqa: SLF001
            return True

        if 1 <= n <= 8 and len(st.stack) >= n and not lf._observed and lf._recorder is None:  # noqa: SLF001
            nxt = lf.next_in_block(instr)
            if (
                    nxt is not None and
                    (
                        (nxt.opinfo.name == 'BINARY_OP' and nxt.oparg == SUBSCR) or
                        nxt.opinfo.name == 'STORE_SUBSCR' or
                        (nxt.opinfo.name == 'UNPACK_SEQUENCE' and nxt.oparg == n)
                    )
            ):
                elems = st.stack[len(st.stack) - n:]
                if all(not e.owned and type(e.value) not in _VIRTUAL_STACK_OPS for e in elems):
                    del st.stack[len(st.stack) - n:]
                    st.stack.append(Entry(lf.emit(lf.arena.alloc(VirtualTuple, args=[e.value for e in elems]))))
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
        lf = self._lf
        if self.no_keywords(instr):
            return True
        if self._try_empty_container_cmp(instr, 'BUILD_MAP'):
            return True

        st = lf._state  # noqa: SLF001
        n = instr.oparg
        if n == 0:
            st.stack.append(Entry(lf._emit(lf._arena.alloc(BuildEmptyDict)), owned=True))  # noqa: SLF001
            return True

        if 1 <= n <= 8 and len(st.stack) >= 2 * n:
            raw_kv = st.stack[len(st.stack) - 2 * n:]
            if all(lf.type_of(raw_kv[2 * ki]) in (str, int, bytes, bool, type(None)) for ki in range(n)):
                taken_kv = [lf._boxed(e) for e in raw_kv]  # noqa: SLF001
                del st.stack[len(st.stack) - 2 * n:]
                made_bd = lf._emit(lf._arena.alloc(  # noqa: SLF001
                    BuildDict,
                    args=[e.value for e in taken_kv],
                    owned=tuple(e.owned for e in taken_kv),
                ))
                st.stack.append(Entry(made_bd, owned=True))
                return True

        return self.make_container_fallback(instr)

    def build_set(self, instr: DecodedInstr) -> bool:
        return self.make_container_fallback(instr)

    def build_slice(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        if (
                instr.oparg == 3 and
                len(st.stack) >= 4 and
                not lf._observed and  # noqa: SLF001
                lf._inline is None and  # noqa: SLF001
                lf._recorder is None and  # noqa: SLF001
                instr.offset not in lf._despecialized  # noqa: SLF001
        ):
            nxt = lf.next_in_block(instr)
            if (
                    nxt is not None and
                    nxt.opinfo.name == 'BINARY_OP' and
                    nxt.oparg == SUBSCR and
                    nxt.offset not in lf._despecialized  # noqa: SLF001
            ):
                container, start, stop, step = st.stack[-4], st.stack[-3], st.stack[-2], st.stack[-1]
                if is_plain_ref_entry(container):
                    prof_sub = lf._profile.operand_types(nxt.offset) or (None, None)  # noqa: SLF001
                    c_cls = lf._guess(container, prof_sub[0])  # noqa: SLF001
                    start_none = isinstance(start.value, Const) and start.value.obj is None
                    stop_none = isinstance(stop.value, Const) and stop.value.obj is None
                    st_t = None if start_none else lf._guess(start, None)  # noqa: SLF001
                    sp_t = None if stop_none else lf._guess(stop, None)  # noqa: SLF001
                    step_t = lf._guess(step, None)  # noqa: SLF001
                    if (
                            c_cls is list and
                            (start_none or st_t in (None, int)) and
                            (stop_none or sp_t in (None, int)) and
                            step_t in (None, int) and
                            (ver := _rt.type_version(list))
                    ):
                        state = lf._frame_state(instr)  # noqa: SLF001
                        if lf._type_of(container) is not list:  # noqa: SLF001
                            lf._guard_type(container.value, list, ver, state)  # noqa: SLF001
                        start_v = lf.emit(ar.alloc(ConstInt, value=0)) if start_none else lf.int_of(start, state)
                        stop_v = lf.emit(ar.alloc(ConstInt, value=0)) if stop_none else lf.int_of(stop, state)
                        step_v = lf._int_of(step, state)  # noqa: SLF001
                        none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
                        res = lf._emit(ar.alloc(  # noqa: SLF001
                            ListSliceStep,
                            args=[container.value, start_v, stop_v, step_v],
                            none_mask=none_mask,
                            state=state,
                        ))
                        del st.stack[-4:]
                        st.stack.append(Entry(res, owned=True))
                        if container.owned:
                            lf._release(nxt, [container.value])  # noqa: SLF001
                        if not start_none:
                            lf._release_number(start)  # noqa: SLF001
                        if not stop_none:
                            lf._release_number(stop)  # noqa: SLF001
                        lf._release_number(step)  # noqa: SLF001
                        lf._taken.add((lf._code, nxt.offset))  # noqa: SLF001
                        return True

        return self.make_container_fallback(instr)

    # small single-opcode helpers

    def copy_slot(self, instr: DecodedInstr) -> None:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        arg = instr.oparg
        entry = st.stack[-arg]
        nxt = lf.next_in_block(instr)
        value_only = nxt is not None and nxt.opinfo.name == 'COMPARE_OP' and (nxt.oparg >> 5) in _COMPARE
        if entry.value.rep is Rep.BOOL or (entry.value.rep in NUMBERS and entry.local is None and value_only):
            st.stack.append(Entry(entry.value))
        else:
            # a second reference to one object: a number is made its object first
            st.stack[-arg] = entry = lf._boxed(entry)  # noqa: SLF001
            st.stack.append(Entry(lf._owned(Entry(entry.value, owned=False)), owned=True))  # noqa: SLF001

    def make_function(self, instr: DecodedInstr) -> None:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        code_top = st.stack[-1].value if st.stack else None
        lf._as_itself(instr)  # noqa: SLF001
        if (
                lf._inline is None and  # noqa: SLF001
                isinstance(code_top, Const) and
                type(code_top.obj) is types.CodeType and
                st.stack
        ):
            fn_val = st.stack[-1].value
            co = code_top.obj
            if lf._inliner.plain(co):  # noqa: SLF001
                lf._local_funcs[fn_val] = (co, None)  # noqa: SLF001
            elif (
                    (co.co_flags & 0x2AF) == 0x23 and  # CO_OPTIMIZED | CO_NEWLOCALS | CO_GENERATOR
                    co.co_argcount == 1 and
                    co.co_kwonlyargcount == 0 and
                    not has_cellvars(co) and
                    len(code_bytes(co)) >= 4
            ):
                lf._local_genexprs[fn_val] = (co, None)  # noqa: SLF001

    def unary_not(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        top_v = st.stack[-1].value
        if top_v.rep is not Rep.BOOL:
            return False
        if isinstance(top_v, ConstBool):
            st.stack[-1] = Entry(lf._emit(lf._arena.alloc(ConstBool, value=not top_v.value)))  # noqa: SLF001
        else:
            st.stack[-1] = Entry(lf._emit(lf._arena.alloc(BoolNot, args=[top_v])))  # noqa: SLF001
        return True

    def list_to_tuple(self, instr: DecodedInstr) -> bool:
        """CALL_INTRINSIC_1 6 (INTRINSIC_LIST_TO_TUPLE): exact `list` -> `ListToTuple`."""

        lf = self._lf
        st = lf._state  # noqa: SLF001
        if lf._observed or not st.stack:  # noqa: SLF001
            return False
        top = st.stack[-1]
        if not is_plain_ref_entry(top):
            return False
        v = top.value
        state = lf._frame_state(instr)  # noqa: SLF001
        if lf._type_of(top) is not list:  # noqa: SLF001
            ver = _rt.type_version(list)
            if not ver:
                return False
            lf._guard_type(v, list, ver, state)  # noqa: SLF001
        res = lf._emit(lf._arena.alloc(ListToTuple, args=[v], state=state))  # noqa: SLF001
        st.stack.pop()
        st.stack.append(Entry(res, owned=True))
        if top.owned:
            lf._release(instr, [v])  # noqa: SLF001
        return True

    def unary_negative(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        top = st.stack[-1]
        profiled = lf._profile.operand_types(instr.offset) or (None,)  # noqa: SLF001
        lt = lf._guess(top, profiled[0])  # noqa: SLF001
        state = lf._frame_state(instr)  # noqa: SLF001
        if lt is int:
            force_big = instr.offset in lf._big_ints or lf._profile.operand_big_int(instr.offset)  # noqa: SLF001
            if (
                    not force_big and
                    not lf._arith.is_big_int_val(top.value) and  # noqa: SLF001
                    lf._arith.is_compact_entry(top, st)  # noqa: SLF001
            ):
                zero = lf.emit(ar.alloc(ConstInt, value=0))
                res = lf.emit(ar.alloc(IntBinary, op='sub', args=[zero, lf.int_of(top, state)], state=state))
                st.stack.pop()
                lf._release_number(top)  # noqa: SLF001
                st.stack.append(Entry(res))
                return True

            if type(top.value) not in _VIRTUAL_STACK_OPS:
                tb = lf._boxed(top)  # noqa: SLF001
                res_u = lf._emit(ar.alloc(IntUnary, op='neg', args=[tb.value], state=state))  # noqa: SLF001
                st.stack.pop()
                lf._release_number(tb)  # noqa: SLF001
                st.stack.append(Entry(res_u, owned=True))
                return True

        if lt is float:
            res_f = lf._emit(ar.alloc(FloatNeg, args=[lf._float_of(top, lt, state)]))  # noqa: SLF001
            st.stack.pop()
            lf._release_number(top)  # noqa: SLF001
            st.stack.append(Entry(res_f))
            return True

        return False

    def unary_invert(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        top = st.stack[-1]
        profiled = lf._profile.operand_types(instr.offset) or (None,)  # noqa: SLF001
        lt = lf._guess(top, profiled[0])  # noqa: SLF001
        if lt is not int:
            return False
        state = lf._frame_state(instr)  # noqa: SLF001
        force_big = instr.offset in lf._big_ints or lf._profile.operand_big_int(instr.offset)  # noqa: SLF001
        if not force_big and not lf._arith.is_big_int_val(top.value):  # noqa: SLF001
            neg1 = lf._emit(ar.alloc(ConstInt, value=-1))  # noqa: SLF001
            res = lf.emit(ar.alloc(IntBinary, op='xor', args=[lf.int_of(top, state), neg1], state=state))
            st.stack.pop()
            lf._release_number(top)  # noqa: SLF001
            st.stack.append(Entry(res))
            return True

        if type(top.value) not in _VIRTUAL_STACK_OPS:
            tb = lf._boxed(top)  # noqa: SLF001
            res_u = lf._emit(ar.alloc(IntUnary, op='invert', args=[tb.value], state=state))  # noqa: SLF001
            st.stack.pop()
            lf._release_number(tb)  # noqa: SLF001
            st.stack.append(Entry(res_u, owned=True))
            return True

        return False

    def end_send(self, instr: DecodedInstr) -> bool:
        """END_SEND (receiver, index_or_null, value -- value): close the finished sub-iterator and keep value on top."""

        lf = self._lf
        st = lf._state  # noqa: SLF001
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
            lf._release(instr, [recv.value])  # noqa: SLF001
        return True

    def set_func_attr(self, instr: DecodedInstr) -> bool:
        """SET_FUNCTION_ATTRIBUTE (attr, func -- func): pure C install of closure/defaults/kwdefaults/annotations."""

        lf = self._lf
        st = lf._state  # noqa: SLF001
        if len(st.stack) < 2:
            return False
        func = st.stack[-1]
        if func.value.rep is not Rep.REF or func.local is not None:
            return False
        orig_attr = st.stack[-2].value
        attr = lf._boxed(st.stack[-2])  # noqa: SLF001
        lf._emit(lf._arena.alloc(  # noqa: SLF001
            SetFuncAttr, args=[func.value, attr.value], oparg=instr.oparg, owned=attr.owned,
        ))
        if func.value in lf._local_funcs:  # noqa: SLF001
            if instr.oparg == 8 and isinstance(orig_attr, (VirtualTuple, BuildTuple)):
                lf._local_funcs[func.value] = (lf._local_funcs[func.value][0], tuple(orig_attr.args))  # noqa: SLF001
            else:
                del lf._local_funcs[func.value]  # noqa: SLF001

        if func.value in lf._local_genexprs:  # noqa: SLF001
            if instr.oparg == 8 and isinstance(orig_attr, (VirtualTuple, BuildTuple)):
                lgen = lf._local_genexprs  # noqa: SLF001
                lgen[func.value] = (lgen[func.value][0], tuple(orig_attr.args))
            else:
                del lf._local_genexprs[func.value]  # noqa: SLF001

        del st.stack[-2:]
        st.stack.append(func)
        return True

    def format_str_noop(self, instr: DecodedInstr) -> bool:
        """FORMAT_SIMPLE / CONVERT_VALUE 1 (`!s`) on an exact `str` is a pure identity no-op."""

        lf = self._lf
        top = lf._state.stack[-1]  # noqa: SLF001
        if not is_plain_ref_entry(top):
            return False

        v = top.value
        if lf.known_type(v) is str:
            return True
        seen = lf._profile.operand_types(instr.offset)  # noqa: SLF001
        if seen and seen[0] is str and (version := _rt.type_version(str)):
            lf._guard_type(v, str, version, lf._frame_state(instr))  # noqa: SLF001
            return True

        return False

    def format_int(self, instr: DecodedInstr) -> bool:
        """FORMAT_SIMPLE / CONVERT_VALUE 1 (`!s`) on an exact `int` -> pure `IntToStr` (no frame sync, frameless)."""

        lf = self._lf
        st = lf._state  # noqa: SLF001
        top = st.stack[-1]
        v = top.value
        if v.rep is Rep.INT:
            res = lf._emit(lf._arena.alloc(IntToStr, args=[v]))  # noqa: SLF001
            st.stack.pop()
            lf._release_number(top)  # noqa: SLF001
            st.stack.append(Entry(res, owned=True))
            return True

        if not is_plain_ref_entry(top):
            return False

        if lf.known_type(v) is not int:
            seen = lf._profile.operand_types(instr.offset)  # noqa: SLF001
            if not (seen and seen[0] is int and (version := _rt.type_version(int))):
                return False
            lf._guard_type(v, int, version, lf._frame_state(instr))  # noqa: SLF001

        res = lf._emit(lf._arena.alloc(IntToStr, args=[v]))  # noqa: SLF001
        st.stack[-1] = Entry(res, owned=True)
        if top.owned:
            lf._release(instr, [v])  # noqa: SLF001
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
        return self._lf.known_type(v)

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
        if (lt in IMMUTABLE_TYPES or lt is object) and isinstance(rv, Const) and type(rv.obj) is not lt:
            return True
        if (rt in IMMUTABLE_TYPES or rt is object) and isinstance(lv, Const) and type(lv.obj) is not rt:
            return True
        if include_object_const:
            if lt is not None and lt is not object and isinstance(rv, Const) and type(rv.obj) is object:
                return True
            if rt is not None and rt is not object and isinstance(lv, Const) and type(lv.obj) is object:
                return True
        return False

    def is_op(self, instr: DecodedInstr) -> bool:
        """IS_OP of two references: which objects they are, compared; then each given up as the instruction does."""

        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        left, right = st.stack[-2], st.stack[-1]

        # Machine scalars (`Rep.INT` / `Rep.FLOAT` / `Rep.BOOL`) have exact immutable types (`int` / `float` / `bool`):
        # when the other operand has a provably disjoint type (e.g. a sentinel `Const(object())` or `None` in
        # `if x is _MISSING:`), fold straight to `ConstBool` without boxing or falling back to `Leaf IS_OP`.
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
            flag = lf._emit(ar.alloc(ConstBool, value=bool(instr.oparg & 1)))  # noqa: SLF001
            st.stack.append(Entry(flag))
            rels = [entry.value for entry in (left, right) if entry.owned and entry.value.rep is Rep.REF]
            if rels:
                lf._release(instr, rels)  # noqa: SLF001
            return True

        if left.value.rep is Rep.BOOL or type(left.value) in _VIRTUAL_CONTAINER_OPS:
            left = lf._boxed(left)  # noqa: SLF001
        if right.value.rep is Rep.BOOL or type(right.value) in _VIRTUAL_CONTAINER_OPS:
            right = lf._boxed(right)  # noqa: SLF001
        if left.value.rep is not Rep.REF or right.value.rep is not Rep.REF:
            return False  # (a machine number has no object to be the same as another: the instruction makes one)

        del st.stack[-2:]
        disjoint = self._types_disjoint(
            lf.known_type(left.value),
            lf.known_type(right.value),
            left.value,
            right.value,
            include_object_const=True,
        )
        if isinstance(left.value, Const) and isinstance(right.value, Const):
            flag = lf._emit(ar.alloc(  # noqa: SLF001
                ConstBool, value=(left.value.obj is right.value.obj) ^ bool(instr.oparg & 1),
            ))
        elif disjoint:
            flag = lf._emit(ar.alloc(ConstBool, value=bool(instr.oparg & 1)))  # noqa: SLF001
        else:
            flag = lf._emit(ar.alloc(IsSame, args=[left.value, right.value]))  # noqa: SLF001
            if instr.oparg & 1:
                flag = lf._emit(ar.alloc(BoolNot, args=[flag]))  # noqa: SLF001

        st.stack.append(Entry(flag))
        lf._release(instr, [entry.value for entry in (left, right) if entry.owned])  # noqa: SLF001
        return True

    def to_bool(self, instr: DecodedInstr) -> bool:
        """TO_BOOL of what is a bool already (TO_BOOL_BOOL): known to be one, or seen to be and asked."""

        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        top = st.stack[-1]
        if isinstance(top.value, Const) and type(top.value.obj) is bool:
            st.stack[-1] = Entry(lf._emit(ar.alloc(ConstBool, value=top.value.obj)))  # noqa: SLF001
            return True

        if lf._type_of(top) is bool:  # noqa: SLF001
            return True
        if is_truthy_or_none(top.value):
            flag = lf._emit(ar.alloc(BoolNot, args=[lf._emit(ar.alloc(IsNone, args=[top.value]))]))  # noqa: SLF001
            st.stack[-1] = Entry(flag)
            if top.owned:
                lf._release(instr, [top.value])  # noqa: SLF001
            return True

        seen = lf._profile.operand_types(instr.offset)  # noqa: SLF001
        if not seen or seen[0] is not bool or top.value.rep is not Rep.REF or top.local is not None:
            return False
        flag = lf._emit(ar.alloc(BoolOf, args=[top.value], state=lf._frame_state(instr)))  # noqa: SLF001
        st.stack[-1] = Entry(flag)  # (True and False are nobody's to count: the reference is simply dropped)
        return True
