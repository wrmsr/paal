from ..maybes import Maybe


##


def test_maybes():
    m: Maybe[int] = Maybe.just(5)
    assert m.present
    assert m.must() == 5

    m = Maybe.nothing()
    assert not m.present


def test_maybes2():
    m = Maybe.just(10)
    assert m.must() == 10

    m2 = Maybe.just(Maybe.just(10))
    assert m2.must().must() == 10

    m2 = Maybe.just(Maybe.nothing())
    assert not m2.must().present


def test_cmp_ord():
    assert Maybe.nothing() < Maybe.just(1)
    assert Maybe.just(1) < Maybe.just(2)
    assert not (Maybe.just(1) > Maybe.just(2))
    assert not (Maybe.just(2) < Maybe.just(2))
    assert not (Maybe.just(2) < Maybe.just(1))
