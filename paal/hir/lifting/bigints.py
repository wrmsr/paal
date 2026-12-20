"""Infer overflowable big-int producer sites from Tier-1 `OperandTypes` feedback."""
import types
import typing as ta

from ...bytecode.decoding import DecodedCode
from ...bytecode.decoding import DecodedInstr
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.operand_types import Seen
from ..profiling.probes import the
from ..profiling.profile import EmptyProfile
from ..profiling.profile import Profile


##


# `BINARY_OP` opargs (standard and inplace) whose output can exceed signed 60-bit `Rep.INT` from compact inputs:
# `+`, `-`, `*`, `<<`, `**`, `//` (Python 3.15 `opcode._nb_ops`).
_OVERFLOWABLE_BINOPS: frozenset[int] = frozenset((
    0, 13,   # +, +=
    2, 15,   # //, //=
    3, 16,   # <<, <<=
    5, 18,   # *, *=
    8, 21,   # **, **=
    10, 23,  # -, -=
))

_LOAD_ONE: frozenset[str] = frozenset((
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_CHECK',
))

_LOAD_PAIR: frozenset[str] = frozenset((
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
))

_SLOT_CLOBBERS: frozenset[str] = frozenset((
    'DELETE_FAST',
    'LOAD_FAST_AND_CLEAR',
    'STORE_FAST_MAYBE_NULL',
))

_ALL_LOCALS_CLOBBERS: frozenset[str] = frozenset((
    'LOAD_LOCALS',
    'LOAD_FROM_DICT_OR_GLOBALS',
    'LOAD_FROM_DICT_OR_DEREF',
))


_ProdItem: ta.TypeAlias = int | tuple['_ProdItem', ...] | None


def _step_prod_stack(
        instr: DecodedInstr,
        stk: list[_ProdItem],
        loc_prod: dict[int, _ProdItem],
        on_store: ta.Callable[[int, _ProdItem], None] | None = None,
) -> None:
    name = instr.opinfo.name
    arg = instr.oparg

    def pop1() -> _ProdItem:
        return stk.pop() if stk else None

    def set_loc(idx: int, val: _ProdItem) -> None:
        if val is not None:
            loc_prod[idx] = val
        else:
            loc_prod.pop(idx, None)
        if on_store is not None:
            on_store(idx, val)

    if name in _LOAD_ONE:
        stk.append(loc_prod.get(arg))
    elif name in _LOAD_PAIR:
        stk.append(loc_prod.get(arg >> 4))
        stk.append(loc_prod.get(arg & 15))
    elif name == 'COPY':
        stk.append(stk[-arg] if 1 <= arg <= len(stk) else None)
    elif name == 'SWAP':
        if 2 <= arg <= len(stk):
            stk[-1], stk[-arg] = stk[-arg], stk[-1]
        else:
            stk.clear()
    elif name == 'BUILD_TUPLE':
        if arg == 0:
            stk.append(())
        elif len(stk) >= arg:
            items = tuple(stk[len(stk) - arg:])
            del stk[len(stk) - arg:]
            stk.append(items)
        else:
            stk.clear()
            stk.append(None)
    elif name == 'UNPACK_SEQUENCE':
        top = pop1()
        if isinstance(top, tuple) and len(top) == arg:
            stk.extend(reversed(top))
        else:
            stk.extend((None,) * arg)
    elif name == 'STORE_FAST':
        set_loc(arg, pop1())
    elif name == 'STORE_FAST_LOAD_FAST':
        set_loc(arg >> 4, pop1())
        stk.append(loc_prod.get(arg & 15))
    elif name == 'STORE_FAST_STORE_FAST':
        v1 = pop1()
        v2 = pop1()
        set_loc(arg >> 4, v1)
        set_loc(arg & 15, v2)
    elif name == 'BINARY_OP':
        pop1()
        pop1()
        stk.append(instr.offset if arg in _OVERFLOWABLE_BINOPS else None)
    elif name == 'UNARY_NEGATIVE':
        pop1()
        stk.append(instr.offset)
    else:
        if name in _SLOT_CLOBBERS:
            loc_prod.pop(arg, None)
        elif name in _ALL_LOCALS_CLOBBERS:
            loc_prod.clear()
        pops = instr.opinfo.pops(arg)
        pushes = instr.opinfo.pushes(arg)
        if pops > 0:
            if pops >= len(stk):
                stk.clear()
            else:
                del stk[len(stk) - pops:]
        if pushes > 0:
            stk.extend((None,) * pushes)


def infer_profile_big_ints(
        code: types.CodeType,
        decoded: DecodedCode,
        profile: Profile,
) -> frozenset[int]:
    """
    Back-propagate `OperandTypes` `Seen.big_int` feedback to unambiguous overflowable producers.

    When Tier 1 records a `>= 2**60` (`BIG_INT`) operand at a consumer instruction (e.g. `|` after `a << 30`),
    its immediate overflowable producer (`BINARY_OP` in `+`, `-`, `*`, `<<`, `**`, `//` or `UNARY_NEGATIVE`) has
    already overflowed signed 60-bit `Rep.INT` during profiling; promoting it upfront avoids Tier-2 overflow
    deopts and storm rounds altogether.
    """

    if isinstance(profile, EmptyProfile):
        return frozenset()

    big_consumers: dict[int, tuple[Seen, ...]] = {}
    for blk in decoded.blocks:
        for ins in blk.instrs:
            ot = profile.read(OperandTypes, ins.offset)
            if ot is not None and any(s.big_int for s in ot):
                big_consumers[ins.offset] = ot
    if not big_consumers:
        return frozenset()

    n_params = (
        code.co_argcount +
        code.co_kwonlyargcount +
        bool(code.co_flags & 0x04) +
        bool(code.co_flags & 0x08)
    )

    # Pass 1: find non-parameter locals written once across the whole function from an unambiguous producer.
    write_counts: dict[int, int] = {}
    first_prod: dict[int, int] = {}
    has_all_clobber = False

    def note_store(idx: int, val: _ProdItem) -> None:
        write_counts[idx] = write_counts.get(idx, 0) + 1
        if idx >= n_params and isinstance(val, int) and write_counts[idx] == 1:
            first_prod[idx] = val
        else:
            first_prod.pop(idx, None)

    for blk in decoded.blocks:
        stk: list[_ProdItem] = []
        loc_prod: dict[int, _ProdItem] = {}
        for ins in blk.instrs:
            nm = ins.opinfo.name
            if nm in _SLOT_CLOBBERS:
                write_counts[ins.oparg] = write_counts.get(ins.oparg, 0) + 2
                first_prod.pop(ins.oparg, None)
            elif nm in _ALL_LOCALS_CLOBBERS:
                has_all_clobber = True
            _step_prod_stack(ins, stk, loc_prod, note_store)

    single_loc_prod: dict[int, _ProdItem] = (
        {}
        if has_all_clobber else
        {idx: off for idx, off in first_prod.items() if write_counts.get(idx) == 1}
    )

    # Pass 2: match every `BIG_INT` consumer operand against the stack producer reaching it.
    probe = the(OperandTypes)
    inferred: set[int] = set()
    for blk in decoded.blocks:
        stk = []
        loc_prod = dict(single_loc_prod)
        for ins in blk.instrs:
            ot = big_consumers.get(ins.offset)
            if ot is not None:
                watches = probe.watches(ins)
                pops = ins.opinfo.pops(ins.oparg)
                if watches is not None and len(stk) >= pops:
                    base = len(stk) - pops
                    for pos, seen in zip(watches, ot):
                        if seen.big_int and 0 <= pos < pops:
                            prod = stk[base + pos]
                            if isinstance(prod, int):
                                inferred.add(prod)
            _step_prod_stack(ins, stk, loc_prod)

    return frozenset(inferred)
