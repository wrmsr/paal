"""
AST-based discovery and courteous pregen emitter for `define_matcher(...)` declarations in `paal.hir`.

Discovers owning modules containing `define_matcher(...)`, compiles each `RuleSet` to its standalone sibling
`_matchers_<module>.py`, writes courteously (preserving mtime when unchanged), and removes orphaned generated
`_matchers_*.py` files.
"""
import ast
import importlib
import os
import os.path
import sys
import typing as ta

from ...utils import dataclasses as dc
from ...utils.dataclasses.codegen.discovery import package_name_and_root
from ...utils.pygen import WriteStatus
from ...utils.pygen import is_generated_py_file
from ...utils.pygen import remove_generated_file
from ...utils.pygen import write_generated_file
from .codegen import generate_source
from .keys import ruleset_key
from .runtime import MATCHER_DEF_ATTR
from .runtime import MatcherDefinition
from .tree import compile_ruleset


##


_SKIP_DIRS: frozenset[str] = frozenset({
    '__pycache__',
    'tests',
    '.git',
    '.venv',
    '.mypy_cache',
    '.pytest_cache',
    '.ruff_cache',
})


@dc.dataclass(frozen=True, kw_only=True)
class DiscoveredMatcherModule:
    module_name: str
    file_path: str
    root_dir: str


@dc.dataclass(frozen=True, kw_only=True)
class MatcherEmitResult:
    matcher_name: str
    owner_module: str
    pregen_module: str
    out_path: str
    status: WriteStatus
    num_rules: int
    num_roots: int


##


def _has_define_matcher_call(file_path: str) -> bool:
    with open(file_path, encoding='utf-8') as f:
        source = f.read()

    if 'define_matcher' not in source:
        return False

    tree = ast.parse(source, filename=file_path)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if isinstance(fn, ast.Name) and fn.id == 'define_matcher':
            return True
        if isinstance(fn, ast.Attribute) and fn.attr == 'define_matcher':
            return True
    return False


def discover_matcher_modules(root_dirs: ta.Iterable[str]) -> list[DiscoveredMatcherModule]:
    """Scan `root_dirs` via AST for Python modules calling `define_matcher(...)`."""

    if isinstance(root_dirs, str):
        raise TypeError('root_dirs must be an iterable of directory paths, not a str')

    found: dict[str, DiscoveredMatcherModule] = {}
    for root in root_dirs:
        root_abs = os.path.abspath(root)
        for dirpath, dirnames, filenames in os.walk(root_abs):
            dirnames[:] = sorted(
                d
                for d in dirnames
                if d not in _SKIP_DIRS and not d.startswith('.')
            )
            if not os.path.isfile(os.path.join(dirpath, '__init__.py')):
                continue
            pkg_name, import_root = package_name_and_root(dirpath)
            for fn in sorted(filenames):
                if not fn.endswith('.py') or fn.startswith('_matchers_') or fn == 'conftest.py':
                    continue
                fp = os.path.join(dirpath, fn)
                if not _has_define_matcher_call(fp):
                    continue
                mod_name = pkg_name if fn == '__init__.py' else f'{pkg_name}.{fn[:-3]}'
                found[mod_name] = DiscoveredMatcherModule(
                    module_name=mod_name,
                    file_path=os.path.abspath(fp),
                    root_dir=import_root,
                )

    return [found[k] for k in sorted(found)]


def _pregen_module_file_path(pregen_module: str, import_root: str) -> str:
    parts = pregen_module.split('.')
    return os.path.abspath(os.path.join(import_root, *parts[:-1], f'{parts[-1]}.py'))


def _find_generated_matcher_files(root_dirs: ta.Iterable[str]) -> list[str]:
    out: list[str] = []
    for root in root_dirs:
        root_abs = os.path.abspath(root)
        for dirpath, dirnames, filenames in os.walk(root_abs):
            dirnames[:] = sorted(
                d
                for d in dirnames
                if d not in _SKIP_DIRS and not d.startswith('.')
            )
            for fn in sorted(filenames):
                if fn.startswith('_matchers_') and fn.endswith('.py'):
                    fp = os.path.abspath(os.path.join(dirpath, fn))
                    if is_generated_py_file(fp):
                        out.append(fp)
    return sorted(set(out))


def generate_matchers(
        root_dirs: ta.Sequence[str],
        *,
        dry_run: bool = False,
        print_code: bool = False,
) -> list[MatcherEmitResult]:
    """Discover all `define_matcher(...)` definitions under `root_dirs` and courteously emit `_matchers_*.py` files."""

    discovered = discover_matcher_modules(root_dirs)
    existing_gen_files = _find_generated_matcher_files(root_dirs)

    target_paths_seen: dict[str, str] = {}
    results: list[MatcherEmitResult] = []

    for dm in discovered:
        if dm.root_dir not in sys.path:
            sys.path.insert(0, dm.root_dir)

        mod = importlib.import_module(dm.module_name)
        defs: list[MatcherDefinition] = []
        for attr_val in mod.__dict__.values():
            mdef = getattr(attr_val, MATCHER_DEF_ATTR, None)
            if isinstance(mdef, MatcherDefinition) and mdef.owner_module == dm.module_name:
                defs.append(mdef)

        for mdef in sorted(defs, key=lambda d: d.pregen_module):
            out_path = _pregen_module_file_path(mdef.pregen_module, dm.root_dir)
            if out_path in target_paths_seen:
                raise RuntimeError(
                    f'Duplicate pregen matcher target {out_path!r} claimed by both '
                    f'{target_paths_seen[out_path]!r} and {mdef.owner_module!r}',
                )
            target_paths_seen[out_path] = mdef.owner_module

            rs = mdef.rules_fn()
            rkey = ruleset_key(rs)
            tree = compile_ruleset(rs)
            src = generate_source(tree, fingerprint=rkey)
            code = src.render_pregen_module(target_module=mdef.pregen_module)

            if print_code:
                print(code)

            status = write_generated_file(out_path, code, dry_run=dry_run)
            results.append(MatcherEmitResult(
                matcher_name=rs.name,
                owner_module=mdef.owner_module,
                pregen_module=mdef.pregen_module,
                out_path=out_path,
                status=status,
                num_rules=len(rs.rules),
                num_roots=len(src.root_specs),
            ))

    # Courteously remove orphaned `# @paal-generated` `_matchers_*.py` files no longer owned by any `define_matcher`.
    for stale_path in existing_gen_files:
        if stale_path not in target_paths_seen:
            status = remove_generated_file(stale_path, dry_run=dry_run)
            results.append(MatcherEmitResult(
                matcher_name='<orphan>',
                owner_module='',
                pregen_module='',
                out_path=stale_path,
                status=status,
                num_rules=0,
                num_roots=0,
            ))

    return results
