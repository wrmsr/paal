"""AST-based package and module discovery for dataclass pregen codegen (no eager imports)."""
import ast
import dataclasses as dc
import os
import os.path
import typing as ta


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

_SKIP_FILES: frozenset[str] = frozenset({
    '_dataclasses.py',
    'conftest.py',
    '__main__.py',
})


@dc.dataclass(frozen=True, kw_only=True)
class DiscoveredPackage:
    pkg_name: str
    pkg_dir: str
    init_file: str
    root_dir: str

    codegen: bool = False
    codegen_mode: str = 'checked'
    codegen_inproc: bool = False


##


def _is_init_package_call(node: ast.Call) -> bool:
    fn = node.func
    if isinstance(fn, ast.Attribute) and fn.attr == 'init_package':
        pass
    elif isinstance(fn, ast.Name) and fn.id == 'init_package':
        pass
    else:
        return False

    if not node.args:
        return False

    first = node.args[0]
    return (
        isinstance(first, ast.Call) and
        isinstance(first.func, ast.Name) and
        first.func.id == 'globals' and
        not first.args and
        not first.keywords
    )


def _literal_kwarg(node: ast.Call, name: str, default: ta.Any) -> ta.Any:
    for kw in node.keywords:
        if kw.arg == name:
            try:
                return ast.literal_eval(kw.value)
            except Exception as e:
                raise ValueError(f'Non-literal {name!r} argument in init_package() call') from e
    return default


def parse_init_package_call(file_path: str) -> tuple[bool, str, bool] | None:
    """Inspect `file_path` via AST for an `init_package(globals(), ...)` call."""

    with open(file_path, encoding='utf-8') as f:
        source = f.read()

    if 'init_package' not in source:
        return None

    tree = ast.parse(source, filename=file_path)
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _is_init_package_call(node)
    ]
    if not calls:
        return None

    if os.path.basename(file_path) != '__init__.py':
        raise ValueError(f'File {file_path!r} calls init_package() but is not an __init__.py')
    if len(calls) > 1:
        raise ValueError(f'File {file_path!r} has multiple init_package() calls')

    call = calls[0]
    codegen = bool(_literal_kwarg(call, 'codegen', False))
    codegen_mode = str(_literal_kwarg(call, 'codegen_mode', 'checked'))
    codegen_inproc = bool(_literal_kwarg(call, 'codegen_inproc', False))
    return (codegen, codegen_mode, codegen_inproc)


def package_name_and_root(pkg_dir: str) -> tuple[str, str]:
    """Walk upward while parent directories are Python packages to compute `(dotted_pkg_name, import_root_dir)`."""

    cur = os.path.abspath(pkg_dir)
    parts: list[str] = []
    while os.path.isfile(os.path.join(cur, '__init__.py')):
        parts.append(os.path.basename(cur))
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    if not parts:
        raise ValueError(f'Directory is not a Python package: {pkg_dir!r}')
    parts.reverse()
    return ('.'.join(parts), cur)


def find_configured_packages(root_dirs: ta.Iterable[str]) -> list[DiscoveredPackage]:
    """Find all packages under `root_dirs` containing an `init_package(globals(), ...)` call."""

    if isinstance(root_dirs, str):
        raise TypeError('root_dirs must be an iterable of directory paths, not a str')

    found: dict[str, DiscoveredPackage] = {}
    for root in root_dirs:
        root_abs = os.path.abspath(root)
        for dirpath, dirnames, filenames in os.walk(root_abs):
            dirnames[:] = sorted(
                d
                for d in dirnames
                if d not in _SKIP_DIRS and not d.startswith('.')
            )
            for fn in sorted(filenames):
                if not fn.endswith('.py'):
                    continue
                fp = os.path.join(dirpath, fn)
                parsed = parse_init_package_call(fp)
                if parsed is None:
                    continue
                codegen, codegen_mode, codegen_inproc = parsed
                pkg_name, import_root = package_name_and_root(dirpath)
                found[pkg_name] = DiscoveredPackage(
                    pkg_name=pkg_name,
                    pkg_dir=os.path.abspath(dirpath),
                    init_file=os.path.abspath(fp),
                    root_dir=import_root,
                    codegen=codegen,
                    codegen_mode=codegen_mode,
                    codegen_inproc=codegen_inproc,
                )

    return [found[k] for k in sorted(found)]


def discover_package_modules(
        pkg_dir: str,
        pkg_name: str,
        *,
        exclude_subpkgs: ta.AbstractSet[str] = frozenset(),
) -> list[str]:
    """List all importable module names owned by `pkg_name`, excluding `tests`, generated files, and child configs."""

    modules: list[str] = []

    def walk_pkg(cur_dir: str, cur_pkg: str) -> None:
        modules.append(cur_pkg)

        entries = sorted(os.listdir(cur_dir))
        dirs: list[str] = []
        files: list[str] = []
        for name in entries:
            full = os.path.join(cur_dir, name)
            if os.path.isdir(full):
                dirs.append(name)
            elif os.path.isfile(full):
                files.append(name)

        for fn in files:
            if not fn.endswith('.py') or fn == '__init__.py' or fn in _SKIP_FILES:
                continue
            modules.append(f'{cur_pkg}.{fn[:-3]}')

        for dn in dirs:
            if dn in _SKIP_DIRS or dn.startswith('.'):
                continue
            sub_dir = os.path.join(cur_dir, dn)
            if not os.path.isfile(os.path.join(sub_dir, '__init__.py')):
                continue
            sub_pkg = f'{cur_pkg}.{dn}'
            if sub_pkg in exclude_subpkgs:
                continue
            walk_pkg(sub_dir, sub_pkg)

    walk_pkg(os.path.abspath(pkg_dir), pkg_name)
    return modules
