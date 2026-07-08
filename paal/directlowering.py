"""
Target-independent emission driver for the direct-translation baseline.

The baseline keeps the whole Python operand stack in native frame memory at compile-time-known depths, so control-flow
joins need no state merging: every bytecode reads its operands from slots, calls a runtime helper, and writes its
result back to a slot. Backends provide a small set of primitives over one result register, one callee-saved scratch
register, and the pinned tstate/frame registers.

Error handling uses a chained per-depth cleanup tail: `err_{k}` decrefs slot k-1 and falls through to `err_{k-1}`,
ending at `err_0`, which returns NULL through the epilogue. A helper failing at stack depth k jumps to `err_{k'}` for
however many owned slots remain live at that point.
"""
import abc
import typing as ta

from ._utils import check
from ._utils.abstract import Abstract
from .bytecode import DirectOp
from .bytecode import DirectPlan
from .codeinfo import CodeInfo


##


# Argument sources for helper calls: the pinned tstate/frame registers, an immediate, or an operand-stack slot.
HelperArg: ta.TypeAlias = (
    tuple[ta.Literal['tstate']] |
    tuple[ta.Literal['frame']] |
    tuple[ta.Literal['imm'], int] |
    tuple[ta.Literal['slot'], int]
)


class DirectBackend(Abstract):
    """One instance emits one function. The result register is the native return/helper-result register."""

    @abc.abstractmethod
    def prologue(self, stack_slots: int) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def epilogue(self) -> None:
        """Returns the result register's current value. Bound at the current position; falls through from err_0."""

        raise NotImplementedError

    @abc.abstractmethod
    def bind_label(self, name: str) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def jump(self, label: str) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def call_helper(self, addr: int, args: ta.Sequence[HelperArg]) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def jump_if_result_null(self, label: str) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def jump_if_result_nonzero_int(self, label: str) -> None:
        """Tests the result register as a 32-bit C int, for int-returning helpers."""

        raise NotImplementedError

    @abc.abstractmethod
    def jump_if_result_equals_imm(self, imm: int, label: str) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def load_slot_to_result(self, slot: int) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def store_result_to_slot(self, slot: int) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def save_result_to_scratch(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def move_scratch_to_result(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def zero_result(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def finish(self) -> bytes:
        raise NotImplementedError


##


def _bc_label(offset: int) -> str:
    return f'bc_{offset}'


def _err_label(live_slots: int) -> str:
    return f'err_{live_slots}'


class _DirectEmitter:
    def __init__(
            self,
            ci: CodeInfo,
            plan: DirectPlan,
            backend: DirectBackend,
            helpers: ta.Mapping[str, int],
    ) -> None:
        super().__init__()

        self._ci = ci
        self._plan = plan
        self._backend = backend
        self._helpers = helpers

        self._max_err_depth = 0
        self._local_label_count = 0

    def _err(self, live_slots: int) -> str:
        check.arg(live_slots >= 0)
        self._max_err_depth = max(self._max_err_depth, live_slots)
        return _err_label(live_slots)

    def _local_label(self, stem: str) -> str:
        name = f'local_{self._local_label_count}_{stem}'
        self._local_label_count += 1
        return name

    def _load_op(self, helper: str, args: ta.Sequence[HelperArg], depth: int) -> None:
        b = self._backend
        b.call_helper(self._helpers[helper], args)
        b.jump_if_result_null(self._err(depth))
        b.store_result_to_slot(depth)

    def _store_fast(self, local_index: int, value_slot: int) -> None:
        # store_fast_steal consumes the value even on failure, so the value slot is dead either way.
        b = self._backend
        b.call_helper(
            self._helpers['store_fast_steal'],
            [('tstate',), ('frame',), ('imm', local_index), ('slot', value_slot)],
        )
        b.jump_if_result_nonzero_int(self._err(value_slot))

    def _binary_call_op(self, helper: str, oparg: int, depth: int) -> None:
        # [lhs, rhs] -> [result]: the helper borrows both operands, which the caller then releases.
        b = self._backend
        b.call_helper(
            self._helpers[helper],
            [('tstate',), ('imm', oparg), ('slot', depth - 2), ('slot', depth - 1)],
        )
        b.save_result_to_scratch()
        b.call_helper(self._helpers['decref'], [('slot', depth - 2)])
        b.call_helper(self._helpers['decref'], [('slot', depth - 1)])
        b.move_scratch_to_result()
        b.jump_if_result_null(self._err(depth - 2))
        b.store_result_to_slot(depth - 2)

    def _pop_jump_if_identity(self, op: DirectOp, singleton: str) -> None:
        # POP_JUMP_IF_FALSE/TRUE operands are guaranteed exact (immortal) bools, so this is a pure identity test
        # with no reference counting.
        b = self._backend
        b.load_slot_to_result(check.not_none(op.entry_depth) - 1)
        b.jump_if_result_equals_imm(self._helpers[singleton], _bc_label(check.not_none(op.jump_target)))

    def _pop_jump_if_none(self, op: DirectOp, *, jump_when_none: bool) -> None:
        # _IS_NONE semantics: None is immortal and not released; any other value is released before moving on.
        b = self._backend
        depth = check.not_none(op.entry_depth)
        target = _bc_label(check.not_none(op.jump_target))

        b.load_slot_to_result(depth - 1)
        if jump_when_none:
            b.jump_if_result_equals_imm(self._helpers['py_none'], target)
            b.call_helper(self._helpers['decref'], [('slot', depth - 1)])
        else:
            is_none = self._local_label('is_none')
            b.jump_if_result_equals_imm(self._helpers['py_none'], is_none)
            b.call_helper(self._helpers['decref'], [('slot', depth - 1)])
            b.jump(target)
            b.bind_label(is_none)

    def _emit_op(self, op: DirectOp) -> None:
        b = self._backend
        depth = check.not_none(op.entry_depth)
        opname = op.opname

        if opname in ('RESUME', 'NOP', 'NOT_TAKEN'):
            pass

        elif opname == 'LOAD_CONST':
            self._load_op(
                'load_const_newref',
                [('tstate',), ('frame',), ('imm', check.not_none(op.arg))],
                depth,
            )

        elif opname == 'LOAD_SMALL_INT':
            self._load_op('load_small_int', [('tstate',), ('imm', check.not_none(op.arg))], depth)

        elif opname in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
            self._load_op(
                'load_fast_newref',
                [('tstate',), ('frame',), ('imm', check.not_none(op.arg))],
                depth,
            )

        elif opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
            arg = check.not_none(op.arg)
            self._load_op('load_fast_newref', [('tstate',), ('frame',), ('imm', arg >> 4)], depth)
            self._load_op('load_fast_newref', [('tstate',), ('frame',), ('imm', arg & 15)], depth + 1)

        elif opname == 'STORE_FAST':
            self._store_fast(check.not_none(op.arg), depth - 1)

        elif opname == 'STORE_FAST_STORE_FAST':
            arg = check.not_none(op.arg)
            self._store_fast(arg >> 4, depth - 1)
            self._store_fast(arg & 15, depth - 2)

        elif opname == 'STORE_FAST_LOAD_FAST':
            arg = check.not_none(op.arg)
            self._store_fast(arg >> 4, depth - 1)
            self._load_op('load_fast_newref', [('tstate',), ('frame',), ('imm', arg & 15)], depth - 1)

        elif opname == 'POP_TOP':
            b.call_helper(self._helpers['decref'], [('slot', depth - 1)])

        elif opname == 'BINARY_OP':
            self._binary_call_op('binary_op', check.not_none(op.arg), depth)

        elif opname == 'COMPARE_OP':
            self._binary_call_op('compare_op', check.not_none(op.arg), depth)

        elif opname == 'TO_BOOL':
            b.call_helper(self._helpers['to_bool'], [('tstate',), ('slot', depth - 1)])
            b.save_result_to_scratch()
            b.call_helper(self._helpers['decref'], [('slot', depth - 1)])
            b.move_scratch_to_result()
            b.jump_if_result_null(self._err(depth - 1))
            b.store_result_to_slot(depth - 1)

        elif opname == 'POP_JUMP_IF_FALSE':
            self._pop_jump_if_identity(op, 'py_false')

        elif opname == 'POP_JUMP_IF_TRUE':
            self._pop_jump_if_identity(op, 'py_true')

        elif opname == 'POP_JUMP_IF_NONE':
            self._pop_jump_if_none(op, jump_when_none=True)

        elif opname == 'POP_JUMP_IF_NOT_NONE':
            self._pop_jump_if_none(op, jump_when_none=False)

        elif opname == 'JUMP_FORWARD' or opname == 'JUMP_BACKWARD_NO_INTERRUPT':
            b.jump(_bc_label(check.not_none(op.jump_target)))

        elif opname == 'JUMP_BACKWARD':
            # The interpreter runs its periodic eval-breaker check on backward jumps; without this, compiled loops
            # would be uninterruptible.
            b.call_helper(self._helpers['check_periodic'], [('tstate',)])
            b.jump_if_result_nonzero_int(self._err(depth))
            b.jump(_bc_label(check.not_none(op.jump_target)))

        elif opname == 'RETURN_VALUE':
            b.load_slot_to_result(depth - 1)
            b.jump('epilogue')

        else:
            raise RuntimeError(f'unsupported direct opcode: {opname}')

    def emit(self) -> None:
        b = self._backend

        b.prologue(self._plan.max_depth)

        for op in self._plan.ops:
            if op.offset in self._plan.jump_target_offsets:
                b.bind_label(_bc_label(op.offset))
            if op.entry_depth is None:
                continue  # unreachable; nothing jumps here
            self._emit_op(op)

        # The chained error tail: err_{k} releases slot k-1 and falls through to err_{k-1}; err_0 returns NULL.
        for live_slots in range(self._max_err_depth, 0, -1):
            b.bind_label(_err_label(live_slots))
            b.call_helper(self._helpers['decref'], [('slot', live_slots - 1)])
        b.bind_label(_err_label(0))
        b.zero_result()

        b.epilogue()


def emit_direct(
        ci: CodeInfo,
        plan: DirectPlan,
        backend: DirectBackend,
        helpers: ta.Mapping[str, int],
) -> bytes:
    _DirectEmitter(ci, plan, backend, helpers).emit()
    return backend.finish()
