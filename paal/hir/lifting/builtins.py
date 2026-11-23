"""
Instructions on objects of the builtin types, typed: a truth test answered by a size or a sign, a subscript of a
tuple, a list or a str by an int.

The operand's type is what the lifter knows of it - or what the profile has seen, held by a guard that leaves to the
interpreter. What is then read is where the type keeps it: nothing is called that could run Python, so these forms
stand in a body spliced into its caller as well as anywhere else (where an instruction left to the interpreter's own
helper stops the splice).
"""
import collections
import types

from ... import _rt
from ...bytecode.decoding import DecodedInstr
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstInt
from ..ir.ops import Contains
from ..ir.ops import DictItem
from ..ir.ops import GetIter
from ..ir.ops import GuardIs
from ..ir.ops import IntCompare
from ..ir.ops import Item
from ..ir.ops import Null
from ..ir.ops import Truth
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value
from .rules import Lifting
from .tracking import Entry


##


# the types whose truth is a word of the object's (ops.Truth), and those an int subscripts (ops.Item)
TRUTHS: frozenset[type] = frozenset({list, tuple, str, bytes, bytearray, dict, set, frozenset, collections.deque, int})
ITEMS: frozenset[type] = frozenset({tuple, list, str})
# key types whose hash and equality are pure C and never invoke user Python
_PURE_KEYS: frozenset[type] = frozenset({str, int, type, bool, type(None)})
# built-in iterable types whose tp_iter is pure C and never runs Python
_PURE_ITERS: frozenset[type] = frozenset({
    list, tuple, range, dict, str, bytes, bytearray, set, frozenset, collections.deque, types.GeneratorType,
})
_ITER_TYPES: dict[type, type] = {
    list: type(iter([])),
    tuple: type(iter(())),
    range: type(iter(range(0))),
    dict: type(iter({})),
    str: type(iter('')),
    bytes: type(iter(b'')),
    bytearray: type(iter(bytearray())),
    set: type(iter(set())),
    frozenset: type(iter(frozenset())),
    collections.deque: type(iter(collections.deque())),
    types.GeneratorType: types.GeneratorType,
}

# BINARY_OP's oparg for `x[i]` (NB_SUBSCR)
SUBSCR = 26


class BuiltinRules:
    def __init__(self, lifting: Lifting) -> None:
        super().__init__()

        self._l = lifting

    def _exactly(self, v: Value, cls: type, state: FrameState) -> bool:
        """Hold `v` to being exactly a `cls` - by a guard, where it is not known to be. False: not here."""

        lf = self._l
        if lf.known_type(v) is cls:
            return True
        version = _rt.type_version(cls)
        if not version:
            return False
        lf.guard_type(v, cls, version, state)
        return True

    def truth(self, instr: DecodedInstr) -> bool:
        """TO_BOOL of a number, of None, or of an object whose type keeps its truth in a word."""

        lf = self._l
        st = lf.state
        top = st.stack[-1]
        v = top.value
        if v.rep is Rep.INT:
            st.stack[-1] = Entry(lf.emit(IntCompare(cond='ne', args=[v, lf.emit(ConstInt(value=0))])))
            return True
        if v.rep is not Rep.REF or top.local is not None:
            return False
        seen = lf.profile.operand_types(instr.offset)
        cls = lf.taken_for(top, seen[0] if seen else None)
        state = lf.frame_state(instr)
        flag: Value
        if cls is type(None):
            if not (isinstance(v, Const) and v.obj is None):
                lf.emit(GuardIs(args=[v], obj=None, state=state))
            flag = lf.emit(ConstBool(value=False))
        elif cls in TRUTHS and self._exactly(v, cls, state):
            flag = lf.emit(Truth(kind=cls, args=[v]))
        else:
            return False
        st.stack[-1] = Entry(flag)
        if top.owned:
            lf.release(instr, [v])
        return True

    def get_iter(self, instr: DecodedInstr) -> bool:
        """GET_ITER of an exact built-in iterable whose tp_iter is pure C and never runs Python."""

        lf = self._l
        st = lf.state
        top = st.stack[-1]
        v = top.value
        if v.rep is not Rep.REF or top.local is not None:
            return False
        seen = lf.profile.operand_types(instr.offset)
        cls = lf.taken_for(top, seen[0] if seen else None)
        if cls not in _PURE_ITERS:
            return False
        state = lf.frame_state(instr)
        if not self._exactly(v, cls, state):
            return False
        it = lf.emit(GetIter(kind=cls, args=[v], type=_ITER_TYPES[cls]))
        st.stack[-1] = Entry(it, owned=True)
        if top.owned:
            lf.release(instr, [v])
        return True

    def _guard_pure_key(self, v: Value, cls: type, state: FrameState) -> bool:
        if cls is type(None):
            if not (isinstance(v, Const) and v.obj is None):
                self._l.emit(GuardIs(args=[v], obj=None, state=state))
            return True
        return self._exactly(v, cls, state)

    def subscript(self, instr: DecodedInstr) -> bool:
        """BINARY_OP `[]` of a tuple, a list or a str by an int, or a dict by a pure built-in key."""

        lf = self._l
        st = lf.state
        container, index = st.stack[-2], st.stack[-1]
        if container.value.rep is not Rep.REF or container.local is not None:
            return False
        seen = lf.profile.operand_types(instr.offset) or (None, None)
        kind = lf.taken_for(container, seen[0])
        if kind is dict:
            if lf.inline is None:
                return False
            if index.value.rep is not Rep.REF or index.local is not None:
                return False
            key_cls = lf.taken_for(index, seen[1])
            if key_cls not in _PURE_KEYS:
                return False
            state = lf.frame_state(instr)
            if not self._exactly(container.value, dict, state) or not self._guard_pure_key(index.value, key_cls, state):
                return False
            item = lf.emit(DictItem(args=[container.value, index.value], state=state))
            del st.stack[-2:]
            st.stack.append(Entry(item, owned=True))
            lf.release(instr, [e.value for e in (container, index) if e.owned and e.value.rep is Rep.REF])
            return True
        if kind not in ITEMS or lf.taken_for(index, seen[1]) is not int:
            return False
        state = lf.frame_state(instr)
        if not self._exactly(container.value, kind, state):
            return False
        item = lf.emit(Item(
            kind=kind,
            args=[container.value, lf.int_of(index, state)],
            type=str if kind is str else None,
            state=state,
        ))
        del st.stack[-2:]
        st.stack.append(Entry(item, owned=True))
        lf.release(instr, [e.value for e in (container, index) if e.owned and e.value.rep is Rep.REF])
        return True

    def contains(self, instr: DecodedInstr) -> bool:
        """CONTAINS_OP for pure built-in cases (`str in str`, pure key in exact `dict` or constant `frozenset`)."""

        lf = self._l
        st = lf.state
        needle, haystack = st.stack[-2], st.stack[-1]
        if needle.value.rep is not Rep.REF or needle.local is not None or \
                haystack.value.rep is not Rep.REF or haystack.local is not None:
            return False
        seen = lf.profile.operand_types(instr.offset) or (None, None)
        nt, ht = lf.taken_for(needle, seen[0]), lf.taken_for(haystack, seen[1])
        state = lf.frame_state(instr)
        kind: type | None = None
        if ht is str and nt is str:
            if self._exactly(haystack.value, str, state) and self._exactly(needle.value, str, state):
                kind = str
        elif ht is dict and nt in _PURE_KEYS and lf.inline is not None:
            if self._exactly(haystack.value, dict, state) and self._guard_pure_key(needle.value, nt, state):
                kind = dict
        elif (
                isinstance(haystack.value, Const) and type(haystack.value.obj) is frozenset and
                nt in _PURE_KEYS and all(type(elem) in _PURE_KEYS for elem in haystack.value.obj)
        ):
            if self._guard_pure_key(needle.value, nt, state):
                kind = frozenset
        if kind is None:
            return False
        flag = lf.emit(Contains(
            kind=kind, negate=bool(instr.oparg & 1), args=[needle.value, haystack.value], state=state))
        del st.stack[-2:]
        st.stack.append(Entry(flag))
        lf.release(instr, [e.value for e in (needle, haystack) if e.owned and e.value.rep is Rep.REF])
        return True

    def classes_asked_about(self, instr: DecodedInstr) -> bool:
        """
        BUILD_TUPLE of constants that is, at once, `isinstance`'s second argument - `isinstance(x, (str, int))`,
        whose names are globals, so the tuple is made at every call. `isinstance` reads its items and lets it go:
        nothing else ever sees it, so nothing can tell one made now, once, from one made each time - and the
        tuple is a constant, of this code's own. (What the call can then keep of its answers: ops.IsInstance.)
        """

        lf = self._l
        st = lf.state
        n = instr.oparg
        call = lf.next_in_block(instr)
        if not n or call is None or call.opinfo.name != 'CALL' or call.oparg != 2 or len(st.stack) < n + 3:
            return False
        callee, nothing = st.stack[-(n + 3)].value, st.stack[-(n + 2)].value
        if not (isinstance(callee, Const) and callee.obj is isinstance and isinstance(nothing, Null)):
            return False
        items = st.stack[len(st.stack) - n:]
        if not all(isinstance(e.value, Const) for e in items):
            return False
        asked = tuple(e.value.obj for e in items)  # type: ignore[attr-defined]
        lf.pin(asked)
        del st.stack[len(st.stack) - n:]
        st.stack.append(Entry(lf.emit(Const(obj=asked, type=tuple))))
        return True
