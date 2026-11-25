"""
paal.hir and paal.rote are independent engines: neither imports the other, directly or transitively.

What both use lives in shared packages (paal.bytecode, paal.opinfo, paal.cpy, paal.mir, paal.runtime, paal.engines).
Neither engine's source tree reaches the other's package, and a session running either engine loads no module of the
other.
"""
import ast
import os.path
import subprocess
import sys

from ... import hir
from ... import rote


##


_PAAL = os.path.dirname(os.path.dirname(os.path.abspath(hir.__file__)))  # .../paal


def _path(module: str) -> str | None:
    """The source file of a module of paal's, by its dotted name: None where there is none (a name in a module)."""

    base = os.path.join(os.path.dirname(_PAAL), *module.split('.'))
    for candidate in (base + '.py', os.path.join(base, '__init__.py')):
        if os.path.exists(candidate):
            return candidate
    return None


def _module(path: str) -> str:
    rel = os.path.relpath(path, os.path.dirname(_PAAL))[:-len('.py')].replace(os.sep, '.')
    return rel.removesuffix('.__init__')


def _imports(path: str) -> set[str]:
    """What a source file imports of paal: each module named, and each name imported from one (it may be a module)."""

    module = _module(path)
    package = module if path.endswith('__init__.py') else module.rpartition('.')[0]
    with open(path) as f:
        tree = ast.parse(f.read())
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split('.')
                base = base[:len(base) - (node.level - 1)]
                source = '.'.join([*base, *([node.module] if node.module else [])])
            else:
                source = node.module or ''
            out.add(source)
            out.update(f'{source}.{alias.name}' for alias in node.names)
    return {m for m in out if m == 'paal' or m.startswith('paal.')}


def _in_pkg(module: str, pkg: str) -> bool:
    return module == pkg or module.startswith(pkg + '.')


def _pkg_sources(root_file: str, *, tests: bool) -> list[str]:
    root = os.path.dirname(os.path.abspath(root_file))
    return [
        os.path.join(where, name)
        for where, _dirs, files in os.walk(root)
        if '__pycache__' not in where and (tests or os.path.basename(where) != 'tests')
        for name in files
        if name.endswith('.py')
    ]


def _transitive_reach(root_file: str) -> dict[str, str | None]:
    reached: dict[str, str | None] = {}
    work: list[tuple[str, str | None]] = [(_module(path), None) for path in _pkg_sources(root_file, tests=False)]
    while work:
        module, via = work.pop()
        if module in reached:
            continue
        path = _path(module)
        if path is None:
            continue
        reached[module] = via
        work.extend((m, module) for m in _imports(path) if m not in reached)
    return reached


def _chain(reached: dict[str, str | None], module: str) -> str:
    links = [module]
    while (via := reached[links[-1]]) is not None:
        links.append(via)
    return ' <- '.join(links)


def test_no_module_of_hir_imports_rote_or_baseline() -> None:
    this_file = os.path.abspath(__file__)
    found = {
        os.path.relpath(path, _PAAL): sorted(
            m for m in _imports(path) if _in_pkg(m, 'paal.rote') or _in_pkg(m, 'paal.baseline'))
        for path in _pkg_sources(hir.__file__, tests=True)
        if os.path.abspath(path) != this_file
    }
    assert {rel: names for rel, names in found.items() if names} == {}


def test_no_module_of_rote_imports_hir_or_baseline() -> None:
    found = {
        os.path.relpath(path, _PAAL): sorted(
            m for m in _imports(path) if _in_pkg(m, 'paal.hir') or _in_pkg(m, 'paal.baseline'))
        for path in _pkg_sources(rote.__file__, tests=True)
    }
    assert {rel: names for rel, names in found.items() if names} == {}


def test_nothing_hir_imports_reaches_rote() -> None:
    reached = _transitive_reach(hir.__file__)
    assert [_chain(reached, m) for m in sorted(reached) if _in_pkg(m, 'paal.rote')] == []
    assert {
        'paal.sites.calls', 'paal.cpy.builder', 'paal.opinfo.intrinsics', 'paal.mir.nodes', 'paal.runtime',
        'paal.engines', 'paal.codedicts',
    } <= set(reached)


def test_nothing_rote_imports_reaches_hir() -> None:
    reached = _transitive_reach(rote.__file__)
    assert [_chain(reached, m) for m in sorted(reached) if _in_pkg(m, 'paal.hir')] == []
    assert {
        'paal.cpy.builder', 'paal.opinfo.intrinsics', 'paal.mir.nodes', 'paal.runtime', 'paal.engines',
    } <= set(reached)


_HIR_SESSION = """
import sys
import paal
from paal.testing import wait_jit_idle

def total(xs, k):
    t = 0
    for x in xs:
        t += x * k
    return t

def use(xs):
    return total(xs, 2) + len(xs)

paal.install(threshold=2)
for _ in range(40):
    for _ in range(10):
        assert use([1, 2, 3]) == 15
    wait_jit_idle(timeout=30.0)
    if (paal.get_compiled_metadata(use) or {}).get('kind') == 'hir':
        break
print(sorted(m for m in sys.modules if m == 'paal.rote' or m.startswith('paal.rote.')))
print((paal.get_compiled_metadata(use) or {}).get('kind'), (paal.get_compiled_metadata(total) or {}).get('kind'))
"""

_ROTE_SESSION = """
import sys
import paal
from paal.testing import wait_jit_idle

def total(xs, k):
    t = 0
    for x in xs:
        t += x * k
    return t

paal.install(threshold=2, engine='rote')
for _ in range(40):
    for _ in range(10):
        assert total([1, 2, 3], 2) == 12
    wait_jit_idle(timeout=30.0)
    if (paal.get_compiled_metadata(total) or {}).get('kind') == 'rote':
        break
print(sorted(m for m in sys.modules if m == 'paal.hir' or m.startswith('paal.hir.')))
print((paal.get_compiled_metadata(total) or {}).get('kind'))
"""


def test_a_hir_session_loads_no_module_of_rote() -> None:
    out = subprocess.run(  # noqa: S603
        [sys.executable, '-c', _HIR_SESSION], capture_output=True, text=True, timeout=300, check=False,
        cwd=os.path.dirname(_PAAL))
    assert out.returncode == 0, out.stderr[-2000:]
    loaded, kinds = out.stdout.strip().splitlines()[-2:]
    assert loaded == '[]', loaded
    assert kinds == 'hir hir', kinds


def test_a_rote_session_loads_no_module_of_hir() -> None:
    out = subprocess.run(  # noqa: S603
        [sys.executable, '-c', _ROTE_SESSION], capture_output=True, text=True, timeout=300, check=False,
        cwd=os.path.dirname(_PAAL))
    assert out.returncode == 0, out.stderr[-2000:]
    loaded, kind = out.stdout.strip().splitlines()[-2:]
    assert loaded == '[]', loaded
    assert kind == 'rote', kind
