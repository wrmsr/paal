"""
Static, inline-only manifest scanner and `.manifests.json` generator.

Uses `paal.tools.magic` to locate `@paal-manifest` directives and `paal.utils.tokens.Source` (AST) to attach
`AttrManifest` declarations to the immediately following top-level statement without importing the annotated modules.
"""
import ast
import dataclasses as dc
import inspect
import json
import os
import os.path
import re
import sys
import typing as ta

from ...tools import magic
from ..abstract import is_abstract
from ..tokens import Source
from .base import AttrManifest
from .base import Manifest
from .errors import ManifestBuildError
from .paths import MANIFEST_MAGIC_KEY
from .paths import MANIFESTS_FILE_NAME
from .paths import import_class_from_path
from .paths import resolve_manifest_path
from .paths import to_root_relative
from .serde import instantiate_manifest_value
from .serde import serialize_manifest_value
from .serde import strip_null_default_fields
from .types import RawManifest


type WriteStatus = ta.Literal['created', 'updated', 'unchanged']


##


_DEFAULT_SKIP_DIRS: ta.Final[frozenset[str]] = frozenset({
    '__pycache__',
    '.git',
    '.venv',
    '.mypy_cache',
    '.pytest_cache',
    '.ruff_cache',
    'tests',
})

_MANIFEST_CLS_PATH_PAT: ta.Final[re.Pattern[str]] = re.compile(
    r'^(?P<cls_path>(?:\$\.|\.+)?[_A-Za-z][_A-Za-z0-9]*(?:\.[_A-Za-z][_A-Za-z0-9]*)*)\s*(?P<rest>.*)$',
    re.DOTALL,
)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class _FileModule:
    file_path: str
    rel_file: str
    root_package: str
    module: str
    rel_module: str
    package: str


@ta.final
@dc.dataclass(frozen=True, slots=True)
class BuildResult:
    out_path: str
    status: WriteStatus
    manifests: tuple[RawManifest, ...]
    rendered: str


##


def _describe_file_module(base_dir: str, file_path: str) -> _FileModule:
    rel_file = os.path.relpath(file_path, base_dir)
    if not rel_file.endswith('.py'):
        raise ManifestBuildError(f'Manifest file must be a .py module: {rel_file!r}')

    parts = rel_file[:-3].split(os.sep)
    if not parts or any(not p for p in parts):
        raise ManifestBuildError(f'Invalid module path: {rel_file!r}')

    root_package = parts[0]
    if parts[-1] == '__init__':
        mod_parts = parts[:-1]
        pkg_parts = parts[:-1]
    else:
        mod_parts = parts
        pkg_parts = parts[:-1]

    module = '.'.join(mod_parts)
    package = '.'.join(pkg_parts)
    rel_module = to_root_relative(module, root_package=root_package)

    return _FileModule(
        file_path=file_path,
        rel_file=rel_file.replace(os.sep, '/'),
        root_package=root_package,
        module=module,
        rel_module=rel_module,
        package=package,
    )


def _prepare_inline_magic(src: str) -> tuple[str, ast.Expression]:
    stripped = src.strip()
    if not stripped:
        raise magic.MagicPrepareError('Empty manifest directive')

    m = _MANIFEST_CLS_PATH_PAT.match(stripped)
    if m is None:
        raise magic.MagicPrepareError(f'Invalid manifest class syntax: {stripped!r}')

    cls_path = m.group('cls_path')
    rest = m.group('rest').strip()

    if rest and not rest.startswith('('):
        raise magic.MagicPrepareError(f'Unexpected trailing tokens after manifest class {cls_path!r}: {rest!r}')

    expr_src = f'__manifest__{rest}' if rest else '__manifest__'
    try:
        parsed = ast.parse(expr_src, filename='<magic>', mode='eval')
    except SyntaxError as e:
        raise magic.MagicPrepareError from e

    return (cls_path, parsed)


def _stmt_effective_start_line(stmt: ast.stmt) -> int:
    if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and stmt.decorator_list:
        return stmt.decorator_list[0].lineno
    return stmt.lineno


def _stmt_target_name(stmt: ast.stmt) -> str | None:
    if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return stmt.name
    if isinstance(stmt, ast.TypeAlias):
        return stmt.name.id
    if isinstance(stmt, ast.Assign):
        if len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            return stmt.targets[0].id
        return None
    if isinstance(stmt, ast.AnnAssign):
        if isinstance(stmt.target, ast.Name):
            return stmt.target.id
        return None
    return None


def _extract_attr_target(source: Source, after_line: int, *, file: str, magic_line: int) -> str:
    for stmt in source.tree.body:
        start_line = _stmt_effective_start_line(stmt)
        if start_line <= after_line:
            continue
        name = _stmt_target_name(stmt)
        if name is None:
            raise ManifestBuildError(
                f'{file}:{magic_line}: AttrManifest must precede a top-level class, function, '
                f'single-target assignment, or type alias (found {type(stmt).__name__} at line {start_line})',
            )
        return name

    raise ManifestBuildError(
        f'{file}:{magic_line}: AttrManifest has no following top-level definition',
    )


def _eval_static_args(
        expr: ast.expr,
        *,
        file: str,
        line: int,
) -> tuple[tuple[ta.Any, ...], dict[str, ta.Any]]:
    if isinstance(expr, ast.Name):
        return ((), {})

    if not isinstance(expr, ast.Call) or not isinstance(expr.func, ast.Name):
        raise ManifestBuildError(f'{file}:{line}: Manifest body must be a class name or call expression')

    pos_args: list[ta.Any] = []
    for arg in expr.args:
        if isinstance(arg, ast.Starred):
            raise ManifestBuildError(f'{file}:{line}: Starred args are not supported in static manifests')
        try:
            pos_args.append(ast.literal_eval(arg))
        except (ValueError, TypeError) as e:
            raise ManifestBuildError(
                f'{file}:{line}: Manifest arguments must be static Python literals: {ast.unparse(arg)!r}',
            ) from e

    kw_args: dict[str, ta.Any] = {}
    for kw in expr.keywords:
        if kw.arg is None:
            raise ManifestBuildError(f'{file}:{line}: **kwargs unpacking is not supported in static manifests')
        if kw.arg in kw_args:
            raise ManifestBuildError(f'{file}:{line}: Duplicate keyword argument {kw.arg!r}')
        try:
            kw_args[kw.arg] = ast.literal_eval(kw.value)
        except (ValueError, TypeError) as e:
            raise ManifestBuildError(
                f'{file}:{line}: Manifest keyword {kw.arg!r} must be a static Python literal: '
                f'{ast.unparse(kw.value)!r}',
            ) from e

    return (tuple(pos_args), kw_args)


def _canonical_manifest_class(cls: type, *, file: str, line: int) -> tuple[type[Manifest], str]:
    if not (isinstance(cls, type) and dc.is_dataclass(cls) and issubclass(cls, Manifest)):
        raise ManifestBuildError(
            f'{file}:{line}: Manifest class must be a dataclass subclass of Manifest, got {cls!r}',
        )
    if is_abstract(cls):
        raise ManifestBuildError(f'{file}:{line}: Manifest class must be concrete, got abstract {cls!r}')

    mod = sys.modules.get(cls.__module__)
    if mod is None:
        raise ManifestBuildError(f'{file}:{line}: Manifest class module not loaded: {cls.__module__!r}')
    reloaded: ta.Any = mod
    for part in cls.__qualname__.split('.'):
        reloaded = getattr(reloaded, part)
    if reloaded is not cls:
        raise ManifestBuildError(
            f'{file}:{line}: Manifest class {cls!r} is not reachable at {cls.__module__}.{cls.__qualname__}',
        )

    return (cls, f'{cls.__module__}.{cls.__qualname__}')


##


def build_file_manifests(
        base_dir: str,
        file_path: str,
        *,
        magic_key: str = MANIFEST_MAGIC_KEY,
) -> list[RawManifest]:
    """Scan a single `.py` file and build its `RawManifest` records without importing the file."""

    fm = _describe_file_module(base_dir, file_path)
    with open(file_path, encoding='utf-8') as f:
        src = f.read()

    lines = src.splitlines(keepends=True)
    magics = magic.find_magic(
        magic.PY_MAGIC_STYLE,
        lines,
        file=fm.rel_file,
        keys={magic_key},
        preparer=_prepare_inline_magic,
    )
    if not magics:
        return []

    source: Source | None = None
    out: list[RawManifest] = []

    for m in magics:
        if not m.body.strip():
            raise ManifestBuildError(
                f'{fm.rel_file}:{m.start_line}: Bare {magic_key} directives are not supported; '
                f'specify an inline Manifest class (e.g. `# {magic_key} $.path.ToManifest(...)`)',
            )

        cls_path_raw, parsed_expr = m.prepared
        try:
            resolved_cls_path = resolve_manifest_path(
                cls_path_raw,
                package=fm.package,
                root_package=fm.root_package,
            )
        except ValueError as e:
            raise ManifestBuildError(f'{fm.rel_file}:{m.start_line}: {e}') from e

        raw_cls = import_class_from_path(resolved_cls_path)
        cls, canonical_full_cls = _canonical_manifest_class(raw_cls, file=fm.rel_file, line=m.start_line)

        pos_args, kw_args = _eval_static_args(parsed_expr.body, file=fm.rel_file, line=m.start_line)
        if 'module' in kw_args:
            raise ManifestBuildError(f'{fm.rel_file}:{m.start_line}: Must not specify `module` explicitly')
        kw_args['module'] = fm.module

        if issubclass(cls, AttrManifest):
            if 'attr' in kw_args:
                raise ManifestBuildError(f'{fm.rel_file}:{m.start_line}: Must not specify `attr` explicitly')
            if source is None:
                source = Source(src)
            kw_args['attr'] = _extract_attr_target(
                source,
                m.end_line,
                file=fm.rel_file,
                magic_line=m.start_line,
            )

        try:
            bound = inspect.signature(cls).bind(*pos_args, **kw_args)
            inst = instantiate_manifest_value(cls, dict(bound.arguments))
        except Exception as e:
            raise ManifestBuildError(
                f'{fm.rel_file}:{m.start_line}: Failed to instantiate {cls.__qualname__}: {e}',
            ) from e

        inst = inst.prepare_for_manifest_gen(package=fm.package, root_package=fm.root_package)
        if type(inst) is not cls:
            raise ManifestBuildError(
                f'{fm.rel_file}:{m.start_line}: prepare_for_manifest_gen must return an instance of {cls!r}',
            )

        serialized = serialize_manifest_value(inst)
        serialized.pop('module', None)
        stripped = strip_null_default_fields(cls, serialized)

        # Verify JSON roundtrip losslessness through the exact runtime instantiator.
        json_text = json.dumps(stripped)
        json_back = json.loads(json_text)
        rt_payload = {**json_back, 'module': fm.module}
        rt = instantiate_manifest_value(cls, rt_payload)
        if rt != inst:
            raise ManifestBuildError(
                f'{fm.rel_file}:{m.start_line}: Manifest failed roundtrip: {inst!r} != {rt!r}',
            )

        stored_cls = to_root_relative(canonical_full_cls, root_package=fm.root_package)
        out.append(RawManifest(
            module=fm.rel_module,
            line=m.start_line,
            cls=stored_cls,
            value=json_back,
        ))

    return out


def render_manifests_json(manifests: ta.Sequence[RawManifest]) -> str:
    ordered = sorted(manifests, key=lambda m: (m.module, m.line, m.cls))
    payload = [
        {
            'module': m.module,
            'line': m.line,
            'cls': m.cls,
            'value': m.value,
        }
        for m in ordered
    ]
    return json.dumps(payload, indent=2) + '\n'


def build_package_manifests(
        pkg_dir: str,
        *,
        base_dir: str | None = None,
        magic_key: str = MANIFEST_MAGIC_KEY,
        skip_dirs: ta.AbstractSet[str] = _DEFAULT_SKIP_DIRS,
        write: bool = True,
        dry_run: bool = False,
) -> BuildResult:
    """Scan `pkg_dir` for `@paal-manifest` declarations and generate `<pkg_dir>/.manifests.json`."""

    abs_pkg_dir = os.path.abspath(pkg_dir)
    if not os.path.isdir(abs_pkg_dir) or not os.path.isfile(os.path.join(abs_pkg_dir, '__init__.py')):
        raise ManifestBuildError(f'Not a Python package directory: {pkg_dir!r}')

    abs_base_dir = os.path.abspath(base_dir) if base_dir is not None else os.path.dirname(abs_pkg_dir)

    files = sorted(magic.find_magic_files(
        magic.PY_MAGIC_STYLE,
        [abs_pkg_dir],
        keys=[magic_key],
        skip_dirs=skip_dirs,
    ))

    manifests: list[RawManifest] = []
    for fp in files:
        manifests.extend(build_file_manifests(abs_base_dir, fp, magic_key=magic_key))

    ordered = tuple(sorted(manifests, key=lambda m: (m.module, m.line, m.cls)))
    rendered = render_manifests_json(ordered)
    out_path = os.path.join(abs_pkg_dir, MANIFESTS_FILE_NAME)

    existing: str | None = None
    if os.path.isfile(out_path):
        with open(out_path, encoding='utf-8') as f:
            existing = f.read()

    if existing is None:
        status: WriteStatus = 'created'
    elif existing == rendered:
        status = 'unchanged'
    else:
        status = 'updated'

    if write and not dry_run and status != 'unchanged':
        with open(out_path, 'w', encoding='utf-8') as f:
            f.write(rendered)

    return BuildResult(
        out_path=out_path,
        status=status,
        manifests=ordered,
        rendered=rendered,
    )


def check_package_manifests(
        pkg_dir: str,
        *,
        base_dir: str | None = None,
        magic_key: str = MANIFEST_MAGIC_KEY,
        skip_dirs: ta.AbstractSet[str] = _DEFAULT_SKIP_DIRS,
) -> BuildResult:
    """Verify `<pkg_dir>/.manifests.json` is present and up-to-date; raises `ManifestBuildError` if stale."""

    res = build_package_manifests(
        pkg_dir,
        base_dir=base_dir,
        magic_key=magic_key,
        skip_dirs=skip_dirs,
        write=False,
    )
    if res.status != 'unchanged':
        raise ManifestBuildError(
            f'{res.out_path} is out of date ({res.status}); run `python -m paal.utils.manifests.cli gen`',
        )
    return res
