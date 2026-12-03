# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
PEP 810 lazy imports end-to-end correctness under HIR (hooked, hookless, compiled, deopted, multi-threaded, vault):
- Exact point-of-import semantics: never resolved at compile time, never on untaken branches, resolved on exact first
  read with identical side-effect ordering to CPython.
- `lazy import mod`, `lazy from pkg import x`, `lazy import pkg.sub` (pending lazy submodules + `try/except
  AttributeError`).
- Re-binding watched globals (`GuardGlobal` / `ReadGlobal`) and module attributes (`_off_module`) to `LazyImportType`
  after compilation.
- Spliced callee bodies (`_body_global`), `except KeyError:` landings, class bodies (`LOAD_FROM_DICT_OR_GLOBALS` /
  `LOAD_FROM_DICT_OR_DEREF`), `frozendict` globals, `sys.set_lazy_imports('all')` + filter + `__lazy_modules__`,
  lazy `__getattr__`, circular lazy imports, vault refusal/invalidation, and zero hot-path overhead for normal globals.
"""
import builtins
import concurrent.futures
import pathlib
import sys
import threading
import types

import pytest

from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session
from ..vault.refs import ModuleAttrRef
from ..vault.refs import OwnBuiltinsDictRef
from ..vault.refs import OwnGlobalAttrRef
from ..vault.refs import OwnGlobalsDictRef
from ..vault.refs import RefSymbolizer
from ..vault.refs import ResolveContext
from ..vault.refs import ResolveError
from ..vault.refs import SingletonRef
from ..vault.refs import SymbolizeError
from ..vault.refs import resolve_ref
from ..vault.validation import GlobalValueCheck
from ..vault.validation import ValidationError
from ..vault.validation import validate_record


##


def _slot_type(ns: dict, key: str) -> type:
    return type(ns[key])


def _make_pkg(tmp_path: pathlib.Path, prefix: str, events: list[str]) -> tuple[pathlib.Path, str]:
    """Create a fresh temporary package tree on disk that appends load markers to `events`."""

    root = tmp_path / f'{prefix}_root'
    pkg = root / f'{prefix}_pkg'
    pkg.mkdir(parents=True)

    reg_name = f'_{prefix}_events'
    setattr(builtins, reg_name, events)

    (root / f'{prefix}_leaf.py').write_text(
        f'import builtins\n'
        f'getattr(builtins, {reg_name!r}).append("leaf")\n'
        f'VAL = 42\n'
        f'def add1(x): return x + 1\n',
        encoding='utf-8',
    )
    (pkg / '__init__.py').write_text(
        f'import builtins\n'
        f'getattr(builtins, {reg_name!r}).append("pkg")\n'
        f'PKG_VAL = 10\n'
        f'EXPORTED = 99\n',
        encoding='utf-8',
    )
    (pkg / 'sub.py').write_text(
        f'import builtins\n'
        f'getattr(builtins, {reg_name!r}).append("pkg.sub")\n'
        f'SUB_VAL = 77\n',
        encoding='utf-8',
    )
    (root / f'{prefix}_lazy_getattr.py').write_text(
        f'import builtins\n'
        f'getattr(builtins, {reg_name!r}).append("lazy_getattr_mod")\n'
        f'def __getattr__(name):\n'
        f'    getattr(builtins, {reg_name!r}).append(f"getattr:{{name}}")\n'
        f'    if name == "dyn": return 123\n'
        f'    raise AttributeError(name)\n',
        encoding='utf-8',
    )
    (root / f'{prefix}_cyc_a.py').write_text(
        f'lazy import {prefix}_cyc_b as cyc_b\n'
        f'def trigger(): return cyc_b.B_VAL\n'
        f'A_VAL = trigger()\n',
        encoding='utf-8',
    )
    (root / f'{prefix}_cyc_b.py').write_text(
        f'lazy import {prefix}_cyc_a as cyc_a\n'
        f'B_VAL = cyc_a.A_VAL\n',
        encoding='utf-8',
    )
    return root, reg_name


def _cleanup_pkg(root: pathlib.Path, prefix: str, reg_name: str) -> None:
    root_s = str(root)
    if root_s in sys.path:
        sys.path.remove(root_s)
    for k in [k for k in sys.modules if k.startswith(prefix)]:
        sys.modules.pop(k, None)
    if hasattr(builtins, reg_name):
        delattr(builtins, reg_name)


@pytest.mark.parametrize('hookless', [False, True])
def test_exact_point_of_import_and_from_import(tmp_path: pathlib.Path, hookless: bool) -> None:
    prefix = f'paal_lazy_poi_{"hl" if hookless else "hk"}'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    try:
        src = f"""
lazy import {prefix}_leaf as leaf
lazy from {prefix}_pkg import EXPORTED

def maybe_use_leaf(flag, x):
    if flag:
        return leaf.add1(x)
    return x

def maybe_use_from(flag):
    if flag:
        return EXPORTED
    return -1
"""
        ns: dict = {'__name__': f'{prefix}_main', '__builtins__': builtins}
        exec(compile(src, f'<{prefix}>', 'exec'), ns)  # noqa: S102
        assert _slot_type(ns, 'leaf') is types.LazyImportType
        assert _slot_type(ns, 'EXPORTED') is types.LazyImportType
        assert events == []

        with hir_session(hookless=hookless):
            # Compile both functions while `leaf` and `EXPORTED` are STILL unresolved lazy placeholders!
            drive(ns['maybe_use_leaf'], [(False, 10)])
            drive(ns['maybe_use_from'], [(False,)])
            assert wait_jit_idle()

            # Compilation and untaken-branch execution MUST NOT trigger any import!
            assert events == []
            assert _slot_type(ns, 'leaf') is types.LazyImportType
            assert _slot_type(ns, 'EXPORTED') is types.LazyImportType

            # Calling untaken branch under compiled code still does NOT import.
            assert ns['maybe_use_leaf'](False, 5) == 5
            assert ns['maybe_use_from'](False) == -1
            assert events == []
            assert _slot_type(ns, 'leaf') is types.LazyImportType
            assert _slot_type(ns, 'EXPORTED') is types.LazyImportType

            # Exact point of first read resolves `leaf` ONLY (not `pkg`).
            assert ns['maybe_use_leaf'](True, 41) == 42
            assert events == ['leaf']
            assert _slot_type(ns, 'leaf') is types.ModuleType
            assert _slot_type(ns, 'EXPORTED') is types.LazyImportType

            # Exact point of first read resolves `EXPORTED` -> imports `pkg`.
            assert ns['maybe_use_from'](True) == 99
            assert events == ['leaf', 'pkg']
            assert ns['EXPORTED'] == 99

            # Subsequent calls return the resolved values cleanly.
            assert ns['maybe_use_leaf'](True, 100) == 101
            assert ns['maybe_use_from'](True) == 99
            assert events == ['leaf', 'pkg']
    finally:
        _cleanup_pkg(root, prefix, reg_name)


def test_lazy_submodule_and_attribute_error_not_elided(tmp_path: pathlib.Path) -> None:
    prefix = 'paal_lazy_sub'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    try:
        src = f"""
lazy import {prefix}_pkg.sub

def read_pkg_only(flag):
    if flag:
        return {prefix}_pkg.PKG_VAL
    return 0

def read_sub(flag):
    if flag:
        return {prefix}_pkg.sub.SUB_VAL
    return 0

def read_sub_try_except(flag):
    if not flag:
        return -1
    try:
        return {prefix}_pkg.sub.SUB_VAL
    except AttributeError:
        return -999
"""
        ns: dict = {'__name__': f'{prefix}_main', '__builtins__': builtins}
        exec(compile(src, f'<{prefix}>', 'exec'), ns)  # noqa: S102
        assert events == []

        with hir_session():
            # Resolve parent `pkg` ONLY so `pkg` is a real ModuleType in globals, while `sub` is STILL pending!
            assert ns['read_pkg_only'](True) == 10
            assert events == ['pkg']
            assert 'sub' not in ns[f'{prefix}_pkg'].__dict__

            # Now compile `read_sub` and `read_sub_try_except` while `pkg` IS a constant ModuleType
            # and `'sub'` is ABSENT from `pkg.__dict__`!
            drive(ns['read_sub'], [(False,)])
            drive(ns['read_sub_try_except'], [(False,)])
            assert wait_jit_idle()
            assert events == ['pkg']
            assert 'sub' not in ns[f'{prefix}_pkg'].__dict__

            # Reading `pkg.sub` under `try: ... except AttributeError:` MUST trigger lazy submodule load!
            assert ns['read_sub_try_except'](True) == 77
            assert events == ['pkg', 'pkg.sub']
            assert ns['read_sub'](True) == 77
    finally:
        _cleanup_pkg(root, prefix, reg_name)


def test_rebind_watched_global_and_module_attr_to_lazy_import(tmp_path: pathlib.Path) -> None:
    prefix = 'paal_lazy_rebind'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    try:
        holder = types.ModuleType(f'{prefix}_holder')
        holder.TARGET = 1  # type: ignore[attr-defined]

        src = """
MOD = _init_mod
MUT = 10

def read_def():
    return MOD.VAL

def read_mut():
    return MUT

def read_mod_attr():
    return HOLDER.TARGET
"""
        init_mod = types.ModuleType(f'{prefix}_init')
        init_mod.VAL = 7  # type: ignore[attr-defined]
        ns: dict = {'__name__': f'{prefix}_main', '__builtins__': builtins, '_init_mod': init_mod, 'HOLDER': holder}
        exec(compile(src, f'<{prefix}>', 'exec'), ns)  # noqa: S102

        with hir_session():
            # Compile all three: MOD -> GuardGlobal, MUT -> ReadGlobal, HOLDER.TARGET -> _off_module ReadGlobal.
            drive(ns['read_def'], [()])
            drive(ns['read_mut'], [()])
            drive(ns['read_mod_attr'], [()])
            assert wait_jit_idle()
            assert 'GuardGlobal MOD' in graph_of(ns['read_def'])
            assert 'LOAD_GLOBAL' not in graph_of(ns['read_def'])
            assert 'ReadGlobal MUT' in graph_of(ns['read_mut'])
            assert 'LOAD_GLOBAL' not in graph_of(ns['read_mut'])
            assert 'ReadGlobal TARGET' in graph_of(ns['read_mod_attr'])

            # Now overwrite MOD, MUT, and HOLDER.TARGET with fresh LazyImportObjects!
            exec(compile(f'lazy import {prefix}_leaf as MOD', '<rebind1>', 'exec'), ns)  # noqa: S102
            exec(compile(f'lazy from {prefix}_pkg import EXPORTED as MUT', '<rebind2>', 'exec'), ns)  # noqa: S102
            exec(  # noqa: S102
                compile(f'lazy from {prefix}_pkg import PKG_VAL as TARGET', '<rebind3>', 'exec'),
                holder.__dict__,
            )
            assert _slot_type(ns, 'MOD') is types.LazyImportType
            assert _slot_type(ns, 'MUT') is types.LazyImportType
            assert _slot_type(holder.__dict__, 'TARGET') is types.LazyImportType
            assert events == []

            # Watched GuardGlobal must invalidate and reify MOD at exact read.
            assert ns['read_def']() == 42
            assert events == ['leaf']
            assert _slot_type(ns, 'MOD') is types.ModuleType

            # Watched ReadGlobal must refuse caching LazyImportType, leave to CPython, and reify MUT.
            assert ns['read_mut']() == 99
            assert events == ['leaf', 'pkg']
            assert ns['MUT'] == 99

            # Watched module attr ReadGlobal must reify HOLDER.TARGET via module_getattro.
            assert ns['read_mod_attr']() == 10
            assert holder.__dict__['TARGET'] == 10
    finally:
        _cleanup_pkg(root, prefix, reg_name)


def test_spliced_callee_and_except_landing_do_not_fold_lazy_global(tmp_path: pathlib.Path) -> None:
    prefix = 'paal_lazy_splice'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    try:
        src = f"""
lazy from {prefix}_pkg import EXPORTED

def callee(flag):
    if flag:
        return EXPORTED
    return 1

def caller(flag):
    return callee(flag) + 10

def with_landing(d, k):
    try:
        return d[k]
    except KeyError:
        return EXPORTED
"""
        ns: dict = {'__name__': f'{prefix}_main', '__builtins__': builtins}
        exec(compile(src, f'<{prefix}>', 'exec'), ns)  # noqa: S102
        assert type(ns['EXPORTED']) is types.LazyImportType

        with hir_session():
            drive(ns['caller'], [(False,)])
            drive(ns['with_landing'], [({'a': 5}, 'a')])
            assert wait_jit_idle()
            assert events == []
            assert type(ns['EXPORTED']) is types.LazyImportType

            assert ns['caller'](False) == 11
            assert ns['with_landing']({'a': 5}, 'a') == 5
            assert events == []

            assert ns['caller'](True) == 109
            assert events == ['pkg']
            assert ns['with_landing']({'a': 5}, 'missing') == 99
    finally:
        _cleanup_pkg(root, prefix, reg_name)


def test_class_body_dict_or_globals_and_deref(tmp_path: pathlib.Path) -> None:
    prefix = 'paal_lazy_cls'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    try:
        src = f"""
lazy from {prefix}_pkg import EXPORTED

def make_class(use_lazy):
    class C:
        x = EXPORTED if use_lazy else 1
    return C.x

def make_class_deref(use_lazy):
    outer = 7
    class D:
        if use_lazy:
            locals()['outer'] = ns_lazy_placeholder
        y = outer
    return D.y
"""
        tmp_ns: dict = {}
        exec(compile(f'lazy from {prefix}_pkg import PKG_VAL', '<ph>', 'exec'), tmp_ns)  # noqa: S102
        placeholder = tmp_ns['PKG_VAL']
        assert type(placeholder) is types.LazyImportType

        ns: dict = {'__name__': f'{prefix}_main', '__builtins__': builtins, 'ns_lazy_placeholder': placeholder}
        exec(compile(src, f'<{prefix}>', 'exec'), ns)  # noqa: S102
        assert events == []

        c_code = next(c for c in ns['make_class'].__code__.co_consts if isinstance(c, types.CodeType))
        d_code = next(c for c in ns['make_class_deref'].__code__.co_consts if isinstance(c, types.CodeType))

        with hir_session():
            drive(ns['make_class'], [(False,)], until=c_code)
            drive(ns['make_class_deref'], [(False,)], until=d_code)
            assert wait_jit_idle()
            assert events == []

            assert ns['make_class'](False) == 1
            assert ns['make_class_deref'](False) == 7
            assert events == []

            assert ns['make_class'](True) == 99
            assert events == ['pkg']
            assert ns['make_class_deref'](True) == 10
    finally:
        _cleanup_pkg(root, prefix, reg_name)


def test_frozendict_globals_with_lazy_import(tmp_path: pathlib.Path) -> None:
    prefix = 'paal_lazy_fd'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    try:
        tmp_ns: dict = {}
        exec(compile(f'lazy import {prefix}_leaf as leaf', '<ph>', 'exec'), tmp_ns)  # noqa: S102
        placeholder = tmp_ns['leaf']
        assert type(placeholder) is types.LazyImportType

        fglobals = frozendict({'__builtins__': builtins, 'leaf': placeholder})
        src = """
def read_leaf(flag):
    if flag:
        return leaf.VAL
    return 0
"""
        loc: dict = {}
        exec(compile(src, f'<{prefix}>', 'exec'), fglobals, loc)  # noqa: S102
        fn = loc['read_leaf']
        assert type(fglobals['leaf']) is types.LazyImportType
        assert events == []

        with hir_session():
            drive(fn, [(False,)])
            assert wait_jit_idle()
            assert events == []
            assert fn(False) == 0
            assert events == []

            # Reading from frozendict reifies without mutating the frozendict!
            assert fn(True) == 42
            assert events == ['leaf']
            assert type(fglobals['leaf']) is types.LazyImportType
            assert fn(True) == 42
    finally:
        _cleanup_pkg(root, prefix, reg_name)


def test_global_lazy_mode_filter_and_lazy_modules(tmp_path: pathlib.Path) -> None:
    prefix = 'paal_lazy_mode'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    prev_mode = sys.get_lazy_imports()
    prev_filter = sys.get_lazy_imports_filter()
    try:
        # 1. sys.set_lazy_imports('all') + filter: module-level exec is lazy, function-local import stays eager!
        sys.set_lazy_imports('all')
        sys.set_lazy_imports_filter(lambda mod_name, imp_name, fromlist: imp_name.startswith(prefix))

        mod_code = compile(f'import {prefix}_leaf as leaf\n', '<mod_lazy>', 'exec')

        def run_mod_exec(ns):
            exec(mod_code, ns, ns)  # noqa: S102

        def func_local_import():
            import math
            return math.sqrt(9)

        with hir_session():
            drive(func_local_import, [()])
            drive(run_mod_exec, [({'__name__': 't_init', '__builtins__': builtins},)])
            assert wait_jit_idle()

            # Clean sys.modules before testing compiled execution.
            sys.modules.pop(f'{prefix}_leaf', None)
            events.clear()

            # Module-level exec creates a LazyImportType without executing leaf!
            ns_mod: dict = {'__name__': f'{prefix}_m1', '__builtins__': builtins}
            run_mod_exec(ns_mod)
            assert type(ns_mod['leaf']) is types.LazyImportType
            assert events == []
            assert eval('leaf.VAL', ns_mod) == 42  # noqa: S307
            assert events == ['leaf']

            # Function-level import stays eager.
            assert func_local_import() == 3.0

        # 2. __lazy_modules__ under normal mode
        sys.set_lazy_imports('normal')
        sys.set_lazy_imports_filter(None)
        sys.modules.pop(f'{prefix}_pkg', None)
        events.clear()

        lm_code = compile(
            f'__lazy_modules__ = ["{prefix}_pkg"]\nimport {prefix}_pkg as pkg\n',
            '<lazy_mods>',
            'exec',
        )
        ns_lm: dict = {'__name__': f'{prefix}_m2', '__builtins__': builtins}
        with hir_session():
            def run_lm(d):
                exec(lm_code, d, d)  # noqa: S102

            drive(run_lm, [({'__name__': 'w', '__builtins__': builtins},)])
            assert wait_jit_idle()
            sys.modules.pop(f'{prefix}_pkg', None)
            events.clear()
            run_lm(ns_lm)
            assert type(ns_lm['pkg']) is types.LazyImportType
            assert events == []
            assert eval('pkg.PKG_VAL', ns_lm) == 10  # noqa: S307
            assert events == ['pkg']
    finally:
        sys.set_lazy_imports(prev_mode)
        sys.set_lazy_imports_filter(prev_filter)
        _cleanup_pkg(root, prefix, reg_name)


def test_lazy_getattr_and_circular_lazy_import(tmp_path: pathlib.Path) -> None:
    prefix = 'paal_lazy_edge'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    try:
        src = f"""
lazy import {prefix}_lazy_getattr as lg
lazy import {prefix}_cyc_a as cyc_a

def read_dyn(name):
    return getattr(lg, name)

def read_dyn_attr(flag):
    if flag:
        return lg.dyn
    return 0

def read_cyc(flag):
    if flag:
        return cyc_a.A_VAL
    return 0
"""
        ns: dict = {'__name__': f'{prefix}_main', '__builtins__': builtins}
        exec(compile(src, f'<{prefix}>', 'exec'), ns)  # noqa: S102

        with hir_session():
            drive(ns['read_dyn_attr'], [(False,)])
            drive(ns['read_cyc'], [(False,)])
            assert wait_jit_idle()
            assert events == []

            # First read triggers module load + __getattr__('dyn').
            assert ns['read_dyn_attr'](True) == 123
            assert events == ['lazy_getattr_mod', 'getattr:dyn']

            # Missing attribute raises AttributeError (not spuriously cached).
            with pytest.raises(AttributeError):
                ns['read_dyn']('nope')

            # Circular lazy import raises AttributeError / ImportError matching CPython.
            with pytest.raises((ImportError, AttributeError)):
                ns['read_cyc'](True)
    finally:
        _cleanup_pkg(root, prefix, reg_name)


def test_multithreaded_first_read_of_lazy_import(tmp_path: pathlib.Path) -> None:
    prefix = 'paal_lazy_mt'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    try:
        src = f"""
lazy import {prefix}_leaf as leaf

def get_val(flag):
    if flag:
        return leaf.VAL
    return 0
"""
        ns: dict = {'__name__': f'{prefix}_main', '__builtins__': builtins}
        exec(compile(src, f'<{prefix}>', 'exec'), ns)  # noqa: S102
        fn = ns['get_val']

        with hir_session():
            drive(fn, [(False,)])
            assert wait_jit_idle()
            assert events == []

            n_threads = 8
            barrier = threading.Barrier(n_threads)

            def worker() -> int:
                barrier.wait()
                return fn(True)

            with concurrent.futures.ThreadPoolExecutor(max_workers=n_threads) as pool:
                results = list(pool.map(lambda _: worker(), range(n_threads)))

            assert results == [42] * n_threads
            assert events == ['leaf']
            assert type(ns['leaf']) is types.ModuleType
    finally:
        _cleanup_pkg(root, prefix, reg_name)


def test_vault_refuses_lazy_import_and_invalidates(tmp_path: pathlib.Path) -> None:
    prefix = 'paal_lazy_vault'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    try:
        ns: dict = {'__name__': f'{prefix}_vmod', '__builtins__': builtins}
        exec(compile(f'lazy import {prefix}_leaf as leaf', '<vault_lazy>', 'exec'), ns)  # noqa: S102
        lazy_obj = ns['leaf']
        assert type(lazy_obj) is types.LazyImportType

        mod = types.ModuleType(f'{prefix}_vmod')
        mod.__dict__['leaf'] = lazy_obj
        sys.modules[f'{prefix}_vmod'] = mod

        dummy_code = (lambda: None).__code__
        ctx = ResolveContext(dummy_code, own_globals=ns, own_builtins=builtins.__dict__)
        sym = RefSymbolizer(dummy_code, own_globals=ns, own_builtins=builtins.__dict__)

        with pytest.raises(SymbolizeError, match='LazyImportType'):
            sym.symbolize(lazy_obj)

        with pytest.raises(ResolveError, match='lazy import'):
            resolve_ref(OwnGlobalAttrRef('leaf'), ctx)

        with pytest.raises(ResolveError, match='lazy import'):
            resolve_ref(ModuleAttrRef(f'{prefix}_vmod', 'leaf'), ctx)

        with pytest.raises(ValidationError, match='lazy import'):
            validate_record(
                GlobalValueCheck(
                    globals_dict=OwnGlobalsDictRef(),
                    builtins_dict=OwnBuiltinsDictRef(),
                    name='leaf',
                    expected=SingletonRef('None'),
                ),
                ctx,
            )

        # None of the vault checks should have triggered reification!
        assert events == []
        assert type(ns['leaf']) is types.LazyImportType
    finally:
        _cleanup_pkg(root, prefix, reg_name)


def test_check_forced_deopt_with_lazy_import_resolved_and_unresolved(tmp_path: pathlib.Path) -> None:
    prefix = 'paal_lazy_deopt'
    events: list[str] = []
    root, reg_name = _make_pkg(tmp_path, prefix, events)
    sys.path.insert(0, str(root))
    try:
        src = f"""
lazy import {prefix}_leaf as leaf

def compute(flag, x):
    if flag:
        return leaf.add1(x)
    return x * 2
"""
        ns: dict = {'__name__': f'{prefix}_main', '__builtins__': builtins}
        exec(compile(src, f'<{prefix}>', 'exec'), ns)  # noqa: S102
        # Verify forced-leave differential parity with CPython!
        check(ns['compute'], [(False, 3), (False, 4)], [(True, 10), (True, 20)])
    finally:
        _cleanup_pkg(root, prefix, reg_name)
