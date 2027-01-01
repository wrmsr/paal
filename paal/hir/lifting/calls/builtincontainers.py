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
from ...ir.ops import CallGetter
from ...ir.ops import CheckBreaker
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstInt
from ...ir.ops import DeleteField
from ...ir.ops import DictGet
from ...ir.ops import DictLookupTuple2
from ...ir.ops import DictPop
from ...ir.ops import GetAttrDefault
from ...ir.ops import GuardIs
from ...ir.ops import Length
from ...ir.ops import ListAppend
from ...ir.ops import ListExtend
from ...ir.ops import ObjectGetAttr
from ...ir.ops import ResolveMethod
from ...ir.ops import SetAdd
from ...ir.ops import SetBinop
from ...ir.ops import SetCompare
from ...ir.ops import SetDiscard
from ...ir.ops import SetIsDisjoint
from ...ir.ops import StoreField
from ...ir.ops import StoreMember
from ...ir.ops import UnboxInt
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualFunc
from ...ir.ops import VirtualTuple
from ...ir.optraits import is_virtual_value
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
from ..capabilities.coercer import ValueCoercer
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..inlining.common import LiftInstrFn
from ..plans import exact_plain_params
from ..plans import plan_delete_via_object
from ..plans import plan_dunder_method
from ..plans import plan_member_store
from ..tracking import NUMBERS
from ..tracking import SAFE
from ..tracking import Entry
from ..tracking import type_in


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
    if type_in(c, _LENGTHS):
        return c
    if issubclass(c, list) and getattr(c, '__len__', None) is list.__len__:
        return list
    if issubclass(c, tuple) and getattr(c, '__len__', None) is tuple.__len__:
        return tuple
    return None


def all_ref_args(frames: FrameStateModel, nargs: int) -> bool:
    st = frames.state
    return not any(e.value.rep is not Rep.REF or e.local is not None for e in st.stack[len(st.stack) - nargs:])


def observed_call_args(
        scopes: LiftScopeStack,
        offset: int,
        nargs: int,
        *,
        cal: Callee | None = None,
) -> tuple[Seen | None, ...]:
    """Recorded argument types for a CALL site from OperandTypes (1..2 args) / Callees.arg0_cls (1..3 args)."""

    if nargs in (1, 2):
        seen_ops = scopes.profile.read(OperandTypes, offset)
        if seen_ops is not None:
            return seen_ops

    if nargs in (1, 2, 3):
        if cal is None:
            cal = scopes.profile.read(Callees, offset)
        if cal is not None and cal.arg0_cls is not None:
            return (Seen(1, cal.arg0_cls),)

    return ()


##


class BuiltinContainerEmitters:
    """Focused inline emitters for container methods, `len()`, `getattr()`, and `object.*` descriptors."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            splicer: Splicer,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._coercer = coercer
        self._effects = effects
        self._splicer = splicer

    #

    def _call_arg0_impure_tuple(self, offset: int) -> bool:
        prof = self._scopes.profile
        seen_raw = prof.read(OperandTypes, offset)
        if seen_raw is not None and len(seen_raw) >= 1 and seen_raw[0].impure_tuple:
            return True
        cal = prof.read(Callees, offset)
        return cal is not None and cal.arg0_impure_tuple

    def _allow_pure_call_key(self, instr: DecodedInstr, key_e: Entry) -> bool:
        scopes = self._scopes
        if self._call_arg0_impure_tuple(instr.offset):
            return False

        key_cls = self._frames.known_type(key_e.value)
        if key_cls is not None:
            return is_pure_or_tuple_key_cls(key_cls)

        seen_ops = scopes.profile.operand_types(instr.offset)
        obs_cls = seen_ops[0] if seen_ops else None
        cal = scopes.profile.read(Callees, instr.offset)
        if obs_cls is None and cal is not None:
            obs_cls = cal.arg0_cls
        if obs_cls is not None:
            return is_pure_or_tuple_key_cls(obs_cls)

        seen_raw = scopes.profile.read(OperandTypes, instr.offset)
        if (
            not self._policy.speculates or
            (scopes.inline is not None and isinstance(scopes.profile, EmptyProfile)) or
            (cal is not None and cal.kind == 'never') or
            (seen_raw is not None and len(seen_raw) >= 1 and seen_raw[0].types == 0)
        ):
            return False

        return True

    # sequences and arrays

    def list_append(self, instr: DecodedInstr) -> bool:
        frames = self._frames
        st = frames.state
        if (
            self._policy.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            (recv_cls := frames.known_type(st.stack[-2].value)) is None or
            not issubclass(recv_cls, list)
        ):
            return False

        recv = st.stack[-2]
        arg_entry = frames.as_object(st.stack[-1])
        self._graph.emit(ListAppend(args=[recv.value, arg_entry.value], owned=arg_entry.owned))
        del st.stack[-3:]
        st.stack.append(Entry(self._graph.emit(Const(obj=None, type=_NONE_TYPE))))
        if self._scopes.inline is not None:
            self._scopes.inline.done = True
        if recv.owned:
            self._effects.release(instr, [recv.value])
        return True

    def array_append(self, instr: DecodedInstr) -> bool:
        frames = self._frames
        st = frames.state
        if (
            self._policy.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            frames.known_type(st.stack[-2].value) is not array.array
        ):
            return False

        recv = st.stack[-2]
        arg_e = st.stack[-1]
        ival: Value | None = None
        state = frames.frame_state(instr)

        if arg_e.value.rep is Rep.INT:
            ival = arg_e.value

        elif arg_e.value.rep is Rep.REF and arg_e.local is None:
            arg_cls = frames.known_type(arg_e.value)
            obs = observed_call_args(self._scopes, instr.offset, 1) if arg_cls is None else ()
            if (
                arg_cls is int or
                (
                    obs and
                    obs[0] is not None and
                    obs[0].one is int and
                    not obs[0].big_int
                )
            ):
                ival = self._graph.emit(UnboxInt(args=[arg_e.value], state=state))

        if ival is None:
            return False

        self._graph.emit(ArrayAppendInt(args=[recv.value, ival], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(self._graph.emit(Const(obj=None, type=_NONE_TYPE))))
        if self._scopes.inline is not None:
            self._scopes.inline.done = True

        rel = [e.value for e in (recv, arg_e) if e.owned and e.value.rep is Rep.REF]
        if rel:
            self._effects.release(instr, rel)
        return True

    def array_pop(self, instr: DecodedInstr) -> bool:
        frames = self._frames
        st = frames.state
        if (
            self._policy.observed or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            frames.known_type(st.stack[-1].value) is not array.array
        ):
            return False

        recv = st.stack[-1]
        pop_v = self._graph.emit(ArrayPopInt(args=[recv.value], state=frames.frame_state(instr)))
        del st.stack[-2:]
        st.stack.append(Entry(pop_v))
        if self._scopes.inline is not None:
            self._scopes.inline.done = True
        if recv.owned:
            self._effects.release(instr, [recv.value])
        return True

    def list_extend(self, instr: DecodedInstr) -> bool:
        frames = self._frames
        scopes = self._scopes
        st = frames.state
        if (
            self._policy.observed or
            (scopes.inline is not None and scopes.inline.resumed is None) or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            (recv_cls := frames.known_type(st.stack[-2].value)) is None or
            not issubclass(recv_cls, list) or
            not (
                isinstance(st.stack[-1].value, VirtualTuple) or
                (arg_kt := frames.known_type(st.stack[-1].value)) is list or
                arg_kt is tuple
            )
        ):
            return False

        recv, arg_entry = st.stack[-2], st.stack[-1]
        state = frames.frame_state(instr)
        if isinstance(arg_entry.value, VirtualTuple):
            for elem in arg_entry.value.args:
                obj = frames.as_object(Entry(elem, owned=False))
                self._graph.emit(ListAppend(args=[recv.value, obj.value], owned=obj.owned))

        else:
            self._graph.emit(ListExtend(args=[recv.value, arg_entry.value], state=state))

        del st.stack[-3:]
        st.stack.append(Entry(self._graph.emit(Const(obj=None, type=_NONE_TYPE))))
        if scopes.inline is not None:
            scopes.inline.done = True
        self._effects.release(instr, [e.value for e in (recv, arg_entry) if e.owned and e.value.rep is Rep.REF])
        return True

    def empty_bytearray(self, instr: DecodedInstr) -> bool:
        if self._policy.observed:
            return False
        st = self._frames.state
        ba = self._graph.emit(ByteArrayNew(
            args=[self._graph.emit(ConstInt(value=0))],
            state=self._frames.frame_state(instr),
        ))
        del st.stack[-2:]
        st.stack.append(Entry(ba, owned=True))
        return True

    def bytearray_extend(self, instr: DecodedInstr) -> bool:
        frames = self._frames
        st = frames.state
        if (
            self._policy.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            frames.known_type(st.stack[-2].value) is not bytearray or
            frames.known_type(st.stack[-1].value) is not bytes
        ):
            return False

        recv, arg_entry = st.stack[-2], st.stack[-1]
        self._graph.emit(ByteArrayExtend(args=[recv.value, arg_entry.value], state=frames.frame_state(instr)))
        del st.stack[-3:]
        st.stack.append(Entry(self._graph.emit(Const(obj=None, type=_NONE_TYPE))))
        if self._scopes.inline is not None:
            self._scopes.inline.done = True
        rels = [e.value for e in (recv, arg_entry) if e.owned and e.value.rep is Rep.REF]
        if rels:
            self._effects.release(instr, rels)
        return True

    # sets and mappings

    def set_isdisjoint(self, instr: DecodedInstr) -> bool:
        frames = self._frames
        st = frames.state
        recv_kt = frames.known_type(st.stack[-2].value)
        arg_kt = frames.known_type(st.stack[-1].value)
        if (
            self._policy.observed or
            instr.offset in self._scopes.despecialized or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            (recv_kt is not set and recv_kt is not frozenset) or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) or
            (arg_kt is not None and arg_kt is not set and arg_kt is not frozenset)
        ):
            return False

        recv, arg_e = st.stack[-2], st.stack[-1]
        res_dj = self._graph.emit(SetIsDisjoint(
            args=[recv.value, arg_e.value],
            state=frames.frame_state(instr),
        ))
        del st.stack[-3:]
        st.stack.append(Entry(res_dj))
        self._effects.release(instr, [e.value for e in (recv, arg_e) if e.owned and e.value.rep is Rep.REF])
        return True

    def set_compare(self, instr: DecodedInstr, *, swap: bool) -> bool:
        frames = self._frames
        st = frames.state
        recv_kt = frames.known_type(st.stack[-2].value)
        arg_kt = frames.known_type(st.stack[-1].value)
        if (
            self._policy.observed or
            instr.offset in self._scopes.despecialized or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            (recv_kt is not set and recv_kt is not frozenset) or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) or
            (arg_kt is not None and arg_kt is not set and arg_kt is not frozenset)
        ):
            return False

        recv, arg_e = st.stack[-2], st.stack[-1]
        args = [arg_e.value, recv.value] if swap else [recv.value, arg_e.value]
        res_cmp = self._graph.emit(SetCompare(
            cond='le',
            args=args,
            state=frames.frame_state(instr),
        ))
        del st.stack[-3:]
        st.stack.append(Entry(res_cmp))
        self._effects.release(instr, [e.value for e in (recv, arg_e) if e.owned and e.value.rep is Rep.REF])
        return True

    def set_binop_method(self, instr: DecodedInstr, *, op: str) -> bool:
        frames = self._frames
        st = frames.state
        recv_kt = frames.known_type(st.stack[-2].value)
        arg_kt = frames.known_type(st.stack[-1].value)
        if (
            self._policy.observed or
            instr.offset in self._scopes.despecialized or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            (recv_kt is not set and recv_kt is not frozenset) or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) or
            (arg_kt is not None and arg_kt is not set and arg_kt is not frozenset)
        ):
            return False

        recv, arg_e = st.stack[-2], st.stack[-1]
        res_sb = self._graph.emit(SetBinop(
            op=op,
            type=recv_kt,
            args=[recv.value, arg_e.value],
            state=frames.frame_state(instr),
        ))
        del st.stack[-3:]
        st.stack.append(Entry(res_sb, owned=True))
        self._effects.release(instr, [e.value for e in (recv, arg_e) if e.owned and e.value.rep is Rep.REF])
        return True

    def set_mut(self, instr: DecodedInstr, *, is_add: bool) -> bool:
        frames = self._frames
        graph = self._graph
        scopes = self._scopes
        st = frames.state
        if (
            self._policy.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            frames.known_type(st.stack[-2].value) is not set
        ):
            return False

        recv = st.stack[-2]
        key_e = st.stack[-1]
        if key_e.value.rep is Rep.INT:
            state = frames.frame_state(instr)
            if is_add:
                graph.emit(SetAdd(key_type=int, args=[recv.value, key_e.value], state=state))
                del st.stack[-3:]
                st.stack.append(Entry(graph.emit(Const(obj=None, type=_NONE_TYPE))))
                if scopes.inline is not None:
                    scopes.inline.done = True
                if recv.owned:
                    self._effects.release(instr, [recv.value])
                return True

            was = graph.emit(SetDiscard(key_type=int, args=[recv.value, key_e.value], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(Const(obj=None, type=_NONE_TYPE))))
            if scopes.inline is not None:
                scopes.inline.done = True
            rel_list: list[Value | None] = [was]
            if recv.owned:
                rel_list.append(recv.value)
            self._effects.release(instr, rel_list)
            return True

        if not self._allow_pure_call_key(instr, key_e):
            return False

        if (
            key_e.value.rep is not Rep.REF or
            key_e.local is not None or
            isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc))
        ):
            key_e = st.stack[-1] = frames.as_object(key_e)

        state = frames.frame_state(instr)
        if is_add:
            graph.emit(SetAdd(args=[recv.value, key_e.value], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(Const(obj=None, type=_NONE_TYPE))))
            if scopes.inline is not None:
                scopes.inline.done = True
            self._effects.release(instr, [e.value for e in (recv, key_e) if e.owned and e.value.rep is Rep.REF])
            return True

        was = graph.emit(SetDiscard(args=[recv.value, key_e.value], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(graph.emit(Const(obj=None, type=_NONE_TYPE))))
        if scopes.inline is not None:
            scopes.inline.done = True
        rel_list = [was]
        rel_list.extend(e.value for e in (recv, key_e) if e.owned and e.value.rep is Rep.REF)
        self._effects.release(instr, rel_list)
        return True

    def dict_get(self, instr: DecodedInstr, *, frozen: bool = False) -> bool:
        if self._policy.observed:
            return False

        frames = self._frames
        graph = self._graph
        st = frames.state
        nargs = instr.oparg
        n_in = nargs + 2
        recv = st.stack[-n_in + 1]
        key_e = st.stack[-n_in + 2]
        want_cls = frozendict if frozen else dict
        if recv.value.rep is not Rep.REF or recv.local is not None or frames.known_type(recv.value) is not want_cls:
            return False

        if (
            not self._call_arg0_impure_tuple(instr.offset) and
            isinstance(key_e.value, VirtualTuple) and
            len(key_e.value.args) == 2
        ):
            k0_v, k1_v = key_e.value.args
            k0_cls = frames.known_type(k0_v)
            k1_cls = frames.known_type(k1_v)
            if (
                k0_v.rep is Rep.REF and
                k1_v.rep is Rep.REF and
                not isinstance(k0_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) and
                not isinstance(k1_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) and
                (k0_cls is None or is_pure_key_cls(k0_cls)) and
                (k1_cls is None or is_pure_key_cls(k1_cls))
            ):
                if nargs == 1:
                    def_e = Entry(graph.emit(Const(obj=None, type=_NONE_TYPE)))
                else:
                    def_e = st.stack[-1] = frames.as_object(st.stack[-1])

                val = graph.emit(DictLookupTuple2(
                    mode='get',
                    frozen=frozen,
                    k0_cls=k0_cls,
                    k1_cls=k1_cls,
                    args=[recv.value, k0_v, k1_v, def_e.value],
                    state=frames.frame_state(instr),
                ))
                del st.stack[-n_in:]
                st.stack.append(Entry(val, owned=True))
                self._effects.release(instr, [e.value for e in (recv, def_e) if e.owned and e.value.rep is Rep.REF])
                return True

        if isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)):
            return False

        use_int_key = key_e.value.rep is Rep.INT
        if not use_int_key and not self._allow_pure_call_key(instr, key_e):
            return False
        if not use_int_key and (key_e.value.rep is not Rep.REF or key_e.local is not None):
            key_e = st.stack[-n_in + 2] = frames.as_object(key_e)

        if nargs == 1:
            def_e = Entry(graph.emit(Const(obj=None, type=_NONE_TYPE)))
        else:
            def_e = st.stack[-1] = frames.as_object(st.stack[-1])

        val = graph.emit(DictGet(
            args=[recv.value, key_e.value, def_e.value],
            frozen=frozen,
            state=frames.frame_state(instr),
        ))
        del st.stack[-n_in:]
        st.stack.append(Entry(val, owned=True))
        self._effects.release(instr, [e.value for e in (recv, key_e, def_e) if e.owned and e.value.rep is Rep.REF])
        return True

    def dict_pop(self, instr: DecodedInstr) -> bool:
        if self._policy.observed:
            return False

        frames = self._frames
        st = frames.state
        nargs = instr.oparg
        n_in = nargs + 2
        recv = st.stack[-n_in + 1]
        key_e = st.stack[-n_in + 2]
        if recv.value.rep is not Rep.REF or recv.local is not None or frames.known_type(recv.value) is not dict:
            return False
        if isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)):
            return False
        if not self._allow_pure_call_key(instr, key_e):
            return False
        if key_e.value.rep is not Rep.REF or key_e.local is not None:
            key_e = st.stack[-n_in + 2] = frames.as_object(key_e)

        if nargs == 1:
            args = [recv.value, key_e.value]
            rel_entries: tuple[Entry, ...] = (recv, key_e)
        else:
            def_e = st.stack[-1] = frames.as_object(st.stack[-1])
            args = [recv.value, key_e.value, def_e.value]
            rel_entries = (recv, key_e, def_e)

        val = self._graph.emit(DictPop(
            args=args,
            has_default=nargs == 2,
            state=frames.frame_state(instr),
        ))
        del st.stack[-n_in:]
        st.stack.append(Entry(val, owned=True))
        if self._scopes.inline is not None:
            self._scopes.inline.done = True
        self._effects.release(instr, [e.value for e in rel_entries if e.owned and e.value.rep is Rep.REF])
        return True

    def empty_container(self, cls: type) -> bool:
        if self._policy.observed:
            return False

        graph = self._graph
        st = self._frames.state
        if cls is list:
            made: Value = graph.emit(BuildList(args=[], owned=()))
            owned = True

        elif cls is dict:
            made = graph.emit(BuildEmptyDict())
            owned = True

        elif cls is set:
            made = graph.emit(BuildEmptySet())
            owned = True

        else:
            made = graph.emit(Const(obj=(), type=tuple))
            owned = False

        del st.stack[-2:]
        st.stack.append(Entry(made, owned=owned))
        return True

    def len_of(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> bool:
        frames = self._frames
        graph = self._graph
        scopes = self._scopes
        policy = self._policy
        if not all_ref_args(frames, 1):
            return False

        st = frames.state
        x = st.stack[-1]
        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(ConstInt(value=len(x.value.args)))))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(ConstInt(value=0))))
            return True

        cls = frames.known_type(x.value)
        kind = _len_kind(cls)
        target_cls = cls
        if kind is None and not policy.observed:
            if target_cls is None:
                cal = scopes.profile.read(Callees, instr.offset)
                target_cls = cal.arg0_cls if cal is not None else None

            if target_cls is not None:
                arg_kind = _len_kind(target_cls)
                if arg_kind is not None:
                    ver = _rt.type_version(target_cls)
                    if ver:
                        frames.guard_type(x.value, target_cls, ver, frames.frame_state(instr))
                        kind = arg_kind

                elif policy.speculates and policy.can_call_out(instr):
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
                        graph.pin(target_cls)
                        graph.record_class_assumption('dunder', target_cls, '__len__', dunder.func)
                        return True

                    if (
                        dunder is not None and
                        exact_plain_params(lcode := dunder.func.__code__, 1) and
                        (l_entered := _rt.code_state_addr(lcode)) != 0
                    ):
                        l_state = frames.frame_state(instr)
                        frames.guard_type(x.value, target_cls, dunder.version, l_state)
                        graph.record_class_assumption('dunder', target_cls, '__len__', dunder.func)
                        self._effects.call_out()
                        callee_e, x_e = st.stack[-3], st.stack[-1]
                        then_l = scopes.after(instr)
                        res_ln = graph.emit(CallGetter(
                            args=[x_e.value],
                            instr=instr,
                            func_addr=id(dunder.func),
                            state_addr=l_entered,
                            code_addr=id(lcode),
                            window=3,
                            result_kind='len',
                            rep=Rep.REF,
                            type=int,
                            state=frames.frame_state(instr, next_instr=then_l),
                            observed=False,
                        ))
                        del st.stack[-3:]
                        st.stack.append(Entry(res_ln, owned=True))
                        for kept in (target_cls, dunder.func, lcode):
                            graph.pin(kept)
                        if scopes.inline is not None:
                            self._effects.release(
                                instr,
                                [e.value for e in (callee_e, x_e) if e.owned and e.value.rep is Rep.REF],
                            )
                        else:
                            graph.emit(CheckBreaker(instr=instr, state=frames.frame_state(then_l)))
                        self._effects.ran_python(then_l)
                        return True

        if kind is None and scopes.inline is None:
            return False

        length = graph.emit(Length(kind=kind, args=[x.value], state=frames.frame_state(instr)))
        del st.stack[-3:]
        st.stack.append(Entry(length))
        if x.owned:
            self._effects.release(instr, [x.value])
        return True

    # object descriptors and getattr

    def object_init(self, instr: DecodedInstr) -> bool:
        st = self._frames.state
        self_entry = st.stack[-1]
        del st.stack[-2:]
        st.stack.append(Entry(self._graph.emit(Const(obj=None, type=_NONE_TYPE))))
        if self_entry.owned and self_entry.value.rep is Rep.REF:
            self._effects.release(instr, [self_entry.value])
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

        frames = self._frames
        scopes = self._scopes
        graph = self._graph
        if self._policy.observed or not all_ref_args(frames, 2):
            return False

        st = frames.state
        obj_e, name_e = st.stack[-2], st.stack[-1]
        if (
            obj_e.value.rep is not Rep.REF or
            obj_e.local is not None or
            isinstance(obj_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)) or
            name_e.value.rep is not Rep.REF or
            name_e.local is not None or
            isinstance(name_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc))
        ):
            return False

        name_cls = frames.known_type(name_e.value)
        if name_cls is not None and name_cls is not str:
            return False

        cur = scopes.next_in_block(instr)
        if cur is None or cur.opinfo.name != 'PUSH_NULL':
            return False

        rel = 1
        saw_ex_args = False
        saw_ex_kw = False
        matched = False
        for _ in range(12):
            cur = scopes.next_in_block(cur)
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

                elif rel == 1 and lv.rep is Rep.REF and not isinstance(
                    lv, (VirtualEmptyDict, VirtualBoundMethod, VirtualFunc),
                ):
                    saw_ex_args = True

                elif lv.rep is not Rep.REF or isinstance(
                    lv, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc),
                ):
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
                if rel == 2 and saw_ex_args and frames.can_elide_empty_kwargs(cur):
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

        state = frames.frame_state(instr)
        if guard_callee is not None:
            held_e, expected = guard_callee
            graph.emit(GuardIs(args=[held_e.value], obj=expected, state=state))

        fn = graph.emit(ResolveMethod(args=[obj_e.value, name_e.value], state=state))
        vbm = graph.emit(VirtualBoundMethod(args=[fn, obj_e.value], obj_owned=obj_e.owned))
        del st.stack[-4:]
        st.stack.append(Entry(vbm, owned=False))
        if guard_callee is not None and guard_callee[0].owned:
            graph.emit(Close(args=[guard_callee[0].value]))
        if name_e.owned:
            self._effects.release(instr, [name_e.value])
        return True

    def object_setattr(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        if self._policy.observed:
            return False

        frames = self._frames
        scopes = self._scopes
        graph = self._graph
        st = frames.state
        body = scopes.inline
        if body is not None and body.resumed is None:
            return False

        owner, name_e, val_e = st.stack[-3], st.stack[-2], st.stack[-1]
        if not (isinstance(name_e.value, Const) and type(name_e.value.obj) is str):
            return False
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False

        cls = frames.known_type(owner.value)
        if cls is None and body is None:
            cal = scopes.profile.read(Callees, instr.offset)
            cls = cal.arg0_cls if cal is not None else None
        if cls is None:
            return False

        iname = sys.intern(name_e.value.obj)
        planned = _rt.plan_field_store(cls, iname, True)
        if planned is None:
            mplan = plan_member_store(cls, iname, via_object_setattr=True)
            if mplan is None or not can_unbox_for_member(frames, val_e, mplan.kind):
                return False

            state = frames.frame_state(instr)
            if guard_callee is not None:
                gc_e, gc_obj = guard_callee
                graph.emit(GuardIs(args=[gc_e.value], obj=gc_obj, state=state))
                graph.pin(gc_obj)

            frames.guard_type(owner.value, cls, mplan.version, state)
            raw_val = unbox_for_member(graph, frames, self._coercer, val_e, mplan.kind, state)
            graph.emit(StoreMember(
                args=[owner.value, raw_val],
                offset=mplan.offset,
                kind=mplan.kind,
                attr=iname,
                cls=cls,
                via_object_setattr=True,
                state=state if mplan.kind in MEMBER_STORE_LEAVES else None,
            ))
            graph.pin(cls)
            del st.stack[-5:]
            st.stack.append(Entry(graph.emit(Const(obj=None, type=_NONE_TYPE))))
            if body is not None and not (not body.in_loop and owner.value is body.ctor_inst):
                body.done = True

            rel_m: list[Value | None] = [
                e.value for e in (owner, val_e) if e.owned and e.value.rep is Rep.REF
            ]
            if guard_callee is not None and guard_callee[0].owned:
                rel_m.append(guard_callee[0].value)
            if rel_m:
                self._effects.release(instr, rel_m)
            return True

        if val_e.local is not None:
            return False

        kind, version, offset = planned
        slot = kind == 'slot'
        if guard_callee is not None:
            gc_e, gc_obj = guard_callee
            graph.emit(GuardIs(args=[gc_e.value], obj=gc_obj, state=frames.frame_state(instr)))
            graph.pin(gc_obj)

        rel_inputs = [owner.value] if owner.owned else []
        if guard_callee is not None and guard_callee[0].owned:
            rel_inputs.append(guard_callee[0].value)

        if val_e.value.rep is not Rep.REF or isinstance(val_e.value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            st.stack[-1] = val_e = frames.as_object(val_e)

        steal = val_e.owned and val_e.value is not owner.value
        if val_e.owned and not steal:
            rel_inputs.append(val_e.value)

        was = graph.emit(StoreField(
            args=[owner.value, val_e.value],
            instr=instr,
            version=version,
            offset=offset,
            attr='' if slot else iname,
            slot=slot,
            keeps=True,
            owned=steal,
            rep=Rep.REF,
            state=frames.frame_state(instr),
        ))
        graph.pin(cls)
        del st.stack[-5:]
        st.stack.append(Entry(graph.emit(Const(obj=None, type=_NONE_TYPE))))

        if body is not None:
            if not (not body.in_loop and owner.value is body.ctor_inst):
                body.done = True
            if body.in_loop:
                self._effects.release(instr, [was, *rel_inputs])
            else:
                body.deferred.append(was)
                self._effects.release(instr, rel_inputs)

        else:
            self._effects.release(instr, [was, *rel_inputs])

        return True

    def object_delattr(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        policy = self._policy
        if policy.observed:
            return False

        frames = self._frames
        scopes = self._scopes
        graph = self._graph
        effects = self._effects
        st = frames.state
        if not policy.can_call_out(instr):
            return False

        owner, name_e = st.stack[-2], st.stack[-1]
        if not (isinstance(name_e.value, Const) and type(name_e.value.obj) is str):
            return False
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False

        cls = frames.known_type(owner.value)
        if cls is None and scopes.inline is None:
            cal = scopes.profile.read(Callees, instr.offset)
            cls = cal.arg0_cls if cal is not None else None
        if cls is None:
            return False

        attr = sys.intern(name_e.value.obj)
        plan = plan_delete_via_object(cls, attr)
        if plan is None:
            return False

        if guard_callee is not None:
            gc_e, gc_obj = guard_callee
            graph.emit(GuardIs(args=[gc_e.value], obj=gc_obj, state=frames.frame_state(instr)))
            graph.pin(gc_obj)

        effects.call_out()
        owner = st.stack[-2]
        then = scopes.after(instr)
        state = frames.frame_state(instr, next_instr=then)
        frames.guard_type(owner.value, cls, plan.version, state)
        graph.pin(attr)
        res = graph.emit(DeleteField(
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
            effects.release(instr, rel)
        effects.ran_python(then)
        return True

    def object_getattribute(
            self,
            instr: DecodedInstr,
            *,
            is_method: bool,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        """
        `object.__getattribute__(owner, name)` (or `super().__getattribute__(name)` resolved to
        `object.__getattribute__`): lock-free `(tp_version_tag, immortal_name)` per-site cache with cold
        `PyObject_GenericGetAttr` fallback.
        """

        policy = self._policy
        scopes = self._scopes
        if policy.observed or scopes.inline is not None or not policy.can_call_out(instr):
            return False

        then = scopes.after(instr)

        frames = self._frames
        graph = self._graph
        st = frames.state
        window_size = 3 if is_method else 4
        if len(st.stack) < window_size:
            return False

        owner_e = st.stack[-2]
        name_e = st.stack[-1]
        if owner_e.local is not None or name_e.local is not None:
            return False
        if (
            is_virtual_value(owner_e.value) and
            not isinstance(owner_e.value, (VirtualTuple, VirtualEmptyDict))
        ) or (
            is_virtual_value(name_e.value) and
            not isinstance(name_e.value, (VirtualTuple, VirtualEmptyDict))
        ):
            return False

        if owner_e.value.rep is not Rep.REF or is_virtual_value(owner_e.value):
            owner_e = st.stack[-2] = frames.as_object(owner_e)
        if name_e.value.rep is not Rep.REF or is_virtual_value(name_e.value):
            name_e = st.stack[-1] = frames.as_object(name_e)

        state = frames.frame_state(instr)
        if guard_callee is not None:
            gc_e, gc_obj = guard_callee
            graph.emit(GuardIs(args=[gc_e.value], obj=gc_obj, state=state))
            graph.pin(gc_obj)

        res = graph.emit(ObjectGetAttr(
            args=[owner_e.value, name_e.value],
            instr=instr,
            window_size=window_size,
            next_offset=then.resume_offset,
            state=state,
        ))
        st.clear_types()
        del st.stack[-window_size:]
        st.stack.append(Entry(res, owned=True))

        rel = [e.value for e in (owner_e, name_e) if e.owned and e.value.rep is Rep.REF]
        if guard_callee is not None and guard_callee[0].owned:
            rel.append(guard_callee[0].value)
        if rel:
            self._effects.release(instr, rel)
        return True

    def getattr_default(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        """
        3-arg `builtins.getattr(owner, const_name, default)`: lock-free per-site `tp_version_tag` cache covering
        both present attributes and proven-absent attributes (`ATTR_ABSENT`), with cold `PyObject_GetOptionalAttr`
        fallback.
        """

        policy = self._policy
        scopes = self._scopes
        if policy.observed or scopes.inline is not None or not policy.can_call_out(instr):
            return False

        then = scopes.after(instr)

        frames = self._frames
        graph = self._graph
        st = frames.state
        if len(st.stack) < 5:
            return False

        owner_e, name_e, def_e = st.stack[-3], st.stack[-2], st.stack[-1]
        if not (isinstance(name_e.value, Const) and type(name_e.value.obj) is str):
            return False
        if owner_e.local is not None or def_e.local is not None:
            return False
        if (
            is_virtual_value(owner_e.value) and
            not isinstance(owner_e.value, (VirtualTuple, VirtualEmptyDict))
        ) or (
            is_virtual_value(def_e.value) and
            not isinstance(def_e.value, (VirtualTuple, VirtualEmptyDict))
        ):
            return False

        if owner_e.value.rep is not Rep.REF or is_virtual_value(owner_e.value):
            owner_e = st.stack[-3] = frames.as_object(owner_e)
        if def_e.value.rep is not Rep.REF or is_virtual_value(def_e.value):
            def_e = st.stack[-1] = frames.as_object(def_e)

        attr = sys.intern(name_e.value.obj)
        graph.pin(attr)
        state = frames.frame_state(instr)
        if guard_callee is not None:
            gc_e, gc_obj = guard_callee
            graph.emit(GuardIs(args=[gc_e.value], obj=gc_obj, state=state))
            graph.pin(gc_obj)

        res = graph.emit(GetAttrDefault(
            args=[owner_e.value, def_e.value],
            instr=instr,
            attr=attr,
            window_size=5,
            next_offset=then.resume_offset,
            state=state,
        ))
        st.clear_types()
        del st.stack[-5:]
        st.stack.append(Entry(res, owned=True))

        rel = [e.value for e in (owner_e, def_e) if e.owned and e.value.rep is Rep.REF]
        if guard_callee is not None and guard_callee[0].owned:
            rel.append(guard_callee[0].value)
        if rel:
            self._effects.release(instr, rel)
        return True
