"""
Inline HIR emitters for container and object-descriptor builtins and methods (`list`, `array.array`, `dict`,
`frozendict`, `set`, `frozenset`, `len`, `getattr`, `object.{__init__,__setattr__,__delattr__}`).
"""
import array
import collections
import sys
import typing as ta

from .... import _rt
from ....bytecode.decoding import DecodedInstr
from ...ir.ops import MEMBER_STORE_LEAVES
from ...ir.ops import ArrayAppendInt
from ...ir.ops import ArrayPopInt
from ...ir.ops import BuildEmptyDict
from ...ir.ops import BuildEmptySet
from ...ir.ops import BuildList
from ...ir.ops import ByteArrayExtend
from ...ir.ops import ByteArrayNew
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstInt
from ...ir.ops import DeleteField
from ...ir.ops import DictGet
from ...ir.ops import DictLookupTuple2
from ...ir.ops import DictPop
from ...ir.ops import GuardIs
from ...ir.ops import Length
from ...ir.ops import ListAppend
from ...ir.ops import ListExtend
from ...ir.ops import ResolveMethod
from ...ir.ops import SetAdd
from ...ir.ops import SetDiscard
from ...ir.ops import SetIsDisjoint
from ...ir.ops import StoreField
from ...ir.ops import StoreMember
from ...ir.ops import UnboxInt
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.values import Value
from ...profiling.kinds.callees import Callee
from ...profiling.kinds.callees import Callees
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.operand_types import Seen
from ...profiling.profile import EmptyProfile
from ..attrstore import can_unbox_for_member
from ..attrstore import unbox_for_member
from ..builtins import is_pure_key_cls
from ..builtins import is_pure_or_tuple_key_cls
from ..inlining.common import LiftInstrFn
from ..plans import plan_delete_via_object
from ..plans import plan_dunder_method
from ..plans import plan_member_store
from ..rules import Lifting
from ..tracking import NUMBERS
from ..tracking import SAFE
from ..tracking import Entry


if ta.TYPE_CHECKING:
    from ..inlining.core import Splicer


##


_NONE_TYPE = type(None)

_LENGTHS: frozenset[type] = frozenset({
    list,
    tuple,
    str,
    bytes,
    bytearray,
    dict,
    frozendict,
    set,
    frozenset,
    array.array,
    collections.deque,
})


def _len_kind(c: type | None) -> type | None:
    if c is None:
        return None
    if c in _LENGTHS:
        return c
    if issubclass(c, list) and getattr(c, '__len__', None) is list.__len__:
        return list
    if issubclass(c, tuple) and getattr(c, '__len__', None) is tuple.__len__:
        return tuple
    return None


def all_ref_args(lf: Lifting, nargs: int) -> bool:
    st = lf.state
    return not any(e.value.rep is not Rep.REF or e.local is not None for e in st.stack[len(st.stack) - nargs:])


def observed_call_args(
        lf: Lifting,
        offset: int,
        nargs: int,
        *,
        cal: Callee | None = None,
) -> tuple[Seen | None, ...]:
    """Recorded argument types for a CALL site from OperandTypes (1..2 args) / Callees.arg0_cls (1..3 args)."""

    if nargs in (1, 2):
        seen_ops = lf.profile.read(OperandTypes, offset)
        if seen_ops is not None:
            return seen_ops

    if nargs in (1, 2, 3):
        if cal is None:
            cal = lf.profile.read(Callees, offset)
        if cal is not None and cal.arg0_cls is not None:
            return (Seen(1, cal.arg0_cls),)

    return ()


##


class BuiltinContainerEmitters:
    """Focused inline emitters for container methods, `len()`, `getattr()`, and `object.*` descriptors."""

    def __init__(self, lifting: Lifting, splicer: Splicer) -> None:
        super().__init__()

        self._l = lifting
        self._splicer = splicer

    #

    def _call_arg0_impure_tuple(self, offset: int) -> bool:
        lf = self._l
        seen_raw = lf.profile.read(OperandTypes, offset)
        if seen_raw is not None and len(seen_raw) >= 1 and seen_raw[0].impure_tuple:
            return True
        cal = lf.profile.read(Callees, offset)
        return cal is not None and cal.arg0_impure_tuple

    def _allow_pure_call_key(self, instr: DecodedInstr, key_e: Entry) -> bool:
        lf = self._l
        if self._call_arg0_impure_tuple(instr.offset):
            return False

        key_cls = lf.known_type(key_e.value)
        if key_cls is not None:
            return is_pure_or_tuple_key_cls(key_cls)

        seen_ops = lf.profile.operand_types(instr.offset)
        obs_cls = seen_ops[0] if seen_ops else None
        cal = lf.profile.read(Callees, instr.offset)
        if obs_cls is None and cal is not None:
            obs_cls = cal.arg0_cls
        if obs_cls is not None:
            return is_pure_or_tuple_key_cls(obs_cls)

        seen_raw = lf.profile.read(OperandTypes, instr.offset)
        if (
            not lf.speculates or
            (lf.inline is not None and isinstance(lf.profile, EmptyProfile)) or
            (cal is not None and cal.kind == 'never') or
            (seen_raw is not None and len(seen_raw) >= 1 and seen_raw[0].types == 0)
        ):
            return False

        return True

    # sequences and arrays

    def list_append(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            (recv_cls := lf.known_type(st.stack[-2].value)) is None or
            not issubclass(recv_cls, list)
        ):
            return False

        recv = st.stack[-2]
        arg_entry = lf.as_object(st.stack[-1])
        lf.emit(ListAppend(args=[recv.value, arg_entry.value], owned=arg_entry.owned))
        del st.stack[-3:]
        st.stack.append(Entry(lf.emit(Const(obj=None, type=_NONE_TYPE))))
        if lf.inline is not None:
            lf.inline.done = True
        if recv.owned:
            lf.release(instr, [recv.value])
        return True

    def array_append(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            lf.known_type(st.stack[-2].value) is not array.array
        ):
            return False

        recv = st.stack[-2]
        arg_e = st.stack[-1]
        ival: Value | None = None
        state = lf.frame_state(instr)

        if arg_e.value.rep is Rep.INT:
            ival = arg_e.value

        elif arg_e.value.rep is Rep.REF and arg_e.local is None:
            arg_cls = lf.known_type(arg_e.value)
            obs = observed_call_args(lf, instr.offset, 1) if arg_cls is None else ()
            if (
                arg_cls is int or
                (
                    obs and
                    obs[0] is not None and
                    obs[0].one is int and
                    not obs[0].big_int
                )
            ):
                ival = lf.emit(UnboxInt(args=[arg_e.value], state=state))

        if ival is None:
            return False

        lf.emit(ArrayAppendInt(args=[recv.value, ival], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(lf.emit(Const(obj=None, type=_NONE_TYPE))))
        if lf.inline is not None:
            lf.inline.done = True

        rel = [e.value for e in (recv, arg_e) if e.owned and e.value.rep is Rep.REF]
        if rel:
            lf.release(instr, rel)
        return True

    def array_pop(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            lf.known_type(st.stack[-1].value) is not array.array
        ):
            return False

        recv = st.stack[-1]
        pop_v = lf.emit(ArrayPopInt(args=[recv.value], state=lf.frame_state(instr)))
        del st.stack[-2:]
        st.stack.append(Entry(pop_v))
        if lf.inline is not None:
            lf.inline.done = True
        if recv.owned:
            lf.release(instr, [recv.value])
        return True

    def list_extend(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            (lf.inline is not None and lf.inline.resumed is None) or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            (recv_cls := lf.known_type(st.stack[-2].value)) is None or
            not issubclass(recv_cls, list) or
            not (
                isinstance(st.stack[-1].value, VirtualTuple) or
                lf.known_type(st.stack[-1].value) in (list, tuple)
            )
        ):
            return False

        recv, arg_entry = st.stack[-2], st.stack[-1]
        state = lf.frame_state(instr)
        if isinstance(arg_entry.value, VirtualTuple):
            for elem in arg_entry.value.args:
                obj = lf.as_object(Entry(elem, owned=False))
                lf.emit(ListAppend(args=[recv.value, obj.value], owned=obj.owned))

        else:
            lf.emit(ListExtend(args=[recv.value, arg_entry.value], state=state))

        del st.stack[-3:]
        st.stack.append(Entry(lf.emit(Const(obj=None, type=_NONE_TYPE))))
        if lf.inline is not None:
            lf.inline.done = True
        lf.release(instr, [e.value for e in (recv, arg_entry) if e.owned and e.value.rep is Rep.REF])
        return True

    def empty_bytearray(self, instr: DecodedInstr) -> bool:
        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        ba = lf.emit(ByteArrayNew(args=[lf.emit(ConstInt(value=0))], state=lf.frame_state(instr)))
        del st.stack[-2:]
        st.stack.append(Entry(ba, owned=True))
        return True

    def bytearray_extend(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            lf.known_type(st.stack[-2].value) is not bytearray or
            lf.known_type(st.stack[-1].value) is not bytes
        ):
            return False

        recv, arg_entry = st.stack[-2], st.stack[-1]
        lf.emit(ByteArrayExtend(args=[recv.value, arg_entry.value], state=lf.frame_state(instr)))
        del st.stack[-3:]
        st.stack.append(Entry(lf.emit(Const(obj=None, type=_NONE_TYPE))))
        if lf.inline is not None:
            lf.inline.done = True
        rels = [e.value for e in (recv, arg_entry) if e.owned and e.value.rep is Rep.REF]
        if rels:
            lf.release(instr, rels)
        return True

    # sets and mappings

    def set_isdisjoint(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            lf.known_type(st.stack[-2].value) not in (set, frozenset) or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or
            lf.known_type(st.stack[-1].value) not in (None, set, frozenset)
        ):
            return False

        recv, arg_e = st.stack[-2], st.stack[-1]
        res_dj = lf.emit(SetIsDisjoint(
            args=[recv.value, arg_e.value],
            state=lf.frame_state(instr),
        ))
        del st.stack[-3:]
        st.stack.append(Entry(res_dj))
        lf.release(instr, [e.value for e in (recv, arg_e) if e.owned and e.value.rep is Rep.REF])
        return True

    def set_mut(self, instr: DecodedInstr, *, is_add: bool) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            lf.known_type(st.stack[-2].value) is not set
        ):
            return False

        recv = st.stack[-2]
        key_e = st.stack[-1]
        if key_e.value.rep is Rep.INT:
            state = lf.frame_state(instr)
            if is_add:
                lf.emit(SetAdd(key_type=int, args=[recv.value, key_e.value], state=state))
                del st.stack[-3:]
                st.stack.append(Entry(lf.emit(Const(obj=None, type=_NONE_TYPE))))
                if lf.inline is not None:
                    lf.inline.done = True
                if recv.owned:
                    lf.release(instr, [recv.value])
                return True

            was = lf.emit(SetDiscard(key_type=int, args=[recv.value, key_e.value], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(Const(obj=None, type=_NONE_TYPE))))
            if lf.inline is not None:
                lf.inline.done = True
            rel_list: list[Value | None] = [was]
            if recv.owned:
                rel_list.append(recv.value)
            lf.release(instr, rel_list)
            return True

        if not self._allow_pure_call_key(instr, key_e):
            return False

        if (
            key_e.value.rep is not Rep.REF or
            key_e.local is not None or
            isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            key_e = st.stack[-1] = lf.as_object(key_e)

        state = lf.frame_state(instr)
        if is_add:
            lf.emit(SetAdd(args=[recv.value, key_e.value], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(Const(obj=None, type=_NONE_TYPE))))
            if lf.inline is not None:
                lf.inline.done = True
            lf.release(instr, [e.value for e in (recv, key_e) if e.owned and e.value.rep is Rep.REF])
            return True

        was = lf.emit(SetDiscard(args=[recv.value, key_e.value], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(lf.emit(Const(obj=None, type=_NONE_TYPE))))
        if lf.inline is not None:
            lf.inline.done = True
        rel_list = [was]
        rel_list.extend(e.value for e in (recv, key_e) if e.owned and e.value.rep is Rep.REF)
        lf.release(instr, rel_list)
        return True

    def dict_get(self, instr: DecodedInstr, *, frozen: bool = False) -> bool:
        lf = self._l
        if lf.observed:
            return False

        st = lf.state
        nargs = instr.oparg
        n_in = nargs + 2
        recv = st.stack[-n_in + 1]
        key_e = st.stack[-n_in + 2]
        want_cls = frozendict if frozen else dict
        if recv.value.rep is not Rep.REF or recv.local is not None or lf.known_type(recv.value) is not want_cls:
            return False

        if (
            not self._call_arg0_impure_tuple(instr.offset) and
            isinstance(key_e.value, VirtualTuple) and
            len(key_e.value.args) == 2
        ):
            k0_v, k1_v = key_e.value.args
            k0_cls = lf.known_type(k0_v)
            k1_cls = lf.known_type(k1_v)
            if (
                k0_v.rep is Rep.REF and
                k1_v.rep is Rep.REF and
                not isinstance(k0_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                not isinstance(k1_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                (k0_cls is None or is_pure_key_cls(k0_cls)) and
                (k1_cls is None or is_pure_key_cls(k1_cls))
            ):
                if nargs == 1:
                    def_e = Entry(lf.emit(Const(obj=None, type=_NONE_TYPE)))
                else:
                    def_e = st.stack[-1] = lf.as_object(st.stack[-1])

                val = lf.emit(DictLookupTuple2(
                    mode='get',
                    frozen=frozen,
                    k0_cls=k0_cls,
                    k1_cls=k1_cls,
                    args=[recv.value, k0_v, k1_v, def_e.value],
                    state=lf.frame_state(instr),
                ))
                del st.stack[-n_in:]
                st.stack.append(Entry(val, owned=True))
                lf.release(instr, [e.value for e in (recv, def_e) if e.owned and e.value.rep is Rep.REF])
                return True

        if isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False

        use_int_key = key_e.value.rep is Rep.INT
        if not use_int_key and not self._allow_pure_call_key(instr, key_e):
            return False
        if not use_int_key and (key_e.value.rep is not Rep.REF or key_e.local is not None):
            key_e = st.stack[-n_in + 2] = lf.as_object(key_e)

        if nargs == 1:
            def_e = Entry(lf.emit(Const(obj=None, type=_NONE_TYPE)))
        else:
            def_e = st.stack[-1] = lf.as_object(st.stack[-1])

        val = lf.emit(DictGet(
            args=[recv.value, key_e.value, def_e.value],
            frozen=frozen,
            state=lf.frame_state(instr),
        ))
        del st.stack[-n_in:]
        st.stack.append(Entry(val, owned=True))
        lf.release(instr, [e.value for e in (recv, key_e, def_e) if e.owned and e.value.rep is Rep.REF])
        return True

    def dict_pop(self, instr: DecodedInstr) -> bool:
        lf = self._l
        if lf.observed:
            return False

        st = lf.state
        nargs = instr.oparg
        n_in = nargs + 2
        recv = st.stack[-n_in + 1]
        key_e = st.stack[-n_in + 2]
        if recv.value.rep is not Rep.REF or recv.local is not None or lf.known_type(recv.value) is not dict:
            return False
        if isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        if not self._allow_pure_call_key(instr, key_e):
            return False
        if key_e.value.rep is not Rep.REF or key_e.local is not None:
            key_e = st.stack[-n_in + 2] = lf.as_object(key_e)

        if nargs == 1:
            args = [recv.value, key_e.value]
            rel_entries: tuple[Entry, ...] = (recv, key_e)
        else:
            def_e = st.stack[-1] = lf.as_object(st.stack[-1])
            args = [recv.value, key_e.value, def_e.value]
            rel_entries = (recv, key_e, def_e)

        val = lf.emit(DictPop(
            args=args,
            has_default=nargs == 2,
            state=lf.frame_state(instr),
        ))
        del st.stack[-n_in:]
        st.stack.append(Entry(val, owned=True))
        if lf.inline is not None:
            lf.inline.done = True
        lf.release(instr, [e.value for e in rel_entries if e.owned and e.value.rep is Rep.REF])
        return True

    def empty_container(self, cls: type) -> bool:
        lf = self._l
        if lf.observed:
            return False

        st = lf.state
        if cls is list:
            made: Value = lf.emit(BuildList(args=[], owned=()))
            owned = True

        elif cls is dict:
            made = lf.emit(BuildEmptyDict())
            owned = True

        elif cls is set:
            made = lf.emit(BuildEmptySet())
            owned = True

        else:
            made = lf.emit(Const(obj=(), type=tuple))
            owned = False

        del st.stack[-2:]
        st.stack.append(Entry(made, owned=owned))
        return True

    def len_of(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        lf = self._l
        if not all_ref_args(lf, 1):
            return False

        st = lf.state
        x = st.stack[-1]
        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(ConstInt(value=len(x.value.args)))))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(ConstInt(value=0))))
            return True

        cls = lf.known_type(x.value)
        kind = _len_kind(cls)
        target_cls = cls
        if kind is None and not lf.observed:
            if target_cls is None:
                cal = lf.profile.read(Callees, instr.offset)
                target_cls = cal.arg0_cls if cal is not None else None

            if target_cls is not None:
                arg_kind = _len_kind(target_cls)
                if arg_kind is not None:
                    ver = _rt.type_version(target_cls)
                    if ver:
                        lf.guard_type(x.value, target_cls, ver, lf.frame_state(instr))
                        kind = arg_kind

                elif lf.speculates and lf.can_call_out(instr):
                    dunder = plan_dunder_method(target_cls, '__len__')
                    if dunder is not None and self._splicer.splice(
                        instr,
                        dunder.func,
                        1,
                        3,
                        lift_instr=lift_instr,
                        guard_self=(x.value, target_cls, dunder.version),
                        require_nonneg_int=True,
                    ):
                        lf.pin(target_cls)
                        lf.record_class_assumption('dunder', target_cls, '__len__', dunder.func)
                        return True

        if kind is None and lf.inline is None:
            return False

        length = lf.emit(Length(kind=kind, args=[x.value], state=lf.frame_state(instr)))
        del st.stack[-3:]
        st.stack.append(Entry(length))
        if x.owned:
            lf.release(instr, [x.value])
        return True

    # object descriptors and getattr

    def object_init(self, instr: DecodedInstr) -> bool:
        st = self._l.state
        self_entry = st.stack[-1]
        del st.stack[-2:]
        st.stack.append(Entry(self._l.emit(Const(obj=None, type=_NONE_TYPE))))
        if self_entry.owned and self_entry.value.rep is Rep.REF:
            self._l.release(instr, [self_entry.value])
        return True

    def getattr_method(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        """
        Fused `getattr(obj, name)(*args, **kwargs)` or `getattr(obj, name)(a, b)`: resolve the method directly in
        pure C without allocating a `PyMethodObject`.
        """

        lf = self._l
        if lf.observed or not all_ref_args(lf, 2):
            return False

        st = lf.state
        obj_e, name_e = st.stack[-2], st.stack[-1]
        if (
            obj_e.value.rep is not Rep.REF or
            obj_e.local is not None or
            isinstance(obj_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or
            name_e.value.rep is not Rep.REF or
            name_e.local is not None or
            isinstance(name_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

        name_cls = lf.known_type(name_e.value)
        if name_cls is not None and name_cls is not str:
            return False

        cur = lf.next_in_block(instr)
        if cur is None or cur.opinfo.name != 'PUSH_NULL':
            return False

        rel = 1
        saw_ex_args = False
        saw_ex_kw = False
        matched = False
        for _ in range(12):
            cur = lf.next_in_block(cur)
            if cur is None:
                break

            opname = cur.opinfo.name
            if opname in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
                lv = st.locals[cur.oparg]
                if lv is None or lv is SAFE:
                    if rel == 1:
                        saw_ex_args = True

                elif not isinstance(lv, Value):
                    break

                elif rel == 1 and isinstance(lv, VirtualTuple):
                    if len(lv.args) <= 8 and all(a.rep not in NUMBERS for a in lv.args):
                        saw_ex_args = True

                elif rel == 1 and lv.rep is Rep.REF and not isinstance(lv, (VirtualEmptyDict, VirtualBoundMethod)):
                    saw_ex_args = True

                elif lv.rep is not Rep.REF or isinstance(lv, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
                    break

                rel += 1

            elif opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                lv1, lv2 = st.locals[cur.oparg >> 4], st.locals[cur.oparg & 15]
                if not (
                    (lv1 is None or lv1 is SAFE or (isinstance(lv1, Value) and lv1.rep is Rep.REF)) and
                    (lv2 is None or lv2 is SAFE or (isinstance(lv2, Value) and lv2.rep is Rep.REF))
                ):
                    break
                rel += 2

            elif opname in ('LOAD_CONST', 'LOAD_SMALL_INT', 'LOAD_COMMON_CONSTANT', 'PUSH_NULL'):
                if opname == 'PUSH_NULL' and rel == 2:
                    saw_ex_kw = True
                rel += 1

            elif opname == 'BUILD_MAP' and cur.oparg == 0:
                if rel == 2 and saw_ex_args and lf.can_elide_empty_kwargs(cur):
                    matched = True
                break

            elif opname == 'CALL_FUNCTION_EX':
                matched = rel == 3 and saw_ex_args and saw_ex_kw
                break

            elif opname == 'CALL':
                matched = rel == cur.oparg + 1
                break

            else:
                break

        if not matched:
            return False

        state = lf.frame_state(instr)
        if guard_callee is not None:
            held_e, expected = guard_callee
            lf.emit(GuardIs(args=[held_e.value], obj=expected, state=state))

        fn = lf.emit(ResolveMethod(args=[obj_e.value, name_e.value], state=state))
        vbm = lf.emit(VirtualBoundMethod(args=[fn, obj_e.value], obj_owned=obj_e.owned))
        del st.stack[-4:]
        st.stack.append(Entry(vbm, owned=False))
        if guard_callee is not None and guard_callee[0].owned:
            lf.emit(Close(args=[guard_callee[0].value]))
        if name_e.owned:
            lf.release(instr, [name_e.value])
        return True

    def object_setattr(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        lf = self._l
        if lf.observed:
            return False

        st = lf.state
        body = lf.inline
        if body is not None and body.resumed is None:
            return False

        owner, name_e, val_e = st.stack[-3], st.stack[-2], st.stack[-1]
        if not (isinstance(name_e.value, Const) and type(name_e.value.obj) is str):
            return False
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False

        cls = lf.known_type(owner.value)
        if cls is None and body is None:
            cal = lf.profile.read(Callees, instr.offset)
            cls = cal.arg0_cls if cal is not None else None
        if cls is None:
            return False

        iname = sys.intern(name_e.value.obj)
        planned = _rt.plan_field_store(cls, iname, True)
        if planned is None:
            mplan = plan_member_store(cls, iname, via_object_setattr=True)
            if mplan is None or not can_unbox_for_member(lf, val_e, mplan.kind):
                return False

            state = lf.frame_state(instr)
            if guard_callee is not None:
                gc_e, gc_obj = guard_callee
                lf.emit(GuardIs(args=[gc_e.value], obj=gc_obj, state=state))
                lf.pin(gc_obj)

            lf.guard_type(owner.value, cls, mplan.version, state)
            raw_val = unbox_for_member(lf, val_e, mplan.kind, state)
            lf.emit(StoreMember(
                args=[owner.value, raw_val],
                offset=mplan.offset,
                kind=mplan.kind,
                attr=iname,
                cls=cls,
                via_object_setattr=True,
                state=state if mplan.kind in MEMBER_STORE_LEAVES else None,
            ))
            lf.pin(cls)
            del st.stack[-5:]
            st.stack.append(Entry(lf.emit(Const(obj=None, type=_NONE_TYPE))))
            if body is not None and not (not body.in_loop and owner.value is body.ctor_inst):
                body.done = True

            rel_m: list[Value | None] = [
                e.value for e in (owner, val_e) if e.owned and e.value.rep is Rep.REF
            ]
            if guard_callee is not None and guard_callee[0].owned:
                rel_m.append(guard_callee[0].value)
            if rel_m:
                lf.release(instr, rel_m)
            return True

        if val_e.local is not None:
            return False

        kind, version, offset = planned
        slot = kind == 'slot'
        if guard_callee is not None:
            gc_e, gc_obj = guard_callee
            lf.emit(GuardIs(args=[gc_e.value], obj=gc_obj, state=lf.frame_state(instr)))
            lf.pin(gc_obj)

        rel_inputs = [owner.value] if owner.owned else []
        if guard_callee is not None and guard_callee[0].owned:
            rel_inputs.append(guard_callee[0].value)

        if val_e.value.rep is not Rep.REF or isinstance(val_e.value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-1] = val_e = lf.as_object(val_e)

        steal = val_e.owned and val_e.value is not owner.value
        if val_e.owned and not steal:
            rel_inputs.append(val_e.value)

        was = lf.emit(StoreField(
            args=[owner.value, val_e.value],
            instr=instr,
            version=version,
            offset=offset,
            attr='' if slot else iname,
            slot=slot,
            keeps=True,
            owned=steal,
            rep=Rep.REF,
            state=lf.frame_state(instr),
        ))
        lf.pin(cls)
        del st.stack[-5:]
        st.stack.append(Entry(lf.emit(Const(obj=None, type=_NONE_TYPE))))

        if body is not None:
            if not (not body.in_loop and owner.value is body.ctor_inst):
                body.done = True
            if body.in_loop:
                lf.release(instr, [was, *rel_inputs])
            else:
                body.deferred.append(was)
                lf.release(instr, rel_inputs)

        else:
            lf.release(instr, [was, *rel_inputs])

        return True

    def object_delattr(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        lf = self._l
        if lf.observed:
            return False

        st = lf.state
        if not lf.can_call_out(instr):
            return False

        owner, name_e = st.stack[-2], st.stack[-1]
        if not (isinstance(name_e.value, Const) and type(name_e.value.obj) is str):
            return False
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False

        cls = lf.known_type(owner.value)
        if cls is None and lf.inline is None:
            cal = lf.profile.read(Callees, instr.offset)
            cls = cal.arg0_cls if cal is not None else None
        if cls is None:
            return False

        attr = sys.intern(name_e.value.obj)
        plan = plan_delete_via_object(cls, attr)
        if plan is None:
            return False

        if guard_callee is not None:
            gc_e, gc_obj = guard_callee
            lf.emit(GuardIs(args=[gc_e.value], obj=gc_obj, state=lf.frame_state(instr)))
            lf.pin(gc_obj)

        lf.call_out()
        owner = st.stack[-2]
        then = lf.after(instr)
        state = lf.frame_state(instr, next_instr=then)
        lf.guard_type(owner.value, cls, plan.version, state)
        lf.pin(attr)
        res = lf.emit(DeleteField(
            args=[owner.value],
            instr=instr,
            attr=attr,
            offset=plan.offset,
            valid_offset=plan.valid_offset,
            consumed=4,
            via_object_delattr=True,
            rep=Rep.REF,
            type=_NONE_TYPE,
            state=state,
        ))
        del st.stack[-4:]
        st.stack.append(Entry(res, owned=False))

        rel = [owner.value] if owner.owned else []
        if guard_callee is not None and guard_callee[0].owned:
            rel.append(guard_callee[0].value)
        if rel:
            lf.release(instr, rel)
        lf.ran_python(then)
        return True
