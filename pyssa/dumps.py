from .bytecode import BcFunction
from .bytecodecfg import BcCfg
from .hir import BranchTerm
from .hir import HirBlock
from .hir import HirFunction
from .hir import HirOp
from .hir import JumpTerm
from .hir import ReturnTerm
from .hir import UnsupportedTerm
from .hir import Value


##


def _value(value: Value) -> str:
    return f'%{value.id}:{value.typ.value}'


def dump_bytecode(fn: BcFunction) -> str:
    lines: list[str] = []
    for instr in fn.instructions:
        arg = '' if instr.arg is None else f' {instr.arg}'
        argrepr = f' ({instr.argrepr})' if instr.argrepr else ''
        caches = f' caches={instr.cache_entries}' if instr.cache_entries else ''
        lines.append(f'{instr.offset:04d}: {instr.opname}{arg}{argrepr} size={instr.size}{caches}')
    return '\n'.join(lines) + ('\n' if lines else '')


def dump_cfg(cfg: BcCfg) -> str:
    lines: list[str] = []
    for block in cfg.blocks:
        normal = ','.join(str(s) for s in block.normal_successors) or '-'
        exceptional = ','.join(str(s) for s in block.exception_successors) or '-'
        instrs = ','.join(str(instr.offset) for instr in block.instructions)
        lines.append(
            f'{block.name}@{block.start_offset} end={block.end_offset} '
            f'instrs=[{instrs}] normal=[{normal}] exc=[{exceptional}]',
        )
    return '\n'.join(lines) + ('\n' if lines else '')


def _attrs(op: HirOp) -> str:
    if not op.attrs:
        return ''
    return ' ' + ' '.join(f'{k}={v!r}' for k, v in op.attrs)


def _dump_term(term: object) -> str:
    if isinstance(term, JumpTerm):
        args = ', '.join(_value(arg) for arg in term.args)
        return f'jump b{term.target}({args})'
    if isinstance(term, BranchTerm):
        true_args = ', '.join(_value(arg) for arg in term.true_args)
        false_args = ', '.join(_value(arg) for arg in term.false_args)
        return f'branch {_value(term.cond)} b{term.true_target}({true_args}) b{term.false_target}({false_args})'
    if isinstance(term, ReturnTerm):
        return f'return {_value(term.value)}'
    if isinstance(term, UnsupportedTerm):
        return f'unsupported {term.reason}'
    return f'unknown {term!r}'


def _dump_block(block: HirBlock) -> list[str]:
    params = ', '.join(_value(param) for param in block.params)
    lines = [f'{block.name}@{block.source_offset}({params})']
    for op in block.ops:
        lhs = f'{_value(op.result)} = ' if op.result is not None else ''
        args = ', '.join(_value(arg) for arg in op.args)
        suffix = ' may_raise' if op.may_raise else ''
        lines.append(f'  {lhs}{op.name}({args}){_attrs(op)}{suffix}')
    lines.append(f'  {_dump_term(block.term)}')
    return lines


def dump_hir(hir: HirFunction) -> str:
    args = ', '.join(_value(arg) for arg in hir.args)
    lines = [f'function {hir.qualname}({args})']
    for block in hir.blocks:
        lines.extend(_dump_block(block))
    return '\n'.join(lines) + '\n'
