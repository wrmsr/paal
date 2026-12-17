"""Loop analysis, numeric return inference, and SSA block join / phi construction."""
import array as _array
import sys
import types
import typing as ta

from .... import _rt
from ....bytecode.codeattrs import code_bytes
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedInstr
from ....bytecode.decoding import UnsupportedError
from ....bytecode.decoding import decode
from ....utils import check
from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.graphs import Jump
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import IntArithObj
from ...ir.ops import IntBitop
from ...ir.ops import IntUnary
from ...ir.ops import LoadLocal
from ...ir.ops import Null
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.reps import Rep
from ...ir.values import Phi
from ...ir.values import Value
from ...profiling.kinds.callees import Callees
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.receivers import Receivers
from ..builtins import SUBSCR
from ..errors import HirUnsupportedError
from ..plans import plan_property
from ..tracking import IMMUTABLE_TYPES
from ..tracking import NUMBERS
from ..tracking import SAFE
from ..tracking import Entry
from ..tracking import Local
from ..tracking import Safe
from ..tracking import State
from ..tracking import TypeFact
from ..tracking import Unbound
from ..tracking import is_pending
from .constants import _ARITH
from .constants import _COMMON_CONSTANTS
from .constants import _COMPACT_LIMIT
from .constants import _INT_ARITH
from .constants import _INT_ONLY_OPS
from .constants import _LEN_ML
from .constants import _LOCAL_WRITERS
from .constants import _MAX_NUMBER_LOCALS
from .constants import _SLOT_WRITERS
from .constants import _STORES
from .constants import _ZERO
from .constants import _Arrival
from .constants import _Join


if ta.TYPE_CHECKING:
    from .core import Lifter


##


_NON_NUM_PREV = frozenset({
    'LOAD_CONST',
    'LOAD_COMMON_CONSTANT',
    'BUILD_LIST',
    'BUILD_TUPLE',
    'BUILD_MAP',
    'BUILD_SET',
    'BUILD_SLICE',
    'BUILD_STRING',
    'MAKE_FUNCTION',
    'FORMAT_SIMPLE',
    'FORMAT_WITH_SPEC',
})


def _invalid_for_predicted_rep(rep: Rep, vals: ta.Sequence[Local]) -> bool:
    if rep is Rep.INT:
        return any(
            isinstance(v, (IntBitop, IntUnary, IntArithObj)) or
            (
                isinstance(v, Const) and
                (
                    type(v.obj) is not int or
                    not (-_COMPACT_LIMIT < v.obj < _COMPACT_LIMIT)
                )
            ) or
            (
                isinstance(v, Value) and
                v.type is not None and
                v.type is not int
            )
            for v in vals
        )

    if rep is Rep.FLOAT:
        return any(
            (isinstance(v, Const) and type(v.obj) is not float) or
            (isinstance(v, Value) and v.type is not None and v.type is not float)
            for v in vals
        )

    return False


@dc.dataclass(slots=True)
class _LocalJoinInfo:
    vals: list[Local]
    bound: bool
    rep: Rep | None
    droppable: bool
    stored: bool
    predicted: Rep | None
    lives: list[Value | None]
    flagged: bool
    same_local: bool
    same_pending_val: Value | None


class JoinAndLoopLifter:
    """Loop local-number scanning, CFG edges, phi construction, and inlined-body joins."""

    def __init__(self, lifter: Lifter) -> None:
        super().__init__()
        self._lf = lifter

    # loop numeric inference

    def _return_prev_rep(
            self,
            code: types.CodeType,
            instrs: ta.Sequence[DecodedInstr],
            idx: int,
            cprof: ta.Any,
            c_big: ta.Container[int],
            c_despec: ta.Container[int],
    ) -> Rep | None:
        p = instrs[idx - 1]
        pn = p.opinfo.name
        if pn == 'LOAD_SMALL_INT':
            return Rep.INT

        if pn == 'LOAD_CONST':
            c = code.co_consts[p.oparg]
            if type(c) is int and -_COMPACT_LIMIT < c < _COMPACT_LIMIT:
                return Rep.INT
            if type(c) is float:
                return Rep.FLOAT
            return None

        if pn == 'LOAD_ATTR' and not (p.oparg & 1) and cprof is not None and p.offset not in c_despec:
            recv = cprof.read(Receivers, p.offset)
            if recv is not None and recv.one is not None:
                pm = _rt.plan_member_attr(recv.one, sys.intern(code.co_names[p.oparg >> 1]))
                if pm is not None:
                    mkind = pm[2]
                    if mkind in ('i8', 'u8', 'i16', 'u16', 'i32', 'u32'):
                        return Rep.INT
                    if mkind in ('f32', 'f64'):
                        return Rep.FLOAT
            return None

        if pn == 'CALL' and cprof is not None and p.offset not in c_despec:
            cal = cprof.read(Callees, p.offset)
            if cal is not None and cal.kind == 'builtin' and cal.addr == _LEN_ML:
                return Rep.INT
            return None

        if pn != 'BINARY_OP':
            return None

        if p.oparg == SUBSCR:
            if (
                    cprof is not None and
                    p.offset not in c_big and
                    p.offset not in c_despec and
                    not cprof.operand_big_int(p.offset)
            ):
                seen = cprof.operand_types(p.offset)
                if seen is not None and len(seen) == 2 and seen[0] is _array.array and seen[1] is int:
                    elem = cprof.operand_array_elem(p.offset)
                    if elem is int:
                        return Rep.INT
                    if elem is float:
                        return Rep.FLOAT
            return None

        if _INT_ONLY_OPS.get(p.oparg) in ('and', 'or', 'xor', 'lshift', 'rshift', 'floordiv', 'mod'):
            if cprof is None or (p.offset not in c_big and not cprof.operand_big_int(p.offset)):
                return Rep.INT
            return None

        aop = _ARITH.get(p.oparg)
        if aop is None:
            return None

        if aop in ('add', 'sub') and idx >= 2:
            pp = instrs[idx - 2]
            if pp.opinfo.name == 'LOAD_SMALL_INT':
                return Rep.INT
            if pp.opinfo.name == 'LOAD_CONST' and type(code.co_consts[pp.oparg]) is int:
                return Rep.INT

        if (
                cprof is not None and
                p.offset not in c_big and
                p.offset not in c_despec and
                not cprof.operand_big_int(p.offset)
        ):
            seen = cprof.operand_types(p.offset)
            if seen is not None and len(seen) == 2 and set(seen) <= {int, float}:
                if float in seen or aop == 'div':
                    return Rep.FLOAT
                if aop in _INT_ARITH:
                    return Rep.INT

        return None

    def code_returns_rep(self, code: types.CodeType) -> Rep | None:
        """
        Return `Rep.INT` or `Rep.FLOAT` for tiny pure functions whose every `RETURN_VALUE` is immediately fed by a
        uniform primitive int/float op, literal, unboxed `PyMemberDef`, `len(...)`, or profiled `array.array` subscript.
        """

        if len(code_bytes(code)) > 96:
            return None
        try:
            dec = decode(code, refuse_instrumented=True)
        except UnsupportedError:
            return None

        lf = self._lf
        cprof = lf._profiles(code) if lf._profiles is not None else None  # noqa: SLF001
        c_big: ta.Container[int] = getattr(cprof, 'big_ints', ()) if cprof is not None else ()
        c_despec: ta.Container[int] = getattr(cprof, 'despecialized', ()) if cprof is not None else ()
        instrs = sorted(dec.instrs, key=lambda i: i.offset)
        out: Rep | None = None

        for idx, ins in enumerate(instrs):
            if ins.opinfo.name != 'RETURN_VALUE':
                continue
            if idx == 0:
                return None
            rep = self._return_prev_rep(code, instrs, idx, cprof, c_big, c_despec)
            if rep is None:
                return None
            if out is None:
                out = rep
            elif out is not rep:
                return None

        return out

    def number_fed(self, store: DecodedInstr) -> Rep | None:
        """What kind of machine number the instruction laid out before a store leaves, going by the profile."""

        lf = self._lf
        at = lf._at[store.offset]  # noqa: SLF001
        if at == 0:
            return None
        prev = lf._ordered[at - 1]  # noqa: SLF001
        pname = prev.opinfo.name
        if pname == 'LOAD_SMALL_INT':
            return Rep.INT

        if pname == 'LOAD_COMMON_CONSTANT':
            return Rep.INT if type(_COMMON_CONSTANTS[prev.oparg]) is int else None

        if pname == 'LOAD_CONST':
            c = lf._code.co_consts[prev.oparg]  # noqa: SLF001
            if type(c) is int and -_COMPACT_LIMIT < c < _COMPACT_LIMIT:
                return Rep.INT
            if type(c) is float:
                return Rep.FLOAT
            return None

        if pname == 'UNARY_NEGATIVE':
            if prev.offset in lf._big_ints:  # noqa: SLF001
                return None
            seen_u = lf._profile.operand_types(prev.offset)  # noqa: SLF001
            if seen_u == (int,):
                return Rep.INT
            if seen_u == (float,):
                return Rep.FLOAT
            return None

        if pname == 'LOAD_ATTR' and not (prev.oparg & 1):
            recv = lf._profile.read(Receivers, prev.offset)  # noqa: SLF001
            if recv is not None and recv.one is not None:
                attr_name = sys.intern(lf._code.co_names[prev.oparg >> 1])  # noqa: SLF001
                pm = _rt.plan_member_attr(recv.one, attr_name)
                if pm is not None:
                    mkind = pm[2]
                    if mkind in ('i8', 'u8', 'i16', 'u16', 'i32', 'u32'):
                        return Rep.INT
                    if mkind in ('f32', 'f64'):
                        return Rep.FLOAT
                prop = plan_property(recv.one, attr_name)
                if prop is not None:
                    return self.code_returns_rep(prop.getter.__code__)
            return None

        if pname == 'CALL':
            bplan = lf._calls._plans.builtin.get(prev.offset)  # noqa: SLF001
            if bplan is not None and bplan.kind == 'len':
                return Rep.INT
            cal = lf._profile.read(Callees, prev.offset)  # noqa: SLF001
            if cal is not None and cal.kind == 'function' and cal.code is not None:
                return self.code_returns_rep(cal.code)
            return None

        if pname != 'BINARY_OP':
            return None
        if prev.offset in lf._big_ints or lf._profile.operand_big_int(prev.offset):  # noqa: SLF001
            return None

        if prev.oparg == SUBSCR:
            seen = lf._profile.operand_types(prev.offset)  # noqa: SLF001
            if seen is not None and len(seen) == 2 and seen[0] is _array.array and seen[1] is int:
                return Rep.INT if lf.array_elem_kind(prev) is int else Rep.FLOAT
            return None

        op = _ARITH.get(prev.oparg)
        if op is None:
            if _INT_ONLY_OPS.get(prev.oparg) is not None:
                seen = lf._profile.operand_types(prev.offset)  # noqa: SLF001
                if seen is not None and len(seen) == 2 and seen[0] is int and seen[1] is int:
                    return Rep.INT
            return None

        seen = lf._profile.operand_types(prev.offset)  # noqa: SLF001
        if seen is None or len(seen) != 2:
            return None

        if set(seen) <= {int, float}:
            if float in seen or op == 'div':
                return Rep.FLOAT
            return Rep.INT if op in _INT_ARITH else None

        nums = lf._profile.operand_numbers(prev.offset)  # noqa: SLF001
        if (
                nums is not None and
                len(nums) == 2 and
                (seen[0] in (int, float) or nums[0]) and
                (seen[1] in (int, float) or nums[1]) and
                (op == 'div' or float in seen)
        ):
            return Rep.FLOAT

        return None

    def _is_unprofiled_int_recurrence(self, idx: int, at_i: int, prev_ins: DecodedInstr) -> bool:
        lf = self._lf
        if (
                prev_ins.opinfo.name != 'BINARY_OP' or
                prev_ins.offset in lf._big_ints or  # noqa: SLF001
                lf._profile.operand_big_int(prev_ins.offset) or  # noqa: SLF001
                at_i < 3
        ):
            return False

        ot_seen = lf._profile.read(OperandTypes, prev_ins.offset)  # noqa: SLF001
        if not (
                ot_seen is None or
                (
                    len(ot_seen) == 2 and
                    ot_seen[0].types == 0 and
                    (ot_seen[1].types == 0 or ot_seen[1].cls is int)
                )
        ):
            return False

        prev2 = lf._ordered[at_i - 2]  # noqa: SLF001
        prev3 = lf._ordered[at_i - 3]  # noqa: SLF001
        rhs_int = (
            prev2.opinfo.name == 'LOAD_SMALL_INT' or
            (
                prev2.opinfo.name == 'LOAD_CONST' and
                type(lf._code.co_consts[prev2.oparg]) is int and  # noqa: SLF001
                -_COMPACT_LIMIT < lf._code.co_consts[prev2.oparg] < _COMPACT_LIMIT  # noqa: SLF001
            )
        )
        lhs_same = (
            prev3.opinfo.name in ('LOAD_FAST', 'LOAD_FAST_BORROW', 'LOAD_FAST_CHECK') and
            prev3.oparg == idx
        )
        return (
            rhs_int and
            lhs_same and
            (
                _INT_ONLY_OPS.get(prev_ins.oparg) is not None or
                _ARITH.get(prev_ins.oparg) in ('add', 'sub')
            )
        )

    def _analyze_loop_body(self, header: str, body: set[str]) -> None:
        lf = self._lf
        found: dict[int, Rep | None] = {}
        arith_fed: set[int] = set()
        conflicts: set[int] = set()
        seen_unknown: set[int] = set()
        unprof_int: set[int] = set()

        def note_conflict(index: int) -> None:
            conflicts.add(index)
            found[index] = None

        def note(index: int, rep: Rep | None, *, is_arith: bool = False, definite_non_num: bool = False) -> None:
            if definite_non_num:
                note_conflict(index)
                return
            if index in conflicts:
                found[index] = None
                return
            if rep is not None:
                prev_rep = found.get(index)
                if prev_rep is not None and prev_rep is not rep:
                    note_conflict(index)
                    return
                found[index] = rep
                if is_arith:
                    arith_fed.add(index)
            else:
                # Unknown store (e.g. `pos, esc = parse_escape(...)`): keep a `BINARY_OP` / `UNARY_NEGATIVE`
                # numeric loop counter unboxed (`_number_of` unboxes the cold incoming edge once); otherwise
                # leave `None` so constant-only mixed stores don't over-speculate.
                found.setdefault(index, None)

        for label in body:
            for instr in lf._by_label[label].instrs:  # noqa: SLF001
                name = instr.opinfo.name
                if name in _STORES:
                    idx = _STORES[name](instr.oparg)
                    fed = self.number_fed(instr)
                    at_i = lf._at[instr.offset]  # noqa: SLF001
                    prev_ins = lf._ordered[at_i - 1] if at_i > 0 else None  # noqa: SLF001
                    prev_name = prev_ins.opinfo.name if prev_ins is not None else ''
                    if fed is None and prev_ins is not None and self._is_unprofiled_int_recurrence(idx, at_i, prev_ins):
                        fed = Rep.INT
                        unprof_int.add(idx)

                    is_arith = fed is not None and prev_name in ('BINARY_OP', 'UNARY_NEGATIVE', 'LOAD_ATTR', 'CALL')
                    def_non_num = fed is None and prev_name in _NON_NUM_PREV
                    if fed is None and not def_non_num:
                        seen_unknown.add(idx)
                    note(idx, fed, is_arith=is_arith, definite_non_num=def_non_num)
                    if name == 'STORE_FAST_STORE_FAST':
                        idx2 = instr.oparg & 15
                        seen_unknown.add(idx2)
                        note(idx2, None)  # (the second value down: nothing is read off for it)

                elif name in _SLOT_WRITERS:
                    note_conflict(instr.oparg)

                elif name in _LOCAL_WRITERS:
                    for index in range(lf._nlocalsplus):  # noqa: SLF001
                        note_conflict(index)

        # Drop speculative unboxing for locals that had unknown stores unless actively fed by arithmetic
        # (or when speculation is off).
        for idx in seen_unknown:
            if not lf._speculates or idx not in arith_fed:  # noqa: SLF001
                found[idx] = None

        if lf._observed or any(  # noqa: SLF001
                lf._by_label[label].instrs[-1].opinfo.control == 'yield' or  # noqa: SLF001
                label in lf._handlers or  # noqa: SLF001
                label in lf._landing_entries or  # noqa: SLF001
                any(lbl == label for lbl, _, _ in lf._landings.values())  # noqa: SLF001
                for label in body
        ):
            # The loop is left and come back into - a generator's, at a yield; any, at a handler. Its first
            # block is no longer the one way in, and what was known before the loop is not known where it is
            # come back into. No local is taken to be on the way back what it was on the way in: each is a
            # phi, or read from the frame.
            lf._loop_reentered.add(header)  # noqa: SLF001
            for index in range(lf._nlocalsplus):  # noqa: SLF001
                found.setdefault(index, None)

        if lf._by_label[header].instrs[0].offset in lf._despecialized:  # noqa: SLF001
            found = dict.fromkeys(found)  # (stored to in the loop, and that is all that is said of each)
        lf._loops[header] = found  # noqa: SLF001
        lf._loop_unprofiled_ints[header] = unprof_int  # noqa: SLF001
        lf._loop_members[header] = frozenset(body)  # noqa: SLF001

    def scan_loops(self, order: list[DecodedBlock]) -> None:
        """
        For each block an edge comes back to: the locals stored to in the loop - every block that reaches the edge's
        source without passing through that block.
        """

        lf = self._lf
        position = {b.label: at for at, b in enumerate(order)}
        preds: dict[str, list[str]] = {}
        for b in order:
            for s in lf._control.ways(b):  # noqa: SLF001
                preds.setdefault(s, []).append(b.label)

        members: dict[str, set[str]] = {}
        for b in order:
            for s in lf._control.ways(b):  # noqa: SLF001
                if position[s] > position[b.label]:
                    continue
                body = members.setdefault(s, {s})
                work = [b.label]
                while work:
                    label = work.pop()
                    if label in body:
                        continue
                    body.add(label)
                    work.extend(preds.get(label, ()))

        for header, body in members.items():
            self._analyze_loop_body(header, body)

        lf._loop_number_locals = frozenset(  # noqa: SLF001
            index for found in lf._loops.values() for index, rep in found.items() if rep is not None  # noqa: SLF001
        )

    # inlined-body meet

    def meet(self, block: Block, ends: ta.Sequence[tuple[Block, State]]) -> State:
        """
        The state `block` is entered with where the ways out of a spliced body come together: each of `ends` jumps
        to it. A stack entry that differs by the way is a phi; a local that does is put in the frame and read from
        there.
        """

        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        first = ends[0][1]
        mask = 0
        for _, s in ends:
            mask |= s.needs_frame_guard_mask
        st = State(
            [],
            [],
            {k: v for k, v in first.ints.items() if all(s.ints.get(k) is v for _, s in ends)},
            {k: v for k, v in first.floats.items() if all(s.floats.get(k) is v for _, s in ends)},
            {k: v for k, v in first.types.items() if all(s.types.get(k) == v for _, s in ends)},
            {},
            {k: v for k, v in first.poly_types.items() if all(s.poly_types.get(k) == v for _, s in ends)},
            mask,
        )
        for index in range(len(first.locals)):
            vals = [s.locals[index] for _, s in ends]
            flags = [s.live.get(index) for _, s in ends]
            if all(v is vals[0] for v in vals) and all(f is flags[0] for f in flags):
                st.locals.append(vals[0])
                if flags[0] is not None:
                    st.live[index] = flags[0]
                if vals[0] is None:
                    st.needs_frame_guard_mask &= ~(1 << index)
                continue

            for end, s in ends:
                if is_pending(s.locals[index]):
                    lf._materialize_local(index, block=end, state=s)  # noqa: SLF001

            st.locals.append(None)
            st.needs_frame_guard_mask &= ~(1 << index)

        for depth in range(len(first.stack)):
            self._meet_stack_slot(block, ends, st, depth)

        for end, _ in ends:
            end.term = ar.alloc(Jump, target=block)
            block.preds.append(end)

        return st

    def _meet_stack_slot(
            self,
            block: Block,
            ends: ta.Sequence[tuple[Block, State]],
            st: State,
            depth: int,
    ) -> None:
        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        entries = [s.stack[depth] for _, s in ends]
        head = entries[0]
        if all(e.value is head.value and e.owned == head.owned and e.local == head.local for e in entries):
            st.stack.append(dc.replace(head))
            return

        if (
                isinstance(head.value, Const) and
                all(
                    isinstance(e.value, Const) and
                    e.value.obj is head.value.obj and
                    e.local is None
                    for e in entries
                )
        ):
            st.stack.append(Entry(lf._emit(ar.alloc(  # noqa: SLF001
                Const, obj=head.value.obj, type=head.value.type,
            ), block=block)))
            return

        if isinstance(head.value, Null) and all(isinstance(e.value, Null) and e.local is None for e in entries):
            st.stack.append(Entry(lf._emit(ar.alloc(Null), block=block)))  # noqa: SLF001
            return

        reps = {e.value.rep for e in entries}
        phi = ta.cast(Phi, lf._graph.add(ar.alloc(Phi, rep=Rep.REF)))  # noqa: SLF001
        if len(reps) == 1 and head.value.rep is not Rep.REF and all(e.local is None for e in entries):
            phi.rep = head.value.rep
            phi.incoming = [e.value for e in entries]
            st.stack.append(Entry(phi))
        else:
            phi.incoming = [lf._owned(e, block=end, state=s) for (end, s), e in zip(ends, entries)]  # noqa: SLF001
            st.stack.append(Entry(phi, owned=True))

        kinds = {v.type for v in phi.incoming}
        if len(kinds) == 1:
            phi.type = next(iter(kinds))

        if phi.rep is Rep.REF:
            inc_tfs: list[TypeFact | None] = []
            for (_, s), e, inc_v in zip(ends, entries, phi.incoming):
                tf = s.types.get(e.value) or s.types.get(inc_v)
                if tf is None:
                    t_cls = inc_v.type or e.value.type
                    if t_cls is not None and t_cls in IMMUTABLE_TYPES:
                        t_ver = _rt.type_version(t_cls)
                        if t_ver:
                            tf = TypeFact(t_cls, t_ver)
                inc_tfs.append(tf)

            head_tf = inc_tfs[0]
            if head_tf is not None and head_tf.version and all(t == head_tf for t in inc_tfs):
                st.types[phi] = head_tf
                phi.type = head_tf.cls

        block.phis.append(phi)

    # edges & joins

    def edge(self, source: Block, label: str, state: State, *, two_way: bool) -> Block:
        """
        Record that `source` goes to the block `label` with `state`; the block its terminator names for that. Where
        several edges meet, an edge whose source has another way to go gets a block of its own: what its values need
        done to them to be the phis' is done there.
        """

        lf = self._lf
        target = lf._blocks[label]  # noqa: SLF001
        if lf._preds[label] == 1:  # noqa: SLF001
            lf._entry_states[label] = state  # noqa: SLF001
            target.preds = [source]
            return target

        join = lf._joins.setdefault(label, _Join())  # noqa: SLF001
        if two_way:
            edge = lf._graph.new_block('edge')  # noqa: SLF001
            edge.preds = [source]
            edge.loop = source.loop
            edge.term = lf._arena.alloc(Jump, target=target)  # noqa: SLF001
        else:
            edge = source

        arrival = _Arrival(edge, state.copy())
        join.arrivals.append(arrival)
        if join.opened:  # a back edge: the block is lifted, its phis are waiting for this
            self.feed(label, join, arrival)
        return edge if two_way else target

    def number_of(self, index: int, rep: Rep, arrival: _Arrival, first: DecodedInstr) -> Value:
        """
        An edge's value for a local the block it enters takes to be a machine number: what the edge knows it as, or
        read out of the local's object - behind a guard, where the edge does not know the object to be one: the
        interpreter enters the block instead.
        """

        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        st, blk = arrival.state, arrival.block
        cur = st.locals[index]
        if isinstance(cur, Value) and cur.rep is rep and index not in st.live:
            return cur

        if is_pending(cur):
            flagged = index in st.live
            cur = lf._materialize_local(index, block=blk, state=st)  # noqa: SLF001
            if flagged:
                cur = None  # (what the slot holds, if anything)

        maybe_null = not isinstance(cur, Value)
        if not isinstance(cur, Value):
            cur = st.locals[index] = lf._emit(ar.alloc(LoadLocal, index=index), block=blk)  # noqa: SLF001
        twins = st.ints if rep is Rep.INT else st.floats
        twin = twins.get(cur)
        if twin is not None:
            return twin

        if (
                rep is Rep.INT and
                isinstance(cur, Const) and
                type(cur.obj) is int and
                -_COMPACT_LIMIT < cur.obj < _COMPACT_LIMIT
        ):
            twin = lf._emit(ar.alloc(ConstInt, value=cur.obj), block=blk)  # noqa: SLF001
        elif rep is Rep.FLOAT and isinstance(cur, Const) and type(cur.obj) is float:
            twin = lf._emit(ar.alloc(ConstFloat, obj=cur.obj), block=blk)  # noqa: SLF001
        else:
            unbox = UnboxInt if rep is Rep.INT else UnboxFloat
            twin = lf._emit(  # noqa: SLF001
                unbox(args=[cur], state=lf._frame_state(first, st), maybe_null=maybe_null),  # noqa: SLF001
                block=blk,
            )

        twins[cur] = twin
        return twin

    def feed(self, label: str, join: _Join, arrival: _Arrival) -> None:
        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        target = lf._blocks[label]  # noqa: SLF001
        first = lf._by_label[label].instrs[0]  # noqa: SLF001
        st, blk = arrival.state, arrival.block
        target.preds.append(blk)
        for at, phi in enumerate(join.stack_phis):
            if phi is not None and phi.rep is Rep.REF:
                # one phi for the entry, whoever brings it: an object, the stack's own
                st.stack[at] = Entry(lf._owned(st.stack[at], block=blk, state=st), owned=True)  # noqa: SLF001

        for phi, entry in zip(join.stack_phis, st.stack):
            if phi is not None:
                phi.incoming.append(entry.value)

        incoming: dict[int, Value] = {}
        flags: dict[int, Value] = {}

        # Locals the block was lifted taking to be what they were on the way in - nothing in the loop stores to
        # them - which this way round has forgotten, or read again: Python ran on it, and nothing was asked then
        # (`_forget_locals`). Asked here, once for the trip: with no frame object, nothing wrote them, and each is
        # in its slot what the block takes it to be.
        reread = {
            index
            for index, want in enumerate(join.entry_locals)
            if lf._rereads and  # noqa: SLF001
            index not in join.local_phis and
            (
                (isinstance(want, (Value, Unbound)) and st.locals[index] is None) or
                (
                    isinstance(want, Value) and
                    isinstance(cur := st.locals[index], LoadLocal) and
                    cur.index == index and
                    cur is not want
                )
            )
        }
        if reread or st.needs_frame_guard_mask:
            st.needs_frame_guard_mask = 0
            lf._guard_frame(first, block=blk, state=st)  # noqa: SLF001

        for index, want in enumerate(join.entry_locals):
            local_phi = join.local_phis.get(index)
            cur = st.locals[index]
            if local_phi is not None and local_phi.rep is not Rep.REF:
                rep = check.not_none(local_phi.rep)
                live_phi = join.live_phis.get(index)
                if live_phi is None:
                    incoming[index] = self.number_of(index, rep, arrival, first)

                elif cur is None or isinstance(cur, (Unbound, Safe)):
                    # no value this way in, or one the slot has: the number means nothing, and the flag says so
                    incoming[index] = lf._emit(  # noqa: SLF001
                        ar.alloc(ConstInt, value=0) if rep is Rep.INT else ar.alloc(ConstFloat, obj=_ZERO),
                        block=blk,
                    )
                    flags[index] = lf._emit(ar.alloc(ConstBool, value=False), block=blk)  # noqa: SLF001

                elif isinstance(cur, Value) and cur.rep is rep:
                    incoming[index] = cur
                    flags[index] = st.live.get(index) or lf.emit_at(ar.alloc(ConstBool, value=True), block=blk)

                else:
                    incoming[index] = self.number_of(index, rep, arrival, first)
                    flags[index] = lf._emit(ar.alloc(ConstBool, value=True), block=blk)  # noqa: SLF001

            elif isinstance(want, Safe):
                if is_pending(cur):
                    lf._materialize_local(index, block=blk, state=st)  # noqa: SLF001
                elif not st.droppable(cur):
                    # the loop stored something not known to be a number: asked, here
                    asked = lf._loops.get(label, {}).get(index)  # noqa: SLF001
                    if asked is None:
                        raise HirUnsupportedError('join', f'local {index} into {label}')
                    self.number_of(index, asked, arrival, first)

            elif local_phi is not None:
                if is_pending(cur):
                    cur = lf._materialize_local(index, block=blk, state=st)  # noqa: SLF001
                if not isinstance(cur, Value):
                    cur = lf._emit(ar.alloc(LoadLocal, index=index), block=blk)  # noqa: SLF001
                incoming[index] = cur

            elif isinstance(want, Value):
                # the block has the local as one value whichever way it is entered: what this edge brings is that
                # value still (its object made, perhaps) - the loop, by `_loops`, stores nothing to it
                if (
                        isinstance(cur, Value) and
                        cur is not want and
                        st.ints.get(cur) is not want and
                        st.floats.get(cur) is not want and
                        index not in reread
                ):
                    raise HirUnsupportedError('join', f'local {index} into {label} is {cur.name}, was {want.name}')

            elif is_pending(cur):
                lf._materialize_local(index, block=blk, state=st)  # noqa: SLF001

        for index, local_phi in join.local_phis.items():
            local_phi.incoming.append(incoming[index])
        for index, live_phi in join.live_phis.items():
            live_phi.incoming.append(flags[index])

    def _classify_join_local(
            self,
            join: _Join,
            index: int,
            looping: bool,
            stores: ta.Mapping[int, Rep | None],
            unprof_ints: ta.Container[int],
    ) -> _LocalJoinInfo:
        vals = [a.state.locals[index] for a in join.arrivals]
        bound = all(isinstance(v, Value) for v in vals)
        reps = {v.rep for v in vals if isinstance(v, Value)}
        rep = next(iter(reps)) if bound and len(reps) == 1 else None
        droppable = all(a.state.droppable(a.state.locals[index]) for a in join.arrivals)
        stored = index in stores
        predicted = stores.get(index)
        if any(a.state.number(a.state.locals[index]) not in (None, predicted) for a in join.arrivals):
            # (the other kind of number on the way in - `total = 0`, then floats: its guard would never pass)
            predicted = None

        if (
                predicted is Rep.INT and
                index in unprof_ints and
                not all(a.state.number(a.state.locals[index]) is Rep.INT for a in join.arrivals)
        ):
            predicted = None

        if predicted is not None and _invalid_for_predicted_rep(predicted, vals):
            predicted = None

        lives = [a.state.live.get(index) for a in join.arrivals]
        flagged = any(f is not None for f in lives)
        same_local = all(v is vals[0] for v in vals) and all(f is lives[0] for f in lives) and not stored
        same_pending_val: Value | None = None

        if not same_local and not looping and not stored and bound and any(is_pending(v) for v in vals):
            # Avoid cold-branch materialization contamination: when a hot arm keeps a local as a pending machine
            # number and a cold arm only materialized/boxed it (carrying its twin in `ints`/`floats` or as a
            # compact numeric value), keep the join unboxed instead of emitting `MaterializeLocal` on the hot arm.
            num_reps = {a.state.number(v) for a, v in zip(join.arrivals, vals)}
            if len(num_reps) == 1:
                cand_rep = next(iter(num_reps))
                if cand_rep in NUMBERS and not _invalid_for_predicted_rep(cand_rep, vals):
                    if all(f is lives[0] for f in lives):
                        raws: list[Value | None] = []
                        for a, v in zip(join.arrivals, vals):
                            if isinstance(v, Value) and v.rep is cand_rep:
                                raws.append(v)
                            elif isinstance(v, Value):
                                tw = a.state.ints if cand_rep is Rep.INT else a.state.floats
                                raws.append(tw.get(v))
                            else:
                                raws.append(None)
                        if raws[0] is not None and all(rv is raws[0] for rv in raws):
                            same_pending_val = raws[0]
                    if same_pending_val is None:
                        rep = cand_rep

        return _LocalJoinInfo(
            vals=vals,
            bound=bound,
            rep=rep,
            droppable=droppable,
            stored=stored,
            predicted=predicted,
            lives=lives,
            flagged=flagged,
            same_local=same_local,
            same_pending_val=same_pending_val,
        )

    def _select_loop_spills(
            self,
            label: str,
            inv_pending: list[int],
            pred_cands: list[int],
            stack_borrowed: set[int],
    ) -> set[int]:
        lf = self._lf
        # Find which locals are actually read anywhere in the loop body so dead setup locals spill first.
        loop_reads: set[int] = set()
        for lbl in lf._loop_members.get(label, ()):  # noqa: SLF001
            for ins in lf._by_label[lbl].instrs:  # noqa: SLF001
                nm = ins.opinfo.name
                if nm in ('LOAD_FAST', 'LOAD_FAST_BORROW', 'LOAD_FAST_CHECK', 'LOAD_FAST_AND_CLEAR'):
                    loop_reads.add(ins.oparg)
                elif nm in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                    loop_reads.add(ins.oparg >> 4)
                    loop_reads.add(ins.oparg & 0xF)
                elif nm == 'STORE_FAST_LOAD_FAST':
                    loop_reads.add(ins.oparg & 0xF)

        # Reserve budget for: (1) stack-borrowed invariant pending locals, (2) loop-stored numbers,
        # (3) invariant pending locals read inside the loop, (4) remaining invariant pending locals.
        pinned_inv = [i for i in inv_pending if i in stack_borrowed]
        free_inv_used = [i for i in inv_pending if i not in stack_borrowed and i in loop_reads]
        free_inv_dead = [i for i in inv_pending if i not in stack_borrowed and i not in loop_reads]
        budget = _MAX_NUMBER_LOCALS - len(pinned_inv)
        budget = max(0, budget - min(budget, len(pred_cands)))
        keep_inv: set[int] = set(pinned_inv)
        for i in (*free_inv_used, *free_inv_dead):
            if budget > 0:
                keep_inv.add(i)
                budget -= 1
        return {i for i in inv_pending if i not in keep_inv}

    def open_join(self, block: DecodedBlock) -> State:
        """The state a block where several edges meet is entered with: phis, fed by the edges recorded so far."""

        lf = self._lf
        join = lf._joins[block.label]  # noqa: SLF001
        target = lf._blocks[block.label]  # noqa: SLF001
        looping = block.label in lf._loops  # noqa: SLF001
        if not looping and len(join.arrivals) == 1:
            a = join.arrivals[0]
            target.preds = [a.block]
            join.opened = True
            return a.state.copy()

        first = join.arrivals[0].state
        stores = lf._loops.get(block.label, {}) if looping else {}  # noqa: SLF001
        unprof_ints = lf._loop_unprofiled_ints.get(block.label, ()) if looping else ()  # noqa: SLF001
        st = State(
            [],
            [],
            {k: v for k, v in first.ints.items() if all(a.state.ints.get(k) is v for a in join.arrivals)},
            {k: v for k, v in first.floats.items() if all(a.state.floats.get(k) is v for a in join.arrivals)},
            # (where a loop comes back: only IMMUTABLE_TYPES survive, since nothing can change them)
            {
                k: v for k, v in first.types.items()
                if (v.cls in IMMUTABLE_TYPES if looping else True) and
                all(a.state.types.get(k) == v for a in join.arrivals)
            },
        )

        def phi_of(rep: Rep) -> Phi:
            phi = ta.cast(Phi, lf._graph.add(lf._arena.alloc(Phi, rep=rep)))  # noqa: SLF001
            target.phis.append(phi)
            lf._phi_home[phi] = block.label  # noqa: SLF001
            return phi

        for depth in range(len(first.stack)):
            # a machine number every way in brings as one stays one (not where a loop comes back: what it brings is
            # not known yet, nor a borrow of a pending local: the local's object is one thing); anything else meets
            # as an owned object
            entries = [a.state.stack[depth] for a in join.arrivals]
            same = entries[0].value
            if not looping and isinstance(same, (Const, Null)) and all(e.value is same for e in entries):
                # One constant, whichever way in: it stays that. `f(a if c else b)` - the callable and the nothing
                # beside it lie on the stack across the branch, and a call that finds a phi where its callable is
                # can be nothing but the general call.
                join.stack_phis.append(None)
                st.stack.append(dc.replace(entries[0]))
                continue

            reps = {e.value.rep for e in entries}
            plain = len(reps) == 1 and not looping and all(e.local is None for e in entries)
            phi = phi_of(check.not_none(next(iter(reps))) if plain else Rep.REF)
            join.stack_phis.append(phi)
            st.stack.append(Entry(phi, owned=phi.rep is Rep.REF))

        # Classify locals before assigning the `_MAX_NUMBER_LOCALS` budget so loops prioritize locals actually
        # modified inside the loop over dead/invariant pending locals from earlier in the function (which are
        # materialized once on the loop entry edge via `feed` when the budget is exceeded).
        n_locals = len(first.locals)
        local_infos: list[_LocalJoinInfo] = []
        pred_cands: list[int] = []
        inv_pending: list[int] = []
        merge_pending: list[int] = []
        stack_borrowed = {e.local for a in join.arrivals for e in a.state.stack if e.local is not None}

        for index in range(n_locals):
            info = self._classify_join_local(join, index, looping, stores, unprof_ints)
            local_infos.append(info)
            if info.same_local:
                if is_pending(info.vals[0]):
                    inv_pending.append(index)
            elif info.same_pending_val is not None:
                inv_pending.append(index)
            elif info.predicted is not None and (info.bound or info.droppable):
                pred_cands.append(index)
            elif info.rep in NUMBERS and not info.stored:
                merge_pending.append(index)

        spill_inv: set[int] = set()
        if (
                looping and
                lf._inline is None and  # noqa: SLF001
                len(pred_cands) + len(inv_pending) + len(merge_pending) > _MAX_NUMBER_LOCALS
        ):
            spill_inv = self._select_loop_spills(block.label, inv_pending, pred_cands, stack_borrowed)

        numbers = 0  # the locals that are machine numbers in the block, so far (_MAX_NUMBER_LOCALS)
        for index, info in enumerate(local_infos):
            local: Local
            if info.same_local:
                if index in spill_inv:
                    # Materialized once on entry edge by `feed` so loop-modified locals keep unboxed slots.
                    local = None
                else:
                    local = info.vals[0]  # (where a loop comes back: nothing in the loop stores to it)
                    if info.lives[0] is not None:
                        st.live[index] = info.lives[0]

            elif info.same_pending_val is not None and numbers < _MAX_NUMBER_LOCALS:
                local = info.same_pending_val
                if info.lives[0] is not None:
                    st.live[index] = info.lives[0]

            elif (
                    not looping and
                    lf._rereads and  # noqa: SLF001
                    all(isinstance(v, LoadLocal) and v.index == index for v in info.vals)
            ):
                # (each way in read the slot again, after Python ran on it: the slot is what the block has - a
                # phi of the readings would carry each to the meeting for a use that may not come)
                local = None

            elif info.predicted is not None and (info.bound or info.droppable) and numbers < _MAX_NUMBER_LOCALS:
                # What the loop stores to it looks to be a machine number: taken to be one all the way round. Where
                # it is not bound every way in - a loop's own temporary, first stored to inside it - a flag goes
                # round with the number, saying whether the number is the local's value yet.
                local = join.local_phis.setdefault(index, phi_of(info.predicted))
                if not info.bound or info.flagged:
                    st.live[index] = join.live_phis.setdefault(index, phi_of(Rep.BOOL))

            elif info.rep in NUMBERS and not info.stored and numbers < _MAX_NUMBER_LOCALS:
                local = join.local_phis.setdefault(index, phi_of(info.rep))
                if info.flagged:
                    st.live[index] = join.live_phis.setdefault(index, phi_of(Rep.BOOL))

            elif info.bound and not info.flagged:
                local = join.local_phis.setdefault(index, phi_of(Rep.REF))

            elif info.droppable and not looping:
                local = SAFE

            else:
                # (unbound on one way and not on another, or - where a loop comes back - whatever the loop leaves it)
                local = None

            st.locals.append(local)
            numbers += is_pending(local)

        join.entry_locals = list(st.locals)
        join.opened = True
        for arrival in join.arrivals:
            self.feed(block.label, join, arrival)

        if not looping:
            for local_phi in join.local_phis.values():
                if local_phi.rep is Rep.REF:
                    ints = {a.state.ints.get(v) for a, v in zip(join.arrivals, local_phi.incoming)}
                    if len(ints) == 1 and (iv := next(iter(ints))) is not None:
                        st.ints[local_phi] = iv
                    floats = {a.state.floats.get(v) for a, v in zip(join.arrivals, local_phi.incoming)}
                    if len(floats) == 1 and (fv := next(iter(floats))) is not None:
                        st.floats[local_phi] = fv

        for phi in target.phis:
            types_ = {v.type for v in phi.incoming}
            if not looping and len(types_) == 1:
                phi.type = next(iter(types_))

        return st
