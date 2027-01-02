"""
Architectural hygiene, dependency-injection, and cache-isolation tests for `x.llpy2`:
  1. Zero mutable module-level globals (`dict`/`list`/`set`) across all non-test `x/llpy2` modules.
  2. Strict core-vs-CPython layering: zero `paal.cpy` or `x.llpy2.cpy` imports anywhere in core `x/llpy2`.
  3. Package & naming hygiene: every package directory has `__init__.py`, zero underscores in non-test module
     names, and zero em dashes in non-test source files.
  4. Explicit constructor-injected `AstSourceCache` reuse, isolation, and clearing across `Llpy2Compiler`,
     `SemaBuilder`, `Llpy2Simulator`, and `MiddleAstLowerer`.
  5. Direct Guice-style constructor-DI collaborator wiring across `sema/build`, `sema/check`, `backends/{cir,mir,sim}`,
     and `cpy/glue`.
"""
import ast
from pathlib import Path

from ..backends.cir import CirEmitter
from ..backends.mir import MirEmitter
from ..backends.mir import MirTypeHelper
from ..backends.sim import Llpy2Simulator
from ..cpy.glue import PyExtensionCompiler
from ..cpy.glue import PyExtensionGlueBuilder
from ..cpy.middle import MiddleAstLowerer
from ..cpy.middle import MiddleExtensionCompiler
from ..cpy.middle import MiddleTypeResolver
from ..cpy.middle import default_capi_catalog
from ..cpy.middle import get_middle_meta
from ..cpy.middle import middle
from ..decls import fn
from ..driver import Llpy2Compiler
from ..sema import AstSourceCache
from ..sema import OwnershipChecker
from ..sema import SemaBuilder
from ..types import i64


##


_LLPY2_ROOT = Path(__file__).resolve().parent.parent


def _non_test_py_files() -> list[Path]:
    return sorted(
        p for p in _LLPY2_ROOT.rglob('*.py')
        if 'tests' not in p.parts
    )


def test_zero_mutable_module_globals_in_llpy2() -> None:
    violations: list[str] = []

    for path in _non_test_py_files():
        tree = ast.parse(path.read_text(), filename=str(path))
        rel = path.relative_to(_LLPY2_ROOT)

        for node in tree.body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                val = node.value
                if isinstance(val, (ast.Dict, ast.List, ast.Set)):
                    violations.append(f'{rel}:{node.lineno}: {ast.unparse(node)[:80]}')
                elif (
                    isinstance(val, ast.Call) and
                    isinstance(val.func, ast.Name) and
                    val.func.id in {'dict', 'list', 'set'}
                ):
                    violations.append(f'{rel}:{node.lineno}: {ast.unparse(node)[:80]}')

    assert not violations, 'mutable module-level globals found:\n' + '\n'.join(violations)


def test_core_llpy2_has_zero_cpy_imports() -> None:
    violations: list[str] = []

    for path in _non_test_py_files():
        rel = path.relative_to(_LLPY2_ROOT)
        if 'cpy' in rel.parts:
            continue

        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if 'cpy' in alias.name.split('.'):
                        violations.append(f'{rel}:{node.lineno}: import {alias.name}')
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ''
                if 'cpy' in mod.split('.'):
                    violations.append(f'{rel}:{node.lineno}: from {mod} import ...')
                for alias in node.names:
                    if alias.name == 'cpy':
                        violations.append(f'{rel}:{node.lineno}: from {mod} import cpy')

    assert not violations, 'CPython imports leaked into core x/llpy2:\n' + '\n'.join(violations)


def test_package_layout_and_module_naming_hygiene() -> None:
    bad_names: list[str] = []
    em_dashes: list[str] = []
    missing_init: list[str] = []

    py_dirs: set[Path] = set()
    for path in _LLPY2_ROOT.rglob('*.py'):
        py_dirs.add(path.parent)

    for d in sorted(py_dirs):
        if not (d / '__init__.py').is_file():
            missing_init.append(str(d.relative_to(_LLPY2_ROOT)))

    for path in _non_test_py_files():
        rel = path.relative_to(_LLPY2_ROOT)
        if path.stem not in ('__init__', '__main__') and '_' in path.stem:
            bad_names.append(str(rel))
        if '\u2014' in path.read_text():
            em_dashes.append(str(rel))

    assert not missing_init, f'directories missing __init__.py: {missing_init}'
    assert not bad_names, f'non-test modules with underscores in name: {bad_names}'
    assert not em_dashes, f'non-test modules containing em dashes: {em_dashes}'


##
# `AstSourceCache` injection, reuse, isolation, and lifecycle tests.


@fn(export=True)
def _di_add_scaled(a: i64, b: i64) -> i64:
    return a * 3 + b


@middle
def _di_middle_add(x: int, y: int) -> int:
    return x + y


def test_ast_source_cache_injection_reuse_and_isolation() -> None:
    cache_a = AstSourceCache()
    cache_b = AstSourceCache()

    assert len(cache_a) == 0
    assert len(cache_b) == 0

    # 1. `Llpy2Compiler` populates its injected `AstSourceCache` without affecting any other cache instance.
    compiler_a = Llpy2Compiler(ast_cache=cache_a)
    assert compiler_a.ast_cache is cache_a
    smod, _ = compiler_a.build_sema(module_name='cache_test', functions=(_di_add_scaled,))
    assert len(smod.functions) == 1
    assert len(cache_a) == 1
    assert len(cache_b) == 0

    # 2. Subsequent lookups return the exact same parsed `ast.FunctionDef` node.
    node_1, file_1 = cache_a.get(_di_add_scaled)
    sim = Llpy2Simulator(functions=(_di_add_scaled,), ast_cache=cache_a)
    assert sim.call(_di_add_scaled, 4, 5) == 17
    node_2, file_2 = cache_a.get(_di_add_scaled)
    assert node_1 is node_2
    assert file_1 == file_2
    assert len(cache_a) == 1
    assert len(cache_b) == 0

    # 3. `MiddleAstLowerer` uses the injected `AstSourceCache` cleanly as well.
    lowerer = MiddleAstLowerer(
        type_resolver=MiddleTypeResolver(),
        capi=default_capi_catalog(),
        ast_cache=cache_a,
    )
    meta = get_middle_meta(_di_middle_add)
    assert meta is not None
    lowered = lowerer.lower_function(meta, cls_type_globals={})
    assert lowered.pyfunc_fn is not None
    assert len(cache_a) == 2
    assert len(cache_b) == 0

    # 4. Clearing `cache_a` empties it cleanly and forces a fresh parse on next access.
    cache_a.clear()
    assert len(cache_a) == 0
    node_3, _ = cache_a.get(_di_add_scaled)
    assert node_3 is not node_1
    assert len(cache_a) == 1


##
# Constructor-DI collaborator wiring smoke tests across decomposed subpackages.


def test_constructor_di_collaborators_wire_cleanly() -> None:
    cache = AstSourceCache()

    # 1. `sema.build.SemaBuilder` -> `sema.check.OwnershipChecker`.
    builder = SemaBuilder(ast_cache=cache)
    smod = builder.build_module(module_name='di_wire', functions=(_di_add_scaled,))
    checker = OwnershipChecker()
    checker.check_module(smod)

    # 2. `backends.cir.CirEmitter` directly consumes `SemaTypeSystem` + `SModule`.
    ir_mod = CirEmitter(builder.types).emit_module(smod)
    assert any(f.name == '_di_add_scaled' for f in ir_mod.functions)

    # 3. `backends.mir.MirEmitter` with explicitly injected `MirTypeHelper`.
    mir_types = MirTypeHelper(types=builder.types)
    mir_emitter = MirEmitter(builder.types, mir_types=mir_types)
    mir_fn = mir_emitter.emit_function(smod, '_di_add_scaled')
    assert mir_fn.name == '_di_add_scaled'

    # 4. `cpy.glue.PyExtensionCompiler` and `cpy.middle.MiddleExtensionCompiler` accept injected collaborators.
    compiler = Llpy2Compiler(ast_cache=cache)
    glue = PyExtensionGlueBuilder()
    ext_compiler = PyExtensionCompiler(compiler=compiler, glue_builder=glue)
    mid_compiler = MiddleExtensionCompiler(ext_compiler=ext_compiler, ast_cache=cache)
    assert mid_compiler is not None
