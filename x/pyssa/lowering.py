import dataclasses as dc
import enum
import inspect
import typing as ta

from .bytecode import BcInstr
from .bytecodecfg import BcBlock
from .bytecodecfg import BcCfg
from .errors import LoweringError
from .hir import BranchTerm
from .hir import HirBlock
from .hir import HirFunction
from .hir import HirOp
from .hir import HirTerm
from .hir import JumpTerm
from .hir import ParamKind
from .hir import ParamSlot
from .hir import ReturnTerm
from .hir import UnsupportedTerm
from .hir import Value
from .hir import ValueType
from .opcodes import QBE_REJECTED_HIR_OPS
from .opcodes import REPRESENTED_APP_OPS
from .opcodes import ensure_supported_opcode
from .opcodes import packed_local_pair


##


class LocalStatus(enum.Enum):
    UNBOUND = 'unbound'
    BOUND = 'bound'
    MAYBE = 'maybe'


@dc.dataclass(frozen=True)
class AbstractState:
    stack_height: int
    locals: tuple[LocalStatus, ...]


@dc.dataclass(frozen=True)
class LocalValue:
    value: Value | None
    status: LocalStatus


@dc.dataclass
class HirState:
    stack: list[Value]
    locals: list[LocalValue]
    ops: list[HirOp]
    unbound_value: Value | None = None


##


def _merge_local_status(left: LocalStatus, right: LocalStatus) -> LocalStatus:
    if left == right:
        return left
    return LocalStatus.MAYBE


def _merge_state(old: AbstractState | None, new: AbstractState, *, block_offset: int) -> tuple[AbstractState, bool]:
    if old is None:
        return new, True
    if old.stack_height != new.stack_height:
        msg = f'inconsistent stack height at block {block_offset}: {old.stack_height} vs {new.stack_height}'
        raise LoweringError(msg)
    merged_locals = tuple(_merge_local_status(l, r) for l, r in zip(old.locals, new.locals, strict=True))
    merged = AbstractState(stack_height=old.stack_height, locals=merged_locals)
    return merged, merged != old


def _arg_count(code) -> int:
    count = code.co_argcount + code.co_kwonlyargcount
    if code.co_flags & inspect.CO_VARARGS:
        count += 1
    if code.co_flags & inspect.CO_VARKEYWORDS:
        count += 1
    return count


def _initial_abstract_state(cfg: BcCfg) -> AbstractState:
    code = cfg.function.code
    arg_count = _arg_count(code)
    locals_status = [LocalStatus.UNBOUND for _ in code.co_varnames]
    for idx in range(arg_count):
        if idx >= len(locals_status):
            msg = f'argument index {idx} exceeds local count {len(locals_status)}'
            raise LoweringError(msg)
        locals_status[idx] = LocalStatus.BOUND
    return AbstractState(stack_height=0, locals=tuple(locals_status))


def _pop_height(height: int, count: int, instr: BcInstr) -> int:
    if height < count:
        msg = f'stack underflow at offset {instr.offset} in {instr.opname}: need {count}, have {height}'
        raise LoweringError(msg)
    return height - count


def _transfer_abstract_instr(instr: BcInstr, state: AbstractState) -> AbstractState:
    ensure_supported_opcode(instr.opname, offset=instr.offset)
    height = state.stack_height
    locals_status = list(state.locals)

    def require_arg() -> int:
        if instr.arg is None:
            msg = f'opcode {instr.opname} at offset {instr.offset} requires an argument'
            raise LoweringError(msg)
        return instr.arg

    match instr.opname:
        case 'CACHE' | 'EXTENDED_ARG' | 'RESUME' | 'NOP' | 'NOT_TAKEN':
            pass
        case 'LOAD_CONST' | 'LOAD_SMALL_INT' | 'LOAD_FAST' | 'LOAD_FAST_BORROW' | 'LOAD_FAST_CHECK':
            height += 1
        case 'LOAD_FAST_LOAD_FAST' | 'LOAD_FAST_BORROW_LOAD_FAST_BORROW':
            height += 2
        case 'STORE_FAST':
            height = _pop_height(height, 1, instr)
            locals_status[require_arg()] = LocalStatus.BOUND
        case 'STORE_FAST_LOAD_FAST':
            height = _pop_height(height, 1, instr)
            store_idx, _ = packed_local_pair(require_arg())
            locals_status[store_idx] = LocalStatus.BOUND
            height += 1
        case 'STORE_FAST_STORE_FAST':
            height = _pop_height(height, 2, instr)
            first, second = packed_local_pair(require_arg())
            locals_status[first] = LocalStatus.BOUND
            locals_status[second] = LocalStatus.BOUND
        case 'POP_TOP':
            height = _pop_height(height, 1, instr)
        case 'COPY':
            if require_arg() <= 0:
                msg = f'COPY at offset {instr.offset} has invalid depth {instr.arg}'
                raise LoweringError(msg)
            _pop_height(height, require_arg(), instr)
            height += 1
        case 'SWAP':
            if require_arg() <= 0:
                msg = f'SWAP at offset {instr.offset} has invalid depth {instr.arg}'
                raise LoweringError(msg)
            _pop_height(height, require_arg(), instr)
        case 'PUSH_NULL':
            height += 1
        case 'TO_BOOL' | 'UNARY_NOT' | 'UNARY_NEGATIVE' | 'UNARY_INVERT':
            height = _pop_height(height, 1, instr) + 1
        case 'BINARY_OP' | 'COMPARE_OP' | 'IS_OP':
            height = _pop_height(height, 2, instr) + 1
        case 'LOAD_GLOBAL':
            height += 2 if require_arg() & 1 else 1
        case 'LOAD_ATTR':
            height = _pop_height(height, 1, instr)
            height += 2 if require_arg() & 1 else 1
        case 'CALL':
            height = _pop_height(height, require_arg() + 2, instr)
            height += 1
        case 'CALL_KW':
            height = _pop_height(height, require_arg() + 3, instr)
            height += 1
        case 'CALL_FUNCTION_EX':
            height = _pop_height(height, 4, instr)
            height += 1
        case 'POP_JUMP_IF_FALSE' | 'POP_JUMP_IF_TRUE' | 'POP_JUMP_IF_NONE' | 'POP_JUMP_IF_NOT_NONE':
            height = _pop_height(height, 1, instr)
        case 'JUMP_FORWARD' | 'JUMP_BACKWARD' | 'JUMP_BACKWARD_NO_INTERRUPT':
            pass
        case 'RETURN_VALUE':
            height = _pop_height(height, 1, instr)
        case _:
            msg = f'unsupported opcode at offset {instr.offset}: {instr.opname}'
            raise LoweringError(msg)

    return AbstractState(stack_height=height, locals=tuple(locals_status))


def _analyze_entries(cfg: BcCfg) -> dict[int, AbstractState]:
    entries: dict[int, AbstractState] = {cfg.start_block: _initial_abstract_state(cfg)}
    worklist: list[int] = [cfg.start_block]

    while worklist:
        block_offset = worklist.pop(0)
        block = cfg.block_by_offset[block_offset]
        state = entries[block_offset]
        for instr in block.instructions:
            state = _transfer_abstract_instr(instr, state)

        for succ in block.normal_successors:
            merged, changed = _merge_state(entries.get(succ), state, block_offset=succ)
            entries[succ] = merged
            if changed and succ not in worklist:
                worklist.append(succ)

    missing = [block.start_offset for block in cfg.blocks if block.start_offset not in entries]
    if missing:
        msg = f'CFG has unreachable blocks that v1 does not lower: {missing!r}'
        raise LoweringError(msg)

    return entries


##


class HirBuilder:
    def __init__(self, cfg: BcCfg, entries: ta.Mapping[int, AbstractState]) -> None:
        super().__init__()

        self._cfg = cfg
        self._entries = entries
        self._next_value_id = 0
        self._block_params: dict[int, tuple[Value, ...]] = {}
        self._block_param_slots: dict[int, tuple[ParamSlot, ...]] = {}
        self._args = self._make_args()
        self._init_block_params()

    def _new_value(self, typ: ValueType, hint: str) -> Value:
        value = Value(self._next_value_id, typ, hint)
        self._next_value_id += 1
        return value

    def _make_args(self) -> tuple[Value, ...]:
        code = self._cfg.function.code
        ret: list[Value] = []
        for idx in range(_arg_count(code)):
            name = code.co_varnames[idx]
            ret.append(self._new_value(ValueType.PYOBJECT, name))
        return tuple(ret)

    def _init_block_params(self) -> None:
        for block in self._cfg.blocks:
            if block.start_offset == self._cfg.start_block:
                self._block_params[block.start_offset] = ()
                self._block_param_slots[block.start_offset] = ()
                continue

            entry = self._entries[block.start_offset]
            params: list[Value] = []
            slots: list[ParamSlot] = []
            for idx in range(entry.stack_height):
                slots.append(ParamSlot(ParamKind.STACK, idx))
                params.append(self._new_value(ValueType.PYOBJECT, f's{idx}'))
            for idx, status in enumerate(entry.locals):
                if status == LocalStatus.UNBOUND:
                    continue
                typ = ValueType.PYOBJECT if status == LocalStatus.BOUND else ValueType.PYOBJECT_OR_UNBOUND
                slots.append(ParamSlot(ParamKind.LOCAL, idx))
                params.append(self._new_value(typ, self._cfg.function.code.co_varnames[idx]))
            self._block_params[block.start_offset] = tuple(params)
            self._block_param_slots[block.start_offset] = tuple(slots)

    def _entry_state(self, block: BcBlock) -> HirState:
        code = self._cfg.function.code
        entry = self._entries[block.start_offset]
        params = self._block_params[block.start_offset]
        slots = self._block_param_slots[block.start_offset]

        stack: list[Value] = []
        locals_values = [LocalValue(None, LocalStatus.UNBOUND) for _ in code.co_varnames]

        if block.start_offset == self._cfg.start_block:
            for idx, arg in enumerate(self._args):
                locals_values[idx] = LocalValue(arg, LocalStatus.BOUND)
        else:
            for param, slot in zip(params, slots, strict=True):
                if slot.kind == ParamKind.STACK:
                    stack.append(param)
                elif slot.kind == ParamKind.LOCAL:
                    status = entry.locals[slot.index]
                    locals_values[slot.index] = LocalValue(param, status)

        return HirState(stack=stack, locals=locals_values, ops=[])

    def _emit(
            self,
            state: HirState,
            instr: BcInstr,
            name: str,
            result_type: ValueType | None,
            args: tuple[Value, ...] = (),
            attrs: tuple[tuple[str, object], ...] = (),
            may_raise: bool = False,
    ) -> Value | None:
        result = self._new_value(result_type, name) if result_type is not None else None
        state.ops.append(HirOp(
            offset=instr.offset,
            name=name,
            result=result,
            args=args,
            attrs=attrs,
            may_raise=may_raise,
        ))
        return result

    def _require_value(self, value: Value | None, *, instr: BcInstr) -> Value:
        if value is None:
            msg = f'missing value at offset {instr.offset}'
            raise LoweringError(msg)
        return value

    def _pop(self, state: HirState, instr: BcInstr) -> Value:
        if not state.stack:
            msg = f'HIR stack underflow at offset {instr.offset} in {instr.opname}'
            raise LoweringError(msg)
        return state.stack.pop()

    def _peek_copy(self, state: HirState, instr: BcInstr, depth: int) -> Value:
        if depth <= 0 or depth > len(state.stack):
            msg = f'COPY at offset {instr.offset} has invalid depth {depth}'
            raise LoweringError(msg)
        return state.stack[-depth]

    def _swap(self, state: HirState, instr: BcInstr, depth: int) -> None:
        if depth <= 0 or depth > len(state.stack):
            msg = f'SWAP at offset {instr.offset} has invalid depth {depth}'
            raise LoweringError(msg)
        state.stack[-1], state.stack[-depth] = state.stack[-depth], state.stack[-1]

    def _local_value(self, state: HirState, instr: BcInstr, idx: int, *, checked: bool) -> Value:
        local = state.locals[idx]
        if local.status == LocalStatus.UNBOUND:
            if checked:
                msg = f'LOAD_FAST_CHECK at offset {instr.offset} is statically unbound'
                raise LoweringError(msg)
            msg = f'{instr.opname} at offset {instr.offset} reads unbound local {idx}'
            raise LoweringError(msg)
        value = self._require_value(local.value, instr=instr)
        if local.status == LocalStatus.MAYBE:
            if not checked:
                msg = f'{instr.opname} at offset {instr.offset} reads maybe-unbound local {idx}'
                raise LoweringError(msg)
            checked_value = self._emit(
                state,
                instr,
                'check_local_bound',
                ValueType.PYOBJECT,
                args=(value,),
                attrs=(('local', idx),),
                may_raise=True,
            )
            return self._require_value(checked_value, instr=instr)
        return value

    def _unbound_value(self, state: HirState, instr: BcInstr) -> Value:
        if state.unbound_value is None:
            value = self._emit(state, instr, 'const_unbound', ValueType.UNBOUND)
            state.unbound_value = self._require_value(value, instr=instr)
        return state.unbound_value

    def _successor_args(self, state: HirState, target: int, instr: BcInstr) -> tuple[Value, ...]:
        slots = self._block_param_slots[target]
        args: list[Value] = []
        for slot in slots:
            if slot.kind == ParamKind.STACK:
                if slot.index >= len(state.stack):
                    msg = f'edge to {target} needs stack slot {slot.index}, stack has {len(state.stack)}'
                    raise LoweringError(msg)
                args.append(state.stack[slot.index])
            elif slot.kind == ParamKind.LOCAL:
                local = state.locals[slot.index]
                if local.status == LocalStatus.UNBOUND:
                    args.append(self._unbound_value(state, instr))
                else:
                    args.append(self._require_value(local.value, instr=instr))
        return tuple(args)

    def _load_fast_pair(self, state: HirState, instr: BcInstr, *, checked: bool = False) -> None:
        first, second = packed_local_pair(self._require_arg(instr))
        state.stack.append(self._local_value(state, instr, first, checked=checked))
        state.stack.append(self._local_value(state, instr, second, checked=checked))

    def _require_arg(self, instr: BcInstr) -> int:
        if instr.arg is None:
            msg = f'opcode {instr.opname} at offset {instr.offset} requires an argument'
            raise LoweringError(msg)
        return instr.arg

    def _lower_regular_instr(self, state: HirState, instr: BcInstr) -> None:
        ensure_supported_opcode(instr.opname, offset=instr.offset)

        match instr.opname:
            case 'CACHE' | 'EXTENDED_ARG' | 'RESUME' | 'NOP' | 'NOT_TAKEN':
                return
            case 'LOAD_CONST':
                value = self._emit(
                    state,
                    instr,
                    'const',
                    ValueType.PYOBJECT,
                    attrs=(('index', self._require_arg(instr)), ('value', instr.argval)),
                )
                state.stack.append(self._require_value(value, instr=instr))
            case 'LOAD_SMALL_INT':
                value = self._emit(
                    state,
                    instr,
                    'small_int',
                    ValueType.PYOBJECT,
                    attrs=(('value', self._require_arg(instr)),),
                )
                state.stack.append(self._require_value(value, instr=instr))
            case 'LOAD_FAST' | 'LOAD_FAST_BORROW':
                state.stack.append(self._local_value(state, instr, self._require_arg(instr), checked=False))
            case 'LOAD_FAST_CHECK':
                state.stack.append(self._local_value(state, instr, self._require_arg(instr), checked=True))
            case 'LOAD_FAST_LOAD_FAST' | 'LOAD_FAST_BORROW_LOAD_FAST_BORROW':
                self._load_fast_pair(state, instr)
            case 'STORE_FAST':
                value = self._pop(state, instr)
                state.locals[self._require_arg(instr)] = LocalValue(value, LocalStatus.BOUND)
            case 'STORE_FAST_LOAD_FAST':
                value = self._pop(state, instr)
                store_idx, load_idx = packed_local_pair(self._require_arg(instr))
                state.locals[store_idx] = LocalValue(value, LocalStatus.BOUND)
                state.stack.append(self._local_value(state, instr, load_idx, checked=False))
            case 'STORE_FAST_STORE_FAST':
                first_idx, second_idx = packed_local_pair(self._require_arg(instr))
                first_value = self._pop(state, instr)
                second_value = self._pop(state, instr)
                state.locals[first_idx] = LocalValue(first_value, LocalStatus.BOUND)
                state.locals[second_idx] = LocalValue(second_value, LocalStatus.BOUND)
            case 'POP_TOP':
                self._pop(state, instr)
            case 'COPY':
                state.stack.append(self._peek_copy(state, instr, self._require_arg(instr)))
            case 'SWAP':
                self._swap(state, instr, self._require_arg(instr))
            case 'PUSH_NULL':
                value = self._emit(state, instr, 'const_null', ValueType.NULL)
                state.stack.append(self._require_value(value, instr=instr))
            case 'TO_BOOL':
                value = self._pop(state, instr)
                result = self._emit(state, instr, 'py_to_bool', ValueType.BOOL, args=(value,), may_raise=True)
                state.stack.append(self._require_value(result, instr=instr))
            case 'UNARY_NOT' | 'UNARY_NEGATIVE' | 'UNARY_INVERT':
                value = self._pop(state, instr)
                result = self._emit(
                    state,
                    instr,
                    'py_unary_op',
                    ValueType.PYOBJECT,
                    args=(value,),
                    attrs=(('op', instr.opname),),
                    may_raise=instr.opname != 'UNARY_NOT',
                )
                state.stack.append(self._require_value(result, instr=instr))
            case 'BINARY_OP':
                rhs = self._pop(state, instr)
                lhs = self._pop(state, instr)
                result = self._emit(
                    state,
                    instr,
                    'py_binary_op',
                    ValueType.PYOBJECT,
                    args=(lhs, rhs),
                    attrs=(('oparg', self._require_arg(instr)), ('op', instr.argrepr)),
                    may_raise=True,
                )
                state.stack.append(self._require_value(result, instr=instr))
            case 'COMPARE_OP':
                rhs = self._pop(state, instr)
                lhs = self._pop(state, instr)
                result_type = ValueType.BOOL if instr.argrepr.startswith('bool(') else ValueType.PYOBJECT
                result = self._emit(
                    state,
                    instr,
                    'py_compare_op',
                    result_type,
                    args=(lhs, rhs),
                    attrs=(('oparg', self._require_arg(instr)), ('op', instr.argval)),
                    may_raise=True,
                )
                state.stack.append(self._require_value(result, instr=instr))
            case 'IS_OP':
                rhs = self._pop(state, instr)
                lhs = self._pop(state, instr)
                result = self._emit(
                    state,
                    instr,
                    'py_is_op',
                    ValueType.PYOBJECT,
                    args=(lhs, rhs),
                    attrs=(('invert', bool(self._require_arg(instr))),),
                )
                state.stack.append(self._require_value(result, instr=instr))
            case 'LOAD_GLOBAL':
                result = self._emit(
                    state,
                    instr,
                    'py_load_global',
                    ValueType.PYOBJECT,
                    attrs=(('name', instr.argval), ('push_null', bool(self._require_arg(instr) & 1))),
                    may_raise=True,
                )
                if self._require_arg(instr) & 1:
                    null_value = self._emit(state, instr, 'const_null', ValueType.NULL)
                    state.stack.append(self._require_value(null_value, instr=instr))
                state.stack.append(self._require_value(result, instr=instr))
            case 'LOAD_ATTR':
                obj = self._pop(state, instr)
                result = self._emit(
                    state,
                    instr,
                    'py_load_attr',
                    ValueType.PYOBJECT,
                    args=(obj,),
                    attrs=(('name', instr.argval), ('method', bool(self._require_arg(instr) & 1))),
                    may_raise=True,
                )
                if self._require_arg(instr) & 1:
                    null_value = self._emit(state, instr, 'const_null', ValueType.NULL)
                    state.stack.append(self._require_value(null_value, instr=instr))
                state.stack.append(self._require_value(result, instr=instr))
            case 'CALL':
                argc = self._require_arg(instr)
                args = tuple(self._pop(state, instr) for _ in range(argc))
                marker_or_callable = self._pop(state, instr)
                callable_or_marker = self._pop(state, instr)
                if marker_or_callable.typ == ValueType.NULL:
                    callable_value = callable_or_marker
                    marker_value = marker_or_callable
                else:
                    callable_value = marker_or_callable
                    marker_value = callable_or_marker
                result = self._emit(
                    state,
                    instr,
                    'py_call',
                    ValueType.PYOBJECT,
                    args=(callable_value, *reversed(args), marker_value),
                    attrs=(('argc', argc),),
                    may_raise=True,
                )
                state.stack.append(self._require_value(result, instr=instr))
            case 'CALL_KW':
                argc = self._require_arg(instr)
                names = self._pop(state, instr)
                args = tuple(self._pop(state, instr) for _ in range(argc))
                marker_or_callable = self._pop(state, instr)
                callable_or_marker = self._pop(state, instr)
                if marker_or_callable.typ == ValueType.NULL:
                    callable_value = callable_or_marker
                    marker_value = marker_or_callable
                else:
                    callable_value = marker_or_callable
                    marker_value = callable_or_marker
                result = self._emit(
                    state,
                    instr,
                    'py_call_kw',
                    ValueType.PYOBJECT,
                    args=(callable_value, *reversed(args), names, marker_value),
                    attrs=(('argc', argc),),
                    may_raise=True,
                )
                state.stack.append(self._require_value(result, instr=instr))
            case 'CALL_FUNCTION_EX':
                kwargs = self._pop(state, instr)
                ex_args = self._pop(state, instr)
                marker_or_callable = self._pop(state, instr)
                callable_or_marker = self._pop(state, instr)
                if marker_or_callable.typ == ValueType.NULL:
                    callable_value = callable_or_marker
                    marker_value = marker_or_callable
                else:
                    callable_value = marker_or_callable
                    marker_value = callable_or_marker
                result = self._emit(
                    state,
                    instr,
                    'py_call_function_ex',
                    ValueType.PYOBJECT,
                    args=(callable_value, ex_args, kwargs, marker_value),
                    attrs=(('flags', instr.raw_arg),),
                    may_raise=True,
                )
                state.stack.append(self._require_value(result, instr=instr))
            case _:
                if instr.opname in QBE_REJECTED_HIR_OPS or instr.opname in REPRESENTED_APP_OPS:
                    return
                msg = f'cannot lower opcode at offset {instr.offset}: {instr.opname}'
                raise LoweringError(msg)

    def _branch_cond(self, state: HirState, instr: BcInstr) -> Value:
        value = self._pop(state, instr)
        if instr.opname == 'POP_JUMP_IF_NONE':
            result = self._emit(state, instr, 'py_is_none', ValueType.BOOL, args=(value,))
            return self._require_value(result, instr=instr)
        if instr.opname == 'POP_JUMP_IF_NOT_NONE':
            result = self._emit(state, instr, 'py_is_none', ValueType.BOOL, args=(value,))
            is_none = self._require_value(result, instr=instr)
            inverted = self._emit(state, instr, 'bool_not', ValueType.BOOL, args=(is_none,))
            return self._require_value(inverted, instr=instr)
        if value.typ == ValueType.BOOL:
            cond = value
        else:
            result = self._emit(state, instr, 'py_to_bool', ValueType.BOOL, args=(value,), may_raise=True)
            cond = self._require_value(result, instr=instr)
        return cond

    def _lower_term(self, block: BcBlock, state: HirState) -> HirTerm:
        instr = block.instructions[-1]
        if instr.opname == 'RETURN_VALUE':
            return ReturnTerm(self._pop(state, instr))
        if instr.opname in {'JUMP_FORWARD', 'JUMP_BACKWARD', 'JUMP_BACKWARD_NO_INTERRUPT'}:
            target = block.normal_successors[0]
            return JumpTerm(target, self._successor_args(state, target, instr))
        if instr.opname in {'POP_JUMP_IF_FALSE', 'POP_JUMP_IF_TRUE', 'POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE'}:
            if len(block.normal_successors) != 2:
                msg = f'conditional block {block.name} does not have two successors'
                raise LoweringError(msg)
            target, fallthrough = block.normal_successors
            cond = self._branch_cond(state, instr)
            if instr.opname in {'POP_JUMP_IF_TRUE', 'POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE'}:
                true_target = target
                false_target = fallthrough
            else:
                true_target = fallthrough
                false_target = target
            return BranchTerm(
                cond=cond,
                true_target=true_target,
                true_args=self._successor_args(state, true_target, instr),
                false_target=false_target,
                false_args=self._successor_args(state, false_target, instr),
            )
        if block.normal_successors:
            target = block.normal_successors[0]
            return JumpTerm(target, self._successor_args(state, target, instr))
        return UnsupportedTerm(f'block {block.name} has no lowerable terminator')

    def _lower_block(self, block: BcBlock) -> HirBlock:
        state = self._entry_state(block)
        term_instr = block.instructions[-1]
        for instr in block.instructions:
            if instr is term_instr and (
                    instr.opname == 'RETURN_VALUE'
                    or instr.opname.startswith('JUMP')
                    or instr.opname.startswith('POP_JUMP')
            ):
                break
            self._lower_regular_instr(state, instr)
        term = self._lower_term(block, state)
        return HirBlock(
            id=block.id,
            name=block.name,
            source_offset=block.start_offset,
            params=self._block_params[block.start_offset],
            param_slots=self._block_param_slots[block.start_offset],
            ops=tuple(state.ops),
            term=term,
        )

    def build(self) -> HirFunction:
        code = self._cfg.function.code
        return HirFunction(
            name=code.co_name,
            qualname=code.co_qualname,
            arg_count=len(self._args),
            local_names=tuple(code.co_varnames),
            args=self._args,
            blocks=tuple(self._lower_block(block) for block in self._cfg.blocks),
            start_block=self._cfg.start_block,
        )


def lower_cfg_to_hir(cfg: BcCfg) -> HirFunction:
    exceptional_blocks = [block.start_offset for block in cfg.blocks if block.exception_successors]
    if exceptional_blocks:
        msg = f'exceptional CFG lowering is not implemented for blocks {exceptional_blocks!r}'
        raise LoweringError(msg)
    entries = _analyze_entries(cfg)
    return HirBuilder(cfg, entries).build()
