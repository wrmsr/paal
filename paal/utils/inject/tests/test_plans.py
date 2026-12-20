# ruff: noqa: SLF001
import concurrent.futures
import contextlib
import gc
import threading
import time
import typing as ta
import weakref

import pytest

from ... import check
from ... import inject as inj
from ..impl.elements import ElementCollection
from ..impl.injector import create_injector_impl
from ..impl.plans import ProvisionPlan
from ..impl.plans import ProvisionPlanCompiler
from ..impl.plans import compile_provision_plan
from ..impl.providers import InternalProvider
from ..impl.providers import ProviderImpl


##


@contextlib.contextmanager
def _no_gc() -> ta.Iterator[None]:
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if was_enabled:
            gc.enable()


class Leaf:
    pass


class Left:
    def __init__(self, leaf: Leaf) -> None:
        super().__init__()
        self.leaf = leaf


class Right:
    def __init__(self, leaf: Leaf) -> None:
        super().__init__()
        self.leaf = leaf


class Root:
    def __init__(self, left: Left, right: Right) -> None:
        super().__init__()
        self.left = left
        self.right = right


class BoundaryHoleProvider(ProviderImpl):
    def provide(self, injector: inj.Injector) -> ta.Any:
        return BoundaryB(injector.provide(Leaf))


class BoundaryB:
    def __init__(self, leaf: Leaf) -> None:
        super().__init__()
        self.leaf = leaf


class CompiledFirstRoot:
    def __init__(self, leaf: Leaf, b: BoundaryB) -> None:
        super().__init__()
        self.leaf = leaf
        self.b = b


class HoleFirstRoot:
    def __init__(self, b: BoundaryB, leaf: Leaf) -> None:
        super().__init__()
        self.b = b
        self.leaf = leaf


def _make_injector(
        ce: inj.CollectedElements,
        *,
        parent: inj.Injector | None = None,
        no_plans: bool = False,
) -> inj.Injector:
    return create_injector_impl(ce, parent, no_plans=no_plans)


##


def test_diamond_memoization_and_closed_const_plan() -> None:
    ce = inj.collect_elements(inj.as_elements(
        inj.bind(Leaf),
        inj.bind(Left),
        inj.bind(Right),
        inj.bind(Root),
        inj.bind(int, to_const=42),
        inj.bind(object, to_provider=inj.ConstProvider(None)),
    ))
    i = inj.create_injector(ce)

    p = compile_provision_plan(ce, Root)
    assert p.root_key == inj.as_key(Root)
    assert p.is_closed
    assert not p.is_degenerate

    r1 = p.provide(i)
    assert r1.left.leaf is r1.right.leaf
    r2 = p.provide(i)
    assert r2.left.leaf is r2.right.leaf
    assert r2.left.leaf is not r1.left.leaf

    # Const plans need zero slots and support None constants
    p_int = compile_provision_plan(ce, int)
    assert p_int.is_closed
    assert not p_int.is_degenerate
    assert p_int._n_slots == 0
    assert p_int.provide(i) == 42

    p_none = compile_provision_plan(ce, object)
    assert p_none.provide(i) is None
    assert i[object] is None


def test_singleton_cache_shared_bidirectionally_and_across_injectors() -> None:
    ce = inj.collect_elements(inj.as_elements(
        inj.bind(Leaf, singleton=True),
        inj.bind(Left),
        inj.bind(object, to_fn=lambda: None, singleton=True),
    ))
    p_leaf = compile_provision_plan(ce, Leaf)
    p_left = compile_provision_plan(ce, Left)

    i1 = inj.create_injector(ce)
    first = p_leaf.provide(i1)
    assert i1[Leaf] is first
    assert p_left.provide(i1).leaf is first

    # One compiled plan serves any injector over the same ElementCollection
    i2 = inj.create_injector(ce)
    second = i2[Leaf]
    assert second is not first
    assert p_leaf.provide(i2) is second
    assert p_left.provide(i2).leaf is second

    # Singleton returning None is cached without re-running provider
    calls = 0

    def make_none() -> None:
        nonlocal calls
        calls += 1

    ce_none = inj.collect_elements(inj.as_elements(inj.bind(object, to_fn=make_none, singleton=True)))
    i_none = inj.create_injector(ce_none)
    assert i_none[object] is None
    assert i_none[object] is None
    assert calls == 1


@pytest.mark.parametrize('no_plans', [False, True])
def test_singleton_depending_on_unscoped_diamond_parity(no_plans) -> None:
    class Svc:
        def __init__(self, leaf: Leaf) -> None:
            super().__init__()
            self.leaf = leaf

    class Top:
        def __init__(self, svc: Svc, leaf: Leaf) -> None:
            super().__init__()
            self.svc = svc
            self.leaf = leaf

    ce = inj.collect_elements(inj.as_elements(
        inj.bind(Leaf),
        inj.bind(Svc, singleton=True),
        inj.bind(Top),
    ))
    i = _make_injector(ce, no_plans=no_plans)

    t1 = i[Top]
    assert t1.svc.leaf is t1.leaf
    t2 = i[Top]
    assert t2.svc is t1.svc
    assert t2.svc.leaf is t1.leaf
    assert t2.leaf is not t1.leaf


def test_parent_delegation_and_optional_defaults() -> None:
    def make_label(leaf: Leaf, prefix: str = 'def', suffix: bytes = b'!') -> str:
        return f'{prefix}:{type(leaf).__name__}:{suffix.decode()}'

    pce1 = inj.collect_elements(inj.as_elements(
        inj.bind(Leaf, singleton=True),
        inj.bind(str, to_const='p1'),
    ))
    pce2 = inj.collect_elements(inj.as_elements(
        inj.bind(Leaf, singleton=True),
        inj.bind(bytes, to_const=b'?'),
    ))
    cce = inj.collect_elements(inj.as_elements(
        inj.bind(Left),
        inj.bind(str, tag='lbl', to_fn=make_label),
    ))

    p_left = compile_provision_plan(cce, Left)
    p_lbl = compile_provision_plan(cce, inj.as_key(str, tag='lbl'))
    assert not p_left.is_closed
    assert not p_lbl.is_closed

    parent1 = inj.create_injector(pce1)
    child1 = inj.create_injector(cce, parent=parent1)
    assert p_left.provide(child1).leaf is parent1[Leaf]
    assert p_lbl.provide(child1) == 'p1:Leaf:!'

    parent2 = inj.create_injector(pce2)
    child2 = inj.create_injector(cce, parent=parent2)
    assert p_left.provide(child2).leaf is parent2[Leaf]
    assert p_lbl.provide(child2) == 'def:Leaf:?'

    # Locally-bound optional whose own dependency is unbound must raise UnboundKeyError
    def make_broken(missing: float) -> str:
        return str(missing)

    def use_opt(s: str = 'fallback') -> str:
        return s

    ce_broken = inj.collect_elements(inj.as_elements(
        inj.bind(make_broken),
        inj.bind(str, tag='out', to_fn=use_opt),
    ))
    i_broken = inj.create_injector(ce_broken)
    with pytest.raises(inj.UnboundKeyError) as ei:
        i_broken.provide(inj.as_key(str, tag='out'))
    assert ei.value.key == inj.as_key(float)
    assert list(check.not_none(ei.value.chain).keys) == [
        inj.as_key(str, tag='out'),
        inj.as_key(str),
        inj.as_key(float),
    ]


def test_cross_boundary_coherence_and_shared_requests() -> None:
    def make_ce(root_cls: type) -> inj.CollectedElements:
        return inj.collect_elements(inj.as_elements(
            inj.bind(Leaf),
            inj.Binding(inj.as_key(BoundaryB), InternalProvider(BoundaryHoleProvider())),
            inj.bind(root_cls),
        ))

    # Compiled node first, hole second: compiled value mirrored into ambient request
    ce_cf = make_ce(CompiledFirstRoot)
    i_cf = inj.create_injector(ce_cf)
    p_cf = compile_provision_plan(ce_cf, CompiledFirstRoot)
    assert not p_cf.is_closed
    r_cf = p_cf.provide(i_cf)
    assert r_cf.b.leaf is r_cf.leaf

    # Hole first, compiled node second: ambient value read back by compiled node
    ce_hf = make_ce(HoleFirstRoot)
    i_hf = inj.create_injector(ce_hf)
    p_hf = compile_provision_plan(ce_hf, HoleFirstRoot)
    assert not p_hf.is_closed
    r_hf = p_hf.provide(i_hf)
    assert r_hf.b.leaf is r_hf.leaf

    # Shared request across sibling closed plans in inject() / provide_kwargs()
    ce_sib = inj.collect_elements(inj.as_elements(
        inj.bind(Leaf),
        inj.bind(Left),
        inj.bind(Right),
    ))
    i_sib = inj.create_injector(ce_sib)
    assert compile_provision_plan(ce_sib, Left).is_closed
    assert compile_provision_plan(ce_sib, Right).is_closed

    def combine(left: Left, right: Right) -> tuple[Left, Right]:
        return (left, right)

    l_val, r_val = i_sib.inject(combine)
    assert l_val.leaf is r_val.leaf

    # Direct plan.provide() inside an existing request joins and mirrors it
    p_right = compile_provision_plan(ce_sib, Right)

    def with_plan(left: Left) -> tuple[Left, Right]:
        return (left, p_right.provide(i_sib))

    l2, r2 = i_sib.inject(with_plan)
    assert l2.leaf is r2.leaf

    # Direct plan.provide() on a facade supporting i[Injector]
    class Facade(inj.Injector):
        def __init__(self, inner: inj.Injector) -> None:
            super().__init__()
            self._inner = inner

        def try_provide(self, key: ta.Any) -> ta.Any:
            return self._inner.try_provide(key)

        def provide(self, key: ta.Any) -> ta.Any:
            return self._inner.provide(key)

        def provide_kwargs(self, kt: inj.KwargsTarget) -> ta.Mapping[str, ta.Any]:
            return self._inner.provide_kwargs(kt)

        def inject(self, obj: ta.Any) -> ta.Any:
            return self._inner.inject(obj)

    assert isinstance(p_right.provide(Facade(i_sib)).leaf, Leaf)


def test_degenerate_roots_multis_privates_and_compiler_reuse() -> None:
    class Secret:
        def __init__(self, leaf: Leaf) -> None:
            super().__init__()
            self.leaf = leaf

    class OuterUser:
        def __init__(self, leaf: Leaf, secret: Secret, nums: ta.AbstractSet[int]) -> None:
            super().__init__()
            self.leaf = leaf
            self.secret = secret
            self.nums = nums

    ce = check.isinstance(
        inj.collect_elements(inj.as_elements(
            inj.bind(Leaf),
            inj.bind(Left),
            inj.bind(int, tag='a', to_const=1),
            inj.bind(int, tag='b', to_const=2),
            inj.set_binder[int]().bind(inj.as_key(int, tag='a'), inj.as_key(int, tag='b')),
            inj.private(inj.bind(Secret, expose=True)),
            inj.bind(OuterUser),
        )),
        ElementCollection,
    )
    i = inj.create_injector(ce)

    # SetProvider and ExposedPrivateProvider are degenerate roots -> provision_plan returns None
    assert ce.provision_plan(inj.as_key(ta.AbstractSet[int])) is None
    assert ce.provision_plan(inj.as_key(Secret)) is None
    assert compile_provision_plan(ce, ta.AbstractSet[int]).is_degenerate
    assert compile_provision_plan(ce, ta.AbstractSet[int]).provide(i) == {1, 2}

    # OuterUser compiles to an open non-degenerate plan; outer Leaf is shared with private Secret!
    p_outer = ce.provision_plan(inj.as_key(OuterUser))
    assert p_outer is not None
    assert not p_outer.is_closed
    u = i[OuterUser]
    assert u.nums == {1, 2}
    assert u.secret.leaf is u.leaf

    # Reusing one compiler across an open root then a closed root keeps accurate per-root is_closed!
    compiler = ProvisionPlanCompiler(ce)
    po = compiler.compile(OuterUser)
    pl = compiler.compile(Left)
    assert not po.is_closed
    assert pl.is_closed
    assert not pl.is_degenerate


@pytest.mark.parametrize('no_plans', [False, True])
def test_error_and_cycle_chain_parity(no_plans) -> None:
    a, b, c = [inj.as_key(int, tag=t) for t in ('a', 'b', 'c')]
    ce_cyc = inj.collect_elements(inj.as_elements(
        inj.bind(a, to_key=b),
        inj.bind(b, to_key=c),
        inj.bind(c, to_key=a),
    ))
    i_cyc = _make_injector(ce_cyc, no_plans=no_plans)

    with pytest.raises(inj.CyclicDependencyError) as ei:
        i_cyc[a]
    assert ei.value.key == a
    assert list(check.not_none(ei.value.chain).keys) == [a, b, c, a]

    # Compile-time cycle detection directly
    with pytest.raises(inj.CyclicDependencyError) as cei:
        compile_provision_plan(ce_cyc, a)
    assert cei.value.key == a
    assert list(check.not_none(cei.value.chain).keys) == [a, b, c, a]

    # Reentrant self-cycle (unscoped & singleton)
    for singleton in (False, True):
        def make_self(injector: inj.Injector) -> int:
            return injector[int]

        ce_self = inj.collect_elements(inj.as_elements(inj.bind(make_self, singleton=singleton)))
        i_self = _make_injector(ce_self, no_plans=no_plans)
        with pytest.raises(inj.CyclicDependencyError) as sei:
            i_self[int]
        assert list(check.not_none(sei.value.chain).keys) == [inj.as_key(int), inj.as_key(int)]

        # Also via direct plan.provide()
        p_self = compile_provision_plan(ce_self, int)
        with pytest.raises(inj.CyclicDependencyError) as psei:
            p_self.provide(i_self)
        assert list(check.not_none(psei.value.chain).keys) == [inj.as_key(int), inj.as_key(int)]

    # Reentrant multi-hop cycle: A -> B(singleton) -> i[A]
    ka, kb = inj.as_key(int, tag='ra'), inj.as_key(int, tag='rb')

    def make_ra(x: int) -> int:
        return x

    def make_rb(injector: inj.Injector) -> int:
        return injector.provide(ka)

    ce_mh = inj.collect_elements(inj.as_elements(
        inj.bind(ka, to_fn=inj.KwargsTarget.of(make_ra, x=kb)),
        inj.bind(kb, to_fn=make_rb, singleton=True),
    ))
    i_mh = _make_injector(ce_mh, no_plans=no_plans)
    with pytest.raises(inj.CyclicDependencyError) as mhei:
        i_mh.provide(ka)
    assert list(check.not_none(mhei.value.chain).keys) == [ka, kb, ka]

    # Unbound dependency chain parity (unscoped & singleton)
    missing = inj.as_key(float, tag='missing')
    for singleton in (False, True):
        ce_ub = inj.collect_elements(inj.as_elements(
            inj.bind(420),
            inj.bind(tuple, to_fn=inj.KwargsTarget.of(lambda x, y: (x, y), x=int, y=str)),
            inj.bind(str, to_key=missing, singleton=singleton),
        ))
        i_ub = _make_injector(ce_ub, no_plans=no_plans)
        for fn in (
            lambda: i_ub.provide(tuple),
            lambda: i_ub.try_provide(tuple),
            lambda: compile_provision_plan(ce_ub, tuple).provide(i_ub),
        ):
            with pytest.raises(inj.UnboundKeyError) as uei:
                fn()
            assert uei.value.key == missing
            assert list(check.not_none(uei.value.chain).keys) == [inj.as_key(tuple), inj.as_key(str), missing]


def test_unplugging_and_dead_injector() -> None:
    ce = check.isinstance(
        inj.collect_elements(inj.as_elements(
            inj.bind(Leaf),
            inj.bind(Left),
            inj.bind(Right),
            inj.bind(Root),
        )),
        ElementCollection,
    )

    # Unplugged injector never compiles or caches plans (including across private children)
    ce_priv = check.isinstance(
        inj.collect_elements(inj.as_elements(
            inj.bind(Leaf),
            inj.private(inj.bind(Left, expose=True)),
        )),
        ElementCollection,
    )
    i_interp = _make_injector(ce, no_plans=True)
    r = i_interp[Root]
    assert r.left.leaf is r.right.leaf
    assert not ce._provision_plans

    i_priv_interp = _make_injector(ce_priv, no_plans=True)
    assert isinstance(i_priv_interp[Left].leaf, Leaf)
    assert not ce_priv._provision_plans
    assert ce_priv._private_infos is not None
    for pi in ce_priv._private_infos.values():
        assert not pi._ec._provision_plans

    # Unbound key on ElementCollection.provision_plan raises without caching; degenerate plan delegates
    with pytest.raises(inj.UnboundKeyError):
        ce.provision_plan(inj.as_key(float))
    assert inj.as_key(float) not in ce._provision_plans
    p_missing = compile_provision_plan(ce, float)
    assert p_missing.is_degenerate
    with pytest.raises(inj.UnboundKeyError) as mei:
        p_missing.provide(i_interp)
    assert list(check.not_none(mei.value.chain).keys) == [inj.as_key(float)]

    # Dead injector raises DeadInjectorError through plan.provide()
    class BoomError(RuntimeError):
        pass

    holder: list[inj.Injector] = []

    def boom(injector: inj.Injector) -> int:
        holder.append(injector)
        raise BoomError('boom')

    ce_dead = inj.collect_elements(inj.as_elements(
        inj.bind(int, to_fn=boom, singleton=True, eager=True),
        inj.bind(str, to_const='ok'),
    ))
    with pytest.raises(BoomError):
        inj.create_injector(ce_dead)

    p_str = compile_provision_plan(ce_dead, str)
    with pytest.raises(inj.DeadInjectorError) as dei:
        p_str.provide(holder[0])
    assert isinstance(dei.value.__cause__, BoomError)


def test_concurrent_free_threaded_plans_and_deadlock() -> None:
    calls = 0
    calls_lock = threading.Lock()
    barrier = threading.Barrier(8)

    class Heavy:
        def __init__(self) -> None:
            super().__init__()
            nonlocal calls
            time.sleep(0.02)
            with calls_lock:
                calls += 1

    class Wrap:
        def __init__(self, heavy: Heavy, root: Root) -> None:
            super().__init__()
            self.heavy = heavy
            self.root = root

    ce = inj.collect_elements(inj.as_elements(
        inj.bind(Heavy, singleton=True),
        inj.bind(Leaf),
        inj.bind(Left),
        inj.bind(Right),
        inj.bind(Root),
        inj.bind(Wrap),
    ))
    i = inj.create_injector(ce)

    def worker(_: int) -> Wrap:
        barrier.wait()
        w = i[Wrap]
        assert w.root.left.leaf is w.root.right.leaf
        return w

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(worker, range(8)))

    assert calls == 1
    assert all(w.heavy is results[0].heavy for w in results)
    assert len({id(w.root.left.leaf) for w in results}) == 8

    # Cross-thread singleton deadlock through compiled plans
    a_entered = threading.Event()
    b_entered = threading.Event()

    class CycA:
        def __init__(self, injector: inj.Injector) -> None:
            super().__init__()
            a_entered.set()
            b_entered.wait(timeout=5.0)
            injector.provide(CycB)

    class CycB:
        def __init__(self, injector: inj.Injector) -> None:
            super().__init__()
            b_entered.set()
            a_entered.wait(timeout=5.0)
            injector.provide(CycA)

    ce_dl = inj.collect_elements(inj.as_elements(
        inj.bind(CycA, singleton=True),
        inj.bind(CycB, singleton=True),
    ))
    i_dl = inj.create_injector(ce_dl)
    p_a = compile_provision_plan(ce_dl, CycA)
    p_b = compile_provision_plan(ce_dl, CycB)

    def dl_worker(idx: int) -> Exception | None:
        try:
            (p_a if idx == 0 else p_b).provide(i_dl)
            return None
        except Exception as e:  # noqa: BLE001
            return e

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        dl_res = list(ex.map(dl_worker, range(2)))

    cyc_errs = [e for e in dl_res if isinstance(e, inj.CyclicDependencyError)]
    assert len(cyc_errs) >= 1
    assert any(e.wait_chain is not None for e in cyc_errs)


def test_element_collection_and_plans_collect_without_gc() -> None:
    class Holder:
        def __init__(self, leaf: Leaf) -> None:
            super().__init__()
            self.leaf = leaf

    # Warm module-level reflection/inspection caches before measuring refcount reclamation
    warm_ce = inj.collect_elements(inj.as_elements(inj.bind(Leaf), inj.bind(Holder, singleton=True)))
    _ = inj.create_injector(warm_ce)[Holder]
    del warm_ce
    gc.collect()

    with _no_gc():
        es = inj.as_elements(inj.bind(Leaf), inj.bind(Holder, singleton=True))
        ec = check.isinstance(inj.collect_elements(es), ElementCollection)
        i = inj.create_injector(ec)
        h = i[Holder]
        assert isinstance(h, Holder)

        # Holding a compiled plan past the injector's death pins nothing injector-ward
        plan: ProvisionPlan | None = ec.provision_plan(inj.as_key(Holder))
        assert plan is not None

        i_ref = weakref.ref(i)
        h_ref = weakref.ref(h)
        del i, h
        assert i_ref() is None
        assert h_ref() is None

        ec_ref = weakref.ref(ec)
        del ec, es, plan
        assert ec_ref() is None
