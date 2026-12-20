# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
The tiers of this engine (paal.hir.runtime.tiers, docs/84): a function begins in the first - its own code, and
recording - and is made again from what was recorded; what cannot be compiled goes to the interpreter or stays in
the first tier, never to another engine; and a tier is an entry in a table.
"""
import typing as ta

import pytest

from ... import _rt
from ... import get_code_state
from ... import get_compile_failure
from ... import get_compiled_metadata
from ...engines import get_engine
from ...testing import wait_jit_idle
from ...utils import dataclasses as dc
from ..lifting.errors import HirUnsupportedError
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.reading import RecordedProfile
from ..profiling.store import ProfileStore
from ..runtime import compiling
from ..runtime import engine as engine_module
from ..runtime import tiers
from ..runtime.engine import MAX_STORMS
from ..runtime.engine import STORM
from ..runtime.engine import HirEngine
from ..runtime.tiers import FIRST
from ..runtime.tiers import OPTIMIZING
from ..runtime.tiers import Tier
from ..testing import hir_session


##


def _fresh(src: str, name: str) -> ta.Callable[..., ta.Any]:
    ns: dict = {}
    exec(compile(src, f'<hir-tiers-{name}>', 'exec'), ns)  # noqa: S102
    return ns[name]


_SUM = 'def total(xs, k):\n    t = 0\n    for x in xs:\n        t += x * k\n    return t\n'


def _kinds_seen(fn, args, want, *, rounds: int = 60) -> list[str]:
    """Call `fn` until its code is of kind `want`: the kinds its code was, in the order they were seen."""

    seen: list[str] = []
    for _ in range(rounds):
        for _ in range(4):
            fn(*args)
        assert wait_jit_idle()
        md = get_compiled_metadata(fn)
        kind = str(md.get('kind')) if md is not None else 'none'
        if not seen or seen[-1] != kind:
            seen.append(kind)
        if kind == want:
            break
    return seen


def test_a_function_begins_in_the_first_tier_and_is_made_again_from_what_it_recorded() -> None:
    total = _fresh(_SUM, 'total')
    with hir_session():
        counts = dict(get_engine('hir').by_tier)  # type: ignore[attr-defined]
        total([1, 2], 3)
        total([1, 2], 3)
        assert wait_jit_idle()
        first = get_compiled_metadata(total)
        assert first is not None and (first['kind'], first['tier']) == ('hir_first', 'first'), first
        store = first['profile']
        assert isinstance(store, ProfileStore) and first['records_into'] is store
        assert first['typed'] >= 0 and not first['settled']
        seen = _kinds_seen(total, ([1, 2], 3), 'hir')
        assert seen[-1] == 'hir', seen
        md = get_compiled_metadata(total)
        assert md is not None and md['tier'] == 'optimizing' and md['profile'] is store, md
        assert md['records_into'] is None  # (the optimizing tier records nothing)
        # ... made from what the first tier's code saw: the loop's arithmetic is two ints'
        at = next(off for off in store.offsets('operand_types'))
        assert RecordedProfile(store).read(OperandTypes, at) is not None
        now = get_engine('hir').by_tier  # type: ignore[attr-defined]
        assert now.get('first', 0) > counts.get('first', 0) and now.get('optimizing', 0) > counts.get('optimizing', 0)
        assert [total([1, 2, 3], 2) for _ in range(20)] == [12] * 20


def test_what_the_first_tier_cannot_compile_is_the_interpreters(monkeypatch) -> None:
    total = _fresh(_SUM, 'total')
    real = engine_module.compile_code

    def refusing(code, made, **kwargs):
        if code is total.__code__:
            raise HirUnsupportedError('test', 'refused for the test')
        return real(code, made, **kwargs)

    monkeypatch.setattr(engine_module, 'compile_code', refusing)
    with hir_session():
        refused = get_engine('hir').refused  # type: ignore[attr-defined]
        before = refused.get('test', 0)
        for _ in range(3):
            assert [total([1, 2, 3], 2) for _ in range(10)] == [12] * 10
            assert wait_jit_idle()
        # (one request: the compile tried from the interpreter's hints, where it had any, and then from nothing)
        tried = refused.get('test', 0) - before
        assert tried in (1, 2), refused
        for _ in range(3):  # ... and a failed code object is not asked about again
            assert [total([1, 2, 3], 2) for _ in range(10)] == [12] * 10
            assert wait_jit_idle()
        assert refused.get('test', 0) - before == tried
        assert get_compiled_metadata(total) is None
        failure = get_compile_failure(total)
        assert failure is not None and failure.reason == 'test', failure
        assert get_code_state(total)['state'] == 'FAILED'


def test_what_the_next_tier_cannot_compile_keeps_its_first_tier_code(monkeypatch) -> None:
    total = _fresh(_SUM, 'total')
    real = engine_module.compile_code

    def refusing(code, made, **kwargs):
        if code is total.__code__ and made.tier.speculates:
            raise HirUnsupportedError('test', 'refused for the test')
        return real(code, made, **kwargs)

    monkeypatch.setattr(engine_module, 'compile_code', refusing)
    with hir_session():
        for _ in range(8):
            assert [total([1, 2, 3], 2) for _ in range(10)] == [12] * 10
            assert wait_jit_idle()
        md = get_compiled_metadata(total)
        assert md is not None and md['kind'] == 'hir_first', md
        failure = get_compile_failure(total)
        assert failure is not None and failure.reason == 'test', failure
        assert get_code_state(total)['state'] == 'READY'
        refused = get_engine('hir').refused['test']  # type: ignore[attr-defined]
        for _ in range(4):  # (and it is not asked about again)
            assert [total([1, 2, 3], 2) for _ in range(30)] == [12] * 30
            assert wait_jit_idle()
        assert get_engine('hir').refused['test'] == refused  # type: ignore[attr-defined]


def test_a_compile_that_fails_as_none_should_is_kept_to_look_at_and_goes_where_a_refusal_goes(monkeypatch) -> None:
    total = _fresh(_SUM, 'total')
    real = engine_module.compile_code

    def broken(code, made, **kwargs):
        if code is total.__code__ and made.tier.speculates:
            raise RuntimeError('a bug of the engine')
        return real(code, made, **kwargs)

    monkeypatch.setattr(engine_module, 'compile_code', broken)
    with hir_session():
        errors = get_engine('hir').errors  # type: ignore[attr-defined]
        before = len(errors)
        for _ in range(8):
            assert [total([1, 2, 3], 2) for _ in range(10)] == [12] * 10
            assert wait_jit_idle()
        assert len(errors) == before + 1 and 'a bug of the engine' in errors[-1].traceback
        md = get_compiled_metadata(total)
        assert md is not None and md['kind'] == 'hir_first', md


def test_code_that_keeps_leaving_past_what_a_recompile_answers_goes_back_to_the_first_tier(monkeypatch) -> None:
    # (the engine's decision, on a function's history as its metadata has it)
    monkeypatch.setattr(_rt, 'get_code_state', lambda code: {'deopts': 10 * STORM, 'deopt_sites': {4: 10 * STORM}})
    prev = {'kind': 'hir', 'storms': MAX_STORMS, 'deopts_at_compile': 0, 'site_leaves': (4,), 'despecialized': ()}
    code = _fresh(_SUM, 'total').__code__
    plan = HirEngine()._review(code, prev)  # noqa: SLF001
    assert plan is not None and plan.tier is FIRST and plan.settled and plan.observed, plan
    # ... and before that: the instruction it left at is lifted as itself, in the same tier
    plan = HirEngine()._review(code, {**prev, 'storms': 0})  # noqa: SLF001
    assert plan is not None and plan.tier is OPTIMIZING and plan.despecialize == {4} and plan.storms == 1, plan


def test_a_tier_is_an_entry_in_a_table(monkeypatch) -> None:
    # A third tier between the two, for this test: made from the profile like the optimizing one, recording one
    # kind like the first - and a function goes through all three, with nothing else told about it.
    first = dc.replace(FIRST, then='warm')
    warm = Tier(
        name='warm', kind='hir_warm', speculates=True, hints=False, records=frozenset({'callees'}),
        promote_after=8, then='optimizing')
    table = {t.name: t for t in (first, warm, OPTIMIZING)}
    by_kind = {t.kind: t for t in table.values()}
    for module in (tiers, engine_module, compiling):
        if hasattr(module, 'TIERS'):
            monkeypatch.setattr(module, 'TIERS', table)
        monkeypatch.setattr(module, 'BY_KIND', by_kind)
    monkeypatch.setattr(engine_module, 'ENTRY', first)

    src = (
        'def helper(x):\n    return x + 1\n'
        'def use(xs):\n    t = 0\n    for x in xs:\n        t += helper(x)\n    return t\n'
    )
    ns: dict = {}
    exec(compile(src, '<hir-tiers-three>', 'exec'), ns)  # noqa: S102
    use = ns['use']
    with hir_session():
        seen = _kinds_seen(use, ([1, 2, 3],), 'hir')
        assert seen == ['hir_first', 'hir_warm', 'hir'] or seen == ['none', 'hir_first', 'hir_warm', 'hir'], seen
        md = get_compiled_metadata(use)
        assert md is not None and md['tier'] == 'optimizing'
        assert [use([1, 2, 3]) for _ in range(20)] == [9] * 20


def test_a_tier_records_the_kinds_its_policy_names() -> None:
    assert {p.name for p in FIRST.probes()} >= {'operand_types', 'receivers', 'callees'}
    assert OPTIMIZING.probes() == ()
    only = dc.replace(FIRST, records=frozenset({'callees'}))
    assert [p.name for p in only.probes()] == ['callees']
    with pytest.raises(KeyError):
        dc.replace(FIRST, records=frozenset({'no_such_kind'})).probes()


def test_late_arriving_type_reprofiles_into_polymorphic_pic() -> None:
    class Base:
        __slots__ = ('a', 'b')

        def __init__(self, a: int, b: int) -> None:
            self.a = a
            self.b = b

    class Sub(Base):
        __slots__ = ('c',)

        def __init__(self, a: int, b: int, c: int) -> None:
            super().__init__(a, b)
            self.c = c

    def touch(obj, v):
        obj.a = v
        obj.b = v + 1
        return obj.a + obj.b

    with hir_session():
        # Warm up and promote with only Base (monomorphic)
        assert _kinds_seen(touch, (Base(0, 0), 1), 'hir')[-1] == 'hir'
        # Now feed Sub -> storms monomorphic Base guard -> re-profiles -> compiles 2-way PIC with 0 steady deopts
        for _ in range(200):
            assert touch(Sub(0, 0, 9), 5) == 11
            assert touch(Base(0, 0), 3) == 7
        assert wait_jit_idle()
        for _ in range(80):
            assert touch(Sub(0, 0, 9), 5) == 11
        assert wait_jit_idle()
        md = get_compiled_metadata(touch)
        assert md is not None and md['kind'] == 'hir' and md.get('reprofiles', 0) >= 1, md
        assert not md.get('despecialized'), md
        before = get_code_state(touch)['deopts']
        for i in range(100):
            assert touch(Base(0, 0), i) == 2 * i + 1
            assert touch(Sub(0, 0, 1), i) == 2 * i + 1
        assert get_code_state(touch)['deopts'] == before


def test_hir_max_bytecode_cap_refuses_oversized_functions() -> None:
    from ... import get_compile_failure  # noqa: PLC0415
    from ... import install  # noqa: PLC0415
    from ... import shutdown  # noqa: PLC0415
    from ...api import force_fresh_next_session  # noqa: PLC0415
    from ...engines import get_engine  # noqa: PLC0415

    with pytest.raises(ValueError, match='max_bytecode'):
        install(engine='hir', max_bytecode=-1)

    body = ''.join(f'    x = x + {i}\n' for i in range(40))
    ns: dict = {}
    exec(f'def medium(x):\n{body}    return x\n', ns)  # noqa: S102
    medium = ns['medium']
    assert len(medium.__code__.co_code) > 200

    # Strict cap below medium's bytecode refuses it as 'too_large' cleanly without stalling workers.
    force_fresh_next_session()
    install(engine='hir', threshold=1, max_bytecode=128)
    try:
        before_ref = get_engine('hir').refused.get('too_large', 0)  # type: ignore[attr-defined]
        assert medium(10) == 10 + sum(range(40))
        assert wait_jit_idle()
        assert get_code_state(medium)['state'] == 'FAILED'
        fail = get_compile_failure(medium)
        assert fail is not None and fail.reason == 'too_large', fail
        assert get_engine('hir').refused.get('too_large', 0) > before_ref  # type: ignore[attr-defined]
    finally:
        shutdown()

    # max_bytecode=0 disables the limit and compiles the same function normally.
    force_fresh_next_session()
    install(engine='hir', threshold=1, max_bytecode=0)
    try:
        assert medium(10) == 10 + sum(range(40))
        assert wait_jit_idle()
        assert get_code_state(medium)['state'] == 'READY'
    finally:
        shutdown()


def test_size_scaled_enqueue_threshold_defers_large_cold_functions() -> None:
    from ... import install  # noqa: PLC0415
    from ... import shutdown  # noqa: PLC0415

    # Build a >2 KB function (~2.9 KB bytecode) and a tiny function (<100 B).
    body = ''.join(f'    x = (x + {i}) ^ {i + 1}\n' for i in range(90))
    ns: dict = {}
    exec(f'def big_cold(x):\n{body}    return x\ndef tiny_hot(x):\n    return x + 1\n', ns)  # noqa: S102
    big_cold, tiny_hot = ns['big_cold'], ns['tiny_hot']
    assert 2048 < len(big_cold.__code__.co_code) <= 4096
    assert len(tiny_hot.__code__.co_code) < 100
    expected = big_cold(7)

    install(engine='hir', threshold=2)
    try:
        for _ in range(3):
            assert tiny_hot(5) == 6
            assert big_cold(7) == expected
        assert wait_jit_idle()
        # Tiny function compiles immediately at threshold=2, while >2 KB function waits for 8x threshold (16 calls).
        assert get_code_state(tiny_hot)['state'] == 'READY'
        assert get_code_state(big_cold)['state'] == 'COUNTING'

        for _ in range(20):
            assert big_cold(7) == expected
        assert wait_jit_idle()
        assert get_code_state(big_cold)['state'] == 'READY'
    finally:
        shutdown()
