"""
Pure-Python CPython 3.15.3t bytecode assembler, exception-table encoder, and stack-soundness verifier.

Assembles symbolic, JSON-serializable bytecode specifications into valid `types.CodeType` objects with exact 3.15
inline `CACHE` entries, `EXTENDED_ARG` relaxation (including optional redundant `EXTENDED_ARG` prefixes to stress
deopt `resume_offset`), `co_exceptiontable` varint encoding, and static stack-depth verification so generated
differential cases never segfault CPython `ceval`.

Zero dependency on paal internals (stdlib `opcode`, `dis`, `types` only).
"""
import dataclasses as dc
import dis
import math
import opcode
import sysconfig
import types
import typing as ta


##


_OPMAP: ta.Mapping[str, int] = opcode.opmap
_OPNAME: ta.Sequence[str] = opcode.opname
_CACHES: ta.Mapping[str, int] = getattr(opcode, '_inline_cache_entries', {})
_HAS_JREL: frozenset[int] = frozenset(opcode.hasjrel)
_EXTENDED_ARG: int = _OPMAP['EXTENDED_ARG']
_CACHE_OP: int = _OPMAP['CACHE']
# CPython 3.15 `--with-assertions` / `Py_DEBUG` asserts `assert(oparg)` inside `TARGET(EXTENDED_ARG)`, so
# redundant `EXTENDED_ARG 0` words abort CPython `ceval` itself on assertion builds.
_CPYTHON_ASSERTIONS: bool = bool(
    sysconfig.get_config_var('Py_DEBUG') or
    '--with-assertions' in str(sysconfig.get_config_var('CONFIG_ARGS') or ''),
)

_BACKWARD_JUMPS: frozenset[str] = frozenset({
    'JUMP_BACKWARD',
    'JUMP_BACKWARD_NO_INTERRUPT',
})

_FORWARD_JUMPS: frozenset[str] = frozenset({
    'JUMP_FORWARD',
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
    'FOR_ITER',
    'SEND',
    'END_ASYNC_FOR',
})

_UNCOND_JUMPS: frozenset[str] = frozenset({
    'JUMP_FORWARD',
    'JUMP_BACKWARD',
    'JUMP_BACKWARD_NO_INTERRUPT',
})

_COND_JUMPS: frozenset[str] = frozenset({
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
})

_TERMINATORS: frozenset[str] = frozenset({
    'RETURN_VALUE',
    'RAISE_VARARGS',
    'RERAISE',
    'JUMP_FORWARD',
    'JUMP_BACKWARD',
    'JUMP_BACKWARD_NO_INTERRUPT',
})

# Exact CPython 3.15 COMPARE_OP oparg values: base (no bool coerce) and bool-coerced (+16).
COMPARE_OPARGS: ta.Mapping[tuple[str, bool], int] = frozendict({
    ('<', False): 2,
    ('<', True): 18,
    ('<=', False): 42,
    ('<=', True): 58,
    ('==', False): 72,
    ('==', True): 88,
    ('!=', False): 103,
    ('!=', True): 119,
    ('>', False): 132,
    ('>', True): 148,
    ('>=', False): 172,
    ('>=', True): 188,
})

# CPython 3.15 LOAD_COMMON_CONSTANT indices (0..11).
COMMON_CONSTANT_COUNT = 12


class BytecodeAssemblyError(ValueError):
    """Raised when a bytecode specification fails encoding or stack-soundness checks."""


@dc.dataclass(frozen=True, slots=True)
class AsmLabel:
    name: str

    def to_dict(self) -> dict[str, ta.Any]:
        return {'label': self.name}


@dc.dataclass(frozen=True, slots=True)
class AsmInstr:
    op: str
    arg: int = 0
    target: str | None = None
    ext_prefix: int = 0  # extra redundant EXTENDED_ARG 0 words prepended before this instruction

    def to_dict(self) -> dict[str, ta.Any]:
        d: dict[str, ta.Any] = {'op': self.op}
        if self.arg != 0:
            d['arg'] = self.arg
        if self.target is not None:
            d['target'] = self.target
        if self.ext_prefix > 0:
            d['ext_prefix'] = self.ext_prefix
        return d


AsmItem = AsmLabel | AsmInstr


@dc.dataclass(frozen=True, slots=True)
class AsmExcEntry:
    start: str
    end: str
    target: str
    depth: int
    lasti: bool = False

    def to_dict(self) -> dict[str, ta.Any]:
        return {
            'start': self.start,
            'end': self.end,
            'target': self.target,
            'depth': self.depth,
            'lasti': self.lasti,
        }

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> AsmExcEntry:
        return cls(
            start=str(data['start']),
            end=str(data['end']),
            target=str(data['target']),
            depth=int(data['depth']),
            lasti=bool(data.get('lasti', False)),
        )


def encode_const(val: ta.Any) -> ta.Any:
    """Encode a Python constant literal into a JSON-safe tagged representation."""

    if val is None:
        return ['none']
    tp = type(val)
    if tp is bool:
        return ['bool', bool(val)]
    if tp is int:
        return ['int', hex(val)] if val.bit_length() > 53 else ['int', int(val)]
    if tp is float:
        return ['float', val.hex()] if math.isfinite(val) else ['float_special', repr(val)]
    if tp is str:
        return ['str', val]
    if tp is bytes:
        return ['bytes', val.hex()]
    if tp is tuple:
        return ['tuple', [encode_const(x) for x in val]]
    if tp is frozenset:
        return ['frozenset', [encode_const(x) for x in sorted(val, key=repr)]]
    raise BytecodeAssemblyError(f'unsupported constant type {tp!r}')


def decode_const(raw: ta.Any) -> ta.Any:
    tag = raw[0]
    if tag == 'none':
        return None
    if tag == 'bool':
        return bool(raw[1])
    if tag == 'int':
        return int(raw[1], 16) if isinstance(raw[1], str) else int(raw[1])
    if tag == 'float':
        return float.fromhex(str(raw[1]))
    if tag == 'float_special':
        return float(str(raw[1]))
    if tag == 'str':
        return str(raw[1])
    if tag == 'bytes':
        return bytes.fromhex(str(raw[1]))
    if tag == 'tuple':
        return tuple(decode_const(x) for x in raw[1])
    if tag == 'frozenset':
        return frozenset(decode_const(x) for x in raw[1])
    raise BytecodeAssemblyError(f'unknown encoded constant tag {tag!r}')


@dc.dataclass(frozen=True, slots=True)
class AsmFuncSpec:
    name: str
    argnames: tuple[str, ...]
    varnames: tuple[str, ...]
    consts: tuple[ta.Any, ...]
    names: tuple[str, ...]
    items: tuple[AsmItem, ...]
    exc_table: tuple[AsmExcEntry, ...] = ()
    flags: int = 0x03  # CO_OPTIMIZED | CO_NEWLOCALS
    posonlyargcount: int = 0
    kwonlyargcount: int = 0
    freevars: tuple[str, ...] = ()
    cellvars: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, ta.Any]:
        return {
            'name': self.name,
            'argnames': list(self.argnames),
            'varnames': list(self.varnames),
            'consts': [encode_const(c) for c in self.consts],
            'names': list(self.names),
            'items': [it.to_dict() for it in self.items],
            'exc_table': [e.to_dict() for e in self.exc_table],
            'flags': self.flags,
            'posonlyargcount': self.posonlyargcount,
            'kwonlyargcount': self.kwonlyargcount,
            'freevars': list(self.freevars),
            'cellvars': list(self.cellvars),
        }

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> AsmFuncSpec:
        items: list[AsmItem] = []
        for raw in data['items']:
            if 'label' in raw:
                items.append(AsmLabel(str(raw['label'])))
            else:
                items.append(AsmInstr(
                    op=str(raw['op']),
                    arg=int(raw.get('arg', 0)),
                    target=str(raw['target']) if raw.get('target') is not None else None,
                    ext_prefix=int(raw.get('ext_prefix', 0)),
                ))
        return cls(
            name=str(data['name']),
            argnames=tuple(str(x) for x in data['argnames']),
            varnames=tuple(str(x) for x in data['varnames']),
            consts=tuple(decode_const(c) for c in data['consts']),
            names=tuple(str(x) for x in data['names']),
            items=tuple(items),
            exc_table=tuple(AsmExcEntry.from_dict(e) for e in data.get('exc_table', ())),
            flags=int(data.get('flags', 0x03)),
            posonlyargcount=int(data.get('posonlyargcount', 0)),
            kwonlyargcount=int(data.get('kwonlyargcount', 0)),
            freevars=tuple(str(x) for x in data.get('freevars', ())),
            cellvars=tuple(str(x) for x in data.get('cellvars', ())),
        )


def _ext_words_needed(arg: int, extra_prefix: int = 0) -> int:
    if arg < 0:
        raise BytecodeAssemblyError(f'negative oparg {arg}')
    if arg <= 0xFF:
        base = 0
    elif arg <= 0xFFFF:
        base = 1
    elif arg <= 0xFFFFFF:
        base = 2
    elif arg <= 0xFFFFFFFF:
        base = 3
    else:
        raise BytecodeAssemblyError(f'oparg out of 32-bit range: {arg}')
    return min(3, base + max(0, extra_prefix))


def _encode_varint(val: int, *, start_entry: bool = False) -> bytearray:
    if val < 0:
        raise BytecodeAssemblyError(f'negative exception table varint: {val}')
    chunks = [val & 0x3F]
    val >>= 6
    while val:
        chunks.append(val & 0x3F)
        val >>= 6
    chunks.reverse()
    out = bytearray()
    for i, c in enumerate(chunks):
        b = c
        if i < len(chunks) - 1:
            b |= 0x40
        if start_entry and i == 0:
            b |= 0x80
        out.append(b)
    return out


def encode_exception_table(entries: ta.Sequence[tuple[int, int, int, int, bool]]) -> bytes:
    """Encode `(start_byte, end_byte, target_byte, depth, lasti)` tuples into CPython 3.15 `co_exceptiontable` bytes."""

    out = bytearray()
    for start_b, end_b, target_b, depth, lasti in entries:
        if start_b % 2 != 0 or end_b % 2 != 0 or target_b % 2 != 0:
            raise BytecodeAssemblyError(f'odd bytecode offset in exception table: {(start_b, end_b, target_b)}')
        if end_b < start_b:
            raise BytecodeAssemblyError(f'inverted exception table range: {start_b}..{end_b}')
        start_u = start_b // 2
        length_u = (end_b - start_b) // 2
        target_u = target_b // 2
        depth_lasti = (depth << 1) | (1 if lasti else 0)
        out.extend(_encode_varint(start_u, start_entry=True))
        out.extend(_encode_varint(length_u))
        out.extend(_encode_varint(target_u))
        out.extend(_encode_varint(depth_lasti))
    return bytes(out)


def decode_exception_table(data: bytes) -> tuple[tuple[int, int, int, int, bool], ...]:
    """Decode CPython 3.15 `co_exceptiontable` bytes into `(start_byte, end_byte, target_byte, depth, lasti)`."""

    entries: list[tuple[int, int, int, int, bool]] = []
    pos = 0
    n = len(data)

    def read_varint() -> int:
        nonlocal pos
        if pos >= n:
            raise BytecodeAssemblyError('truncated exception table varint')
        b = data[pos]
        pos += 1
        val = b & 0x3F
        while b & 0x40:
            if pos >= n:
                raise BytecodeAssemblyError('truncated exception table continuation')
            b = data[pos]
            pos += 1
            val = (val << 6) | (b & 0x3F)
        return val

    while pos < n:
        start_u = read_varint()
        length_u = read_varint()
        target_u = read_varint()
        depth_lasti = read_varint()
        entries.append((start_u * 2, (start_u + length_u) * 2, target_u * 2, depth_lasti >> 1, bool(depth_lasti & 1)))
    return tuple(entries)


def _stack_delta(op: str, arg: int, *, jump: bool | None = None) -> int:
    opnum = _OPMAP[op]
    if op == 'NOP' or op == 'NOT_TAKEN' or op == 'RESUME':
        return 0
    if op == 'RETURN_GENERATOR':
        return 1
    if op == 'END_FOR':
        return -1
    if op == 'POP_ITER':
        return -2
    if op == 'END_SEND':
        return -2
    if op == 'CLEANUP_THROW':
        return -1
    if op == 'GET_ITER':
        return 1
    if op == 'FOR_ITER':
        # Fallthrough pushes `next` (+1); jump target lands at END_FOR (+1, then END_FOR pops 1 -> 0).
        return 1
    if op == 'YIELD_VALUE':
        return 0
    if op == 'PUSH_EXC_INFO':
        return 1
    if op == 'POP_EXCEPT':
        return -1
    if op == 'CHECK_EXC_MATCH':
        return 0
    if op == 'RERAISE':
        return -1
    if op == 'RAISE_VARARGS':
        return -arg
    if op == 'RETURN_VALUE':
        return -1
    if op == 'COPY':
        return 1
    if op == 'SWAP':
        return 0
    if op == 'PUSH_NULL':
        return 1
    if op == 'LOAD_COMMON_CONSTANT':
        return 1
    if op == 'LOAD_SMALL_INT':
        return 1
    if op == 'LOAD_FAST_LOAD_FAST' or op == 'LOAD_FAST_BORROW_LOAD_FAST_BORROW':
        return 2
    if op == 'STORE_FAST_LOAD_FAST':
        return 0
    if op == 'STORE_FAST_STORE_FAST':
        return -2
    eff_arg = arg if opnum >= opcode.HAVE_ARGUMENT else None
    return dis.stack_effect(opnum, eff_arg, jump=jump)


def _min_inputs(op: str, arg: int) -> int:
    """Minimum operand stack depth required before executing `op(arg)`."""

    if op in ('NOP', 'NOT_TAKEN', 'RESUME', 'LOAD_CONST', 'LOAD_SMALL_INT', 'LOAD_COMMON_CONSTANT',
              'LOAD_FAST', 'LOAD_FAST_BORROW', 'LOAD_FAST_CHECK', 'LOAD_FAST_AND_CLEAR',
              'LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW', 'LOAD_GLOBAL',
              'PUSH_NULL', 'RETURN_GENERATOR', 'JUMP_FORWARD', 'JUMP_BACKWARD',
              'JUMP_BACKWARD_NO_INTERRUPT', 'DELETE_FAST', 'DELETE_NAME', 'LOAD_DEREF',
              'COPY_FREE_VARS'):
        return 0
    if op in ('POP_TOP', 'RETURN_VALUE', 'STORE_FAST', 'STORE_FAST_LOAD_FAST', 'TO_BOOL',
              'UNARY_NEGATIVE', 'UNARY_NOT', 'UNARY_INVERT', 'GET_ITER', 'END_FOR',
              'YIELD_VALUE', 'PUSH_EXC_INFO', 'POP_EXCEPT', 'RERAISE', 'LOAD_ATTR',
              'UNPACK_SEQUENCE', 'CONVERT_VALUE', 'FORMAT_SIMPLE', 'CALL_INTRINSIC_1',
              'POP_JUMP_IF_FALSE', 'POP_JUMP_IF_TRUE', 'POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE'):
        return 1
    if op in ('BINARY_OP', 'COMPARE_OP', 'IS_OP', 'CONTAINS_OP', 'STORE_FAST_STORE_FAST',
              'STORE_ATTR', 'POP_ITER', 'FOR_ITER', 'CHECK_EXC_MATCH', 'DELETE_SUBSCR',
              'LIST_EXTEND', 'SET_UPDATE', 'DICT_UPDATE', 'DICT_MERGE'):
        return 2
    if op in ('STORE_SUBSCR', 'BINARY_SLICE', 'SEND', 'END_SEND'):
        return 3
    if op == 'CLEANUP_THROW':
        return 4
    if op == 'COPY':
        return max(1, arg)
    if op == 'SWAP':
        return max(2, arg)
    if op in ('BUILD_TUPLE', 'BUILD_LIST', 'BUILD_SET', 'BUILD_STRING', 'BUILD_SLICE', 'RAISE_VARARGS'):
        return arg
    if op == 'BUILD_MAP':
        return arg * 2
    if op == 'BUILD_CONST_KEY_MAP':
        return arg + 1
    if op in ('LIST_APPEND', 'SET_ADD'):
        return arg + 1
    if op == 'MAP_ADD':
        return arg + 2
    if op == 'CALL':
        return arg + 2
    if op == 'CALL_KW':
        return arg + 3
    if op == 'CALL_FUNCTION_EX':
        return 4
    d = _stack_delta(op, arg)
    return max(0, -d)


def _check_operand_bounds(spec: AsmFuncSpec, instr: AsmInstr) -> None:
    op = instr.op
    arg = instr.arg
    n_locals = len(spec.varnames)
    if op in ('LOAD_FAST', 'LOAD_FAST_BORROW', 'LOAD_FAST_CHECK', 'LOAD_FAST_AND_CLEAR', 'STORE_FAST', 'DELETE_FAST'):
        if not (0 <= arg < n_locals):
            raise BytecodeAssemblyError(f'{op} local index {arg} out of bounds (nlocals={n_locals})')
    elif op in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW', 'STORE_FAST_LOAD_FAST',
                'STORE_FAST_STORE_FAST'):
        hi, lo = (arg >> 4) & 0xF, arg & 0xF
        if not (0 <= hi < n_locals and 0 <= lo < n_locals):
            raise BytecodeAssemblyError(f'{op} packed local indices ({hi}, {lo}) out of bounds (nlocals={n_locals})')
    elif op == 'LOAD_CONST':
        if not (0 <= arg < len(spec.consts)):
            raise BytecodeAssemblyError(f'LOAD_CONST {arg} out of bounds (len={len(spec.consts)})')
    elif op == 'LOAD_GLOBAL' or op == 'LOAD_ATTR':
        idx = arg >> 1
        if not (0 <= idx < len(spec.names)):
            raise BytecodeAssemblyError(f'{op} name index {idx} out of bounds (len={len(spec.names)})')
    elif op in ('STORE_ATTR', 'DELETE_ATTR', 'LOAD_NAME', 'STORE_NAME', 'DELETE_NAME'):
        if not (0 <= arg < len(spec.names)):
            raise BytecodeAssemblyError(f'{op} name index {arg} out of bounds (len={len(spec.names)})')
    elif op == 'LOAD_COMMON_CONSTANT':
        if not (0 <= arg < COMMON_CONSTANT_COUNT):
            raise BytecodeAssemblyError(f'LOAD_COMMON_CONSTANT {arg} out of bounds (0..{COMMON_CONSTANT_COUNT - 1})')
    elif op == 'LOAD_SMALL_INT':
        if not (0 <= arg <= 255):
            raise BytecodeAssemblyError(f'LOAD_SMALL_INT {arg} out of bounds (0..255)')


def verify_and_compute_stacksize(
        spec: AsmFuncSpec,
        instrs: ta.Sequence[AsmInstr],
        label_to_idx: ta.Mapping[str, int],
) -> int:
    """
    Statically verify stack soundness over every reachable instruction and exception handler root.
    Returns safe `co_stacksize` or raises `BytecodeAssemblyError`.
    """

    if not instrs:
        raise BytecodeAssemblyError('empty instruction stream')

    n = len(instrs)
    depths: dict[int, int] = {0: 0}
    work: list[int] = [0]

    for entry in spec.exc_table:
        if entry.target not in label_to_idx:
            raise BytecodeAssemblyError(f'unknown exception handler target label {entry.target!r}')
        t_idx = label_to_idx[entry.target]
        seeded = entry.depth + (1 if entry.lasti else 0) + 1
        if t_idx in depths and depths[t_idx] != seeded:
            raise BytecodeAssemblyError(f'handler {entry.target} depth mismatch: {seeded} vs {depths[t_idx]}')
        depths[t_idx] = seeded
        work.append(t_idx)

    max_depth = 0
    visited: set[int] = set()

    def push_edge(idx: int, d: int) -> None:
        if not (0 <= idx < n):
            raise BytecodeAssemblyError(f'control flows past end of bytecode (idx={idx}, len={n})')
        if d < 0:
            raise BytecodeAssemblyError(f'negative stack depth {d} entering idx={idx}')
        if idx in depths:
            if depths[idx] != d:
                raise BytecodeAssemblyError(
                    f'stack depth mismatch at idx={idx} ({instrs[idx].op}): {d} vs {depths[idx]}',
                )
        else:
            depths[idx] = d
            work.append(idx)

    while work:
        idx = work.pop()
        if idx in visited:
            continue
        visited.add(idx)

        ins = instrs[idx]
        _check_operand_bounds(spec, ins)
        d = depths[idx]
        req = _min_inputs(ins.op, ins.arg)
        if d < req:
            raise BytecodeAssemblyError(f'stack underflow at idx={idx} {ins.op}({ins.arg}): depth={d} < req={req}')

        delta_f = _stack_delta(ins.op, ins.arg, jump=False)
        d_fall = d + delta_f
        if d_fall < 0:
            raise BytecodeAssemblyError(f'negative fallthrough depth at idx={idx} {ins.op}: {d_fall}')
        max_depth = max(max_depth, d, d_fall)

        if ins.op in _UNCOND_JUMPS:
            if ins.target is None or ins.target not in label_to_idx:
                raise BytecodeAssemblyError(f'{ins.op} missing/unknown target {ins.target!r}')
            push_edge(label_to_idx[ins.target], d_fall)
        elif ins.op in _COND_JUMPS or ins.op == 'SEND':
            if ins.target is None or ins.target not in label_to_idx:
                raise BytecodeAssemblyError(f'{ins.op} missing/unknown target {ins.target!r}')
            d_jump = d + _stack_delta(ins.op, ins.arg, jump=True)
            max_depth = max(max_depth, d_jump)
            push_edge(label_to_idx[ins.target], d_jump)
            push_edge(idx + 1, d_fall)
        elif ins.op == 'FOR_ITER':
            if ins.target is None or ins.target not in label_to_idx:
                raise BytecodeAssemblyError(f'FOR_ITER missing/unknown target {ins.target!r}')
            t_idx = label_to_idx[ins.target]
            # CPython 3.15 FOR_ITER jumps to END_FOR (+1), skipping END_FOR at runtime to land at t_idx + 1 (depth d).
            if t_idx >= n or instrs[t_idx].op != 'END_FOR':
                raise BytecodeAssemblyError(f'FOR_ITER target {ins.target!r} must point to END_FOR')
            push_edge(t_idx, d + 1)
            push_edge(idx + 1, d_fall)
        elif ins.op in ('RETURN_VALUE', 'RAISE_VARARGS', 'RERAISE'):
            continue
        else:
            push_edge(idx + 1, d_fall)

    return max_depth + 4


def assemble_function(spec: AsmFuncSpec, *, verify: bool = True, filename: str = '<fuzz-bc>') -> types.CodeType:
    """Assemble an `AsmFuncSpec` into a valid CPython 3.15.3t `types.CodeType`."""

    instrs: list[AsmInstr] = []
    label_to_idx: dict[str, int] = {}
    for it in spec.items:
        if isinstance(it, AsmLabel):
            if it.name in label_to_idx:
                raise BytecodeAssemblyError(f'duplicate label {it.name!r}')
            label_to_idx[it.name] = len(instrs)
        else:
            if it.op not in _OPMAP:
                raise BytecodeAssemblyError(f'unknown opcode {it.op!r}')
            instrs.append(it)

    end_idx = len(instrs)
    # Allow exception table end labels pointing to end-of-stream.
    stacksize = verify_and_compute_stacksize(spec, instrs, label_to_idx) if verify else 32

    # Iterative layout relaxation for EXTENDED_ARG widths on relative jumps.
    ext_counts = [
        _ext_words_needed(ins.arg if ins.target is None else 0, 0 if _CPYTHON_ASSERTIONS else ins.ext_prefix)
        for ins in instrs
    ]

    offsets: list[int] = [0] * (end_idx + 1)
    resolved_args: list[int] = [0] * end_idx

    for _ in range(16):
        off = 0
        for i, ins in enumerate(instrs):
            offsets[i] = off
            caches = _CACHES.get(ins.op, 0)
            off += (ext_counts[i] + 1 + caches) * 2
        offsets[end_idx] = off

        changed = False
        for i, ins in enumerate(instrs):
            if ins.target is not None:
                if ins.target not in label_to_idx:
                    raise BytecodeAssemblyError(f'unknown target label {ins.target!r}')
                t_off = offsets[label_to_idx[ins.target]]
                next_off = offsets[i + 1]
                if ins.op in _BACKWARD_JUMPS:
                    if t_off > next_off:
                        raise BytecodeAssemblyError(f'{ins.op} cannot jump forward to {ins.target!r}')
                    arg = (next_off - t_off) // 2
                elif ins.op in _FORWARD_JUMPS:
                    if t_off < next_off:
                        raise BytecodeAssemblyError(f'{ins.op} cannot jump backward to {ins.target!r}')
                    arg = (t_off - next_off) // 2
                else:
                    raise BytecodeAssemblyError(f'opcode {ins.op!r} does not take a jump target')
            else:
                arg = ins.arg
            resolved_args[i] = arg
            need = _ext_words_needed(arg, 0 if _CPYTHON_ASSERTIONS else ins.ext_prefix)
            if need != ext_counts[i]:
                ext_counts[i] = need
                changed = True
        if not changed:
            break
    else:
        raise BytecodeAssemblyError('jump layout relaxation failed to converge')

    # Emit final bytecode bytes.
    code_bytes = bytearray()
    for i, ins in enumerate(instrs):
        opnum = _OPMAP[ins.op]
        arg = resolved_args[i]
        n_ext = ext_counts[i]
        for shift in range(n_ext * 8, 0, -8):
            code_bytes.append(_EXTENDED_ARG)
            code_bytes.append((arg >> shift) & 0xFF)
        code_bytes.append(opnum)
        code_bytes.append(arg & 0xFF)
        caches = _CACHES.get(ins.op, 0)
        for _ in range(caches):
            code_bytes.append(_CACHE_OP)
            code_bytes.append(0)

    # Encode exception table entries.
    exc_tuples: list[tuple[int, int, int, int, bool]] = []
    for e in spec.exc_table:
        if e.start not in label_to_idx or e.end not in label_to_idx or e.target not in label_to_idx:
            raise BytecodeAssemblyError(f'exception table references missing label: {e}')
        exc_tuples.append((
            offsets[label_to_idx[e.start]],
            offsets[label_to_idx[e.end]],
            offsets[label_to_idx[e.target]],
            e.depth,
            e.lasti,
        ))
    exc_bytes = encode_exception_table(exc_tuples)

    return types.CodeType(
        len(spec.argnames),
        spec.posonlyargcount,
        spec.kwonlyargcount,
        len(spec.varnames),
        stacksize,
        spec.flags,
        bytes(code_bytes),
        spec.consts,
        spec.names,
        spec.varnames,
        filename,
        spec.name,
        spec.name,
        1,
        b'',
        exc_bytes,
        spec.freevars,
        spec.cellvars,
    )


def instantiate_bytecode_case(spec: ta.Mapping[str, ta.Any], mod: types.ModuleType) -> None:
    """Assemble every `AsmFuncSpec` in `spec['funcs']` onto `mod` and exec its pure-Python harness."""

    filename = f'<fuzz-bc:{mod.__name__}>'
    for raw_fn in spec['funcs']:
        fspec = AsmFuncSpec.from_dict(raw_fn)
        code = assemble_function(fspec, verify=True, filename=filename)
        fn = types.FunctionType(code, mod.__dict__, fspec.name)
        mod.__dict__[fspec.name] = fn

    harness_src = str(spec['harness_source'])
    exec(compile(harness_src, filename, 'exec'), mod.__dict__)
