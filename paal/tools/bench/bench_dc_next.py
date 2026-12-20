# ruff: noqa: SLF001, S101
"""
Durable benchmark & HIR-inspection suite for candidate next-generation pure-Python dataclass & container layouts.

Develops against **hand-written expansions** of what future dataclass codegen could produce (without modifying
`paal/utils/dataclasses/`), comparing stock Python slotted classes and PAAL's current `no_gc`+unboxed
self-accel champion against pure-Python (zero `__paal__` annotations) candidates:

  1. `ins_vec`   — Block instruction lists (`Blk.ins`, QBE-realistic ~4.1 ins/block distribution:
                   85% 1-4 ins, 12% 5-8 ins, 3% 9-40 ins):
                     - `slot_dc`:         pure-Python slotted `InsSlot` inside `list`
                     - `nogc_unboxed`:    current self-accel champion (`no_gc` + unboxed C members)
                     - `flat_soa`:        hand-written lean `array.array` SoA + lightweight view (`_s`, `_i`)
                     - `flat_soa_idx`:    same `array.array` SoA accessed via direct indexed methods
                     - `adaptive_soa`:    small inline 4-slot storage promoting seamlessly to `FlatSoA` on > 4 ins
                     - `dense_vec4_box`:  pure-Python inline `SmallVec4` storing boxed `InsSlot`s inline + `list`
                     - `dense_vec4_flat`: pure-Python flattened-column inline `SmallVec4` (4 `Ins` inline scalars +
                                          `FlatSoA` overflow + virtualizable view)
                     - `dense_vec8_flat`: pure-Python flattened-column inline `SmallVec8` (8 `Ins` inline scalars +
                                          `FlatSoA` overflow; covers 97% of QBE blocks with 0 secondary allocs)

  2. `tmp_table` — Dense large record table (`Fn.tmp`, 10,000 entries, 14 int fields + `name: str`):
                     - `slot_dc`, `nogc_unboxed`, `flat_soa_view`, `adaptive_soa_view`, `flat_soa_idx`

  3. `replace`   — Immutable value updates (`Jmp(type, arg, bit, flags)` + `Node8` + inlined parent `Blk.jmp`):
                     - `stdlib_dc_replace`:        `dataclasses.replace(obj, ...)`
                     - `kwargs_replace`:           hand-written `def replace(self, **kw)`
                     - `sentinel_replace`:         specialized non-`**kwargs` `replace(*, type=_MISSING, ...)`
                     - `with_method`:              hand-written `with_type_arg(type, arg)`
                     - `positional_copy`:          explicit `Jmp(new_t, new_a, obj.bit, obj.flags)`
                     - `inlined_parent_sentinel`:  `blk.jmp = blk.jmp.replace(type=..., arg=...)` on inline-expanded
                                                   parent `Blk` (testing 0-alloc PEA + sentinel folding!)

  4. `synth_qbe` — End-to-end synthetic QBE mini-compiler pipeline (build -> fill_use -> live_scan ->
                   isel_mutate -> jmp_replace -> rega_reset -> dispose) + GC object delta & `gc.collect()` pause:
                     - `baseline_py` vs `current_nogc` vs `pure_py_next_sv4` vs `pure_py_next_sv8`

Usage:
    python -m paal.tools.bench_dc_next                              # full ceval vs HIR table
    python -m paal.tools.bench_dc_next --group ins_vec              # single group
    python -m paal.tools.bench_dc_next --inspect                    # dump HIR IR metrics per kernel
    python -m paal.tools.bench_dc_next --mode hir --group replace   # HIR only
    python -m paal.tools.bench_dc_next --scale 0.1                  # fast smoke scale
"""
import argparse
import array
import dataclasses as std_dc
import gc
import json
import re
import struct
import subprocess
import sys
import time
import typing as ta

from ... import get_code_state
from ... import get_compiled_metadata
from ... import install
from ... import shutdown
from ...testing import wait_jit_idle
from ...utils import dataclasses as paal_dc


##
# Deterministic workload specs (QBE-realistic distributions)


def make_block_sizes(n_blocks: int) -> list[int]:
    """
    Generate QBE-realistic block instruction counts:
      - ~85% in [1..4]
      - ~12% in [5..8]
      - ~3%  in [9..40]
    Mean is ~4.1 instructions per block.
    """

    sizes: list[int] = []
    state = 0x1234567
    for _ in range(n_blocks):
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        bucket = state % 100
        if bucket < 20:
            n = 1
        elif bucket < 45:
            n = 2
        elif bucket < 68:
            n = 3
        elif bucket < 85:
            n = 4
        elif bucket < 97:
            n = 5 + ((state >> 8) & 3)
        else:
            n = 9 + ((state >> 8) % 32)
        sizes.append(n)
    return sizes


def make_scatter_indices(n_ops: int, n_tmps: int) -> array.array[int]:
    out: array.array[int] = array.array('i')
    state = 0x9E3779B
    for _ in range(n_ops):
        state = (state * 1664525 + 1013904223) & 0x7FFFFFFF
        out.append(state % n_tmps)
    return out


##
# Group 1: Instruction record & container shapes (`Blk.ins`)


class InsSlot:
    """Baseline stock pure-Python slotted record (zero `__paal__`)."""

    __slots__ = ('op', 'cls', 'to', 'arg0', 'arg1', 'iid')

    def __init__(self, op: int, cls: int, to: int, arg0: int, arg1: int, iid: int) -> None:
        self.op = op
        self.cls = cls
        self.to = to
        self.arg0 = arg0
        self.arg1 = arg1
        self.iid = iid


@paal_dc.dataclass(slots=True)
@paal_dc.class_options(no_gc=True, unboxed=True)
class InsNoGc:
    """Current self-accel champion: `no_gc` + unboxed C members."""

    op: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    cls: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    to: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='u32')
    arg0: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='u32')
    arg1: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='u32')
    iid: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')


class FlatInsView:
    """Hand-written next-gen pure-Python SoA view (zero reflection, direct `@property` column access)."""

    __slots__ = ('_s', '_i')

    def __init__(self, storage: FlatInsSoa, idx: int) -> None:
        self._s = storage
        self._i = idx

    @property
    def op(self) -> int:
        return self._s._op[self._i]

    @op.setter
    def op(self, v: int) -> None:
        self._s._op[self._i] = v

    @property
    def cls(self) -> int:
        return self._s._cls[self._i]

    @cls.setter
    def cls(self, v: int) -> None:
        self._s._cls[self._i] = v

    @property
    def to(self) -> int:
        return self._s._to[self._i]

    @to.setter
    def to(self, v: int) -> None:
        self._s._to[self._i] = v

    @property
    def arg0(self) -> int:
        return self._s._arg0[self._i]

    @arg0.setter
    def arg0(self, v: int) -> None:
        self._s._arg0[self._i] = v

    @property
    def arg1(self) -> int:
        return self._s._arg1[self._i]

    @arg1.setter
    def arg1(self, v: int) -> None:
        self._s._arg1[self._i] = v

    @property
    def iid(self) -> int:
        return self._s._iid[self._i]

    @iid.setter
    def iid(self, v: int) -> None:
        self._s._iid[self._i] = v


class FlatInsSoa:
    """Hand-written pure-Python columnar SoA storage backed by `array.array`."""

    __slots__ = ('_op', '_cls', '_to', '_arg0', '_arg1', '_iid')

    def __init__(self) -> None:
        self._op: array.array[int] = array.array('i')
        self._cls: array.array[int] = array.array('i')
        self._to: array.array[int] = array.array('I')
        self._arg0: array.array[int] = array.array('I')
        self._arg1: array.array[int] = array.array('I')
        self._iid: array.array[int] = array.array('i')

    def __len__(self) -> int:
        return len(self._op)

    def append_fields(self, op: int, cls: int, to: int, arg0: int, arg1: int, iid: int) -> None:
        self._op.append(op)
        self._cls.append(cls)
        self._to.append(to)
        self._arg0.append(arg0)
        self._arg1.append(arg1)
        self._iid.append(iid)

    def __getitem__(self, idx: int) -> FlatInsView:
        return FlatInsView(self, idx)


class DenseVec4Boxed:
    """
    Hand-written pure-Python inline `SmallVec4[InsSlot]`: stores up to 4 boxed `InsSlot` elements directly
    in inline slots (`_e0.._e3`), allocating an `_overflow` list only when `len > 4` (~15% of QBE blocks).
    """

    __slots__ = ('_len', '_e0', '_e1', '_e2', '_e3', '_overflow')

    def __init__(self) -> None:
        self._len = 0
        self._e0: InsSlot | None = None
        self._e1: InsSlot | None = None
        self._e2: InsSlot | None = None
        self._e3: InsSlot | None = None
        self._overflow: list[InsSlot] | None = None

    def __len__(self) -> int:
        return self._len

    def append(self, item: InsSlot) -> None:
        n = self._len
        if n == 0:
            self._e0 = item
        elif n == 1:
            self._e1 = item
        elif n == 2:
            self._e2 = item
        elif n == 3:
            self._e3 = item
        else:
            ov = self._overflow
            if ov is None:
                ov = []
                self._overflow = ov
            ov.append(item)
        self._len = n + 1

    def __getitem__(self, idx: int) -> InsSlot:
        if idx == 0:
            e = self._e0
            assert e is not None
            return e

        if idx == 1:
            e = self._e1
            assert e is not None
            return e

        if idx == 2:
            e = self._e2
            assert e is not None
            return e

        if idx == 3:
            e = self._e3
            assert e is not None
            return e

        ov = self._overflow
        assert ov is not None
        return ov[idx - 4]


class FlatSmallVec4View:
    """Virtualizable pure-Python view over `FlatSmallVec4`."""

    __slots__ = ('_v', '_i')

    def __init__(self, vec: FlatSmallVec4, idx: int) -> None:
        self._v = vec
        self._i = idx

    @property
    def op(self) -> int:
        return self._v.get_op(self._i)

    @op.setter
    def op(self, val: int) -> None:
        self._v.set_op(self._i, val)

    @property
    def cls(self) -> int:
        return self._v.get_cls(self._i)

    @property
    def to(self) -> int:
        return self._v.get_to(self._i)

    @to.setter
    def to(self, val: int) -> None:
        self._v.set_to(self._i, val)

    @property
    def arg0(self) -> int:
        return self._v.get_arg0(self._i)

    @arg0.setter
    def arg0(self, val: int) -> None:
        self._v.set_arg0(self._i, val)

    @property
    def arg1(self) -> int:
        return self._v.get_arg1(self._i)

    @arg1.setter
    def arg1(self, val: int) -> None:
        self._v.set_arg1(self._i, val)

    @property
    def iid(self) -> int:
        return self._v.get_iid(self._i)


class FlatSmallVec4:
    """
    Hand-written pure-Python flattened-column inline `DenseVec4`:
    Stores 4 `Ins` records completely inline as scalar attributes (`_op0.._op3`, etc.), with a `FlatInsSoa`
    overflow only when `len > 4`. Zero `Ins` heap objects AND zero `list`/`array` allocations for 85% of blocks!
    """

    __slots__ = (
        '_len',
        '_op0', '_op1', '_op2', '_op3',
        '_cls0', '_cls1', '_cls2', '_cls3',
        '_to0', '_to1', '_to2', '_to3',
        '_a0_0', '_a0_1', '_a0_2', '_a0_3',
        '_a1_0', '_a1_1', '_a1_2', '_a1_3',
        '_iid0', '_iid1', '_iid2', '_iid3',
        '_ov',
    )

    def __init__(self) -> None:
        self._len = 0
        self._op0 = self._op1 = self._op2 = self._op3 = 0
        self._cls0 = self._cls1 = self._cls2 = self._cls3 = 0
        self._to0 = self._to1 = self._to2 = self._to3 = 0
        self._a0_0 = self._a0_1 = self._a0_2 = self._a0_3 = 0
        self._a1_0 = self._a1_1 = self._a1_2 = self._a1_3 = 0
        self._iid0 = self._iid1 = self._iid2 = self._iid3 = 0
        self._ov: FlatInsSoa | None = None

    def __len__(self) -> int:
        return self._len

    def append_fields(self, op: int, cls: int, to: int, arg0: int, arg1: int, iid: int) -> None:
        n = self._len
        if n == 0:
            self._op0 = op
            self._cls0 = cls
            self._to0 = to
            self._a0_0 = arg0
            self._a1_0 = arg1
            self._iid0 = iid

        elif n == 1:
            self._op1 = op
            self._cls1 = cls
            self._to1 = to
            self._a0_1 = arg0
            self._a1_1 = arg1
            self._iid1 = iid

        elif n == 2:
            self._op2 = op
            self._cls2 = cls
            self._to2 = to
            self._a0_2 = arg0
            self._a1_2 = arg1
            self._iid2 = iid

        elif n == 3:
            self._op3 = op
            self._cls3 = cls
            self._to3 = to
            self._a0_3 = arg0
            self._a1_3 = arg1
            self._iid3 = iid

        else:
            ov = self._ov
            if ov is None:
                ov = FlatInsSoa()
                self._ov = ov
            ov.append_fields(op, cls, to, arg0, arg1, iid)

        self._len = n + 1

    def get_op(self, i: int) -> int:
        if i == 0:
            return self._op0
        if i == 1:
            return self._op1
        if i == 2:
            return self._op2
        if i == 3:
            return self._op3
        ov = self._ov
        assert ov is not None
        return ov._op[i - 4]

    def set_op(self, i: int, v: int) -> None:
        if i == 0:
            self._op0 = v
        elif i == 1:
            self._op1 = v
        elif i == 2:
            self._op2 = v
        elif i == 3:
            self._op3 = v
        else:
            ov = self._ov
            assert ov is not None
            ov._op[i - 4] = v

    def get_cls(self, i: int) -> int:
        if i == 0:
            return self._cls0
        if i == 1:
            return self._cls1
        if i == 2:
            return self._cls2
        if i == 3:
            return self._cls3
        ov = self._ov
        assert ov is not None
        return ov._cls[i - 4]

    def get_to(self, i: int) -> int:
        if i == 0:
            return self._to0
        if i == 1:
            return self._to1
        if i == 2:
            return self._to2
        if i == 3:
            return self._to3
        ov = self._ov
        assert ov is not None
        return ov._to[i - 4]

    def set_to(self, i: int, v: int) -> None:
        if i == 0:
            self._to0 = v
        elif i == 1:
            self._to1 = v
        elif i == 2:
            self._to2 = v
        elif i == 3:
            self._to3 = v
        else:
            ov = self._ov
            assert ov is not None
            ov._to[i - 4] = v

    def get_arg0(self, i: int) -> int:
        if i == 0:
            return self._a0_0
        if i == 1:
            return self._a0_1
        if i == 2:
            return self._a0_2
        if i == 3:
            return self._a0_3
        ov = self._ov
        assert ov is not None
        return ov._arg0[i - 4]

    def set_arg0(self, i: int, v: int) -> None:
        if i == 0:
            self._a0_0 = v
        elif i == 1:
            self._a0_1 = v
        elif i == 2:
            self._a0_2 = v
        elif i == 3:
            self._a0_3 = v
        else:
            ov = self._ov
            assert ov is not None
            ov._arg0[i - 4] = v

    def get_arg1(self, i: int) -> int:
        if i == 0:
            return self._a1_0
        if i == 1:
            return self._a1_1
        if i == 2:
            return self._a1_2
        if i == 3:
            return self._a1_3
        ov = self._ov
        assert ov is not None
        return ov._arg1[i - 4]

    def set_arg1(self, i: int, v: int) -> None:
        if i == 0:
            self._a1_0 = v
        elif i == 1:
            self._a1_1 = v
        elif i == 2:
            self._a1_2 = v
        elif i == 3:
            self._a1_3 = v
        else:
            ov = self._ov
            assert ov is not None
            ov._arg1[i - 4] = v

    def get_iid(self, i: int) -> int:
        if i == 0:
            return self._iid0
        if i == 1:
            return self._iid1
        if i == 2:
            return self._iid2
        if i == 3:
            return self._iid3
        ov = self._ov
        assert ov is not None
        return ov._iid[i - 4]

    def __getitem__(self, idx: int) -> FlatSmallVec4View:
        return FlatSmallVec4View(self, idx)


class AdaptiveInsSoaView:
    """View for `AdaptiveInsSoa` (handles both inline small mode and promoted `FlatInsSoa` mode)."""

    __slots__ = ('_a', '_i')

    def __init__(self, cont: AdaptiveInsSoa, idx: int) -> None:
        self._a = cont
        self._i = idx

    @property
    def op(self) -> int:
        return self._a.get_op(self._i)

    @property
    def cls(self) -> int:
        return self._a.get_cls(self._i)

    @property
    def to(self) -> int:
        return self._a.get_to(self._i)

    @to.setter
    def to(self, v: int) -> None:
        self._a.set_to(self._i, v)

    @property
    def arg0(self) -> int:
        return self._a.get_arg0(self._i)

    @arg0.setter
    def arg0(self, v: int) -> None:
        self._a.set_arg0(self._i, v)

    @property
    def arg1(self) -> int:
        return self._a.get_arg1(self._i)

    @arg1.setter
    def arg1(self, v: int) -> None:
        self._a.set_arg1(self._i, v)

    @property
    def iid(self) -> int:
        return self._a.get_iid(self._i)


class AdaptiveInsSoa:
    """
    Hand-written pure-Python Adaptive SoA:
    Stores up to 4 records inline in flat slots (`_soa is None`) and seamlessly promotes ALL records
    into a contiguous `FlatInsSoa` (`self._soa`) once `len > 4` (so large containers have zero split-indexing!).
    """

    __slots__ = (
        '_len',
        '_soa',
        '_op0', '_op1', '_op2', '_op3',
        '_cls0', '_cls1', '_cls2', '_cls3',
        '_to0', '_to1', '_to2', '_to3',
        '_a0_0', '_a0_1', '_a0_2', '_a0_3',
        '_a1_0', '_a1_1', '_a1_2', '_a1_3',
        '_iid0', '_iid1', '_iid2', '_iid3',
    )

    def __init__(self) -> None:
        self._len = 0
        self._soa: FlatInsSoa | None = None
        self._op0 = self._op1 = self._op2 = self._op3 = 0
        self._cls0 = self._cls1 = self._cls2 = self._cls3 = 0
        self._to0 = self._to1 = self._to2 = self._to3 = 0
        self._a0_0 = self._a0_1 = self._a0_2 = self._a0_3 = 0
        self._a1_0 = self._a1_1 = self._a1_2 = self._a1_3 = 0
        self._iid0 = self._iid1 = self._iid2 = self._iid3 = 0

    def __len__(self) -> int:
        return self._len

    def _promote(self) -> FlatInsSoa:
        s = FlatInsSoa()
        s.append_fields(self._op0, self._cls0, self._to0, self._a0_0, self._a1_0, self._iid0)
        s.append_fields(self._op1, self._cls1, self._to1, self._a0_1, self._a1_1, self._iid1)
        s.append_fields(self._op2, self._cls2, self._to2, self._a0_2, self._a1_2, self._iid2)
        s.append_fields(self._op3, self._cls3, self._to3, self._a0_3, self._a1_3, self._iid3)
        self._soa = s
        return s

    def append_fields(self, op: int, cls: int, to: int, arg0: int, arg1: int, iid: int) -> None:
        s = self._soa
        if s is not None:
            s.append_fields(op, cls, to, arg0, arg1, iid)
            self._len += 1
            return

        n = self._len
        if n == 0:
            self._op0 = op
            self._cls0 = cls
            self._to0 = to
            self._a0_0 = arg0
            self._a1_0 = arg1
            self._iid0 = iid
            self._len = 1

        elif n == 1:
            self._op1 = op
            self._cls1 = cls
            self._to1 = to
            self._a0_1 = arg0
            self._a1_1 = arg1
            self._iid1 = iid
            self._len = 2

        elif n == 2:
            self._op2 = op
            self._cls2 = cls
            self._to2 = to
            self._a0_2 = arg0
            self._a1_2 = arg1
            self._iid2 = iid
            self._len = 3

        elif n == 3:
            self._op3 = op
            self._cls3 = cls
            self._to3 = to
            self._a0_3 = arg0
            self._a1_3 = arg1
            self._iid3 = iid
            self._len = 4

        else:
            s = self._promote()
            s.append_fields(op, cls, to, arg0, arg1, iid)
            self._len = 5

    def get_op(self, i: int) -> int:
        s = self._soa
        if s is not None:
            return s._op[i]
        if i == 0:
            return self._op0
        if i == 1:
            return self._op1
        if i == 2:
            return self._op2
        return self._op3

    def get_cls(self, i: int) -> int:
        s = self._soa
        if s is not None:
            return s._cls[i]
        if i == 0:
            return self._cls0
        if i == 1:
            return self._cls1
        if i == 2:
            return self._cls2
        return self._cls3

    def get_to(self, i: int) -> int:
        s = self._soa
        if s is not None:
            return s._to[i]
        if i == 0:
            return self._to0
        if i == 1:
            return self._to1
        if i == 2:
            return self._to2
        return self._to3

    def set_to(self, i: int, v: int) -> None:
        s = self._soa
        if s is not None:
            s._to[i] = v
            return
        if i == 0:
            self._to0 = v
        elif i == 1:
            self._to1 = v
        elif i == 2:
            self._to2 = v
        else:
            self._to3 = v

    def get_arg0(self, i: int) -> int:
        s = self._soa
        if s is not None:
            return s._arg0[i]
        if i == 0:
            return self._a0_0
        if i == 1:
            return self._a0_1
        if i == 2:
            return self._a0_2
        return self._a0_3

    def set_arg0(self, i: int, v: int) -> None:
        s = self._soa
        if s is not None:
            s._arg0[i] = v
            return
        if i == 0:
            self._a0_0 = v
        elif i == 1:
            self._a0_1 = v
        elif i == 2:
            self._a0_2 = v
        else:
            self._a0_3 = v

    def get_arg1(self, i: int) -> int:
        s = self._soa
        if s is not None:
            return s._arg1[i]
        if i == 0:
            return self._a1_0
        if i == 1:
            return self._a1_1
        if i == 2:
            return self._a1_2
        return self._a1_3

    def set_arg1(self, i: int, v: int) -> None:
        s = self._soa
        if s is not None:
            s._arg1[i] = v
            return
        if i == 0:
            self._a1_0 = v
        elif i == 1:
            self._a1_1 = v
        elif i == 2:
            self._a1_2 = v
        else:
            self._a1_3 = v

    def get_iid(self, i: int) -> int:
        s = self._soa
        if s is not None:
            return s._iid[i]
        if i == 0:
            return self._iid0
        if i == 1:
            return self._iid1
        if i == 2:
            return self._iid2
        return self._iid3

    def __getitem__(self, idx: int) -> AdaptiveInsSoaView:
        return AdaptiveInsSoaView(self, idx)


class FlatSmallVec8View:
    """Virtualizable pure-Python view over `FlatSmallVec8`."""

    __slots__ = ('_v', '_i')

    def __init__(self, vec: FlatSmallVec8, idx: int) -> None:
        self._v = vec
        self._i = idx

    @property
    def op(self) -> int:
        return self._v.get_op(self._i)

    @property
    def cls(self) -> int:
        return self._v.get_cls(self._i)

    @property
    def to(self) -> int:
        return self._v.get_to(self._i)

    @to.setter
    def to(self, v: int) -> None:
        self._v.set_to(self._i, v)

    @property
    def arg0(self) -> int:
        return self._v.get_arg0(self._i)

    @arg0.setter
    def arg0(self, v: int) -> None:
        self._v.set_arg0(self._i, v)

    @property
    def arg1(self) -> int:
        return self._v.get_arg1(self._i)

    @arg1.setter
    def arg1(self, v: int) -> None:
        self._v.set_arg1(self._i, v)

    @property
    def iid(self) -> int:
        return self._v.get_iid(self._i)


class FlatSmallVec8:
    """
    Hand-written pure-Python flattened-column inline `DenseVec8`:
    Stores up to 8 `Ins` records inline (covering 97% of QBE blocks with zero secondary container allocation!),
    spilling to `FlatInsSoa` only on the ~3% of blocks with > 8 instructions.
    """

    __slots__ = (
        '_len',
        '_op0', '_op1', '_op2', '_op3', '_op4', '_op5', '_op6', '_op7',
        '_cls0', '_cls1', '_cls2', '_cls3', '_cls4', '_cls5', '_cls6', '_cls7',
        '_to0', '_to1', '_to2', '_to3', '_to4', '_to5', '_to6', '_to7',
        '_a0_0', '_a0_1', '_a0_2', '_a0_3', '_a0_4', '_a0_5', '_a0_6', '_a0_7',
        '_a1_0', '_a1_1', '_a1_2', '_a1_3', '_a1_4', '_a1_5', '_a1_6', '_a1_7',
        '_iid0', '_iid1', '_iid2', '_iid3', '_iid4', '_iid5', '_iid6', '_iid7',
        '_ov',
    )

    def __init__(self) -> None:
        self._len = 0
        self._op0 = self._op1 = self._op2 = self._op3 = 0
        self._op4 = self._op5 = self._op6 = self._op7 = 0
        self._cls0 = self._cls1 = self._cls2 = self._cls3 = 0
        self._cls4 = self._cls5 = self._cls6 = self._cls7 = 0
        self._to0 = self._to1 = self._to2 = self._to3 = 0
        self._to4 = self._to5 = self._to6 = self._to7 = 0
        self._a0_0 = self._a0_1 = self._a0_2 = self._a0_3 = 0
        self._a0_4 = self._a0_5 = self._a0_6 = self._a0_7 = 0
        self._a1_0 = self._a1_1 = self._a1_2 = self._a1_3 = 0
        self._a1_4 = self._a1_5 = self._a1_6 = self._a1_7 = 0
        self._iid0 = self._iid1 = self._iid2 = self._iid3 = 0
        self._iid4 = self._iid5 = self._iid6 = self._iid7 = 0
        self._ov: FlatInsSoa | None = None

    def __len__(self) -> int:
        return self._len

    def append_fields(self, op: int, cls: int, to: int, arg0: int, arg1: int, iid: int) -> None:
        n = self._len
        if n < 4:
            if n == 0:
                self._op0 = op
                self._cls0 = cls
                self._to0 = to
                self._a0_0 = arg0
                self._a1_0 = arg1
                self._iid0 = iid
            elif n == 1:
                self._op1 = op
                self._cls1 = cls
                self._to1 = to
                self._a0_1 = arg0
                self._a1_1 = arg1
                self._iid1 = iid
            elif n == 2:
                self._op2 = op
                self._cls2 = cls
                self._to2 = to
                self._a0_2 = arg0
                self._a1_2 = arg1
                self._iid2 = iid
            else:
                self._op3 = op
                self._cls3 = cls
                self._to3 = to
                self._a0_3 = arg0
                self._a1_3 = arg1
                self._iid3 = iid

        elif n < 8:
            if n == 4:
                self._op4 = op
                self._cls4 = cls
                self._to4 = to
                self._a0_4 = arg0
                self._a1_4 = arg1
                self._iid4 = iid
            elif n == 5:
                self._op5 = op
                self._cls5 = cls
                self._to5 = to
                self._a0_5 = arg0
                self._a1_5 = arg1
                self._iid5 = iid
            elif n == 6:
                self._op6 = op
                self._cls6 = cls
                self._to6 = to
                self._a0_6 = arg0
                self._a1_6 = arg1
                self._iid6 = iid
            else:
                self._op7 = op
                self._cls7 = cls
                self._to7 = to
                self._a0_7 = arg0
                self._a1_7 = arg1
                self._iid7 = iid

        else:
            ov = self._ov
            if ov is None:
                ov = FlatInsSoa()
                self._ov = ov
            ov.append_fields(op, cls, to, arg0, arg1, iid)

        self._len = n + 1

    def get_op(self, i: int) -> int:
        if i < 4:
            if i == 0:
                return self._op0
            if i == 1:
                return self._op1
            if i == 2:
                return self._op2
            return self._op3

        if i < 8:
            if i == 4:
                return self._op4
            if i == 5:
                return self._op5
            if i == 6:
                return self._op6
            return self._op7

        ov = self._ov
        assert ov is not None
        return ov._op[i - 8]

    def get_cls(self, i: int) -> int:
        if i < 4:
            if i == 0:
                return self._cls0
            if i == 1:
                return self._cls1
            if i == 2:
                return self._cls2
            return self._cls3

        if i < 8:
            if i == 4:
                return self._cls4
            if i == 5:
                return self._cls5
            if i == 6:
                return self._cls6
            return self._cls7

        ov = self._ov
        assert ov is not None
        return ov._cls[i - 8]

    def get_to(self, i: int) -> int:
        if i < 4:
            if i == 0:
                return self._to0
            if i == 1:
                return self._to1
            if i == 2:
                return self._to2
            return self._to3

        if i < 8:
            if i == 4:
                return self._to4
            if i == 5:
                return self._to5
            if i == 6:
                return self._to6
            return self._to7

        ov = self._ov
        assert ov is not None
        return ov._to[i - 8]

    def set_to(self, i: int, v: int) -> None:
        if i < 4:
            if i == 0:
                self._to0 = v
            elif i == 1:
                self._to1 = v
            elif i == 2:
                self._to2 = v
            else:
                self._to3 = v
            return

        if i < 8:
            if i == 4:
                self._to4 = v
            elif i == 5:
                self._to5 = v
            elif i == 6:
                self._to6 = v
            else:
                self._to7 = v
            return

        ov = self._ov
        assert ov is not None
        ov._to[i - 8] = v

    def get_arg0(self, i: int) -> int:
        if i < 4:
            if i == 0:
                return self._a0_0
            if i == 1:
                return self._a0_1
            if i == 2:
                return self._a0_2
            return self._a0_3

        if i < 8:
            if i == 4:
                return self._a0_4
            if i == 5:
                return self._a0_5
            if i == 6:
                return self._a0_6
            return self._a0_7

        ov = self._ov
        assert ov is not None
        return ov._arg0[i - 8]

    def set_arg0(self, i: int, v: int) -> None:
        if i < 4:
            if i == 0:
                self._a0_0 = v
            elif i == 1:
                self._a0_1 = v
            elif i == 2:
                self._a0_2 = v
            else:
                self._a0_3 = v
            return

        if i < 8:
            if i == 4:
                self._a0_4 = v
            elif i == 5:
                self._a0_5 = v
            elif i == 6:
                self._a0_6 = v
            else:
                self._a0_7 = v
            return

        ov = self._ov
        assert ov is not None
        ov._arg0[i - 8] = v

    def get_arg1(self, i: int) -> int:
        if i < 4:
            if i == 0:
                return self._a1_0
            if i == 1:
                return self._a1_1
            if i == 2:
                return self._a1_2
            return self._a1_3

        if i < 8:
            if i == 4:
                return self._a1_4
            if i == 5:
                return self._a1_5
            if i == 6:
                return self._a1_6
            return self._a1_7

        ov = self._ov
        assert ov is not None
        return ov._arg1[i - 8]

    def set_arg1(self, i: int, v: int) -> None:
        if i < 4:
            if i == 0:
                self._a1_0 = v
            elif i == 1:
                self._a1_1 = v
            elif i == 2:
                self._a1_2 = v
            else:
                self._a1_3 = v
            return

        if i < 8:
            if i == 4:
                self._a1_4 = v
            elif i == 5:
                self._a1_5 = v
            elif i == 6:
                self._a1_6 = v
            else:
                self._a1_7 = v
            return

        ov = self._ov
        assert ov is not None
        ov._arg1[i - 8] = v

    def get_iid(self, i: int) -> int:
        if i < 4:
            if i == 0:
                return self._iid0
            if i == 1:
                return self._iid1
            if i == 2:
                return self._iid2
            return self._iid3

        if i < 8:
            if i == 4:
                return self._iid4
            if i == 5:
                return self._iid5
            if i == 6:
                return self._iid6
            return self._iid7

        ov = self._ov
        assert ov is not None
        return ov._iid[i - 8]

    def __getitem__(self, idx: int) -> FlatSmallVec8View:
        return FlatSmallVec8View(self, idx)


# --- Group 1 workload kernels ---


def ins_vec_slot_dc(sizes: list[int]) -> int:
    blks: list[list[InsSlot]] = []
    for bi, n in enumerate(sizes):
        ins: list[InsSlot] = []
        base = bi * 17
        for k in range(n):
            ins.append(InsSlot((base + k) & 63, k & 3, base + k + 64, (base + k) & 4095, (base + k * 3) & 4095, k))
        blks.append(ins)

    acc = 0
    for ins in blks:
        for x in ins:
            acc += x.op + x.cls + x.to + x.arg0 + x.arg1 + x.iid

    for ins in blks:
        for x in ins:
            if (x.op & 1) == 0:
                x.arg0 = x.arg0 + 1
            else:
                x.arg1 = x.arg1 ^ 3
            x.to = x.to + 2

    rebuilt: list[list[InsSlot]] = []
    for ins in blks:
        out: list[InsSlot] = []
        for k in range(len(ins) - 1, -1, -1):
            x = ins[k]
            out.append(InsSlot(x.op, x.cls, x.to, x.arg0, x.arg1, k))
        rebuilt.append(out)

    for ins in rebuilt:
        for x in ins:
            acc += x.op + x.to + x.arg0 + x.arg1

    return acc


def ins_vec_nogc_unboxed(sizes: list[int]) -> int:
    blks: list[list[InsNoGc]] = []
    for bi, n in enumerate(sizes):
        ins: list[InsNoGc] = []
        base = bi * 17
        for k in range(n):
            ins.append(
                InsNoGc(
                    (base + k) & 63,
                    k & 3,
                    base + k + 64,
                    (base + k) & 4095,
                    (base + k * 3) & 4095,
                    k,
                ),
            )
        blks.append(ins)

    acc = 0
    for ins in blks:
        for x in ins:
            acc += x.op + x.cls + x.to + x.arg0 + x.arg1 + x.iid

    for ins in blks:
        for x in ins:
            if (x.op & 1) == 0:
                x.arg0 = x.arg0 + 1
            else:
                x.arg1 = x.arg1 ^ 3
            x.to = x.to + 2

    rebuilt: list[list[InsNoGc]] = []
    for ins in blks:
        out: list[InsNoGc] = []
        for k in range(len(ins) - 1, -1, -1):
            x = ins[k]
            out.append(InsNoGc(x.op, x.cls, x.to, x.arg0, x.arg1, k))
        rebuilt.append(out)

    for ins in rebuilt:
        for x in ins:
            acc += x.op + x.to + x.arg0 + x.arg1

    return acc


def ins_vec_flat_soa(sizes: list[int]) -> int:
    blks: list[FlatInsSoa] = []
    for bi, n in enumerate(sizes):
        ins = FlatInsSoa()
        base = bi * 17
        for k in range(n):
            ins.append_fields((base + k) & 63, k & 3, base + k + 64, (base + k) & 4095, (base + k * 3) & 4095, k)
        blks.append(ins)

    acc = 0
    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.cls + x.to + x.arg0 + x.arg1 + x.iid

    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            if (x.op & 1) == 0:
                x.arg0 = x.arg0 + 1
            else:
                x.arg1 = x.arg1 ^ 3
            x.to = x.to + 2

    rebuilt: list[FlatInsSoa] = []
    for ins in blks:
        out = FlatInsSoa()
        for k in range(len(ins) - 1, -1, -1):
            x = ins[k]
            out.append_fields(x.op, x.cls, x.to, x.arg0, x.arg1, k)
        rebuilt.append(out)

    for ins in rebuilt:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.to + x.arg0 + x.arg1

    return acc


def ins_vec_flat_soa_idx(sizes: list[int]) -> int:
    blks: list[FlatInsSoa] = []
    for bi, n in enumerate(sizes):
        ins = FlatInsSoa()
        base = bi * 17
        for k in range(n):
            ins.append_fields((base + k) & 63, k & 3, base + k + 64, (base + k) & 4095, (base + k * 3) & 4095, k)
        blks.append(ins)

    acc = 0
    for ins in blks:
        op_a = ins._op
        cls_a = ins._cls
        to_a = ins._to
        a0_a = ins._arg0
        a1_a = ins._arg1
        iid_a = ins._iid
        for i in range(len(op_a)):
            acc += op_a[i] + cls_a[i] + to_a[i] + a0_a[i] + a1_a[i] + iid_a[i]

    for ins in blks:
        op_a = ins._op
        to_a = ins._to
        a0_a = ins._arg0
        a1_a = ins._arg1
        for i in range(len(op_a)):
            if (op_a[i] & 1) == 0:
                a0_a[i] = a0_a[i] + 1
            else:
                a1_a[i] = a1_a[i] ^ 3
            to_a[i] = to_a[i] + 2

    rebuilt: list[FlatInsSoa] = []
    for ins in blks:
        out = FlatInsSoa()
        op_a = ins._op
        cls_a = ins._cls
        to_a = ins._to
        a0_a = ins._arg0
        a1_a = ins._arg1
        for k in range(len(op_a) - 1, -1, -1):
            out.append_fields(op_a[k], cls_a[k], to_a[k], a0_a[k], a1_a[k], k)
        rebuilt.append(out)

    for ins in rebuilt:
        op_a = ins._op
        to_a = ins._to
        a0_a = ins._arg0
        a1_a = ins._arg1
        for i in range(len(op_a)):
            acc += op_a[i] + to_a[i] + a0_a[i] + a1_a[i]

    return acc


def ins_vec_adaptive_soa(sizes: list[int]) -> int:
    blks: list[AdaptiveInsSoa] = []
    for bi, n in enumerate(sizes):
        ins = AdaptiveInsSoa()
        base = bi * 17
        for k in range(n):
            ins.append_fields((base + k) & 63, k & 3, base + k + 64, (base + k) & 4095, (base + k * 3) & 4095, k)
        blks.append(ins)

    acc = 0
    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.cls + x.to + x.arg0 + x.arg1 + x.iid

    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            if (x.op & 1) == 0:
                x.arg0 = x.arg0 + 1
            else:
                x.arg1 = x.arg1 ^ 3
            x.to = x.to + 2

    rebuilt: list[AdaptiveInsSoa] = []
    for ins in blks:
        out = AdaptiveInsSoa()
        for k in range(len(ins) - 1, -1, -1):
            x = ins[k]
            out.append_fields(x.op, x.cls, x.to, x.arg0, x.arg1, k)
        rebuilt.append(out)

    for ins in rebuilt:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.to + x.arg0 + x.arg1

    return acc


def ins_vec_dense_vec4_boxed(sizes: list[int]) -> int:
    blks: list[DenseVec4Boxed] = []
    for bi, n in enumerate(sizes):
        ins = DenseVec4Boxed()
        base = bi * 17
        for k in range(n):
            ins.append(InsSlot((base + k) & 63, k & 3, base + k + 64, (base + k) & 4095, (base + k * 3) & 4095, k))
        blks.append(ins)

    acc = 0
    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.cls + x.to + x.arg0 + x.arg1 + x.iid

    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            if (x.op & 1) == 0:
                x.arg0 = x.arg0 + 1
            else:
                x.arg1 = x.arg1 ^ 3
            x.to = x.to + 2

    rebuilt: list[DenseVec4Boxed] = []
    for ins in blks:
        out = DenseVec4Boxed()
        for k in range(len(ins) - 1, -1, -1):
            x = ins[k]
            out.append(InsSlot(x.op, x.cls, x.to, x.arg0, x.arg1, k))
        rebuilt.append(out)

    for ins in rebuilt:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.to + x.arg0 + x.arg1

    return acc


def ins_vec_dense_vec4_flat(sizes: list[int]) -> int:
    blks: list[FlatSmallVec4] = []
    for bi, n in enumerate(sizes):
        ins = FlatSmallVec4()
        base = bi * 17
        for k in range(n):
            ins.append_fields((base + k) & 63, k & 3, base + k + 64, (base + k) & 4095, (base + k * 3) & 4095, k)
        blks.append(ins)

    acc = 0
    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.cls + x.to + x.arg0 + x.arg1 + x.iid

    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            if (x.op & 1) == 0:
                x.arg0 = x.arg0 + 1
            else:
                x.arg1 = x.arg1 ^ 3
            x.to = x.to + 2

    rebuilt: list[FlatSmallVec4] = []
    for ins in blks:
        out = FlatSmallVec4()
        for k in range(len(ins) - 1, -1, -1):
            x = ins[k]
            out.append_fields(x.op, x.cls, x.to, x.arg0, x.arg1, k)
        rebuilt.append(out)

    for ins in rebuilt:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.to + x.arg0 + x.arg1

    return acc


def ins_vec_dense_vec8_flat(sizes: list[int]) -> int:
    blks: list[FlatSmallVec8] = []
    for bi, n in enumerate(sizes):
        ins = FlatSmallVec8()
        base = bi * 17
        for k in range(n):
            ins.append_fields((base + k) & 63, k & 3, base + k + 64, (base + k) & 4095, (base + k * 3) & 4095, k)
        blks.append(ins)

    acc = 0
    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.cls + x.to + x.arg0 + x.arg1 + x.iid

    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            if (x.op & 1) == 0:
                x.arg0 = x.arg0 + 1
            else:
                x.arg1 = x.arg1 ^ 3
            x.to = x.to + 2

    rebuilt: list[FlatSmallVec8] = []
    for ins in blks:
        out = FlatSmallVec8()
        for k in range(len(ins) - 1, -1, -1):
            x = ins[k]
            out.append_fields(x.op, x.cls, x.to, x.arg0, x.arg1, k)
        rebuilt.append(out)

    for ins in rebuilt:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.to + x.arg0 + x.arg1

    return acc


_ST_I32 = struct.Struct('<i')
_PACK_I32 = _ST_I32.pack_into
_UNPACK_I32 = _ST_I32.unpack_from

_ST_U32 = struct.Struct('<I')
_PACK_U32 = _ST_U32.pack_into
_UNPACK_U32 = _ST_U32.unpack_from

_ST_INS = struct.Struct('<iiIIIi')
_PACK_INS = _ST_INS.pack_into
_INS_STRIDE = 24


class PackedInsView:
    """Lightweight view into a `PackedInsVec` (`bytearray` + byte offset)."""

    __slots__ = ('_buf', '_off')

    def __init__(self, buf: bytearray, off: int) -> None:
        self._buf = buf
        self._off = off

    @property
    def op(self) -> int:
        return _UNPACK_I32(self._buf, self._off)[0]

    @op.setter
    def op(self, v: int) -> None:
        _PACK_I32(self._buf, self._off, v)

    @property
    def cls(self) -> int:
        return _UNPACK_I32(self._buf, self._off + 4)[0]

    @cls.setter
    def cls(self, v: int) -> None:
        _PACK_I32(self._buf, self._off + 4, v)

    @property
    def to(self) -> int:
        return _UNPACK_U32(self._buf, self._off + 8)[0]

    @to.setter
    def to(self, v: int) -> None:
        _PACK_U32(self._buf, self._off + 8, v)

    @property
    def arg0(self) -> int:
        return _UNPACK_U32(self._buf, self._off + 12)[0]

    @arg0.setter
    def arg0(self, v: int) -> None:
        _PACK_U32(self._buf, self._off + 12, v)

    @property
    def arg1(self) -> int:
        return _UNPACK_U32(self._buf, self._off + 16)[0]

    @arg1.setter
    def arg1(self, v: int) -> None:
        _PACK_U32(self._buf, self._off + 16, v)

    @property
    def iid(self) -> int:
        return _UNPACK_I32(self._buf, self._off + 20)[0]

    @iid.setter
    def iid(self, v: int) -> None:
        _PACK_I32(self._buf, self._off + 20, v)


class PackedInsVec:
    """Pure-Python contiguous C-struct AoS vector backed by a single non-GC `bytearray` + `struct.Struct`."""

    __slots__ = ('_buf', '_n', '_cap')

    def __init__(self, cap: int = 4) -> None:
        self._buf = bytearray(cap * _INS_STRIDE)
        self._n = 0
        self._cap = cap

    def __len__(self) -> int:
        return self._n

    def _grow(self) -> None:
        cap = self._cap
        self._buf.extend(bytes(cap * _INS_STRIDE))
        self._cap = cap * 2

    def append_fields(self, op: int, cls: int, to: int, arg0: int, arg1: int, iid: int) -> None:
        n = self._n
        if n == self._cap:
            self._grow()
        _PACK_INS(self._buf, n * _INS_STRIDE, op, cls, to, arg0, arg1, iid)
        self._n = n + 1

    def __getitem__(self, i: int) -> PackedInsView:
        return PackedInsView(self._buf, i * _INS_STRIDE)


def ins_vec_packed_ba_aos(sizes: list[int]) -> int:
    blks: list[PackedInsVec] = []
    for bi, n in enumerate(sizes):
        ins = PackedInsVec()
        base = bi * 17
        for k in range(n):
            ins.append_fields((base + k) & 63, k & 3, base + k + 64, (base + k) & 4095, (base + k * 3) & 4095, k)
        blks.append(ins)

    acc = 0
    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.cls + x.to + x.arg0 + x.arg1 + x.iid

    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            if (x.op & 1) == 0:
                x.arg0 = x.arg0 + 1
            else:
                x.arg1 = x.arg1 ^ 3
            x.to = x.to + 2

    rebuilt: list[PackedInsVec] = []
    for ins in blks:
        out = PackedInsVec()
        for k in range(len(ins) - 1, -1, -1):
            x = ins[k]
            out.append_fields(x.op, x.cls, x.to, x.arg0, x.arg1, k)
        rebuilt.append(out)

    for ins in rebuilt:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.to + x.arg0 + x.arg1

    return acc


@paal_dc.dataclass(slots=True)
@paal_dc.class_options(packed=True, unboxed=True)
class InsPacked:
    """Generated pure-Python `dc.Packed` AoS `Ins` (zero `no_gc`, zero `_rt`)."""

    op: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    cls: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    to: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='u32')
    arg0: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='u32')
    arg1: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='u32')
    iid: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')


def ins_vec_dc_packed(sizes: list[int]) -> int:
    blks: list[paal_dc.Packed[InsPacked]] = []
    for bi, n in enumerate(sizes):
        ins = paal_dc.Packed(InsPacked)
        base = bi * 17
        for k in range(n):
            ins.append(InsPacked((base + k) & 63, k & 3, base + k + 64, (base + k) & 4095, (base + k * 3) & 4095, k))
        blks.append(ins)

    acc = 0
    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.cls + x.to + x.arg0 + x.arg1 + x.iid

    for ins in blks:
        for i in range(len(ins)):
            x = ins[i]
            if (x.op & 1) == 0:
                x.arg0 = x.arg0 + 1
            else:
                x.arg1 = x.arg1 ^ 3
            x.to = x.to + 2

    rebuilt: list[paal_dc.Packed[InsPacked]] = []
    for ins in blks:
        out = paal_dc.Packed(InsPacked)
        for k in range(len(ins) - 1, -1, -1):
            x = ins[k]
            out.append(InsPacked(x.op, x.cls, x.to, x.arg0, x.arg1, k))
        rebuilt.append(out)

    for ins in rebuilt:
        for i in range(len(ins)):
            x = ins[i]
            acc += x.op + x.to + x.arg0 + x.arg1

    return acc


class TmpSlot:
    """Baseline stock pure-Python slotted `Tmp` record."""

    __slots__ = (
        'name', 'use_off', 'use_cap', 'ndef', 'nuse', 'bid', 'cost',
        'slot', 'cls', 'phi', 'width', 'visit', 'hint_r', 'hint_w', 'alias_type',
    )

    def __init__(self, name: str, bid: int, cls: int) -> None:
        self.name = name
        self.use_off = -1
        self.use_cap = 0
        self.ndef = 0
        self.nuse = 0
        self.bid = bid
        self.cost = 0
        self.slot = -1
        self.cls = cls
        self.phi = 0
        self.width = 0
        self.visit = 0
        self.hint_r = -1
        self.hint_w = 0
        self.alias_type = 0


@paal_dc.dataclass(slots=True)
@paal_dc.class_options(no_gc=True, unboxed=True)
class TmpNoGc:
    """Current self-accel `Tmp` champion (`no_gc` + unboxed C members)."""

    name: str = ''
    use_off: int = paal_dc.field(default=-1) | paal_dc.field_options(unboxed='i32')
    use_cap: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    ndef: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    nuse: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    bid: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    cost: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='u32')
    slot: int = paal_dc.field(default=-1) | paal_dc.field_options(unboxed='i32')
    cls: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    phi: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    width: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    visit: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    hint_r: int = paal_dc.field(default=-1) | paal_dc.field_options(unboxed='i32')
    hint_w: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    alias_type: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')


class FlatTmpView:
    """Hand-written pure-Python `Tmp` SoA view."""

    __slots__ = ('_s', '_i')

    def __init__(self, storage: FlatTmpSoa, idx: int) -> None:
        self._s = storage
        self._i = idx

    @property
    def nuse(self) -> int:
        return self._s._nuse[self._i]

    @nuse.setter
    def nuse(self, v: int) -> None:
        self._s._nuse[self._i] = v

    @property
    def cost(self) -> int:
        return self._s._cost[self._i]

    @cost.setter
    def cost(self, v: int) -> None:
        self._s._cost[self._i] = v

    @property
    def bid(self) -> int:
        return self._s._bid[self._i]

    @property
    def cls(self) -> int:
        return self._s._cls[self._i]

    @property
    def visit(self) -> int:
        return self._s._visit[self._i]

    @visit.setter
    def visit(self, v: int) -> None:
        self._s._visit[self._i] = v

    @property
    def hint_r(self) -> int:
        return self._s._hint_r[self._i]

    @hint_r.setter
    def hint_r(self, v: int) -> None:
        self._s._hint_r[self._i] = v

    @property
    def hint_w(self) -> int:
        return self._s._hint_w[self._i]

    @hint_w.setter
    def hint_w(self, v: int) -> None:
        self._s._hint_w[self._i] = v


class FlatTmpSoa:
    """Hand-written pure-Python columnar `Tmp` table (`array.array` + `list[str]`)."""

    __slots__ = (
        '_name', '_use_off', '_use_cap', '_ndef', '_nuse', '_bid', '_cost',
        '_slot', '_cls', '_phi', '_width', '_visit', '_hint_r', '_hint_w', '_alias_type',
    )

    def __init__(self) -> None:
        self._name: list[str] = []
        self._use_off: array.array[int] = array.array('i')
        self._use_cap: array.array[int] = array.array('i')
        self._ndef: array.array[int] = array.array('i')
        self._nuse: array.array[int] = array.array('i')
        self._bid: array.array[int] = array.array('i')
        self._cost: array.array[int] = array.array('I')
        self._slot: array.array[int] = array.array('i')
        self._cls: array.array[int] = array.array('i')
        self._phi: array.array[int] = array.array('i')
        self._width: array.array[int] = array.array('i')
        self._visit: array.array[int] = array.array('i')
        self._hint_r: array.array[int] = array.array('i')
        self._hint_w: array.array[int] = array.array('i')
        self._alias_type: array.array[int] = array.array('i')

    def __len__(self) -> int:
        return len(self._nuse)

    def append_new(self, name: str, bid: int, cls: int) -> None:
        self._name.append(name)
        self._use_off.append(-1)
        self._use_cap.append(0)
        self._ndef.append(0)
        self._nuse.append(0)
        self._bid.append(bid)
        self._cost.append(0)
        self._slot.append(-1)
        self._cls.append(cls)
        self._phi.append(0)
        self._width.append(0)
        self._visit.append(0)
        self._hint_r.append(-1)
        self._hint_w.append(0)
        self._alias_type.append(0)

    def __getitem__(self, idx: int) -> FlatTmpView:
        return FlatTmpView(self, idx)


class AdaptiveTmpView:
    """View for `AdaptiveTmpSoa` (starts as `list[TmpSlot]`, promotes to `FlatTmpSoa` once `len > 8`)."""

    __slots__ = ('_a', '_i')

    def __init__(self, cont: AdaptiveTmpSoa, idx: int) -> None:
        self._a = cont
        self._i = idx

    @property
    def nuse(self) -> int:
        s = self._a._soa
        if s is not None:
            return s._nuse[self._i]
        return self._a._small[self._i].nuse

    @nuse.setter
    def nuse(self, v: int) -> None:
        s = self._a._soa
        if s is not None:
            s._nuse[self._i] = v
        else:
            self._a._small[self._i].nuse = v

    @property
    def cost(self) -> int:
        s = self._a._soa
        if s is not None:
            return s._cost[self._i]
        return self._a._small[self._i].cost

    @cost.setter
    def cost(self, v: int) -> None:
        s = self._a._soa
        if s is not None:
            s._cost[self._i] = v
        else:
            self._a._small[self._i].cost = v

    @property
    def bid(self) -> int:
        s = self._a._soa
        if s is not None:
            return s._bid[self._i]
        return self._a._small[self._i].bid

    @property
    def cls(self) -> int:
        s = self._a._soa
        if s is not None:
            return s._cls[self._i]
        return self._a._small[self._i].cls

    @property
    def visit(self) -> int:
        s = self._a._soa
        if s is not None:
            return s._visit[self._i]
        return self._a._small[self._i].visit

    @visit.setter
    def visit(self, v: int) -> None:
        s = self._a._soa
        if s is not None:
            s._visit[self._i] = v
        else:
            self._a._small[self._i].visit = v

    @property
    def hint_r(self) -> int:
        s = self._a._soa
        if s is not None:
            return s._hint_r[self._i]
        return self._a._small[self._i].hint_r

    @hint_r.setter
    def hint_r(self, v: int) -> None:
        s = self._a._soa
        if s is not None:
            s._hint_r[self._i] = v
        else:
            self._a._small[self._i].hint_r = v

    @property
    def hint_w(self) -> int:
        s = self._a._soa
        if s is not None:
            return s._hint_w[self._i]
        return self._a._small[self._i].hint_w

    @hint_w.setter
    def hint_w(self, v: int) -> None:
        s = self._a._soa
        if s is not None:
            s._hint_w[self._i] = v
        else:
            self._a._small[self._i].hint_w = v


class AdaptiveTmpSoa:
    """Starts as a small `list[TmpSlot]` (0 `array.array` overhead when tiny), promotes to `FlatTmpSoa` at > 8."""

    __slots__ = ('_small', '_soa')

    def __init__(self) -> None:
        self._small: list[TmpSlot] = []
        self._soa: FlatTmpSoa | None = None

    def __len__(self) -> int:
        s = self._soa
        if s is not None:
            return len(s)
        return len(self._small)

    def _promote(self) -> FlatTmpSoa:
        s = FlatTmpSoa()
        for t in self._small:
            s.append_new(t.name, t.bid, t.cls)
            i = len(s) - 1
            s._nuse[i] = t.nuse
            s._cost[i] = t.cost
            s._visit[i] = t.visit
            s._hint_r[i] = t.hint_r
            s._hint_w[i] = t.hint_w
        self._small.clear()
        self._soa = s
        return s

    def append_new(self, name: str, bid: int, cls: int) -> None:
        s = self._soa
        if s is not None:
            s.append_new(name, bid, cls)
            return

        if len(self._small) < 8:
            self._small.append(TmpSlot(name, bid, cls))
            return

        s = self._promote()
        s.append_new(name, bid, cls)

    def __getitem__(self, idx: int) -> AdaptiveTmpView:
        return AdaptiveTmpView(self, idx)


# --- Group 2 workload kernels ---


def tmp_table_slot_dc(n_tmps: int, scatter: array.array[int]) -> int:
    tmps: list[TmpSlot] = []
    for k in range(n_tmps):
        tmps.append(TmpSlot('', k & 511, k & 3))

    for t in tmps:
        t.visit = 0
        t.hint_r = -1
        t.hint_w = 0
        t.cost = 1

    for i in range(len(scatter)):
        idx = scatter[i]
        t = tmps[idx]
        t.nuse = t.nuse + 1
        t.cost = t.cost + (i & 7)
        if t.hint_w < (i & 15):
            t.hint_w = i & 15
            t.hint_r = i & 31

    acc = 0
    for t in tmps:
        acc += t.nuse + t.cost + t.hint_r + t.hint_w + t.bid + t.cls
    return acc


def tmp_table_nogc_unboxed(n_tmps: int, scatter: array.array[int]) -> int:
    tmps: list[TmpNoGc] = []
    for k in range(n_tmps):
        tmps.append(TmpNoGc('', -1, 0, 0, 0, k & 511, 0, -1, k & 3, 0, 0, 0, -1, 0, 0))

    for t in tmps:
        t.visit = 0
        t.hint_r = -1
        t.hint_w = 0
        t.cost = 1

    for i in range(len(scatter)):
        idx = scatter[i]
        t = tmps[idx]
        t.nuse = t.nuse + 1
        t.cost = t.cost + (i & 7)
        if t.hint_w < (i & 15):
            t.hint_w = i & 15
            t.hint_r = i & 31

    acc = 0
    for t in tmps:
        acc += t.nuse + t.cost + t.hint_r + t.hint_w + t.bid + t.cls

    return acc


def tmp_table_flat_soa_view(n_tmps: int, scatter: array.array[int]) -> int:
    tmps = FlatTmpSoa()
    for k in range(n_tmps):
        tmps.append_new('', k & 511, k & 3)

    for k in range(len(tmps)):
        t = tmps[k]
        t.visit = 0
        t.hint_r = -1
        t.hint_w = 0
        t.cost = 1

    for i in range(len(scatter)):
        idx = scatter[i]
        t = tmps[idx]
        t.nuse = t.nuse + 1
        t.cost = t.cost + (i & 7)
        if t.hint_w < (i & 15):
            t.hint_w = i & 15
            t.hint_r = i & 31

    acc = 0
    for k in range(len(tmps)):
        t = tmps[k]
        acc += t.nuse + t.cost + t.hint_r + t.hint_w + t.bid + t.cls
    return acc


def tmp_table_adaptive_soa_view(n_tmps: int, scatter: array.array[int]) -> int:
    tmps = AdaptiveTmpSoa()
    for k in range(n_tmps):
        tmps.append_new('', k & 511, k & 3)

    for k in range(len(tmps)):
        t = tmps[k]
        t.visit = 0
        t.hint_r = -1
        t.hint_w = 0
        t.cost = 1

    for i in range(len(scatter)):
        idx = scatter[i]
        t = tmps[idx]
        t.nuse = t.nuse + 1
        t.cost = t.cost + (i & 7)
        if t.hint_w < (i & 15):
            t.hint_w = i & 15
            t.hint_r = i & 31

    acc = 0
    for k in range(len(tmps)):
        t = tmps[k]
        acc += t.nuse + t.cost + t.hint_r + t.hint_w + t.bid + t.cls
    return acc


def tmp_table_flat_soa_idx(n_tmps: int, scatter: array.array[int]) -> int:
    tmps = FlatTmpSoa()
    for k in range(n_tmps):
        tmps.append_new('', k & 511, k & 3)

    visit_a = tmps._visit
    hint_r_a = tmps._hint_r
    hint_w_a = tmps._hint_w
    cost_a = tmps._cost
    nuse_a = tmps._nuse
    bid_a = tmps._bid
    cls_a = tmps._cls

    for k in range(len(nuse_a)):
        visit_a[k] = 0
        hint_r_a[k] = -1
        hint_w_a[k] = 0
        cost_a[k] = 1

    for i in range(len(scatter)):
        idx = scatter[i]
        nuse_a[idx] = nuse_a[idx] + 1
        cost_a[idx] = cost_a[idx] + (i & 7)
        if hint_w_a[idx] < (i & 15):
            hint_w_a[idx] = i & 15
            hint_r_a[idx] = i & 31

    acc = 0
    for k in range(len(nuse_a)):
        acc += nuse_a[k] + cost_a[k] + hint_r_a[k] + hint_w_a[k] + bid_a[k] + cls_a[k]
    return acc


_ST_TMP = struct.Struct('<iiiiiIiiiiiiii')
_PACK_TMP = _ST_TMP.pack_into
_TMP_STRIDE = 56


class PackedTmpView:
    """Lightweight view into a `PackedTmpTable` (2-slot `(_t, _off)`; 56B record = 1 cache line)."""

    __slots__ = ('_t', '_off')

    def __init__(self, t: PackedTmpTable, off: int) -> None:
        self._t = t
        self._off = off

    @property
    def name(self) -> str:
        return self._t._names[self._off // _TMP_STRIDE]

    @name.setter
    def name(self, v: str) -> None:
        self._t._names[self._off // _TMP_STRIDE] = v

    @property
    def nuse(self) -> int:
        return _UNPACK_I32(self._t._buf, self._off + 12)[0]

    @nuse.setter
    def nuse(self, v: int) -> None:
        _PACK_I32(self._t._buf, self._off + 12, v)

    @property
    def bid(self) -> int:
        return _UNPACK_I32(self._t._buf, self._off + 16)[0]

    @bid.setter
    def bid(self, v: int) -> None:
        _PACK_I32(self._t._buf, self._off + 16, v)

    @property
    def cost(self) -> int:
        return _UNPACK_U32(self._t._buf, self._off + 20)[0]

    @cost.setter
    def cost(self, v: int) -> None:
        _PACK_U32(self._t._buf, self._off + 20, v)

    @property
    def cls(self) -> int:
        return _UNPACK_I32(self._t._buf, self._off + 28)[0]

    @cls.setter
    def cls(self, v: int) -> None:
        _PACK_I32(self._t._buf, self._off + 28, v)

    @property
    def visit(self) -> int:
        return _UNPACK_I32(self._t._buf, self._off + 40)[0]

    @visit.setter
    def visit(self, v: int) -> None:
        _PACK_I32(self._t._buf, self._off + 40, v)

    @property
    def hint_r(self) -> int:
        return _UNPACK_I32(self._t._buf, self._off + 44)[0]

    @hint_r.setter
    def hint_r(self, v: int) -> None:
        _PACK_I32(self._t._buf, self._off + 44, v)

    @property
    def hint_w(self) -> int:
        return _UNPACK_I32(self._t._buf, self._off + 48)[0]

    @hint_w.setter
    def hint_w(self, v: int) -> None:
        _PACK_I32(self._t._buf, self._off + 48, v)


class PackedTmpTable:
    """Contiguous C-struct AoS table for `Tmp` records (56 bytes/entry in one non-GC `bytearray` + `list[str]`)."""

    __slots__ = ('_names', '_buf', '_n', '_cap')

    def __init__(self, cap: int = 64) -> None:
        self._names: list[str] = []
        self._buf = bytearray(cap * _TMP_STRIDE)
        self._n = 0
        self._cap = cap

    def __len__(self) -> int:
        return self._n

    def _grow(self) -> None:
        cap = self._cap
        self._buf.extend(bytes(cap * _TMP_STRIDE))
        self._cap = cap * 2

    def append_new(self, name: str, bid: int, cls: int) -> None:
        n = self._n
        if n == self._cap:
            self._grow()
        self._names.append(name)
        _PACK_TMP(self._buf, n * _TMP_STRIDE, -1, 0, 0, 0, bid, 0, -1, cls, 0, 0, 0, -1, 0, 0)
        self._n = n + 1

    def __getitem__(self, i: int) -> PackedTmpView:
        return PackedTmpView(self, i * _TMP_STRIDE)


def tmp_table_packed_ba_aos(n_tmps: int, scatter: array.array[int]) -> int:
    tmps = PackedTmpTable()
    for k in range(n_tmps):
        tmps.append_new('', k & 511, k & 3)

    for k in range(len(tmps)):
        t = tmps[k]
        t.visit = 0
        t.hint_r = -1
        t.hint_w = 0
        t.cost = 1

    for i in range(len(scatter)):
        idx = scatter[i]
        t = tmps[idx]
        t.nuse = t.nuse + 1
        t.cost = t.cost + (i & 7)
        if t.hint_w < (i & 15):
            t.hint_w = i & 15
            t.hint_r = i & 31

    acc = 0
    for k in range(len(tmps)):
        t = tmps[k]
        acc += t.nuse + t.cost + t.hint_r + t.hint_w + t.bid + t.cls
    return acc


@paal_dc.dataclass(slots=True)
@paal_dc.class_options(packed=True, unboxed=True)
class TmpPacked:
    """Generated pure-Python `dc.Packed` AoS `Tmp` (zero `no_gc`, zero `_rt`)."""

    name: str = ''
    use_off: int = paal_dc.field(default=-1) | paal_dc.field_options(unboxed='i32')
    use_cap: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    ndef: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    nuse: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    bid: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    cost: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='u32')
    slot: int = paal_dc.field(default=-1) | paal_dc.field_options(unboxed='i32')
    cls: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    phi: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    width: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    visit: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    hint_r: int = paal_dc.field(default=-1) | paal_dc.field_options(unboxed='i32')
    hint_w: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    alias_type: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')


def tmp_table_dc_packed(n_tmps: int, scatter: array.array[int]) -> int:
    tmps = paal_dc.Packed(TmpPacked, cap=64)
    for k in range(n_tmps):
        tmps.append(TmpPacked('', -1, 0, 0, 0, k & 511, 0, -1, k & 3, 0, 0, 0, -1, 0, 0))

    for k in range(len(tmps)):
        t = tmps[k]
        t.visit = 0
        t.hint_r = -1
        t.hint_w = 0
        t.cost = 1

    for i in range(len(scatter)):
        idx = scatter[i]
        t = tmps[idx]
        t.nuse = t.nuse + 1
        t.cost = t.cost + (i & 7)
        if t.hint_w < (i & 15):
            t.hint_w = i & 15
            t.hint_r = i & 31

    acc = 0
    for k in range(len(tmps)):
        t = tmps[k]
        acc += t.nuse + t.cost + t.hint_r + t.hint_w + t.bid + t.cls
    return acc


##
# Group 3: Immutable value updates (`replace` idioms & inlined parent `Blk.jmp`)


_MISSING: ta.Any = object()


@std_dc.dataclass(frozen=True, slots=True)
class StdJmp:
    type: int = 0
    arg: int = 0
    bit: int = 0
    flags: int = 0


class HandJmp:
    """Hand-written immutable record exposing kwargs, sentinel, and `with_*` replace variants."""

    __slots__ = ('type', 'arg', 'bit', 'flags')

    def __init__(self, type: int = 0, arg: int = 0, bit: int = 0, flags: int = 0) -> None:  # noqa: A002
        self.type = type
        self.arg = arg
        self.bit = bit
        self.flags = flags

    def replace_kwargs(self, **kw: int) -> HandJmp:
        return HandJmp(
            kw.get('type', self.type),
            kw.get('arg', self.arg),
            kw.get('bit', self.bit),
            kw.get('flags', self.flags),
        )

    def replace_sentinel(
            self,
            *,
            type: int = _MISSING,  # noqa: A002
            arg: int = _MISSING,
            bit: int = _MISSING,
            flags: int = _MISSING,
    ) -> HandJmp:
        return HandJmp(
            self.type if type is _MISSING else type,
            self.arg if arg is _MISSING else arg,
            self.bit if bit is _MISSING else bit,
            self.flags if flags is _MISSING else flags,
        )

    def with_type_arg(self, type: int, arg: int) -> HandJmp:  # noqa: A002
        return HandJmp(type, arg, self.bit, self.flags)


class InlinedBlkWithJmp:
    """
    Hand-written expansion of `@dc.dataclass(slots=True)` with `jmp: HandJmp | inline=True`:
    Stores `Jmp`'s 4 scalar fields inline on `Blk`, exposing a `@property jmp` returning a virtualizable
    `HandJmp` and a setter unpacking it back into the 4 slots!
    """

    __slots__ = ('_jmp_type', '_jmp_arg', '_jmp_bit', '_jmp_flags')

    def __init__(self, jmp: HandJmp) -> None:
        self._jmp_type = jmp.type
        self._jmp_arg = jmp.arg
        self._jmp_bit = jmp.bit
        self._jmp_flags = jmp.flags

    @property
    def jmp(self) -> HandJmp:
        return HandJmp(self._jmp_type, self._jmp_arg, self._jmp_bit, self._jmp_flags)

    @jmp.setter
    def jmp(self, val: HandJmp) -> None:
        self._jmp_type = val.type
        self._jmp_arg = val.arg
        self._jmp_bit = val.bit
        self._jmp_flags = val.flags


# --- Group 3 workload kernels (chain of 2 non-escaping replaces + inlined parent update!) ---


def replace_stdlib_dc(n: int) -> int:
    acc = 0
    for i in range(n):
        j = StdJmp(i & 7, i * 3, i & 1, i & 3)
        j = std_dc.replace(j, type=(i + 1) & 7, arg=i * 5)
        j = std_dc.replace(j, flags=(i + 2) & 3)
        acc += j.type + j.arg + j.bit + j.flags
    return acc


def replace_kwargs_hand(n: int) -> int:
    acc = 0
    for i in range(n):
        j = HandJmp(i & 7, i * 3, i & 1, i & 3)
        j = j.replace_kwargs(type=(i + 1) & 7, arg=i * 5)
        j = j.replace_kwargs(flags=(i + 2) & 3)
        acc += j.type + j.arg + j.bit + j.flags
    return acc


def replace_sentinel_hand(n: int) -> int:
    acc = 0
    for i in range(n):
        j = HandJmp(i & 7, i * 3, i & 1, i & 3)
        j = j.replace_sentinel(type=(i + 1) & 7, arg=i * 5)
        j = j.replace_sentinel(flags=(i + 2) & 3)
        acc += j.type + j.arg + j.bit + j.flags
    return acc


def replace_with_method(n: int) -> int:
    acc = 0
    for i in range(n):
        j = HandJmp(i & 7, i * 3, i & 1, i & 3)
        j = j.with_type_arg((i + 1) & 7, i * 5)
        j = HandJmp(j.type, j.arg, j.bit, (i + 2) & 3)
        acc += j.type + j.arg + j.bit + j.flags
    return acc


def replace_positional_copy(n: int) -> int:
    acc = 0
    for i in range(n):
        j = HandJmp(i & 7, i * 3, i & 1, i & 3)
        j = HandJmp((i + 1) & 7, i * 5, j.bit, j.flags)
        j = HandJmp(j.type, j.arg, j.bit, (i + 2) & 3)
        acc += j.type + j.arg + j.bit + j.flags
    return acc


def replace_inlined_parent_sentinel(n: int) -> int:
    blk = InlinedBlkWithJmp(HandJmp(0, 0, 0, 0))
    acc = 0
    for i in range(n):
        blk.jmp = HandJmp(i & 7, i * 3, i & 1, i & 3)
        blk.jmp = blk.jmp.replace_sentinel(type=(i + 1) & 7, arg=i * 5)
        blk.jmp = blk.jmp.replace_sentinel(flags=(i + 2) & 3)
        cur = blk.jmp
        acc += cur.type + cur.arg + cur.bit + cur.flags
    return acc


##
# Group 4: End-to-end synthetic QBE mini-compiler pipeline + GC footprint


class SynthBlkBaseline:
    __slots__ = ('bid', 'ins', 'jmp')

    def __init__(self, bid: int) -> None:
        self.bid = bid
        self.ins: list[InsSlot] = []
        self.jmp = StdJmp()


@paal_dc.dataclass(slots=True)
@paal_dc.class_options(no_gc=True, unboxed=True)
class SynthJmpNoGc:
    type: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    arg: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='u32')
    bit: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    flags: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')


@paal_dc.dataclass(slots=True)
@paal_dc.class_options(no_gc=True, unboxed=True)
class SynthBlkNoGc:
    bid: int = paal_dc.field(default=0) | paal_dc.field_options(unboxed='i32')
    ins: list[InsNoGc] = paal_dc.field(default_factory=list)
    jmp: SynthJmpNoGc = paal_dc.field(default_factory=SynthJmpNoGc)


class SynthBlkPureNext4:
    """
    Pure-Python (zero `__paal__`) next-gen `Blk`:
    - `ins`: `FlatSmallVec4` (inline 4-ins scalars + `FlatInsSoa` overflow)
    - `jmp`: inline-expanded immutable `HandJmp` with sentinel `replace_sentinel`
    """

    __slots__ = ('bid', 'ins', '_jmp_type', '_jmp_arg', '_jmp_bit', '_jmp_flags')

    def __init__(self, bid: int) -> None:
        self.bid = bid
        self.ins = FlatSmallVec4()
        self._jmp_type = 0
        self._jmp_arg = 0
        self._jmp_bit = 0
        self._jmp_flags = 0

    @property
    def jmp(self) -> HandJmp:
        return HandJmp(self._jmp_type, self._jmp_arg, self._jmp_bit, self._jmp_flags)

    @jmp.setter
    def jmp(self, val: HandJmp) -> None:
        self._jmp_type = val.type
        self._jmp_arg = val.arg
        self._jmp_bit = val.bit
        self._jmp_flags = val.flags


class SynthBlkPureNext8:
    """Same pure-Python next-gen `Blk` with `FlatSmallVec8`."""

    __slots__ = ('bid', 'ins', '_jmp_type', '_jmp_arg', '_jmp_bit', '_jmp_flags')

    def __init__(self, bid: int) -> None:
        self.bid = bid
        self.ins = FlatSmallVec8()
        self._jmp_type = 0
        self._jmp_arg = 0
        self._jmp_bit = 0
        self._jmp_flags = 0

    @property
    def jmp(self) -> HandJmp:
        return HandJmp(self._jmp_type, self._jmp_arg, self._jmp_bit, self._jmp_flags)

    @jmp.setter
    def jmp(self, val: HandJmp) -> None:
        self._jmp_type = val.type
        self._jmp_arg = val.arg
        self._jmp_bit = val.bit
        self._jmp_flags = val.flags


class SynthBlkPureNextPackedBa:
    """
    Pure-Python (zero `__paal__`) C-struct AoS `Blk`:
    - `ins`: `PackedInsVec` (1 non-GC `bytearray` via `struct.Struct`)
    - `jmp`: inline-expanded immutable `HandJmp` with sentinel `replace_sentinel`
    """

    __slots__ = ('bid', 'ins', '_jmp_type', '_jmp_arg', '_jmp_bit', '_jmp_flags')

    def __init__(self, bid: int) -> None:
        self.bid = bid
        self.ins = PackedInsVec()
        self._jmp_type = 0
        self._jmp_arg = 0
        self._jmp_bit = 0
        self._jmp_flags = 0

    @property
    def jmp(self) -> HandJmp:
        return HandJmp(self._jmp_type, self._jmp_arg, self._jmp_bit, self._jmp_flags)

    @jmp.setter
    def jmp(self, val: HandJmp) -> None:
        self._jmp_type = val.type
        self._jmp_arg = val.arg
        self._jmp_bit = val.bit
        self._jmp_flags = val.flags


def synth_qbe_baseline_py(sizes: list[int], n_tmps: int) -> int:
    tmps: list[TmpSlot] = [TmpSlot('', k & 511, k & 3) for k in range(n_tmps)]
    blks: list[SynthBlkBaseline] = []

    for bi, n in enumerate(sizes):
        b = SynthBlkBaseline(bi)
        base = bi * 13
        for k in range(n):
            to = (base + k) % n_tmps
            a0 = (base + k * 3 + 1) % n_tmps
            a1 = (base + k * 7 + 2) % n_tmps
            b.ins.append(InsSlot((base + k) & 63, k & 3, to, a0, a1, k))
        b.jmp = StdJmp(bi & 3, base % n_tmps, bi & 1, 0)
        blks.append(b)

    # Pass 1: fill_use-like scatter into Tmp table
    for b in blks:
        for ins in b.ins:
            t0 = tmps[ins.arg0]
            t0.nuse = t0.nuse + 1
            t0.cost = t0.cost + 1
            t1 = tmps[ins.arg1]
            t1.nuse = t1.nuse + 1
            t1.cost = t1.cost + 2
        tj = tmps[b.jmp.arg]
        tj.nuse = tj.nuse + 1

    # Pass 2: isel-like mutate + immutable jmp replace
    for b in blks:
        for ins in b.ins:
            if (ins.op & 3) == 0:
                ins.arg0 = (ins.arg0 + 1) % n_tmps
        b.jmp = std_dc.replace(b.jmp, type=(b.jmp.type + 1) & 3, flags=1)

    # Pass 3: rega hint update + checksum
    acc = 0
    for b in blks:
        for ins in b.ins:
            t = tmps[ins.to]
            if t.hint_w < ins.op:
                t.hint_w = ins.op
                t.hint_r = ins.cls
            acc += ins.op + ins.arg0 + ins.arg1
        acc += b.jmp.type + b.jmp.arg + b.jmp.flags

    for t in tmps:
        acc += t.nuse + t.cost + t.hint_r + t.hint_w
    return acc


def synth_qbe_current_nogc(sizes: list[int], n_tmps: int) -> int:
    tmps: list[TmpNoGc] = [
        TmpNoGc('', -1, 0, 0, 0, k & 511, 0, -1, k & 3, 0, 0, 0, -1, 0, 0)
        for k in range(n_tmps)
    ]
    blks: list[SynthBlkNoGc] = []

    for bi, n in enumerate(sizes):
        ins_list: list[InsNoGc] = []
        base = bi * 13
        for k in range(n):
            to = (base + k) % n_tmps
            a0 = (base + k * 3 + 1) % n_tmps
            a1 = (base + k * 7 + 2) % n_tmps
            ins_list.append(InsNoGc((base + k) & 63, k & 3, to, a0, a1, k))
        jmp = SynthJmpNoGc(bi & 3, base % n_tmps, bi & 1, 0)
        blks.append(SynthBlkNoGc(bi, ins_list, jmp))

    for b in blks:
        for ins in b.ins:
            t0 = tmps[ins.arg0]
            t0.nuse = t0.nuse + 1
            t0.cost = t0.cost + 1
            t1 = tmps[ins.arg1]
            t1.nuse = t1.nuse + 1
            t1.cost = t1.cost + 2
        tj = tmps[b.jmp.arg]
        tj.nuse = tj.nuse + 1

    for b in blks:
        for ins in b.ins:
            if (ins.op & 3) == 0:
                ins.arg0 = (ins.arg0 + 1) % n_tmps
        b.jmp.type = (b.jmp.type + 1) & 3
        b.jmp.flags = 1

    acc = 0
    for b in blks:
        for ins in b.ins:
            t = tmps[ins.to]
            if t.hint_w < ins.op:
                t.hint_w = ins.op
                t.hint_r = ins.cls
            acc += ins.op + ins.arg0 + ins.arg1
        acc += b.jmp.type + b.jmp.arg + b.jmp.flags

    for t in tmps:
        acc += t.nuse + t.cost + t.hint_r + t.hint_w

    return acc


def synth_qbe_pure_py_next_sv4(sizes: list[int], n_tmps: int) -> int:
    tmps = FlatTmpSoa()
    for k in range(n_tmps):
        tmps.append_new('', k & 511, k & 3)

    blks: list[SynthBlkPureNext4] = []
    for bi, n in enumerate(sizes):
        b = SynthBlkPureNext4(bi)
        base = bi * 13
        ins_v = b.ins
        for k in range(n):
            to = (base + k) % n_tmps
            a0 = (base + k * 3 + 1) % n_tmps
            a1 = (base + k * 7 + 2) % n_tmps
            ins_v.append_fields((base + k) & 63, k & 3, to, a0, a1, k)
        b.jmp = HandJmp(bi & 3, base % n_tmps, bi & 1, 0)
        blks.append(b)

    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            t0 = tmps[ins.arg0]
            t0.nuse = t0.nuse + 1
            t0.cost = t0.cost + 1
            t1 = tmps[ins.arg1]
            t1.nuse = t1.nuse + 1
            t1.cost = t1.cost + 2
        tj = tmps[b.jmp.arg]
        tj.nuse = tj.nuse + 1

    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            if (ins.op & 3) == 0:
                ins.arg0 = (ins.arg0 + 1) % n_tmps
        b.jmp = b.jmp.replace_sentinel(type=(b.jmp.type + 1) & 3, flags=1)

    acc = 0
    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            t = tmps[ins.to]
            op_v = ins.op
            if t.hint_w < op_v:
                t.hint_w = op_v
                t.hint_r = ins.cls
            acc += op_v + ins.arg0 + ins.arg1
        j = b.jmp
        acc += j.type + j.arg + j.flags

    for k in range(len(tmps)):
        t = tmps[k]
        acc += t.nuse + t.cost + t.hint_r + t.hint_w
    return acc


def synth_qbe_pure_py_next_sv8(sizes: list[int], n_tmps: int) -> int:
    tmps = FlatTmpSoa()
    for k in range(n_tmps):
        tmps.append_new('', k & 511, k & 3)

    blks: list[SynthBlkPureNext8] = []
    for bi, n in enumerate(sizes):
        b = SynthBlkPureNext8(bi)
        base = bi * 13
        ins_v = b.ins
        for k in range(n):
            to = (base + k) % n_tmps
            a0 = (base + k * 3 + 1) % n_tmps
            a1 = (base + k * 7 + 2) % n_tmps
            ins_v.append_fields((base + k) & 63, k & 3, to, a0, a1, k)
        b.jmp = HandJmp(bi & 3, base % n_tmps, bi & 1, 0)
        blks.append(b)

    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            t0 = tmps[ins.arg0]
            t0.nuse = t0.nuse + 1
            t0.cost = t0.cost + 1
            t1 = tmps[ins.arg1]
            t1.nuse = t1.nuse + 1
            t1.cost = t1.cost + 2
        tj = tmps[b.jmp.arg]
        tj.nuse = tj.nuse + 1

    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            if (ins.op & 3) == 0:
                ins.arg0 = (ins.arg0 + 1) % n_tmps
        b.jmp = b.jmp.replace_sentinel(type=(b.jmp.type + 1) & 3, flags=1)

    acc = 0
    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            t = tmps[ins.to]
            op_v = ins.op
            if t.hint_w < op_v:
                t.hint_w = op_v
                t.hint_r = ins.cls
            acc += op_v + ins.arg0 + ins.arg1
        j = b.jmp
        acc += j.type + j.arg + j.flags

    for k in range(len(tmps)):
        t = tmps[k]
        acc += t.nuse + t.cost + t.hint_r + t.hint_w
    return acc


def synth_qbe_pure_py_next_packed_ba(sizes: list[int], n_tmps: int) -> int:
    tmps = PackedTmpTable()
    for k in range(n_tmps):
        tmps.append_new('', k & 511, k & 3)

    blks: list[SynthBlkPureNextPackedBa] = []
    for bi, n in enumerate(sizes):
        b = SynthBlkPureNextPackedBa(bi)
        base = bi * 13
        ins_v = b.ins
        for k in range(n):
            to = (base + k) % n_tmps
            a0 = (base + k * 3 + 1) % n_tmps
            a1 = (base + k * 7 + 2) % n_tmps
            ins_v.append_fields((base + k) & 63, k & 3, to, a0, a1, k)
        b.jmp = HandJmp(bi & 3, base % n_tmps, bi & 1, 0)
        blks.append(b)

    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            t0 = tmps[ins.arg0]
            t0.nuse = t0.nuse + 1
            t0.cost = t0.cost + 1
            t1 = tmps[ins.arg1]
            t1.nuse = t1.nuse + 1
            t1.cost = t1.cost + 2
        tj = tmps[b.jmp.arg]
        tj.nuse = tj.nuse + 1

    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            if (ins.op & 3) == 0:
                ins.arg0 = (ins.arg0 + 1) % n_tmps
        b.jmp = b.jmp.replace_sentinel(type=(b.jmp.type + 1) & 3, flags=1)

    acc = 0
    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            t = tmps[ins.to]
            op_v = ins.op
            if t.hint_w < op_v:
                t.hint_w = op_v
                t.hint_r = ins.cls
            acc += op_v + ins.arg0 + ins.arg1
        j = b.jmp
        acc += j.type + j.arg + j.flags

    for k in range(len(tmps)):
        t = tmps[k]
        acc += t.nuse + t.cost + t.hint_r + t.hint_w
    return acc


@paal_dc.dataclass(frozen=True, slots=True)
@paal_dc.class_options(gen_replace=True)
class SynthJmpDcPacked:
    type: int = 0
    arg: int = 0
    bit: int = 0
    flags: int = 0


@paal_dc.dataclass(slots=True)
class SynthBlkDcPacked:
    bid: int = 0
    ins: paal_dc.Packed[InsPacked] = paal_dc.field(default_factory=lambda: paal_dc.Packed(InsPacked))
    jmp: SynthJmpDcPacked = paal_dc.field(default_factory=SynthJmpDcPacked) | paal_dc.field_options(inline=True)


def synth_qbe_dc_packed(sizes: list[int], n_tmps: int) -> int:
    tmps = paal_dc.Packed(TmpPacked, cap=64)
    for k in range(n_tmps):
        tmps.append(TmpPacked('', -1, 0, 0, 0, k & 511, 0, -1, k & 3, 0, 0, 0, -1, 0, 0))

    blks: list[SynthBlkDcPacked] = []
    for bi, n in enumerate(sizes):
        b = SynthBlkDcPacked(bi, paal_dc.Packed(InsPacked), SynthJmpDcPacked(bi & 3, (bi * 13) % n_tmps, bi & 1, 0))
        base = bi * 13
        ins_v = b.ins
        for k in range(n):
            to = (base + k) % n_tmps
            a0 = (base + k * 3 + 1) % n_tmps
            a1 = (base + k * 7 + 2) % n_tmps
            ins_v.append(InsPacked((base + k) & 63, k & 3, to, a0, a1, k))
        blks.append(b)

    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            t0 = tmps[ins.arg0]
            t0.nuse = t0.nuse + 1
            t0.cost = t0.cost + 1
            t1 = tmps[ins.arg1]
            t1.nuse = t1.nuse + 1
            t1.cost = t1.cost + 2
        tj = tmps[b.jmp.arg]
        tj.nuse = tj.nuse + 1

    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            if (ins.op & 3) == 0:
                ins.arg0 = (ins.arg0 + 1) % n_tmps
        b.jmp = b.jmp.__replace__(type=(b.jmp.type + 1) & 3, flags=1)

    acc = 0
    for b in blks:
        ins_v = b.ins
        for i in range(len(ins_v)):
            ins = ins_v[i]
            t = tmps[ins.to]
            op_v = ins.op
            if t.hint_w < op_v:
                t.hint_w = op_v
                t.hint_r = ins.cls
            acc += op_v + ins.arg0 + ins.arg1
        j = b.jmp
        acc += j.type + j.arg + j.flags

    for k in range(len(tmps)):
        t = tmps[k]
        acc += t.nuse + t.cost + t.hint_r + t.hint_w
    return acc


##
# Registry, timing harness, and HIR IR inspector


class CaseSpec(ta.NamedTuple):
    group: str
    name: str
    fn: ta.Callable[..., int]
    make_args: ta.Callable[[float], tuple[ta.Any, ...]]


def build_cases(scale: float = 1.0) -> list[CaseSpec]:
    n_blocks = max(6, int(2000 * scale))
    n_tmps = max(24, int(10000 * scale))
    n_scatter = max(48, int(30000 * scale))
    n_replace = max(16, int(50000 * scale))
    n_synth_blks = max(6, int(1500 * scale))
    n_synth_tmps = max(24, int(8000 * scale))

    sizes = make_block_sizes(n_blocks)
    scatter = make_scatter_indices(n_scatter, n_tmps)
    synth_sizes = make_block_sizes(n_synth_blks)

    return [
        # Group 1: ins_vec
        CaseSpec('ins_vec', 'slot_dc', ins_vec_slot_dc, lambda _s: (sizes,)),
        CaseSpec('ins_vec', 'nogc_unboxed', ins_vec_nogc_unboxed, lambda _s: (sizes,)),
        CaseSpec('ins_vec', 'flat_soa', ins_vec_flat_soa, lambda _s: (sizes,)),
        CaseSpec('ins_vec', 'flat_soa_idx', ins_vec_flat_soa_idx, lambda _s: (sizes,)),
        CaseSpec('ins_vec', 'adaptive_soa', ins_vec_adaptive_soa, lambda _s: (sizes,)),
        CaseSpec('ins_vec', 'dense_vec4_box', ins_vec_dense_vec4_boxed, lambda _s: (sizes,)),
        CaseSpec('ins_vec', 'dense_vec4_flat', ins_vec_dense_vec4_flat, lambda _s: (sizes,)),
        CaseSpec('ins_vec', 'dense_vec8_flat', ins_vec_dense_vec8_flat, lambda _s: (sizes,)),
        CaseSpec('ins_vec', 'packed_ba_aos', ins_vec_packed_ba_aos, lambda _s: (sizes,)),
        CaseSpec('ins_vec', 'dc_packed', ins_vec_dc_packed, lambda _s: (sizes,)),
        # Group 2: tmp_table
        CaseSpec('tmp_table', 'slot_dc', tmp_table_slot_dc, lambda _s: (n_tmps, scatter)),
        CaseSpec('tmp_table', 'nogc_unboxed', tmp_table_nogc_unboxed, lambda _s: (n_tmps, scatter)),
        CaseSpec('tmp_table', 'flat_soa_view', tmp_table_flat_soa_view, lambda _s: (n_tmps, scatter)),
        CaseSpec('tmp_table', 'adaptive_soa_view', tmp_table_adaptive_soa_view, lambda _s: (n_tmps, scatter)),
        CaseSpec('tmp_table', 'flat_soa_idx', tmp_table_flat_soa_idx, lambda _s: (n_tmps, scatter)),
        CaseSpec('tmp_table', 'packed_ba_aos', tmp_table_packed_ba_aos, lambda _s: (n_tmps, scatter)),
        CaseSpec('tmp_table', 'dc_packed', tmp_table_dc_packed, lambda _s: (n_tmps, scatter)),
        # Group 3: replace
        CaseSpec('replace', 'stdlib_dc_replace', replace_stdlib_dc, lambda _s: (n_replace,)),
        CaseSpec('replace', 'kwargs_replace', replace_kwargs_hand, lambda _s: (n_replace,)),
        CaseSpec('replace', 'sentinel_replace', replace_sentinel_hand, lambda _s: (n_replace,)),
        CaseSpec('replace', 'with_method', replace_with_method, lambda _s: (n_replace,)),
        CaseSpec('replace', 'positional_copy', replace_positional_copy, lambda _s: (n_replace,)),
        CaseSpec('replace', 'inlined_parent_sentinel', replace_inlined_parent_sentinel, lambda _s: (n_replace,)),
        # Group 4: synth_qbe
        CaseSpec('synth_qbe', 'baseline_py', synth_qbe_baseline_py, lambda _s: (synth_sizes, n_synth_tmps)),
        CaseSpec(
            'synth_qbe',
            'current_nogc',
            synth_qbe_current_nogc,
            lambda _s: (synth_sizes, n_synth_tmps),
        ),
        CaseSpec('synth_qbe', 'pure_py_next_sv4', synth_qbe_pure_py_next_sv4, lambda _s: (synth_sizes, n_synth_tmps)),
        CaseSpec('synth_qbe', 'pure_py_next_sv8', synth_qbe_pure_py_next_sv8, lambda _s: (synth_sizes, n_synth_tmps)),
        CaseSpec(
            'synth_qbe',
            'pure_py_next_packed_ba',
            synth_qbe_pure_py_next_packed_ba,
            lambda _s: (synth_sizes, n_synth_tmps),
        ),
        CaseSpec('synth_qbe', 'dc_packed', synth_qbe_dc_packed, lambda _s: (synth_sizes, n_synth_tmps)),
    ]


def verify_all_parity(scale: float = 0.05) -> dict[str, int]:
    """Run every case in every group and assert every layout within a group yields the exact same checksum."""

    cases = build_cases(scale=scale)
    expected: dict[str, int] = {}
    for c in cases:
        res = c.fn(*c.make_args(scale))
        if c.group not in expected:
            expected[c.group] = res
        else:
            if res != expected[c.group]:
                raise AssertionError(
                    f'parity mismatch in {c.group}/{c.name}: got {res}, expected {expected[c.group]}',
                )
    return expected


def measure_gc_footprint(scale: float = 1.0) -> dict[str, dict[str, float]]:
    """Measure live GC-tracked object delta and `gc.collect()` latency for retained synthetic QBE IR."""

    n_synth_blks = max(20, int(1500 * scale))
    n_synth_tmps = max(100, int(8000 * scale))
    sizes = make_block_sizes(n_synth_blks)
    out: dict[str, dict[str, float]] = {}

    def _measure(label: str, builder: ta.Callable[[], ta.Any]) -> None:
        gc.collect()
        before = len(gc.get_objects())
        retained = builder()
        after = len(gc.get_objects())
        t0 = time.perf_counter()
        gc.collect()
        pause_ms = (time.perf_counter() - t0) * 1000.0
        out[label] = {'gc_objs_delta': float(after - before), 'gc_pause_ms': pause_ms}
        del retained
        gc.collect()

    def _build_base() -> ta.Any:
        tmps = [TmpSlot('', k & 511, k & 3) for k in range(n_synth_tmps)]
        blks = []
        for bi, n in enumerate(sizes):
            b = SynthBlkBaseline(bi)
            for k in range(n):
                b.ins.append(InsSlot(k & 63, k & 3, k, k, k, k))
            b.jmp = StdJmp(bi & 3, bi, 0, 0)
            blks.append(b)
        return (blks, tmps)

    def _build_nogc() -> ta.Any:
        tmps = [
            TmpNoGc('', -1, 0, 0, 0, k & 511, 0, -1, k & 3, 0, 0, 0, -1, 0, 0)
            for k in range(n_synth_tmps)
        ]
        blks = []
        for bi, n in enumerate(sizes):
            il = [InsNoGc(k & 63, k & 3, k, k, k, k) for k in range(n)]
            blks.append(SynthBlkNoGc(bi, il, SynthJmpNoGc(bi & 3, bi, 0, 0)))
        return (blks, tmps)

    def _build_next4() -> ta.Any:
        tmps = FlatTmpSoa()
        for k in range(n_synth_tmps):
            tmps.append_new('', k & 511, k & 3)
        blks = []
        for bi, n in enumerate(sizes):
            b = SynthBlkPureNext4(bi)
            for k in range(n):
                b.ins.append_fields(k & 63, k & 3, k, k, k, k)
            b.jmp = HandJmp(bi & 3, bi, 0, 0)
            blks.append(b)
        return (blks, tmps)

    def _build_next8() -> ta.Any:
        tmps = FlatTmpSoa()
        for k in range(n_synth_tmps):
            tmps.append_new('', k & 511, k & 3)
        blks = []
        for bi, n in enumerate(sizes):
            b = SynthBlkPureNext8(bi)
            for k in range(n):
                b.ins.append_fields(k & 63, k & 3, k, k, k, k)
            b.jmp = HandJmp(bi & 3, bi, 0, 0)
            blks.append(b)
        return (blks, tmps)

    def _build_next_packed_ba() -> ta.Any:
        tmps = PackedTmpTable()
        for k in range(n_synth_tmps):
            tmps.append_new('', k & 511, k & 3)
        blks = []
        for bi, n in enumerate(sizes):
            b = SynthBlkPureNextPackedBa(bi)
            for k in range(n):
                b.ins.append_fields(k & 63, k & 3, k, k, k, k)
            b.jmp = HandJmp(bi & 3, bi, 0, 0)
            blks.append(b)
        return (blks, tmps)

    def _build_dc_packed() -> ta.Any:
        tmps = paal_dc.Packed(TmpPacked, cap=64)
        for k in range(n_synth_tmps):
            tmps.append(TmpPacked('', -1, 0, 0, 0, k & 511, 0, -1, k & 3, 0, 0, 0, -1, 0, 0))
        blks = []
        for bi, n in enumerate(sizes):
            b = SynthBlkDcPacked(bi, paal_dc.Packed(InsPacked), SynthJmpDcPacked(bi & 3, bi, 0, 0))
            for k in range(n):
                b.ins.append(InsPacked(k & 63, k & 3, k, k, k, k))
            blks.append(b)
        return (blks, tmps)

    _measure('baseline_py', _build_base)
    _measure('current_nogc', _build_nogc)
    _measure('pure_py_next_sv4', _build_next4)
    _measure('pure_py_next_sv8', _build_next8)
    _measure('pure_py_next_packed_ba', _build_next_packed_ba)
    _measure('dc_packed', _build_dc_packed)
    return out


def _count_op(graph_text: str, op_name: str) -> int:
    pat = re.compile(rf'(?<![A-Za-z0-9_]){re.escape(op_name)}(?![A-Za-z0-9_])')
    total = 0
    for line in graph_text.splitlines():
        if not line or not line.startswith('  '):
            continue
        s = line.lstrip()
        if s.startswith('phi ') or ' = phi ' in s:
            continue
        head = s.split('  @', 1)[0]
        if pat.search(head):
            total += 1
    return total


def inspect_hir_cases(group: str = 'all', scale: float = 0.005) -> list[dict[str, ta.Any]]:
    """Compile every selected case to Tier-2 HIR and collect IR & codegen metrics."""

    from ...hir.testing import drive  # noqa: PLC0415
    from ...hir.testing import graph_of  # noqa: PLC0415
    from ...hir.testing import hir_session  # noqa: PLC0415

    cases = [c for c in build_cases(scale=scale) if group == 'all' or c.group == group]
    rows: list[dict[str, ta.Any]] = []
    with hir_session(threshold=2, direct_entries=True):
        for c in cases:
            args = c.make_args(scale)
            md = drive(c.fn, [args, args], until=c.fn)
            g = graph_of(c.fn)
            deopts_before = int(get_code_state(c.fn.__code__).get('deopts', 0))
            c.fn(*args)
            deopts_after = int(get_code_state(c.fn.__code__).get('deopts', 0))
            rows.append({
                'group': c.group,
                'name': c.name,
                'tier': md.get('tier', ''),
                'frameless': md.get('frameless_offset') is not None,
                'unboxed': md.get('unboxed_offset') is not None,
                'code_bytes': int(md.get('code_bytes', 0) or 0),
                'hot_deopts': int(deopts_after - deopts_before),
                'AllocInstance': _count_op(g, 'AllocInstance'),
                'CallRecord': _count_op(g, 'CallRecord'),
                'CallKnown': _count_op(g, 'CallKnown'),
                'CallBound': _count_op(g, 'CallBound'),
                'Call': _count_op(g, 'Call'),
                'CallC': _count_op(g, 'CallC'),
                'Leaf': _count_op(g, 'Leaf'),
                'BoxInt': _count_op(g, 'BoxInt'),
                'BuildDict': _count_op(g, 'BuildDict'),
                'BuildList': _count_op(g, 'BuildList'),
                'ArrayBuf': _count_op(g, 'ArrayBuf'),
                'ArrayIntItem': _count_op(g, 'ArrayIntItem'),
                'StructPackInto': _count_op(g, 'StructPackInto'),
                'StructUnpackByteArray': _count_op(g, 'StructUnpackByteArray'),
                'IsSame': _count_op(g, 'IsSame'),
                'Resumed': _count_op(g, 'Resumed'),
            })
    return rows


def _run_mode_worker(
        mode: str,
        group: str,
        scale: float,
        warmups: int,
        repeats: int,
) -> dict[str, dict[str, ta.Any]]:
    cases = [c for c in build_cases(scale=scale) if group == 'all' or c.group == group]
    if mode == 'hir':
        install(engine='hir', threshold=2, compile_workers=4)

    results: dict[str, dict[str, ta.Any]] = {}
    expected: dict[str, int] = {}

    try:
        for c in cases:
            args = c.make_args(scale)
            n_warm = max(warmups, 24) if mode == 'hir' else warmups
            for wi in range(n_warm):
                res = c.fn(*args)
                if c.group not in expected:
                    expected[c.group] = res
                elif res != expected[c.group]:
                    raise AssertionError(f'parity error in {c.group}/{c.name}')
                if mode == 'hir' and wi >= 2:
                    wait_jit_idle()
                    md_w = get_compiled_metadata(c.fn)
                    if md_w is not None and md_w.get('tier') == 'optimizing' and wi >= warmups:
                        break

            if mode == 'hir':
                wait_jit_idle()
                # Two extra passes post-settle so any late recompile / deopt-driven promotion finishes before timing.
                for _ in range(2):
                    c.fn(*args)
                    wait_jit_idle()

            times: list[float] = []
            deopts_before = int(get_code_state(c.fn.__code__).get('deopts', 0)) if mode == 'hir' else 0
            for _ in range(repeats):
                t0 = time.perf_counter()
                res = c.fn(*args)
                dt = (time.perf_counter() - t0) * 1000.0
                if res != expected[c.group]:
                    raise AssertionError(f'parity error in {c.group}/{c.name}')
                times.append(dt)

            deopts_after = int(get_code_state(c.fn.__code__).get('deopts', 0)) if mode == 'hir' else 0
            md = get_compiled_metadata(c.fn) if mode == 'hir' else None
            results[f'{c.group}/{c.name}'] = {
                'group': c.group,
                'name': c.name,
                'min_ms': min(times),
                'avg_ms': sum(times) / len(times),
                'times_ms': times,
                'tier': md.get('tier', '') if md else 'ceval',
                'frameless': bool(md and md.get('frameless_offset') is not None),
                'deopts': int(deopts_after - deopts_before),
            }
    finally:
        if mode == 'hir':
            shutdown()

    return results


def _run_subprocess(mode: str, group: str, scale: float, warmups: int, repeats: int) -> dict[str, dict[str, ta.Any]]:
    cmd = [
        sys.executable,
        '-m', __spec__.name,  # noqa
        '--child', mode,
        '--group', group,
        '--scale', str(scale),
        '--warmups', str(warmups),
        '--repeats', str(repeats),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f'worker {mode} failed (rc={proc.returncode}):\n{proc.stderr[-3000:]}')
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _print_inspect(rows: list[dict[str, ta.Any]]) -> None:
    hdr = (
        f'{"group/name":<34} '
        f'{"tier":<10} '
        f'{"FL":>2} '
        f'{"UB":>2} '
        f'{"bytes":>6} '
        f'{"dpt":>3} '
        f'{"Alloc":>5} '
        f'{"Rec":>3} '
        f'{"CallK":>5} '
        f'{"CallB":>5} '
        f'{"Leaf":>4} '
        f'{"BoxI":>4} '
        f'{"Dict":>4} '
        f'{"ABuf":>4} '
        f'{"SPk":>3} '
        f'{"SUp":>3} '
        f'{"IsSm":>4} '
        f'{"Rsm":>3}'
    )
    print(hdr)
    print('-' * len(hdr))
    for r in rows:
        key = f'{r["group"]}/{r["name"]}'
        print(
            f'{key:<34} '
            f'{r["tier"]:<10} '
            f'{("Y" if r["frameless"] else "."):>2} '
            f'{("Y" if r["unboxed"] else "."):>2} '
            f'{r["code_bytes"]:>6} '
            f'{r["hot_deopts"]:>3} '
            f'{r["AllocInstance"]:>5} '
            f'{r["CallRecord"]:>3} '
            f'{r["CallKnown"]:>5} '
            f'{r["CallBound"]:>5} '
            f'{r["Leaf"]:>4} '
            f'{r["BoxInt"]:>4} '
            f'{r["BuildDict"]:>4} '
            f'{r["ArrayBuf"]:>4} '
            f'{r["StructPackInto"]:>3} '
            f'{r["StructUnpackByteArray"]:>3} '
            f'{r["IsSame"]:>4} '
            f'{r["Resumed"]:>3}',
        )


def _print_comparison(
        ceval_res: dict[str, dict[str, ta.Any]] | None,
        hir_res: dict[str, dict[str, ta.Any]] | None,
        gc_fp: dict[str, dict[str, float]] | None,
) -> None:
    keys = list((hir_res or ceval_res or {}).keys())
    cur_group = ''
    base_hir_ms = 0.0
    print(
        f'{"group/layout":<36} {"ceval ms":>9} {"hir ms":>9} {"vs ceval":>9} '
        f'{"vs slot":>9} {"tier":<4} {"FL":>2} {"dpt":>4}',
    )
    print('-' * 91)
    for k in keys:
        c = ceval_res[k] if ceval_res else None
        h = hir_res[k] if hir_res else None
        grp = (h or c or {})['group']
        if grp != cur_group:
            if cur_group:
                print('-' * 91)
            cur_group = grp
            base_hir_ms = h['min_ms'] if h else 0.0
        c_ms = c['min_ms'] if c else 0.0
        h_ms = h['min_ms'] if h else 0.0
        vs_ceval = f'{c_ms / h_ms:8.2f}x' if (c and h and h_ms > 0) else '       -'
        vs_slot = f'{base_hir_ms / h_ms:8.2f}x' if (h and h_ms > 0 and base_hir_ms > 0) else '       -'
        tier = (h['tier'][:4] if h and h.get('tier') else '-')
        fl = 'Y' if (h and h['frameless']) else '.'
        deopts = h['deopts'] if h else 0
        c_str = f'{c_ms:9.3f}' if c else '        -'
        h_str = f'{h_ms:9.3f}' if h else '        -'
        print(f'{k:<36} {c_str} {h_str} {vs_ceval} {vs_slot} {tier:<4} {fl:>2} {deopts:>4}')

    if gc_fp:
        print('\nRetained Synthetic QBE IR GC Footprint:')
        print(f'{"layout":<24} {"gc_objs_delta":>14} {"gc_pause_ms":>12}')
        print('-' * 52)
        for label, d in gc_fp.items():
            print(f'{label:<24} {int(d["gc_objs_delta"]):>14} {d["gc_pause_ms"]:>11.2f}ms')


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description='Next-gen dataclass layout benchmark & HIR inspector.')
    p.add_argument('--group', choices=('all', 'ins_vec', 'tmp_table', 'replace', 'synth_qbe'), default='all')
    p.add_argument('--mode', choices=('both', 'ceval', 'hir'), default='both')
    p.add_argument('--scale', type=float, default=1.0)
    p.add_argument('--warmups', type=int, default=8)
    p.add_argument('--repeats', type=int, default=7)
    p.add_argument('--inspect', action='store_true')
    p.add_argument('--json', type=str, default='')
    p.add_argument('--child', choices=('ceval', 'hir'), default='')
    args = p.parse_args(argv)

    if args.child:
        res = _run_mode_worker(args.child, args.group, args.scale, args.warmups, args.repeats)
        print(json.dumps(res), flush=True)
        return

    if args.inspect:
        rows = inspect_hir_cases(group=args.group, scale=min(args.scale, 0.005))
        _print_inspect(rows)
        if args.json:
            with open(args.json, 'w') as f:
                json.dump({'inspect': rows}, f, indent=2)
        return

    ceval_res = (
        _run_subprocess('ceval', args.group, args.scale, min(args.warmups, 3), args.repeats)
        if args.mode in ('both', 'ceval') else None
    )
    hir_res = (
        _run_subprocess('hir', args.group, args.scale, args.warmups, args.repeats)
        if args.mode in ('both', 'hir') else None
    )
    gc_fp = measure_gc_footprint(scale=args.scale) if args.group in ('all', 'synth_qbe') else None
    _print_comparison(ceval_res, hir_res, gc_fp)

    if args.json:
        with open(args.json, 'w') as f:
            json.dump({'ceval': ceval_res, 'hir': hir_res, 'gc_footprint': gc_fp}, f, indent=2)


if __name__ == '__main__':
    main()
