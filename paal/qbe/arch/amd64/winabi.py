"""
The Windows x64 ABI lowering - the translation of qbe's ``amd64/winabi.c``.

Major differences from SysV (see the C source comments): only 4 int + 4 float register slots sharing one counter;
structs not sized 1/2/4/8 are passed by pointer to a local copy; varargs calls duplicate float args into the integer
registers; 32 bytes of shadow space are always reserved for the callee.
"""
import typing as ta

from ...ir.bits import popcnt
from ...ir.check import check
from ...ir.check import die
from ...ir.check import err
from ...ir.check import nn
from ...ir.dump import IrDumper
from ...ir.insbuf import InsBuf
from ...ir.insbuf import emit
from ...ir.insbuf import emiti
from ...ir.ops import J
from ...ir.ops import O
from ...ir.ops import is_arg
from ...ir.ops import is_par
from ...ir.ops import is_ret
from ...ir.types import CALL
from ...ir.types import INT
from ...ir.types import KL
from ...ir.types import KW
from ...ir.types import RCALL
from ...ir.types import RTMP
from ...ir.types import RTYPE
from ...ir.types import SLOT
from ...ir.types import TMP
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Target
from ...ir.types import Typ
from ...ir.types import kbase
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rtype
from ...ir.util import get_con
from ...ir.util import idup
from ...ir.util import new_tmp
from ...opt.abi import load_aggregate
from .types import R8
from .types import R9
from .types import R10
from .types import R11
from .types import R12
from .types import R13
from .types import R14
from .types import R15
from .types import RAX
from .types import RBP
from .types import RBX
from .types import RCX
from .types import RDI
from .types import RDX
from .types import RSI
from .types import XMM0
from .types import XMM1
from .types import XMM2
from .types import XMM3
from .types import XMM4
from .types import XMM5
from .types import XMM6
from .types import XMM7
from .types import XMM8
from .types import XMM9
from .types import XMM10
from .types import XMM11
from .types import XMM12
from .types import XMM13
from .types import XMM14


##


_APS_INVALID = 0
_APS_REGISTER = 1
_APS_INLINE_ON_STACK = 2
_APS_COPY_AND_POINTER_IN_REGISTER = 3
_APS_COPY_AND_POINTER_ON_STACK = 4
_APS_VARARGS_TAG = 5
_APS_ENV_TAG = 6


class _ArgClass:
    __slots__ = (
        'type',
        'style',
        'align',
        'size',
        'cls',
        'ref',
    )

    def __init__(self) -> None:
        super().__init__()

        self.type: Typ | None = None
        self.style = _APS_INVALID
        self.align = 0
        self.size = 0
        self.cls = 0
        self.ref = R


def _align_down(n: int, a: int) -> int:
    return n & ~(a - 1)


def _align_up(n: int, a: int) -> int:
    return _align_down(n + a - 1, a)


# Number of stack bytes required be reserved for the callee.
_SHADOW_SPACE_SIZE = 32

AMD64_WINABI_RSAVE = (
    RCX,
    RDX,
    R8,
    R9,
    R10,
    R11,
    RAX,
    XMM0,
    XMM1,
    XMM2,
    XMM3,
    XMM4,
    XMM5,
)
AMD64_WINABI_RCLOB = (
    RBX,
    R12,
    R13,
    R14,
    R15,
    RSI,
    RDI,
)
AMD64_WINABI_FCLOB = (
    XMM6,
    XMM7,
    XMM8,
    XMM9,
    XMM10,
    XMM11,
    XMM12,
    XMM13,
    XMM14,
)

# layout of call's second argument (RCall)
#
# bit 0: rax returned
# bit 1: xmm0 returned
# bits 23: 0
# bits 4567: rcx, rdx, r8, r9 passed
# bits 89ab: xmm0,1,2,3 passed
# bit c: env call (rax passed)
# bits d..1f: 0


def amd64_winabi_retregs(r: Ref, p: list[int] | None) -> int:
    check(rtype(r) == RCALL)

    b = 0
    num_int_returns = ref_val(r) & 1
    num_float_returns = (ref_val(r) >> 1) & 1
    if num_int_returns:
        b |= 1 << RAX
    if num_float_returns:
        b |= 1 << XMM0

    if p is not None:
        p[0] = num_int_returns
        p[1] = num_float_returns

    return b


def amd64_winabi_argregs(r: Ref, p: list[int] | None) -> int:
    check(rtype(r) == RCALL)

    # On SysV, these are counts. Here, a count isn't sufficient, we actually need to know which ones are in use because
    # they're not necessarily contiguous.
    int_passed = (ref_val(r) >> 4) & 15
    float_passed = (ref_val(r) >> 8) & 15
    env_param = (ref_val(r) >> 12) & 1

    b = 0
    b |= (1 << RCX) if (int_passed & 1) else 0
    b |= (1 << RDX) if (int_passed & 2) else 0
    b |= (1 << R8) if (int_passed & 4) else 0
    b |= (1 << R9) if (int_passed & 8) else 0
    b |= (1 << XMM0) if (float_passed & 1) else 0
    b |= (1 << XMM1) if (float_passed & 2) else 0
    b |= (1 << XMM2) if (float_passed & 4) else 0
    b |= (1 << XMM3) if (float_passed & 8) else 0
    b |= (1 << RAX) if env_param else 0
    if p is not None:
        # TODO: The only place this is used is live.c. For now, try the number of registers in use even though
        # they're not contiguous.
        p[0] = popcnt(int_passed)
        p[1] = popcnt(float_passed)

    return b


class _RegisterUsage:
    __slots__ = (
        'num_regs_passed',
        'regs_passed',
        'rax_returned',
        'xmm0_returned',
        'num_named_args_passed',
        'is_varargs_call',
        'has_env',
    )

    def __init__(self) -> None:
        super().__init__()

        # Counter for both int/float as they're counted together. Only if the bool's set in regs_passed is the given
        # register *actually* needed for a value (i.e. needs to be saved, etc.).
        self.num_regs_passed = 0

        # Indexed first by 0=int, 1=float; second by register index in the calling convention.
        self.regs_passed = [[False] * 4, [False] * 4]

        self.rax_returned = False
        self.xmm0_returned = False

        # This is also used as where the va_start will start for varargs functions (there's no 'Oparv', so we need to
        # keep track of a count here.)
        self.num_named_args_passed = 0

        # This is set when classifying the arguments for a call (but not when classifying the parameters of a function
        # definition).
        self.is_varargs_call = False

        self.has_env = False


def _register_usage_to_call_arg_value(reg_usage: _RegisterUsage) -> int:
    return (
        (int(reg_usage.rax_returned) << 0) |
        (int(reg_usage.xmm0_returned) << 1) |
        (int(reg_usage.regs_passed[0][0]) << 4) |
        (int(reg_usage.regs_passed[0][1]) << 5) |
        (int(reg_usage.regs_passed[0][2]) << 6) |
        (int(reg_usage.regs_passed[0][3]) << 7) |
        (int(reg_usage.regs_passed[1][0]) << 8) |
        (int(reg_usage.regs_passed[1][1]) << 9) |
        (int(reg_usage.regs_passed[1][2]) << 10) |
        (int(reg_usage.regs_passed[1][3]) << 11) |
        (int(reg_usage.has_env) << 12)
    )


def _assign_register_or_stack(
        reg_usage: _RegisterUsage,
        arg: _ArgClass,
        is_float: bool,
        by_copy: bool,
) -> None:
    """
    Assigns the argument to a register if there's any left according to the calling convention, and updates the
    regs_passed bools. Otherwise marks the value as needing stack space to be passed.
    """

    if reg_usage.num_regs_passed == 4:
        arg.style = _APS_COPY_AND_POINTER_ON_STACK if by_copy else _APS_INLINE_ON_STACK
    else:
        reg_usage.regs_passed[int(is_float)][reg_usage.num_regs_passed] = True
        reg_usage.num_regs_passed += 1
        arg.style = _APS_COPY_AND_POINTER_IN_REGISTER if by_copy else _APS_REGISTER

    reg_usage.num_named_args_passed += 1


def _type_is_by_copy(type_: Typ) -> bool:
    # Note that only these sizes are passed by register, even though e.g. a 5 byte struct would "fit", it still is
    # passed by copy-and-pointer.
    return type_.isdark or type_.size not in (1, 2, 4, 8)


def _is_integer_type(ty: int) -> bool:
    check(0 <= ty < 4, 'expecting Kw Kl Ks Kd')
    return kbase(ty) == 0


def _register_for_arg(cls: int, counter: int) -> Ref:
    check(counter < 4)
    if _is_integer_type(cls):
        return TMP(AMD64_WINABI_RSAVE[counter])
    return TMP(XMM0 + counter)


def _find_end_of_func_parameters(start_block: Blk) -> int:
    for i in range(start_block.nins):
        if not is_par(start_block.ins[i].op):
            return i

    return start_block.nins


class _Amd64WinabiAbi:
    def __init__(
            self,
            buf: InsBuf,
            types: ta.Sequence[Typ],
            *,
            dumper: IrDumper | None = None,
    ) -> None:
        super().__init__()

        self._buf = buf
        self._types = types
        self._dumper = dumper

    def _classify_arguments(
            self,
            reg_usage: _RegisterUsage,
            ins: list[Ins],
            begin: int,
            end: int,
            arg_classes: list[_ArgClass],
    ) -> Ref:
        """Used for both arguments and parameters; begin/end delimit the Oarg/Opar instructions. Returns the env ref."""

        env = R
        for idx in range(begin, end):
            instr = ins[idx]
            arg = arg_classes[idx - begin]
            if instr.op in (O.arg, O.par):
                _assign_register_or_stack(reg_usage, arg, bool(kbase(instr.cls)), by_copy=False)
                arg.cls = instr.cls
                arg.align = 3
                arg.size = 8

            elif instr.op in (O.argc, O.parc):
                typ_index = ref_val(instr.arg0)
                type_ = self._types[typ_index]
                by_copy = _type_is_by_copy(type_)
                _assign_register_or_stack(reg_usage, arg, is_float=False, by_copy=by_copy)
                arg.cls = KL
                if not by_copy and type_.size <= 4:
                    arg.cls = KW
                if type_.align > 4:
                    err('win abi cannot pass alignments > 16')
                arg.align = max(3, type_.align)
                arg.size = type_.size

            elif instr.op == O.arge:
                env = instr.arg0
                arg.style = _APS_ENV_TAG
                reg_usage.has_env = True

            elif instr.op == O.pare:
                env = instr.to
                arg.style = _APS_ENV_TAG
                reg_usage.has_env = True

            elif instr.op == O.argv:
                reg_usage.is_varargs_call = True
                arg.style = _APS_VARARGS_TAG

        if reg_usage.has_env and reg_usage.is_varargs_call:
            die("can't use env with varargs")

        # During a varargs call, float arguments have to be duplicated to their associated integer register, so mark
        # them as in-use too.
        if reg_usage.is_varargs_call:
            for i in range(4):
                if reg_usage.regs_passed[1][i]:
                    reg_usage.regs_passed[0][i] = True

        return env

    def _lower_call(
            self,
            func: Fn,
            block: Blk,
            ins: list[Ins],
            call_idx: int,
            pextra_alloc: list[Ins],
    ) -> int:
        # Call arguments are instructions. Walk through them to find the start of the call+args.
        past = call_idx - 1
        while past >= 0:
            if not is_arg(ins[past].op):
                break
            past -= 1

        earliest = past + 1

        call_instr = ins[call_idx]
        num_args = call_idx - earliest
        arg_classes = [_ArgClass() for _ in range(num_args)]

        reg_usage = _RegisterUsage()
        ret_arg_class = _ArgClass()

        # Ocall's two arguments are the function to be called in 0, and, if the function returns a non-basic type, then
        # arg[1] is a reference to the type of the return.
        il_has_struct_return = rtype(call_instr.arg1) == RTYPE
        is_struct_return = False
        if il_has_struct_return:
            ret_type = self._types[ref_val(call_instr.arg1)]
            is_struct_return = _type_is_by_copy(ret_type)
            if is_struct_return:
                _assign_register_or_stack(reg_usage, ret_arg_class, is_float=False, by_copy=True)
            if ret_type.align > 4:
                err('win abi cannot pass alignments > 16')
            ret_arg_class.align = max(3, ret_type.align)
            ret_arg_class.size = ret_type.size

        env = self._classify_arguments(reg_usage, ins, earliest, call_idx, arg_classes)

        # We now know which arguments are on the stack and which are in registers, so we can allocate the correct amount
        # of space to stash the stack-located ones into.
        stack_usage = 0
        for arg in arg_classes:
            # stack_usage only accounts for pushes that are for values that don't have enough registers. Large struct
            # copies are alloca'd separately, and then only have (potentially) 8 bytes to add here.
            if arg.style == _APS_INLINE_ON_STACK:
                if arg.align > 4:
                    err('win abi cannot pass alignments > 16')
                stack_usage += 8

            elif arg.style == _APS_COPY_AND_POINTER_ON_STACK:
                stack_usage += 8

        stack_usage = _align_up(stack_usage, 16)

        # Note that here we're logically 'after' the call (due to emitting instructions in reverse order), so we're
        # doing a negative stack allocation to clean up after the call.
        stack_size_ref = get_con(-(stack_usage + _SHADOW_SPACE_SIZE), func)
        emit(self._buf, O.salloc, KL, R, stack_size_ref, R)

        return_pad: Ins | None = None
        if is_struct_return:
            ret_pad_ref = new_tmp('abi.ret_pad', KL, func)
            ret_alloc = O.alloc4 + min(ret_arg_class.align - 2, 2)
            return_pad = Ins(ret_alloc, KL, ret_pad_ref, get_con(ret_arg_class.size, func), R)
            pextra_alloc.append(return_pad)
            reg_usage.rax_returned = True
            emit(self._buf, O.copy, call_instr.cls, call_instr.to, TMP(RAX), R)
        else:
            if il_has_struct_return:
                # In the case that at the IL level, a struct return was specified, but as far as the calling convention
                # is concerned it's not actually by pointer, we need to store the return value into an alloca because
                # subsequent IL will still be treating the function return as a pointer.
                return_copy = Ins(O.alloc8, KL, call_instr.to, get_con(8, func), R)
                pextra_alloc.append(return_copy)
                copy = new_tmp('abi.copy', KL, func)
                emit(self._buf, O.storel, 0, R, copy, call_instr.to)
                emit(self._buf, O.copy, KL, copy, TMP(RAX), R)
                reg_usage.rax_returned = True

            elif _is_integer_type(call_instr.cls):
                # Only a basic type returned from the call, integer.
                emit(self._buf, O.copy, call_instr.cls, call_instr.to, TMP(RAX), R)
                reg_usage.rax_returned = True

            else:
                # Basic type, floating point.
                emit(self._buf, O.copy, call_instr.cls, call_instr.to, TMP(XMM0), R)
                reg_usage.xmm0_returned = True

        # Emit the actual call instruction.
        emit(self._buf, O.call, call_instr.cls, R, call_instr.arg0, CALL(_register_usage_to_call_arg_value(reg_usage)))  # noqa

        if not req(R, env):
            # If there's an env arg to be passed, it gets stashed in RAX.
            emit(self._buf, O.copy, KL, TMP(RAX), env, R)

        if reg_usage.is_varargs_call:
            # Any float arguments need to be duplicated to integer registers. This is required by the calling convention
            # so that dumping to shadow space can be done without a prototype and for varargs.
            for index, intreg in ((0, RCX), (1, RDX), (2, R8), (3, R9)):
                if reg_usage.regs_passed[1][index]:
                    emit(self._buf, O.cast, KL, TMP(intreg), TMP(XMM0 + index), R)

        reg_counter = 0
        if is_struct_return:
            first_reg = _register_for_arg(KL, reg_counter)
            reg_counter += 1
            emit(self._buf, O.copy, KL, first_reg, nn(return_pad).to, R)

        # This is where we actually do the load of values into registers or into stack slots.
        arg_stack_slots = new_tmp('abi.args', KL, func)
        slot_offset = _SHADOW_SPACE_SIZE
        for idx in range(earliest, call_idx):
            instr = ins[idx]
            arg = arg_classes[idx - earliest]
            if arg.style == _APS_REGISTER:
                into = _register_for_arg(arg.cls, reg_counter)
                reg_counter += 1
                if instr.op == O.argc:
                    # A small struct being passed by value: the value in the instruction is a pointer, but it needs to
                    # be loaded into the register without over-reading past arg.size.
                    load_aggregate(self._buf, arg.cls, into, instr.arg1, arg.size, func)
                else:
                    emit(self._buf, O.copy, instr.cls, into, instr.arg0, R)

            elif arg.style == _APS_INLINE_ON_STACK:
                slot = new_tmp('abi.off', KL, func)
                if instr.op == O.argc:
                    # A small struct, so it's not passed by copy, but the instruction is a pointer. So we need to copy
                    # it into the 8-byte stack slot. (Emitted backwards: store, then load.)
                    smalltmp = new_tmp('abi.smalltmp', KL, func)
                    emit(self._buf, O.storel, 0, R, smalltmp, slot)
                    load_aggregate(self._buf, KL, smalltmp, instr.arg1, arg.size, func)
                else:
                    # Stash the value into the 8-byte stack slot using the store matching its class.
                    emit(self._buf, O.storew + instr.cls, 0, R, instr.arg0, slot)

                emit(self._buf, O.add, KL, slot, arg_stack_slots, get_con(slot_offset, func))
                slot_offset += 8

            elif arg.style in (_APS_COPY_AND_POINTER_IN_REGISTER, _APS_COPY_AND_POINTER_ON_STACK):
                # Alloca a space to copy into, and blit the value from the instr to the copied location.
                copy_ref = new_tmp('abi.copy', KL, func)
                copy_alloc = O.alloc4 + min(arg.align - 2, 2)
                arg_copy = Ins(copy_alloc, KL, copy_ref, get_con(arg.size, func), R)
                pextra_alloc.append(arg_copy)
                emit(self._buf, O.blit1, 0, R, INT(arg.size), R)
                emit(self._buf, O.blit0, 0, R, instr.arg1, copy_ref)

                # Now load the pointer into the correct register or stack slot.
                if arg.style == _APS_COPY_AND_POINTER_IN_REGISTER:
                    into = _register_for_arg(arg.cls, reg_counter)
                    reg_counter += 1
                    emit(self._buf, O.copy, KL, into, copy_ref, R)
                else:
                    slot = new_tmp('abi.off', KL, func)
                    emit(self._buf, O.storel, 0, R, copy_ref, slot)
                    emit(self._buf, O.add, KL, slot, arg_stack_slots, get_con(slot_offset, func))
                    slot_offset += 8

            elif arg.style in (_APS_ENV_TAG, _APS_VARARGS_TAG):
                # Nothing to do here, see right before the call for reg dupe.
                pass

            else:
                die('unreachable')

        if stack_usage:
            # The last (first in call order) thing we do is allocate the stack space we're going to fill with
            # temporaries.
            emit(self._buf, O.salloc, KL, arg_stack_slots, get_con(stack_usage + _SHADOW_SPACE_SIZE, func), R)
        else:
            # When there's no usage for temporaries, we can add this into the other alloca, but otherwise emit it
            # separately (not storing into a reference) so that it doesn't get removed later for being useless.
            emit(self._buf, O.salloc, KL, R, get_con(_SHADOW_SPACE_SIZE, func), R)

        return past

    def _lower_block_return(self, func: Fn, block: Blk) -> None:
        jmp_type = block.jmp.type

        if not is_ret(jmp_type) or jmp_type == J.ret0:
            return

        # Save the argument, and set the block to be a void return because once it's lowered it's handled by the
        # register/stack manipulation.
        ret_arg = block.jmp.arg
        block.jmp.type = J.ret0

        reg_usage = _RegisterUsage()

        if jmp_type == J.retc:
            type_ = self._types[func.retty]
            if _type_is_by_copy(type_):
                check(rtype(func.retr) == RTMP)
                emit(self._buf, O.copy, KL, TMP(RAX), func.retr, R)
                emit(self._buf, O.blit1, 0, R, INT(type_.size), R)
                emit(self._buf, O.blit0, 0, R, ret_arg, func.retr)
            else:
                load_aggregate(self._buf, KL, TMP(RAX), ret_arg, type_.size, func)

            reg_usage.rax_returned = True
        else:
            k = jmp_type - J.retw
            if _is_integer_type(k):
                emit(self._buf, O.copy, k, TMP(RAX), ret_arg, R)
                reg_usage.rax_returned = True
            else:
                emit(self._buf, O.copy, k, TMP(XMM0), ret_arg, R)
                reg_usage.xmm0_returned = True

        block.jmp.arg = CALL(_register_usage_to_call_arg_value(reg_usage))

    def _lower_vastart(
            self,
            func: Fn,
            param_reg_usage: _RegisterUsage,
            valist: Ref,
    ) -> None:
        check(func.vararg)
        # In varargs functions:
        # 1. the int registers are already dumped to the shadow stack space;
        # 2. any parameters passed in floating point registers have been duplicated to the integer registers
        # 3. we ensure (later) that for varargs functions we're always using an rbp frame pointer.
        # So, the ... argument is just indexed past rbp by the number of named values that were actually passed.

        offset = new_tmp('abi.vastart', KL, func)
        emit(self._buf, O.storel, 0, R, offset, valist)

        # *8 for sizeof(u64), +16 because the return address and rbp have been pushed by the time we get to the body of
        # the function.
        emit(self._buf, O.add, KL, offset, TMP(RBP), get_con(param_reg_usage.num_named_args_passed * 8 + 16, func))

    def _lower_vaarg(self, func: Fn, vaarg_instr: Ins) -> None:
        # va_list is just a void** on winx64, so load the pointer, then load the argument from that pointer, then
        # increment the pointer to the next arg. (All emitted backwards as usual.)
        inc = new_tmp('abi.vaarg.inc', KL, func)
        ptr = new_tmp('abi.vaarg.ptr', KL, func)
        emit(self._buf, O.storel, 0, R, inc, vaarg_instr.arg0)
        emit(self._buf, O.add, KL, inc, ptr, get_con(8, func))
        emit(self._buf, O.load, vaarg_instr.cls, vaarg_instr.to, ptr, R)
        emit(self._buf, O.load, KL, ptr, vaarg_instr.arg0, R)

    def _lower_args_for_block(
            self,
            func: Fn,
            block: Blk,
            param_reg_usage: _RegisterUsage,
            pextra_alloc: list[Ins],
    ) -> None:
        # Context's backward instruction buffer: zero is empty, and emission predecrements the cursor.
        self._buf.curi = 0

        self._lower_block_return(func, block)

        if block.nins:
            # Work backwards through the instructions, either copying them unchanged, or modifying as necessary.
            idx = block.nins - 1
            while idx >= 0:
                instr = block.ins[idx]
                if instr.op == O.call:
                    idx = self._lower_call(func, block, block.ins, idx, pextra_alloc)

                elif instr.op == O.vastart:
                    self._lower_vastart(func, param_reg_usage, instr.arg0)
                    idx -= 1

                elif instr.op == O.vaarg:
                    self._lower_vaarg(func, instr)
                    idx -= 1

                elif is_arg(instr.op):
                    die('unreachable')

                else:
                    emiti(self._buf, instr)
                    idx -= 1

        # This is the start block, which is processed last. Add any allocas that other blocks needed.
        if block is func.start:
            for ea in reversed(pextra_alloc):
                emiti(self._buf, ea)

        idup(block, self._buf.get_ins())

    def _lower_func_parameters(self, func: Fn) -> _RegisterUsage:
        """Copy from registers/stack into values."""

        start_block = nn(func.start)
        end_of_params = _find_end_of_func_parameters(start_block)

        num_params = end_of_params
        arg_classes = [_ArgClass() for _ in range(num_params)]

        # Context's backward instruction buffer: zero is empty, and emission predecrements the cursor.
        self._buf.curi = 0

        reg_counter = 0
        reg_usage = _RegisterUsage()
        if func.retty >= 0:
            by_copy = _type_is_by_copy(self._types[func.retty])
            if by_copy:
                arg_ret = _ArgClass()
                _assign_register_or_stack(reg_usage, arg_ret, is_float=False, by_copy=by_copy)
                ret_ref = new_tmp('abi.ret', KL, func)
                emit(self._buf, O.copy, KL, ret_ref, TMP(RCX), R)
                func.retr = ret_ref
                reg_counter += 1

        env = self._classify_arguments(reg_usage, start_block.ins, 0, end_of_params, arg_classes)
        func.reg = amd64_winabi_argregs(CALL(_register_usage_to_call_arg_value(reg_usage)), None)

        # Copy from the registers or stack slots into the named parameters.
        slot_offset = _SHADOW_SPACE_SIZE // 4 + 4
        for idx in range(end_of_params):
            instr = start_block.ins[idx]
            arg = arg_classes[idx]
            if arg.style == _APS_REGISTER:
                from_ = _register_for_arg(arg.cls, reg_counter)
                reg_counter += 1

                # If it's a struct at the IL level, we need to copy the register into an alloca so we have something
                # to point at (same for InlineOnStack).
                if instr.op == O.parc:
                    arg.ref = new_tmp('abi', KL, func)
                    emit(self._buf, O.storel, 0, R, arg.ref, instr.to)
                    emit(self._buf, O.copy, KL, arg.ref, from_, R)
                    emit(self._buf, O.alloc8, KL, instr.to, get_con(8, func), R)
                else:
                    emit(self._buf, O.copy, instr.cls, instr.to, from_, R)

            elif arg.style == _APS_INLINE_ON_STACK:
                if instr.op == O.parc:
                    arg.ref = new_tmp('abi', KL, func)
                    emit(self._buf, O.storel, 0, R, arg.ref, instr.to)
                    emit(self._buf, O.load, KL, arg.ref, SLOT(-slot_offset), R)
                    emit(self._buf, O.alloc8, KL, instr.to, get_con(8, func), R)
                else:
                    emit(self._buf, O.load, instr.cls, instr.to, SLOT(-slot_offset), R)

                slot_offset += 2

            elif arg.style == _APS_COPY_AND_POINTER_ON_STACK:
                emit(self._buf, O.load, KL, instr.to, SLOT(-slot_offset), R)
                slot_offset += 2

            elif arg.style == _APS_COPY_AND_POINTER_IN_REGISTER:
                # Because this has to be a copy (that we own), it is sufficient to just copy the register to the target.
                from_ = _register_for_arg(KL, reg_counter)
                reg_counter += 1
                emit(self._buf, O.copy, KL, instr.to, from_, R)

            elif arg.style == _APS_ENV_TAG:
                pass

            else:
                die('unreachable')

        # If there was an `env`, it was passed in RAX, so copy it into the env ref.
        if not req(R, env):
            emit(self._buf, O.copy, KL, env, TMP(RAX), R)

        num_created = -self._buf.curi
        start_block.ins = (
            [self._buf.insb[self._buf.curi + k].copy() for k in range(num_created)] + start_block.ins[end_of_params:]
        )

        return reg_usage

    def amd64_winabi_abi(self, func: Fn) -> bool:
        """
        Lower generic instructions into the specific details of how arguments are passed and parameters are interpreted
        for win x64. Reference: https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention
        """

        # The first thing to do is lower incoming parameters to this function.
        param_reg_usage = self._lower_func_parameters(func)

        # Walk all blocks, rewriting returns, calls, and varargs handling into their win x64 specific versions. Skip
        # over the entry block, and do it at the end so that our later modifications can add allocations to the start
        # block.
        extra_alloc: list[Ins] = []
        b = nn(func.start).link
        while b is not None:
            self._lower_args_for_block(func, b, param_reg_usage, extra_alloc)
            b = b.link

        self._lower_args_for_block(func, nn(func.start), param_reg_usage, extra_alloc)

        if self._dumper is not None and self._dumper.flags.abi:
            self._dumper.print_fn(func, '\n> After ABI lowering:\n')
        return False


def amd64_winabi_abi(
        func: Fn,
        buf: InsBuf,
        types: ta.Sequence[Typ],
        target: Target,
        dumper: IrDumper | None = None,
) -> bool:
    del target
    return _Amd64WinabiAbi(buf, types, dumper=dumper).amd64_winabi_abi(func)
