"""
Bizarre CPython 3.15.3t bytecode synthesizer (stack-sound differential lane + malformed decode-only lane).

Synthesizes valid `types.CodeType` objects with control-flow, operand-stack, `EXTENDED_ARG`, and `co_exceptiontable`
shapes that CPython's compiler never emits (irreducible multi-entry loops with live operand stacks, non-zero-depth
exception handlers jumping back into loops, redundant `EXTENDED_ARG` prefixes, dead/NOP jump pads, >64 locals,
wide 3.15 opcode sweeps, and non-empty-stack generator yields), plus deliberately corrupted bytecode for fail-closed
decoder/compiler fuzzing.
"""
import opcode
import random
import types
import typing as ta

from .bytecodeasm import COMMON_CONSTANT_COUNT
from .bytecodeasm import COMPARE_OPARGS
from .bytecodeasm import AsmExcEntry
from .bytecodeasm import AsmFuncSpec
from .bytecodeasm import AsmInstr
from .bytecodeasm import AsmItem
from .bytecodeasm import AsmLabel
from .bytecodeasm import assemble_function
from .models import FuzzCase


##


BYTECODE_PROFILES: tuple[str, ...] = (
    'bc_cfg',
    'bc_exc',
    'bc_ops',
    'bc_gen',
)

_CO_OPTIMIZED = 0x01
_CO_NEWLOCALS = 0x02
_CO_GENERATOR = 0x20

# Safe BINARY_OP opargs for integers (avoiding div-by-zero / negative shift / huge pow).
_SAFE_INT_BINOPS: tuple[int, ...] = (
    0,   # +
    1,   # &
    5,   # *
    7,   # |
    10,  # -
    12,  # ^
    13,  # +=
    14,  # &=
    18,  # *=
    20,  # |=
    23,  # -=
    25,  # ^=
)


def _maybe_ext(rng: random.Random, prob: float = 0.25) -> int:
    if rng.random() < prob:
        return rng.choice((1, 2))
    return 0


def _juggle_stack(rng: random.Random, items: list[AsmItem], depth: int) -> None:
    """Emit stack-neutral COPY/SWAP/NOP/NOT_TAKEN/LOAD_COMMON_CONSTANT+POP gadgets at current `depth`."""

    if rng.random() < 0.4:
        items.append(AsmInstr('NOP'))
    if depth >= 2 and rng.random() < 0.6:
        k = rng.randint(2, min(depth, 4))
        items.append(AsmInstr('SWAP', k, ext_prefix=_maybe_ext(rng, 0.2)))
        items.append(AsmInstr('SWAP', k))
    if depth >= 1 and rng.random() < 0.6:
        k = rng.randint(1, min(depth, 4))
        items.append(AsmInstr('COPY', k, ext_prefix=_maybe_ext(rng, 0.2)))
        items.append(AsmInstr('POP_TOP'))
    if rng.random() < 0.35:
        items.append(AsmInstr('LOAD_COMMON_CONSTANT', rng.randrange(COMMON_CONSTANT_COUNT)))
        items.append(AsmInstr('POP_TOP'))


##
# Profile bc_cfg: Irreducible 2-entry loops with live non-zero operand stacks, EXTENDED_ARG, dead blocks, >64 locals


def _build_bc_cfg(rng: random.Random, seed: int) -> dict[str, ta.Any]:
    stack_carry = rng.randint(1, 3)  # live operand stack items carried across the irreducible loop!
    pad_locals = rng.choice((0, 34, 66))
    fuel_init = rng.randint(5, 11)
    binop_a = rng.choice(_SAFE_INT_BINOPS)
    binop_b = rng.choice(_SAFE_INT_BINOPS)
    cmp_a = rng.choice(tuple(COMPARE_OPARGS.values()))
    cmp_b = rng.choice(tuple(COMPARE_OPARGS.values()))
    land_on_nop = rng.random() < 0.7

    # Locals: 0=a, 1=b, 2=mode, 3=fuel, 4=acc, [5..5+pad_locals-1 = padded locals]
    base_vars = ['a', 'b', 'mode', 'fuel', 'acc']
    extra_vars = [f'_p{i}' for i in range(pad_locals)]
    varnames = tuple(base_vars + extra_vars)
    high_local = len(varnames) - 1 if pad_locals > 0 else 4

    consts: tuple[ta.Any, ...] = (
        0, 1, 2, fuel_init, 0xFFFF, 7, -3, 576460752303423487,
    )

    items: list[AsmItem] = [
        AsmInstr('RESUME', 0),
        # Initialize fuel = fuel_init, acc = a, and high_local = b (tests >32 / >64 local slots!).
        AsmInstr('LOAD_CONST', 3, ext_prefix=_maybe_ext(rng, 0.4)),
        AsmInstr('STORE_FAST', 3, ext_prefix=_maybe_ext(rng, 0.3)),
        AsmInstr('LOAD_FAST_BORROW', 0),
        AsmInstr('STORE_FAST', 4),
        AsmInstr('LOAD_FAST', 1, ext_prefix=_maybe_ext(rng, 0.3)),
        AsmInstr('STORE_FAST', high_local, ext_prefix=_maybe_ext(rng, 0.4)),
    ]

    # Push `stack_carry` live values onto operand stack BEFORE entering the irreducible 2-entry loop!
    for k in range(stack_carry):
        items.append(AsmInstr('LOAD_FAST', k % 2, ext_prefix=_maybe_ext(rng, 0.25)))
        items.append(AsmInstr('LOAD_SMALL_INT', k + 3))
        items.append(AsmInstr('BINARY_OP', 0))  # +

    _juggle_stack(rng, items, stack_carry)

    # Branch to either L_A or L_B with `stack_carry` live values on stack -> IRREDUCIBLE 2-ENTRY LOOP!
    items.extend([
        AsmInstr('LOAD_FAST_BORROW', 2),
        AsmInstr('LOAD_SMALL_INT', 0),
        AsmInstr('COMPARE_OP', cmp_a),
        AsmInstr('TO_BOOL'),
        AsmInstr('POP_JUMP_IF_FALSE', target='L_B_PAD' if land_on_nop else 'L_B', ext_prefix=_maybe_ext(rng, 0.5)),
        AsmInstr('NOT_TAKEN'),
        AsmInstr('JUMP_FORWARD', target='L_A_PAD' if land_on_nop else 'L_A', ext_prefix=_maybe_ext(rng, 0.4)),
    ])

    # Unreachable dead block with valid stack ops (tests dead-block handling in decoder/lifter/passes).
    items.extend([
        AsmLabel('L_DEAD'),
        AsmInstr('NOP'),
        AsmInstr('LOAD_COMMON_CONSTANT', 7),
        AsmInstr('POP_TOP'),
        AsmInstr('JUMP_FORWARD', target='L_A'),
    ])

    # Entry A of irreducible loop (depth == stack_carry).
    items.append(AsmLabel('L_A_PAD'))
    if land_on_nop:
        items.append(AsmInstr('NOP'))
    items.append(AsmLabel('L_A'))
    _juggle_stack(rng, items, stack_carry)
    # Check fuel > 0
    items.extend([
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('LOAD_SMALL_INT', 0),
        AsmInstr('COMPARE_OP', COMPARE_OPARGS[('>', True)]),
        AsmInstr('POP_JUMP_IF_FALSE', target='L_EXIT', ext_prefix=_maybe_ext(rng, 0.4)),
        # fuel -= 1
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('LOAD_SMALL_INT', 1),
        AsmInstr('BINARY_OP', 10),
        AsmInstr('STORE_FAST', 3),
        # Mutate TOS (live stack value!) using binop_a with high_local, mask to avoid huge ints.
        AsmInstr('LOAD_FAST', high_local, ext_prefix=_maybe_ext(rng, 0.3)),
        AsmInstr('BINARY_OP', binop_a, ext_prefix=_maybe_ext(rng, 0.25)),
        AsmInstr('LOAD_CONST', 4),  # 0xFFFF
        AsmInstr('BINARY_OP', 1),   # &
        # Update acc = (acc + TOS_copy) & 0xFFFF
        AsmInstr('COPY', 1),
        AsmInstr('LOAD_FAST', 4),
        AsmInstr('BINARY_OP', 0),
        AsmInstr('LOAD_CONST', 4),
        AsmInstr('BINARY_OP', 1),
        AsmInstr('STORE_FAST', 4),
    ])
    if stack_carry >= 2:
        items.append(AsmInstr('SWAP', stack_carry))
    # Conditionally fall through to L_B or loop back to L_A!
    items.extend([
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('LOAD_SMALL_INT', 1),
        AsmInstr('BINARY_OP', 1),  # fuel & 1
        AsmInstr('TO_BOOL'),
        AsmInstr('POP_JUMP_IF_FALSE', target='L_B', ext_prefix=_maybe_ext(rng, 0.3)),
        AsmInstr('JUMP_BACKWARD', target='L_A', ext_prefix=_maybe_ext(rng, 0.5)),
    ])

    # Entry B of irreducible loop (depth == stack_carry).
    items.append(AsmLabel('L_B_PAD'))
    if land_on_nop:
        items.append(AsmInstr('NOP'))
        items.append(AsmInstr('NOT_TAKEN'))
    items.append(AsmLabel('L_B'))
    _juggle_stack(rng, items, stack_carry)
    items.extend([
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('LOAD_SMALL_INT', 0),
        AsmInstr('COMPARE_OP', COMPARE_OPARGS[('>', True)]),
        AsmInstr('POP_JUMP_IF_FALSE', target='L_EXIT'),
        # fuel -= 1
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('LOAD_SMALL_INT', 1),
        AsmInstr('BINARY_OP', 10),
        AsmInstr('STORE_FAST', 3),
        # Mutate TOS with acc and binop_b
        AsmInstr('LOAD_FAST', 4),
        AsmInstr('BINARY_OP', binop_b, ext_prefix=_maybe_ext(rng, 0.25)),
        AsmInstr('LOAD_CONST', 4),
        AsmInstr('BINARY_OP', 1),
        # Update high_local
        AsmInstr('COPY', 1),
        AsmInstr('LOAD_FAST', high_local),
        AsmInstr('BINARY_OP', 12),  # ^
        AsmInstr('STORE_FAST', high_local),
        # Decide whether to jump back to L_A (closing irreducible cycle!) or exit.
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('LOAD_SMALL_INT', 0),
        AsmInstr('COMPARE_OP', cmp_b),
        AsmInstr('TO_BOOL'),
        AsmInstr('POP_JUMP_IF_FALSE', target='L_EXIT'),
        AsmInstr('JUMP_BACKWARD', target='L_A', ext_prefix=_maybe_ext(rng, 0.5)),
    ])

    # Exit (depth == stack_carry): build tuple of all carried stack values + acc + high_local + fuel!
    items.extend([
        AsmLabel('L_EXIT'),
        AsmInstr('LOAD_FAST', 4),
        AsmInstr('LOAD_FAST', high_local),
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('BUILD_TUPLE', stack_carry + 3),
        AsmInstr('RETURN_VALUE'),
    ])

    fspec = AsmFuncSpec(
        name='bc_irred',
        argnames=('a', 'b', 'mode'),
        varnames=varnames,
        consts=consts,
        names=(),
        items=tuple(items),
    )

    harness = """
TYPICAL_STEPS = 4
ADVERSARIAL_STEPS = 4
MUTATE_PHASES = 0
TARGETS = ('bc_irred',)

def run_typical(step):
    return (
        bc_irred(step + 3, step * 5 + 1, 0),
        bc_irred(step + 7, step * 2 - 4, 1),
    )

def run_adversarial(step):
    vals = [
        (576460752303423487, 1, 0),
        (576460752303423488, -5, 1),
        (True, False, 0),
        (10**22, 10**21, 1),
    ]
    a, b, m = vals[step % 4]
    return bc_irred(a, b, m)

def refcount_probe(sentinels):
    out = [bc_irred(i + 1, i + 2, i % 2) for i in range(len(sentinels))]
    return len(out)
"""
    return {'funcs': [fspec.to_dict()], 'harness_source': harness}


##
# Profile bc_exc: Exotic co_exceptiontable (depth > 0, lasti=True/False, shared handlers, loop re-entry)


def _build_bc_exc(rng: random.Random, seed: int) -> dict[str, ta.Any]:
    keep_depth = rng.randint(1, 3)
    use_lasti = rng.choice((False, True))
    reenter_loop = rng.random() < 0.7

    # Locals: 0=x, 1=d, 2=do_del, 3=fuel, 4=acc, 5=tmp
    varnames = ('x', 'd', 'do_del', 'fuel', 'acc', 'tmp')
    consts: tuple[ta.Any, ...] = (0, 1, 100, 'missing', 'k', -777)

    items: list[AsmItem] = [
        AsmInstr('RESUME', 0),
        AsmInstr('LOAD_SMALL_INT', 4),
        AsmInstr('STORE_FAST', 3),  # fuel = 4
        AsmInstr('LOAD_SMALL_INT', 0),
        AsmInstr('STORE_FAST', 4),  # acc = 0
        AsmInstr('LOAD_FAST', 0),
        AsmInstr('STORE_FAST', 5),  # tmp = x
        # Optionally DELETE_FAST tmp to provoke UnboundLocalError inside protected range!
        AsmInstr('LOAD_FAST', 2),
        AsmInstr('TO_BOOL'),
        AsmInstr('POP_JUMP_IF_FALSE', target='L_PRE_STACK'),
        AsmInstr('DELETE_FAST', 5),
        AsmLabel('L_PRE_STACK'),
    ]

    # Push `keep_depth` values onto operand stack BEFORE entering the protected loop!
    # The exception handler has depth == keep_depth, so unwinding must preserve all `keep_depth` items!
    for k in range(keep_depth):
        items.append(AsmInstr('LOAD_SMALL_INT', 10 + k))

    items.extend([
        AsmLabel('L_LOOP'),
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('LOAD_SMALL_INT', 0),
        AsmInstr('COMPARE_OP', COMPARE_OPARGS[('>', True)]),
        AsmInstr('POP_JUMP_IF_FALSE', target='L_DONE'),
        # fuel -= 1
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('LOAD_SMALL_INT', 1),
        AsmInstr('BINARY_OP', 10),
        AsmInstr('STORE_FAST', 3),
        # Protected range 1: may raise ZeroDivisionError (100 // x) or UnboundLocalError (LOAD_FAST_CHECK tmp).
        AsmLabel('L_TRY1_START'),
        AsmInstr('LOAD_CONST', 2),  # 100
        AsmInstr('LOAD_FAST_CHECK', 5, ext_prefix=_maybe_ext(rng, 0.3)),
        AsmInstr('BINARY_OP', 2),   # //
        AsmInstr('LOAD_FAST', 4),
        AsmInstr('BINARY_OP', 0),   # +
        AsmInstr('STORE_FAST', 4),
        AsmLabel('L_TRY1_END'),
        # Unprotected gap between range 1 and range 2!
        AsmInstr('NOP'),
        # Protected range 2 (shares the EXACT same handler L_HANDLER!): d[key]
        AsmLabel('L_TRY2_START'),
        AsmInstr('LOAD_FAST', 1),
        AsmInstr('LOAD_CONST', 4),  # 'k'
        AsmInstr('BINARY_OP', 26),  # []
        AsmInstr('LOAD_FAST', 4),
        AsmInstr('BINARY_OP', 0),
        AsmInstr('STORE_FAST', 4),
        AsmLabel('L_TRY2_END'),
        AsmInstr('JUMP_BACKWARD', target='L_LOOP', ext_prefix=_maybe_ext(rng, 0.3)),

        # Shared exotic handler! Entry stack has: keep_depth items, [lasti if use_lasti], exc.
        AsmLabel('L_HANDLER'),
        # Pop exc (and lasti if present), add -777 to acc, restore tmp=1 so next loop trip succeeds!
        AsmInstr('POP_TOP'),
    ])
    if use_lasti:
        # In CPython 3.15, `lasti` is pushed as a tagged-int _PyStackRef (valid for POP_TOP / RERAISE 1).
        items.append(AsmInstr('POP_TOP'))
    items.extend([
        AsmInstr('LOAD_CONST', 5),  # -777
        AsmInstr('LOAD_FAST', 4),
        AsmInstr('BINARY_OP', 0),
        AsmInstr('STORE_FAST', 4),
        AsmInstr('LOAD_SMALL_INT', 1),
        AsmInstr('STORE_FAST', 5),  # rebind tmp = 1
        AsmInstr('JUMP_BACKWARD', target='L_LOOP') if reenter_loop else AsmInstr('JUMP_FORWARD', target='L_DONE'),

        AsmLabel('L_DONE'),
        AsmInstr('LOAD_FAST', 4),
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('BUILD_TUPLE', keep_depth + 2),
        AsmInstr('RETURN_VALUE'),
    ])

    exc_table = (
        AsmExcEntry('L_TRY1_START', 'L_TRY1_END', 'L_HANDLER', depth=keep_depth, lasti=use_lasti),
        AsmExcEntry('L_TRY2_START', 'L_TRY2_END', 'L_HANDLER', depth=keep_depth, lasti=use_lasti),
    )

    fspec = AsmFuncSpec(
        name='bc_exc_fn',
        argnames=('x', 'd', 'do_del'),
        varnames=varnames,
        consts=consts,
        names=(),
        items=tuple(items),
        exc_table=exc_table,
    )

    harness = """
TYPICAL_STEPS = 4
ADVERSARIAL_STEPS = 4
MUTATE_PHASES = 0
TARGETS = ('bc_exc_fn',)

def run_typical(step):
    return bc_exc_fn(step + 2, {'k': step * 3 + 1}, False)

def run_adversarial(step):
    cases = [
        (0, {'k': 5}, False),          # ZeroDivisionError in range 1
        (2, {}, False),                # KeyError in range 2
        (3, {'k': 1}, True),           # UnboundLocalError via DELETE_FAST + LOAD_FAST_CHECK
        ('bad', {'k': 2}, False),      # TypeError in range 1
    ]
    x, d, do_del = cases[step % 4]
    return bc_exc_fn(x, d, do_del)

def refcount_probe(sentinels):
    d = {'k': 1, 's': sentinels[0]}
    _ = bc_exc_fn(2, d, False)
    _ = bc_exc_fn(0, {}, True)
    return len(d)
"""
    return {'funcs': [fspec.to_dict()], 'harness_source': harness}


##
# Profile bc_ops: Wide 3.15 opcode sweep (common consts, superinstructions, 2-slot iter, slice/subscr/containers)


def _build_bc_ops(rng: random.Random, seed: int) -> dict[str, ta.Any]:
    cmp_a = rng.choice(tuple(COMPARE_OPARGS.values()))
    cmp_b = rng.choice(tuple(COMPARE_OPARGS.values()))
    invert_is = rng.choice((0, 1))
    invert_in = rng.choice((0, 1))
    cc_a = rng.choice((7, 8, 9, 10, 11))  # None, '', True, False, -1
    cc_b = rng.choice((2, 5, 6))           # tuple, list, set

    # Locals: 0=a, 1=b, 2=seq, 3=acc, 4=tmp, 5=item
    varnames = ('a', 'b', 'seq', 'acc', 'tmp', 'item')
    consts: tuple[ta.Any, ...] = (
        0, 1, 2, 3, 'x', 'y', ('k1', 'k2'), 'val:',
    )
    names = ('len',)

    items: list[AsmItem] = [
        AsmInstr('RESUME', 0),
        # Superinstructions: LOAD_FAST_BORROW_LOAD_FAST_BORROW + BINARY_OP + STORE_FAST_LOAD_FAST
        AsmInstr('LOAD_FAST_BORROW_LOAD_FAST_BORROW', (0 << 4) | 1),
        AsmInstr('BINARY_OP', 0),  # a + b
        AsmInstr('STORE_FAST_LOAD_FAST', (3 << 4) | 0),  # acc = a + b; push a
        AsmInstr('UNARY_NEGATIVE'),
        AsmInstr('UNARY_INVERT'),
        AsmInstr('STORE_FAST', 4),  # tmp = ~(-a)
        # LOAD_FAST_AND_CLEAR outside a comprehension!
        AsmInstr('LOAD_FAST_AND_CLEAR', 4, ext_prefix=_maybe_ext(rng, 0.3)),
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('BINARY_OP', 12),  # ^
        AsmInstr('STORE_FAST', 3),
        # Re-initialize local 4 cleanly.
        AsmInstr('LOAD_SMALL_INT', 5),
        AsmInstr('STORE_FAST', 4),
        # Build dict + list + set + tuple + slice + subscr.
        AsmInstr('LOAD_CONST', 4),  # 'x'
        AsmInstr('LOAD_FAST', 0),
        AsmInstr('LOAD_CONST', 5),  # 'y'
        AsmInstr('LOAD_FAST', 1),
        AsmInstr('BUILD_MAP', 2),
        AsmInstr('COPY', 1),
        AsmInstr('LOAD_CONST', 4),  # 'x'
        AsmInstr('CONTAINS_OP', invert_in),
        AsmInstr('SWAP', 2),
        AsmInstr('POP_TOP'),  # drop map; keep bool result
        AsmInstr('STORE_FAST', 4),
        # Build list [a, b, 3], overwrite [1], slice [0:2], unpack 2 items, STORE_FAST_STORE_FAST!
        AsmInstr('LOAD_FAST', 0),
        AsmInstr('LOAD_FAST', 1),
        AsmInstr('LOAD_SMALL_INT', 3),
        AsmInstr('BUILD_LIST', 3),
        AsmInstr('LOAD_SMALL_INT', 9),
        AsmInstr('COPY', 2),
        AsmInstr('LOAD_SMALL_INT', 1),
        AsmInstr('STORE_SUBSCR'),
        AsmInstr('LOAD_SMALL_INT', 0),
        AsmInstr('LOAD_SMALL_INT', 2),
        AsmInstr('BINARY_SLICE'),
        AsmInstr('UNPACK_SEQUENCE', 2),
        AsmInstr('STORE_FAST_STORE_FAST', (4 << 4) | 5),
        # 3.15 2-slot virtual iterator loop over `seq`!
        AsmInstr('LOAD_FAST', 2),
        AsmInstr('GET_ITER', 0, ext_prefix=_maybe_ext(rng, 0.3)),
        AsmLabel('L_FOR'),
        AsmInstr('FOR_ITER', target='L_END_FOR', ext_prefix=_maybe_ext(rng, 0.3)),
        AsmInstr('STORE_FAST', 5),
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('LOAD_FAST', 5),
        AsmInstr('BINARY_OP', 0),
        AsmInstr('STORE_FAST', 3),
        AsmInstr('JUMP_BACKWARD', target='L_FOR', ext_prefix=_maybe_ext(rng, 0.3)),
        AsmLabel('L_END_FOR'),
        AsmInstr('END_FOR'),
        AsmInstr('POP_ITER'),
        # Global call `len(seq)` via LOAD_GLOBAL (idx<<1)|1 + CALL 1
        AsmInstr('LOAD_GLOBAL', (0 << 1) | 1),  # len + NULL
        AsmInstr('LOAD_FAST', 2),
        AsmInstr('CALL', 1),
        # Comparisons + IS_OP + LOAD_COMMON_CONSTANT + CALL_INTRINSIC_1 (UNARY_POSITIVE = 5)
        AsmInstr('LOAD_FAST', 0),
        AsmInstr('LOAD_FAST', 1),
        AsmInstr('COMPARE_OP', cmp_a),
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('LOAD_SMALL_INT', 0),
        AsmInstr('COMPARE_OP', cmp_b),
        AsmInstr('LOAD_FAST', 4),
        AsmInstr('LOAD_COMMON_CONSTANT', 7),  # None
        AsmInstr('IS_OP', invert_is),
        AsmInstr('LOAD_COMMON_CONSTANT', cc_a),
        # Build 2-elem list -> INTRINSIC_LIST_TO_TUPLE (6)
        AsmInstr('LOAD_FAST', 4),
        AsmInstr('LOAD_FAST', 5),
        AsmInstr('BUILD_LIST', 2),
        AsmInstr('CALL_INTRINSIC_1', 6),
        # Format string using CONVERT_VALUE (2=repr) + FORMAT_SIMPLE + BUILD_STRING 2
        AsmInstr('LOAD_CONST', 7),  # 'val:'
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('CONVERT_VALUE', 2),
        AsmInstr('FORMAT_SIMPLE'),
        AsmInstr('BUILD_STRING', 2),
        # Call common constant type constructor (tuple/list/set)() via PUSH_NULL + CALL 0
        AsmInstr('LOAD_COMMON_CONSTANT', cc_b),
        AsmInstr('PUSH_NULL'),
        AsmInstr('CALL', 0),
        # Pack all 8 results into return tuple!
        AsmInstr('LOAD_FAST', 3),
        AsmInstr('BUILD_TUPLE', 9),
        AsmInstr('RETURN_VALUE'),
    ]

    fspec = AsmFuncSpec(
        name='bc_ops_fn',
        argnames=('a', 'b', 'seq'),
        varnames=varnames,
        consts=consts,
        names=names,
        items=tuple(items),
    )

    harness = """
TYPICAL_STEPS = 4
ADVERSARIAL_STEPS = 4
MUTATE_PHASES = 0
TARGETS = ('bc_ops_fn',)

def run_typical(step):
    return bc_ops_fn(step + 2, step * 3 - 1, [1, 2, 3, step])

def run_adversarial(step):
    seqs = [
        (10, 20, 30),
        range(5),
        [],
        [576460752303423487, 1, 2],
    ]
    return bc_ops_fn(step - 5, True if step == 0 else step + 1, seqs[step % 4])

def refcount_probe(sentinels):
    _ = bc_ops_fn(1, 2, [3, 4])
    return len(sentinels)
"""
    return {'funcs': [fspec.to_dict()], 'harness_source': harness}


##
# Profile bc_gen: Exotic CO_GENERATOR bytecode (live stack across YIELD_VALUE + loop + StopIteration handler)


def _build_bc_gen(rng: random.Random, seed: int) -> dict[str, ta.Any]:
    stack_across_yield = rng.randint(1, 3)

    # Locals: 0=n, 1=i, 2=acc
    varnames = ('n', 'i', 'acc')
    consts: tuple[ta.Any, ...] = (0, 1, 7, 0xFFFF)

    items: list[AsmItem] = [
        AsmInstr('RETURN_GENERATOR'),
        AsmInstr('POP_TOP'),
        AsmLabel('L_START'),
        AsmInstr('RESUME', 0),
        AsmInstr('LOAD_SMALL_INT', 0),
        AsmInstr('STORE_FAST', 1),  # i = 0
        AsmInstr('LOAD_SMALL_INT', 0),
        AsmInstr('STORE_FAST', 2),  # acc = 0
    ]

    # Push `stack_across_yield` values that STAY LIVE ON THE OPERAND STACK ACROSS EVERY YIELD_VALUE!
    for k in range(stack_across_yield):
        items.append(AsmInstr('LOAD_SMALL_INT', 20 + k))

    items.extend([
        AsmLabel('L_LOOP'),
        AsmInstr('LOAD_FAST', 1),
        AsmInstr('LOAD_FAST', 0),
        AsmInstr('COMPARE_OP', COMPARE_OPARGS[('<', True)]),
        AsmInstr('POP_JUMP_IF_FALSE', target='L_DONE', ext_prefix=_maybe_ext(rng, 0.3)),
        # Yield (i + acc) while `stack_across_yield` items sit underneath on the stack!
        AsmInstr('LOAD_FAST', 1),
        AsmInstr('LOAD_FAST', 2),
        AsmInstr('BINARY_OP', 0),
        AsmInstr('YIELD_VALUE', 0),
        AsmInstr('RESUME', 9),
        # Check if sent value is None; if not None, add it to acc, else add 1.
        AsmInstr('COPY', 1),
        AsmInstr('POP_JUMP_IF_NONE', target='L_SENT_NONE'),
        AsmInstr('LOAD_FAST', 2),
        AsmInstr('BINARY_OP', 0),
        AsmInstr('STORE_FAST', 2),
        AsmInstr('JUMP_FORWARD', target='L_INC'),
        AsmLabel('L_SENT_NONE'),
        AsmInstr('POP_TOP'),
        AsmInstr('LOAD_FAST', 2),
        AsmInstr('LOAD_SMALL_INT', 1),
        AsmInstr('BINARY_OP', 0),
        AsmInstr('STORE_FAST', 2),
        AsmLabel('L_INC'),
        # i += 1
        AsmInstr('LOAD_FAST', 1),
        AsmInstr('LOAD_SMALL_INT', 1),
        AsmInstr('BINARY_OP', 0),
        AsmInstr('STORE_FAST', 1),
        AsmInstr('JUMP_BACKWARD', target='L_LOOP', ext_prefix=_maybe_ext(rng, 0.4)),

        AsmLabel('L_DONE'),
        AsmInstr('LOAD_FAST', 2),
        AsmInstr('BUILD_TUPLE', stack_across_yield + 1),
        AsmInstr('RETURN_VALUE'),

        # Standard CPython 3.15 generator StopIteration wrapper handler.
        AsmLabel('L_GEN_EXC'),
        AsmInstr('CALL_INTRINSIC_1', 3),  # INTRINSIC_STOPITERATION_ERROR
        AsmInstr('RERAISE', 1),
    ])

    exc_table = (
        AsmExcEntry('L_START', 'L_GEN_EXC', 'L_GEN_EXC', depth=0, lasti=True),
    )

    fspec = AsmFuncSpec(
        name='bc_gen_fn',
        argnames=('n',),
        varnames=varnames,
        consts=consts,
        names=(),
        items=tuple(items),
        exc_table=exc_table,
        flags=_CO_OPTIMIZED | _CO_NEWLOCALS | _CO_GENERATOR,
    )

    harness = """
TYPICAL_STEPS = 4
ADVERSARIAL_STEPS = 4
MUTATE_PHASES = 0
TARGETS = ('bc_gen_fn', 'drive_bc_gen')

def drive_bc_gen(n, send_vals, do_close):
    g = bc_gen_fn(n)
    out = []
    try:
        out.append(next(g))
        if do_close:
            g.close()
            return (out, 'closed')
        for sv in send_vals:
            out.append(g.send(sv))
        while True:
            out.append(next(g))
    except StopIteration as stop:
        return (out, stop.value)

def run_typical(step):
    return drive_bc_gen(4 + (step % 3), [None, 2, None], False)

def run_adversarial(step):
    if step == 0:
        return drive_bc_gen(0, [], False)
    if step == 1:
        return drive_bc_gen(5, [], True)
    if step == 2:
        return drive_bc_gen(4, [10**20, 3], False)
    return list(bc_gen_fn(6))

def refcount_probe(sentinels):
    res = list(bc_gen_fn(len(sentinels)))
    return len(res)
"""
    return {'funcs': [fspec.to_dict()], 'harness_source': harness}


_BC_BUILDERS: ta.Mapping[str, ta.Callable[[random.Random, int], dict[str, ta.Any]]] = frozendict({
    'bc_cfg': _build_bc_cfg,
    'bc_exc': _build_bc_exc,
    'bc_ops': _build_bc_ops,
    'bc_gen': _build_bc_gen,
})


def generate_bytecode_case(
        seed: int,
        *,
        profile: str | None = None,
        allowed_profiles: ta.Sequence[str] = (),
) -> FuzzCase:
    """Synthesize a stack-sound bizarre bytecode `FuzzCase` safe for differential execution against `ceval`."""

    rng = random.Random(seed)
    if profile is not None:
        chosen = profile
    else:
        pool = [p for p in allowed_profiles if p in _BC_BUILDERS] or list(BYTECODE_PROFILES)
        chosen = rng.choice(pool)
    spec = _BC_BUILDERS[chosen](rng, seed)
    # Sanity check assembly right away so generator bugs surface loudly.
    for raw_fn in spec['funcs']:
        assemble_function(AsmFuncSpec.from_dict(raw_fn), verify=True)
    return FuzzCase(
        case_id=f'{chosen}_{seed}',
        seed=seed,
        kind='bytecode',
        profile=chosen,
        origin='gen',
        bytecode_spec=spec,
    )


##
# Lane 3: Malformed bytecode generator (decode/compile-only; NEVER executed in ceval)


_UNSUPPORTED_OPS: tuple[str, ...] = (
    'MATCH_CLASS',
    'MATCH_KEYS',
    'MATCH_MAPPING',
    'MATCH_SEQUENCE',
    'CHECK_EG_MATCH',
    'BUILD_TEMPLATE',
    'UNPACK_EX',
    'RESERVED',
)


def generate_malformed_case(seed: int) -> FuzzCase:
    """
    Generate deliberately malformed `CodeType` bytes for fail-closed decode/compile fuzzing.
    NEVER executed in `ceval`.
    """

    rng = random.Random(seed)
    variant = rng.choice((
        'stack_underflow',
        'stack_mismatch',
        'bad_jump',
        'corrupt_exctable',
        'bad_generator',
        'dangling_ext_arg',
        'unsupported_op',
        'random_bytes',
        'empty_code',
        'oversized_code',
    ))

    op = opcode.opmap
    co_flags = _CO_OPTIMIZED | _CO_NEWLOCALS
    nlocals = rng.randint(16, 32)
    stacksize = rng.randint(4, 16)
    consts: list[ta.Any] = [None, 0, 1, 2, 'a', 'b', (), 3.5] * 8
    names: list[str] = [f'n{i}' for i in range(64)]
    exc_bytes = b''

    if variant == 'stack_underflow':
        code_bytes = bytes([op['RESUME'], 0, 0, 0, op['POP_TOP'], 0, op['RETURN_VALUE'], 0])
    elif variant == 'stack_mismatch':
        # Branch where one arm pushes 1 item and the other pushes 2 items before joining.
        code_bytes = bytes([
            op['RESUME'], 0, 0, 0,
            op['LOAD_SMALL_INT'], 1,
            op['POP_JUMP_IF_FALSE'], 2, 0, 0,
            op['LOAD_SMALL_INT'], 2,
            op['JUMP_FORWARD'], 2,
            op['LOAD_SMALL_INT'], 3,
            op['LOAD_SMALL_INT'], 4,
            op['RETURN_VALUE'], 0,
        ])
    elif variant == 'bad_jump':
        code_bytes = bytes([op['RESUME'], 0, 0, 0, op['JUMP_FORWARD'], 200, op['RETURN_VALUE'], 0])
    elif variant == 'corrupt_exctable':
        code_bytes = bytes([op['RESUME'], 0, 0, 0, op['LOAD_SMALL_INT'], 1, op['RETURN_VALUE'], 0])
        exc_bytes = bytes(rng.randrange(256) for _ in range(rng.randint(1, 12)))
    elif variant == 'bad_generator':
        sub = rng.randrange(3)
        if sub == 0:
            # YIELD_VALUE without CO_GENERATOR flag.
            code_bytes = bytes([
                op['RESUME'], 0, 0, 0,
                op['LOAD_SMALL_INT'], 1,
                op['YIELD_VALUE'], 0,
                op['RETURN_VALUE'], 0,
            ])
        elif sub == 1:
            # Two RETURN_GENERATOR instructions.
            co_flags |= _CO_GENERATOR
            code_bytes = bytes([
                op['RETURN_GENERATOR'], 0, op['POP_TOP'], 0,
                op['RETURN_GENERATOR'], 0, op['POP_TOP'], 0,
                op['LOAD_SMALL_INT'], 1, op['YIELD_VALUE'], 0, op['RETURN_VALUE'], 0,
            ])
        else:
            # Invalid YIELD_VALUE oparg.
            co_flags |= _CO_GENERATOR
            code_bytes = bytes([
                op['RETURN_GENERATOR'], 0, op['POP_TOP'], 0,
                op['RESUME'], 0, 0, 0,
                op['LOAD_SMALL_INT'], 1, op['YIELD_VALUE'], 5, op['RETURN_VALUE'], 0,
            ])
    elif variant == 'dangling_ext_arg':
        code_bytes = bytes([op['RESUME'], 0, 0, 0, op['EXTENDED_ARG'], 1])
    elif variant == 'unsupported_op':
        uop = rng.choice([n for n in _UNSUPPORTED_OPS if n in op])
        code_bytes = bytes([op['RESUME'], 0, 0, 0, op[uop], 0, op['LOAD_SMALL_INT'], 1, op['RETURN_VALUE'], 0])
    elif variant == 'empty_code':
        code_bytes = b''
    elif variant == 'oversized_code':
        code_bytes = bytes([op['NOP'], 0]) * 17000 + bytes([op['LOAD_SMALL_INT'], 1, op['RETURN_VALUE'], 0])
    else:
        # Keep opcode bytes below MIN_INSTRUMENTED_OPCODE: CPython's own `code.co_code` crashes in
        # `_Py_GetBaseCodeUnit` on raw instrumented opcode bytes when `_co_monitoring == NULL`.
        # Keep random opargs mostly within populated const/name/local table sizes so cases penetrate past `dis`
        # into paal's decoder and HIR lifter.
        max_op = int(getattr(opcode, 'MIN_INSTRUMENTED_OPCODE', 236))
        n_words = rng.randint(4, 32)
        raw_arr = bytearray()
        for _ in range(n_words):
            raw_arr.append(rng.randrange(max_op))
            raw_arr.append(rng.randrange(16))
        code_bytes = bytes(raw_arr)
        if rng.random() < 0.5:
            exc_bytes = bytes(rng.randrange(256) for _ in range(rng.randint(1, 8)))

    spec = {
        'variant': variant,
        'co_code_hex': code_bytes.hex(),
        'co_exceptiontable_hex': exc_bytes.hex(),
        'nlocals': nlocals,
        'stacksize': stacksize,
        'flags': co_flags,
        'consts': consts,
        'names': names,
    }
    return FuzzCase(
        case_id=f'mal_{variant}_{seed}',
        seed=seed,
        kind='malformed',
        profile='bc_malformed',
        origin='gen',
        bytecode_spec=spec,
    )


def build_malformed_code(spec: ta.Mapping[str, ta.Any]) -> types.CodeType:
    code_bytes = bytes.fromhex(str(spec['co_code_hex']))
    exc_bytes = bytes.fromhex(str(spec.get('co_exceptiontable_hex', '')))
    nlocals = int(spec.get('nlocals', 1))
    varnames = tuple(f'v{i}' for i in range(nlocals))
    return types.CodeType(
        0,
        0,
        0,
        nlocals,
        int(spec.get('stacksize', 8)),
        int(spec.get('flags', _CO_OPTIMIZED | _CO_NEWLOCALS)),
        code_bytes,
        tuple(spec.get('consts', (None,))),
        tuple(str(x) for x in spec.get('names', ())),
        varnames,
        '<fuzz-malformed>',
        f'malformed_{spec.get("variant", "raw")}',
        f'malformed_{spec.get("variant", "raw")}',
        1,
        b'',
        exc_bytes,
    )
