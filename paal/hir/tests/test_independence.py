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

One module is not followed: paal.runtime, the session's runtime. It runs every engine there is, the built-in tier
among them - today it is the first tier, whose recorded profile hir compiles from, and where a request hir does not
take goes. That is the session's dependence on the built-in tier, and hir's only through the session: an engine
handed work by a runtime, not an importer of the other engine. It is the one module there is between the two - with
it followed, this test names it; with any other way round, this test fails. And what it takes of that tier is held
to its two compilers (the last test): which dicts a code object runs with was a third thing, kept with code of
that tier's, and is paal.codedicts now.
"""
import ast
import os.path

from ... import hir


##


# The session's runtime (above): reached from hir - an engine is driven by it and asks it for profiles - and not
# followed from there. Nothing else is left out: not paal's root package, its api, its test helpers.
SESSION = frozenset({'paal.runtime'})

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
    # session's tools (paal.tools), which run every engine - the session's runtime not followed: how each was
    # first reached.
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
        if module in SESSION:
            continue
        work.extend((m, module) for m in _imports(path) if m not in reached)

    def chain(module: str) -> str:
        links = [module]
        while (via := reached[links[-1]]) is not None:
            links.append(via)
        return ' <- '.join(links)

    assert [chain(m) for m in sorted(reached) if _is_baseline(m)] == []
    # (and the walk went somewhere: the packages hir shares are among what it found, and the runtime it stops at)
    assert {'paal.sites.calls', 'paal.cpy.builder', 'paal.opinfo.intrinsics', 'paal.mir.nodes'} <= set(reached)
    assert SESSION <= set(reached)


def test_the_runtime_is_the_only_module_between_the_two() -> None:
    # what the exclusion above leaves out, said outright: of the modules hir reaches, the session's runtime is the
    # one that imports the built-in tier - so that a second one cannot appear behind it unnoticed
    reached: set[str] = set()
    work = [_module(path) for path in _hir_sources(tests=False)]
    while work:
        module = work.pop()
        path = _path(module)
        if module in reached or path is None or _is_baseline(module):
            continue
        reached.add(module)
        work.extend(_imports(path))
    importers = sorted(
        m for m in reached
        if any(_is_baseline(i) for i in _imports(check_path(m)))
    )
    assert importers == sorted(SESSION)


def check_path(module: str) -> str:
    path = _path(module)
    assert path is not None, module
    return path


def test_the_runtime_takes_two_compilers_of_the_built_in_tier_and_nothing_else() -> None:
    # (the first tier, which records the profile hir compiles from, and the optimizing tier a request hir does not
    # take goes to: what is left to replace before paal.baseline can go - docs/83 section 4)
    taken = sorted(m for m in _imports(check_path('paal.runtime')) if _is_baseline(m))
    assert taken == [
        'paal.baseline.opto', 'paal.baseline.opto.OptoCompiler',
        'paal.baseline.tier', 'paal.baseline.tier.BaselineCompiler',
    ]
