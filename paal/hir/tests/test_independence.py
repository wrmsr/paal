"""
What paal.hir still imports from paal.baseline: a list that only gets shorter.

hir is to replace the baseline package, not stand on it. What both use lives in packages of its own (paal.bytecode,
paal.sites, paal.opinfo, paal.feedback); what is listed here is what is left of the two shortcuts hir was built with -
the built-in tier's planner called for its plans, and its lowering embedded for every instruction hir has not typed.
A new import from the baseline package fails this test; removing one means removing its line here.
"""
import ast
import os.path

from ... import hir


##


# module (relative to paal/hir) -> the names it imports from paal.baseline, as 'module.name'
STILL_IMPORTED: dict[str, set[str]] = {
    # the plans: the built-in tier's code generator run up to where its plans are made
    'runtime/compiling.py': {
        'codegen.PlansTaken',
        'codegen.SitePlans',
        'codegen.codegen',
    },
    # the lowering of every instruction left as it is (`Generic`): the built-in tier's, on a frame put in order
    'lowering/mirlowering.py': {
        'codegen.SitePlans',
        'lowering._C_CALL_MAX_ARGS',
        'lowering._DEOPT_SENTINEL',
        'lowering._ERROR_LABEL',
        'lowering._ERROR_RAW_LABEL',
        'lowering._PERIODIC_EVERY',
        'lowering._Lowering',
    },
}


def _baseline_imports() -> dict[str, set[str]]:
    root = os.path.dirname(os.path.abspath(hir.__file__))
    found: dict[str, set[str]] = {}
    for where, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('tests', '__pycache__')]
        for name in files:
            if not name.endswith('.py'):
                continue
            path = os.path.join(where, name)
            rel = os.path.relpath(path, root)
            # this module's package, as the dotted path under `paal`: 'hir.runtime' for hir/runtime/compiling.py
            package = ['hir', *os.path.dirname(rel).split(os.sep)] if os.path.dirname(rel) else ['hir']
            with open(path) as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.startswith('paal.baseline'):
                            found.setdefault(rel, set()).add(alias.name.removeprefix('paal.baseline').lstrip('.'))
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        base = ['paal', *package][:len(package) + 1 - (node.level - 1)]
                        module = '.'.join([*base, *((node.module or '').split('.') if node.module else [])])
                    else:
                        module = node.module or ''
                    if module == 'paal.baseline' or module.startswith('paal.baseline.'):
                        inner = module.removeprefix('paal.baseline').lstrip('.')
                        for alias in node.names:
                            found.setdefault(rel, set()).add(f'{inner}.{alias.name}' if inner else alias.name)
                    elif module == 'paal':
                        for alias in node.names:
                            if alias.name == 'baseline':
                                found.setdefault(rel, set()).add('')
    return found


def test_what_hir_imports_from_baseline_is_only_what_is_listed() -> None:
    found = _baseline_imports()
    listed = {os.path.join(*rel.split('/')): names for rel, names in STILL_IMPORTED.items()}
    assert found == listed


def test_the_graph_its_passes_the_lifter_and_the_profiles_import_nothing_of_baseline() -> None:
    # (docs/73's dependency rule: a graph is built, transformed, printed and verified with no engine under it)
    inner = ('ir', 'passes', 'lifting', 'profiles')
    assert not [rel for rel in _baseline_imports() if rel.split(os.sep)[0] in inner]
