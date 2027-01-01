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
from ..capabilities.cfgstate import CfgState
from ..capabilities.constants import _ARITH
from ..capabilities.constants import _COMMON_CONSTANTS
from ..capabilities.constants import _COMPACT_LIMIT
from ..capabilities.constants import _INT_ARITH
from ..capabilities.constants import _INT_ONLY_OPS
from ..capabilities.constants import _LEN_ML
from ..capabilities.constants import _LOCAL_WRITERS
from ..capabilities.constants import _MAX_NUMBER_LOCALS
from ..capabilities.constants import _SLOT_WRITERS
from ..capabilities.constants import _STORES
from ..capabilities.constants import _ZERO
from ..capabilities.constants import _Arrival
from ..capabilities.constants import _Join
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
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
from ..tracking import type_in


if ta.TYPE_CHECKING:
    from .arrays import ArrayTypeInferrer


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

# Abstract stack tags for `_analyze_loop_body`'s per-block symbolic scan.
_TAG_NON_NUM = '_NON_NUM'
_TAG_BIG = '_BIG'
_TAG_MASK = '_MASK'
_TAG_ARITH = '_ARITH'
_TAG_LOCAL = '_LOCAL'
_TAG_TUPLE = '_TUPLE'

_FAST_LOAD_ONE = frozenset({
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_CHECK',
})

_FAST_LOAD_PAIR = frozenset({
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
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
    vals: list[Local] = dc.field() | dc.field_options(repr_fn='short')
    bound: bool
    rep: Rep | None
    droppable: bool
    stored: bool
    predicted: Rep | None
    lives: list[Value | None] = dc.field() | dc.field_options(repr_fn='short')
    flagged: bool
    same_local: bool
    same_pending_val: Value | None = dc.field() | dc.field_options(repr_fn='short')


class JoinAndLoopLifter:
    """Loop local-number scanning, CFG edges, phi construction, and inlined-body joins."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            effects: FrameEffects,
            cfg: CfgState,
            arrays: ArrayTypeInferrer,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._effects = effects
        self._cfg = cfg
        self._arrays = arrays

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
            if (
                    seen is not None and
                    len(seen) == 2 and
                    (seen[0] is int or seen[0] is float) and
                    (seen[1] is int or seen[1] is float)
            ):
                if seen[0] is float or seen[1] is float or aop == 'div':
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
        policy = self._policy
        try:
            dec = decode(code, refuse_instrumented=not policy.allow_instrumented)
        except UnsupportedError:
            return None

        cprof = policy.profiles(code) if policy.profiles is not None else None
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

    def _attr_or_call_rep(self, instr: DecodedInstr) -> Rep | None:
        scopes = self._scopes
        name = instr.opinfo.name
        if name == 'LOAD_ATTR' and not (instr.oparg & 1):
            recv = scopes.profile.read(Receivers, instr.offset)
            if recv is not None and recv.one is not None:
                attr_name = sys.intern(scopes.code.co_names[instr.oparg >> 1])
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

        if name == 'CALL':
            bplan = scopes.call_plans.builtin.get(instr.offset)
            if bplan is not None and bplan.kind == 'len':
                return Rep.INT
            cal = scopes.profile.read(Callees, instr.offset)
            if cal is not None and cal.kind == 'function' and cal.code is not None:
                return self.code_returns_rep(cal.code)
            return None

        return None

    def _binary_op_rep(self, instr: DecodedInstr) -> Rep | None:
        scopes = self._scopes
        prof = scopes.profile
        if (
            instr.offset in scopes.big_ints or
            (instr.offset not in scopes.wide_chain_sites and prof.operand_big_int(instr.offset))
        ):
            return None

        if instr.oparg == SUBSCR:
            seen = prof.operand_types(instr.offset)
            if seen is not None and len(seen) == 2 and seen[0] is _array.array and seen[1] is int:
                return Rep.INT if self._arrays.array_elem_kind(instr) is int else Rep.FLOAT
            return None

        op = _ARITH.get(instr.oparg)
        if op is None:
            if _INT_ONLY_OPS.get(instr.oparg) is not None:
                seen = prof.operand_types(instr.offset)
                if seen is not None and len(seen) == 2 and seen[0] is int and seen[1] is int:
                    return Rep.INT
            return None

        seen = prof.operand_types(instr.offset)
        if seen is None or len(seen) != 2:
            return None

        if all(t is int or t is float for t in seen):
            if any(t is float for t in seen) or op == 'div':
                return Rep.FLOAT
            return Rep.INT if op in _INT_ARITH else None

        nums = prof.operand_numbers(instr.offset)
        if (
                nums is not None and
                len(nums) == 2 and
                (seen[0] is int or seen[0] is float or nums[0]) and
                (seen[1] is int or seen[1] is float or nums[1]) and
                (op == 'div' or any(t is float for t in seen))
        ):
            return Rep.FLOAT

        return None

    def number_fed(self, store: DecodedInstr) -> Rep | None:
        """What kind of machine number the instruction laid out before a store leaves, going by the profile."""

        scopes = self._scopes
        at = scopes.at[store.offset]
        if at == 0:
            return None
        prev = scopes.ordered[at - 1]
        pname = prev.opinfo.name
        if pname == 'LOAD_SMALL_INT':
            return Rep.INT

        if pname == 'LOAD_COMMON_CONSTANT':
            return Rep.INT if type(_COMMON_CONSTANTS[prev.oparg]) is int else None

        if pname == 'LOAD_CONST':
            c = scopes.code.co_consts[prev.oparg]
            if type(c) is int and -_COMPACT_LIMIT < c < _COMPACT_LIMIT:
                return Rep.INT
            if type(c) is float:
                return Rep.FLOAT
            return None

        if pname == 'UNARY_NEGATIVE':
            if prev.offset in scopes.big_ints:
                return None
            seen_u = scopes.profile.operand_types(prev.offset)
            if seen_u is not None and len(seen_u) == 1:
                if seen_u[0] is int:
                    return Rep.INT
                if seen_u[0] is float:
                    return Rep.FLOAT
            return None

        if pname in ('LOAD_ATTR', 'CALL'):
            return self._attr_or_call_rep(prev)

        if pname == 'BINARY_OP':
            return self._binary_op_rep(prev)

        return None

    def _is_unprofiled_int_recurrence(self, idx: int, at_i: int, prev_ins: DecodedInstr) -> bool:
        scopes = self._scopes
        prof = scopes.profile
        if (
                prev_ins.opinfo.name != 'BINARY_OP' or
                prev_ins.offset in scopes.big_ints or
                prof.operand_big_int(prev_ins.offset) or
                at_i < 3
        ):
            return False

        ot_seen = prof.read(OperandTypes, prev_ins.offset)
        if not (
                ot_seen is None or
                (
                    len(ot_seen) == 2 and
                    ot_seen[0].types == 0 and
                    (ot_seen[1].types == 0 or ot_seen[1].cls is int)
                )
        ):
            return False

        prev2 = scopes.ordered[at_i - 2]
        prev3 = scopes.ordered[at_i - 3]
        rhs_int = (
            prev2.opinfo.name == 'LOAD_SMALL_INT' or
            (
                prev2.opinfo.name == 'LOAD_CONST' and
                type(scopes.code.co_consts[prev2.oparg]) is int and
                -_COMPACT_LIMIT < scopes.code.co_consts[prev2.oparg] < _COMPACT_LIMIT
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

    def _const_mask_locals(self, order: list[DecodedBlock]) -> frozenset[int]:
        """Non-parameter locals written once in the entry block from a compact non-negative int constant."""

        code = self._scopes.code
        n_params = (
            code.co_argcount +
            code.co_kwonlyargcount +
            bool(code.co_flags & 0x04) +
            bool(code.co_flags & 0x08)
        )
        entry = order[0] if order else None
        counts: dict[int, int] = {}
        ok_mask: set[int] = set()
        for blk in order:
            in_entry = blk is entry
            prev_mask = False
            for ins in blk.instrs:
                nm = ins.opinfo.name
                if nm == 'LOAD_SMALL_INT':
                    prev_mask = True
                    continue
                if nm == 'LOAD_CONST':
                    c = code.co_consts[ins.oparg]
                    prev_mask = type(c) is int and 0 <= c < _COMPACT_LIMIT
                    continue
                if nm == 'LOAD_COMMON_CONSTANT':
                    c = _COMMON_CONSTANTS[ins.oparg]
                    prev_mask = type(c) is int and 0 <= c < _COMPACT_LIMIT
                    continue
                if nm in _STORES:
                    i1 = _STORES[nm](ins.oparg)
                    counts[i1] = counts.get(i1, 0) + 1
                    if in_entry and i1 >= n_params and prev_mask and counts[i1] == 1:
                        ok_mask.add(i1)
                    else:
                        ok_mask.discard(i1)
                    if nm == 'STORE_FAST_STORE_FAST':
                        i2 = ins.oparg & 15
                        counts[i2] = counts.get(i2, 0) + 1
                        ok_mask.discard(i2)
                elif nm in _SLOT_WRITERS:
                    counts[ins.oparg] = counts.get(ins.oparg, 0) + 2
                    ok_mask.discard(ins.oparg)
                elif nm in _LOCAL_WRITERS:
                    return frozenset()
                prev_mask = False

        return frozenset(i for i in ok_mask if counts.get(i) == 1)

    def _sim_loop_block(
            self,
            instrs: ta.Sequence[DecodedInstr],
            const_masks: frozenset[int],
            big_locals: set[int],
            record_store: ta.Callable[[int, ta.Any, DecodedInstr, bool], None],
            note_conflict: ta.Callable[[int], None],
    ) -> None:
        scopes = self._scopes
        prof = scopes.profile
        stk: list[ta.Any] = []

        def pop1() -> ta.Any:
            return stk.pop() if stk else None

        def load_tag(idx: int) -> ta.Any:
            if idx in big_locals:
                return _TAG_BIG
            if idx in const_masks:
                return _TAG_MASK
            return (_TAG_LOCAL, idx)

        for instr in instrs:
            name = instr.opinfo.name
            arg = instr.oparg

            if name == 'LOAD_SMALL_INT':
                stk.append(_TAG_MASK)
            elif name == 'LOAD_COMMON_CONSTANT':
                c = _COMMON_CONSTANTS[arg]
                if type(c) is int:
                    stk.append(_TAG_MASK if 0 <= c < _COMPACT_LIMIT else Rep.INT)
                else:
                    stk.append(_TAG_NON_NUM)
            elif name == 'LOAD_CONST':
                c = scopes.code.co_consts[arg]
                if type(c) is int:
                    if 0 <= c < _COMPACT_LIMIT:
                        stk.append(_TAG_MASK)
                    elif -_COMPACT_LIMIT < c < _COMPACT_LIMIT:
                        stk.append(Rep.INT)
                    else:
                        stk.append(_TAG_BIG)
                elif type(c) is float:
                    stk.append(Rep.FLOAT)
                else:
                    stk.append(_TAG_NON_NUM)
            elif name in _FAST_LOAD_ONE:
                stk.append(load_tag(arg))
            elif name in _FAST_LOAD_PAIR:
                stk.append(load_tag(arg >> 4))
                stk.append(load_tag(arg & 15))
            elif name == 'COPY':
                stk.append(stk[-arg] if 1 <= arg <= len(stk) else None)
            elif name == 'SWAP':
                if 2 <= arg <= len(stk):
                    stk[-1], stk[-arg] = stk[-arg], stk[-1]
                else:
                    stk.clear()
            elif name == 'BUILD_TUPLE':
                if arg == 0:
                    stk.append((_TAG_TUPLE, ()))
                elif len(stk) >= arg:
                    items = tuple(stk[len(stk) - arg:])
                    del stk[len(stk) - arg:]
                    stk.append((_TAG_TUPLE, items))
                else:
                    stk.clear()
                    stk.append((_TAG_TUPLE, (None,) * arg))
            elif name == 'UNPACK_SEQUENCE':
                top = pop1()
                if isinstance(top, tuple) and top[0] == _TAG_TUPLE and len(top[1]) == arg:
                    stk.extend(reversed(top[1]))
                else:
                    stk.extend((None,) * arg)
            elif name == 'BINARY_OP':
                rhs = pop1()
                lhs = pop1()
                is_big = (
                    instr.offset in scopes.big_ints or
                    (instr.offset not in scopes.wide_chain_sites and prof.operand_big_int(instr.offset)) or
                    lhs == _TAG_BIG or
                    rhs == _TAG_BIG
                )
                if is_big:
                    if (
                        _INT_ONLY_OPS.get(arg) == 'and' and
                        (lhs == _TAG_MASK or rhs == _TAG_MASK) and
                        (
                            (ot_and := prof.operand_types(instr.offset)) is None or
                            (len(ot_and) == 2 and ot_and[0] is int and ot_and[1] is int)
                        )
                    ):
                        stk.append((_TAG_ARITH, Rep.INT))
                    else:
                        stk.append(_TAG_BIG)
                else:
                    brep = self._binary_op_rep(instr)
                    stk.append((_TAG_ARITH, brep) if brep is not None else None)
            elif name == 'UNARY_INVERT':
                top = pop1()
                if instr.offset in scopes.big_ints or prof.operand_big_int(instr.offset) or top == _TAG_BIG:
                    stk.append(_TAG_BIG)
                elif (ot_inv := prof.operand_types(instr.offset)) is not None and len(ot_inv) == 1 and ot_inv[0] is int:
                    stk.append((_TAG_ARITH, Rep.INT))
                else:
                    stk.append(None)
            elif name == 'UNARY_NEGATIVE':
                top = pop1()
                if instr.offset in scopes.big_ints or prof.operand_big_int(instr.offset) or top == _TAG_BIG:
                    stk.append(_TAG_BIG)
                else:
                    seen_u = prof.operand_types(instr.offset)
                    if seen_u is not None and len(seen_u) == 1 and seen_u[0] is int:
                        stk.append((_TAG_ARITH, Rep.INT))
                    elif seen_u is not None and len(seen_u) == 1 and seen_u[0] is float:
                        stk.append((_TAG_ARITH, Rep.FLOAT))
                    else:
                        stk.append(None)
            elif name == 'STORE_FAST':
                record_store(arg, pop1(), instr, True)
            elif name == 'STORE_FAST_LOAD_FAST':
                record_store(arg >> 4, pop1(), instr, True)
                stk.append(load_tag(arg & 15))
            elif name == 'STORE_FAST_STORE_FAST':
                v1 = pop1()
                v2 = pop1()
                record_store(arg >> 4, v1, instr, True)
                record_store(arg & 15, v2, instr, False)
            else:
                if name in _SLOT_WRITERS:
                    note_conflict(arg)
                elif name in _LOCAL_WRITERS:
                    for index in range(self._policy.nlocalsplus):
                        note_conflict(index)

                pops = instr.opinfo.pops(arg)
                pushes = instr.opinfo.pushes(arg)
                if pops > 0:
                    if pops >= len(stk):
                        stk.clear()
                    else:
                        del stk[len(stk) - pops:]
                if name in ('LOAD_ATTR', 'CALL') and pushes == 1:
                    crep = self._attr_or_call_rep(instr)
                    stk.append((_TAG_ARITH, crep) if crep is not None else None)
                elif name in _NON_NUM_PREV and pushes == 1:
                    stk.append(_TAG_NON_NUM)
                elif pushes > 0:
                    stk.extend((None,) * pushes)

    def _close_loop_copies(
            self,
            found: dict[int, Rep | None],
            arith_fed: set[int],
            conflicts: set[int],
            seen_unknown: set[int],
            copy_sources: dict[int, set[int]],
    ) -> None:
        """Propagate inferred numeric reps along loop-local copy edges (e.g. `a, b, c = b, c, expr`)."""

        if not (copy_sources and self._policy.speculates):
            for idx in copy_sources:
                seen_unknown.add(idx)
            return

        changed = True
        while changed:
            changed = False
            for dst, srcs in copy_sources.items():
                if dst in conflicts:
                    continue
                if any(s in conflicts for s in srcs):
                    conflicts.add(dst)
                    found[dst] = None
                    changed = True
                    continue
                src_reps: set[Rep] = set()
                all_resolved = True
                for s in srcs:
                    sr = found.get(s)
                    if sr is None:
                        all_resolved = False
                        break
                    src_reps.add(sr)
                if not all_resolved:
                    continue
                if len(src_reps) != 1:
                    conflicts.add(dst)
                    found[dst] = None
                    changed = True
                    continue
                rep = next(iter(src_reps))
                cur = found.get(dst)
                if cur is not None and cur is not rep:
                    conflicts.add(dst)
                    found[dst] = None
                    changed = True
                    continue
                if cur is None:
                    found[dst] = rep
                    changed = True
                if dst not in arith_fed and any(s in arith_fed for s in srcs):
                    arith_fed.add(dst)
                    changed = True

        for dst, srcs in copy_sources.items():
            if dst in conflicts:
                continue
            cur = found.get(dst)
            if cur is None or any(found.get(s) is not cur for s in srcs):
                seen_unknown.add(dst)

    def _analyze_loop_body(
            self,
            header: str,
            body: set[str],
            const_masks: frozenset[int] = frozenset(),
    ) -> None:
        scopes = self._scopes
        policy = self._policy
        cfg = self._cfg
        big_locals: set[int] = set()

        while True:
            found: dict[int, Rep | None] = {}
            arith_fed: set[int] = set()
            conflicts: set[int] = set()
            seen_unknown: set[int] = set()
            unprof_int: set[int] = set()
            copy_sources: dict[int, set[int]] = {}
            prev_big_n = len(big_locals)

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
                    found.setdefault(index, None)

            def record_store(idx: int, val: ta.Any, instr: DecodedInstr, is_first: bool) -> None:
                if val == _TAG_BIG:
                    big_locals.add(idx)
                    note_conflict(idx)
                    return
                if val == _TAG_NON_NUM or (isinstance(val, tuple) and val[0] == _TAG_TUPLE):
                    note_conflict(idx)
                    return
                if val == _TAG_MASK:
                    note(idx, Rep.INT, is_arith=False)
                    return
                if val in NUMBERS:
                    note(idx, val, is_arith=False)
                    return
                if isinstance(val, tuple) and val[0] == _TAG_ARITH:
                    note(idx, val[1], is_arith=True)
                    return
                if isinstance(val, tuple) and val[0] == _TAG_LOCAL:
                    src = val[1]
                    if src != idx:
                        copy_sources.setdefault(idx, set()).add(src)
                    found.setdefault(idx, None)
                    return

                if is_first:
                    at_i = scopes.at[instr.offset]
                    prev_ins = scopes.ordered[at_i - 1] if at_i > 0 else None
                    if prev_ins is not None and self._is_unprofiled_int_recurrence(idx, at_i, prev_ins):
                        unprof_int.add(idx)
                        note(idx, Rep.INT, is_arith=True)
                        return
                seen_unknown.add(idx)
                note(idx, None)

            for label in body:
                self._sim_loop_block(
                    cfg.by_label[label].instrs,
                    const_masks,
                    big_locals,
                    record_store,
                    note_conflict,
                )

            if len(big_locals) == prev_big_n:
                break

        self._close_loop_copies(found, arith_fed, conflicts, seen_unknown, copy_sources)

        for idx in seen_unknown:
            if not policy.speculates or idx not in arith_fed:
                found[idx] = None

        if policy.observed or any(
                cfg.by_label[label].instrs[-1].opinfo.control == 'yield' or
                label in cfg.handlers or
                label in cfg.landing_entries or
                any(lbl == label for lbl, _, _ in cfg.landings.values())
                for label in body
        ):
            cfg.loop_reentered.add(header)
            for index in range(policy.nlocalsplus):
                found.setdefault(index, None)

        if cfg.by_label[header].instrs[0].offset in scopes.despecialized:
            found = dict.fromkeys(found)
        cfg.loops[header] = found
        cfg.loop_unprofiled_ints[header] = unprof_int
        cfg.loop_members[header] = frozenset(body)

    def scan_loops(self, order: list[DecodedBlock]) -> None:
        """
        For each block an edge comes back to: the locals stored to in the loop - every block that reaches the edge's
        source without passing through that block.
        """

        cfg = self._cfg
        position = {b.label: at for at, b in enumerate(order)}
        preds: dict[str, list[str]] = {}
        for b in order:
            for s in cfg.block_ways(b):
                preds.setdefault(s, []).append(b.label)

        members: dict[str, set[str]] = {}
        for b in order:
            for s in cfg.block_ways(b):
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

        const_masks = self._const_mask_locals(order)
        for header, body in members.items():
            self._analyze_loop_body(header, body, const_masks)

        cfg.loop_number_locals = frozenset(
            index for found in cfg.loops.values() for index, rep in found.items() if rep is not None
        )

    # inlined-body meet

    def meet(self, block: Block, ends: ta.Sequence[tuple[Block, State]]) -> State:
        """
        The state `block` is entered with where the ways out of a spliced body come together: each of `ends` jumps
        to it. A stack entry that differs by the way is a phi; a local that does is put in the frame and read from
        there.
        """

        frames = self._frames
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
                    frames.materialize_local(index, block=end, state=s)

            st.locals.append(None)
            st.needs_frame_guard_mask &= ~(1 << index)

        for depth in range(len(first.stack)):
            self._meet_stack_slot(block, ends, st, depth)

        for end, _ in ends:
            end.term = Jump(target=block)
            block.preds.append(end)

        return st

    def _meet_stack_slot(
            self,
            block: Block,
            ends: ta.Sequence[tuple[Block, State]],
            st: State,
            depth: int,
    ) -> None:
        graph = self._graph
        frames = self._frames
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
            st.stack.append(Entry(graph.emit_at(Const(
                obj=head.value.obj, type=head.value.type,
            ), block=block)))
            return

        if isinstance(head.value, Null) and all(isinstance(e.value, Null) and e.local is None for e in entries):
            st.stack.append(Entry(graph.emit_at(Null(), block=block)))
            return

        reps = {e.value.rep for e in entries}
        phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.REF)))
        if len(reps) == 1 and head.value.rep is not Rep.REF and all(e.local is None for e in entries):
            phi.rep = head.value.rep
            phi.incoming = [e.value for e in entries]
            st.stack.append(Entry(phi))
        else:
            phi.incoming = [frames.owned(e, block=end, state=s) for (end, s), e in zip(ends, entries)]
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
                    if t_cls is not None and type_in(t_cls, IMMUTABLE_TYPES):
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

        cfg = self._cfg
        target = cfg.blocks[label]
        if cfg.preds[label] == 1:
            cfg.entry_states[label] = state
            target.preds = [source]
            return target

        join = cfg.joins.setdefault(label, _Join())
        if two_way:
            edge = self._graph.graph.new_block('edge')
            edge.preds = [source]
            edge.loop = source.loop
            edge.term = Jump(target=target)
        else:
            edge = source

        arrival = _Arrival(edge, state.copy())
        join.arrivals.append(arrival)
        if join.opened:
            self.feed(label, join, arrival)
        return edge if two_way else target

    def number_of(self, index: int, rep: Rep, arrival: _Arrival, first: DecodedInstr) -> Value:
        """
        An edge's value for a local the block it enters takes to be a machine number: what the edge knows it as, or
        read out of the local's object - behind a guard, where the edge does not know the object to be one: the
        interpreter enters the block instead.
        """

        graph = self._graph
        frames = self._frames
        st, blk = arrival.state, arrival.block
        cur = st.locals[index]
        if isinstance(cur, Value) and cur.rep is rep and index not in st.live:
            return cur

        if is_pending(cur):
            flagged = index in st.live
            cur = frames.materialize_local(index, block=blk, state=st)
            if flagged:
                cur = None

        maybe_null = not isinstance(cur, Value)
        if not isinstance(cur, Value):
            cur = st.locals[index] = graph.emit_at(LoadLocal(index=index), block=blk)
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
            twin = graph.emit_at(ConstInt(value=cur.obj), block=blk)
        elif rep is Rep.FLOAT and isinstance(cur, Const) and type(cur.obj) is float:
            twin = graph.emit_at(ConstFloat(obj=cur.obj), block=blk)
        else:
            unbox = UnboxInt if rep is Rep.INT else UnboxFloat
            twin = graph.emit_at(
                unbox(args=[cur], state=frames.frame_state_at(first, st), maybe_null=maybe_null),
                block=blk,
            )

        twins[cur] = twin
        return twin

    def feed(self, label: str, join: _Join, arrival: _Arrival) -> None:
        cfg = self._cfg
        graph = self._graph
        frames = self._frames
        rereads = self._policy.rereads
        target = cfg.blocks[label]
        first = cfg.by_label[label].instrs[0]
        st, blk = arrival.state, arrival.block
        target.preds.append(blk)
        for at, phi in enumerate(join.stack_phis):
            if phi is not None and phi.rep is Rep.REF:
                st.stack[at] = Entry(frames.owned(st.stack[at], block=blk, state=st), owned=True)

        for phi, entry in zip(join.stack_phis, st.stack):
            if phi is not None:
                phi.incoming.append(entry.value)

        incoming: dict[int, Value] = {}
        flags: dict[int, Value] = {}

        reread = {
            index
            for index, want in enumerate(join.entry_locals)
            if rereads and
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
            self._effects.guard_frame(first, block=blk, state=st)

        for index, want in enumerate(join.entry_locals):
            local_phi = join.local_phis.get(index)
            cur = st.locals[index]
            if local_phi is not None and local_phi.rep is not Rep.REF:
                rep = check.not_none(local_phi.rep)
                live_phi = join.live_phis.get(index)
                if live_phi is None:
                    incoming[index] = self.number_of(index, rep, arrival, first)

                elif cur is None or isinstance(cur, (Unbound, Safe)):
                    incoming[index] = graph.emit_at(
                        ConstInt(value=0) if rep is Rep.INT else ConstFloat(obj=_ZERO),
                        block=blk,
                    )
                    flags[index] = graph.emit_at(ConstBool(value=False), block=blk)

                elif isinstance(cur, Value) and cur.rep is rep:
                    incoming[index] = cur
                    flags[index] = st.live.get(index) or graph.emit_at(ConstBool(value=True), block=blk)

                else:
                    incoming[index] = self.number_of(index, rep, arrival, first)
                    flags[index] = graph.emit_at(ConstBool(value=True), block=blk)

            elif isinstance(want, Safe):
                if is_pending(cur):
                    frames.materialize_local(index, block=blk, state=st)
                elif not st.droppable(cur):
                    asked = cfg.loops.get(label, {}).get(index)
                    if asked is None:
                        raise HirUnsupportedError('join', f'local {index} into {label}')
                    self.number_of(index, asked, arrival, first)

            elif local_phi is not None:
                if is_pending(cur):
                    cur = frames.materialize_local(index, block=blk, state=st)
                if not isinstance(cur, Value):
                    cur = graph.emit_at(LoadLocal(index=index), block=blk)
                incoming[index] = cur

            elif isinstance(want, Value):
                if (
                        isinstance(cur, Value) and
                        cur is not want and
                        st.ints.get(cur) is not want and
                        st.floats.get(cur) is not want and
                        index not in reread
                ):
                    raise HirUnsupportedError('join', f'local {index} into {label} is {cur.name}, was {want.name}')

            elif is_pending(cur):
                frames.materialize_local(index, block=blk, state=st)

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
            merge_pending: list[int],
            stack_borrowed: set[int],
    ) -> set[int]:
        cfg = self._cfg
        members = cfg.loop_members.get(label, ())
        # Weight each local by loop-nesting depth of blocks in `members` that access it so innermost-loop
        # temporaries beat outer-loop variables when > `_MAX_NUMBER_LOCALS` numeric locals compete.
        depth_by_lbl: dict[str, int] = {}
        for lbl in members:
            d = 0
            for mset in cfg.loop_members.values():
                if lbl in mset:
                    d += 1
            depth_by_lbl[lbl] = d

        weight: dict[int, int] = {}
        for lbl in members:
            w = 1 << (2 * min(depth_by_lbl.get(lbl, 1), 6))
            for ins in cfg.by_label[lbl].instrs:
                nm = ins.opinfo.name
                if nm in (
                        'LOAD_FAST', 'LOAD_FAST_BORROW', 'LOAD_FAST_CHECK', 'LOAD_FAST_AND_CLEAR',
                        'STORE_FAST',
                ):
                    weight[ins.oparg] = weight.get(ins.oparg, 0) + w
                elif nm in (
                        'LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
                        'STORE_FAST_LOAD_FAST', 'STORE_FAST_STORE_FAST',
                ):
                    a = ins.oparg >> 4
                    b = ins.oparg & 0xF
                    weight[a] = weight.get(a, 0) + w
                    weight[b] = weight.get(b, 0) + w

        pinned_inv = [i for i in inv_pending if i in stack_borrowed]
        keep: set[int] = set(pinned_inv)
        budget = max(0, _MAX_NUMBER_LOCALS - len(keep))
        pred_set = set(pred_cands)
        pool = [i for i in (*pred_cands, *inv_pending, *merge_pending) if i not in keep]
        pool.sort(key=lambda i: (weight.get(i, 0), 1 if i in pred_set else 0, -i), reverse=True)
        for i in pool:
            if budget <= 0:
                break
            keep.add(i)
            budget -= 1
        return {i for i in (*pred_cands, *inv_pending, *merge_pending) if i not in keep}

    def open_join(self, block: DecodedBlock) -> State:
        """The state a block where several edges meet is entered with: phis, fed by the edges recorded so far."""

        cfg = self._cfg
        graph = self._graph
        join = cfg.joins[block.label]
        target = cfg.blocks[block.label]
        looping = block.label in cfg.loops
        if not looping and len(join.arrivals) == 1:
            a = join.arrivals[0]
            target.preds = [a.block]
            join.opened = True
            return a.state.copy()

        first = join.arrivals[0].state
        stores = cfg.loops.get(block.label, {}) if looping else {}
        unprof_ints = cfg.loop_unprofiled_ints.get(block.label, ()) if looping else ()
        st = State(
            [],
            [],
            {k: v for k, v in first.ints.items() if all(a.state.ints.get(k) is v for a in join.arrivals)},
            {k: v for k, v in first.floats.items() if all(a.state.floats.get(k) is v for a in join.arrivals)},
            {
                k: v for k, v in first.types.items()
                if (type_in(v.cls, IMMUTABLE_TYPES) if looping else True) and
                all(a.state.types.get(k) == v for a in join.arrivals)
            },
        )

        def phi_of(rep: Rep) -> Phi:
            phi = ta.cast(Phi, graph.graph.add(Phi(rep=rep)))
            target.phis.append(phi)
            cfg.phi_home[phi] = block.label
            return phi

        for depth in range(len(first.stack)):
            entries = [a.state.stack[depth] for a in join.arrivals]
            same = entries[0].value
            if not looping and isinstance(same, (Const, Null)) and all(e.value is same for e in entries):
                join.stack_phis.append(None)
                st.stack.append(dc.replace(entries[0]))
                continue

            reps = {e.value.rep for e in entries}
            plain = len(reps) == 1 and not looping and all(e.local is None for e in entries)
            phi = phi_of(check.not_none(next(iter(reps))) if plain else Rep.REF)
            join.stack_phis.append(phi)
            st.stack.append(Entry(phi, owned=phi.rep is Rep.REF))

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

        spill_set: set[int] = set()
        if (
                looping and
                self._scopes.inline is None and
                len(pred_cands) + len(inv_pending) + len(merge_pending) > _MAX_NUMBER_LOCALS
        ):
            spill_set = self._select_loop_spills(block.label, inv_pending, pred_cands, merge_pending, stack_borrowed)

        numbers = 0
        rereads = self._policy.rereads
        for index, info in enumerate(local_infos):
            local: Local
            if info.same_local:
                if index in spill_set:
                    local = None
                else:
                    local = info.vals[0]
                    if info.lives[0] is not None:
                        st.live[index] = info.lives[0]

            elif info.same_pending_val is not None and index not in spill_set and numbers < _MAX_NUMBER_LOCALS:
                local = info.same_pending_val
                if info.lives[0] is not None:
                    st.live[index] = info.lives[0]

            elif (
                    not looping and
                    rereads and
                    all(isinstance(v, LoadLocal) and v.index == index for v in info.vals)
            ):
                local = None

            elif (
                    info.predicted is not None and
                    (info.bound or info.droppable) and
                    index not in spill_set and
                    numbers < _MAX_NUMBER_LOCALS
            ):
                # What the loop stores to it looks to be a machine number: taken to be one all the way round. Where
                # it is not bound every way in - a loop's own temporary, first stored to inside it - a flag goes
                # round with the number, saying whether the number is the local's value yet.
                local = join.local_phis.setdefault(index, phi_of(info.predicted))
                if not info.bound or info.flagged:
                    st.live[index] = join.live_phis.setdefault(index, phi_of(Rep.BOOL))

            elif info.rep in NUMBERS and not info.stored and index not in spill_set and numbers < _MAX_NUMBER_LOCALS:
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
