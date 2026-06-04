import dataclasses as dc
import dis
import types
import typing as ta

from .errors import BytecodeDecodeError
from .exceptiontable import ExceptionTableEntry
from .exceptiontable import parse_exception_table
from .opcodes import BACKWARD_JUMPS
from .opcodes import CONDITIONAL_JUMPS
from .opcodes import FORWARD_JUMPS
from .opcodes import LOCAL_LOAD_OPS
from .opcodes import LOCAL_PAIR_OPS
from .opcodes import LOCAL_STORE_OPS
from .opcodes import UNCONDITIONAL_JUMPS
from .opcodes import cache_entries_for_name
from .opcodes import has_arg
from .opcodes import is_specialized_opcode
from .opcodes import opcode_name
from .opcodes import packed_local_pair
from .pyver import check_python_version


##


@dc.dataclass(frozen=True)
class BcInstr:
    offset: int
    opcode: int
    opname: str
    arg: int | None
    raw_arg: int
    argval: object | None
    argrepr: str
    size: int
    cache_entries: int
    line_number: int | None

    @property
    def next_offset(self) -> int:
        return self.offset + self.size

    @property
    def is_conditional_jump(self) -> bool:
        return self.opname in CONDITIONAL_JUMPS

    @property
    def is_unconditional_jump(self) -> bool:
        return self.opname in UNCONDITIONAL_JUMPS

    @property
    def is_jump(self) -> bool:
        return self.is_conditional_jump or self.is_unconditional_jump

    def jump_target(self) -> int:
        if self.arg is None:
            msg = f'jump opcode {self.opname} at offset {self.offset} has no argument'
            raise BytecodeDecodeError(msg)
        if self.opname in FORWARD_JUMPS:
            return self.next_offset + (self.arg * 2)
        if self.opname in BACKWARD_JUMPS:
            return self.next_offset - (self.arg * 2)
        msg = f'opcode {self.opname} at offset {self.offset} is not a supported jump'
        raise BytecodeDecodeError(msg)


@dc.dataclass(frozen=True)
class BcFunction:
    code: types.CodeType
    instructions: tuple[BcInstr, ...]
    exception_entries: tuple[ExceptionTableEntry, ...]

    @property
    def end_offset(self) -> int:
        return len(self.code.co_code)

    @property
    def instrs_by_offset(self) -> ta.Mapping[int, BcInstr]:
        return {instr.offset: instr for instr in self.instructions}


##


def _line_map(code: types.CodeType) -> dict[int, int | None]:
    ret: dict[int, int | None] = {}
    for start, end, line in code.co_lines():
        for offset in range(start, end, 2):
            ret[offset] = line
    return ret


def _const_argval(code: types.CodeType, arg: int, *, offset: int) -> object:
    if arg < 0 or arg >= len(code.co_consts):
        msg = f'LOAD_CONST at offset {offset} has invalid const index {arg}'
        raise BytecodeDecodeError(msg)
    return code.co_consts[arg]


def _local_name(code: types.CodeType, index: int, *, offset: int) -> str:
    if index < 0 or index >= len(code.co_varnames):
        msg = f'local opcode at offset {offset} has invalid local index {index}'
        raise BytecodeDecodeError(msg)
    return code.co_varnames[index]


def _name_argval(code: types.CodeType, index: int, *, offset: int) -> str:
    if index < 0 or index >= len(code.co_names):
        msg = f'name opcode at offset {offset} has invalid name index {index}'
        raise BytecodeDecodeError(msg)
    return code.co_names[index]


def _binary_op_argrepr(arg: int, *, offset: int) -> str:
    nb_ops = getattr(dis, '_nb_ops', None)
    if not isinstance(nb_ops, list):
        msg = 'dis._nb_ops is not the expected CPython 3.14.5 list'
        raise BytecodeDecodeError(msg)
    if arg < 0 or arg >= len(nb_ops):
        msg = f'BINARY_OP at offset {offset} has invalid op index {arg}'
        raise BytecodeDecodeError(msg)
    entry = nb_ops[arg]
    if not isinstance(entry, tuple) or len(entry) != 2:
        msg = 'dis._nb_ops has unexpected contents'
        raise BytecodeDecodeError(msg)
    return str(entry[1])


def _compare_arg(arg: int, *, offset: int) -> tuple[str, bool]:
    cmp_index = arg >> 5
    if cmp_index < 0 or cmp_index >= len(dis.cmp_op):
        msg = f'COMPARE_OP at offset {offset} has invalid compare index {cmp_index}'
        raise BytecodeDecodeError(msg)
    return dis.cmp_op[cmp_index], bool(arg & 16)


def _resolve_argval(
        code: types.CodeType,
        opname: str,
        arg: int | None,
        *,
        offset: int,
        next_offset: int,
) -> tuple[object | None, str]:
    if arg is None:
        return None, ''

    if opname == 'LOAD_CONST':
        value = _const_argval(code, arg, offset=offset)
        return value, repr(value)
    if opname == 'LOAD_SMALL_INT':
        return arg, str(arg)
    if opname in LOCAL_LOAD_OPS or opname in LOCAL_STORE_OPS:
        name = _local_name(code, arg, offset=offset)
        return name, name
    if opname in LOCAL_PAIR_OPS:
        first, second = packed_local_pair(arg)
        first_name = _local_name(code, first, offset=offset)
        second_name = _local_name(code, second, offset=offset)
        return (first_name, second_name), f'{first_name}, {second_name}'
    if opname == 'LOAD_GLOBAL':
        name = _name_argval(code, arg >> 1, offset=offset)
        suffix = ' + NULL' if arg & 1 else ''
        return name, f'{name}{suffix}'
    if opname == 'LOAD_ATTR':
        name = _name_argval(code, arg >> 1, offset=offset)
        suffix = ' + NULL|self' if arg & 1 else ''
        return name, f'{name}{suffix}'
    if opname == 'BINARY_OP':
        symbol = _binary_op_argrepr(arg, offset=offset)
        return arg, symbol
    if opname == 'COMPARE_OP':
        symbol, bool_result = _compare_arg(arg, offset=offset)
        prefix = 'bool(' if bool_result else ''
        suffix = ')' if bool_result else ''
        return symbol, f'{prefix}{symbol}{suffix}'
    if opname in FORWARD_JUMPS:
        target = next_offset + (arg * 2)
        return target, str(target)
    if opname in BACKWARD_JUMPS:
        target = next_offset - (arg * 2)
        return target, str(target)

    return arg, str(arg)


def decode_code(code: types.CodeType) -> BcFunction:
    check_python_version()

    data = code.co_code
    if len(data) % 2:
        msg = f'bytecode length is not code-unit aligned: {len(data)}'
        raise BytecodeDecodeError(msg)

    line_map = _line_map(code)
    instructions: list[BcInstr] = []
    offset = 0
    extended_arg = 0

    while offset < len(data):
        op = data[offset]
        raw_arg = data[offset + 1]
        name = opcode_name(op)

        if name == 'CACHE':
            msg = f'unexpected CACHE at offset {offset}'
            raise BytecodeDecodeError(msg)
        if is_specialized_opcode(op):
            msg = f'specialized opcode is not accepted at offset {offset}: {name}'
            raise BytecodeDecodeError(msg)

        arg: int | None
        if has_arg(op):
            arg = (extended_arg << 8) | raw_arg
        else:
            arg = None

        if name == 'EXTENDED_ARG':
            extended_arg = (extended_arg << 8) | raw_arg
        else:
            extended_arg = 0

        cache_entries = cache_entries_for_name(name)
        size = 2 * (1 + cache_entries)
        cache_offset = offset + 2
        for _ in range(cache_entries):
            if cache_offset >= len(data):
                msg = f'opcode {name} at offset {offset} has truncated inline cache'
                raise BytecodeDecodeError(msg)
            cache_op = data[cache_offset]
            if opcode_name(cache_op) != 'CACHE':
                msg = f'opcode {name} at offset {offset} expected CACHE at offset {cache_offset}'
                raise BytecodeDecodeError(msg)
            cache_offset += 2

        argval, argrepr = _resolve_argval(code, name, arg, offset=offset, next_offset=offset + size)
        instructions.append(BcInstr(
            offset=offset,
            opcode=op,
            opname=name,
            arg=arg,
            raw_arg=raw_arg,
            argval=argval,
            argrepr=argrepr,
            size=size,
            cache_entries=cache_entries,
            line_number=line_map.get(offset),
        ))

        offset += size

    return BcFunction(
        code=code,
        instructions=tuple(instructions),
        exception_entries=parse_exception_table(code),
    )
