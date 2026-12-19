import typing as ta
lazy import importlib
lazy import importlib.util

from .errors import ManifestClassKeyError


##


MANIFESTS_FILE_NAME: ta.Final[str] = '.manifests.json'
MANIFEST_MAGIC_KEY: ta.Final[str] = '@paal-manifest'


def root_package_name() -> str:
    """Return the enclosing root package name (e.g. `'paal'`) without hardcoding it."""

    pkg = __package__
    if not pkg:
        raise RuntimeError('paal.utils.manifests must be imported as part of a package')
    return pkg.split('.', 1)[0]


def resolve_manifest_path(
        raw: str,
        *,
        package: str,
        root_package: str,
) -> str:
    """
    Resolve a dotted path string from a manifest declaration or value:
     - `'$.foo.Bar'` -> `'<root_package>.foo.Bar'` (package-root-relative)
     - `'.foo.Bar'` / `'..foo.Bar'` -> regular Python relative import resolution from `package`
     - `'pkg.foo.Bar'` -> returned as-is (absolute)
    """

    if not raw:
        raise ValueError('Manifest path must be non-empty')

    if raw == '$':
        return root_package

    if raw.startswith('$.'):
        rest = raw[2:]
        if not rest or rest.startswith('.'):
            raise ValueError(f'Invalid root-relative manifest path: {raw!r}')
        return f'{root_package}.{rest}'

    if raw.startswith('.'):
        try:
            return importlib.util.resolve_name(raw, package)
        except ImportError as e:
            raise ValueError(f'Invalid relative manifest path {raw!r} from package {package!r}: {e}') from e

    return raw


def to_root_relative(full_path: str, *, root_package: str) -> str:
    """Convert an absolute dotted path inside `root_package` to a root-relative `'....'` key (or `''` for root)."""

    if full_path == root_package:
        return ''
    prefix = f'{root_package}.'
    if full_path.startswith(prefix):
        return full_path[len(root_package):]
    return full_path


def from_root_relative(stored_path: str, *, root_package: str) -> str:
    """Expand a stored root-relative path (`''`, `'.foo'`, or `'$.foo'`) against `root_package`."""

    if stored_path == '':
        return root_package
    if stored_path.startswith('$.'):
        return f'{root_package}{stored_path[1:]}'
    if stored_path.startswith('.'):
        return f'{root_package}{stored_path}'
    return stored_path


def import_class_from_path(full_path: str) -> type:
    """
    Import a class from a full dotted path `'mod.sub.Cls'` (or nested `'mod.sub.Outer.Inner'`).

    Tries longest valid module prefix (first looking for the first capitalized segment as a fast path, then falling
    back to scanning module prefixes from right to left so oddly-cased modules still resolve).
    """

    parts = full_path.split('.')
    if len(parts) < 2 or '' in parts:
        raise ManifestClassKeyError(f'Invalid class path: {full_path!r}')

    split_pos: int | None = None
    for i, part in enumerate(parts):
        stripped = part.lstrip('_')
        if stripped and stripped[0].isupper():
            split_pos = i
            break

    if split_pos is not None and split_pos > 0:
        mod_name = '.'.join(parts[:split_pos])
        attr_parts = parts[split_pos:]
        try:
            mod = importlib.import_module(mod_name)
        except ModuleNotFoundError:
            mod = None
        if mod is not None:
            obj: ta.Any = mod
            for a in attr_parts:
                try:
                    obj = getattr(obj, a)
                except AttributeError as e:
                    raise ManifestClassKeyError(f'Attribute {a!r} not found in {full_path!r}') from e
            if not isinstance(obj, type):
                raise ManifestClassKeyError(f'Expected class at {full_path!r}, got {obj!r}')
            return obj

    for i in range(len(parts) - 1, 0, -1):
        mod_name = '.'.join(parts[:i])
        try:
            mod = importlib.import_module(mod_name)
        except ModuleNotFoundError:
            continue
        obj = mod
        ok = True
        for a in parts[i:]:
            try:
                obj = getattr(obj, a)
            except AttributeError:
                ok = False
                break
        if ok:
            if not isinstance(obj, type):
                raise ManifestClassKeyError(f'Expected class at {full_path!r}, got {obj!r}')
            return obj

    raise ManifestClassKeyError(f'Could not resolve class path: {full_path!r}')
