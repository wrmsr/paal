"""Structural and SSA well-formedness verifier for `paal.tools.c`'s mid-level C-IR."""
from ..errors import IrVerifyError
from .module import IrFunction
from .module import IrModule
from .ops import Phi
from .ops import Reg
from .ops import Return
from .types import IR_VOID


##


class IrVerifier:
    """Checks basic CFG, SSA definition, and return-type invariants on an `IrModule`."""

    def verify_module(self, mod: IrModule) -> None:
        seen_funcs: set[str] = set()
        for fn in mod.functions:
            if fn.name in seen_funcs:
                raise IrVerifyError(f'duplicate function definition: {fn.name!r}')
            seen_funcs.add(fn.name)
            self.verify_function(fn)

    def verify_function(self, fn: IrFunction) -> None:
        if not fn.blocks:
            raise IrVerifyError(f'function {fn.name!r} has no basic blocks')

        labels: set[str] = set()
        for blk in fn.blocks:
            if blk.label in labels:
                raise IrVerifyError(f'duplicate block label @{blk.label} in {fn.name!r}')
            labels.add(blk.label)

        defined: set[str] = {p.name for p in fn.params}
        for blk in fn.blocks:
            for succ in blk.term.successors():
                if succ not in labels:
                    raise IrVerifyError(
                        f'block @{blk.label} in {fn.name!r} jumps to unknown label @{succ}',
                    )

            seen_non_phi = False
            for inst in blk.insts:
                if isinstance(inst, Phi):
                    if seen_non_phi:
                        raise IrVerifyError(f'phi after non-phi instruction in @{blk.label} of {fn.name!r}')
                    for pred, _ in inst.incoming:
                        if pred not in labels:
                            raise IrVerifyError(f'phi references unknown predecessor @{pred} in {fn.name!r}')
                else:
                    seen_non_phi = True

                res = inst.def_reg()
                if res is not None:
                    if res.name in defined:
                        raise IrVerifyError(f'duplicate SSA register %{res.name} in {fn.name!r}')
                    defined.add(res.name)

            if isinstance(blk.term, Return):
                if fn.ret_ty == IR_VOID and blk.term.value is not None:
                    raise IrVerifyError(f'void function {fn.name!r} returns a value in @{blk.label}')
                if fn.ret_ty != IR_VOID and blk.term.value is None:
                    raise IrVerifyError(f'non-void function {fn.name!r} returns void in @{blk.label}')

        # Verify all referenced registers are defined somewhere in the function.
        for blk in fn.blocks:
            for inst in blk.insts:
                for op in inst.operands():
                    if isinstance(op, Reg) and op.name not in defined:
                        raise IrVerifyError(f'use of undefined register %{op.name} in {fn.name!r}@{blk.label}')
            for op in blk.term.operands():
                if isinstance(op, Reg) and op.name not in defined:
                    raise IrVerifyError(f'terminator uses undefined register %{op.name} in {fn.name!r}@{blk.label}')
