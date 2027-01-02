"""Mutable SSA/CFG builder for constructing a single `IrFunction` during AST lowering."""
import typing as ta

from ..configs import SymbolVisibility
from ..ir import IR_PTR
from ..ir import IR_VOID
from ..ir import AggType
from ..ir import Alloca
from ..ir import FloatConst
from ..ir import IntConst
from ..ir import IrBlock
from ..ir import IrFunction
from ..ir import IrInst
from ..ir import IrParam
from ..ir import IrTerm
from ..ir import IrType
from ..ir import Linkage
from ..ir import Reg
from ..ir import Return
from ..ir import ScalarType
from ..ir import Unreachable
from ..ir import ZeroMem


##


class _BlockBuilder:
    def __init__(self, label: str) -> None:
        super().__init__()

        self.label = label
        self.insts: list[IrInst] = []
        self.term: IrTerm | None = None


class FunctionIrBuilder:
    """Builds basic blocks and hoists all `Alloca`s into the entry block so QBE promotes locals to SSA."""

    def __init__(
            self,
            *,
            name: str,
            ret_ty: IrType,
            params: ta.Sequence[IrParam],
            linkage: Linkage = Linkage.EXTERNAL,
            visibility: SymbolVisibility = SymbolVisibility.DEFAULT,
            vararg: bool = False,
            is_inline: bool = False,
            is_always_inline: bool = False,
            is_noinline: bool = False,
            is_noreturn: bool = False,
            is_cold: bool = False,
            is_constructor: bool = False,
            constructor_priority: int | None = None,
            is_destructor: bool = False,
            destructor_priority: int | None = None,
            section: str | None = None,
    ) -> None:
        super().__init__()

        self._name = name
        self._ret_ty = ret_ty
        self._params = tuple(params)
        self._linkage = linkage
        self._visibility = visibility
        self._vararg = vararg
        self._is_inline = is_inline
        self._is_always_inline = is_always_inline
        self._is_noinline = is_noinline
        self._is_noreturn = is_noreturn
        self._is_cold = is_cold
        self._is_constructor = is_constructor
        self._constructor_priority = constructor_priority
        self._is_destructor = is_destructor
        self._destructor_priority = destructor_priority
        self._section = section

        self._reg_counter = 0
        self._lbl_counter = 0
        self._entry_allocas: list[Alloca] = []
        self._blocks: list[_BlockBuilder] = []
        self._by_label: dict[str, _BlockBuilder] = {}

        self._entry = self.new_block('entry')
        self._cur: _BlockBuilder = self._entry

    @property
    def current_label(self) -> str:
        return self._cur.label

    @property
    def is_terminated(self) -> bool:
        return self._cur.term is not None

    def fresh_reg(self, ty: IrType, prefix: str = 't') -> Reg:
        idx = self._reg_counter
        self._reg_counter += 1
        return Reg(f'{prefix}{idx}', ty)

    def fresh_label(self, prefix: str = 'L', *, suffix: str = '') -> str:
        idx = self._lbl_counter
        self._lbl_counter += 1
        return f'{prefix}{idx}{suffix}'

    def new_block(self, label: str | None = None) -> _BlockBuilder:
        lbl = label if label is not None else self.fresh_label()
        bb = _BlockBuilder(lbl)
        self._blocks.append(bb)
        self._by_label[lbl] = bb
        return bb

    def get_or_create_block(self, label: str) -> _BlockBuilder:
        bb = self._by_label.get(label)
        if bb is not None:
            return bb
        return self.new_block(label)

    def switch_to(self, label: str) -> None:
        self._cur = self.get_or_create_block(label)

    def alloca(self, size: int, align: int, prefix: str = 'a') -> Reg:
        reg = self.fresh_reg(IR_PTR, prefix=prefix)
        self._entry_allocas.append(Alloca(reg, max(1, size), max(1, align)))
        return reg

    def emit(self, inst: IrInst) -> None:
        if self._cur.term is None:
            self._cur.insts.append(inst)

    def terminate(self, term: IrTerm) -> None:
        if self._cur.term is None:
            self._cur.term = term

    def finish(self, *, implicit_zero_return: bool = False) -> IrFunction:
        # C11 §6.9.1 ¶12: falling off the closing `}` of a non-void function is well-defined when
        # the caller does not use the return value (and `main` implicitly returns 0). Only `_Noreturn`
        # functions trap via `Unreachable()` on fallthrough.
        agg_ret_slot: Reg | None = None
        for bb in self._blocks:
            if bb.term is not None:
                continue
            if self._ret_ty == IR_VOID:
                bb.term = Return(None)
            elif self._is_noreturn and not implicit_zero_return:
                bb.term = Unreachable()
            elif isinstance(self._ret_ty, ScalarType):
                if self._ret_ty.is_int or self._ret_ty == IR_PTR:
                    bb.term = Return(IntConst(0, self._ret_ty))
                elif self._ret_ty.is_float:
                    bb.term = Return(FloatConst(0.0, self._ret_ty))
                else:
                    bb.term = Unreachable()
            elif isinstance(self._ret_ty, AggType):
                if agg_ret_slot is None:
                    agg_ret_slot = self.alloca(self._ret_ty.size, self._ret_ty.align, prefix='ret_undef_')
                bb.insts.append(ZeroMem(dst=agg_ret_slot, size=self._ret_ty.size))
                bb.term = Return(agg_ret_slot)
            else:
                bb.term = Unreachable()

        # Prepend all hoisted entry-block allocas to the entry block.
        self._entry.insts = [*self._entry_allocas, *self._entry.insts]

        out_blocks: list[IrBlock] = [
            IrBlock(bb.label, tuple(bb.insts), bb.term)  # type: ignore[arg-type]
            for bb in self._blocks
        ]

        return IrFunction(
            name=self._name,
            ret_ty=self._ret_ty,
            params=self._params,
            blocks=tuple(out_blocks),
            linkage=self._linkage,
            visibility=self._visibility,
            vararg=self._vararg,
            is_inline=self._is_inline,
            is_always_inline=self._is_always_inline,
            is_noinline=self._is_noinline,
            is_noreturn=self._is_noreturn,
            is_cold=self._is_cold,
            is_constructor=self._is_constructor,
            constructor_priority=self._constructor_priority,
            is_destructor=self._is_destructor,
            destructor_priority=self._destructor_priority,
            section=self._section,
        )
