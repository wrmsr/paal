"""
Pluggable CPython MIR macro intrinsic hook (`CpyMirIntrinsicHook`) for `x.llpy2.backends.MirEmitter`.

Strictly layered inside `x.llpy2.cpy` so core `x.llpy2` has zero imports of `paal.cpy`: enables `x.llpy2` to
compile/inline CPython JIT fast-path helpers (with the full `paal.cpy.ops.*` refcount/stackref set, byte CAS,
PyMutex trylock/unlock, and f64 bit-cast helpers) directly into `paal.mir.FunctionBuilder`, then legalize via
`paal.cpy.pipeline.legalize`!
"""
import ctypes
import typing as ta

from paal.cpy.ops import Decref
from paal.cpy.ops import Incref
from paal.cpy.ops import SrAsObjBorrow
from paal.cpy.ops import SrAsObjSteal
from paal.cpy.ops import SrBorrow
from paal.cpy.ops import SrClose
from paal.cpy.ops import SrDup
from paal.cpy.ops import SrNew
from paal.cpy.ops import SrSteal
from paal.cpy.ops import SrTryNewCompare
from paal.cpy.ops import SrTryNewCompareStrong
from paal.cpy.ops import SrXClose
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Const
from paal.mir.nodes import ScalarConst
from paal.mir.nodes import Ty
from paal.mir.nodes import Value

from ..backends.mir import MirIntrinsicHook
from ..errors import LowerError
from ..sema.nodes import SIntrinsicSpec
from ..sema.types import S_BOOL
from ..sema.types import S_F64
from ..sema.types import S_U64
from ..sema.types import S_VOID
from ..sema.types import S_VOID_PTR
from ..types import bool_
from ..types import f64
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


def cpy_sr_dup(sr: PyObj, tid: u64) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_dup is a compile-time MIR intrinsic')


def cpy_sr_steal(obj: PyObj) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_steal is a compile-time MIR intrinsic')


def cpy_sr_borrow(sr: PyObj) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_borrow is a compile-time MIR intrinsic')


def cpy_sr_as_obj_borrow(sr: PyObj) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_as_obj_borrow is a compile-time MIR intrinsic')


def cpy_sr_as_obj_steal(sr: PyObj, tid: u64) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_as_obj_steal is a compile-time MIR intrinsic')


def cpy_sr_close(sr: PyObj, tid: u64) -> None:  # pragma: no cover
    raise RuntimeError('cpy_sr_close is a compile-time MIR intrinsic')


def cpy_sr_xclose(sr: PyObj, tid: u64) -> None:  # pragma: no cover
    raise RuntimeError('cpy_sr_xclose is a compile-time MIR intrinsic')


def cpy_sr_try_new_compare(slot_addr: ta.Any, expected: PyObj, tid: u64) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_try_new_compare is a compile-time MIR intrinsic')


def cpy_sr_try_new_compare_strong(
        slot_addr: ta.Any,
        expected: PyObj,
        tid: u64,
        owner: PyObj = ...,  # type: ignore[assignment]
) -> PyObj:  # pragma: no cover
    raise RuntimeError('cpy_sr_try_new_compare_strong is a compile-time MIR intrinsic')


def cpy_casb(addr: ta.Any, expected: int, desired: int) -> bool_:  # pragma: no cover
    raise RuntimeError('cpy_casb is a compile-time MIR intrinsic')


def cpy_mutex_trylock(obj: PyObj) -> bool_:  # pragma: no cover
    raise RuntimeError('cpy_mutex_trylock is a compile-time MIR intrinsic')


def cpy_mutex_unlock(obj: PyObj) -> None:  # pragma: no cover
    raise RuntimeError('cpy_mutex_unlock is a compile-time MIR intrinsic')


def cpy_f64_bits(val: f64) -> u64:  # pragma: no cover
    raise RuntimeError('cpy_f64_bits is a compile-time MIR intrinsic')


def cpy_f64_from_bits(bits: u64) -> f64:  # pragma: no cover
    raise RuntimeError('cpy_f64_from_bits is a compile-time MIR intrinsic')


##


_SPECS: ta.Mapping[str, SIntrinsicSpec] = frozendict({
    'cpy_incref': SIntrinsicSpec(name='cpy_incref', ret_ty=S_VOID),
    'cpy_decref': SIntrinsicSpec(name='cpy_decref', ret_ty=S_VOID),
    'cpy_sr_new': SIntrinsicSpec(name='cpy_sr_new', ret_ty=S_VOID_PTR),
    'cpy_sr_dup': SIntrinsicSpec(name='cpy_sr_dup', ret_ty=S_VOID_PTR),
    'cpy_sr_steal': SIntrinsicSpec(name='cpy_sr_steal', ret_ty=S_VOID_PTR),
    'cpy_sr_borrow': SIntrinsicSpec(name='cpy_sr_borrow', ret_ty=S_VOID_PTR),
    'cpy_sr_as_obj_borrow': SIntrinsicSpec(name='cpy_sr_as_obj_borrow', ret_ty=S_VOID_PTR),
    'cpy_sr_as_obj_steal': SIntrinsicSpec(name='cpy_sr_as_obj_steal', ret_ty=S_VOID_PTR),
    'cpy_sr_close': SIntrinsicSpec(name='cpy_sr_close', ret_ty=S_VOID),
    'cpy_sr_xclose': SIntrinsicSpec(name='cpy_sr_xclose', ret_ty=S_VOID),
    'cpy_sr_try_new_compare': SIntrinsicSpec(name='cpy_sr_try_new_compare', ret_ty=S_VOID_PTR),
    'cpy_sr_try_new_compare_strong': SIntrinsicSpec(name='cpy_sr_try_new_compare_strong', ret_ty=S_VOID_PTR),
    'cpy_casb': SIntrinsicSpec(name='cpy_casb', ret_ty=S_BOOL, num_const_args=2),
    'cpy_mutex_trylock': SIntrinsicSpec(name='cpy_mutex_trylock', ret_ty=S_BOOL),
    'cpy_mutex_unlock': SIntrinsicSpec(name='cpy_mutex_unlock', ret_ty=S_VOID),
    'cpy_f64_bits': SIntrinsicSpec(name='cpy_f64_bits', ret_ty=S_U64),
    'cpy_f64_from_bits': SIntrinsicSpec(name='cpy_f64_from_bits', ret_ty=S_F64),
})


class CpyMirIntrinsicHook(MirIntrinsicHook):
    """Translates `cpy_*` semantic intrinsics into `paal.cpy.ops.*` MIR `Macro` and mutex/CAS nodes."""

    def __init__(
            self,
            *,
            ob_mutex_offset: int | None = None,
            py_mutex_unlock: int | Value | None = None,
    ) -> None:
        super().__init__()

        self._ob_mutex_offset = ob_mutex_offset
        self._py_mutex_unlock = py_mutex_unlock
        self._lbl_seq = 0

    def _mutex_offset(self) -> int:
        if self._ob_mutex_offset is not None:
            return self._ob_mutex_offset

        from paal import _rt  # noqa: PLC0415

        return int(_rt.get_ll_layout()['ob_mutex_offset'])

    def _mutex_unlock_target(self) -> Value:
        if self._py_mutex_unlock is not None:
            return self._py_mutex_unlock if isinstance(self._py_mutex_unlock, Value) else Const(self._py_mutex_unlock)

        addr = ctypes.cast(ctypes.pythonapi.PyMutex_Unlock, ctypes.c_void_p).value
        if addr is None:
            raise LowerError('could not resolve PyMutex_Unlock address from ctypes.pythonapi')
        return Const(int(addr))

    def specs(self) -> ta.Mapping[str, SIntrinsicSpec]:
        return _SPECS

    def emit(
            self,
            b: FunctionBuilder,
            name: str,
            args: ta.Sequence[Value],
            const_args: ta.Sequence[ta.Any],
    ) -> Value | None:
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

        if name == 'cpy_sr_dup':
            dst = b.tmp()
            b.emit(SrDup(dst, (args[0], args[1])))
            return dst

        if name == 'cpy_sr_steal':
            dst = b.tmp()
            b.emit(SrSteal(dst, (args[0],)))
            return dst

        if name == 'cpy_sr_borrow':
            dst = b.tmp()
            b.emit(SrBorrow(dst, (args[0],)))
            return dst

        if name == 'cpy_sr_as_obj_borrow':
            dst = b.tmp()
            b.emit(SrAsObjBorrow(dst, (args[0],)))
            return dst

        if name == 'cpy_sr_as_obj_steal':
            dst = b.tmp()
            b.emit(SrAsObjSteal(dst, (args[0], args[1])))
            return dst

        if name == 'cpy_sr_close':
            b.emit(SrClose(None, (args[0], args[1])))
            return None

        if name == 'cpy_sr_xclose':
            b.emit(SrXClose(None, (args[0], args[1])))
            return None

        if name == 'cpy_sr_try_new_compare':
            dst = b.tmp()
            b.emit(SrTryNewCompare(dst, (args[0], args[1], args[2])))
            return dst

        if name == 'cpy_sr_try_new_compare_strong':
            owner = args[3] if len(args) > 3 else Const(0)
            dst = b.tmp()
            b.emit(SrTryNewCompareStrong(dst, (args[0], args[1], args[2], owner)))
            return dst

        if name == 'cpy_casb':
            return b.casb(args[0], int(const_args[0]), int(const_args[1]))

        if name == 'cpy_mutex_trylock':
            moff = self._mutex_offset()
            maddr = b.add(args[0], ScalarConst(moff), ty=Ty.L) if moff else args[0]
            return b.casb(maddr, 0, 1)

        if name == 'cpy_mutex_unlock':
            moff = self._mutex_offset()
            maddr = b.add(args[0], ScalarConst(moff), ty=Ty.L) if moff else args[0]
            unlocked = b.casb(maddr, 1, 0)
            self._lbl_seq += 1
            slow_lbl = f'cpy_munlock_slow_{self._lbl_seq}'
            done_lbl = f'cpy_munlock_done_{self._lbl_seq}'
            b.mark_cold(slow_lbl)
            b.jnz(unlocked, done_lbl, slow_lbl)
            b.block(slow_lbl, cold=True)
            b.call(self._mutex_unlock_target(), [(Ty.L, maddr)], ty=None)
            b.jmp(done_lbl)
            b.block(done_lbl)
            return None

        if name == 'cpy_f64_bits':
            return b.bits(args[0])

        if name == 'cpy_f64_from_bits':
            return b.from_bits(args[0])

        raise LowerError(f'unknown CPython MIR intrinsic: {name!r}')
