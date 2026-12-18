"""
Zero-mock, zero-patch JIT verification suite for `paal.utils.collections`.

Uses the explicit `on_compile` instrumentation hook on `HirEngine` (`hir_session(on_compile=...)`) to inspect the
ACTUAL optimized HIR graphs and native machine code emitted by the real JIT compiler — verifying:
1. Optimizing-tier (`kind == 'hir'`) native compilation (`code_bytes > 0`) for every collection type.
2. Zero `Generic`, zero `Leaf`, and zero `BoxInt` on hot unboxed loops/operations.
3. Presence of native unboxed HIR ops (`ArrayIntItem`, `StoreArrayInt`, `ArrayBuf`/`ArrayLen`,
   `ArrayAppendInt`/`ArrayPopInt`, `VirtualSeqIter`, `IntBinary` `checked=False`, `IntBitCount`, `IntBitLength`).
4. Zero steady-state deopts and exact result + refcount parity under `--hir-refs`.
"""
import types

import pytest

from ..... import _rt
from .....hir.runtime.compiling import CompileReport
from .....hir.testing import check
from .....hir.testing import drive
from .....hir.testing import hir_session
from ..bitset import BitIntSet
from ..bitset import SparseBitIntSet
from ..hashset import HashIntSet
from ..intlist import IntList
from ..intmap import IntIntMap
from ..intmap import IntMap


##


@pytest.mark.slow
def test_collections_jit_compile_to_native_unboxed_hir() -> None:
    reports: dict[types.CodeType, CompileReport] = {}

    def on_compile(code: types.CodeType, report: CompileReport) -> None:
        reports[code] = report

    def bitset_kernel(a: BitIntSet, b: BitIntSet, c: BitIntSet) -> int:
        # Exercise add, has, union_update, ior_sub, equal, isdisjoint, len (bit_count), and Kernighan loop.
        a.add(5)
        a.add(37)
        a.add(99)
        a.union_update(b)
        a.ior_sub(b, c)
        cnt = len(a)
        hit = 1 if a.has(37) else 0
        disj = 1 if a.isdisjoint(c) else 0
        eq = 1 if a.equal(b) else 0
        return cnt * 10 + hit * 4 + disj * 2 + eq

    def bitset_kernighan_sum(s: BitIntSet) -> int:
        words = s._words  # noqa: SLF001
        n = len(words)
        tot = 0
        for i in range(n):
            w = words[i] & 0xFFFFFFFF
            base = i << 5
            while w:
                lsb = w & -w
                tot += base | (lsb.bit_length() - 1)
                w &= w - 1
        return tot

    def sparse_bitset_kernel(a: SparseBitIntSet, b: SparseBitIntSet) -> int:
        a.add(3)
        a.add(40)
        a.add(130)
        a.add(201)
        a.union_update(b)
        tot = len(a)
        if a.has(40) and a.has(130):
            tot += 100
        a.discard(3)
        return tot

    def hashset_kernel(s: HashIntSet, probe_vals: IntList) -> int:
        hits = 0
        for v in probe_vals._data:  # noqa: SLF001
            if s.has(v):
                hits += 1
        return hits

    def intintmap_kernel(m: IntIntMap, keys: IntList) -> int:
        tot = 0
        for k in keys._data:  # noqa: SLF001
            tot += m.get_int(k, 0)
        return tot

    def intmap_kernel(m: IntMap[str], keys: IntList) -> int:
        tot = 0
        for k in keys._data:  # noqa: SLF001
            v = m.get(k)
            if v is not None:
                tot += len(v)
        return tot

    def intlist_push_pop_sum(il: IntList, n: int) -> int:
        for i in range(n):
            il.append(i * 3 + 1)
        tot = il.sum()
        popped = 0
        while il._data:  # noqa: SLF001
            popped += il.pop()
        return tot - popped

    def _require_opt(fn: object) -> CompileReport:
        code = getattr(fn, '__code__')
        rep = reports.get(code)
        assert rep is not None, f'{getattr(fn, "__qualname__", fn)} was never compiled!'
        assert rep.kind == 'hir' and rep.code_bytes > 0, rep
        return rep

    sb_add_base = SparseBitIntSet([130, 200, 500])
    with hir_session(on_compile=on_compile, fresh=True):
        # 1. BitIntSet
        b_src = BitIntSet([1, 31, 32, 64, 120], capacity_bits=160)
        c_src = BitIntSet([31, 64], capacity_bits=96)
        b_eq = BitIntSet([1, 31, 32, 64, 120], capacity_bits=160)
        b_eq_pad = BitIntSet([1, 31, 32, 64, 120], capacity_bits=256)
        drive(BitIntSet.equal, [(b_src, b_eq), (b_eq_pad, b_src), (b_src, b_eq_pad)])
        drive(bitset_kernel, [lambda: (BitIntSet([0, 2], capacity_bits=160), b_src, c_src)])
        rep_bk = _require_opt(bitset_kernel)
        assert rep_bk.generic == 0 and rep_bk.count('Leaf') == 0, rep_bk.graph_text
        assert rep_bk.count('ArrayIntItem') > 0 and rep_bk.count('StoreArrayInt') > 0, rep_bk.graph_text
        assert rep_bk.unchecked_count() > 0, rep_bk.graph_text
        d0 = _rt.get_code_state(bitset_kernel.__code__)['deopts']
        for _ in range(50):
            a_t = BitIntSet([0, 2], capacity_bits=160)
            assert bitset_kernel(a_t, b_src, c_src) == 10 * 10 + 4
        assert _rt.get_code_state(bitset_kernel.__code__)['deopts'] == d0

        # Direct BitIntSet methods also optimize cleanly with hoisted ArrayBuf + unchecked ops + 0 BoxInt!
        rep_uu = _require_opt(BitIntSet.union_update)
        assert rep_uu.generic == 0 and rep_uu.count('Leaf') == 0 and rep_uu.count('BoxInt') == 0, rep_uu.graph_text
        assert rep_uu.count('ArrayBuf') > 0 and rep_uu.count('ArrayLen') > 0, rep_uu.graph_text
        assert rep_uu.count('ArrayIntItem') > 0 and rep_uu.count('StoreArrayInt') > 0, rep_uu.graph_text

        rep_ior = _require_opt(BitIntSet.ior_sub)
        assert rep_ior.generic == 0 and rep_ior.count('Leaf') == 0 and rep_ior.count('BoxInt') == 0, rep_ior.graph_text
        assert rep_ior.count('ArrayBuf') > 0 and rep_ior.count('StoreArrayInt') > 0, rep_ior.graph_text

        rep_len = _require_opt(BitIntSet.__len__)
        assert rep_len.generic == 0 and rep_len.count('Leaf') == 0 and rep_len.count('BoxInt') == 0, rep_len.graph_text
        assert rep_len.count('ArrayBuf') > 0 and rep_len.count('IntBitCount') > 0, rep_len.graph_text

        rep_eq = _require_opt(BitIntSet.equal)
        assert rep_eq.generic == 0 and rep_eq.count('Leaf') == 0 and rep_eq.count('BoxInt') == 0, rep_eq.graph_text
        assert rep_eq.count('ArrayBuf') > 0 and rep_eq.count('ArrayIntItem') > 0, rep_eq.graph_text

        rep_dj = _require_opt(BitIntSet.isdisjoint)
        assert rep_dj.generic == 0 and rep_dj.count('Leaf') == 0 and rep_dj.count('BoxInt') == 0, rep_dj.graph_text
        assert rep_dj.count('ArrayBuf') > 0 and rep_dj.count('ArrayIntItem') > 0, rep_dj.graph_text

        # BitIntSet Kernighan loop: 100% unboxed with IntBitLength + unchecked shifts/subs
        bs_k = BitIntSet([0, 5, 31, 32, 63, 64, 127], capacity_bits=160)
        drive(bitset_kernighan_sum, [(bs_k,)])
        rep_ks = _require_opt(bitset_kernighan_sum)
        assert rep_ks.generic == 0 and rep_ks.count('Leaf') == 0 and rep_ks.count('BoxInt') == 0, rep_ks.graph_text
        assert rep_ks.count('ArrayBuf') > 0 and rep_ks.count('IntBitLength') > 0, rep_ks.graph_text
        assert rep_ks.unchecked_count('lshift') > 0 and rep_ks.unchecked_count('sub') > 0, rep_ks.graph_text
        assert bitset_kernighan_sum(bs_k) == sum([0, 5, 31, 32, 63, 64, 127])

        # 2. SparseBitIntSet
        sb_add_full = SparseBitIntSet([130, 200, 500, 600])
        # Drive SparseBitIntSet.add across all branches (<32, <64, empty, tail, head, middle, shift, grow) first.
        drive(
            SparseBitIntSet.add,
            [
                lambda: (SparseBitIntSet(), 0),
                lambda: (SparseBitIntSet(), 40),
                lambda: (SparseBitIntSet(), 200),
                lambda: (sb_add_base.copy(), 131),
                lambda: (sb_add_base.copy(), 201),
                lambda: (sb_add_base.copy(), 501),
                lambda: (sb_add_base.copy(), 700),
                lambda: (sb_add_base.copy(), 300),
                lambda: (sb_add_full.copy(), 900),
                lambda: (sb_add_full.copy(), 300),
            ],
        )
        sb_b = SparseBitIntSet([1, 35, 130, 500])
        sb_c = SparseBitIntSet([2, 130, 300, 700])
        # Exercise every branch of union_update (na==0, in-place, tail, merge).
        sb_e = SparseBitIntSet([2, 130, 500, 900])
        drive(
            SparseBitIntSet.union_update,
            [
                lambda: (SparseBitIntSet(), sb_b),
                lambda: (SparseBitIntSet([0, 40, 130, 800]), sb_c),
                lambda: (SparseBitIntSet([0, 40, 200, 500]), sb_e),
                lambda: (SparseBitIntSet([0, 40, 200, 130, 201]), sb_b),
            ],
        )
        drive(SparseBitIntSet.__len__, [(sb_b,), (SparseBitIntSet([1, 40]),)])
        drive(
            SparseBitIntSet.discard,
            [
                lambda: (SparseBitIntSet([1, 40, 130, 300, 500]), 130),
                lambda: (SparseBitIntSet([130, 131, 300]), 130),
                lambda: (SparseBitIntSet([1, 40, 130, 500]), 1),
                lambda: (SparseBitIntSet([1, 40, 130, 500]), 40),
                lambda: (SparseBitIntSet([1, 40, 130, 500]), 999),
            ],
        )
        drive(sparse_bitset_kernel, [lambda: (SparseBitIntSet([0, 40, 200]), sb_b)])
        rep_sb = _require_opt(sparse_bitset_kernel)
        assert rep_sb.generic == 0 and rep_sb.count('Leaf') == 0 and rep_sb.count('BoxInt') == 0, rep_sb.graph_text
        rep_sb_len = _require_opt(SparseBitIntSet.__len__)
        assert rep_sb_len.generic == 0 and rep_sb_len.count('Leaf') == 0 and rep_sb_len.count('BoxInt') == 0, (
            rep_sb_len.graph_text
        )
        assert rep_sb_len.count('IntBitCount') > 0 and rep_sb_len.count('ArrayBuf') > 0, rep_sb_len.graph_text
        rep_sb_add = _require_opt(SparseBitIntSet.add)
        assert rep_sb_add.generic == 0 and rep_sb_add.count('Leaf') == 0, rep_sb_add.graph_text
        assert rep_sb_add.unchecked_count() > 0, rep_sb_add.graph_text
        assert rep_sb_add.frameless, rep_sb_add.graph_text
        assert _rt.state_unboxed_sig(_rt.code_state_addr(SparseBitIntSet.add.__code__)) > 0, rep_sb_add.graph_text
        rep_sb_uu = _require_opt(SparseBitIntSet.union_update)
        assert rep_sb_uu.generic == 0 and rep_sb_uu.count('Leaf') == 0 and rep_sb_uu.count('BoxInt') <= 6, (
            rep_sb_uu.graph_text
        )
        assert rep_sb_uu.count('StoreArrayInt') > 0 and rep_sb_uu.count('ArrayIntItem') > 0, rep_sb_uu.graph_text
        d_sb = _rt.get_code_state(sparse_bitset_kernel.__code__)['deopts']
        for _ in range(50):
            assert sparse_bitset_kernel(SparseBitIntSet([0, 40, 200]), sb_b) == 9 + 100
        assert _rt.get_code_state(sparse_bitset_kernel.__code__)['deopts'] == d_sb

        # SparseBitIntSet bulk/hybrid hot paths used by QBE liveness & spilling: zero Generic/Leaf, unboxed array ops.
        sb_d = SparseBitIntSet([1, 130, 500])
        bs_mask = BitIntSet([1, 35, 200, 500], capacity_bits=600)
        drive(
            SparseBitIntSet.union_update_changed,
            [
                lambda: (SparseBitIntSet(), sb_b),
                lambda: (SparseBitIntSet([0, 40, 131, 800]), sb_c),
                lambda: (SparseBitIntSet([0, 40, 200, 500]), sb_e),
                lambda: (SparseBitIntSet([1, 35, 130, 500]), sb_b),
                lambda: (SparseBitIntSet([1, 35, 131]), sb_b),
            ],
        )
        sb_sub = SparseBitIntSet([1, 300, 600, 901])
        drive(
            SparseBitIntSet.ior_sub_changed,
            [
                lambda: (SparseBitIntSet([1, 35, 131]), sb_e, sb_sub),
                lambda: (SparseBitIntSet([0, 40, 131, 800]), sb_c, sb_sub),
                lambda: (SparseBitIntSet(), sb_b, sb_d),
                lambda: (SparseBitIntSet([1, 35, 130, 500]), sb_b, sb_d),
            ],
        )
        drive(SparseBitIntSet.issubset, [(sb_d, sb_b), (sb_b, sb_d), (sb_b, sb_b)])
        drive(SparseBitIntSet.issubset_bitset, [(sb_b, bs_mask), (SparseBitIntSet([1, 35, 500]), bs_mask)])
        drive(SparseBitIntSet.diff_to_list, [(sb_b, sb_d, 64), (sb_c, sb_b, 64)])
        import array as arr_mod  # noqa: PLC0415

        diff_out = arr_mod.array('i', [0] * 128)
        sb_dbi = SparseBitIntSet([2, 40, 130, 300, 700])
        drive(
            SparseBitIntSet.diff_bitset_into,
            [(sb_b, sb_d, bs_mask, diff_out, 64), (sb_dbi, sb_b, bs_mask, diff_out, 0)],
        )
        drive(
            SparseBitIntSet.diff_and_add_to_bitset,
            [lambda: (sb_b, BitIntSet([500], capacity_bits=600), 64)],
        )
        drive(SparseBitIntSet.to_array_into, [(sb_b, diff_out, 64), (sb_dbi, diff_out, 0)])
        for meth in (
                SparseBitIntSet.union_update,
                SparseBitIntSet.union_update_changed,
                SparseBitIntSet.ior_sub_changed,
                SparseBitIntSet.discard,
                SparseBitIntSet.issubset,
                SparseBitIntSet.issubset_bitset,
                SparseBitIntSet.diff_to_list,
                SparseBitIntSet.diff_bitset_into,
                SparseBitIntSet.diff_and_add_to_bitset,
                SparseBitIntSet.to_array_into,
        ):
            rep_m = _require_opt(meth)
            assert rep_m.generic == 0 and rep_m.count('Leaf') == 0, (meth.__qualname__, rep_m.graph_text)
            assert rep_m.count('ArrayIntItem') > 0, (meth.__qualname__, rep_m.graph_text)
        for fl_meth in (
                SparseBitIntSet.discard,
                SparseBitIntSet.issubset,
                SparseBitIntSet.issubset_bitset,
                SparseBitIntSet.diff_bitset_into,
                SparseBitIntSet.to_array_into,
        ):
            rep_fl = _require_opt(fl_meth)
            assert rep_fl.frameless, (fl_meth.__qualname__, rep_fl.graph_text)
        assert _rt.state_unboxed_sig(_rt.code_state_addr(SparseBitIntSet.discard.__code__)) > 0
        assert _rt.state_unboxed_sig(_rt.code_state_addr(SparseBitIntSet.to_array_into.__code__)) > 0
        rep_dbi = _require_opt(SparseBitIntSet.diff_bitset_into)
        assert rep_dbi.count('BoxInt') == 0 and rep_dbi.count('ArrayBuf') > 0, rep_dbi.graph_text

        # 3. HashIntSet (open-addressed probe loop: ArrayIntItem + unchecked mul & add, frameless, 0 deopts!)
        hs = HashIntSet(range(-50, 150, 2))
        probes = IntList(range(-60, 160))
        drive(hashset_kernel, [(hs, probes)])
        rep_hs = _require_opt(hashset_kernel)
        assert rep_hs.frameless and rep_hs.generic == 0 and rep_hs.count('Leaf') == 0, rep_hs.graph_text
        assert rep_hs.count('VirtualSeqIter') > 0 and rep_hs.count('ArrayIntItem') > 0, rep_hs.graph_text
        assert rep_hs.unchecked_count('mul') > 0 and rep_hs.unchecked_count('add') > 0, rep_hs.graph_text
        rep_hs_has = _require_opt(HashIntSet.has)
        assert rep_hs_has.frameless and rep_hs_has.generic == 0 and rep_hs_has.count('Leaf') == 0, rep_hs_has.graph_text
        assert rep_hs_has.count('BoxInt') == 0 and rep_hs_has.count('ArrayIntItem') > 0, rep_hs_has.graph_text
        d_hs = _rt.get_code_state(hashset_kernel.__code__)['deopts']
        for _ in range(50):
            assert hashset_kernel(hs, probes) == 100
        assert _rt.get_code_state(hashset_kernel.__code__)['deopts'] == d_hs

        # 4. IntIntMap (unboxed keys & values, unchecked hash mul & probe add, frameless, 0 deopts!)
        iim = IntIntMap((i, i * 10) for i in range(-20, 80))
        mkeys = IntList(range(-30, 90))
        drive(IntIntMap.get_int, [(iim, 0, 0), (iim, -25, -1), (iim, 50, 0)])
        rep_iim_get = _require_opt(IntIntMap.get_int)
        assert rep_iim_get.frameless and rep_iim_get.generic == 0 and rep_iim_get.count('Leaf') == 0, (
            rep_iim_get.graph_text
        )
        assert rep_iim_get.count('BoxInt') == 0 and rep_iim_get.count('ArrayIntItem') > 0, rep_iim_get.graph_text
        drive(intintmap_kernel, [(iim, mkeys)])
        rep_iim = _require_opt(intintmap_kernel)
        assert rep_iim.frameless and rep_iim.generic == 0 and rep_iim.count('Leaf') == 0, rep_iim.graph_text
        assert rep_iim.count('VirtualSeqIter') > 0 and rep_iim.count('ArrayIntItem') > 0, rep_iim.graph_text
        assert rep_iim.unchecked_count('mul') > 0 and rep_iim.unchecked_count('add') > 0, rep_iim.graph_text
        d_iim = _rt.get_code_state(intintmap_kernel.__code__)['deopts']
        want_iim = sum(i * 10 for i in range(-20, 80))
        for _ in range(50):
            assert intintmap_kernel(iim, mkeys) == want_iim
        assert _rt.get_code_state(intintmap_kernel.__code__)['deopts'] == d_iim

        # 5. IntMap[str] (unboxed array('q') keys + list values, unchecked hash mul & probe add, frameless, 0 deopts!)
        im: IntMap[str] = IntMap((i, f'v{i}') for i in range(-10, 60))
        drive(intmap_kernel, [(im, mkeys)])
        rep_im = _require_opt(intmap_kernel)
        assert rep_im.frameless and rep_im.generic == 0 and rep_im.count('Leaf') == 0, rep_im.graph_text
        assert rep_im.count('VirtualSeqIter') > 0 and rep_im.count('ArrayIntItem') > 0, rep_im.graph_text
        assert rep_im.unchecked_count('mul') > 0 and rep_im.unchecked_count('add') > 0, rep_im.graph_text
        rep_im_get = _require_opt(IntMap.get)
        assert rep_im_get.frameless and rep_im_get.generic == 0 and rep_im_get.count('Leaf') == 0, rep_im_get.graph_text
        assert rep_im_get.count('BoxInt') == 0 and rep_im_get.count('ArrayIntItem') > 0, rep_im_get.graph_text
        d_im = _rt.get_code_state(intmap_kernel.__code__)['deopts']
        want_im = sum(len(f'v{i}') for i in range(-10, 60))
        for _ in range(50):
            assert intmap_kernel(im, mkeys) == want_im
        assert _rt.get_code_state(intmap_kernel.__code__)['deopts'] == d_im

        # 6. IntList (ArrayAppendInt + VirtualSeqIter array int + ArrayPopInt, 0 BoxInt, 0 deopts across growth!)
        drive(intlist_push_pop_sum, [lambda: (IntList(), 40)])
        rep_il = _require_opt(intlist_push_pop_sum)
        assert rep_il.generic == 0 and rep_il.count('Leaf') == 0 and rep_il.count('BoxInt') == 0, rep_il.graph_text
        assert rep_il.count('ArrayAppendInt') > 0 and rep_il.count('ArrayPopInt') > 0, rep_il.graph_text
        rep_il_sum = _require_opt(IntList.sum)
        assert rep_il_sum.frameless and rep_il_sum.generic == 0 and rep_il_sum.count('Leaf') == 0, rep_il_sum.graph_text
        assert rep_il_sum.count('BoxInt') == 0 and rep_il_sum.count('VirtualSeqIter') > 0, rep_il_sum.graph_text
        d_il = _rt.get_code_state(intlist_push_pop_sum.__code__)['deopts']
        for _ in range(20):
            assert intlist_push_pop_sum(IntList(), 200) == 0
        assert _rt.get_code_state(intlist_push_pop_sum.__code__)['deopts'] == d_il

    # Refcount & forced-leave parity checks on all kernels
    check(bitset_kernel, [lambda: (BitIntSet([0, 2], capacity_bits=160), b_src, c_src)])
    check(hashset_kernel, [(hs, probes)])
    check(intintmap_kernel, [(iim, mkeys)])
    check(intmap_kernel, [(im, mkeys)])
    check(intlist_push_pop_sum, [lambda: (IntList(), 32)])
