"""
Slim `Inliner` facade coordinating call specialization, polymorphic dispatch, genexpr fusion, and function splicing.
"""
import types
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ...ir.values import Value
from .calls import call as _call
from .calls import call_ex as _call_ex
from .calls import call_kw as _call_kw
from .common import NO_BOUND_SELF
from .common import SpliceBudget
from .common import is_plain_code
from .genexpr import try_fuse_any_all_genexpr as _try_fuse_any_all_genexpr
from .genexpr import try_fuse_genexpr as _try_fuse_genexpr
from .polymorphic import call_polymorphic as _call_polymorphic
from .polymorphic import split_conjunction as _split_conjunction
from .polymorphic import split_polymorphic as _split_polymorphic
from .splicing import splice_function as _splice_function


if ta.TYPE_CHECKING:
    from ..lifter import Lifter


##


class Inliner:
    """Call specialization, polymorphic dispatch, genexpr fusion, and CFG-level function splicing on top of `Lifter`."""

    def __init__(self, lifter: Lifter) -> None:
        super().__init__()

        self._lf = lifter
        self._budget = SpliceBudget()

    @staticmethod
    def plain(code: types.CodeType) -> bool:
        """A function's code is of the kind whose call can be spliced at all (no generator/coroutine, no cellvars)."""

        return is_plain_code(code)

    def call(self, instr: DecodedInstr) -> bool:
        return _call(self._lf, self._budget, instr)

    def call_kw(self, instr: DecodedInstr) -> bool:
        return _call_kw(self._lf, instr)

    def call_ex(self, instr: DecodedInstr) -> bool:
        return _call_ex(self._lf, instr)

    def try_fuse_any_all_genexpr(
            self,
            call0_ins: DecodedInstr,
            reducer: object,
            ex_lbl: str,
            short_lbl: str,
    ) -> bool:
        return _try_fuse_any_all_genexpr(self._lf, call0_ins, reducer, ex_lbl, short_lbl)

    def try_fuse_genexpr(self, call0_ins: DecodedInstr, call1_ins: DecodedInstr) -> bool:
        return _try_fuse_genexpr(self._lf, call0_ins, call1_ins)

    def call_polymorphic(self, instr: DecodedInstr, *, kw: bool = False) -> bool:
        return _call_polymorphic(self._lf, instr, call_fn=self.call, call_kw_fn=self.call_kw, kw=kw)

    def split_polymorphic(
            self,
            arms: ta.Sequence[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]],
            *,
            join_note: str = 'poly join',
    ) -> bool:
        return _split_polymorphic(self._lf, arms, join_note=join_note)

    def split_conjunction(
            self,
            make_conds: ta.Sequence[ta.Callable[[], Value]],
            arm_all_true: ta.Callable[[], bool],
            arm_otherwise: ta.Callable[[], bool],
            *,
            then_note: str = 'and then',
            else_note: str = 'and else',
            join_note: str = 'and join',
    ) -> bool:
        return _split_conjunction(
            self._lf,
            make_conds,
            arm_all_true,
            arm_otherwise,
            then_note=then_note,
            else_note=else_note,
            join_note=join_note,
        )

    def splice(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            guard_is: tuple[Value, object] | None = None,
            forbid_not_implemented: bool = False,
            require_nonneg_int: bool = False,
    ) -> bool:
        return self._lf.call_splice_function(
            instr,
            func,
            nparams,
            window,
            swap_pair=swap_pair,
            rotate_setitem=rotate_setitem,
            discard_result=discard_result,
            guard_self=guard_self,
            guard_other=guard_other,
            guard_prop=guard_prop,
            guard_is=guard_is,
            forbid_not_implemented=forbid_not_implemented,
            require_nonneg_int=require_nonneg_int,
        )

    def splice_function(
            self,
            instr: DecodedInstr,
            func: types.FunctionType,
            nparams: int,
            window: int,
            *,
            kwnames: tuple[object, ...] = (),
            explicit_args: tuple[Value, ...] | None = None,
            bound_self: object = NO_BOUND_SELF,
            bound_self_val: Value | None = None,
            ctor_inst: Value | None = None,
            extra_drop: Value | None = None,
            swap_pair: bool = False,
            rotate_setitem: bool = False,
            discard_result: bool = False,
            guard_self: tuple[Value, type, int] | None = None,
            guard_other: tuple[type, int] | None = None,
            guard_prop: tuple[object, int, int, int, object] | None = None,
            guard_is: tuple[Value, object] | None = None,
            forbid_not_implemented: bool = False,
            require_nonneg_int: bool = False,
            varargs_tuple: Value | None = None,
    ) -> bool:
        return _splice_function(
            self._lf,
            self._budget,
            instr,
            func,
            nparams,
            window,
            kwnames=kwnames,
            explicit_args=explicit_args,
            bound_self=bound_self,
            bound_self_val=bound_self_val,
            ctor_inst=ctor_inst,
            extra_drop=extra_drop,
            swap_pair=swap_pair,
            rotate_setitem=rotate_setitem,
            discard_result=discard_result,
            guard_self=guard_self,
            guard_other=guard_other,
            guard_prop=guard_prop,
            guard_is=guard_is,
            forbid_not_implemented=forbid_not_implemented,
            require_nonneg_int=require_nonneg_int,
            varargs_tuple=varargs_tuple,
        )
