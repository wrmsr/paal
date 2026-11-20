"""
paal.hir imports nothing from paal.baseline - and nothing that does.

hir is to replace the baseline package, not stand on it. What both use lives in packages of its own (paal.bytecode,
paal.sites, paal.opinfo, paal.feedback, paal.cpy, paal.mir). hir was built with two shortcuts - the built-in tier's
planner called for its plans, and its lowering embedded for every instruction hir had not typed - and this file
held the list of names that came through them, which could only get shorter: ten, then five (docs/80), then one
(docs/82), then none (docs/83). What it holds now is that it stays none:

- no module of paal.hir - its tests and their helper included - imports paal.baseline;
- and no module the engine imports does, however far in: the packages the two engines share are shared, not a
  way round. (The engine and its test helper; its tests also use the session's tools, paal.tools, which time and
  soak every engine.)

Nothing is left out of the second (docs/84). Until then one module was: the session's runtime, which imported the
built-in tiers whichever engine a session ran - they were the first tier under this engine, and where its refusals
went. This engine has its own first tier now and hands nothing to another; the built-in engine is one engine
among others, named in the registry (paal.engines) and imported when a session asks for it. A session of this
engine loads no module of paal.baseline at all, which the last test here checks in a process of its own.
"""
import ast
import os.path
import subprocess
import sys

from ... import hir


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


def _is_baseline(module: str) -> bool:
    return module == 'paal.baseline' or module.startswith('paal.baseline.')


def _hir_sources(*, tests: bool) -> list[str]:
    root = os.path.dirname(os.path.abspath(hir.__file__))
    return [
        os.path.join(where, name)
        for where, dirs, files in os.walk(root)
        if '__pycache__' not in where and (tests or os.path.basename(where) != 'tests')
        for name in files
        if name.endswith('.py')
    ]


def test_no_module_of_hir_imports_baseline() -> None:
    found = {
        os.path.relpath(path, _PAAL): sorted(m for m in _imports(path) if _is_baseline(m))
        for path in _hir_sources(tests=True)
    }
    assert {rel: names for rel, names in found.items() if names} == {}


def test_nothing_hir_imports_reaches_baseline() -> None:
    # Every module reached from the engine's own - its test helper too, its tests not: they drive it with the
    # session's tools (paal.tools), which run every engine - and how each was first reached.
    reached: dict[str, str | None] = {}
    work: list[tuple[str, str | None]] = [(_module(path), None) for path in _hir_sources(tests=False)]
    while work:
        module, via = work.pop()
        if module in reached:
            continue
        path = _path(module)
        if path is None:
            continue  # (a name imported from a module, not a module)
        reached[module] = via
        work.extend((m, module) for m in _imports(path) if m not in reached)

    def chain(module: str) -> str:
        links = [module]
        while (via := reached[links[-1]]) is not None:
            links.append(via)
        return ' <- '.join(links)

    assert [chain(m) for m in sorted(reached) if _is_baseline(m)] == []
    # (and the walk went somewhere: the packages hir shares are among what it found, and the session's runtime)
    assert {
        'paal.sites.calls', 'paal.cpy.builder', 'paal.opinfo.intrinsics', 'paal.mir.nodes', 'paal.runtime',
        'paal.engines', 'paal.codedicts',
    } <= set(reached)


_SESSION = """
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

paal.install(threshold=2, engine='hir')
for _ in range(40):
    for _ in range(10):
        assert use([1, 2, 3]) == 15
    wait_jit_idle(timeout=30.0)
    if (paal.get_compiled_metadata(use) or {}).get('kind') == 'hir':
        break
print(sorted(m for m in sys.modules if m == 'paal.baseline' or m.startswith('paal.baseline.')))
print((paal.get_compiled_metadata(use) or {}).get('kind'), (paal.get_compiled_metadata(total) or {}).get('kind'))
"""


def test_a_session_of_this_engine_loads_no_module_of_baseline() -> None:
    # (a process of its own: this one has loaded the built-in engine for other tests long since)
    out = subprocess.run(  # noqa: S603
        [sys.executable, '-c', _SESSION], capture_output=True, text=True, timeout=300, check=False,
        cwd=os.path.dirname(_PAAL))
    assert out.returncode == 0, out.stderr[-2000:]
    loaded, kinds = out.stdout.strip().splitlines()[-2:]
    assert loaded == '[]', loaded
    assert kinds == 'hir hir', kinds  # (and the session did its work: both functions made from their profiles)
