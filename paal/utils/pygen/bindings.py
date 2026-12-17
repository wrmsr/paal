"""
Static import bindings, runtime global references, and declarative value-extraction paths.

Supports both AOT models shared across `paal`:
1. Top-level importable bindings (`BindingTable` / `ImportBinding`, used by `hir/matching` and standalone AOT modules).
2. Parameterized installer bindings (`GlobalRef` + `Val` paths, used by `dataclasses` so one AOT installer can bind
   per-class opaque runtime values without putting them in cache keys).
"""
import abc
import dataclasses as dc
import enum
import math
import typing as ta

from ..abstract import Abstract
from .names import sanitize_ident
from .writer import PyWriter


##


def inline_literal(val: ta.Any) -> str | None:
    """Return a round-trippable Python literal expression for simple values, or `None`."""

    if val is None:
        return 'None'
    if val is True:
        return 'True'
    if val is False:
        return 'False'
    tp = type(val)
    if tp is int or tp is str or tp is bytes:
        return repr(val)
    if tp is float and math.isfinite(val):
        return repr(val)
    return None


def import_info(obj: ta.Any) -> tuple[str | None, str | None]:
    """Return `(module, qualname)` for top-level importable objects (including Enum members), else `(None, None)`."""

    if isinstance(obj, enum.Enum):
        cls = type(obj)
        mod = getattr(cls, '__module__', None)
        qn = getattr(cls, '__qualname__', None)
        if mod and qn and '<locals>' not in qn:
            return mod, f'{qn}.{obj.name}'
        return None, None
    mod = getattr(obj, '__module__', None)
    qn = getattr(obj, '__qualname__', None)
    if mod and qn and '<locals>' not in qn:
        return mod, qn
    return None, None


##


@ta.final
class GlobalRef(ta.NamedTuple):
    """Reference to a fixed runtime helper/builtin passed in a globals table."""

    key: str
    ident: str


##


@dc.dataclass(frozen=True, slots=True)
class ImportBinding:
    """An external runtime object referenced by a generated Python module."""

    sym: str
    value: ta.Any
    import_module: str | None = None
    import_qualname: str | None = None


class BindingTable:
    """Deduplicated symbol table mapping external runtime objects to deterministic identifiers and AOT imports."""

    def __init__(self, *, sym_prefix: str = '_') -> None:
        super().__init__()

        self._sym_prefix = sym_prefix
        self._by_id: dict[tuple[str, int], str] = {}
        self._entries: list[ImportBinding] = []
        self._used_syms: set[str] = set()

    def _alloc_sym(self, prefix: str, hint: str) -> str:
        base = f'{self._sym_prefix}{prefix}_{sanitize_ident(hint)}'
        sym = base
        idx = 1
        while sym in self._used_syms:
            sym = f'{base}_{idx}'
            idx += 1
        self._used_syms.add(sym)
        return sym

    def bind(self, prefix: str, hint: str, value: ta.Any) -> str:
        key = (prefix, id(value))
        existing = self._by_id.get(key)
        if existing is not None:
            return existing
        sym = self._alloc_sym(prefix, hint)
        mod, qn = import_info(value)
        self._entries.append(ImportBinding(sym=sym, value=value, import_module=mod, import_qualname=qn))
        self._by_id[key] = sym
        return sym

    def bind_type(self, cls: type) -> str:
        return self.bind('T', cls.__name__, cls)

    def bind_value(self, val: ta.Any, hint: str = 'val') -> str:
        lit = inline_literal(val)
        if lit is not None:
            return lit
        if isinstance(val, type):
            return self.bind_type(val)
        if isinstance(val, enum.Enum):
            return self.bind('E', f'{type(val).__name__}_{val.name}', val)
        return self.bind('C', hint, val)

    def bind_in_tuple(self, vals: tuple[ta.Any, ...]) -> str:
        parts = [self.bind_value(v) for v in vals]
        if len(parts) == 1:
            return f'({parts[0]},)'
        return '(' + ', '.join(parts) + ')'

    def entries(self) -> tuple[ImportBinding, ...]:
        return tuple(self._entries)

    def as_namespace(self) -> dict[str, ta.Any]:
        return {b.sym: b.value for b in self._entries}

    def render_imports(
            self,
            w: PyWriter,
            *,
            context_name: str = '',
    ) -> None:
        """Render top-level import statements and qualified aliases; fail closed on non-importable locals."""

        render_binding_imports(w, self._entries, context_name=context_name)


def render_binding_imports(
        w: PyWriter,
        bindings: ta.Sequence[ImportBinding],
        *,
        context_name: str = '',
) -> None:
    import_lines: list[str] = []
    alias_lines: list[str] = []
    seen_imports: set[str] = set()

    for b in bindings:
        if b.import_module is None or b.import_qualname is None or '<locals>' in b.import_qualname:
            ctx = f' for {context_name!r}' if context_name else ''
            raise ValueError(
                f'Cannot render AOT module{ctx}: binding {b.sym!r} ({b.value!r}) is not top-level importable',
            )
        top = b.import_qualname.split('.', 1)[0]
        if '.' not in b.import_qualname:
            stmt = f'from {b.import_module} import {top} as {b.sym}'
            if stmt not in seen_imports:
                seen_imports.add(stmt)
                import_lines.append(stmt)
        else:
            mod_alias = f'_mod_{sanitize_ident(b.import_module)}'
            stmt = f'import {b.import_module} as {mod_alias}'
            if stmt not in seen_imports:
                seen_imports.add(stmt)
                import_lines.append(stmt)
            alias_lines.append(f'{b.sym} = {mod_alias}.{b.import_qualname}')

    for stmt in sorted(import_lines):
        w.line(stmt)
    if alias_lines:
        w.blank()
        for al in alias_lines:
            w.line(al)


##


@dc.dataclass(frozen=True, slots=True)
class Item:
    """Subscript step in a `ValPath`."""

    key: str | int


@dc.dataclass(frozen=True, slots=True)
class Call:
    """Zero-arg (or literal-arg) method call step in a `ValPath`."""

    method: str
    args: tuple[str | int | bool | None, ...] = ()


ValStep: ta.TypeAlias = str | int | Item | Call
ValPath: ta.TypeAlias = tuple[ValStep, ...]


def resolve_path(value: ta.Any, path: ValPath) -> ta.Any:
    for step in path:
        if isinstance(step, str):
            value = getattr(value, step)
        elif isinstance(step, int):
            value = value[step]
        elif isinstance(step, Item):
            value = value[step.key]
        elif isinstance(step, Call):
            value = getattr(value, step.method)(*step.args)
        else:
            raise TypeError(step)
    return value


def render_path(root_src: str, path: ValPath) -> str:
    src = root_src
    for step in path:
        if isinstance(step, str):
            if not step.isidentifier():
                raise ValueError(step)
            src += f'.{step}'
        elif isinstance(step, int):
            src += f'[{step!r}]'
        elif isinstance(step, Item):
            src += f'[{step.key!r}]'
        elif isinstance(step, Call):
            if not step.method.isidentifier():
                raise ValueError(step.method)
            args_s = ', '.join(repr(a) for a in step.args)
            src += f'.{step.method}({args_s})'
        else:
            raise TypeError(step)
    return src


class Val(Abstract):
    """Declarative extraction of a per-call runtime value without baking the object into generated source."""

    @abc.abstractmethod
    def src(self) -> str:
        raise NotImplementedError
