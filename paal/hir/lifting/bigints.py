"""Infer overflowable big-int producer sites from Tier-1 `OperandTypes` feedback."""
import types
import typing as ta

from ...bytecode.decoding import DecodedCode
from ...bytecode.decoding import DecodedInstr
from ...utils import check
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


_S59_MIN = -(1 << 59)
_S59_MAX = (1 << 59) - 1

_WIDE_BINOP_NAMES: dict[int, str] = {
    0: 'add',
    1: 'and',
    3: 'lshift',
    5: 'mul',
    6: 'mod',
    7: 'or',
    9: 'rshift',
    10: 'sub',
    12: 'xor',
    13: 'add',
    14: 'and',
    16: 'lshift',
    18: 'mul',
    19: 'mod',
    20: 'or',
    22: 'rshift',
    23: 'sub',
    25: 'xor',
}

_WIDE_WRAP_OPS: frozenset[str] = frozenset(('add', 'sub', 'mul', 'lshift', 'and', 'or', 'xor'))
_WIDE_START_OPS: frozenset[str] = frozenset(('mul', 'add', 'sub', 'lshift'))
_WIDE_MID_OPS: frozenset[str] = frozenset(('add', 'sub', 'or', 'xor', 'rshift'))
_WIDE_OVERFLOW_OPS: frozenset[str] = frozenset(('mul', 'add', 'sub', 'lshift'))
_WIDE_PURE_LOADS: frozenset[str] = _LOAD_ONE | _LOAD_PAIR | frozenset(('LOAD_CONST', 'LOAD_SMALL_INT'))


def _is_valid_wide_ops(ops: tuple[str, ...]) -> bool:
    if len(ops) < 2:
        return False
    if ops[-1] == 'and' and all(o in _WIDE_WRAP_OPS for o in ops) and any(o in _WIDE_OVERFLOW_OPS for o in ops):
        return True
    if (
        ops[0] in _WIDE_START_OPS and
        all(o in _WIDE_MID_OPS for o in ops[1:-1]) and (
            ops[-1] in ('mod', 'rshift') or
            (ops[-1] == 'and' and 'rshift' in ops[1:-1])
        )
    ):
        return True
    return False


def find_wide_chain_sites(
        code: types.CodeType,
        decoded: DecodedCode,
        profile: Profile,
) -> frozenset[int]:
    """
    Identify same-block, stack-only round-trip wide-int chains (`FuseWideInts` targets) whose leaf inputs are
    compact `s59` ints (`not big_int`) and whose intermediate overflow is reduced back into `s59` by `%`, `&`, or `>>`.

    Keeping these sites unboxed (instead of promoting them to `IntArithObj` via `infer_profile_big_ints`) lets loop
    variables (such as `res` and `b` in 50-bit modular exponentiation) stay unboxed `Rep.INT` phis and fuse cleanly
    into `IntWideChain` with zero `PyLong` allocations.
    """

    if isinstance(profile, EmptyProfile):
        return frozenset()

    wide_sites: set[int] = set()
    # Stack items:
    # - ('other',)                 : non-chain compact value
    # - ('const', int_val)         : integer constant (for mask/shift/mod checks)
    # - ('chain', offs, ops, big)  : stack-only chain of BINARY_OPs with non-big leaf inputs
    # - None                       : unknown / invalidated
    for blk in decoded.blocks:
        stk: list[tuple[ta.Any, ...] | None] = []
        for ins in blk.instrs:
            nm = ins.opinfo.name
            arg = ins.oparg
            if nm in _LOAD_ONE:
                stk.append(('other',))
                continue
            if nm in _LOAD_PAIR:
                stk.append(('other',))
                stk.append(('other',))
                continue
            if nm == 'LOAD_SMALL_INT':
                stk.append(('const', arg))
                continue
            if nm == 'LOAD_CONST':
                cv = code.co_consts[arg]
                if type(cv) is int and _S59_MIN <= cv <= _S59_MAX:
                    stk.append(('const', cv))
                else:
                    stk.append(None)
                continue

            if nm == 'BINARY_OP' and len(stk) >= 2:
                rhs = stk.pop()
                lhs = stk.pop()
                op_name = _WIDE_BINOP_NAMES.get(arg)
                ot = profile.read(OperandTypes, ins.offset)
                if (
                    op_name is not None and
                    ot is not None and
                    len(ot) == 2 and
                    ot[0].cls is int and
                    ot[1].cls is int
                ):
                    l_is_ch = lhs is not None and lhs[0] == 'chain'
                    r_is_ch = rhs is not None and rhs[0] == 'chain'

                    # Validate constant constraints for shifts, masks, and mod.
                    def _const_ok(other: tuple[ta.Any, ...] | None, is_rhs: bool) -> bool:
                        if other is None or other[0] != 'const':
                            return True
                        cv = other[1]
                        if op_name in ('lshift', 'rshift') and is_rhs:
                            return 0 <= cv < 59
                        if op_name == 'and':
                            return 0 <= cv <= _S59_MAX
                        if op_name == 'mod' and is_rhs:
                            return cv != 0 and _S59_MIN <= cv <= _S59_MAX
                        return True

                    if not l_is_ch and not r_is_ch:
                        if (
                            op_name in _WIDE_START_OPS and
                            lhs is not None and
                            rhs is not None and
                            not ot[0].big_int and
                            not ot[1].big_int and
                            _const_ok(rhs, True)
                        ):
                            stk.append(('chain', (ins.offset,), (op_name,), False))
                            continue
                    elif l_is_ch != r_is_ch:
                        ch = check.not_none(lhs if l_is_ch else rhs)
                        other = rhs if l_is_ch else lhs
                        other_big = ot[1].big_int if l_is_ch else ot[0].big_int
                        ch_big = ot[0].big_int if l_is_ch else ot[1].big_int
                        ok_dir = l_is_ch or op_name in ('add', 'mul', 'and', 'or', 'xor', 'sub')
                        if (
                            ok_dir and
                            other is not None and
                            not other_big and
                            _const_ok(other, l_is_ch) and
                            len(ch[1]) < 12
                        ):
                            new_offs: tuple[int, ...] = (*ch[1], ins.offset)
                            new_ops: tuple[str, ...] = (*ch[2], op_name)
                            saw_big = bool(ch[3] or ch_big)
                            if op_name in ('mod', 'and', 'rshift') and _is_valid_wide_ops(new_ops):
                                if saw_big:
                                    wide_sites.update(new_offs)
                                stk.append(('other',))
                                continue
                            if (
                                op_name in _WIDE_WRAP_OPS or
                                (op_name == 'rshift' and ch[2][0] in _WIDE_START_OPS)
                            ):
                                stk.append(('chain', new_offs, new_ops, saw_big))
                                continue

                # Any unhandled BINARY_OP invalidates active chains on the stack.
                stk = [None if (it is not None and it[0] == 'chain') else it for it in stk]
                stk.append(None)
                continue

            # Any other instruction (calls, stores, attrs, etc.) invalidates live chains on the stack.
            stk = [None if (it is not None and it[0] == 'chain') else it for it in stk]
            pops = ins.opinfo.pops(arg)
            pushes = ins.opinfo.pushes(arg)
            if pops > 0:
                if pops >= len(stk):
                    stk.clear()
                else:
                    del stk[len(stk) - pops:]
            if pushes > 0:
                stk.extend((None,) * pushes)

    return frozenset(wide_sites)


def infer_profile_big_ints(
        code: types.CodeType,
        decoded: DecodedCode,
        profile: Profile,
        *,
        wide_sites: frozenset[int] | None = None,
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

    if wide_sites is None:
        wide_sites = find_wide_chain_sites(code, decoded, profile)

    return frozenset(inferred - wide_sites)
