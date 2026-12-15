import pytest

from ..typemaps import DynamicTypeMap
from ..typemaps import TypeMap


##


def test_type_map_basic_get_and_indexing():
    class A:
        pass

    class B(A):
        pass

    class C:
        pass

    a = A()
    b = B()
    c = C()

    tm = TypeMap([a, b, c])

    # length, iteration, and items order
    assert len(tm) == 3
    assert list(iter(tm)) == [a, b, c]
    assert list(tm.items) == [a, b, c]

    # exact type lookups
    assert tm.get(A) is a
    assert tm[A] is a
    assert tm.get(B) is b
    assert tm[B] is b
    assert tm.get(C) is c
    assert tm[C] is c

    # get_any with single base and with tuple of bases
    any_a = tm.get_any(A)
    assert tuple(any_a) == (a, b)
    # cached result identity should be stable
    assert tm.get_any(A) is any_a

    any_ac = tm.get_any((A, C))
    assert tuple(any_ac) == (a, b, c)
    # cached result identity should be stable
    assert tm.get_any((A, C)) is any_ac


def test_type_map_duplicate_type_raises():
    # Same runtime type twice should raise
    with pytest.raises(ValueError):  # noqa: PT011
        TypeMap([1, 2])


def test_type_map_of_helper():
    class A:
        pass

    a = A()
    lst = [a]

    tm1 = TypeMap.of(lst)
    assert isinstance(tm1, TypeMap)

    tm2 = TypeMap.of(tm1)
    assert tm2 is tm1


def test_type_map_contains():
    class A:
        pass

    class B:
        pass

    tm: TypeMap[object] = TypeMap([A()])

    assert A in tm
    assert B not in tm


##


def test_dynamic_type_map_basic_and_cache():
    class A:
        pass

    class B(A):
        pass

    class C:
        pass

    a1 = A()
    b1 = B()
    c1 = C()
    b2 = B()
    a2 = A()

    dtm = DynamicTypeMap([a1, b1, c1, b2, a2])

    # Query by base class A picks A and all subclasses B, preserving order
    got_a = dtm[A]
    assert got_a == [a1, b1, b2, a2]
    # Cache identity should be reused for same key
    assert dtm[A] is got_a

    # Query by subclass B
    got_b = dtm[B]
    assert got_b == [b1, b2]
    assert dtm[B] is got_b

    # Query by unrelated C
    got_c = dtm[C]
    assert got_c == [c1]
    assert dtm[C] is got_c


def test_dynamic_type_map_weak_cache_flag():
    class A:
        pass

    a = A()
    dtm = DynamicTypeMap([a], weak=True)
    assert dtm.is_weak

    got = dtm[A]
    assert got == [a]
    # Identity should be stable across repeated lookups while the key is alive
    assert dtm[A] is got
