import dataclasses as dc
import enum
import opcode as opcode_
import typing as ta

from .errors import BytecodeDecodeError
from .errors import UnsupportedOpcodeError


##


class RaiseKind(enum.Enum):
    CANNOT = 'cannot'
    MAY = 'may'
    ALWAYS = 'always'


class OpcodeKind(enum.Enum):
    NOOP = 'noop'
    CONSTANT = 'constant'
    LOCAL = 'local'
    STACK = 'stack'
    OPERATION = 'operation'
    CONTROL = 'control'
    CALL = 'call'
    UNSUPPORTED = 'unsupported'


@dc.dataclass(frozen=True)
class OpcodeSpec:
    name: str
    opcode: int
    kind: OpcodeKind
    cache_entries: int = 0
    terminator: bool = False
    fallthrough: bool = True
    may_raise: RaiseKind = RaiseKind.CANNOT


##


NO_ARG = object()

UNCONDITIONAL_JUMPS: frozenset[str] = frozenset({
    'JUMP_FORWARD',
    'JUMP_BACKWARD',
    'JUMP_BACKWARD_NO_INTERRUPT',
})

CONDITIONAL_JUMPS: frozenset[str] = frozenset({
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
})

RETURN_OPS: frozenset[str] = frozenset({
    'RETURN_VALUE',
})

TERMINATOR_OPS: frozenset[str] = UNCONDITIONAL_JUMPS | CONDITIONAL_JUMPS | RETURN_OPS

FORWARD_JUMPS: frozenset[str] = frozenset({
    'JUMP_FORWARD',
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
})

BACKWARD_JUMPS: frozenset[str] = frozenset({
    'JUMP_BACKWARD',
    'JUMP_BACKWARD_NO_INTERRUPT',
})

LOCAL_LOAD_OPS: frozenset[str] = frozenset({
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_CHECK',
})

LOCAL_STORE_OPS: frozenset[str] = frozenset({
    'STORE_FAST',
})

LOCAL_PAIR_OPS: frozenset[str] = frozenset({
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'STORE_FAST_LOAD_FAST',
    'STORE_FAST_STORE_FAST',
})

REPRESENTED_APP_OPS: frozenset[str] = frozenset({
    'LOAD_GLOBAL',
    'LOAD_ATTR',
    'CALL',
    'CALL_KW',
    'CALL_FUNCTION_EX',
})

SUPPORTED_OPS: frozenset[str] = frozenset({
    'CACHE',
    'EXTENDED_ARG',
    'RESUME',
    'NOP',
    'NOT_TAKEN',
    'LOAD_CONST',
    'LOAD_SMALL_INT',
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_CHECK',
    'STORE_FAST',
    'POP_TOP',
    'COPY',
    'SWAP',
    'PUSH_NULL',
    'TO_BOOL',
    'UNARY_NOT',
    'UNARY_NEGATIVE',
    'UNARY_INVERT',
    'BINARY_OP',
    'COMPARE_OP',
    'IS_OP',
    'RETURN_VALUE',
    'JUMP_FORWARD',
    'JUMP_BACKWARD',
    'JUMP_BACKWARD_NO_INTERRUPT',
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
}) | LOCAL_PAIR_OPS | REPRESENTED_APP_OPS

QBE_REJECTED_HIR_OPS: frozenset[str] = frozenset({
    'py_load_global',
    'py_load_attr',
    'py_call',
    'py_call_kw',
    'py_call_function_ex',
    'check_local_bound',
})


##


def _cache_entries_by_name() -> dict[str, int]:
    entries = getattr(opcode_, '_inline_cache_entries', None)
    if not isinstance(entries, dict):
        msg = 'opcode._inline_cache_entries is not the expected CPython 3.14.5 dict'
        raise BytecodeDecodeError(msg)
    return {str(k): int(v) for k, v in entries.items()}


def _specialized_opcodes() -> frozenset[int]:
    specialized = getattr(opcode_, '_specialized_opmap', None)
    if not isinstance(specialized, dict):
        msg = 'opcode._specialized_opmap is not the expected CPython 3.14.5 dict'
        raise BytecodeDecodeError(msg)
    return frozenset(int(v) for v in specialized.values())


CACHE_ENTRIES_BY_NAME: ta.Mapping[str, int] = _cache_entries_by_name()
SPECIALIZED_OPCODES: frozenset[int] = _specialized_opcodes()


def has_arg(op: int) -> bool:
    return op >= opcode_.HAVE_ARGUMENT


def opcode_name(op: int) -> str:
    if op < 0 or op >= len(opcode_.opname):
        msg = f'opcode out of range: {op}'
        raise BytecodeDecodeError(msg)
    name = opcode_.opname[op]
    if not name or name.startswith('<'):
        msg = f'unknown opcode {op}'
        raise BytecodeDecodeError(msg)
    return name


def cache_entries_for_name(name: str) -> int:
    return CACHE_ENTRIES_BY_NAME.get(name, 0)


def is_specialized_opcode(op: int) -> bool:
    return op in SPECIALIZED_OPCODES


def packed_local_pair(arg: int) -> tuple[int, int]:
    if arg < 0:
        msg = f'packed local pair cannot be negative: {arg}'
        raise BytecodeDecodeError(msg)
    return arg >> 4, arg & 0x0f


def ensure_supported_opcode(name: str, *, offset: int) -> None:
    if name not in SUPPORTED_OPS:
        msg = f'unsupported opcode at offset {offset}: {name}'
        raise UnsupportedOpcodeError(msg)


def make_opcode_spec(name: str) -> OpcodeSpec:
    op = opcode_.opmap.get(name)
    if op is None:
        msg = f'unknown opcode name in spec: {name}'
        raise BytecodeDecodeError(msg)

    kind = OpcodeKind.UNSUPPORTED
    may_raise = RaiseKind.CANNOT
    if name in {'CACHE', 'EXTENDED_ARG', 'RESUME', 'NOP', 'NOT_TAKEN'}:
        kind = OpcodeKind.NOOP
    elif name in {'LOAD_CONST', 'LOAD_SMALL_INT'}:
        kind = OpcodeKind.CONSTANT
    elif name in LOCAL_LOAD_OPS or name in LOCAL_STORE_OPS or name in LOCAL_PAIR_OPS:
        kind = OpcodeKind.LOCAL
        if name == 'LOAD_FAST_CHECK':
            may_raise = RaiseKind.MAY
    elif name in {'POP_TOP', 'COPY', 'SWAP', 'PUSH_NULL'}:
        kind = OpcodeKind.STACK
    elif name in {'TO_BOOL', 'UNARY_NOT', 'UNARY_NEGATIVE', 'UNARY_INVERT', 'BINARY_OP', 'COMPARE_OP', 'IS_OP'}:
        kind = OpcodeKind.OPERATION
        may_raise = RaiseKind.MAY
    elif name in REPRESENTED_APP_OPS:
        kind = OpcodeKind.CALL if name.startswith('CALL') else OpcodeKind.OPERATION
        may_raise = RaiseKind.MAY
    elif name in TERMINATOR_OPS:
        kind = OpcodeKind.CONTROL

    return OpcodeSpec(
        name=name,
        opcode=op,
        kind=kind,
        cache_entries=cache_entries_for_name(name),
        terminator=name in TERMINATOR_OPS,
        fallthrough=name not in RETURN_OPS and name not in UNCONDITIONAL_JUMPS,
        may_raise=may_raise,
    )


def make_opcode_specs() -> dict[str, OpcodeSpec]:
    return {name: make_opcode_spec(name) for name in sorted(SUPPORTED_OPS) if name in opcode_.opmap}


OPCODE_SPECS: ta.Mapping[str, OpcodeSpec] = make_opcode_specs()
