"""
The package's own builtins.

The compiler is Python, running in the program's interpreter, on its own thread, while the program runs. A bare
`len` in it resolves as in any function: in the builtins its module was run with - by default the one `builtins`
module the whole process shares, which the program may change at any moment. CPython's test_dynamic swaps
`builtins.len` for `lambda x: 4` for a few microseconds at a time; a compiler asking a stack model for its depth
just then is told 4, and the code it goes on to emit reads the wrong slot (docs/75: the crash that was).

So every source module of this package is run with a private copy of the builtins, taken when the package is first
imported: `__builtins__` in the module's globals, which is where a function's builtins come from when it is made
(and a class body's, and a dataclass's generated methods'). An import hook does it, for `paal.*` only, ahead of the
path finder and behind anything that got there first (pytest's assertion rewriter keeps the test modules, which are
the program as far as this goes).

What this does not cover is Python code of the standard library the compiler calls into: its functions resolve
their builtins in the shared module as ever. For a module of it that is plain Python and the compiler leans on,
`private` makes a second copy run the same way (`paal.utils.stdlib`); `paal.tools.surface` lists what the compile
threads still call in the shared ones.
"""
import builtins
import importlib.abc
import importlib.machinery
import importlib.util
import sys
import types
import typing as ta


##


# The builtins as they were when the package was first imported. Nothing but this package's modules refers to it.
BUILTINS: dict[str, ta.Any] = dict(builtins.__dict__)

# (this module's own functions too: made below, so bound to the copy)
__builtins__ = BUILTINS  # type: ignore[assignment]  # noqa: A001

PACKAGE = __name__.rpartition('.')[0]
_PREFIX = PACKAGE + '.'


class _SourceLoader(importlib.machinery.SourceFileLoader):
    def exec_module(self, module: types.ModuleType) -> None:
        module.__dict__['__builtins__'] = BUILTINS
        super().exec_module(module)


class _SourcelessLoader(importlib.machinery.SourcelessFileLoader):
    def exec_module(self, module: types.ModuleType) -> None:
        module.__dict__['__builtins__'] = BUILTINS
        super().exec_module(module)


class _Finder(importlib.abc.MetaPathFinder):
    def find_spec(
            self,
            fullname: str,
            path: ta.Sequence[str] | None = None,
            target: types.ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        if not fullname.startswith(_PREFIX):
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
        if spec is None:
            return None
        loader = spec.loader
        # (exact types: an extension module has no Python builtins to speak of, and a loader this does not know is
        # left to do what it does - `unisolated` then names the module)
        if type(loader) is importlib.machinery.SourceFileLoader:
            spec.loader = _SourceLoader(loader.name, loader.path)
        elif type(loader) is importlib.machinery.SourcelessFileLoader:
            spec.loader = _SourcelessLoader(loader.name, loader.path)
        return spec


def _install() -> None:
    for finder in sys.meta_path:
        if isinstance(finder, _Finder):
            return
    # ahead of the path finder, behind whatever is ahead of it already
    at = len(sys.meta_path)
    for i, finder in enumerate(sys.meta_path):
        if finder is importlib.machinery.PathFinder:
            at = i
            break
    sys.meta_path.insert(at, _Finder())


_install()


##


def is_test_module(name: str) -> bool:
    """A module of the package's that is a test or its support: the program's side of the line."""

    parts = name.split('.')
    return 'tests' in parts or parts[-1] == 'conftest' or parts[-1].startswith('test_')


def unisolated() -> list[str]:
    """
    The package's imported Python modules that were not run with the private builtins - loaded by an import hook
    that is not this one. Test modules are not counted.
    """

    out: list[str] = []
    for name, module in list(sys.modules.items()):
        if module is None or not (name == PACKAGE or name.startswith(_PREFIX)):
            continue
        if is_test_module(name):
            continue
        d = getattr(module, '__dict__', None)
        file = getattr(module, '__file__', None)
        if d is None or not isinstance(file, str):
            continue
        if file.endswith(tuple(importlib.machinery.EXTENSION_SUFFIXES)):
            continue
        if d.get('__builtins__') is not BUILTINS:
            out.append(name)
    return sorted(out)


##


def private(name: str) -> types.ModuleType:
    """
    The package's own copy of a standard library module written in Python: the same source, run with the private
    builtins, as `paal.stdlib.<name>` - its functions are then no more the program's to disturb than the package's.
    What it imports is the shared modules as ever (its data, and code in C, are fine there). One copy per name.
    """

    alias = f'{PACKAGE}.stdlib.{name}'
    try:
        return sys.modules[alias]
    except KeyError:
        pass
    found = importlib.util.find_spec(name)
    origin = found.origin if found is not None else None
    if origin is None or type(found.loader) is not importlib.machinery.SourceFileLoader:  # type: ignore[union-attr]
        raise ImportError(f'{name} is not a module with Python source', name=name)
    loader = _SourceLoader(alias, origin)
    spec = importlib.util.spec_from_loader(alias, loader, origin=origin)
    if spec is None:
        raise ImportError(f'no spec for {alias}', name=alias)
    module = importlib.util.module_from_spec(spec)
    sys.modules[alias] = module
    try:
        loader.exec_module(module)
    except BaseException:
        sys.modules.pop(alias, None)
        raise
    return module
