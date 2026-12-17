"""
ThreadSanitizer (TSan) MIR instrumentation pass.

When running on a TSan-instrumented CPython + ``paal._rt`` build (``_rt.get_tsan_addrs()`` is non-None), every MIR
function lowered to machine code is rewritten right before QBE emission so TSan sees:

- Function entry/exit (``__tsan_func_entry(retaddr)`` / ``__tsan_func_exit()``) for stack traces.
- Plain non-atomic loads/stores (``__tsan_read1`` / ``__tsan_unaligned_read{2,4,8}`` and ``write`` counterparts).
- Atomic loads/stores (``ldarl``, ``stlrl``, ``stlrb``, and MIR ``Load``/``Store`` tagged ``atomic='relaxed'|...``)
  replaced with ``__tsan_atomic{8,16,32,64}_{load,store}`` so TSan tracks both relaxed atomics and acquire/release
  happens-before edges.
- Atomic byte compare-and-swap (``CasB``) replaced with ``__tsan_atomic8_compare_exchange_val`` so ``PyMutex`` and
  generator frame-state transitions establish happens-before edges cleanly.

Because this runs on MIR before QBE, it works identically on amd64 and arm64, keeps QBE's thread-private spill slots
uninstrumented, preserves ``via_text=False == via_text=True``, and is a complete no-op on normal non-TSan builds.
"""
import typing as ta

from .. import _rt
from ..utils import check
from .nodes import Alloc
from .nodes import Arg
from .nodes import Block
from .nodes import Call
from .nodes import CasB
from .nodes import Cmp
from .nodes import ColdExit
from .nodes import Comment
from .nodes import Const
from .nodes import Conv
from .nodes import Function
from .nodes import Inst
from .nodes import Load
from .nodes import Ret
from .nodes import RetAddr
from .nodes import Store
from .nodes import Temp
from .nodes import Ty


##


# ABI constants from <sanitizer/tsan_interface_atomic.h> (__tsan_memory_order).
_MO_RELAXED = 0
_MO_ACQUIRE = 2
_MO_RELEASE = 3
_MO_SEQ_CST = 5

_TSAN_UNSET: ta.Any = object()
_TSAN_ADDRS_CACHE: ta.Any = _TSAN_UNSET


def tsan_addrs() -> ta.Mapping[str, int] | None:
    global _TSAN_ADDRS_CACHE
    if _TSAN_ADDRS_CACHE is _TSAN_UNSET:
        _TSAN_ADDRS_CACHE = _rt.get_tsan_addrs()
    return _TSAN_ADDRS_CACHE


def _load_size(inst: Load) -> int:
    op = inst.op
    if op in ('loadsb', 'loadub'):
        return 1
    if op in ('loadsh', 'loaduh'):
        return 2
    if op in ('loadsw', 'loaduw', 'loadw', 'loads'):
        return 4
    if op in ('loadl', 'loadd', 'ldarl'):
        return 8
    if op is None:
        return 4 if inst.ty in (Ty.W, Ty.S) else 8
    raise ValueError(f'unsupported Load op for TSan: {op!r}')


def _store_size(inst: Store) -> int:
    op = inst.op
    if op in ('storeb', 'stlrb'):
        return 1
    if op == 'storeh':
        return 2
    if op in ('storew', 'stores'):
        return 4
    if op in ('storel', 'stored', 'stlrl'):
        return 8
    if op is None:
        return 4 if inst.ty in (Ty.W, Ty.S) else 8
    raise ValueError(f'unsupported Store op for TSan: {op!r}')


def _read_sym(size: int) -> str:
    if size == 1:
        return 'read1'
    if size == 2:
        return 'unaligned_read2'
    if size == 4:
        return 'unaligned_read4'
    if size == 8:
        return 'unaligned_read8'
    raise ValueError(size)


def _write_sym(size: int) -> str:
    if size == 1:
        return 'write1'
    if size == 2:
        return 'unaligned_write2'
    if size == 4:
        return 'unaligned_write4'
    if size == 8:
        return 'unaligned_write8'
    raise ValueError(size)


def _atomic_load_sym(size: int) -> str:
    if size == 1:
        return 'atomic8_load'
    if size == 2:
        return 'atomic16_load'
    if size == 4:
        return 'atomic32_load'
    if size == 8:
        return 'atomic64_load'
    raise ValueError(size)


def _atomic_store_sym(size: int) -> str:
    if size == 1:
        return 'atomic8_store'
    if size == 2:
        return 'atomic16_store'
    if size == 4:
        return 'atomic32_store'
    if size == 8:
        return 'atomic64_store'
    raise ValueError(size)


def instrument_tsan(
        fn: Function,
        addrs: ta.Mapping[str, int] | None = None,
) -> Function:
    """Return a TSan-instrumented copy of ``fn`` (or ``fn`` itself when TSan is disabled)."""

    if addrs is None:
        addrs = tsan_addrs()
    if addrs is None or not fn.blocks:
        return fn

    n_tmp = 0

    def fresh() -> Temp:
        nonlocal n_tmp
        n_tmp += 1
        return Temp(f'_tsan{n_tmp}')

    func_entry_fn = Const(addrs['func_entry'])
    func_exit_fn = Const(addrs['func_exit'])
    cas8_fn = Const(addrs['atomic8_cas_val'])

    new_blocks: list[Block] = []
    for b_idx, blk in enumerate(fn.blocks):
        out: list[Inst] = []
        entered = b_idx != 0

        def emit_entry() -> None:
            nonlocal entered
            if not entered:
                ra = fresh()
                out.append(RetAddr(ra))
                out.append(Call(None, None, func_entry_fn, (Arg(Ty.L, ra),)))
                entered = True

        for inst in blk.insts:
            # Keep QBE start-block Allocs (and leading comments) ahead of __tsan_func_entry.
            if not entered and not isinstance(inst, (Alloc, Comment)):
                emit_entry()

            if isinstance(inst, Load):
                size = _load_size(inst)
                mo: int | None = None
                if inst.op == 'ldarl' or inst.atomic == 'acquire':
                    mo = _MO_ACQUIRE
                elif inst.atomic == 'relaxed':
                    mo = _MO_RELAXED

                if mo is not None:
                    sym_fn = Const(addrs[_atomic_load_sym(size)])
                    args = (Arg(Ty.L, inst.addr), Arg(Ty.W, Const(mo)))
                    if size == 8:
                        if inst.ty is Ty.D:
                            raw = fresh()
                            out.append(Call(raw, Ty.L, sym_fn, args))
                            out.append(Conv(inst.dst, Ty.D, 'cast', raw))
                        else:
                            out.append(Call(inst.dst, Ty.L, sym_fn, args))
                    elif size == 4:
                        if inst.ty is Ty.W:
                            out.append(Call(inst.dst, Ty.W, sym_fn, args))
                        elif inst.ty is Ty.S:
                            raw = fresh()
                            out.append(Call(raw, Ty.W, sym_fn, args))
                            out.append(Conv(inst.dst, Ty.S, 'cast', raw))
                        else:
                            raw = fresh()
                            out.append(Call(raw, Ty.W, sym_fn, args))
                            ext = 'extsw' if inst.op == 'loadsw' else 'extuw'
                            out.append(Conv(inst.dst, Ty.L, ext, raw))
                    elif size == 2:
                        raw = fresh()
                        out.append(Call(raw, Ty.W, sym_fn, args))
                        ext = 'extsh' if inst.op == 'loadsh' else 'extuh'
                        out.append(Conv(inst.dst, inst.ty, ext, raw))
                    else:
                        raw = fresh()
                        out.append(Call(raw, Ty.W, sym_fn, args))
                        ext = 'extsb' if inst.op == 'loadsb' else 'extub'
                        out.append(Conv(inst.dst, inst.ty, ext, raw))
                else:
                    read_fn = Const(addrs[_read_sym(size)])
                    out.append(Call(None, None, read_fn, (Arg(Ty.L, inst.addr),)))
                    out.append(inst)

            elif isinstance(inst, Store):
                size = _store_size(inst)
                mo = None
                if inst.op in ('stlrl', 'stlrb') or inst.atomic == 'release':
                    mo = _MO_RELEASE
                elif inst.atomic == 'relaxed':
                    mo = _MO_RELAXED

                if mo is not None:
                    sym_fn = Const(addrs[_atomic_store_sym(size)])
                    val = inst.val
                    if size == 8:
                        if inst.ty is Ty.D:
                            raw = fresh()
                            out.append(Conv(raw, Ty.L, 'cast', val))
                            val = raw
                        val_ty = Ty.L
                    else:
                        if inst.ty is Ty.S:
                            raw = fresh()
                            out.append(Conv(raw, Ty.W, 'cast', val))
                            val = raw
                        val_ty = Ty.W
                    out.append(Call(
                        None,
                        None,
                        sym_fn,
                        (Arg(Ty.L, inst.addr), Arg(val_ty, val), Arg(Ty.W, Const(mo))),
                    ))
                else:
                    write_fn = Const(addrs[_write_sym(size)])
                    out.append(Call(None, None, write_fn, (Arg(Ty.L, inst.addr),)))
                    out.append(inst)

            elif isinstance(inst, CasB):
                packed = check.isinstance(inst.packed, Const).value
                exp = packed & 0xFF
                des = (packed >> 8) & 0xFF
                exp_s8 = exp - 256 if exp >= 128 else exp
                des_s8 = des - 256 if des >= 128 else des
                raw = fresh()
                out.append(Call(
                    raw,
                    Ty.W,
                    cas8_fn,
                    (
                        Arg(Ty.L, inst.addr),
                        Arg(Ty.W, Const(exp_s8)),
                        Arg(Ty.W, Const(des_s8)),
                        Arg(Ty.W, Const(_MO_SEQ_CST)),
                        Arg(Ty.W, Const(_MO_ACQUIRE)),
                    ),
                ))
                ext_u8 = fresh()
                out.append(Conv(ext_u8, Ty.W, 'extub', raw))
                out.append(Cmp(inst.dst, Ty.W, 'ceqw', ext_u8, Const(exp)))

            else:
                out.append(inst)

        if not entered:
            emit_entry()

        if isinstance(blk.term, (Ret, ColdExit)):
            out.append(Call(None, None, func_exit_fn, ()))

        new_blocks.append(Block(blk.label, out, blk.term, cold=blk.cold, loop=blk.loop))

    return Function(fn.name, fn.ret, list(fn.params), new_blocks, meta=dict(fn.meta))
