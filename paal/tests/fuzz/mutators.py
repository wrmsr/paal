"""
Source AST mutators and validity-preserving CPython 3.15.3t bytecode mutators.

Two complementary mutation axes:
1. `mutate_source_bytecode` / `apply_bytecode_mutations`: lifts any compiled Python function's `CodeType` into
   symbolic instructions, applies CFG/stack/local/EXTENDED_ARG/exception-table mutations (including injecting
   statically irreducible loop edges into real high-level Python code), and re-verifies stack soundness.
2. `mutate_source_case` & `mutate_bytecode_case`: coverage-guided evolutionary mutators over corpus seeds.
"""
import ast
import bisect
import dis
import opcode
import random
import types
import typing as ta

from .asttransforms import AST_TRANSFORM_NAMES
from .asttransforms import apply_ast_transform
from .bytecodeasm import AsmExcEntry
from .bytecodeasm import AsmFuncSpec
from .bytecodeasm import AsmInstr
from .bytecodeasm import AsmItem
from .bytecodeasm import AsmLabel
from .bytecodeasm import BytecodeAssemblyError
from .bytecodeasm import assemble_function
from .bytecodeasm import decode_exception_table
from .emi import EMI_STRATEGY_NAMES
from .emi import emi_mutate_source
from .models import BytecodeMutationSpec
from .models import FuzzCase


##


BYTECODE_MUTATION_KINDS: tuple[str, ...] = (
    'nop_pad',
    'extended_arg',
    'copy_swap',
    'pad_locals',
    'dead_block',
    'borrow_rewrite',
    'exc_wrap',
    'irreducible_edge',
)

LEGACY_AST_MUTATION_KINDS: tuple[str, ...] = (
    'wrap_try_finally',
    'wrap_try_except',
    'wrap_diamond',
    'wrap_return_list',
    'wrap_return_dict',
    'inject_cold_branch',
    'perturb_int_const',
    'inject_alias',
)

ALL_MUTATION_ARMS: tuple[str, ...] = (
    *(f'asttx:{name}' for name in AST_TRANSFORM_NAMES),
    *(f'emi:{name}' for name in EMI_STRATEGY_NAMES),
    *(f'ast:{name}' for name in LEGACY_AST_MUTATION_KINDS),
    *(f'bc:{name}' for name in BYTECODE_MUTATION_KINDS),
)

SOURCE_MUTATION_ARMS: frozenset[str] = frozenset(ALL_MUTATION_ARMS)
BYTECODE_ONLY_ARMS: frozenset[str] = frozenset(f'bc:{name}' for name in BYTECODE_MUTATION_KINDS)

_HAS_JREL: frozenset[int] = frozenset(opcode.hasjrel)
_PROTECTED_FUNC_NAMES: frozenset[str] = frozenset({
    'run_typical',
    'run_adversarial',
    'mutate_state',
    'refcount_probe',
})
_EDGE_INTS: tuple[int, ...] = (
    0, 1, -1, -5, 255, 256, 1024, 1025, 2147483647, 576460752303423487, 576460752303423488,
)
_NON_NULL_TOP_OPS: frozenset[str] = frozenset({
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_CHECK',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_CONST',
    'LOAD_SMALL_INT',
    'LOAD_COMMON_CONSTANT',
    'BINARY_OP',
    'COMPARE_OP',
    'UNARY_NEGATIVE',
    'UNARY_INVERT',
    'UNARY_NOT',
    'TO_BOOL',
    'BUILD_TUPLE',
    'BUILD_LIST',
    'BUILD_MAP',
    'BUILD_SET',
})


##
# Disassemble live CodeType -> symbolic AsmFuncSpec


def disassemble_code(code: types.CodeType) -> AsmFuncSpec:
    """Lift a compiled CPython 3.15.3t `CodeType` into a symbolic, mutable `AsmFuncSpec`."""

    # Skip EXTENDED_ARG (dis already folds its value into the following instruction's arg); snap any offset
    # targeting an EXTENDED_ARG prefix byte onto its following real instruction.
    raw_insns = [ins for ins in dis.get_instructions(code) if ins.opname != 'EXTENDED_ARG']
    if not raw_insns:
        raise BytecodeAssemblyError('cannot disassemble empty code object')

    offsets = [ins.offset for ins in raw_insns]
    end_off = len(code.co_code)

    def snap_label(off: int, *, allow_end: bool = False) -> str:
        if allow_end and off >= end_off:
            return 'L_END'
        idx = bisect.bisect_left(offsets, off)
        if idx >= len(offsets):
            if allow_end:
                return 'L_END'
            raise BytecodeAssemblyError(f'offset {off} past end of code')
        return f'L_{offsets[idx]}'

    # Collect every offset that needs a label (jump targets + exception table bounds/targets).
    needed_labels: set[int] = set()
    need_end_label = False
    for ins in raw_insns:
        if ins.opcode in _HAS_JREL and isinstance(ins.argval, int):
            idx = bisect.bisect_left(offsets, ins.argval)
            if idx < len(offsets):
                needed_labels.add(offsets[idx])

    raw_exc = decode_exception_table(code.co_exceptiontable) if code.co_exceptiontable else ()
    exc_entries: list[AsmExcEntry] = []
    for e_start, e_end, e_target, e_depth, e_lasti in raw_exc:
        s_lbl = snap_label(e_start)
        e_lbl = snap_label(e_end, allow_end=True)
        t_lbl = snap_label(e_target)
        if s_lbl != 'L_END':
            needed_labels.add(int(s_lbl[2:]))
        if e_lbl == 'L_END':
            need_end_label = True
        else:
            needed_labels.add(int(e_lbl[2:]))
        if t_lbl != 'L_END':
            needed_labels.add(int(t_lbl[2:]))
        exc_entries.append(AsmExcEntry(s_lbl, e_lbl, t_lbl, e_depth, e_lasti))

    items: list[AsmItem] = []
    for ins in raw_insns:
        if ins.offset in needed_labels:
            items.append(AsmLabel(f'L_{ins.offset}'))
        if ins.opcode in _HAS_JREL and isinstance(ins.argval, int):
            items.append(AsmInstr(op=ins.opname, target=snap_label(ins.argval)))
        else:
            items.append(AsmInstr(op=ins.opname, arg=int(ins.arg or 0)))

    if need_end_label:
        items.append(AsmLabel('L_END'))

    argnames = code.co_varnames[:code.co_argcount + code.co_kwonlyargcount]
    return AsmFuncSpec(
        name=code.co_name,
        argnames=argnames,
        varnames=code.co_varnames,
        consts=code.co_consts,
        names=code.co_names,
        items=tuple(items),
        exc_table=tuple(exc_entries),
        flags=code.co_flags,
        posonlyargcount=code.co_posonlyargcount,
        kwonlyargcount=code.co_kwonlyargcount,
        freevars=code.co_freevars,
        cellvars=code.co_cellvars,
    )


def _compute_instr_depths(spec: AsmFuncSpec) -> dict[int, int]:
    """Return mapping `item_index -> operand stack depth before instruction` for reachable instructions."""

    instrs: list[AsmInstr] = []
    item_to_instr: dict[int, int] = {}
    instr_to_item: dict[int, int] = {}
    label_to_idx: dict[str, int] = {}
    for item_idx, it in enumerate(spec.items):
        if isinstance(it, AsmLabel):
            label_to_idx[it.name] = len(instrs)
        else:
            iidx = len(instrs)
            item_to_instr[item_idx] = iidx
            instr_to_item[iidx] = item_idx
            instrs.append(it)

    if not instrs:
        return {}

    # Re-run a lightweight depth propagation matching bytecodeasm.
    from .bytecodeasm import _COND_JUMPS
    from .bytecodeasm import _UNCOND_JUMPS
    from .bytecodeasm import _stack_delta

    depths: dict[int, int] = {0: 0}
    work = [0]
    for e in spec.exc_table:
        if e.target in label_to_idx:
            t = label_to_idx[e.target]
            depths[t] = e.depth + (1 if e.lasti else 0) + 1
            work.append(t)

    seen: set[int] = set()
    n = len(instrs)
    while work:
        idx = work.pop()
        if idx in seen or idx >= n:
            continue
        seen.add(idx)
        ins = instrs[idx]
        d = depths[idx]
        df = d + _stack_delta(ins.op, ins.arg, jump=False)
        if ins.op in _UNCOND_JUMPS:
            if ins.target in label_to_idx:
                t = label_to_idx[ins.target]
                if t not in depths:
                    depths[t] = df
                    work.append(t)
        elif ins.op in _COND_JUMPS or ins.op == 'SEND':
            if ins.target in label_to_idx:
                t = label_to_idx[ins.target]
                dj = d + _stack_delta(ins.op, ins.arg, jump=True)
                if t not in depths:
                    depths[t] = dj
                    work.append(t)
            if idx + 1 < n and (idx + 1) not in depths:
                depths[idx + 1] = df
                work.append(idx + 1)
        elif ins.op == 'FOR_ITER':
            if ins.target in label_to_idx:
                t = label_to_idx[ins.target]
                if t not in depths:
                    depths[t] = d + 1
                    work.append(t)
            if idx + 1 < n and (idx + 1) not in depths:
                depths[idx + 1] = df
                work.append(idx + 1)
        elif ins.op in ('RETURN_VALUE', 'RAISE_VARARGS', 'RERAISE'):
            continue
        elif idx + 1 < n and (idx + 1) not in depths:
            depths[idx + 1] = df
            work.append(idx + 1)

    return {instr_to_item[i]: d for i, d in depths.items() if i in instr_to_item}


def _mutate_asm_spec(spec: AsmFuncSpec, kind: str, rng: random.Random) -> AsmFuncSpec:
    items = list(spec.items)
    varnames = list(spec.varnames)
    exc_table = list(spec.exc_table)

    # Never alter generator prologue before first RESUME.
    start_safe = 0
    for idx, it in enumerate(items):
        if isinstance(it, AsmInstr) and it.op == 'RESUME':
            start_safe = idx + 1
            break

    if kind == 'nop_pad':
        new_items: list[AsmItem] = []
        for idx, it in enumerate(items):
            new_items.append(it)
            if idx >= start_safe and isinstance(it, AsmLabel) and rng.random() < 0.65:
                new_items.append(AsmInstr('NOP'))
            elif (
                idx >= start_safe and
                isinstance(it, AsmInstr) and
                it.op not in ('END_FOR', 'FOR_ITER', 'RESUME') and
                rng.random() < 0.15
            ):
                new_items.append(AsmInstr('NOP'))
        items = new_items

    elif kind == 'extended_arg':
        for idx in range(start_safe, len(items)):
            it = items[idx]
            if (
                isinstance(it, AsmInstr) and
                it.op not in ('NOP', 'NOT_TAKEN', 'END_FOR', 'POP_ITER', 'RETURN_VALUE', 'RESUME') and
                rng.random() < 0.30
            ):
                items[idx] = AsmInstr(
                    op=it.op,
                    arg=it.arg,
                    target=it.target,
                    ext_prefix=min(2, it.ext_prefix + rng.choice((1, 2))),
                )

    elif kind == 'copy_swap':
        depths = _compute_instr_depths(spec)
        insertions: list[tuple[int, list[AsmItem]]] = []
        for idx in range(start_safe, len(items)):
            it = items[idx]
            if not isinstance(it, AsmInstr) or it.op in ('END_FOR', 'POP_ITER', 'RESUME'):
                continue
            d = depths.get(idx)
            if d is None or rng.random() >= 0.18:
                continue
            gadget: list[AsmItem] = []
            prev_it = items[idx - 1] if idx > 0 else None
            top_non_null = isinstance(prev_it, AsmInstr) and prev_it.op in _NON_NULL_TOP_OPS
            if d >= 2 and rng.random() < 0.5:
                gadget = [AsmInstr('SWAP', 2), AsmInstr('SWAP', 2)]
            elif d >= 1 and top_non_null:
                # CPython 3.15 `TARGET(COPY)` asserts `!PyStackRef_IsNull(bottom)`, so never COPY `PUSH_NULL` or
                # `GET_ITER`/`FOR_ITER`'s `index_or_null` slot.
                gadget = [AsmInstr('COPY', 1), AsmInstr('POP_TOP')]
            else:
                gadget = [
                    AsmInstr('LOAD_COMMON_CONSTANT', 7),
                    AsmInstr('COPY', 1),
                    AsmInstr('POP_TOP'),
                    AsmInstr('POP_TOP'),
                ]
            insertions.append((idx, gadget))
        for idx, gadget in reversed(insertions[:6]):
            items[idx:idx] = gadget

    elif kind == 'pad_locals':
        target_n = rng.choice((36, 68, 72))
        if len(varnames) < target_n:
            existing = set(varnames)
            k = 0
            while len(varnames) < target_n:
                cand = f'_fuzz_pad_{k}'
                k += 1
                if cand not in existing:
                    existing.add(cand)
                    varnames.append(cand)

    elif kind == 'dead_block':
        depths = _compute_instr_depths(spec)
        # Find a depth-0 live instruction after start_safe to target from an unreachable block.
        zero_sites = [
            idx for idx in range(start_safe, len(items))
            if isinstance(cur := items[idx], AsmInstr) and depths.get(idx) == 0 and cur.op != 'END_FOR'
        ]
        ret_sites = [
            idx for idx in range(start_safe, len(items))
            if isinstance(cur := items[idx], AsmInstr) and cur.op == 'RETURN_VALUE'
        ]
        if zero_sites and ret_sites:
            tgt_idx = rng.choice(zero_sites)
            ret_idx = rng.choice(ret_sites)
            lbl_tgt = f'L_MUT_DEAD_TGT_{rng.randrange(100000)}'
            lbl_dead = f'L_MUT_DEAD_{rng.randrange(100000)}'
            jump_op = 'JUMP_BACKWARD' if tgt_idx <= ret_idx else 'JUMP_FORWARD'
            dead_seq: list[AsmItem] = [
                AsmLabel(lbl_dead),
                AsmInstr('NOP'),
                AsmInstr('LOAD_COMMON_CONSTANT', 7),
                AsmInstr('POP_TOP'),
                AsmInstr(jump_op, target=lbl_tgt),
            ]
            # Insert higher index first so earlier index doesn't shift.
            if tgt_idx > ret_idx:
                items.insert(tgt_idx, AsmLabel(lbl_tgt))
                items[ret_idx + 1:ret_idx + 1] = dead_seq
            else:
                items[ret_idx + 1:ret_idx + 1] = dead_seq
                items.insert(tgt_idx, AsmLabel(lbl_tgt))

    elif kind == 'borrow_rewrite':
        n_params = len(spec.argnames)
        for idx in range(start_safe, len(items)):
            it = items[idx]
            if not isinstance(it, AsmInstr) or it.arg >= n_params:
                continue
            if it.op == 'LOAD_FAST' and rng.random() < 0.5:
                items[idx] = AsmInstr(
                    op=rng.choice(('LOAD_FAST_BORROW', 'LOAD_FAST_CHECK')),
                    arg=it.arg,
                    ext_prefix=it.ext_prefix,
                )
            elif it.op == 'LOAD_FAST_BORROW' and rng.random() < 0.5:
                items[idx] = AsmInstr(op='LOAD_FAST', arg=it.arg, ext_prefix=it.ext_prefix)

    elif kind == 'exc_wrap':
        # Only wrap when function has no existing exception table (guarantees non-overlapping ranges).
        if not exc_table:
            depths = _compute_instr_depths(spec)
            zero_sites = [
                idx for idx in range(start_safe, len(items))
                if isinstance(cur := items[idx], AsmInstr) and depths.get(idx) == 0 and
                cur.op not in ('END_FOR', 'POP_ITER', 'RETURN_VALUE')
            ]
            if len(zero_sites) >= 2:
                s_idx = zero_sites[0]
                e_idx = zero_sites[-1]
                tag = rng.randrange(100000)
                s_lbl = f'L_EXW_S_{tag}'
                e_lbl = f'L_EXW_E_{tag}'
                h_lbl = f'L_EXW_H_{tag}'
                # Insert end label then start label, append RERAISE 0 handler at very end.
                items.insert(e_idx + 1, AsmLabel(e_lbl))
                items.insert(s_idx, AsmLabel(s_lbl))
                items.extend([AsmLabel(h_lbl), AsmInstr('RERAISE', 0)])
                exc_table.append(AsmExcEntry(s_lbl, e_lbl, h_lbl, depth=0, lasti=False))

    elif kind == 'irreducible_edge':
        # Inject a dynamically untaken branch before a loop header that jumps into an interior depth-0 loop site,
        # creating a genuine statically irreducible 2-entry loop with 100% preserved runtime semantics!
        depths = _compute_instr_depths(spec)
        label_pos = {it.name: idx for idx, it in enumerate(items) if isinstance(it, AsmLabel)}
        loop_candidates: list[tuple[int, int, int]] = []  # (hdr_idx, back_idx, mid_idx)
        for b_idx in range(start_safe, len(items)):
            it = items[b_idx]
            if not isinstance(it, AsmInstr) or it.op not in ('JUMP_BACKWARD', 'JUMP_BACKWARD_NO_INTERRUPT'):
                continue
            if it.target is None or it.target not in label_pos:
                continue
            h_idx = label_pos[it.target]
            if h_idx < start_safe or b_idx - h_idx < 4:
                continue
            # Check header is at depth 0 and find an interior depth-0 instruction (not END_FOR/FOR_ITER).
            hdr_instr_idx = next(
                (k for k in range(h_idx, b_idx) if isinstance(items[k], AsmInstr)),
                None,
            )
            if hdr_instr_idx is None or depths.get(hdr_instr_idx) != 0:
                continue
            mids = [
                k for k in range(hdr_instr_idx + 2, b_idx)
                if isinstance(cur := items[k], AsmInstr) and
                depths.get(k) == 0 and
                cur.op not in ('END_FOR', 'POP_ITER', 'FOR_ITER')
            ]
            if mids:
                loop_candidates.append((h_idx, b_idx, rng.choice(mids)))

        if loop_candidates:
            h_idx, _b_idx, mid_idx = rng.choice(loop_candidates)
            # Only inject if the insertion point right before `h_idx` is also at depth 0 (safe fallthrough).
            prev_instr = next((k for k in range(h_idx - 1, start_safe - 1, -1) if isinstance(items[k], AsmInstr)), None)
            if prev_instr is None or depths.get(prev_instr) == 0:
                lbl_mid = f'L_IRRED_MID_{rng.randrange(100000)}'
                branch_seq: list[AsmItem] = [
                    AsmInstr('LOAD_COMMON_CONSTANT', 10),  # False (never taken at runtime)
                    AsmInstr('POP_JUMP_IF_TRUE', target=lbl_mid, ext_prefix=1),
                ]
                # Insert mid label first (higher index), then untaken branch before loop header!
                items.insert(mid_idx, AsmLabel(lbl_mid))
                items[h_idx:h_idx] = branch_seq

    return AsmFuncSpec(
        name=spec.name,
        argnames=spec.argnames,
        varnames=tuple(varnames),
        consts=spec.consts,
        names=spec.names,
        items=tuple(items),
        exc_table=tuple(exc_table),
        flags=spec.flags,
        posonlyargcount=spec.posonlyargcount,
        kwonlyargcount=spec.kwonlyargcount,
        freevars=spec.freevars,
        cellvars=spec.cellvars,
    )


def apply_bytecode_mutations(
        mod: types.ModuleType,
        mutations: ta.Sequence[BytecodeMutationSpec],
) -> int:
    """Apply deterministic validity-preserving bytecode mutations to functions in `mod`. Returns count applied."""

    applied = 0
    for mut in mutations:
        obj = getattr(mod, mut.target_name, None)
        if not isinstance(obj, types.FunctionType):
            continue
        try:
            spec = disassemble_code(obj.__code__)
            mutated = _mutate_asm_spec(spec, mut.kind, random.Random(mut.seed))
            new_code = assemble_function(mutated, verify=True, filename=obj.__code__.co_filename)
            obj.__code__ = new_code
            applied += 1
        except (BytecodeAssemblyError, ValueError, TypeError):
            continue
    return applied


def mutate_source_bytecode(
        case: FuzzCase,
        seed: int,
        *,
        kind: str | None = None,
) -> FuzzCase | None:
    """Wrap a `'source'` case into a `'mutated_bytecode'` case with 1..3 deterministic bytecode mutations."""

    if case.kind not in ('source', 'mutated_bytecode') or not case.source:
        return None
    try:
        tree = ast.parse(case.source)
    except SyntaxError:
        return None
    func_names = [
        node.name for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name not in _PROTECTED_FUNC_NAMES
    ]
    if not func_names:
        return None

    rng = random.Random(seed)
    n_muts = 1 if kind is not None else rng.randint(1, min(3, len(func_names) + 1))
    muts = list(case.bytecode_mutations)
    chosen_kind = kind if kind is not None else rng.choice(BYTECODE_MUTATION_KINDS)
    for k in range(n_muts):
        mk = chosen_kind if (k == 0 and kind is not None) else rng.choice(BYTECODE_MUTATION_KINDS)
        muts.append(BytecodeMutationSpec(
            target_name=rng.choice(func_names),
            kind=mk,
            seed=seed + k * 31 + 7,
        ))
    arm_name = f'bc:{muts[-1].kind}'
    return FuzzCase(
        case_id=f'mbc_{case.profile}_{seed}',
        seed=seed,
        kind='mutated_bytecode',
        profile=case.profile,
        origin=f'mut:bc({muts[-1].kind})',
        source=case.source,
        bytecode_mutations=tuple(muts[:6]),
        parent_id=case.case_id,
        mutation_arm=arm_name,
    )


##
# Source AST Mutator (coverage-guided evolution)


def _mutate_source_ast(
        source: str,
        rng: random.Random,
        *,
        mut_kind: str | None = None,
) -> tuple[str, str] | None:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None

    candidates = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name not in _PROTECTED_FUNC_NAMES and len(node.body) >= 1
    ]
    if not candidates:
        return None

    fn = rng.choice(candidates)
    if mut_kind is None:
        mut_kind = rng.choice(LEGACY_AST_MUTATION_KINDS)

    if mut_kind == 'wrap_try_finally':
        idx = rng.randrange(len(fn.body))
        stmt = fn.body[idx]
        if isinstance(stmt, ast.Return):
            return None
        fn.body[idx] = ast.Try(
            body=[stmt],
            handlers=[],
            orelse=[],
            finalbody=[ast.Assign(
                targets=[ast.Name(id='_fm_fin', ctx=ast.Store())],
                value=ast.Constant(value=0),
            )],
        )
    elif mut_kind == 'wrap_try_except':
        idx = rng.randrange(len(fn.body))
        stmt = fn.body[idx]
        fn.body[idx] = ast.Try(
            body=[stmt],
            handlers=[ast.ExceptHandler(
                type=ast.Name(id='ArithmeticError', ctx=ast.Load()),
                name=None,
                body=[ast.Pass()],
            )],
            orelse=[],
            finalbody=[],
        )
    elif mut_kind == 'wrap_diamond':
        idx = rng.randrange(len(fn.body))
        stmt = fn.body[idx]
        fn.body[idx] = ast.If(
            test=ast.Compare(
                left=ast.NamedExpr(
                    target=ast.Name(id='_fm_d', ctx=ast.Store()),
                    value=ast.Constant(value=1),
                ),
                ops=[ast.Gt()],
                comparators=[ast.Constant(value=0)],
            ),
            body=[stmt],
            orelse=[ast.Pass()],
        )
    elif mut_kind in ('wrap_return_list', 'wrap_return_dict'):
        rets = [n for n in ast.walk(fn) if isinstance(n, ast.Return) and n.value is not None]
        if not rets:
            return None
        ret = rng.choice(rets)
        val = ret.value
        if val is None:
            return None
        if mut_kind == 'wrap_return_list':
            ret.value = ast.Subscript(
                value=ast.List(elts=[val, ast.Constant(value=0)], ctx=ast.Load()),
                slice=ast.Constant(value=0),
                ctx=ast.Load(),
            )
        else:
            ret.value = ast.Subscript(
                value=ast.Dict(keys=[ast.Constant(value='_r')], values=[val]),
                slice=ast.Constant(value='_r'),
                ctx=ast.Load(),
            )
    elif mut_kind == 'inject_cold_branch':
        cold = ast.If(
            test=ast.Compare(
                left=ast.Constant(value=0),
                ops=[ast.Eq()],
                comparators=[ast.Constant(value=1)],
            ),
            body=[
                ast.Assign(
                    targets=[ast.Name(id='_fm_cold', ctx=ast.Store())],
                    value=ast.List(elts=[ast.Constant(value=1), ast.Constant(value=2)], ctx=ast.Load()),
                ),
            ],
            orelse=[],
        )
        fn.body.insert(rng.randrange(len(fn.body) + 1), cold)
    elif mut_kind == 'perturb_int_const':
        # Only perturb constants inside assignments/binops (never range(...) bounds to avoid huge loops).
        consts: list[ast.Constant] = []
        for node in ast.walk(fn):
            if isinstance(node, ast.BinOp):
                for side in (node.left, node.right):
                    if isinstance(side, ast.Constant) and type(side.value) is int and abs(side.value) <= 10000:
                        consts.append(side)
        if not consts:
            return None
        target_c = rng.choice(consts)
        target_c.value = rng.choice(_EDGE_INTS)
    else:
        # inject_alias: copy first parameter into a tuple & unpack back (stresses PEA + refcounts).
        if not fn.args.args:
            return None
        p0 = fn.args.args[0].arg
        alias_stmt = ast.Assign(
            targets=[ast.Tuple(
                elts=[
                    ast.Name(id='_fm_a0', ctx=ast.Store()),
                    ast.Name(id='_fm_a1', ctx=ast.Store()),
                ],
                ctx=ast.Store(),
            )],
            value=ast.Tuple(
                elts=[ast.Name(id=p0, ctx=ast.Load()), ast.Constant(value=0)],
                ctx=ast.Load(),
            ),
        )
        fn.body.insert(0, alias_stmt)

    ast.fix_missing_locations(tree)
    new_src = ast.unparse(tree) + '\n'
    try:
        compile(new_src, '<fuzz-mut>', 'exec')
    except SyntaxError:
        return None
    return new_src, mut_kind


def mutate_bytecode_case(
        case: FuzzCase,
        seed: int,
        *,
        kind: str | None = None,
) -> FuzzCase | None:
    """Apply a validity-preserving mutation to an existing `'bytecode'` `FuzzCase`."""

    if case.kind != 'bytecode' or case.bytecode_spec is None:
        return None
    rng = random.Random(seed)
    funcs = list(case.bytecode_spec.get('funcs', ()))
    if not funcs:
        return None
    idx = rng.randrange(len(funcs))
    try:
        spec = AsmFuncSpec.from_dict(funcs[idx])
        chosen = kind if kind is not None else rng.choice(BYTECODE_MUTATION_KINDS)
        mutated = _mutate_asm_spec(spec, chosen, rng)
        assemble_function(mutated, verify=True)
    except (BytecodeAssemblyError, ValueError):
        return None

    funcs[idx] = mutated.to_dict()
    new_spec = dict(case.bytecode_spec)
    new_spec['funcs'] = funcs
    return FuzzCase(
        case_id=f'mutbc_{case.profile}_{seed}',
        seed=seed,
        kind='bytecode',
        profile=case.profile,
        origin=f'mut:asm({chosen})',
        bytecode_spec=new_spec,
        parent_id=case.case_id,
        mutation_arm=f'bc:{chosen}',
    )


def mutate_case(
        case: FuzzCase,
        seed: int,
        *,
        strategy: str | None = None,
        ast_transform_rate: float = 0.50,
) -> FuzzCase | None:
    """Top-level evolutionary mutator dispatched by `FuzzCoordinator` on corpus seeds."""

    rng = random.Random(seed)
    if case.kind == 'bytecode':
        bc_kind = strategy[3:] if (strategy is not None and strategy.startswith('bc:')) else None
        return mutate_bytecode_case(case, seed, kind=bc_kind)

    if case.kind in ('source', 'mutated_bytecode'):
        # Explicit strategy selected by the adaptive learning engine.
        if strategy is not None:
            if strategy.startswith('asttx:'):
                tx_name = strategy[6:]
                res_tx = apply_ast_transform(case.source, tx_name, rng)
                if res_tx is not None:
                    new_src, applied_name = res_tx
                    return FuzzCase(
                        case_id=f'muttx_{case.profile}_{seed}',
                        seed=seed,
                        kind=case.kind,
                        profile=case.profile,
                        origin=f'mut:asttx({applied_name})',
                        source=new_src,
                        bytecode_mutations=case.bytecode_mutations,
                        parent_id=case.case_id,
                        mutation_arm=strategy,
                    )
                return None
            if strategy.startswith('emi:'):
                emi_name = strategy[4:]
                res_emi = emi_mutate_source(case.source, seed, strategy=emi_name, max_mutations=1)
                if res_emi is not None:
                    return FuzzCase(
                        case_id=f'mutemi_{case.profile}_{seed}',
                        seed=seed,
                        kind=case.kind,
                        profile=case.profile,
                        origin=f'mut:emi({emi_name})',
                        source=res_emi.source,
                        bytecode_mutations=case.bytecode_mutations,
                        parent_id=case.case_id,
                        mutation_arm=strategy,
                    )
                return None
            if strategy.startswith('ast:'):
                res_ast = _mutate_source_ast(case.source, rng, mut_kind=strategy[4:])
                if res_ast is not None:
                    new_src, mkind = res_ast
                    return FuzzCase(
                        case_id=f'mutsrc_{case.profile}_{seed}',
                        seed=seed,
                        kind=case.kind,
                        profile=case.profile,
                        origin=f'mut:ast({mkind})',
                        source=new_src,
                        bytecode_mutations=case.bytecode_mutations,
                        parent_id=case.case_id,
                        mutation_arm=strategy,
                    )
                return None
            if strategy.startswith('bc:'):
                return mutate_source_bytecode(case, seed, kind=strategy[3:])

        # Fallback random dispatch when no explicit strategy is supplied.
        roll = rng.random()
        if roll < ast_transform_rate:
            tx_name = rng.choice(AST_TRANSFORM_NAMES)
            res_tx = apply_ast_transform(case.source, tx_name, rng)
            if res_tx is not None:
                new_src, applied_name = res_tx
                return FuzzCase(
                    case_id=f'muttx_{case.profile}_{seed}',
                    seed=seed,
                    kind=case.kind,
                    profile=case.profile,
                    origin=f'mut:asttx({applied_name})',
                    source=new_src,
                    bytecode_mutations=case.bytecode_mutations,
                    parent_id=case.case_id,
                    mutation_arm=f'asttx:{applied_name}',
                )
        if roll < ast_transform_rate + 0.25:
            return mutate_source_bytecode(case, seed)
        res = _mutate_source_ast(case.source, rng)
        if res is None:
            return mutate_source_bytecode(case, seed)
        new_src, mkind = res
        return FuzzCase(
            case_id=f'mutsrc_{case.profile}_{seed}',
            seed=seed,
            kind=case.kind,
            profile=case.profile,
            origin=f'mut:ast({mkind})',
            source=new_src,
            bytecode_mutations=case.bytecode_mutations,
            parent_id=case.case_id,
            mutation_arm=f'ast:{mkind}',
        )
    return None
