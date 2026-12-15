"""
Bytecode -> MIR in eager-localsplus mode, for rote (paal.rote.compiler).

Every local and operand-stack slot lives in `frame->localsplus`: each instruction loads its inputs from fixed
localsplus slots, runs its lowering, and stores its outputs back. `rote` sits ahead of this walk through `site_hook`,
lowering adaptive families and its own plain instructions while everything else - and every site's unspecialized
fallback - falls through here.

GC safety (PEP 703): before each Python-running leaf call (`may_error`) and at every instruction boundary,
`frame->stackpointer` is synced to the live operand depth so the collector sees exactly the live stackrefs in
localsplus (`cpy.passes` then drops boundary stores nothing can observe). On an error exit the inputs stay live at
full depth so frame teardown or the landing pad closes them.
"""
import itertools
import opcode
import sys
import typing as ta

from .. import _rt
from ..bytecode.decoding import Block
from ..bytecode.decoding import DecodedCode
from ..bytecode.decoding import DecodedInstr
from ..bytecode.decoding import HandlerInfo
from ..bytecode.decoding import UnsupportedError
from ..cpy.builder import FrameFunctionBuilder
from ..cpy.conventions import DEOPT_SENTINEL as _DEOPT_SENTINEL
from ..cpy.conventions import ERROR_LABEL as _ERROR_LABEL
from ..cpy.conventions import ERROR_RAW_LABEL as _ERROR_RAW_LABEL
from ..cpy.conventions import PERIODIC_EVERY as _PERIODIC_EVERY
from ..cpy.layout import object_layout
from ..mir import Function
from ..mir import Ty
from ..mir.nodes import Const
from ..mir.nodes import Temp
from ..mir.nodes import Value
from ..opinfo import Slot
from ..opinfo import eval_size
from ..opinfo import slot_name
from ..opinfo import slot_size_expr
from ..opinfo.intrinsics import AsObjectBorrow
from ..opinfo.intrinsics import AsObjectSteal
from ..opinfo.intrinsics import BoolFromInt
from ..opinfo.intrinsics import Borrow
from ..opinfo.intrinsics import BuildContainer
from ..opinfo.intrinsics import CallFunctionEx
from ..opinfo.intrinsics import CheckLocalBound
from ..opinfo.intrinsics import CleanupThrow
from ..opinfo.intrinsics import Close
from ..opinfo.intrinsics import CompareOp
from ..opinfo.intrinsics import DoCall
from ..opinfo.intrinsics import DoCallKw
from ..opinfo.intrinsics import Dup
from ..opinfo.intrinsics import EndAsyncFor
from ..opinfo.intrinsics import EndSend
from ..opinfo.intrinsics import Frame
from ..opinfo.intrinsics import GetIter
from ..opinfo.intrinsics import Identity
from ..opinfo.intrinsics import Intrinsic
from ..opinfo.intrinsics import IsFalse
from ..opinfo.intrinsics import IsNone
from ..opinfo.intrinsics import IsNotNone
from ..opinfo.intrinsics import IsNull
from ..opinfo.intrinsics import IsTrue
from ..opinfo.intrinsics import LeafCall
from ..opinfo.intrinsics import LeafCallInt
from ..opinfo.intrinsics import LeafCallTable
from ..opinfo.intrinsics import LoadLocal
from ..opinfo.intrinsics import LoadSpecial
from ..opinfo.intrinsics import New
from ..opinfo.intrinsics import Null
from ..opinfo.intrinsics import Oparg
from ..opinfo.intrinsics import OpargExpr
from ..opinfo.intrinsics import OpargHi
from ..opinfo.intrinsics import OpargLo
from ..opinfo.intrinsics import Operand
from ..opinfo.intrinsics import PushExcInfo
from ..opinfo.intrinsics import Ref
from ..opinfo.intrinsics import SetFunctionAttribute
from ..opinfo.intrinsics import Steal
from ..opinfo.intrinsics import StoreLocal
from ..opinfo.intrinsics import SwapOp
from ..opinfo.intrinsics import Tstate
from ..opinfo.intrinsics import UnpackSequence
from ..opinfo.intrinsics import WithExceptStart
from ..opinfo.intrinsics import XClose
from ..utils import check
from ..utils import dataclasses as dc


##


Env: ta.TypeAlias = dict[str, Value]

# rote's per-instruction hook: (the lowering, the instruction) -> what it lowered it to, or None to fall through here
SiteHook: ta.TypeAlias = ta.Callable[['_Lowering', DecodedInstr], 'Env | None']


class _PadKey(ta.NamedTuple):
    """What makes two exception landing pads interchangeable: one pad serves every site with the same key."""

    handler_target: int
    handler_level: int
    handler_lasti: bool
    fault_depth: int
    # the faulting instruction's offset - only distinguishes pads whose handler pushes `lasti`
    offset: int
    # record this frame in the traceback on the way in (an error raised here) - not for a re-raise
    traceback: bool
    # the `lasti` to push is what frame->instr_ptr says, not this site's offset (a RERAISE that restored it)
    restored: bool = False


@dc.dataclass(frozen=True, slots=True)
class _PadSpec:
    """A landing pad to emit after all blocks: unwind from fault_depth to the handler, push the exception, jump."""

    label: str
    handler: HandlerInfo
    fault_depth: int
    offset: int
    traceback: bool
    restored: bool = False


# sys._is_immortal (3.15): is the object immortal now - and so for good
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)

# stackref-primitive intrinsic type -> the FrameFunctionBuilder method emitting it as a runtime op (paal/cpy/ops.py)
_SR_OPS: dict[type[Intrinsic], str] = {
    Borrow: 'sr_borrow',
    Dup: 'sr_dup',
    New: 'sr_new',
    Steal: 'sr_steal',
    AsObjectBorrow: 'sr_as_obj_borrow',
    AsObjectSteal: 'sr_as_obj_steal',
    IsNull: 'sr_is_null',
    IsFalse: 'sr_is_false',
    IsTrue: 'sr_is_true',
    IsNone: 'sr_is_none',
    IsNotNone: 'sr_is_not_none',
    Close: 'sr_close',
    XClose: 'sr_xclose',
}

# ops that call arbitrary Python and are followed by the post-call debugger/breaker check (docs/41, 72)
_CALLS_PYTHON = frozenset({
    'CALL',
    'CALL_KW',
    'CALL_FUNCTION_EX',
    'WITH_EXCEPT_START',
})

_OBJ = object_layout()
_PY_TRUE_ADDR = id(True)
_PY_FALSE_ADDR = id(False)
_YIELD_TAG, _YIELD_FROM_TAG = _rt.get_yield_tags()
_UNUSED_SLOT = 'unused'
_OB_TYPE_OFFSET = _rt.get_type_layout()['ob_type_offset']
_COMMON_CONSTANTS: tuple[object, ...] = tuple(opcode._common_constants)  # type: ignore[attr-defined]  # noqa: SLF001
_CO_CORO_OR_ITER_CORO = 0x180


class _Lowering:
    def __init__(
            self,
            decoded: DecodedCode,
            *,
            nlocalsplus: int,
            helpers: dict[str, int],
            name: str,
            consts: tuple[object, ...] | None = None,
            names: tuple[str, ...] | None = None,
            co_flags: int = 0,
            notes: dict[int, str] | None = None,
            header: str | None = None,
            site_hook: SiteHook | None = None,
            deopt_at: frozenset[int] | None = None,
    ) -> None:
        super().__init__()

        self._site_hook = site_hook
        self._notes = notes
        self._header = header
        self._decoded = decoded
        self._nlp = nlocalsplus
        self._h = helpers
        self._consts = consts
        self._names = names
        self._co_flags = co_flags

        # CLEANUP_THROW is the handler of an exception thrown into a suspended `yield from`, which only a throw() or
        # close() - the interpreter's - reaches (docs/61): bail out to ceval there.
        self._deopt_at = (deopt_at or frozenset()) | frozenset(
            i.offset for i in decoded.instrs if i.opinfo.name == 'CLEANUP_THROW')

        by_offset = sorted(decoded.instrs, key=lambda i: i.offset)
        self._next_offset = {a.offset: b.resume_offset for a, b in itertools.pairwise(by_offset)}

        self._b = FrameFunctionBuilder(name)
        if notes is not None:
            self._b.fn.meta['comments'] = True

        self._k = 0
        self._frame = self._b.param('frame')
        self._tstate = self._b.param('tstate')
        self._lp: Temp = Temp('lp')  # set in run()
        self._entry_ivers: Value | None = None
        self._periodic_countdown: Temp | None = None
        self._send_scratch: Temp | None = None

        self._pads: dict[_PadKey, str] = {}
        self._pad_specs: list[_PadSpec] = []

    # helpers

    def _fnptr(self, addr: int) -> Temp:
        return self._b.copy(addr)

    def _pinned_const(self, obj: ta.Any) -> Const:
        return self._b.sr_pinned(id(obj), immortal=_is_immortal(obj))

    def _slot_addr(self, index: int) -> Temp:
        return self._b.add(self._lp, index * 8)

    def _sync_sp(self, depth: int) -> None:
        self._b.set_stacktop(self._nlp + depth)

    def _set_instr_ptr(self, instr: DecodedInstr) -> None:
        self._b.set_instr_ptr(instr.offset)

    def _new_cont(self, *, cold: bool = False) -> str:
        self._k += 1
        label = f'k{self._k}'
        if cold or self._b.cur_cold:
            self._b.mark_cold(label)
        return label

    def _borrow_obj(self, ref: Value) -> Value:
        return self._b.sr_as_obj_borrow(ref)

    def _py_type(self, obj_o: Value) -> Value:
        return self._b.load(self._b.add(obj_o, _OB_TYPE_OFFSET), ty=Ty.L)

    @staticmethod
    def _oparg(expr: OpargExpr, instr: DecodedInstr) -> int:
        if isinstance(expr, Oparg):
            return instr.oparg

        if isinstance(expr, OpargHi):
            return instr.oparg >> 4

        if isinstance(expr, OpargLo):
            return instr.oparg & 15

        raise TypeError(expr)

    def _operand(self, op: Operand, env: Env, instr: DecodedInstr) -> tuple[Ty, Value]:
        if isinstance(op, Ref):
            return (Ty.L, env[op.name])

        if isinstance(op, Frame):
            return (Ty.L, self._frame)

        if isinstance(op, Tstate):
            return (Ty.L, self._tstate)

        if isinstance(op, OpargExpr):
            return (Ty.W, Const(self._oparg(op, instr)))

        raise TypeError(op)

    @staticmethod
    def _slot_extent(slot: Slot, instr: DecodedInstr) -> int:
        return eval_size(slot_size_expr(slot), instr.oparg)

    # the work

    def run(self) -> Function:
        self._b.block('start')
        if self._header is not None:
            self._b.comment(self._header)

        self._lp = self._b.localsplus()
        self._b.fn.meta['localsplus'] = self._lp
        self._b.fn.meta['nlocalsplus'] = self._nlp

        if any(i.opinfo.name in _CALLS_PYTHON or i.opinfo.name == 'JUMP_BACKWARD' for i in self._decoded.instrs):
            self._entry_ivers = self._b.and_(
                self._b.load(self._b.add(self._tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed'),
                ~_OBJ.eval_events_mask)

        if any(i.opinfo.name == 'JUMP_BACKWARD' for i in self._decoded.instrs):
            resumed = any(i.opinfo.control == 'yield' for i in self._decoded.instrs)
            self._periodic_countdown = self._b.alloc8(8)
            self._b.store(_PERIODIC_EVERY if resumed else 1, self._periodic_countdown, ty=Ty.L)

        if any(i.opinfo.name == 'SEND' for i in self._decoded.instrs):
            self._send_scratch = self._b.alloc8(8)

        self._enter()

        loop_ranges = [
            (i.target, i.offset)
            for i in self._decoded.instrs
            if i.target is not None
            and i.target <= i.offset
        ]
        for block in self._decoded.blocks:
            self._b.in_loop = any(lo <= block.offset <= hi for lo, hi in loop_ranges)
            self._block(block)

        self._b.in_loop = False

        for spec in self._pad_specs:
            self._emit_pad(spec)

        self._b.block(_ERROR_LABEL, cold=True)
        self._emit_traceback_here()
        self._b.jmp(_ERROR_RAW_LABEL)
        self._b.block(_ERROR_RAW_LABEL, cold=True)
        self._b.ret(0)
        return self._b.fn

    def _enter(self) -> None:
        resumes = sorted(
            (block.instrs[-1].offset + _OBJ.codeunit_size, block.successors[0])
            for block in self._decoded.blocks
            if block.instrs[-1].opinfo.control == 'yield'
        )
        if not resumes:
            self._b.jmp(self._decoded.entry_label)
            return

        ip = self._b.load(self._b.add(self._frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
        at = self._b.sub(ip, self._b.bytecode)
        for offset, label in [*resumes, (self._decoded.instrs[0].resume_offset, self._decoded.entry_label)]:
            other = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', at, offset, ty=Ty.W), label, other)
            self._b.block(other)

        self._b.ret(_DEOPT_SENTINEL)

    def _block(self, block: Block) -> None:
        self._b.block(block.label)

        if self._deopt_at:
            for i, instr in enumerate(block.instrs):
                if instr.offset in self._deopt_at:
                    for prefix in block.instrs[:i]:
                        self._note(prefix)
                        self._instr(prefix)

                    self._emit_deopt_to_ceval(instr)
                    return

        last = block.instrs[-1]
        if last.opinfo.control == 'yield':
            for instr in block.instrs[:-1]:
                self._note(instr)
                self._instr(instr)

            self._note(last)
            if last.opinfo.name == 'YIELD_VALUE':
                self._lower_yield(last)
            else:
                self._emit_deopt_to_ceval(last)  # RETURN_GENERATOR: the interpreter makes the generator

            return

        if last.opinfo.control in ('for_iter', 'reraise', 'raise', 'send'):
            for instr in block.instrs[:-1]:
                self._note(instr)
                self._instr(instr)

            self._note(last)
            if last.opinfo.control == 'for_iter':
                self._lower_for_iter(last, block.successors)

            elif last.opinfo.control == 'send':
                self._lower_send(last, block.successors)

            elif last.opinfo.control == 'reraise':
                self._lower_reraise(last)

            else:
                self._lower_raise(last)

            return

        env: Env = {}
        for instr in block.instrs:
            self._note(instr)
            env = self._instr(instr)

        self._terminate(last, env, block.successors)

    def _note(self, instr: DecodedInstr) -> None:
        if self._notes is not None:
            self._b.comment(self._notes.get(instr.offset, f'{instr.offset} {instr.opinfo.name}'))

    def _instr(self, instr: DecodedInstr) -> Env:
        oi = instr.opinfo

        if self._site_hook is not None and (hooked := self._site_hook(self, instr)) is not None:
            return hooked

        if oi.name == 'FORMAT_SIMPLE':
            return self._lower_format_simple(instr)

        if oi.name == 'LOAD_ATTR' and (instr.oparg & 1) and self._names is not None:
            return self._lower_load_method(instr, self._names[instr.oparg >> 1])

        if oi.name == 'LOAD_CONST' and self._consts is not None:
            self._b.store(
                self._pinned_const(self._consts[instr.oparg]),
                self._slot_addr(self._nlp + instr.stack_depth),
                ty=Ty.L,
            )
            self._sync_sp(instr.stack_depth + 1)
            return {}

        if oi.name == 'LOAD_COMMON_CONSTANT':
            self._b.store(
                self._pinned_const(_COMMON_CONSTANTS[instr.oparg]),
                self._slot_addr(self._nlp + instr.stack_depth),
                ty=Ty.L,
            )
            self._sync_sp(instr.stack_depth + 1)
            return {}

        if any(isinstance(i, GetIter) for i in oi.recipe):
            return self._lower_get_iter(instr)

        if any(isinstance(i, DoCall) for i in oi.recipe):
            return self._lower_call(instr)

        if any(isinstance(i, DoCallKw) for i in oi.recipe):
            return self._lower_call(instr, kw=True)

        if any(isinstance(i, CallFunctionEx) for i in oi.recipe):
            return self._lower_call_function_ex(instr)

        build = next((i for i in oi.recipe if isinstance(i, BuildContainer)), None)
        if build is not None:
            return self._lower_build(instr, build)

        cmp_marker = next((i for i in oi.recipe if isinstance(i, CompareOp)), None)
        if cmp_marker is not None:
            return self._lower_compare(instr, cmp_marker)

        swap = next((i for i in oi.recipe if isinstance(i, SwapOp)), None)
        if swap is not None:
            return self._lower_swap(instr, swap)

        if any(isinstance(i, PushExcInfo) for i in oi.recipe):
            return self._lower_push_exc_info(instr)

        if any(isinstance(i, LoadSpecial) for i in oi.recipe):
            return self._lower_load_special(instr)

        if any(isinstance(i, WithExceptStart) for i in oi.recipe):
            return self._lower_with_except_start(instr)

        if any(isinstance(i, UnpackSequence) for i in oi.recipe):
            return self._lower_unpack(instr)

        if any(isinstance(i, SetFunctionAttribute) for i in oi.recipe):
            return self._lower_set_function_attribute(instr)

        if any(isinstance(i, EndSend) for i in oi.recipe):
            return self._lower_end_send(instr)

        if oi.name == 'LOAD_DEREF':
            return self._lower_load_deref(instr)

        if any(isinstance(i, EndAsyncFor) for i in oi.recipe):
            return self._lower_end_async_for(instr)

        if any(isinstance(i, CleanupThrow) for i in oi.recipe):
            raise UnsupportedError('unsupported_op', f'CLEANUP_THROW at {instr.offset} outside its deopt')

        return self._lower_generic(instr)

    # generators and coroutines

    def _lower_yield(self, instr: DecodedInstr) -> None:
        if instr.oparg not in (0, 1):
            raise UnsupportedError('unsupported_op', f'YIELD_VALUE {instr.oparg} at {instr.offset}')
        depth = instr.stack_depth
        value = self._b.sr_as_obj_steal(self._b.load(self._slot_addr(self._nlp + depth - 1), ty=Ty.L))
        self._sync_sp(depth - 1)
        self._b.set_instr_ptr(instr.offset + _OBJ.codeunit_size)
        self._b.ret(self._b.or_(value, _YIELD_TAG | (_YIELD_FROM_TAG if instr.oparg else 0)))

    def _lower_get_iter(self, instr: DecodedInstr) -> Env:
        depth = instr.stack_depth
        base = self._nlp + depth - 1
        iterable = self._b.load(self._slot_addr(base), ty=Ty.L)
        self._b.store(self._b.sr_null(), self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth - 1)
        self._set_instr_ptr(instr)
        eff_oparg = (2 if (self._co_flags & _CO_CORO_OR_ITER_CORO) else 3) if instr.oparg == 1 else instr.oparg
        idx_slot = self._slot_addr(base + 1)
        self._b.store(self._b.sr_null(), idx_slot, ty=Ty.L)
        res_sr = check.not_none(self._b.call(
            self._fnptr(self._h['paal_get_iter']),
            [(Ty.L, iterable), (Ty.L, idx_slot), (Ty.W, Const(eff_oparg))],
            ty=Ty.L,
        ))
        ok = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', res_sr, _OBJ.stackref_error, ty=Ty.W), self._error_dest(instr, depth - 1), ok)
        self._b.block(ok)
        self._b.store(res_sr, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth + 1)
        return {}

    def _lower_send(self, instr: DecodedInstr, successors: tuple[str, ...]) -> None:
        finished, yielded = successors
        depth = instr.stack_depth
        receiver = self._b.load(self._slot_addr(self._nlp + depth - 3), ty=Ty.L)
        idx_slot = self._slot_addr(self._nlp + depth - 2)
        v = self._borrow_obj(self._b.load(self._slot_addr(self._nlp + depth - 1), ty=Ty.L))
        self._sync_sp(depth)
        self._set_instr_ptr(instr)
        out = check.not_none(self._send_scratch)
        how = check.not_none(self._b.call(
            self._fnptr(self._h['paal_send']),
            [
                (Ty.L, self._tstate),
                (Ty.L, self._frame),
                (Ty.L, receiver),
                (Ty.L, idx_slot),
                (Ty.L, v),
                (Ty.L, out),
            ],
            ty=Ty.W,
        ))
        ok = self._new_cont()
        self._b.jnz(self._b.cmp('csltw', how, 0, ty=Ty.W), self._error_dest(instr, depth), ok)
        self._b.block(ok)
        self._close_slot(self._nlp + depth - 1, 'paal_sr_close')
        self._b.store(self._b.sr_steal(self._b.load(out, ty=Ty.L)), self._slot_addr(self._nlp + depth - 1), ty=Ty.L)
        self._b.jnz(how, finished, yielded)

    def _lower_end_send(self, instr: DecodedInstr) -> Env:
        depth = instr.stack_depth
        low = self._slot_addr(self._nlp + depth - 3)
        receiver = self._b.load(low, ty=Ty.L)
        idx = self._b.load(self._slot_addr(self._nlp + depth - 2), ty=Ty.L)
        self._b.store(self._b.load(self._slot_addr(self._nlp + depth - 1), ty=Ty.L), low, ty=Ty.L)
        self._sync_sp(depth - 2)
        self._b.sr_close(receiver)
        self._b.sr_xclose(idx)
        return {}

    def _lower_end_async_for(self, instr: DecodedInstr) -> Env:
        depth = instr.stack_depth
        exc = self._borrow_obj(self._b.load(self._slot_addr(self._nlp + depth - 1), ty=Ty.L))
        self._sync_sp(depth)
        self._set_instr_ptr(instr)
        ended = check.not_none(self._b.call(
            self._fnptr(self._h['paal_end_async_for']), [(Ty.L, self._tstate), (Ty.L, exc)], ty=Ty.W))
        done = self._new_cont()
        self._b.jnz(ended, done, self._error_dest(instr, depth, traceback=False))
        self._b.block(done)
        self._close_slot(self._nlp + depth - 1, 'paal_sr_close')
        self._close_slot(self._nlp + depth - 2, 'paal_sr_close')
        self._sync_sp(depth - 2)
        return {}

    # bespoke instructions

    def _lower_load_deref(self, instr: DecodedInstr) -> Env:
        depth = instr.stack_depth
        out = self._slot_addr(self._nlp + depth)
        cell = self._borrow_obj(self._b.load(self._slot_addr(instr.oparg), ty=Ty.L))
        ref_addr = self._b.add(cell, _OBJ.cell_ref_offset)
        value = self._b.load(ref_addr, ty=Ty.L)
        bound = self._new_cont()
        got = self._new_cont()
        slow = self._new_cont(cold=True)
        done = self._new_cont()
        self._b.jnz_nonnull(value, bound, slow)
        self._b.block(bound)
        ref = self._b.sr_try_new_compare(ref_addr, value)
        self._b.jnz_nonnull(ref, got, slow)
        self._b.block(got)
        self._b.store(ref, out, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(slow)
        self._sync_sp(depth)
        self._set_instr_ptr(instr)
        obj = check.not_none(self._b.call(
            self._fnptr(self._h['paal_load_deref']),
            [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.W, Const(instr.oparg))], ty=Ty.L))
        ok = self._new_cont()
        self._b.jnz_nonnull(obj, ok, self._error_dest(instr, depth))
        self._b.block(ok)
        self._b.store(self._b.sr_steal(obj), out, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(done)
        self._sync_sp(depth + 1)
        return {}

    def _lower_load_method(self, instr: DecodedInstr, name: str) -> Env:
        depth = instr.stack_depth
        base = self._nlp + depth - 1
        owner = self._b.load(self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth - 1)
        self._set_instr_ptr(instr)
        attr = check.not_none(self._b.call(
            self._fnptr(self._h['_Py_LoadAttr_StackRefSteal']),
            [(Ty.L, self._tstate), (Ty.L, owner), (Ty.L, Const(id(name))), (Ty.L, self._slot_addr(base + 1))],
            ty=Ty.L,
        ))
        ok = self._new_cont()
        self._b.jnz(self._b.cmp('cnel', attr, _OBJ.stackref_null, ty=Ty.W), ok, self._error_dest(instr, depth - 1))
        self._b.block(ok)
        self._b.store(attr, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth + 1)
        return {}

    def _lower_format_simple(self, instr: DecodedInstr) -> Env:
        depth = instr.stack_depth
        value = self._b.load(self._slot_addr(self._nlp + depth - 1), ty=Ty.L)
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        is_str = self._new_cont()
        tp = self._py_type(self._borrow_obj(value))
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.unicode_type_addr, ty=Ty.W), is_str, generic)
        self._b.block(is_str)
        self._b.jmp(after)
        self._b.block(generic)
        self._lower_generic(instr)
        self._b.jmp(after)
        self._b.block(after)
        self._sync_sp(depth)
        return {}

    def _lower_call(self, instr: DecodedInstr, *, kw: bool = False) -> Env:
        oparg = instr.oparg
        n_in = 2 + oparg + (1 if kw else 0)
        base = self._nlp + instr.stack_depth - n_in

        self._sync_sp(instr.stack_depth)
        self._set_instr_ptr(instr)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_call_kw_py' if kw else 'paal_call_py']),
            [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.L, self._slot_addr(base)), (Ty.W, Const(oparg))],
            ty=Ty.L,
        ))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, instr.stack_depth - n_in))
        self._b.block(cont)
        res = self._b.sr_steal(res_o)
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        self._post_call_monitoring_check(instr, instr.stack_depth - n_in + 1)
        return {'res': res}

    def _lower_call_function_ex(self, instr: DecodedInstr) -> Env:
        n_in = 4
        base = self._nlp + instr.stack_depth - n_in

        self._sync_sp(instr.stack_depth)
        self._set_instr_ptr(instr)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_call_function_ex']),
            [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.L, self._slot_addr(base))],
            ty=Ty.L,
        ))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, instr.stack_depth))
        self._b.block(cont)

        res = self._b.sr_steal(res_o)
        self._close_slot(base, 'paal_sr_close')
        self._close_slot(base + 1, 'paal_sr_xclose')
        self._close_slot(base + 2, 'paal_sr_close')
        self._close_slot(base + 3, 'paal_sr_xclose')

        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        self._post_call_monitoring_check(instr, instr.stack_depth - n_in + 1)
        return {'result': res}

    def _post_call_monitoring_check(self, instr: DecodedInstr, depth_after: int) -> None:
        if self._entry_ivers is None:
            return
        nxt = self._next_offset.get(instr.offset)
        if nxt is None:
            return
        breaker = self._b.load(self._b.add(self._tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
        slow = self._new_cont(cold=True)
        pending = self._new_cont(cold=True)
        checked = self._new_cont(cold=True)
        deopt = self._new_cont(cold=True)
        cont = self._new_cont()
        self._b.jnz(self._b.cmp('cnel', breaker, self._entry_ivers, ty=Ty.W), slow, cont)
        self._b.block(slow)
        ver = self._b.and_(breaker, ~_OBJ.eval_events_mask)
        self._b.jnz(self._b.cmp('cnel', ver, self._entry_ivers, ty=Ty.W), deopt, pending)
        self._b.block(pending)
        self._sync_sp(depth_after)
        self._set_instr_ptr(instr)
        res = check.not_none(self._b.call(
            self._fnptr(self._h['paal_check_pending']), [(Ty.L, self._tstate)], ty=Ty.L))
        self._b.jnz_nonnull(res, checked, self._error_dest(instr, depth_after))
        self._b.block(checked)
        self._b.jnz(self._b.cmp('ceql', res, 2, ty=Ty.W), deopt, cont)
        self._b.block(deopt)
        self._b.set_stacktop(self._nlp + depth_after)
        self._b.set_instr_ptr(nxt)
        self._b.ret(_DEOPT_SENTINEL)
        self._b.fn.meta.setdefault('forward_joins', set()).add(cont)
        self._b.block(cont)

    def _close_slot(self, index: int, shim: str) -> None:
        ref = self._b.load(self._slot_addr(index), ty=Ty.L)
        self._b.store(self._b.sr_null(), self._slot_addr(index), ty=Ty.L)
        if shim == 'paal_sr_xclose':
            self._b.sr_xclose(ref)
        else:
            self._b.sr_close(ref)

    def _close_slots_cold(self, first: Value, n: int) -> None:
        if n > 0:
            self._b.call(self._fnptr(self._h['paal_close_slots']), [(Ty.L, first), (Ty.L, Const(n))], ty=None)

    def _emit_traceback_here(self) -> None:
        self._b.call(
            self._fnptr(self._h['paal_traceback_here']), [(Ty.L, self._tstate), (Ty.L, self._frame)], ty=None)

    def _error_dest(
            self,
            instr: DecodedInstr,
            fault_depth: int,
            *,
            traceback: bool = True,
            restored: bool = False,
    ) -> str:
        h = instr.handler
        if h is None:
            return _ERROR_LABEL if traceback else _ERROR_RAW_LABEL
        restored = restored and h.lasti
        offset = -1 if restored else instr.offset
        key = _PadKey(h.target, h.level, h.lasti, fault_depth, offset, traceback, restored)
        label = self._pads.get(key)
        if label is None:
            label = f'xpad{len(self._pads)}'
            self._pads[key] = label
            self._pad_specs.append(_PadSpec(label, h, fault_depth, offset, traceback, restored))

        return label

    def _emit_pad(self, spec: _PadSpec) -> None:
        label, handler, fault_depth, offset = spec.label, spec.handler, spec.fault_depth, spec.offset
        self._b.block(label, cold=True)
        if spec.traceback:
            self._emit_traceback_here()
        exc = check.not_none(self._b.call(
            self._fnptr(self._h['PyErr_GetRaisedException']), [(Ty.L, self._tstate)], ty=Ty.L,
        ))
        self._close_slots_cold(self._slot_addr(self._nlp + handler.level), fault_depth - handler.level)
        slot = handler.level
        if handler.lasti and spec.restored:
            ip = self._b.load(self._b.add(self._frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
            index = self._b.div(self._b.sub(ip, self._b.bytecode), _OBJ.codeunit_size)
            self._b.store(
                self._b.add(self._b.mul(index, _OBJ.stackref_int_scale), _OBJ.stackref_int_tag),
                self._slot_addr(self._nlp + slot), ty=Ty.L)
            slot += 1

        elif handler.lasti:
            self._b.store(
                Const(_OBJ.tag_int(offset // _OBJ.codeunit_size)), self._slot_addr(self._nlp + slot), ty=Ty.L)
            slot += 1

        exc_ref = self._b.sr_steal(exc)
        self._b.store(exc_ref, self._slot_addr(self._nlp + slot), ty=Ty.L)
        self._sync_sp(slot + 1)
        self._b.jmp(f'bb{handler.target}')

    def _lower_reraise(self, instr: DecodedInstr) -> None:
        if instr.oparg not in (0, 1, 2):
            raise UnsupportedError('reraise_oparg', f'RERAISE {instr.oparg} unsupported')
        n_in = instr.opinfo.pops(instr.oparg)
        base = self._nlp + instr.stack_depth - n_in
        if instr.oparg:
            lasti_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
            index = self._b.sar(lasti_ref, _OBJ.stackref_int_shift)
            ip = self._b.add(self._b.bytecode, self._b.mul(index, _OBJ.codeunit_size))
            self._b.store(ip, self._b.add(self._frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)

        exc_ref = self._b.load(self._slot_addr(base + instr.oparg), ty=Ty.L)
        exc_o = self._b.sr_as_obj_steal(exc_ref)
        self._b.call(self._fnptr(self._h['PyErr_SetRaisedException']), [(Ty.L, exc_o)], ty=None)
        depth_after = instr.stack_depth - n_in + instr.opinfo.pushes(instr.oparg)
        self._sync_sp(depth_after)
        self._b.jmp(self._error_dest(instr, depth_after, traceback=False, restored=bool(instr.oparg)))

    def _lower_raise(self, instr: DecodedInstr) -> None:
        oparg = instr.oparg
        if oparg > 2:
            raise UnsupportedError('raise_oparg', f'RAISE_VARARGS {oparg} unsupported')
        base = self._nlp + instr.stack_depth - oparg

        def steal(slot: int) -> Value:
            ref = self._b.load(self._slot_addr(slot), ty=Ty.L)
            return self._b.sr_as_obj_steal(ref)

        exc: Value = steal(base) if oparg >= 1 else Const(0)
        cause: Value = steal(base + 1) if oparg == 2 else Const(0)
        depth_after = instr.stack_depth - oparg
        self._sync_sp(depth_after)
        self._set_instr_ptr(instr)
        self._b.call(
            self._fnptr(self._h['paal_raise']),
            [(Ty.L, self._tstate), (Ty.L, exc), (Ty.L, cause)],
            ty=Ty.W,
        )
        self._b.jmp(self._error_dest(instr, depth_after, traceback=oparg != 0))

    def _lower_build(self, instr: DecodedInstr, build: BuildContainer) -> Env:
        oparg = instr.oparg
        n_in = instr.opinfo.pops(oparg)
        base = self._nlp + instr.stack_depth - n_in

        self._sync_sp(instr.stack_depth)
        self._set_instr_ptr(instr)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h[build.shim]),
            [(Ty.L, self._slot_addr(base)), (Ty.W, Const(oparg))],
            ty=Ty.L,
        ))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, instr.stack_depth))
        self._b.block(cont)

        res = self._b.sr_steal(res_o)
        for k in range(n_in):
            self._close_slot(base + k, 'paal_sr_close')
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        return {build.out: res}

    def _lower_compare(self, instr: DecodedInstr, marker: CompareOp) -> Env:
        oparg = instr.oparg
        n_in = 2
        base = self._nlp + instr.stack_depth - n_in

        left = self._b.load(self._slot_addr(base), ty=Ty.L)
        right = self._b.load(self._slot_addr(base + 1), ty=Ty.L)
        left_o = self._b.sr_as_obj_borrow(left)
        right_o = self._b.sr_as_obj_borrow(right)

        self._sync_sp(instr.stack_depth)
        self._set_instr_ptr(instr)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['PyObject_RichCompare']),
            [(Ty.L, left_o), (Ty.L, right_o), (Ty.W, Const(oparg >> 5))],
            ty=Ty.L,
        ))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, instr.stack_depth))
        self._b.block(cont)

        self._close_slot(base, 'paal_sr_close')
        self._close_slot(base + 1, 'paal_sr_close')

        if oparg & 16:
            self._sync_sp(instr.stack_depth - n_in)
            self._set_instr_ptr(instr)
            b = check.not_none(self._b.call(self._fnptr(self._h['PyObject_IsTrue']), [(Ty.L, res_o)], ty=Ty.W))
            self._b.call(self._fnptr(self._h['Py_DecRef']), [(Ty.L, res_o)], ty=None)
            neg = self._b.cmp('csltw', b, 0, ty=Ty.W)
            cont2 = self._new_cont()
            self._b.jnz(neg, self._error_dest(instr, instr.stack_depth - n_in), cont2)
            self._b.block(cont2)
            res = self._materialize_bool(b, invert_bit=0)
        else:
            res = self._b.sr_steal(res_o)

        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        return {marker.out: res}

    def _lower_set_function_attribute(self, instr: DecodedInstr) -> Env:
        base = self._nlp + instr.stack_depth - 2
        attr_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        func_ref = self._b.load(self._slot_addr(base + 1), ty=Ty.L)
        attr_o = self._b.sr_as_obj_steal(attr_ref)
        func_o = self._b.sr_as_obj_borrow(func_ref)
        self._b.call(
            self._fnptr(self._h['paal_set_function_attribute']),
            [(Ty.L, func_o), (Ty.W, Const(instr.oparg)), (Ty.L, attr_o)],
            ty=None,
        )
        self._b.store(func_ref, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - 1)
        return {}

    def _lower_unpack(self, instr: DecodedInstr) -> Env:
        oparg = instr.oparg
        base = self._nlp + instr.stack_depth - 1
        seq_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        done = None
        if oparg <= 8:
            done = self._new_cont()
            generic = self._new_cont(cold=True)
            tup = self._borrow_obj(seq_ref)
            is_tuple = self._new_cont()
            not_tuple = self._new_cont()
            sized = self._new_cont()
            seq_type = self._py_type(tup)
            self._b.jnz(self._b.cmp('ceql', seq_type, _OBJ.tuple_type_addr, ty=Ty.W), is_tuple, not_tuple)
            self._b.block(not_tuple)
            is_list = self._new_cont()
            listed = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', seq_type, _OBJ.list_type_addr, ty=Ty.W), is_list, generic)
            self._b.block(is_list)
            unpacked = check.not_none(self._b.call(
                self._fnptr(self._h['paal_unpack_list']),
                [(Ty.L, tup), (Ty.L, Const(oparg)), (Ty.L, self._slot_addr(base))], ty=Ty.W))
            self._b.jnz(unpacked, listed, generic)
            self._b.block(listed)
            self._b.sr_close(seq_ref)
            self._sync_sp(instr.stack_depth - 1 + oparg)
            self._b.jmp(done)
            self._b.block(is_tuple)
            size = self._b.load(self._b.add(tup, _OBJ.var_size_offset), ty=Ty.L)
            self._b.jnz(self._b.cmp('ceql', size, oparg, ty=Ty.W), sized, generic)
            self._b.block(sized)
            items = [
                self._b.sr_new(self._b.load(self._b.add(tup, _OBJ.tuple_items_offset + 8 * i), ty=Ty.L))
                for i in range(oparg)
            ]
            for i, ref in enumerate(items):
                self._b.store(ref, self._slot_addr(base + oparg - 1 - i), ty=Ty.L)
            self._b.sr_close(seq_ref)
            self._sync_sp(instr.stack_depth - 1 + oparg)
            self._b.jmp(done)
            self._b.block(generic)

        seq_o = self._b.sr_as_obj_steal(seq_ref)
        self._sync_sp(instr.stack_depth - 1)
        self._set_instr_ptr(instr)
        res = check.not_none(self._b.call(
            self._fnptr(self._h['paal_unpack_sequence']),
            [(Ty.L, self._tstate), (Ty.L, seq_o), (Ty.W, Const(oparg)), (Ty.L, self._slot_addr(base + oparg))],
            ty=Ty.W,
        ))
        bad = self._b.cmp('ceqw', res, 0, ty=Ty.W)
        cont = self._new_cont()
        self._b.jnz(bad, self._error_dest(instr, instr.stack_depth - 1), cont)
        self._b.block(cont)
        self._sync_sp(instr.stack_depth - 1 + oparg)
        if done is not None:
            self._b.jmp(done)
            self._b.block(done)

        return {}

    def _lower_swap(self, instr: DecodedInstr, marker: SwapOp) -> Env:
        del marker
        oparg = instr.oparg
        n_in = instr.opinfo.pops(oparg)
        base = self._nlp + instr.stack_depth - n_in
        lo = self._slot_addr(base)
        hi = self._slot_addr(base + oparg - 1)
        a = self._b.load(lo, ty=Ty.L)
        b = self._b.load(hi, ty=Ty.L)
        self._b.store(b, lo, ty=Ty.L)
        self._b.store(a, hi, ty=Ty.L)
        self._sync_sp(instr.stack_depth)
        return {}

    def _lower_load_special(self, instr: DecodedInstr) -> Env:
        depth = instr.stack_depth
        base = self._nlp + depth - 1
        self_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        self._b.store(self_ref, self._slot_addr(base + 1), ty=Ty.L)
        self._b.store(self._b.sr_null(), self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth + 1)
        self._set_instr_ptr(instr)
        ok = check.not_none(self._b.call(
            self._fnptr(self._h['paal_load_special']),
            [(Ty.L, self._tstate), (Ty.L, self._slot_addr(base)), (Ty.W, Const(instr.oparg))],
            ty=Ty.W,
        ))
        cont = self._new_cont()
        self._b.jnz(self._b.cmp('csgtw', ok, 0, ty=Ty.W), cont, self._error_dest(instr, depth + 1))
        self._b.block(cont)
        return {}

    def _lower_with_except_start(self, instr: DecodedInstr) -> Env:
        depth = instr.stack_depth
        base = self._nlp + depth - 5
        self._sync_sp(depth)
        self._set_instr_ptr(instr)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_with_except_start']), [(Ty.L, self._slot_addr(base))], ty=Ty.L))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, depth))
        self._b.block(cont)
        self._b.store(self._b.sr_steal(res_o), self._slot_addr(self._nlp + depth), ty=Ty.L)
        self._sync_sp(depth + 1)
        self._post_call_monitoring_check(instr, depth + 1)
        return {}

    def _lower_push_exc_info(self, instr: DecodedInstr) -> Env:
        base = self._nlp + instr.stack_depth - 1
        exc_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        exc_o = self._b.sr_as_obj_borrow(exc_ref)
        prev_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_push_exc_info']), [(Ty.L, self._tstate), (Ty.L, exc_o)], ty=Ty.L,
        ))
        prev_ref = self._b.sr_steal(prev_o)
        self._b.store(exc_ref, self._slot_addr(base + 1), ty=Ty.L)
        self._b.store(prev_ref, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth + 1)
        return {}

    def _lower_for_iter(self, instr: DecodedInstr, successors: tuple[str, ...]) -> None:
        exhausted_target, fallthrough = successors
        entry = instr.stack_depth
        iter_slot = self._nlp + entry - 2
        idx_slot = self._nlp + entry - 1
        next_slot = self._nlp + entry

        iter_ref = self._b.load(self._slot_addr(iter_slot), ty=Ty.L)
        has_next = self._new_cont()
        exhausted = self._new_cont()
        generic = self._new_cont(cold=True)
        self._for_iter_inline(instr, iter_ref, idx_slot, next_slot, has_next, exhausted, generic)

        self._b.block(generic)
        self._sync_sp(entry)
        self._set_instr_ptr(instr)
        next_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_for_iter']),
            [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.L, iter_ref), (Ty.L, self._slot_addr(idx_slot))],
            ty=Ty.L,
        ))
        got = self._new_cont()
        no_next = self._new_cont()
        self._b.jnz_nonnull(next_o, got, no_next)

        self._b.block(got)
        self._b.store(self._b.sr_steal(next_o), self._slot_addr(next_slot), ty=Ty.L)
        self._b.jmp(has_next)

        self._b.block(no_next)
        err = check.not_none(self._b.call(self._fnptr(self._h['paal_err_occurred']), [(Ty.L, self._tstate)], ty=Ty.L))
        self._b.jnz_nonnull(err, self._error_dest(instr, entry), exhausted)

        self._b.block(has_next)
        self._sync_sp(entry + 1)
        self._b.jmp(fallthrough)

        self._b.block(exhausted)
        self._sync_sp(entry)
        self._b.jmp(exhausted_target)

    def _for_iter_inline(
            self,
            instr: DecodedInstr,
            iter_ref: Value,
            idx_slot: int,
            next_slot: int,
            has_next: str,
            exhausted: str,
            generic: str,
    ) -> None:
        it = self._borrow_obj(iter_ref)
        tp = self._py_type(it)
        slot = self._slot_addr(next_slot)
        idx_addr = self._slot_addr(idx_slot)
        idx_val = self._b.load(idx_addr, ty=Ty.L)
        real_iter = self._new_cont()
        virt_iter = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', idx_val, _OBJ.stackref_null, ty=Ty.W), real_iter, virt_iter)

        # Virtual iterator (3.15): `(list|tuple, TagInt(i))` directly on the operand stack.
        self._b.block(virt_iter)
        v_list = self._new_cont()
        v_not_list = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.list_type_addr, ty=Ty.W), v_list, v_not_list)

        self._b.block(v_list)
        v_owned = self._b.cmp(
            'ceql', self._b.load(self._b.add(it, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), self._b.tid, ty=Ty.W)
        v_shared = self._b.and_(
            self._b.load(self._b.add(it, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed'),
            _OBJ.gc_bits_shared, ty=Ty.W)
        v_readable = self._new_cont()
        self._b.jnz(self._b.or_(v_owned, v_shared, ty=Ty.W), v_readable, generic)
        self._b.block(v_readable)
        v_idx = self._b.sar(idx_val, _OBJ.stackref_int_shift)
        v_done = self._new_cont()
        v_in_size = self._new_cont()
        v_size = self._b.load(self._b.add(it, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
        self._b.jnz(self._b.cmp('cultl', v_idx, v_size, ty=Ty.W), v_in_size, v_done)
        self._b.block(v_in_size)
        v_items = self._b.load(self._b.add(it, _OBJ.list_items_offset), ty=Ty.L, op='ldarl')
        v_has_items = self._new_cont()
        self._b.jnz_nonnull(v_items, v_has_items, v_done)
        self._b.block(v_has_items)
        v_in_cap = self._new_cont()
        v_cap = self._b.load(self._b.sub(v_items, 8), ty=Ty.L)
        self._b.jnz(self._b.cmp('cultl', v_idx, v_cap, ty=Ty.W), v_in_cap, v_done)
        self._b.block(v_in_cap)
        v_item_addr = self._b.add(v_items, self._b.mul(v_idx, 8))
        v_obj = self._b.load(v_item_addr, ty=Ty.L, op='ldarl')
        v_has_obj = self._new_cont()
        self._b.jnz_nonnull(v_obj, v_has_obj, generic)
        self._b.block(v_has_obj)
        v_ref = self._b.sr_try_new_compare(v_item_addr, v_obj)
        v_took = self._new_cont()
        self._b.jnz_nonnull(v_ref, v_took, generic)
        self._b.block(v_took)
        self._b.store(self._b.add(idx_val, 1 << _OBJ.stackref_int_shift), idx_addr, ty=Ty.L)
        self._b.store(v_ref, slot, ty=Ty.L)
        self._b.jmp(has_next)
        self._b.block(v_done)
        self._b.store(_OBJ.tag_int(-1), idx_addr, ty=Ty.L)
        self._b.jmp(exhausted)

        self._b.block(v_not_list)
        v_tuple = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.tuple_type_addr, ty=Ty.W), v_tuple, generic)
        self._b.block(v_tuple)
        vt_idx = self._b.sar(idx_val, _OBJ.stackref_int_shift)
        vt_in = self._new_cont()
        vt_size = self._b.load(self._b.add(it, _OBJ.var_size_offset), ty=Ty.L)
        self._b.jnz(self._b.cmp('cultl', vt_idx, vt_size, ty=Ty.W), vt_in, exhausted)
        self._b.block(vt_in)
        vt_item = self._b.load(
            self._b.add(self._b.add(it, _OBJ.tuple_items_offset), self._b.mul(vt_idx, 8)), ty=Ty.L)
        self._b.store(self._b.add(idx_val, 1 << _OBJ.stackref_int_shift), idx_addr, ty=Ty.L)
        self._b.store(self._b.sr_new(vt_item), slot, ty=Ty.L)
        self._b.jmp(has_next)

        # Real iterator object (`idx_val == PyStackRef_NULL`).
        self._b.block(real_iter)

        def unique_or(miss: str) -> None:
            ok_tid = self._new_cont()
            ok_local = self._new_cont()
            ok_shared = self._new_cont()
            tid = self._b.load(self._b.add(it, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
            self._b.jnz(self._b.cmp('ceql', tid, self._b.tid, ty=Ty.W), ok_tid, miss)
            self._b.block(ok_tid)
            local = self._b.load_u32(self._b.add(it, _OBJ.ob_ref_local_offset), atomic='relaxed')
            self._b.jnz(self._b.cmp('ceql', local, 1, ty=Ty.W), ok_local, miss)
            self._b.block(ok_local)
            shared = self._b.load(self._b.add(it, _OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
            self._b.jnz(self._b.cmp('ceql', shared, 0, ty=Ty.W), ok_shared, miss)
            self._b.block(ok_shared)

        is_list = self._new_cont()
        not_list = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.listiter_type_addr, ty=Ty.W), is_list, not_list)

        self._b.block(is_list)
        unique_or(generic)
        seq = self._b.load(self._b.add(it, _OBJ.seqiter_seq_offset), ty=Ty.L)
        has_seq = self._new_cont()
        self._b.jnz_nonnull(seq, has_seq, generic)
        self._b.block(has_seq)
        owned = self._b.cmp(
            'ceql', self._b.load(self._b.add(seq, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), self._b.tid, ty=Ty.W)
        shared_bit = self._b.and_(
            self._b.load(self._b.add(seq, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed'),
            _OBJ.gc_bits_shared, ty=Ty.W)
        readable = self._new_cont()
        self._b.jnz(self._b.or_(owned, shared_bit, ty=Ty.W), readable, generic)
        self._b.block(readable)
        index_addr = self._b.add(it, _OBJ.seqiter_index_offset)
        idx = self._b.load(index_addr, ty=Ty.L)
        list_done = self._new_cont()
        in_size = self._new_cont()
        size = self._b.load(self._b.add(seq, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
        self._b.jnz(self._b.cmp('cultl', idx, size, ty=Ty.W), in_size, list_done)
        self._b.block(in_size)
        items = self._b.load(self._b.add(seq, _OBJ.list_items_offset), ty=Ty.L, op='ldarl')
        has_items = self._new_cont()
        self._b.jnz_nonnull(items, has_items, list_done)
        self._b.block(has_items)
        in_cap = self._new_cont()
        cap = self._b.load(self._b.sub(items, 8), ty=Ty.L)
        self._b.jnz(self._b.cmp('cultl', idx, cap, ty=Ty.W), in_cap, list_done)
        self._b.block(in_cap)
        item_addr = self._b.add(items, self._b.mul(idx, 8))
        obj = self._b.load(item_addr, ty=Ty.L, op='ldarl')
        has_obj = self._new_cont()
        self._b.jnz_nonnull(obj, has_obj, generic)
        self._b.block(has_obj)
        ref = self._b.sr_try_new_compare(item_addr, obj)
        took = self._new_cont()
        self._b.jnz_nonnull(ref, took, generic)
        self._b.block(took)
        self._b.store(self._b.add(idx, 1), index_addr, ty=Ty.L)
        self._b.store(ref, slot, ty=Ty.L)
        self._b.jmp(has_next)
        self._b.block(list_done)
        self._b.store(-1, index_addr, ty=Ty.L)
        self._b.jmp(exhausted)

        self._b.block(not_list)
        is_tuple = self._new_cont()
        not_tuple = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.tupleiter_type_addr, ty=Ty.W), is_tuple, not_tuple)
        self._b.block(is_tuple)
        unique_or(generic)
        tseq = self._b.load(self._b.add(it, _OBJ.tupleiter_seq_offset), ty=Ty.L)
        has_tseq = self._new_cont()
        self._b.jnz_nonnull(tseq, has_tseq, exhausted)
        self._b.block(has_tseq)
        tindex_addr = self._b.add(it, _OBJ.tupleiter_index_offset)
        tidx = self._b.load(tindex_addr, ty=Ty.L)
        tin = self._new_cont()
        tsize = self._b.load(self._b.add(tseq, _OBJ.var_size_offset), ty=Ty.L)
        self._b.jnz(self._b.cmp('cultl', tidx, tsize, ty=Ty.W), tin, exhausted)
        self._b.block(tin)
        titem = self._b.load(self._b.add(self._b.add(tseq, _OBJ.tuple_items_offset), self._b.mul(tidx, 8)), ty=Ty.L)
        self._b.store(self._b.add(tidx, 1), tindex_addr, ty=Ty.L)
        self._b.store(self._b.sr_new(titem), slot, ty=Ty.L)
        self._b.jmp(has_next)

        self._b.block(not_tuple)
        is_range = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.rangeiter_type_addr, ty=Ty.W), is_range, generic)
        self._b.block(is_range)
        unique_or(generic)
        len_addr = self._b.add(it, _OBJ.rangeiter_len_offset)
        rlen = self._b.load(len_addr, ty=Ty.L)
        rmore = self._new_cont()
        self._b.jnz(self._b.cmp('csgtl', rlen, 0, ty=Ty.W), rmore, exhausted)
        self._b.block(rmore)
        start_addr = self._b.add(it, _OBJ.rangeiter_start_offset)
        value = self._b.load(start_addr, ty=Ty.L)
        step = self._b.load(self._b.add(it, _OBJ.rangeiter_step_offset), ty=Ty.L)
        self._b.store(self._b.add(value, step), start_addr, ty=Ty.L)
        self._b.store(self._b.sub(rlen, 1), len_addr, ty=Ty.L)
        small = self._new_cont()
        boxed = self._new_cont()
        lo, hi = -_OBJ.small_int_neg_count, _OBJ.small_int_pos_count
        self._b.jnz(self._b.cmp('cultl', self._b.sub(value, lo), hi - lo, ty=Ty.W), small, boxed)
        self._b.block(small)
        small_ref = self._b.or_(
            self._b.add(_OBJ.small_int_addr(0), self._b.mul(value, _OBJ.small_int_stride)), _OBJ.stackref_tag_refcnt)
        self._b.store(small_ref, slot, ty=Ty.L)
        self._b.jmp(has_next)
        self._b.block(boxed)
        self._sync_sp(instr.stack_depth)
        self._set_instr_ptr(instr)
        long_o = check.not_none(self._b.call(self._fnptr(self._h['PyLong_FromLong']), [(Ty.L, value)], ty=Ty.L))
        made = self._new_cont()
        self._b.jnz_nonnull(long_o, made, self._error_dest(instr, instr.stack_depth))
        self._b.block(made)
        self._b.store(self._b.sr_steal(long_o), slot, ty=Ty.L)
        self._b.jmp(has_next)

    # generic recipe execution & terminators

    def _lower_generic(self, instr: DecodedInstr) -> Env:
        oi = instr.opinfo
        n_in = oi.pops(instr.oparg)
        base = self._nlp + instr.stack_depth - n_in

        env: Env = {}
        off = 0
        input_slots: dict[str, int] = {}
        for slot in oi.inputs:
            sz = self._slot_extent(slot, instr)
            if sz == 1 and slot_name(slot) != _UNUSED_SLOT:
                if slot_name(slot) in env:
                    raise UnsupportedError('opinfo', f'{oi.name}: two inputs named {slot_name(slot)!r}')
                env[slot_name(slot)] = self._b.load(self._slot_addr(base + off), ty=Ty.L)
                input_slots[slot_name(slot)] = base + off

            off += sz

        output_slots: dict[str, int] = {}
        off = 0
        for slot in oi.outputs:
            sz = self._slot_extent(slot, instr)
            if sz == 1 and slot_name(slot) != _UNUSED_SLOT:
                if slot_name(slot) in output_slots:
                    raise UnsupportedError('opinfo', f'{oi.name}: two outputs named {slot_name(slot)!r}')
                output_slots[slot_name(slot)] = base + off

            off += sz

        for intr in oi.recipe:
            if isinstance(intr, (Close, XClose)) and (slot_ix := input_slots.get(intr.ref)) is not None:
                repl = next((env[o] for o, ix in output_slots.items() if ix == slot_ix and o in env), None)
                self._b.store(repl if repl is not None else self._b.sr_null(), self._slot_addr(slot_ix), ty=Ty.L)

            self._intrinsic(intr, env, instr)

        if oi.terminator:
            self._sync_sp(instr.stack_depth - n_in)
        else:
            off = 0
            for slot in oi.outputs:
                sz = self._slot_extent(slot, instr)
                if sz == 1 and slot_name(slot) != _UNUSED_SLOT:
                    self._b.store(env[slot_name(slot)], self._slot_addr(base + off), ty=Ty.L)
                off += sz

            self._sync_sp(instr.stack_depth - n_in + oi.pushes(instr.oparg))

        return env

    def _terminate(self, instr: DecodedInstr, env: Env, successors: tuple[str, ...]) -> None:
        oi = instr.opinfo
        control = oi.control
        if control == 'return':
            self._b.ret(env[slot_name(oi.outputs[0])])

        elif control == 'jump':
            self._b.jmp(successors[0])

        elif control == 'branch':
            self._b.jnz(env[oi.branch_flag], successors[0], successors[1])

        elif control == 'next':
            self._b.jmp(successors[0])

        else:
            raise TypeError(f'unknown control {control!r} on {oi.name}')

    def _emit_deopt_to_ceval(self, instr: DecodedInstr) -> None:
        self._sync_sp(instr.stack_depth)
        self._b.set_instr_ptr(instr.resume_offset)
        self._b.ret(_DEOPT_SENTINEL)

    def _intrinsic(self, intr: Intrinsic, env: Env, instr: DecodedInstr) -> None:
        if isinstance(intr, LoadLocal):
            env[intr.out] = self._b.load(self._slot_addr(self._oparg(intr.index, instr)), ty=Ty.L)
            return

        if isinstance(intr, Null):
            env[intr.out] = self._b.sr_null()
            return

        if isinstance(intr, StoreLocal):
            self._b.store(env[intr.ref], self._slot_addr(self._oparg(intr.index, instr)), ty=Ty.L)
            return

        if isinstance(intr, CheckLocalBound):
            ref = self._b.load(self._slot_addr(self._oparg(intr.index, instr)), ty=Ty.L)
            isnull = self._b.sr_is_null(ref)
            raise_blk = self._new_cont()
            ok = self._new_cont()
            self._b.jnz(isnull, raise_blk, ok)
            self._b.block(raise_blk)
            self._sync_sp(instr.stack_depth)
            self._set_instr_ptr(instr)
            self._b.call(
                self._fnptr(self._h['paal_unbound_local']),
                [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.W, Const(self._oparg(intr.index, instr)))],
                ty=None,
            )
            self._b.jmp(self._error_dest(instr, instr.stack_depth))
            self._b.block(ok)
            return

        if type(intr) in _SR_OPS:
            inp: str = check.not_none(getattr(intr, 'ref', None) or getattr(intr, 'obj', None))
            res = getattr(self._b, _SR_OPS[type(intr)])(env[inp])
            if res is not None:
                env[getattr(intr, 'out')] = res  # noqa: B009
            return

        if isinstance(intr, LeafCall) and intr.sym == 'paal_check_periodic':
            self._lower_periodic_check(intr, env, instr)
            return

        if isinstance(intr, LeafCall):
            args = [self._operand(a, env, instr) for a in intr.args]
            if intr.may_error:
                self._sync_sp(instr.stack_depth)
                self._set_instr_ptr(instr)

            res = self._b.call(self._fnptr(self._h[intr.sym]), args, ty=Ty.L if intr.out else None)
            self._finish_leaf(intr.out, intr.may_error, res, env, instr)
            return

        if isinstance(intr, LeafCallTable):
            slot = self._h[intr.table] + self._oparg(intr.index, instr) * 8
            fn = self._b.load(self._fnptr(slot), ty=Ty.L)
            args = [self._operand(a, env, instr) for a in intr.args]
            if intr.may_error:
                self._sync_sp(instr.stack_depth)
                self._set_instr_ptr(instr)

            res = self._b.call(fn, args, ty=Ty.L if intr.out else None)
            self._finish_leaf(intr.out, intr.may_error, res, env, instr)
            return

        if isinstance(intr, LeafCallInt):
            args = [self._operand(a, env, instr) for a in intr.args]
            if intr.may_error:
                self._sync_sp(instr.stack_depth)
                self._set_instr_ptr(instr)

            res = check.not_none(self._b.call(self._fnptr(self._h[intr.sym]), args, ty=Ty.W))
            env[intr.out] = res
            if intr.may_error:
                neg = self._b.cmp('csltw', res, 0, ty=Ty.W)
                cont = self._new_cont()
                self._b.jnz(neg, self._error_dest(instr, instr.stack_depth), cont)
                self._b.block(cont)

            return

        if isinstance(intr, Identity):
            env[intr.out] = self._b.cmp('ceql', env[intr.left], env[intr.right], ty=Ty.W)
            return

        if isinstance(intr, BoolFromInt):
            invert = (self._oparg(intr.invert, instr) & 1) if intr.invert is not None else 0
            env[intr.out] = self._materialize_bool(env[intr.flag], invert_bit=invert)
            return

        raise TypeError(intr)

    def _lower_periodic_check(self, intr: LeafCall, env: Env, instr: DecodedInstr) -> None:
        countdown = check.not_none(self._periodic_countdown)
        entry = check.not_none(self._entry_ivers)
        breaker = self._b.load(self._b.add(self._tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
        left = self._b.sub(self._b.load(countdown, ty=Ty.L), 1)
        self._b.store(left, countdown, ty=Ty.L)
        slow = self._new_cont(cold=True)
        cont = self._new_cont()
        counted = self._new_cont()
        self._b.jnz(self._b.cmp('cnel', breaker, entry, ty=Ty.L), slow, counted)
        self._b.block(counted)
        self._b.jnz(left, cont, slow)

        self._b.block(slow)
        self._b.store(_PERIODIC_EVERY, countdown, ty=Ty.L)
        self._sync_sp(instr.stack_depth)
        self._set_instr_ptr(instr)
        res = check.not_none(self._b.call(
            self._fnptr(self._h[intr.sym]), [(Ty.L, self._tstate), (Ty.L, self._frame)], ty=Ty.L))
        checked = self._new_cont()
        self._b.jnz_nonnull(res, checked, self._error_dest(instr, instr.stack_depth))

        self._b.block(checked)
        deopt = self._new_cont(cold=True)
        self._b.jnz(self._b.cmp('ceql', res, 2, ty=Ty.W), deopt, cont)
        self._b.block(deopt)
        self._emit_deopt_to_ceval(instr)

        self._b.block(cont)
        if intr.out:
            env[intr.out] = Const(1)

    def _materialize_bool(self, flag: Value, *, invert_bit: int) -> Temp:
        norm = self._b.cmp('ceqw' if invert_bit else 'cnew', flag, 0, ty=Ty.L)
        addr = self._b.add(_PY_FALSE_ADDR, self._b.mul(norm, _PY_TRUE_ADDR - _PY_FALSE_ADDR))
        return self._b.or_(addr, _OBJ.stackref_tag_refcnt)

    def _finish_leaf(self, out: str | None, may_error: bool, res: Temp | None, env: Env, instr: DecodedInstr) -> None:
        if out is not None and res is not None:
            env[out] = res

        if may_error:
            cont = self._new_cont()
            self._b.jnz_nonnull(check.not_none(res), cont, self._error_dest(instr, instr.stack_depth))
            self._b.block(cont)


def lower(
        decoded: DecodedCode,
        *,
        nlocalsplus: int,
        helpers: dict[str, int],
        name: str = 'jit',
        consts: tuple[object, ...] | None = None,
        names: tuple[str, ...] | None = None,
        co_flags: int = 0,
        notes: dict[int, str] | None = None,
        header: str | None = None,
        site_hook: SiteHook | None = None,
        deopt_at: frozenset[int] | None = None,
) -> Function:
    return _Lowering(
        decoded,
        nlocalsplus=nlocalsplus,
        helpers=helpers,
        name=name,
        consts=consts,
        names=names,
        co_flags=co_flags,
        notes=notes,
        header=header,
        site_hook=site_hook,
        deopt_at=deopt_at,
    ).run()
