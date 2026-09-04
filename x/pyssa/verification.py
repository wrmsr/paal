from .bytecode import BcFunction
from .bytecodecfg import BcCfg
from .errors import VerificationError
from .hir import BranchTerm
from .hir import HirFunction
from .hir import JumpTerm
from .hir import ReturnTerm
from .hir import UnsupportedTerm


##


def verify_bytecode(fn: BcFunction) -> None:
    offset = 0
    seen: set[int] = set()
    for instr in fn.instructions:
        if instr.offset != offset:
            msg = f'instruction offset gap: expected {offset}, got {instr.offset}'
            raise VerificationError(msg)
        if instr.offset in seen:
            msg = f'duplicate instruction offset: {instr.offset}'
            raise VerificationError(msg)
        seen.add(instr.offset)
        offset = instr.next_offset
    if offset != fn.end_offset:
        msg = f'instruction stream ended at {offset}, code ends at {fn.end_offset}'
        raise VerificationError(msg)


def verify_cfg(cfg: BcCfg) -> None:
    offsets = frozenset(block.start_offset for block in cfg.blocks)
    if cfg.start_block not in offsets:
        msg = f'CFG start block {cfg.start_block} is missing'
        raise VerificationError(msg)
    for block in cfg.blocks:
        for succ in block.successors:
            if succ not in offsets:
                msg = f'block {block.name} has invalid successor {succ}'
                raise VerificationError(msg)
            if block.start_offset not in cfg.predecessors[succ]:
                msg = f'block {block.name} is missing from predecessor list for {succ}'
                raise VerificationError(msg)


def _term_successor_args(term: object) -> tuple[tuple[int, tuple], ...]:
    if isinstance(term, JumpTerm):
        return ((term.target, term.args),)
    if isinstance(term, BranchTerm):
        return ((term.true_target, term.true_args), (term.false_target, term.false_args))
    if isinstance(term, ReturnTerm):
        return ()
    if isinstance(term, UnsupportedTerm):
        return ()
    msg = f'unknown HIR terminator: {term!r}'
    raise VerificationError(msg)


def verify_hir(hir: HirFunction) -> None:
    block_by_offset = hir.block_by_offset
    defined = {value.id for value in hir.args}

    for block in hir.blocks:
        for param in block.params:
            if param.id in defined:
                msg = f'value %{param.id} is defined more than once'
                raise VerificationError(msg)
            defined.add(param.id)

        for op in block.ops:
            for arg in op.args:
                if arg.id not in defined:
                    msg = f'op {op.name} in {block.name} uses undefined value %{arg.id}'
                    raise VerificationError(msg)
            if op.result is not None:
                if op.result.id in defined:
                    msg = f'value %{op.result.id} is defined more than once'
                    raise VerificationError(msg)
                defined.add(op.result.id)

        for target, args in _term_successor_args(block.term):
            if target not in block_by_offset:
                msg = f'block {block.name} term targets missing block {target}'
                raise VerificationError(msg)
            params = block_by_offset[target].params
            if len(args) != len(params):
                msg = f'edge {block.name}->{target} has {len(args)} args for {len(params)} params'
                raise VerificationError(msg)
            for arg in args:
                if arg.id not in defined:
                    msg = f'edge {block.name}->{target} uses undefined value %{arg.id}'
                    raise VerificationError(msg)


def verify_all(bytecode: BcFunction, cfg: BcCfg, hir: HirFunction | None = None) -> None:
    verify_bytecode(bytecode)
    verify_cfg(cfg)
    if hir is not None:
        verify_hir(hir)
