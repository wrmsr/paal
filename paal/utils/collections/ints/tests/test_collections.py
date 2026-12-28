"""Pure-Python correctness, edge-case, and randomized differential fuzz tests for `paal.utils.collections`."""
import ast
import os
import random
import typing as ta

import pytest

from ..bitset import BitIntSet
from ..bitset import SparseBitIntSet
from ..hashset import HashIntSet
from ..intlist import IntList
from ..intmap import IntIntMap
from ..intmap import IntMap


##


def test_collections_have_zero_paal_annotations_and_no_builtin_fallbacks() -> None:
    """Verify every module in `paal/utils/collections/` is 100% pure stdlib Python with zero `__paal__`."""

    pkg_dir = os.path.dirname(os.path.dirname(__file__))
    py_files = [
        f for f in sorted(os.listdir(pkg_dir))
        if f.endswith('.py')
    ]
    assert py_files
    for fname in py_files:
        with open(os.path.join(pkg_dir, fname), encoding='utf-8') as f:
            src = f.read()
        tree = ast.parse(src, filename=fname)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith('paal'), (fname, alias.name)
            elif isinstance(node, ast.ImportFrom):
                assert not (node.module and node.module.startswith('paal')), (fname, node.module)
                # Relative imports are only allowed within `paal/utils/collections` itself (`level == 1`).
                assert node.level <= 1, (fname, node.level, node.module)
            elif isinstance(node, ast.Name):
                assert node.id != '__paal__', (fname, node.id)
            elif isinstance(node, ast.Attribute):
                assert node.attr != '__paal__', (fname, node.attr)
            elif isinstance(node, ast.Dict):
                for k in node.keys:
                    if isinstance(k, ast.Constant) and k.value == '__paal__':
                        raise AssertionError(f'unexpected __paal__ dict key in {fname}')
            elif isinstance(node, ast.ClassDef):
                assert not node.decorator_list, (fname, node.name, node.decorator_list)


_BS = ta.TypeVar('_BS', BitIntSet, SparseBitIntSet)


@pytest.mark.parametrize('cls', [BitIntSet, SparseBitIntSet])
def test_bitset_edge_cases_and_fuzz(cls: type[_BS]) -> None:
    s = cls()
    assert not s and len(s) == 0 and list(s) == []
    assert 0 not in s and -1 not in s and 'a' not in s

    with pytest.raises(ValueError, match='non-negative'):
        s.add(-1)
    with pytest.raises(KeyError):
        s.remove(0)
    with pytest.raises(KeyError):
        s.pop()

    # Word boundary values: 0, 1, 31, 32, 33, 63, 64, 65, 95, 96, 255, 256
    boundary = [0, 1, 31, 32, 33, 63, 64, 65, 95, 96, 255, 256]
    for x in boundary:
        s.add(x)
        assert x in s and s.has(x)
    assert sorted(s) == boundary
    assert len(s) == len(boundary)
    assert list(s.iter_from(0)) == boundary
    assert list(s.iter_from(32)) == [x for x in boundary if x >= 32]
    assert list(s.iter_from(64)) == [x for x in boundary if x >= 64]
    assert list(s.iter_from(65)) == [x for x in boundary if x >= 65]
    assert list(s.iter_from(300)) == []
    assert s.to_list(33) == [x for x in boundary if x >= 33]

    c = s.copy()
    assert c == s and c.equal(s)
    c.remove(31)
    assert 31 not in c and 31 in s and c != s
    c.discard(-5)
    c.discard(99999)

    c2 = cls()
    c2.copy_from(s)
    assert c2 == s
    popped = set()
    while c2:
        popped.add(c2.pop())
    assert popped == set(boundary) and len(c2) == 0

    # Randomized differential fuzzing vs Python `set`
    rng = random.Random(12345)
    ref_a: set[int] = set()
    ref_b: set[int] = set()
    sa = cls()
    sb = cls()
    for _ in range(400):
        op = rng.randrange(12)
        v = rng.choice([rng.randrange(0, 140), rng.randrange(0, 1024)])
        if op in (0, 1, 2):
            sa.add(v)
            ref_a.add(v)
        elif op == 3:
            sb.add(v)
            ref_b.add(v)
        elif op == 4:
            sa.discard(v)
            ref_a.discard(v)
        elif op == 5:
            sb.discard(v)
            ref_b.discard(v)
        elif op == 6:
            assert (v in sa) == (v in ref_a)
            assert sa.has(v) == (v in ref_a)
        elif op == 7:
            sa |= sb
            ref_a |= ref_b
        elif op == 8:
            sa &= sb
            ref_a &= ref_b
        elif op == 9:
            sa -= sb
            ref_a -= ref_b
        elif op == 10:
            sc = cls(rng.sample(range(200), 10))
            ref_c = set(sc)
            sa.ior_sub(sb, sc)
            ref_a |= (ref_b - ref_c)
        else:
            assert sa.isdisjoint(sb) == ref_a.isdisjoint(ref_b)
            assert sa.equal(sb) == (ref_a == ref_b)

        assert len(sa) == len(ref_a)
        assert bool(sa) == bool(ref_a)
        assert sorted(sa) == sorted(ref_a)

    sa.clear()
    assert len(sa) == 0 and not sa and list(sa) == []


def test_sparse_bitset_high_sparse_elements() -> None:
    s = SparseBitIntSet([0, 31, 32, 63, 1_000_000, 10_000_000])
    assert len(s) == 6
    assert 1_000_000 in s and 10_000_000 in s and 999_999 not in s
    assert list(s) == [0, 31, 32, 63, 1_000_000, 10_000_000]
    assert list(s.iter_from(1_000_000)) == [1_000_000, 10_000_000]
    s.discard(1_000_000)
    assert list(s) == [0, 31, 32, 63, 10_000_000]


def test_hash_int_set_edge_cases_and_fuzz() -> None:
    s = HashIntSet()
    assert not s and len(s) == 0
    assert 0 not in s and 'x' not in s
    with pytest.raises(KeyError):
        s.remove(1)
    with pytest.raises(KeyError):
        s.pop()

    # Negative, zero, large compact & int64 boundary values
    specials = [-(1 << 58), -(1 << 31), -1, 0, 1, (1 << 31) - 1, 1 << 50, (1 << 58) - 1]
    for x in specials:
        s.add(x)
    assert set(s) == set(specials) and len(s) == len(specials)

    # Heavy tombstone churn (must compact tombstones without leaking capacity or looping forever)
    for rnd in range(10, 210):
        s.add(rnd)
        s.discard(rnd)
    assert set(s) == set(specials)

    rng = random.Random(999)
    sa = HashIntSet()
    sb = HashIntSet()
    ra: set[int] = set()
    rb: set[int] = set()
    for _ in range(500):
        op = rng.randrange(11)
        v = rng.randint(-500, 500)
        if op in (0, 1, 2):
            sa.add(v)
            ra.add(v)
        elif op == 3:
            sb.add(v)
            rb.add(v)
        elif op == 4:
            sa.discard(v)
            ra.discard(v)
        elif op == 5:
            sb.discard(v)
            rb.discard(v)
        elif op == 6:
            assert (v in sa) == (v in ra)
        elif op == 7:
            sa |= sb
            ra |= rb
        elif op == 8:
            sa &= sb
            ra &= rb
        elif op == 9:
            sa -= sb
            ra -= rb
        else:
            assert sa.isdisjoint(sb) == ra.isdisjoint(rb)
            assert sa.equal(sb) == (ra == rb)
        assert len(sa) == len(ra)
        assert set(sa) == ra

    c = sa.copy()
    assert c == sa
    popped = set()
    while c:
        popped.add(c.pop())
    assert popped == ra


def test_int_int_map_and_int_map_fuzz() -> None:
    m = IntIntMap()
    assert not m and len(m) == 0 and m.get(0) is None and m.get_int(0, -7) == -7
    assert 'k' not in m
    with pytest.raises(KeyError):
        _ = m[42]
    with pytest.raises(KeyError):
        del m[42]

    rng = random.Random(2026)
    ref: dict[int, int] = {}
    for _ in range(600):
        op = rng.randrange(7)
        k = rng.randint(-300, 300)
        v = rng.randint(-10_000, 10_000)
        if op in (0, 1):
            m[k] = v
            ref[k] = v
        elif op == 2:
            assert m.setdefault(k, v) == ref.setdefault(k, v)
        elif op == 3:
            assert m.get(k) == ref.get(k)
            assert m.get_int(k, -999999) == ref.get(k, -999999)
        elif op == 4:
            assert (k in m) == (k in ref)
            if k in ref:
                assert m[k] == ref[k]
        elif op == 5:
            if k in ref:
                del m[k]
                del ref[k]
        else:
            assert m.pop_int(k, -999999) == ref.pop(k, -999999)
        assert len(m) == len(ref)
        assert dict(m.items()) == ref

    mc = m.copy()
    assert dict(mc.items()) == ref
    mc.clear()
    assert len(mc) == 0 and dict(m.items()) == ref

    # IntMap[str]
    gm: IntMap[str] = IntMap()
    gref: dict[int, str] = {}
    for _ in range(400):
        op = rng.randrange(6)
        k = rng.randint(-200, 200)
        sv = f'v_{k}_{op}'
        if op in (0, 1):
            gm[k] = sv
            gref[k] = sv
        elif op == 2:
            assert gm.get(k) == gref.get(k)
            assert (k in gm) == (k in gref)
        elif op == 3 and k in gref:
            assert gm[k] == gref[k]
        elif op == 4 and k in gref:
            del gm[k]
            del gref[k]
        else:
            assert gm.pop(k, None) == gref.pop(k, None)
        assert len(gm) == len(gref)
        assert dict(gm.items()) == gref

    gmc = gm.copy()
    assert dict(gmc.items()) == gref
    gmc.clear()
    assert len(gmc) == 0 and dict(gm.items()) == gref


def test_int_list_operations() -> None:
    il = IntList()
    assert not il and len(il) == 0 and il.sum() == 0
    for i in range(50):
        il.append(i * 2 - 20)
    assert len(il) == 50 and bool(il)
    assert il.sum() == sum(i * 2 - 20 for i in range(50))
    assert il[0] == -20 and il[-1] == 78
    assert 0 in il and 999 not in il and 'a' not in il
    il[0] = 123
    assert il[0] == 123
    c = il.copy()
    assert c == il
    c.reverse()
    assert c.to_list() == list(reversed(il.to_list()))
    il.extend(c)
    assert len(il) == 100
    assert il.pop() == 123
    il.clear()
    assert len(il) == 0 and not il


def test_sparse_bitset_bulk_and_hybrid_ops_fuzz() -> None:
    import array as arr_mod

    from ..bitset import _EMPTY_U32

    # Copy-on-write sentinel must stay empty across all operations on small (<= 63) sets.
    s0 = SparseBitIntSet([0, 31, 32, 63])
    assert s0._buf is _EMPTY_U32  # noqa: SLF001
    s0c = s0.copy()
    assert s0c._buf is _EMPTY_U32 and s0c.equal(s0)  # noqa: SLF001
    s0.add(200)
    assert len(_EMPTY_U32) == 0 and s0c._buf is _EMPTY_U32  # noqa: SLF001
    assert s0.word32(0) == (1 | (1 << 31))
    assert s0.word32(1) == (1 | (1 << 31))
    assert s0.word32(200 >> 5) == (1 << (200 & 31))
    assert s0.word32(99) == 0
    s0.set_word32(5, 0xA5A50001)
    assert s0.word32(5) == 0xA5A50001
    s0.set_word32(5, 0)
    assert s0.word32(5) == 0

    # load_u32_slice
    raw = arr_mod.array('I', [0, 0x5, 0x80000001, 0, 0x10, 0])
    sl = SparseBitIntSet()
    sl.load_u32_slice(raw, 1, 4)
    assert sl.to_list() == [0, 2, 32, 63, 100]
    assert sl.to_list(0, 64) == [64, 66, 96, 127, 164]
    out_ext = [1, 2]
    sl.extend_list(out_ext, 33, 64)
    assert out_ext == [1, 2, 127, 164]
    sl.load_u32_slice(raw, 1, 2)
    assert sl.to_list() == [0, 2, 32, 63]
    assert len(_EMPTY_U32) == 0

    # Aliasing safety for ior_sub_changed
    sa_al = SparseBitIntSet([1, 40, 100, 300])
    sb_al = SparseBitIntSet([1, 100, 200, 400])
    assert sa_al.ior_sub_changed(sa_al, sb_al) is False
    assert sa_al.to_list() == [1, 40, 100, 300]
    assert sa_al.ior_sub_changed(sb_al, sa_al) is True
    assert sa_al.to_list() == [1, 40, 100, 200, 300, 400]
    assert sa_al.ior_sub_changed(sb_al, sa_al) is False

    # Differential fuzzing against Python `set` for all hybrid SparseBitIntSet <-> BitIntSet operations
    rng = random.Random(202612)
    for _ in range(300):
        vals_a = rng.sample(range(512), rng.randint(0, 25))
        vals_b = rng.sample(range(512), rng.randint(0, 25))
        vals_c = rng.sample(range(512), rng.randint(0, 25))
        ra, rb, rc = set(vals_a), set(vals_b), set(vals_c)
        sa = SparseBitIntSet(vals_a)
        sb = SparseBitIntSet(vals_b)
        sc = SparseBitIntSet(vals_c)
        bc = BitIntSet(vals_c, capacity_bits=rng.choice([0, 32, 64, 256, 512]))

        assert sa.issubset(sb) == ra.issubset(rb)
        assert sa.issubset_bitset(bc) == ra.issubset(rc)
        assert sa.isdisjoint_bitset(bc) == ra.isdisjoint(rc)
        assert sa.inter_count_bitset(bc) == len(ra & rc)
        assert sa.copy_inter_bitset(bc).to_list() == sorted(ra & rc)
        assert sa.diff_to_list(sb, 64) == sorted(x + 64 for x in (ra - rb))
        want_diff_bc = sorted(x + 64 for x in (ra - rb - rc))
        assert sa.diff_bitset_to_list(sb, bc, 64) == want_diff_bc
        out_arr = arr_mod.array('i', [0] * (len(ra) + 4))
        n_into = sa.diff_bitset_into(sb, bc, out_arr, 64)
        assert list(out_arr[:n_into]) == want_diff_bc

        sa_u = sa.copy()
        chg_u = sa_u.union_update_changed(sb)
        assert chg_u == (not rb.issubset(ra))
        assert sa_u.to_list() == sorted(ra | rb)

        sa_is = sa.copy()
        chg_is = sa_is.ior_sub_changed(sb, sc)
        assert chg_is == (not (rb - rc).issubset(ra))
        assert sa_is.to_list() == sorted(ra | (rb - rc))

        sa_iu = sa.copy()
        sa_iu.inter_update_bitset(bc)
        assert sa_iu.to_list() == sorted(ra & rc)

        sa_du = sa.copy()
        sa_du.diff_update_bitset(bc)
        assert sa_du.to_list() == sorted(ra - rc)

        bc_mut = bc.copy()
        got_da = sa.diff_and_add_to_bitset(bc_mut, 64)
        assert got_da == sorted(x + 64 for x in (ra - rc))
        assert bc_mut.to_list() == sorted(rc | ra)
        assert sa.issubset_bitset(bc_mut) is True
        assert sa.diff_and_add_to_bitset(bc_mut, 64) == []
    assert len(_EMPTY_U32) == 0


def test_sparse_bitset_inplace_merge_and_capacity_boundaries() -> None:
    """
    Verify zero-allocation backward-shift in-place merge in `SparseBitIntSet` (`union_update`, `union_update_changed`,
    `ior_sub_changed`), exact capacity boundaries (`na + rem == len(ab)` vs `len(ab) + 2`), cleared-buffer reuse,
    and self-aliasing safety.
    """

    # 1. Pre-grow capacity to 16 u32s (8 chunks) then clear & populate with 3 high chunks so `na + rem <= len(ab)`.
    s = SparseBitIntSet([k * 32 for k in range(2, 10)])
    assert len(s._buf) >= 16  # noqa: SLF001
    buf_id = id(s._buf)  # noqa: SLF001
    s.clear()
    # Cleared buffer reuse in `add` (both `_sparse_add_slow` n==0 path and fast append path)
    s.add(10 * 32 + 1)
    s.add(20 * 32 + 2)
    s.add(30 * 32 + 3)
    assert id(s._buf) == buf_id  # noqa: SLF001
    assert s._n == 6  # noqa: SLF001

    # Interleaved merge with smaller/middle/larger keys fitting strictly inside existing capacity (`na + rem <= len`)
    other = SparseBitIntSet([5 * 32 + 4, 15 * 32 + 5, 20 * 32 + 6, 25 * 32 + 7])
    assert s.union_update_changed(other) is True
    assert id(s._buf) == buf_id  # noqa: SLF001  (zero allocation!)
    assert s.to_list() == sorted([
        5 * 32 + 4, 10 * 32 + 1, 15 * 32 + 5, 20 * 32 + 2, 20 * 32 + 6, 25 * 32 + 7, 30 * 32 + 3,
    ])
    # Idempotent re-union reports False and keeps same buffer
    assert s.union_update_changed(other) is False
    assert id(s._buf) == buf_id  # noqa: SLF001

    # 2. Exact capacity boundary: `na + rem == len(ab)` must stay in-place; `+2` must grow cleanly.
    cap = len(s._buf)  # noqa: SLF001
    s.clear()
    s.add(100 * 32)
    s.add(200 * 32)
    need_chunks = (cap - 4) // 2
    exact_other = SparseBitIntSet([(10 + k) * 32 + 1 for k in range(need_chunks)])
    s.union_update(exact_other)
    assert id(s._buf) == buf_id  # noqa: SLF001
    assert s._n == cap  # noqa: SLF001
    assert s.to_list() == sorted([100 * 32, 200 * 32] + [(10 + k) * 32 + 1 for k in range(need_chunks)])

    # One more chunk exceeds capacity -> grows cleanly with all bits preserved
    s.union_update(SparseBitIntSet([3 * 32 + 7]))
    assert s.has(3 * 32 + 7) and s.has(100 * 32) and s.has(200 * 32)
    assert len(s) == need_chunks + 3

    # 3. Zero-alloc in-place `_ior_sub_merge` when capacity suffices, and self-aliasing `self is sub_src` safety!
    a = SparseBitIntSet([k * 32 for k in range(2, 12)])
    a_buf_id = id(a._buf)  # noqa: SLF001
    a.clear()
    a.add(10 * 32 + 1)
    a.add(20 * 32 + 2)
    add_src = SparseBitIntSet([4 * 32 + 1, 8 * 32 + 2, 10 * 32 + 3, 15 * 32 + 4, 25 * 32 + 5])
    sub_src = SparseBitIntSet([8 * 32 + 2, 25 * 32 + 5])
    assert a.ior_sub_changed(add_src, sub_src) is True
    assert id(a._buf) == a_buf_id  # noqa: SLF001  (zero allocation!)
    assert a.to_list() == sorted([4 * 32 + 1, 10 * 32 + 1, 10 * 32 + 3, 15 * 32 + 4, 20 * 32 + 2])

    # Self-aliasing: `a.ior_sub_changed(add_src, a)` must NOT corrupt `sub_src` while mutating `a`!
    a_self = SparseBitIntSet([10 * 32 + 1, 20 * 32 + 2])
    add_self = SparseBitIntSet([5 * 32 + 3, 10 * 32 + 1, 15 * 32 + 4, 20 * 32 + 2, 25 * 32 + 5])
    assert a_self.ior_sub_changed(add_self, a_self) is True
    assert a_self.to_list() == sorted([5 * 32 + 3, 10 * 32 + 1, 15 * 32 + 4, 20 * 32 + 2, 25 * 32 + 5])

    # 4. Exact-shift overlapping merge: `na + rem > len(ab)` yet `na + new_k <= len(ab)` MUST stay in-place!
    import array as _arr  # noqa: PLC0415

    ov = SparseBitIntSet([2 * 32 + 1] + [k * 32 + 1 for k in range(4, 9)])  # 6 chunks = 12 u32s -> cap 16
    assert len(ov._buf) == 16  # noqa: SLF001
    ov_id = id(ov._buf)  # noqa: SLF001
    # Interior missing key `3` forces `_sparse_union_merge` (`ia=2 < na=12`, `rem=12`, `na+rem=24 > 16`, `na+new_k=14`).
    ov_other = SparseBitIntSet([3 * 32 + 3] + [k * 32 + 2 for k in range(4, 9)])
    assert ov.union_update_changed(ov_other) is True
    assert id(ov._buf) == ov_id  # noqa: SLF001  (exact-shift avoided false growth!)
    assert ov.to_list() == sorted(
        [2 * 32 + 1, 3 * 32 + 3] + [k * 32 + 1 for k in range(4, 9)] + [k * 32 + 2 for k in range(4, 9)],
    )

    # Same interior overlapping exact-shift in `_ior_sub_merge`:
    ov2 = SparseBitIntSet([2 * 32 + 1] + [k * 32 + 1 for k in range(4, 9)])
    assert len(ov2._buf) == 16  # noqa: SLF001
    ov2_id = id(ov2._buf)  # noqa: SLF001
    ov2_add = SparseBitIntSet(
        [3 * 32 + 3] + [k * 32 + 2 for k in range(4, 9)] + [10 * 32 + 4, 11 * 32 + 5],
    )
    ov2_sub = SparseBitIntSet([10 * 32 + 4, 11 * 32 + 5])
    assert ov2.ior_sub_changed(ov2_add, ov2_sub) is True
    assert id(ov2._buf) == ov2_id  # noqa: SLF001
    assert ov2.to_list() == ov.to_list()

    # 5. Geometric growth across 8..1024 + `to_array_into` (exact + overflow `-1`) + `discard` shift loop.
    big = SparseBitIntSet()
    want_big: set[int] = set()
    for k in range(2, 300):
        v = k * 32 + (k % 31)
        big.add(v)
        want_big.add(v)
    assert big.to_list() == sorted(want_big)
    small_out = _arr.array('i', [0] * 10)
    assert big.to_array_into(small_out, 64) == -1
    full_out = _arr.array('i', [0] * 400)
    cnt = big.to_array_into(full_out, 64)
    assert cnt == len(want_big)
    assert list(full_out[:cnt]) == [x + 64 for x in sorted(want_big)]
    # Discard middle chunks exercising `while i < last` shift.
    for k in range(10, 290, 3):
        v = k * 32 + (k % 31)
        big.discard(v)
        want_big.discard(v)
    assert big.to_list() == sorted(want_big)


def test_sparse_ior_sub_growth_bounds() -> None:
    # The first key overlaps, then subtraction removes a word before the first insertion and another after it.
    sub = SparseBitIntSet([3 * 32, 5 * 32])
    for existing, incoming in [
        ([2, 7], range(2, 9)),  # lower and upper bounds both round to 16 u32s
        ([2, 7, 8, 9], range(2, 10)),  # upper bound rounds to 32, exact growth needs only 16
    ]:
        dst = SparseBitIntSet([k * 32 for k in existing])
        add = SparseBitIntSet([k * 32 for k in incoming])
        assert len(dst._buf) == 8  # noqa: SLF001
        assert dst.ior_sub_changed(add, sub)
        assert len(dst._buf) == 16  # noqa: SLF001
        assert dst.to_list() == [k * 32 for k in incoming if k not in (3, 5)]
        assert not dst.ior_sub_changed(add, sub)
