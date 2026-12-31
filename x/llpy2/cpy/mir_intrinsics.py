"""
Pluggable CPython MIR macro intrinsic hook (`CpyMirIntrinsicHook`) for `x.llpy2.backends.MirEmitter`.

Strictly layered inside `x.llpy2.cpy` so core `x.llpy2` has zero imports of `paal.cpy` — enabling `x.llpy2` to
compile/inline CPython JIT fast-path helpers (with `Incref`, `Decref`, `SrNew`, `SrClose`, `SrBorrow`, `SrDup`,
`SrTryNewCompare`) directly into `paal.mir.FunctionBuilder`, then legalize via `paal.cpy.pipeline.legalize`!
"""
import typing as ta

from paal.cpy.ops import Decref
from paal.cpy.ops import Incref
from paal.cpy.ops import SrAsObjBorrow
from paal.cpy.ops import SrBorrow
from paal.cpy.ops import SrClose
from paal.cpy.ops import SrDup
from paal.cpy.ops import SrNew
from paal.cpy.ops import SrTryNewCompare
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Value

from ..backends.mir import MirIntrinsicHook
from ..errors import LowerError
from ..sema.builder import SIntrinsicSpec
from ..sema.types import S_VOID
from ..sema.types import S_VOID_PTR
from ..types import u64
from .types import PyObj


##
# Intrinsic compile-time stubs (for mypy-clean usage inside `@ll.fn` JIT helpers).


def cpy_incref(obj: PyObj, tid: u64) -> None:  # pragma: no cover
    raise RuntimeError('cpy_incref is a compile-time MIR intrinsic')


def cpy_decref(obj: PyObj, tid: u64) -> None:  # pragma: no cover
    raise RuntimeError('cpy_decref is a compile-time MIR intrinsic')


def cpy_sr_new(obj: PyObj, tid: u64) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_new is a compile-time MIR intrinsic')


def cpy_sr_close(sr: PyObj, tid: u64) -> None:  # pragma: no cover
    raise RuntimeError('cpy_sr_close is a compile-time MIR intrinsic')


def cpy_sr_borrow(sr: PyObj) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_borrow is a compile-time MIR intrinsic')


def cpy_sr_as_obj_borrow(sr: PyObj) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_as_obj_borrow is a compile-time MIR intrinsic')


def cpy_sr_dup(sr: PyObj, tid: u64) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_dup is a compile-time MIR intrinsic')


def cpy_sr_try_new_compare(slot_addr: ta.Any, expected: PyObj, tid: u64) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_try_new_compare is a compile-time MIR intrinsic')


##


_SPECS: ta.Mapping[str, SIntrinsicSpec] = frozendict({
    'cpy_incref': SIntrinsicSpec(name='cpy_incref', ret_ty=S_VOID),
    'cpy_decref': SIntrinsicSpec(name='cpy_decref', ret_ty=S_VOID),
    'cpy_sr_new': SIntrinsicSpec(name='cpy_sr_new', ret_ty=S_VOID_PTR),
    'cpy_sr_close': SIntrinsicSpec(name='cpy_sr_close', ret_ty=S_VOID),
    'cpy_sr_borrow': SIntrinsicSpec(name='cpy_sr_borrow', ret_ty=S_VOID_PTR),
    'cpy_sr_as_obj_borrow': SIntrinsicSpec(name='cpy_sr_as_obj_borrow', ret_ty=S_VOID_PTR),
    'cpy_sr_dup': SIntrinsicSpec(name='cpy_sr_dup', ret_ty=S_VOID_PTR),
    'cpy_sr_try_new_compare': SIntrinsicSpec(name='cpy_sr_try_new_compare', ret_ty=S_VOID_PTR),
})


class CpyMirIntrinsicHook(MirIntrinsicHook):
    """Translates `cpy_*` semantic intrinsics into `paal.cpy.ops.*` MIR `Macro` nodes."""

    def specs(self) -> ta.Mapping[str, SIntrinsicSpec]:
        return _SPECS

    def emit(
            self,
            b: FunctionBuilder,
            name: str,
            args: ta.Sequence[Value],
            const_args: ta.Sequence[ta.Any],
    ) -> Value | None:
        del const_args

        if name == 'cpy_incref':
            b.emit(Incref(None, (args[0], args[1])))
            return None

        if name == 'cpy_decref':
            b.emit(Decref(None, (args[0], args[1])))
            return None

        if name == 'cpy_sr_new':
            dst = b.tmp()
            b.emit(SrNew(dst, (args[0], args[1])))
            return dst

        if name == 'cpy_sr_close':
            b.emit(SrClose(None, (args[0], args[1])))
            return None

        if name == 'cpy_sr_borrow':
            dst = b.tmp()
            b.emit(SrBorrow(dst, (args[0],)))
            return dst

        if name == 'cpy_sr_as_obj_borrow':
            dst = b.tmp()
            b.emit(SrAsObjBorrow(dst, (args[0],)))
            return dst

        if name == 'cpy_sr_dup':
            dst = b.tmp()
            b.emit(SrDup(dst, (args[0], args[1])))
            return dst

        if name == 'cpy_sr_try_new_compare':
            dst = b.tmp()
            b.emit(SrTryNewCompare(dst, (args[0], args[1], args[2])))
            return dst

        raise LowerError(f'unknown CPython MIR intrinsic: {name!r}')
