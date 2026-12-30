# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Tests for Track 3B (`dict` subclasses and polymorphic `dict` subtypes in `CONTAINS_OP`, `BINARY_OP 26`,
`STORE_SUBSCR`) and Track 3A (direct/frameless protocol-entry dispatch via `CallGetter` for `@property`,
custom `__getattribute__` with and without `__getattr__`, `__getitem__`, `__contains__`, `__setitem__`,
and `__len__`).
"""
import builtins
import collections
import types
import typing as ta

import pytest

from ... import get_code_state
from ... import get_compiled_metadata
from ...targets import Target
from ...testing import wait_jit_idle
from ..lifting.subtypes import is_plain_dict_subclass
from ..runtime.compiling import Inputs
from ..runtime.compiling import generate
from ..runtime.compiling import plan_sites
from ..runtime.tiers import OPTIMIZING
from ..testing import check
from ..testing import hir_session
from ..testing import record
from ..vault.loader import LoadError
from ..vault.loader import materialize_artifact
from ..vault.reloc import compile_relocatable


##
# Module-level fixtures (Vault-symbolizable)


class _ContextDict(dict):
    def __init__(self, ctx: ta.Any, *args: ta.Any, **kwargs: ta.Any) -> None:
        super().__init__(*args, **kwargs)
        self.context = ctx


class _BaseContext:
    def __init__(self, dicts: list[dict[ta.Any, ta.Any]]) -> None:
        self.dicts = dicts

    def __getitem__(self, key: ta.Any) -> ta.Any:
        for d in reversed(self.dicts):
            if key in d:
                return d[key]
        raise KeyError(key)


def _use_ctx(c: _BaseContext, k: ta.Any) -> ta.Any:
    return c[k]


def _read_context_dict(d: _ContextDict, k: ta.Any) -> ta.Any:
    if k in d:
        return d[k]
    return -1


_EMPTY = object()


def _new_method_proxy(func: ta.Any) -> ta.Any:
    def inner(self: ta.Any, *args: ta.Any) -> ta.Any:
        if self._wrapped is _EMPTY:
            self._setup()
        return func(self._wrapped, *args)

    inner._mask_wrapped = False  # type: ignore[attr-defined]
    return inner


class _LazyTarget:
    def __init__(self) -> None:
        self.DEBUG = True
        self.NAME = 'prod'

    def greet(self, who: str) -> str:
        return f'hi {who}'


class _LazyObject:
    _wrapped: ta.Any = None

    def __init__(self) -> None:
        self._wrapped = _EMPTY

    def _setup(self) -> None:
        raise NotImplementedError

    def __getattribute__(self, name: str) -> ta.Any:
        if name == '_wrapped':
            return super().__getattribute__(name)
        value = super().__getattribute__(name)
        if not getattr(value, '_mask_wrapped', True):
            raise AttributeError
        return value

    __getattr__ = _new_method_proxy(getattr)


class _LazySettings(_LazyObject):
    def _setup(self) -> None:
        self._wrapped = _LazyTarget()

    def __getattr__(self, name: str) -> ta.Any:
        if self._wrapped is _EMPTY:
            self._setup()
        val = getattr(self._wrapped, name)
        self.__dict__[name] = val
        return val


def _use_lazy(s: _LazySettings) -> ta.Any:
    return s.DEBUG


def _outer_use_lazy(s: _LazySettings) -> ta.Any:
    return _use_lazy(s)


def _use_lazy_method(s: _LazySettings, who: str) -> ta.Any:
    return s.greet(who)


def _use_lazy_try(s: _LazySettings) -> ta.Any:
    try:
        return s.DOES_NOT_EXIST
    except AttributeError:
        return 'caught'


class _CustomGAOnly:
    def __init__(self, x: int) -> None:
        object.__setattr__(self, 'x', x)

    def __getattribute__(self, name: str) -> ta.Any:
        if name == 'magic':
            return object.__getattribute__(self, 'x') + 10
        return object.__getattribute__(self, name)


def _use_ga_only(o: _CustomGAOnly) -> ta.Any:
    return o.magic


class _BigMap:
    def __init__(self) -> None:
        self.data: dict[ta.Any, ta.Any] = {'a': 1, 'b': 2}
        self.hits = 0

    def __contains__(self, key: ta.Any) -> ta.Any:
        for _ in range(1):
            self.hits += 1
        return key in self.data

    def __setitem__(self, key: ta.Any, val: ta.Any) -> ta.Any:
        for _ in range(1):
            self.hits += 1
        self.data[key] = val
        return [key, val]  # freshly allocated non-None return to verify zero ref leaks

    def __len__(self) -> ta.Any:
        for _ in range(1):
            self.hits += 1
        return len(self.data)

    @property
    def count(self) -> int:
        for _ in range(1):
            self.hits += 1
        return len(self.data)

    @property
    def adder(self) -> ta.Callable[[int], int]:
        for _ in range(1):
            self.hits += 1
        return self._add

    def _add(self, n: int) -> int:
        return len(self.data) + n


def _use_contains(m: _BigMap, k: ta.Any) -> bool:
    return k in m


def _use_not_contains(m: _BigMap, k: ta.Any) -> bool:
    return k not in m


def _use_setitem(m: _BigMap, k: ta.Any, v: ta.Any) -> None:
    m[k] = v


def _use_len(m: _BigMap) -> int:
    return len(m)


def _use_prop(m: _BigMap) -> int:
    return m.count


def _use_prop_method(m: _BigMap, n: int) -> int:
    return m.adder(n)


##
# Track 3B: dict subclasses and polymorphic dict subtypes


def test_dict_subclass_and_polymorphic_base_context() -> None:
    c = _BaseContext([{'a': 1, 'b': 2}, _ContextDict(None, {'b': 20, 'c': 30})])
    reports: dict[str, ta.Any] = {}

    with hir_session(threshold=2, fresh=True, on_compile=lambda code, r: reports.__setitem__(code.co_qualname, r)):
        for _ in range(250):
            assert c['a'] == 1
            assert c['b'] == 20
            assert c['c'] == 30
        wait_jit_idle()
        for _ in range(250):
            assert _use_ctx(c, 'a') == 1
            assert _use_ctx(c, 'b') == 20
            assert _use_ctx(c, 'c') == 30
        wait_jit_idle()
        for _ in range(250):
            assert _use_ctx(c, 'a') == 1
            assert _use_ctx(c, 'c') == 30
        wait_jit_idle()

        d0 = get_code_state(_BaseContext.__getitem__)['deopts']
        d1 = get_code_state(_use_ctx)['deopts']
        for _ in range(50):
            assert _use_ctx(c, 'a') == 1
            assert _use_ctx(c, 'b') == 20
            assert _use_ctx(c, 'c') == 30
        assert get_code_state(_BaseContext.__getitem__)['deopts'] == d0
        assert get_code_state(_use_ctx)['deopts'] == d1

        with pytest.raises(KeyError):
            _use_ctx(c, 'missing')

    r_gi = reports['_BaseContext.__getitem__']
    assert r_gi.tier == 'optimizing' and r_gi.frameless
    assert 'GuardVersionSet dict. dict_contains' in r_gi.graph_text
    assert 'GuardVersionSet dict. dict_getitem' in r_gi.graph_text
    assert 'Leaf' not in r_gi.graph_text and 'Generic' not in r_gi.graph_text

    r_uc = reports['_use_ctx']
    assert r_uc.tier == 'optimizing' and r_uc.frameless
    assert 'CallGetter' in r_uc.graph_text
    assert 'Leaf' not in r_uc.graph_text and 'Generic' not in r_uc.graph_text

    check(
        _BaseContext.__getitem__,
        [
            (c, 'a'),
            (c, 'b'),
            (c, 'c'),
            (c, 'missing'),
        ],
    )
    check(_use_ctx, [(c, 'a'), (c, 'c'), (c, 'missing')])


def test_dict_subclass_upgrade_from_plain_dict_and_special_subclasses() -> None:
    # 1. Warm on plain dict first, then push _ContextDict -> upgrades cleanly without despecializing!
    c = _BaseContext([{'a': 1}])
    with hir_session(threshold=2, fresh=True):
        for _ in range(250):
            assert c['a'] == 1
        wait_jit_idle()
        c.dicts.append(_ContextDict(None, {'b': 2}))
        for _ in range(250):
            assert c['a'] == 1 and c['b'] == 2
        wait_jit_idle()
        for _ in range(50):
            assert c['a'] == 1 and c['b'] == 2
        wait_jit_idle()
        md = get_compiled_metadata(_BaseContext.__getitem__)
        assert md is not None
        assert md.get('tier') == 'optimizing'
        assert md.get('frameless_offset') is not None
        assert not md.get('despecialized')

    # 2. Monomorphic _ContextDict & OrderedDict: contains/getitem/setitem semantics.
    cd = _ContextDict(None, {'k': 7})
    check(_read_context_dict, [(cd, 'k'), (cd, 'z')])

    def store_and_read(d, k, v):
        d[k] = v
        return (k in d, d[k])

    check(store_and_read, [(_ContextDict(None), 'x', 42), (_ContextDict(None), 1, 'one')])
    od = collections.OrderedDict([('a', 1), ('b', 2)])
    check(store_and_read, [(od, 'c', 3), (od, 'a', 99)])

    # 3. defaultdict, Counter, and custom __missing__/__getitem__/__contains__ MUST NOT bypass overrides!
    dd: collections.defaultdict[str, int] = collections.defaultdict(lambda: 99)
    dd['x'] = 7
    cnt = collections.Counter({'a': 3})

    class CustomContainsDict(dict):
        def __contains__(self, key):
            return key == 'magic' or super().__contains__(key)

    class CustomGetDict(dict):
        def __getitem__(self, key):
            return super().__getitem__(key) * 10

    def get_item(d, k):
        return d[k]

    def has_key(d, k):
        return k in d

    check(get_item, [(dd, 'x'), (dd, 'missing')])
    check(get_item, [(cnt, 'a'), (cnt, 'missing')])
    check(get_item, [(CustomGetDict({'a': 4}), 'a')])
    check(has_key, [(CustomContainsDict({'a': 1}), 'a'), (CustomContainsDict({'a': 1}), 'magic')])

    # 4. Dynamic mutation adding __missing__ or overriding __contains__ invalidates immediately!
    class MutDict(dict):
        pass

    def get_mut(d, k):
        return d[k]

    def in_mut(d, k):
        return k in d

    with hir_session(threshold=2, fresh=True):
        m = MutDict({'a': 1})
        for _ in range(250):
            assert get_mut(m, 'a') == 1
            assert in_mut(m, 'a') is True
            assert in_mut(m, 'z') is False
        wait_jit_idle()
        MutDict.__missing__ = lambda self, k: f'miss:{k}'  # type: ignore[attr-defined]
        assert get_mut(m, 'nope') == 'miss:nope'
        assert get_mut(m, 'a') == 1
        MutDict.__contains__ = lambda self, k: True  # type: ignore[method-assign]
        assert in_mut(m, 'z') is True


def test_dict_subclass_mod4096_collision_stays_frameless() -> None:
    """
    A `dict` subclass whose `tp_version_tag` collides with `dict`'s tag mod 4096 (common in long-lived workers
    where heap tags wrap past multiples of 4096) must still plan `GuardVersionSet` cleanly via linear probing,
    keep `_BaseContext.__getitem__` frameless with 0 deopts on the colliding subclass, and round-trip in Vault.
    """

    from ... import _rt  # noqa: PLC0415

    dict_ver = _rt.type_version(dict)
    assert dict_ver > 0
    colliding_cls: type[dict[ta.Any, ta.Any]] | None = None
    for _ in range(4097):
        dummy = type('_VTagBump', (), {})
        if (_rt.type_version(dummy) + 1) & 4095 == (dict_ver & 4095):
            colliding_cls = type('_CollidingDict', (dict,), {})
            if (_rt.type_version(colliding_cls) & 4095) == (dict_ver & 4095):
                break
            colliding_cls = None
    assert colliding_cls is not None
    assert (_rt.type_version(colliding_cls) & 4095) == (dict_ver & 4095)

    class _CustomGetDict(dict):
        def __getitem__(self, key):
            return super().__getitem__(key) * 100

    c = _BaseContext([{'a': 1, 'b': 2}, _ContextDict(None, {'b': 20, 'c': 30})])
    reports: dict[str, ta.Any] = {}
    with hir_session(threshold=2, fresh=True, on_compile=lambda code, r: reports.__setitem__(code.co_qualname, r)):
        for _ in range(250):
            assert c['a'] == 1 and c['b'] == 20 and c['c'] == 30
        wait_jit_idle()
        for _ in range(250):
            assert c['a'] == 1 and c['b'] == 20 and c['c'] == 30
        wait_jit_idle()

        r_gi = reports['_BaseContext.__getitem__']
        assert r_gi.tier == 'optimizing' and r_gi.frameless
        assert 'GuardVersionSet dict. dict_contains' in r_gi.graph_text
        assert 'GuardVersionSet dict. dict_getitem' in r_gi.graph_text
        assert 'Leaf' not in r_gi.graph_text and 'Generic' not in r_gi.graph_text

        # Colliding subclass itself resolves via cold linear probe with zero deopts!
        c_col = _BaseContext([{'a': 1}, colliding_cls({'z': 99})])
        d0 = get_code_state(_BaseContext.__getitem__)['deopts']
        for _ in range(50):
            assert c_col['a'] == 1 and c_col['z'] == 99
        assert get_code_state(_BaseContext.__getitem__)['deopts'] == d0

        # Non-plain dict subclass still leaves cleanly and invokes override.
        assert _BaseContext([_CustomGetDict({'k': 7})])['k'] == 700

        # Vault relocation + reload + cross-arch codegen all succeed with colliding subclass live.
        prof = record(_BaseContext.__getitem__, [(c, 'a'), (c, 'b'), (c_col, 'z')], calls=3)
        bdict = builtins.__dict__
        made = Inputs(
            tier=OPTIMIZING,
            profile=prof,
            dicts=(_BaseContext.__getitem__.__globals__, bdict),
            site_plans=plan_sites(
                _BaseContext.__getitem__.__code__,
                prof,
                global_dicts=(id(_BaseContext.__getitem__.__globals__), id(bdict)),
            ),
        )
        art = compile_relocatable(_BaseContext.__getitem__.__code__, made)
        assert art is not None and art.subtype_tables
        mat = materialize_artifact(
            art,
            _BaseContext.__getitem__.__code__,
            own_globals=_BaseContext.__getitem__.__globals__,
            own_builtins=bdict,
        )
        assert mat is not None
        for arch in ('amd64', 'arm64'):
            gen = generate(_BaseContext.__getitem__.__code__, made, target=Target(arch, 'linux'))
            assert len(gen.machine) > 0


##
# Track 3A: Direct/frameless protocol-entry dispatch


def test_lazy_object_getattribute_and_getattr_hook() -> None:
    s = _LazySettings()
    _ = s.DEBUG
    _ = s.greet
    reports: dict[str, ta.Any] = {}

    with hir_session(threshold=2, fresh=True, on_compile=lambda code, r: reports.__setitem__(code.co_qualname, r)):
        for _ in range(250):
            assert s.DEBUG is True
        wait_jit_idle()
        for _ in range(250):
            assert _use_lazy(s) is True
            assert _outer_use_lazy(s) is True
        wait_jit_idle()
        for _ in range(250):
            assert _use_lazy(s) is True
            assert _outer_use_lazy(s) is True
        wait_jit_idle()

        # Hot path zero deopts on cached data attribute!
        d_ul = get_code_state(_use_lazy)['deopts']
        d_ol = get_code_state(_outer_use_lazy)['deopts']
        d_ga = get_code_state(_LazyObject.__getattribute__)['deopts']
        for _ in range(50):
            assert _use_lazy(s) is True
            assert _outer_use_lazy(s) is True
        assert get_code_state(_use_lazy)['deopts'] == d_ul
        assert get_code_state(_outer_use_lazy)['deopts'] == d_ol
        assert get_code_state(_LazyObject.__getattribute__)['deopts'] == d_ga

        for qn in ('_LazyObject.__getattribute__', '_use_lazy', '_outer_use_lazy'):
            r = reports[qn]
            assert r.tier == 'optimizing' and r.frameless, (qn, r.tier, r.frameless, r.graph_text)
            assert 'Generic' not in r.graph_text, (qn, r.graph_text)
        assert 'CallGetter' in reports['_use_lazy'].graph_text
        assert 'getattr_hook' in reports['_use_lazy'].graph_text

        # Cold AttributeError -> __getattr__ fallback from 1-level & 2-level frameless callers!
        s2 = _LazySettings()
        assert _use_lazy(s2) is True
        assert s2.NAME == 'prod'
        s3 = _LazySettings()
        assert _outer_use_lazy(s3) is True

        # Method-form (push_null) and try/except AttributeError around missing attr!
        for _ in range(250):
            assert _use_lazy_method(s, 'world') == 'hi world'
        wait_jit_idle()
        for _ in range(250):
            assert _use_lazy_method(s, 'world') == 'hi world'
        wait_jit_idle()
        s4 = _LazySettings()
        assert _use_lazy_method(s4, 'cold') == 'hi cold'
        s5 = _LazySettings()
        assert _use_lazy_try(s5) == 'caught'

    r_meth = reports['_use_lazy_method']
    assert r_meth.tier == 'optimizing' and 'CallGetter' in r_meth.graph_text and 'push_null' in r_meth.graph_text

    check(_use_lazy, [(_LazySettings(),), (s,)])
    check(_use_lazy_method, [(_LazySettings(), 'a'), (s, 'b')])
    check(_use_lazy_try, [(_LazySettings(),), (s,)])


def test_getattribute_edge_cases_non_attr_error_descriptors_and_extended_arg() -> None:
    # 1. Custom __getattribute__ WITHOUT __getattr__
    ga_only = _CustomGAOnly(5)
    check(_use_ga_only, [(ga_only,)])

    # 2. Non-AttributeError raised by __getattribute__ MUST NOT call __getattr__!
    ga_calls: list[str] = []

    class NonAttrErr:
        def __init__(self) -> None:
            object.__setattr__(self, 'ok', 1)

        def __getattribute__(self, name: str) -> ta.Any:
            if name == 'boom':
                raise ValueError('not attr error')
            return object.__getattribute__(self, name)

        def __getattr__(self, name: str) -> ta.Any:
            ga_calls.append(name)
            return f'fallback:{name}'

    def read_ok_or_boom(obj, flag):
        return obj.ok if flag else obj.boom

    def read_missing(obj):
        return obj.absent

    with hir_session(threshold=2, fresh=True):
        o = NonAttrErr()
        for _ in range(250):
            assert read_ok_or_boom(o, True) == 1
        wait_jit_idle()
        for _ in range(250):
            assert read_ok_or_boom(o, True) == 1
        wait_jit_idle()
        with pytest.raises(ValueError, match='not attr error'):
            read_ok_or_boom(o, False)
        assert ga_calls == []
        assert read_missing(o) == 'fallback:absent'
        assert ga_calls == ['absent']

    # 3. @staticmethod and @classmethod __getattr__ descriptors
    class StaticGA:
        def __init__(self) -> None:
            object.__setattr__(self, 'v', 10)

        def __getattribute__(self, name: str) -> ta.Any:
            return object.__getattribute__(self, name)

        @staticmethod
        def __getattr__(name: str) -> str:  # type: ignore[misc]
            return f'static:{name}'

    class ClassGA:
        TAG = 'cls'

        def __init__(self) -> None:
            object.__setattr__(self, 'v', 20)

        def __getattribute__(self, name: str) -> ta.Any:
            return object.__getattribute__(self, name)

        @classmethod
        def __getattr__(cls, name: str) -> str:
            return f'{cls.TAG}:{name}'

    def read_v_or_x(o, which):
        return o.v if which else o.x

    check(read_v_or_x, [(StaticGA(), True), (StaticGA(), False)])
    check(read_v_or_x, [(ClassGA(), True), (ClassGA(), False)])

    # 4. EXTENDED_ARG (> 140 co_names) on LOAD_ATTR hitting FRAMELESS_RESUME -> getattr_hook_fallback!
    ns: dict[str, ta.Any] = {}
    dummy_refs = '\n'.join(f'    if n == {i}: return o.a{i}' for i in range(150))
    src = f'def read_ext(o, n):\n{dummy_refs}\n    return o.target_late\n'
    exec(src, ns)  # noqa: S102
    read_ext = ns['read_ext']

    with hir_session(threshold=2, fresh=True):
        s_warm = _LazySettings()
        s_warm.__dict__['target_late'] = 'cached'
        for _ in range(250):
            assert s_warm.target_late == 'cached'
        wait_jit_idle()
        for _ in range(250):
            assert read_ext(s_warm, 999) == 'cached'
        wait_jit_idle()
        for _ in range(250):
            assert read_ext(s_warm, 999) == 'cached'
        wait_jit_idle()
        # Trigger cold FRAMELESS_RESUME -> getattr_hook_fallback on EXTENDED_ARG LOAD_ATTR!
        s_fresh = _LazySettings()
        s_fresh._wrapped = type('W', (), {'target_late': 'from_getattr'})()
        assert read_ext(s_fresh, 999) == 'from_getattr'

    # 5. Dynamic MRO override of __getattribute__ and __getattr__
    class DynGA:
        def __init__(self) -> None:
            object.__setattr__(self, 'x', 1)

        def __getattribute__(self, name: str) -> ta.Any:
            return object.__getattribute__(self, name)

    def read_dyn(o):
        return o.x

    with hir_session(threshold=2, fresh=True):
        d = DynGA()
        for _ in range(250):
            assert read_dyn(d) == 1
        wait_jit_idle()
        DynGA.__getattribute__ = lambda self, name: 999  # type: ignore[method-assign]
        assert read_dyn(d) == 999


def test_protocol_dunders_contains_setitem_len_and_property_frameless() -> None:
    bm = _BigMap()
    reports: dict[str, ta.Any] = {}

    with hir_session(threshold=2, fresh=True, on_compile=lambda code, r: reports.__setitem__(code.co_qualname, r)):
        for _ in range(250):
            assert ('a' in bm) is True and ('z' in bm) is False
            bm['c'] = 3
            assert len(bm) == 3
            assert bm.count == 3
            assert bm.adder(5) == 8
        wait_jit_idle()
        for _ in range(250):
            assert _use_contains(bm, 'a') is True and _use_contains(bm, 'z') is False
            assert _use_not_contains(bm, 'z') is True and _use_not_contains(bm, 'a') is False
            _use_setitem(bm, 'c', 3)
            assert _use_len(bm) == 3
            assert _use_prop(bm) == 3
            assert _use_prop_method(bm, 4) == 7
        wait_jit_idle()
        for _ in range(250):
            assert _use_contains(bm, 'a') is True
            assert _use_not_contains(bm, 'z') is True
            _use_setitem(bm, 'c', 3)
            assert _use_len(bm) == 3
            assert _use_prop(bm) == 3
            assert _use_prop_method(bm, 4) == 7
        wait_jit_idle()

        for fn, args in (
            (_use_contains, (bm, 'a')),
            (_use_not_contains, (bm, 'z')),
            (_use_setitem, (bm, 'c', 3)),
            (_use_len, (bm,)),
            (_use_prop, (bm,)),
            (_use_prop_method, (bm, 4)),
        ):
            d_before = get_code_state(fn)['deopts']
            for _ in range(30):
                fn(*args)
            assert get_code_state(fn)['deopts'] == d_before, fn.__name__

    for qn in ('_use_contains', '_use_not_contains', '_use_setitem', '_use_len', '_use_prop', '_use_prop_method'):
        r = reports[qn]
        assert r.tier == 'optimizing' and r.frameless, (qn, r.tier, r.frameless, r.graph_text)
        assert 'CallGetter' in r.graph_text, (qn, r.graph_text)
        assert 'Leaf' not in r.graph_text and 'Generic' not in r.graph_text, (qn, r.graph_text)

    # Forced-leave + refcount verification for every protocol op
    check(_use_contains, [(bm, 'a'), (bm, 'z')])
    check(_use_not_contains, [(bm, 'a'), (bm, 'z')])
    check(_use_setitem, [(bm, 'k', 123)])
    check(_use_len, [(bm,)])
    check(_use_prop, [(bm,)])
    check(_use_prop_method, [(bm, 10)])


def test_contains_and_len_validation_edge_cases_and_frameless_resume() -> None:
    class BadBool:
        def __bool__(self) -> bool:
            raise TypeError('bad bool')

    class OddContains:
        def __init__(self) -> None:
            self.mode = 0

        def __contains__(self, key: ta.Any) -> ta.Any:
            for _ in range(1):
                pass
            if self.mode == 0:
                return 1 if key == 'y' else 0
            if self.mode == 1:
                return BadBool()
            # Trigger deopt/resume via type change inside __contains__
            return key + 1

    def test_in(c, k):
        return k in c

    def test_not_in(c, k):
        return k not in c

    oc = OddContains()
    with hir_session(threshold=2, fresh=True):
        for _ in range(250):
            assert ('y' in oc) is True and ('n' in oc) is False
        wait_jit_idle()
        for _ in range(250):
            assert test_in(oc, 'y') is True and test_in(oc, 'n') is False
            assert test_not_in(oc, 'y') is False and test_not_in(oc, 'n') is True
        wait_jit_idle()
        for _ in range(250):
            assert test_in(oc, 'y') is True
            assert test_not_in(oc, 'n') is True
        wait_jit_idle()

        oc.mode = 1
        with pytest.raises(TypeError, match='bad bool'):
            test_in(oc, 'y')
        with pytest.raises(TypeError, match='bad bool'):
            test_not_in(oc, 'y')

        # Mid-callee FRAMELESS_RESUME returning non-bool int (must still convert & negate properly!)
        oc.mode = 2
        res_in = test_in(oc, 0)
        assert res_in is True and type(res_in) is bool
        res_ni = test_not_in(oc, 0)
        assert res_ni is False and type(res_ni) is bool
        res_ni2 = test_not_in(oc, -1)
        assert res_ni2 is True and type(res_ni2) is bool

    class OddLen:
        def __init__(self, val: ta.Any) -> None:
            self.val = val

        def __len__(self) -> ta.Any:
            for _ in range(1):
                pass
            return self.val

    def get_len(x):
        return len(x)

    ol = OddLen(5)
    with hir_session(threshold=2, fresh=True):
        for _ in range(250):
            assert len(ol) == 5
        wait_jit_idle()
        for _ in range(250):
            assert get_len(ol) == 5
        wait_jit_idle()
        for _ in range(250):
            assert get_len(ol) == 5
        wait_jit_idle()

        # bool -> exact int
        ol.val = True
        r_bool = get_len(ol)
        assert r_bool == 1 and type(r_bool) is int
        # 2**61 fits Py_ssize_t (> s59!)
        ol.val = 1 << 61
        r_big = get_len(ol)
        assert r_big == (1 << 61) and type(r_big) is int
        # negative -> ValueError
        ol.val = -1
        with pytest.raises(ValueError, match='>= 0'):
            get_len(ol)
        # float -> TypeError
        ol.val = 1.5
        with pytest.raises(TypeError):
            get_len(ol)
        # overflow -> OverflowError
        ol.val = 1 << 100
        with pytest.raises(OverflowError):
            get_len(ol)


##
# Vault relocation & cross-arch codegen checks


def test_protocol_entries_vault_roundtrip_and_cross_arch() -> None:
    s = _LazySettings()
    _ = s.DEBUG
    _ = s.greet
    c = _BaseContext([{'a': 1}, _ContextDict(None, {'b': 2})])
    bm = _BigMap()
    cd = _ContextDict(None, {'k': 9})

    # Collect profiles + verify Vault compile_relocatable / materialize_artifact round-trip & cross-arch!
    # First warm callees to frameless so CallGetter callers also compile frameless in Vault & cross-arch.
    with hir_session(threshold=2, fresh=True, hookless=False):
        for _ in range(250):
            assert s.DEBUG is True
            assert c['a'] == 1 and c['b'] == 2
            assert ('a' in bm) is True
            bm['c'] = 3
            assert len(bm) == 3
            assert bm.count == 3
            assert bm.adder(2) == 5
        wait_jit_idle()

        for fn, samples in (
            (_BaseContext.__getitem__, [(c, 'a'), (c, 'b')]),
            (_read_context_dict, [(cd, 'k'), (cd, 'z')]),
            (_use_ctx, [(c, 'a'), (c, 'b')]),
            (_use_lazy, [(s,)]),
            (_use_lazy_method, [(s, 'x')]),
            (_use_contains, [(bm, 'a'), (bm, 'z')]),
            (_use_not_contains, [(bm, 'a'), (bm, 'z')]),
            (_use_setitem, [(bm, 'c', 3)]),
            (_use_len, [(bm,)]),
            (_use_prop, [(bm,)]),
            (_use_prop_method, [(bm, 2)]),
        ):
            prof = record(fn, samples, calls=3)
            bdict = builtins.__dict__
            made = Inputs(
                tier=OPTIMIZING,
                profile=prof,
                dicts=(fn.__globals__, bdict),
                site_plans=plan_sites(fn.__code__, prof, global_dicts=(id(fn.__globals__), id(bdict))),
            )
            # Vault round-trip
            art = compile_relocatable(fn.__code__, made)
            assert art is not None and art.validations, fn.__name__
            mat = materialize_artifact(art, fn.__code__, own_globals=fn.__globals__, own_builtins=bdict)
            assert mat is not None, fn.__name__

            # Cross-arch amd64 + arm64 codegen
            for arch in ('amd64', 'arm64'):
                gen = generate(fn.__code__, made, target=Target(arch, 'linux'))
                assert len(gen.machine) > 0, (fn.__name__, arch)

        # Vault soundness: adding __getattr__ to _CustomGAOnly MUST reject cached artifact!
        bdict = builtins.__dict__
        ga_obj = _CustomGAOnly(7)
        ga_prof = record(_use_ga_only, [(ga_obj,)], calls=3)
        ga_made = Inputs(
            tier=OPTIMIZING,
            profile=ga_prof,
            dicts=(_use_ga_only.__globals__, bdict),
            site_plans=plan_sites(_use_ga_only.__code__, ga_prof),
        )
        ga_art = compile_relocatable(_use_ga_only.__code__, ga_made)
        assert ga_art is not None and ga_art.validations
        try:
            _CustomGAOnly.__getattr__ = lambda self, name: 0  # type: ignore[attr-defined]
            with pytest.raises(LoadError, match='__getattr__ hook mismatch'):
                materialize_artifact(
                    ga_art,
                    _use_ga_only.__code__,
                    own_globals=_use_ga_only.__globals__,
                    own_builtins=bdict,
                )
        finally:
            delattr(_CustomGAOnly, '__getattr__')

        # Vault soundness: adding __missing__ to _ContextDict MUST reject cached monomorphic artifact!
        cd_prof = record(_read_context_dict, [(cd, 'k')], calls=3)
        cd_made = Inputs(
            tier=OPTIMIZING,
            profile=cd_prof,
            dicts=(_read_context_dict.__globals__, bdict),
            site_plans=plan_sites(_read_context_dict.__code__, cd_prof),
        )
        cd_art = compile_relocatable(_read_context_dict.__code__, cd_made)
        assert cd_art is not None and cd_art.validations
        try:
            _ContextDict.__missing__ = lambda self, k: 0  # type: ignore[attr-defined]
            with pytest.raises(LoadError, match='plain_dict mismatch'):
                materialize_artifact(
                    cd_art,
                    _read_context_dict.__code__,
                    own_globals=_read_context_dict.__globals__,
                    own_builtins=bdict,
                )
        finally:
            delattr(_ContextDict, '__missing__')

        # Vault soundness: replacing _LazySettings.__getattr__ MUST reject cached getattr_hook artifact!
        lazy_prof = record(_use_lazy, [(s,)], calls=3)
        lazy_made = Inputs(
            tier=OPTIMIZING,
            profile=lazy_prof,
            dicts=(_use_lazy.__globals__, bdict),
            site_plans=plan_sites(_use_lazy.__code__, lazy_prof),
        )
        lazy_art = compile_relocatable(_use_lazy.__code__, lazy_made)
        assert lazy_art is not None and lazy_art.validations
        orig_lazy_ga = _LazySettings.__dict__['__getattr__']
        try:
            _LazySettings.__getattr__ = lambda self, name: 'replaced'  # type: ignore[method-assign]
            with pytest.raises(LoadError, match='getattr_hook'):
                materialize_artifact(
                    lazy_art,
                    _use_lazy.__code__,
                    own_globals=_use_lazy.__globals__,
                    own_builtins=bdict,
                )
        finally:
            _LazySettings.__getattr__ = orig_lazy_ga  # type: ignore[method-assign]


##
# Regression tests for protocol input lifetimes, __getattr__ hook capture, and dict MRO __missing__


def test_dict_missing_in_mixin_after_dict() -> None:
    class Fallback:
        def __missing__(self, key):
            return 'missing hook'

    class DeepMixin(Fallback):
        pass

    class WithFallback(dict, Fallback):
        pass

    class WithDeepMixin(dict, DeepMixin):
        pass

    assert not is_plain_dict_subclass(WithFallback, '__getitem__')
    assert not is_plain_dict_subclass(WithDeepMixin, '__getitem__')
    assert is_plain_dict_subclass(WithFallback, '__contains__')

    def read(d, key):
        try:
            return d[key]
        except KeyError:
            return 'caught KeyError'

    for cls in (WithFallback, WithDeepMixin):
        obj = cls(hit='present')
        assert read(obj, 'absent') == 'missing hook'

    with hir_session(threshold=2, fresh=True):
        d1 = WithFallback(hit='present')
        d2 = WithDeepMixin(hit='present')
        for _ in range(4):
            for _ in range(100):
                assert read(d1, 'hit') == 'present'
                assert read(d2, 'hit') == 'present'
            wait_jit_idle()
        md = get_compiled_metadata(read)
        assert md is not None and md.get('tier') == 'optimizing'
        assert read(d1, 'absent') == 'missing hook'
        assert read(d2, 'absent') == 'missing hook'


def test_protocol_entry_input_lifetime_and_resumed_conversion() -> None:
    """
    Protocol `CallGetter` entries (`in`, `not in`, `len`, `__setitem__`) must keep their temporary receiver/input
    references alive across `__bool__` / `__index__` conversion and discarded-result `__del__`, including on
    conversion exceptions, `direct_entries=False`, and mid-callee `FRAMELESS_RESUME`.
    """

    def _make_proto_ns() -> dict[str, ta.Any]:
        mod = types.ModuleType('_test_proto_lifetime_mod')
        exec(  # noqa: S102
            compile(
                """
import weakref

discard_alive = []
exc_alive = []


class Result:
    def __init__(self, owner, fail=''):
        self.ref = weakref.ref(owner)
        self.fail = fail

    def __bool__(self):
        alive = self.ref() is not None
        if self.fail == 'bool':
            exc_alive.append(alive)
            raise RuntimeError('bool failed')
        return alive

    def __index__(self):
        alive = self.ref() is not None
        if self.fail == 'index':
            exc_alive.append(alive)
            raise TypeError('index failed')
        if self.fail == 'neg':
            exc_alive.append(alive)
            return -1
        if self.fail == 'overflow':
            exc_alive.append(alive)
            return 1 << 100
        return 42 if alive else 0


class DiscardResult:
    def __init__(self):
        self.ref = None

    def __del__(self):
        if self.ref is not None:
            discard_alive.append(self.ref() is not None)


class Box:
    def __init__(self, item):
        self.item = item


class Container:
    def __init__(self, mode=0, fail=''):
        self.mode = mode
        self.fail = fail

    def __contains__(self, key):
        for _ in range(1):
            res = Result(self, self.fail)
        if self.mode == 1:
            _ = key + 1
        elif self.mode == 2:
            raise KeyError('contains err')
        return res

    def __len__(self):
        for _ in range(1):
            res = Result(self, self.fail)
        if self.mode == 1:
            _ = self.fail + ''
        elif self.mode == 2:
            raise RuntimeError('len err')
        return res

    def __setitem__(self, key, value):
        for _ in range(1):
            res = value.item
            value.item = None
            res.ref = weakref.ref(self)
        if self.mode == 1:
            _ = key + 1
        elif self.mode == 2:
            raise KeyError('setitem err')
        return res


def make_c(mode=0, fail=''):
    return Container(mode, fail)


def check_in(key, mode, fail):
    return key in make_c(mode, fail)


def check_not_in(key, mode, fail):
    return key not in make_c(mode, fail)


def check_len(mode, fail):
    return len(make_c(mode, fail))


def check_set(key, mode, box):
    make_c(mode)[key] = box


def check_set_fresh(key, mode):
    check_set(key, mode, Box(DiscardResult()))
""",
                '<_test_proto_lifetime_mod>',
                'exec',
            ),
            mod.__dict__,
        )
        return mod.__dict__

    # Refcount + forced-leave check on fresh code objects (checked under --hir-refs 8 too!).
    ns_chk = _make_proto_ns()
    check(ns_chk['check_in'], [('x', 0, '')], [('x', 0, 'bool'), ('x', 2, '')])
    check(ns_chk['check_not_in'], [('x', 0, '')], [('x', 0, 'bool'), ('x', 2, '')])
    check(ns_chk['check_len'], [(0, '')], [(0, 'index'), (0, 'neg'), (0, 'overflow'), (2, '')])
    check(ns_chk['check_set_fresh'], [('k', 0)], [('k', 2)])

    for direct in (True, False):
        ns = _make_proto_ns()
        discard_alive: list[bool] = ns['discard_alive']
        exc_alive: list[bool] = ns['exc_alive']
        check_in = ns['check_in']
        check_not_in = ns['check_not_in']
        check_len = ns['check_len']
        check_set = ns['check_set']
        box_cls = ns['Box']
        discard_cls = ns['DiscardResult']
        container_cls = ns['Container']
        reports: dict[str, ta.Any] = {}
        with hir_session(
            threshold=2,
            fresh=True,
            direct_entries=direct,
            on_compile=lambda co, r: reports.__setitem__(co.co_qualname, r),
        ):
            # Warm callees to frameless first so CallGetter callers compile frameless deterministically.
            c0 = container_cls(0, '')
            for _ in range(4):
                for _ in range(60):
                    assert ('x' in c0) is True
                    assert len(c0) == 42
                    c0['k'] = box_cls(discard_cls())
                wait_jit_idle()

            for _ in range(5):
                for _ in range(60):
                    assert check_in('x', 0, '') is True
                    assert check_not_in('x', 0, '') is False
                    assert check_len(0, '') == 42
                    check_set('k', 0, box_cls(discard_cls()))
                wait_jit_idle()

            # Verify CallGetter compiled (and both caller + callee are frameless when direct=True).
            for fn in (check_in, check_not_in, check_len, check_set):
                rep = reports.get(fn.__qualname__)
                assert rep is not None and rep.tier == 'optimizing', (direct, fn.__name__, rep)
                assert 'CallGetter' in rep.graph_text, (direct, fn.__name__, rep.graph_text)
                if direct:
                    assert rep.frameless is True, (fn.__name__, rep.graph_text)
            if direct:
                for dname in ('__contains__', '__len__', '__setitem__'):
                    drep = reports.get(getattr(container_cls, dname).__qualname__)
                    assert drep is not None and drep.frameless is True, (dname, drep)

            # Fast path + discard __del__ sees live receiver.
            discard_alive.clear()
            assert check_in('x', 0, '') is True
            assert check_not_in('x', 0, '') is False
            assert check_len(0, '') == 42
            check_set('k', 0, box_cls(discard_cls()))
            assert discard_alive == [True], (direct, discard_alive)

            # Conversion exceptions must ALSO observe receiver alive before raising.
            exc_alive.clear()
            with pytest.raises(RuntimeError, match='bool failed'):
                check_in('x', 0, 'bool')
            with pytest.raises(RuntimeError, match='bool failed'):
                check_not_in('x', 0, 'bool')
            with pytest.raises(TypeError, match='index failed'):
                check_len(0, 'index')
            with pytest.raises(ValueError, match='>= 0'):
                check_len(0, 'neg')
            with pytest.raises(OverflowError):
                check_len(0, 'overflow')
            assert exc_alive == [True, True, True, True, True], (direct, exc_alive)

            # Mid-callee FRAMELESS_RESUME (mode=1) must keep inputs alive across HIR_BOOL/LEN/DISCARD!
            discard_alive.clear()
            assert check_in(1, 1, '') is True
            assert check_not_in(1, 1, '') is False
            assert check_len(1, '') == 42
            check_set(1, 1, box_cls(discard_cls()))
            assert discard_alive == [True], (direct, 'resume', discard_alive)

            # Mid-callee FRAMELESS_RESUME + conversion exception!
            exc_alive.clear()
            with pytest.raises(RuntimeError, match='bool failed'):
                check_in(1, 1, 'bool')
            with pytest.raises(TypeError, match='index failed'):
                check_len(1, 'index')
            assert exc_alive == [True, True], (direct, 'resume exc', exc_alive)

            # Mid-callee exception directly from dunder on temporary receiver.
            with pytest.raises(KeyError, match='contains err'):
                check_in('x', 2, '')
            with pytest.raises(RuntimeError, match='len err'):
                check_len(2, '')
            with pytest.raises(KeyError, match='setitem err'):
                check_set('k', 2, box_cls(discard_cls()))


def test_getattr_hook_mutation_deletion_and_resumed_fallback() -> None:
    """
    CPython's `slot_tp_getattr_hook` resolves `__getattr__` BEFORE calling `__getattribute__`. Mutating or deleting
    `cls.__getattr__` inside `__getattribute__` before raising `AttributeError` must still invoke the pre-call
    descriptor on that lookup (and the new/deleted state on the next lookup), across direct frameless, framed,
    resumed `hir_finish_pushed`, inherited, and `@staticmethod` `__getattr__` descriptors.
    """

    mod = types.ModuleType('_test_getattr_hook_mod')
    exec(  # noqa: S102
        compile(
            """
import weakref


def old_hook(self, name):
    return f'old:{name}'


def new_hook(self, name):
    return f'new:{name}'


class Proxy:
    __getattr__ = old_hook
    mode = 0

    def __getattribute__(self, name):
        m = object.__getattribute__(self, 'mode')
        if m == 0:
            return f'hit:{name}'
        if m == 1:
            Proxy.__getattr__ = new_hook
        elif m == 2:
            _ = len(name) + int(m)
            Proxy.__getattr__ = new_hook
        elif m == 3:
            raise ValueError('not attr error')
        raise AttributeError(name)


class ProxyDel:
    __getattr__ = old_hook
    drop = False

    def __getattribute__(self, name):
        if object.__getattribute__(self, 'drop'):
            del ProxyDel.__getattr__
        raise AttributeError(name)


class StaticBase:
    @staticmethod
    def __getattr__(name):
        return f'static-old:{name}'


class StaticSub(StaticBase):
    swap = False

    def __getattribute__(self, name):
        if object.__getattribute__(self, 'swap'):
            StaticBase.__getattr__ = staticmethod(lambda n: f'static-new:{n}')
        raise AttributeError(name)


class TempProxy:
    def __init__(self):
        object.__setattr__(self, 'wref', weakref.ref(self))

    def __getattribute__(self, name):
        if name == 'wref':
            return object.__getattribute__(self, name)
        raise AttributeError(name)

    def __getattr__(self, name):
        return object.__getattribute__(self, 'wref')() is not None


def read_proxy(p):
    return p.missing


def read_proxy_resume(p):
    return p.missing


def read_del(p):
    return p.missing


def read_static(p):
    return p.missing


def read_temp():
    return TempProxy().missing
""",
            '<_test_getattr_hook_mod>',
            'exec',
        ),
        mod.__dict__,
    )
    ns = mod.__dict__
    proxy_cls = ns['Proxy']
    proxy_del_cls = ns['ProxyDel']
    static_base_cls = ns['StaticBase']
    static_sub_cls = ns['StaticSub']
    old_hook = ns['old_hook']
    read_proxy = ns['read_proxy']
    read_proxy_resume = ns['read_proxy_resume']
    read_del = ns['read_del']
    read_static = ns['read_static']
    read_temp = ns['read_temp']

    for direct in (True, False):
        proxy_cls.__getattr__ = old_hook
        proxy_del_cls.__getattr__ = old_hook
        static_base_cls.__getattr__ = staticmethod(lambda n: f'static-old:{n}')

        p = proxy_cls()
        pd = proxy_del_cls()
        ps = static_sub_cls()

        reports: dict[str, ta.Any] = {}
        with hir_session(
            threshold=2,
            fresh=True,
            direct_entries=direct,
            on_compile=lambda co, r: reports.__setitem__(co.co_qualname, r),
        ):
            for _ in range(4):
                for _ in range(60):
                    assert p.missing == 'hit:missing'
                wait_jit_idle()
            for _ in range(5):
                for _ in range(60):
                    assert read_proxy(p) == 'hit:missing'
                    assert read_del(pd) == 'old:missing'
                    assert read_static(ps) == 'static-old:missing'
                    assert read_temp() is True
                wait_jit_idle()

            if direct:
                r_rp = reports.get(read_proxy.__qualname__)
                assert r_rp is not None and r_rp.frameless is True and 'getattr_hook' in r_rp.graph_text, r_rp

            # 1. Replace __getattr__ mid-lookup: first sees pre-call old_hook, second sees new_hook.
            p.mode = 1
            assert read_proxy(p) == 'old:missing'
            assert read_proxy(p) == 'new:missing'

            # 2. Non-AttributeError must propagate without invoking __getattr__.
            p.mode = 3
            with pytest.raises(ValueError, match='not attr error'):
                read_proxy(p)

            # 3. Delete __getattr__ mid-lookup: first sees old, second raises AttributeError.
            pd.drop = True
            assert read_del(pd) == 'old:missing'
            with pytest.raises(AttributeError):
                read_del(pd)

            # 4. Inherited @staticmethod __getattr__ mutated mid-lookup.
            ps.swap = True
            assert read_static(ps) == 'static-old:missing'
            assert read_static(ps) == 'static-new:missing'

            # 5. Temporary receiver stays alive during __getattr__.
            assert read_temp() is True

        # 6. Fresh session specifically exercising mid-callee FRAMELESS_RESUME inside __getattribute__ (mode=2).
        proxy_cls.__getattr__ = old_hook
        p2 = proxy_cls()
        reports_r: dict[str, ta.Any] = {}
        with hir_session(
            threshold=2,
            fresh=True,
            direct_entries=direct,
            on_compile=lambda co, r: reports_r.__setitem__(co.co_qualname, r),
        ):
            for _ in range(4):
                for _ in range(60):
                    assert p2.missing == 'hit:missing'
                wait_jit_idle()
            for _ in range(5):
                for _ in range(60):
                    assert read_proxy_resume(p2) == 'hit:missing'
                wait_jit_idle()
            if direct:
                r_rr = reports_r.get(read_proxy_resume.__qualname__)
                r_ga = reports_r.get(proxy_cls.__getattribute__.__qualname__)
                assert r_rr is not None and r_rr.frameless is True, r_rr
                assert r_ga is not None and r_ga.frameless is True, r_ga
            p2.mode = 2
            assert read_proxy_resume(p2) == 'old:missing'
            assert read_proxy_resume(p2) == 'new:missing'


def test_call_getter_fast_post_processing_preserves_frames_and_lifetimes() -> None:
    """
    Fast-path CallGetter post-processing (`__bool__` for `in`/`not in`, `__index__` for `len`, and `__del__` for
    discarded `__setitem__` returns) must sync framed/spliced callers and materialize frameless callers before
    executing user Python so `sys._getframe(1)`, `f_lineno`, `f_locals`, exception tracebacks, and temporary
    receiver lifetimes match CPython exactly.
    """

    mod = types.ModuleType('_test_call_getter_post_frame_mod')
    exec(
        compile(
            """
import sys
import weakref

seen = []

class Res:
    def __init__(self, owner, capture, boom=False, val=7):
        self.ref = weakref.ref(owner)
        self.capture = capture
        self.boom = boom
        self.val = val

    def __bool__(self):
        alive = self.ref() is not None
        if self.boom:
            raise ValueError(f'boom_bool:{sys._getframe(1).f_code.co_name}:{alive}')
        if self.capture:
            f = sys._getframe(1)
            seen.append(('bool', f.f_code.co_name, f.f_lineno, f.f_locals.get('tag'), alive))
        return True

    def __index__(self):
        alive = self.ref() is not None
        if self.boom:
            raise ValueError(f'boom_index:{sys._getframe(1).f_code.co_name}:{alive}')
        if self.capture:
            f = sys._getframe(1)
            seen.append(('index', f.f_code.co_name, f.f_lineno, f.f_locals.get('tag'), alive))
        return self.val

class Drop:
    def __init__(self, owner, capture):
        self.ref = weakref.ref(owner)
        self.capture = capture

    def __del__(self):
        if self.capture:
            f = sys._getframe(1)
            seen.append(('del', f.f_code.co_name, f.f_lineno, f.f_locals.get('tag'), self.ref() is not None))

class Cont:
    def __init__(self, capture=False, boom=False, len_val=7, custom=False):
        self.capture = capture
        self.boom = boom
        self.len_val = len_val
        self.custom = custom
        self.drop = Drop(self, capture) if custom else None

    def __contains__(self, k):
        for _ in range(1):
            pass
        if self.custom:
            return Res(self, self.capture, self.boom, self.len_val)
        return True

    def __len__(self):
        for _ in range(1):
            pass
        if self.custom:
            return Res(self, self.capture, self.boom, self.len_val)
        return 7

    def __setitem__(self, k, v):
        for _ in range(1):
            pass
        r = self.drop
        self.drop = None
        return r

def make_cont(capture, boom, len_val, custom):
    return Cont(capture, boom, len_val, custom)

def framed_caller(c, n, *extra):
    tag = n + 100
    a = 'k' in c
    tag = n + 200
    b = 'k' not in c
    tag = n + 300
    ln = len(c)
    tag = n + 400
    c['x'] = 1
    return (a, b, ln, tag)

def fl_caller(c, n):
    tag = n + 100
    a = 'k' in c
    tag = n + 200
    b = 'k' not in c
    tag = n + 300
    ln = len(c)
    tag = n + 400
    c['x'] = 1
    return (a, b, ln, tag)

def run_fl(c, n, *extra):
    return fl_caller(c, n)

def mid_proto(c, n):
    tag = n + 500
    a = 'k' in c
    b = 'k' not in c
    ln = len(c)
    c['x'] = 1
    return (a, b, ln, tag)

def outer_spliced(c, n, *extra):
    return mid_proto(c, n)

def fl_temp_lifetime(capture, boom, len_val, custom):
    tag = 777
    a = 'k' in make_cont(capture, boom, len_val, custom)
    b = 'k' not in make_cont(capture, boom, len_val, custom)
    ln = len(make_cont(capture, boom, len_val, custom))
    make_cont(capture, boom, len_val, custom)['x'] = 1
    return (a, b, ln, tag)

def run_fl_temp(capture, boom, len_val, custom, *extra):
    return fl_temp_lifetime(capture, boom, len_val, custom)
""",
            '<_test_call_getter_post_frame_mod>',
            'exec',
        ),
        mod.__dict__,
    )
    ns = mod.__dict__
    cont_cls = ns['Cont']
    drop_cls = ns['Drop']
    seen: list[ta.Any] = ns['seen']
    framed_caller = ns['framed_caller']
    fl_caller = ns['fl_caller']
    run_fl = ns['run_fl']
    outer_spliced = ns['outer_spliced']
    fl_temp_lifetime = ns['fl_temp_lifetime']
    run_fl_temp = ns['run_fl_temp']

    c = cont_cls(capture=True, custom=True)
    seen.clear()
    assert framed_caller(c, 5) == (True, False, 7, 405)
    c.drop = drop_cls(c, True)
    assert run_fl(c, 5) == (True, False, 7, 405)
    c.drop = drop_cls(c, True)
    assert outer_spliced(c, 5) == (True, False, 7, 505)
    assert run_fl_temp(True, False, 7, True) == (True, False, 7, 777)
    ceval_seen = list(seen)

    c.capture = False
    c.custom = False
    c.drop = None
    reports: dict[str, ta.Any] = {}
    with hir_session(
        threshold=2,
        fresh=True,
        direct_entries=True,
        on_compile=lambda co, r: reports.__setitem__(co.co_qualname, r),
    ):
        for _ in range(300):
            cont_cls.__contains__(c, 'k')
            cont_cls.__len__(c)
            cont_cls.__setitem__(c, 'x', 1)
        wait_jit_idle()
        for _ in range(300):
            assert framed_caller(c, 5) == (True, False, 7, 405)
            assert run_fl(c, 5) == (True, False, 7, 405)
            assert outer_spliced(c, 5) == (True, False, 7, 505)
            assert run_fl_temp(False, False, 7, False) == (True, False, 7, 777)
        wait_jit_idle()
        for _ in range(300):
            assert framed_caller(c, 5) == (True, False, 7, 405)
            assert run_fl(c, 5) == (True, False, 7, 405)
            assert outer_spliced(c, 5) == (True, False, 7, 505)
            assert run_fl_temp(False, False, 7, False) == (True, False, 7, 777)
        wait_jit_idle()

        for fn in (fl_caller, fl_temp_lifetime):
            rep = reports.get(fn.__qualname__)
            assert rep is not None and rep.frameless is True and 'CallGetter' in rep.graph_text, rep

        c.capture = True
        c.custom = True
        seen.clear()
        c.drop = drop_cls(c, True)
        assert framed_caller(c, 5) == (True, False, 7, 405)
        c.drop = drop_cls(c, True)
        assert run_fl(c, 5) == (True, False, 7, 405)
        c.drop = drop_cls(c, True)
        assert outer_spliced(c, 5) == (True, False, 7, 505)
        assert run_fl_temp(True, False, 7, True) == (True, False, 7, 777)
        assert seen == ceval_seen

        # Negative __len__ raises ValueError cleanly across framed, frameless, and spliced callers.
        c.capture = False
        c.len_val = -1
        for fn in (framed_caller, run_fl, outer_spliced):
            with pytest.raises(ValueError, match='__len__'):
                fn(c, 5)
        with pytest.raises(ValueError, match='__len__'):
            run_fl_temp(False, False, -1, True)

        # Exception inside __bool__ must see the immediate caller frame and live temporary receiver.
        c.len_val = 7
        c.boom = True
        for fn, exp in (
            (framed_caller, 'boom_bool:framed_caller:True'),
            (run_fl, 'boom_bool:fl_caller:True'),
            (outer_spliced, 'boom_bool:mid_proto:True'),
        ):
            with pytest.raises(ValueError, match=exp):
                fn(c, 5)
        with pytest.raises(ValueError, match='boom_bool:fl_temp_lifetime:True'):
            run_fl_temp(False, True, 7, True)
