"""
AddressSanitizer (ASan) MIR instrumentation pass.

When running on an ASan-instrumented CPython + ``paal._rt`` build (``_rt.get_asan_addrs()`` is non-None), every MIR
function lowered to machine code is rewritten right before QBE emission so ASan checks:

- All loads (plain and atomic, 1/2/4/8 bytes, int and float) via ``__asan_load1_noabort`` (1 byte) and
  ``__asan_loadN_noabort`` (2/4/8 bytes, catching both aligned and unaligned granule-straddling overflows).
- All stores (plain and atomic, 1/2/4/8 bytes, int and float) via ``__asan_store1_noabort`` (1 byte) and
  ``__asan_storeN_noabort`` (2/4/8 bytes).
- Atomic byte compare-and-swap (``CasB``) via ``__asan_store1_noabort`` before the hardware CAS.
- Start-block stack allocations (``Alloc``) packed into a single 8-byte-aligned stack buffer separated by 16-byte
  poisoned ASan redzones, with exact byte-level unpoisoning per slot on entry and full-buffer unpoisoning before every
  ``Ret`` so stack buffer overflows and underflows in JIT frames are caught without polluting subsequent frames.

Because this runs on MIR before QBE, it works identically on amd64 and arm64, leaves QBE's private spill slots
uninstrumented, preserves ``via_text=False == via_text=True``, respects ``ASAN_OPTIONS=halt_on_error={0,1}``, and is a
complete no-op on normal non-ASan builds.
"""
import typing as ta

from .. import _rt
from .nodes import Add
from .nodes import Alloc
from .nodes import And
from .nodes import Arg
from .nodes import Block
from .nodes import Call
from .nodes import CasB
from .nodes import ColdExit
from .nodes import Comment
from .nodes import Const
from .nodes import Function
from .nodes import Inst
from .nodes import Load
from .nodes import Ret
from .nodes import Store
from .nodes import Temp
from .nodes import Ty


##


# Two 8-byte ASan shadow granules before the first slot, between slots, and after the last slot.
_STACK_REDZONE = 16

_ASAN_UNSET: ta.Any = object()
_ASAN_ADDRS_CACHE: ta.Any = _ASAN_UNSET


def asan_addrs() -> ta.Mapping[str, int] | None:
    global _ASAN_ADDRS_CACHE
    if _ASAN_ADDRS_CACHE is _ASAN_UNSET:
        _ASAN_ADDRS_CACHE = _rt.get_asan_addrs()
    return _ASAN_ADDRS_CACHE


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
    raise ValueError(f'unsupported Load op for ASan: {op!r}')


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
    raise ValueError(f'unsupported Store op for ASan: {op!r}')


def instrument_asan(
        fn: Function,
        addrs: ta.Mapping[str, int] | None = None,
) -> Function:
    """Return an ASan-instrumented copy of ``fn`` (or ``fn`` itself when ASan is disabled)."""

    if addrs is None:
        addrs = asan_addrs()
    if addrs is None or not fn.blocks:
        return fn

    n_tmp = 0

    def fresh() -> Temp:
        nonlocal n_tmp
        n_tmp += 1
        return Temp(f'_asan{n_tmp}')

    load1_fn = Const(addrs['load1'])
    loadn_fn = Const(addrs['loadN'])
    store1_fn = Const(addrs['store1'])
    storen_fn = Const(addrs['storeN'])
    poison_fn = Const(addrs['poison'])
    unpoison_fn = Const(addrs['unpoison'])

    # Pack all positive-size start-block Allocs into one 8-byte-aligned redzoned stack buffer.
    slot_entries: list[tuple[Temp, int, int]] = []
    total_alloc = 0
    off = _STACK_REDZONE
    for inst in fn.blocks[0].insts:
        if isinstance(inst, Alloc) and inst.size > 0:
            slot_entries.append((inst.dst, off, inst.size))
            padded = (inst.size + 7) & ~7
            off += padded + _STACK_REDZONE
    if slot_entries:
        total_alloc = off

    stack_base: Temp | None = None
    new_blocks: list[Block] = []
    for b_idx, blk in enumerate(fn.blocks):
        out: list[Inst] = []
        setup_done = b_idx != 0 or not slot_entries

        def emit_stack_setup() -> None:
            nonlocal setup_done, stack_base
            if not setup_done:
                raw = fresh()
                out.append(Alloc(raw, total_alloc + 8))
                raw_plus = fresh()
                out.append(Add(raw_plus, Ty.L, raw, Const(7)))
                base = fresh()
                out.append(And(base, Ty.L, raw_plus, Const(-8)))
                out.append(Call(None, None, poison_fn, (Arg(Ty.L, base), Arg(Ty.L, Const(total_alloc)))))
                for slot_dst, slot_off, slot_size in slot_entries:
                    out.append(Add(slot_dst, Ty.L, base, Const(slot_off)))
                    out.append(Call(None, None, unpoison_fn, (Arg(Ty.L, slot_dst), Arg(Ty.L, Const(slot_size)))))
                stack_base = base
                setup_done = True

        for inst in blk.insts:
            if b_idx == 0 and isinstance(inst, Alloc) and inst.size > 0:
                continue

            if not setup_done and not isinstance(inst, Comment):
                emit_stack_setup()

            if isinstance(inst, Load):
                size = _load_size(inst)
                if size == 1:
                    out.append(Call(None, None, load1_fn, (Arg(Ty.L, inst.addr),)))
                else:
                    out.append(Call(None, None, loadn_fn, (Arg(Ty.L, inst.addr), Arg(Ty.L, Const(size)))))
                out.append(inst)

            elif isinstance(inst, Store):
                size = _store_size(inst)
                if size == 1:
                    out.append(Call(None, None, store1_fn, (Arg(Ty.L, inst.addr),)))
                else:
                    out.append(Call(None, None, storen_fn, (Arg(Ty.L, inst.addr), Arg(Ty.L, Const(size)))))
                out.append(inst)

            elif isinstance(inst, CasB):
                out.append(Call(None, None, store1_fn, (Arg(Ty.L, inst.addr),)))
                out.append(inst)

            else:
                out.append(inst)

        if not setup_done:
            emit_stack_setup()

        if stack_base is not None and isinstance(blk.term, (Ret, ColdExit)):
            out.append(Call(None, None, unpoison_fn, (Arg(Ty.L, stack_base), Arg(Ty.L, Const(total_alloc)))))

        new_blocks.append(Block(blk.label, out, blk.term, cold=blk.cold, loop=blk.loop))

    return Function(fn.name, fn.ret, list(fn.params), new_blocks, meta=dict(fn.meta))
