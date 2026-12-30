# ruff: noqa: SLF001
"""
Tests for dataclass pregen cache hits, zero eager generation, opaque bindings, PyCodeObject cloning, and fallbacks.
"""
import sys
import types
import typing as ta
import warnings

import pytest

from ... import dataclasses as dc
from ..codegen.dumping import DumperOutput
from ..codegen.dumping import _capture_dataclass
from ..codegen.emitting import render_dataclasses_module
from ..configs import PACKAGE_CONFIG_CACHE
from ..configs import PackageConfig
from ..generation.keys import implementation_key
from ..generation.processor import Codegen
from ..generation.processor import CodegenMissingWarning
from ..generation.processor import GeneratorProcessor
from ..generation.processor import Verbosity
from ..generation.registry import all_generator_types
from ..names import PACKED_STORAGE_ATTR
from ..names import PACKED_VIEW_ATTR
from ..names import SOA_STORAGE_ATTR
from ..names import SOA_VIEW_ATTR
from ..processing.driving import ensure_concerns_loaded
from ..processing.driving import processing_options_context


##


_COUNTER = 0


def _fresh_pkg(prefix: str = '_paal_dc_pregen_test') -> str:
    global _COUNTER
    _COUNTER += 1
    return f'{prefix}_{_COUNTER}'


class _PregenHarness:
    """In-memory harness that compiles a batch of dataclasses into a synthetic `_dataclasses` module."""

    def __init__(self, pkg_name: str, *, mode: dc.CodegenMode = 'checked') -> None:
        self.pkg_name = pkg_name
        self.mod_name = f'{pkg_name}.models'
        self.pregen_mod_name = f'{pkg_name}._dataclasses'
        self.mode = mode
        self._registered_mods: list[str] = []

    def __enter__(self) -> ta.Self:
        ensure_concerns_loaded()
        PACKAGE_CONFIG_CACHE.put(self.pkg_name, PackageConfig(codegen=True, codegen_mode=self.mode))
        return self

    def __exit__(self, *exc: object) -> None:
        for m in self._registered_mods:
            sys.modules.pop(m, None)

    def build_pregen_from(self, define_fn: ta.Callable[[str], ta.Any]) -> str:
        dumped = []

        def cb(ctx, prepared, comp):
            dumped.append(_capture_dataclass(ctx, prepared, comp))

        with processing_options_context(Codegen(force=True, callback=cb)):
            define_fn(self.mod_name)

        out = DumperOutput(
            pkg_name=self.pkg_name,
            init_file_path=f'/{self.pkg_name}/__init__.py',
            processed_modules=(self.mod_name,),
            import_errors={},
            dumped=tuple(dumped),
            implementation_key=implementation_key(),
        )
        code, _, _ = render_dataclasses_module(out)
        assert code is not None

        pkg_mod = types.ModuleType(self.pkg_name)
        pkg_mod.__path__ = []
        mod = types.ModuleType(self.pregen_mod_name)
        exec(compile(code, f'<{self.pregen_mod_name}>', 'exec'), mod.__dict__)  # noqa: S102
        setattr(pkg_mod, '_dataclasses', mod)
        sys.modules[self.pkg_name] = pkg_mod
        sys.modules[self.pregen_mod_name] = mod
        self._registered_mods.extend([self.pregen_mod_name, self.pkg_name])
        return code


class _OpaqueTrap:
    """Object whose `__repr__`, `__eq__`, and `__hash__` explode if touched during pregen key lookup."""

    def __init__(self, tag: str) -> None:
        self.tag = tag

    def __repr__(self) -> str:
        raise AssertionError('Opaque default __repr__ must not be called during pregen caching')

    def __eq__(self, other: object) -> bool:
        raise AssertionError('Opaque default __eq__ must not be called during pregen caching')

    def __hash__(self) -> int:
        raise AssertionError('Opaque default __hash__ must not be called during pregen caching')


##


def test_pregen_hit_never_calls_generate_including_inline_soa_repr_and_replace(
        monkeypatch: pytest.MonkeyPatch,
) -> None:
    @dc.dataclass(frozen=True, slots=True)
    @dc.class_options(no_gc=True, unboxed=True)
    class _Sym:
        kind: int = dc.field(default=0) | dc.field_options(unboxed='i32')
        val: int = dc.field(default=0) | dc.field_options(unboxed='i32')

    def _define_models(mod_name: str) -> tuple[type, type, type]:
        # Create classes with `__module__ = mod_name` so `PACKAGE_CONFIG_CACHE` routes them to our synthetic pkg.
        ns: dict[str, ta.Any] = {'dc': dc, '_Sym': _Sym, '__name__': mod_name}
        src = """
@dc.dataclass(frozen=True, slots=True, order=True)
@dc.class_options(gen_replace=True, repr_id=True, default_repr_fn=lambda v: f'<{v}>')
class Plain:
    a: int
    b: str = 'hi'

@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True, soa=True)
class Row:
    x: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    sym: _Sym = dc.field(default=_Sym(1, 2)) | dc.field_options(inline=True)
    opt: _Sym | None = dc.field(default=None) | dc.field_options(inline=True)

@dc.dataclass(frozen=True, slots=True)
@dc.class_options(cache_hash=True, terse_repr=True)
class Cached:
    p: int
    _: dc.KW_ONLY
    q: str = 'z'
    extra: list[int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    note: str | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
"""
        exec(compile(src, f'<{mod_name}>', 'exec'), ns)  # noqa: S102
        return (ns['Plain'], ns['Row'], ns['Cached'])

    with _PregenHarness(_fresh_pkg()) as h:
        h.build_pregen_from(_define_models)

        # Sabotage EVERY `Generator.generate()` AND `GeneratorProcessor._run_jit` to prove ZERO calls on pregen hit!
        def _boom(*args: ta.Any, **kwargs: ta.Any) -> ta.Any:
            raise AssertionError('Generator.generate() / _run_jit must NOT be called on pregen hit!')

        for g_ty in all_generator_types():
            monkeypatch.setattr(g_ty, 'generate', _boom)
        monkeypatch.setattr(GeneratorProcessor, '_run_jit', _boom)

        plain_cls, row_cls, cached_cls = _define_models(h.mod_name)

        # Verify full runtime behavior on pregen-installed classes.
        p = plain_cls(1, 'ok')
        assert p == plain_cls(1, 'ok') and p < plain_cls(2, 'ok')
        assert dc.replace(p, a=9) == plain_cls(9, 'ok')
        assert repr(p) == f'{plain_cls.__qualname__}@{id(p):x}(a=<1>, b=<ok>)'

        rows = dc.Soa(row_cls, [row_cls(10, _Sym(3, 4), _Sym(5, 6)), row_cls(20, _Sym(7, 8), None)])
        assert len(rows) == 2
        assert rows[0].x == 10 and rows[0].sym == _Sym(3, 4) and rows[0].opt == _Sym(5, 6)
        assert rows[1].opt is None
        rows[1].opt = _Sym(9, 10)
        assert rows[1].opt == _Sym(9, 10)
        assert dc.replace(rows[0], x=99) == row_cls(99, _Sym(3, 4), _Sym(5, 6))

        c = cached_cls(5, q='abc')
        assert hash(c) == hash((5, 'abc', None, None))
        assert repr(c) == f"{cached_cls.__qualname__}(5, q='abc')"
        c2 = cached_cls(5, q='abc', extra=[1, 2, 3], note='ok')
        assert repr(c2) == f"{cached_cls.__qualname__}(5, q='abc', extra=list<len=3>, note='ok')"


def test_opaque_bindings_reuse_installer_and_clone_pycodeobjects(
        monkeypatch: pytest.MonkeyPatch,
) -> None:
    trap_a = _OpaqueTrap('a')
    trap_b = _OpaqueTrap('b')

    @dc.dataclass(frozen=True, slots=True)
    class _InnerA:
        v: int

    @dc.dataclass(frozen=True, slots=True)
    class _InnerB:
        v: int

    def _define_pair(mod_name: str, trap1: _OpaqueTrap, trap2: _OpaqueTrap) -> tuple[type, type]:
        ns: dict[str, ta.Any] = {
            'dc': dc,
            'trap1': trap1,
            'trap2': trap2,
            '_InnerA': _InnerA,
            '_InnerB': _InnerB,
            '__name__': mod_name,
        }
        # Both classes have IDENTICAL structural keys -> deduplicated into ONE installer in `_dataclasses.py`,
        # yet carry completely different opaque defaults, factories, repr_fns, inline targets, and SoA containers!
        src = """
@dc.dataclass(slots=True)
@dc.class_options(soa=True, packed=True)
class ModelA:
    x: object = dc.field(default=trap1) | dc.field_options(repr_fn=lambda v: f'A:{v.tag}')
    items: list = dc.field(default_factory=lambda: ['a'])
    inner: _InnerA = dc.field(default=_InnerA(1)) | dc.field_options(inline=True)

@dc.dataclass(slots=True)
@dc.class_options(soa=True, packed=True)
class ModelB:
    x: object = dc.field(default=trap2) | dc.field_options(repr_fn=lambda v: f'B:{v.tag}')
    items: list = dc.field(default_factory=lambda: ['b'])
    inner: _InnerB = dc.field(default=_InnerB(2)) | dc.field_options(inline=True)
"""
        exec(compile(src, f'<{mod_name}>', 'exec'), ns)  # noqa: S102
        return (ns['ModelA'], ns['ModelB'])

    with _PregenHarness(_fresh_pkg()) as h:
        h.build_pregen_from(lambda m: _define_pair(m, trap_a, trap_b))
        pregen_mod = sys.modules[h.pregen_mod_name]
        # Both classes must deduplicate into ONE single installer entry!
        assert len(pregen_mod.REGISTRY_BY_SPEC_KEY) == 1
        assert len(pregen_mod.REGISTRY_BY_CLS_NAME) == 2

        # Now instantiate under strict pregen-only mode with brand-new opaque traps!
        def _boom(*args: ta.Any, **kwargs: ta.Any) -> ta.Any:
            raise AssertionError('Expected pregen hit')

        monkeypatch.setattr(GeneratorProcessor, '_run_jit', _boom)

        trap_c = _OpaqueTrap('c')
        trap_d = _OpaqueTrap('d')
        model_a, model_b = _define_pair(h.mod_name, trap_c, trap_d)

        a = model_a()
        b = model_b()
        assert a.x is trap_c and a.items == ['a'] and a.inner == _InnerA(1)
        assert b.x is trap_d and b.items == ['b'] and b.inner == _InnerB(2)
        assert repr(a) == f"ModelA(x=A:c, items=['a'], inner={_InnerA.__qualname__}(v=1))"
        assert repr(b) == f"ModelB(x=B:d, items=['b'], inner={_InnerB.__qualname__}(v=2))"

        # Verify per-class PyCodeObject cloning on methods, recursive_repr-wrapped __repr__, properties, AND SoA!
        assert model_a.__dict__['__init__'].__code__ is not model_b.__dict__['__init__'].__code__
        assert model_a.__dict__['__eq__'].__code__ is not model_b.__dict__['__eq__'].__code__
        repr_a: ta.Any = model_a.__repr__
        repr_b: ta.Any = model_b.__repr__
        assert repr_a.__wrapped__.__code__ is not repr_b.__wrapped__.__code__
        assert model_a.__dict__['inner'].fget.__code__ is not model_b.__dict__['inner'].fget.__code__
        assert model_a.__dict__['inner'].fset.__code__ is not model_b.__dict__['inner'].fset.__code__

        view_a = getattr(model_a, SOA_VIEW_ATTR)
        view_b = getattr(model_b, SOA_VIEW_ATTR)
        stor_a = getattr(model_a, SOA_STORAGE_ATTR)
        stor_b = getattr(model_b, SOA_STORAGE_ATTR)
        assert view_a.__dict__['x'].fget.__code__ is not view_b.__dict__['x'].fget.__code__
        assert stor_a.__getitem__.__code__ is not stor_b.__getitem__.__code__
        assert stor_a.append.__code__ is not stor_b.append.__code__

        pview_a = getattr(model_a, PACKED_VIEW_ATTR)
        pview_b = getattr(model_b, PACKED_VIEW_ATTR)
        pstor_a = getattr(model_a, PACKED_STORAGE_ATTR)
        pstor_b = getattr(model_b, PACKED_STORAGE_ATTR)
        assert pview_a.__dict__['x'].fget.__code__ is not pview_b.__dict__['x'].fget.__code__
        assert pstor_a.__getitem__.__code__ is not pstor_b.__getitem__.__code__
        assert pstor_a.append.__code__ is not pstor_b.append.__code__

        # Verify pre-call factory cloning preserved valid `func_version == co_version` (never FUNC_VERSION_CLEARED=1).
        import ctypes  # noqa: PLC0415

        from .... import _rt  # noqa: PLC0415

        ver_off = _rt.get_object_layout()['function_version_offset']
        for fn in (
            model_a.__dict__['__init__'],
            model_b.__dict__['__init__'],
            model_a.__dict__['__eq__'],
            model_b.__dict__['__eq__'],
            repr_a.__wrapped__,
            repr_b.__wrapped__,
            model_a.__dict__['inner'].fget,
            stor_a.append,
            pstor_a.append,
        ):
            fver = ctypes.c_uint32.from_address(id(fn) + ver_off).value
            cver = _rt.code_version(fn.__code__)
            assert fver >= 2 and fver == cver, (fn, fver, cver)

        # Verify SoA and Packed views work with their distinct inline target types.
        sa = dc.Soa(model_a, [a])
        sb = dc.Soa(model_b, [b])
        assert sa[0].inner == _InnerA(1) and type(sa[0].inner) is _InnerA
        assert sb[0].inner == _InnerB(2) and type(sb[0].inner) is _InnerB
        pa = dc.Packed(model_a, [a])
        pb = dc.Packed(model_b, [b])
        assert pa[0].inner == _InnerA(1) and type(pa[0].inner) is _InnerA
        assert pb[0].inner == _InnerB(2) and type(pb[0].inner) is _InnerB


def test_pregen_invalidation_modes_warnings_and_checks() -> None:
    def _define_v1(mod_name: str) -> type:
        ns: dict[str, ta.Any] = {'dc': dc, '__name__': mod_name}
        exec(
            """
@dc.dataclass(frozen=True, slots=True)
class Point:
    x: int
    y: int
""",
            ns,
        )  # noqa: S102
        return ns['Point']

    def _define_v2(mod_name: str) -> type:
        ns: dict[str, ta.Any] = {'dc': dc, '__name__': mod_name}
        exec(
            """
@dc.dataclass(frozen=True, slots=True)
class Point:
    x: int
    y: int
    z: int = 0
""",
            ns,
        )  # noqa: S102
        return ns['Point']

    # 1. Checked mode: structural change misses cache, warns when Verbosity(warn=True), and falls back to JIT.
    with _PregenHarness(_fresh_pkg(), mode='checked') as h:
        h.build_pregen_from(_define_v1)

        with warnings.catch_warnings(record=True) as wlog:
            warnings.simplefilter('always')
            with processing_options_context(Verbosity(warn=True)):
                point_v2 = _define_v2(h.mod_name)

        assert any(issubclass(w.category, CodegenMissingWarning) for w in wlog)
        assert point_v2(1, 2, 3) == point_v2(1, 2, 3)

        # IMPLEMENTATION_KEY mismatch forces JIT fallback cleanly.
        pregen_mod = sys.modules[h.pregen_mod_name]
        setattr(pregen_mod, 'IMPLEMENTATION_KEY', 'stale-impl-key')
        point_v1 = _define_v1(h.mod_name)
        assert point_v1(4, 5) == point_v1(4, 5)

    # 2. Trusted mode: matches by `(cls_module, cls_qualname)` without calling `processing_key`.
    with _PregenHarness(_fresh_pkg(), mode='trusted') as h:
        h.build_pregen_from(_define_v1)
        point_trusted = _define_v1(h.mod_name)
        assert point_trusted(7, 8) == point_trusted(7, 8)

    # 3. `check()` validations still raise even on pregen-configured packages.
    with _PregenHarness(_fresh_pkg(), mode='checked') as h:
        h.build_pregen_from(_define_v1)
        ns: dict[str, ta.Any] = {'dc': dc, '__name__': h.mod_name}
        with pytest.raises(TypeError, match='non-default argument'):
            exec(
                """
@dc.dataclass()
class BadDefaults:
    a: int = 1
    b: int
""",
                ns,
            )  # noqa: S102
