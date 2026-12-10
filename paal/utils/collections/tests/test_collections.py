"""Pure-Python correctness, edge-case, and randomized differential fuzz tests for `paal.utils.collections`."""
import ast
import os
import random
import typing as ta

import pytest

from .. import BitIntSet
from .. import HashIntSet
from .. import IntIntMap
from .. import IntList
from .. import IntMap
from .. import SparseBitIntSet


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
