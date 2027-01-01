"""
Static import bindings, runtime global references, and declarative value-extraction paths.

Supports both pregen models shared across `paal`:
1. Top-level importable bindings (`BindingTable` / `ImportBinding`, used by `hir/matching` and standalone pregen
   modules).
2. Parameterized installer bindings (`GlobalRef` + `Val` paths, used by `dataclasses` so one pregen installer can bind
   per-class opaque runtime values without putting them in cache keys).
"""
import abc
import builtins
import dataclasses as dc
import enum
import math
import sys
import types
import typing as ta

from ..abstract import Abstract
from .names import NameScope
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


def _build_types_module_names() -> ta.Mapping[int, str]:
    out: dict[int, str] = {}
    for k, v in sorted(vars(types).items()):
        if isinstance(v, type) and k.endswith('Type'):
            out.setdefault(id(v), k)
    return frozendict(out)


_TYPES_MODULE_TYPE_NAMES: ta.Mapping[int, str] = _build_types_module_names()


def import_info(obj: ta.Any) -> tuple[str | None, str | None]:
    """
    Return `(module, qualname)` for top-level importable objects (including Enum members, bound classmethods,
    C method/wrapper descriptors, and bound class/type builtins), else `(None, None)`.
    """

    if isinstance(obj, enum.Enum):
        cls = type(obj)
        mod = getattr(cls, '__module__', None)
        qn = getattr(cls, '__qualname__', None)
        if (
            mod and
            qn and
            '<locals>' not in qn and
            obj.name and
            obj.name.isidentifier()
        ):
            return mod, f'{qn}.{obj.name}'
        return None, None

    if isinstance(obj, types.MethodType) and isinstance(obj.__self__, type):
        cls = obj.__self__
        name = getattr(obj, '__name__', None)
        cmod = getattr(cls, '__module__', None)
        cqn = getattr(cls, '__qualname__', None)
        if (
            isinstance(name, str) and
            name and
            cmod and
            cqn and
            '<locals>' not in cqn and
            getattr(cls, name, None) == obj
        ):
            return cmod, f'{cqn}.{name}'
        return None, None

    mod = getattr(obj, '__module__', None)
    qn = getattr(obj, '__qualname__', None)
    if mod and qn and '<locals>' not in qn:
        if mod == 'builtins' and isinstance(obj, type) and not hasattr(builtins, qn):
            tname = _TYPES_MODULE_TYPE_NAMES.get(id(obj))
            if tname is not None:
                return 'types', tname
            return None, None
        return mod, qn

    # C method/wrapper/getset/member descriptors (e.g. `list.append`, `object.__init__`, `io.BytesIO.read`,
    # `int.__dict__['from_bytes']`).
    objcls = getattr(obj, '__objclass__', None)
    name = getattr(obj, '__name__', None)
    if isinstance(objcls, type) and isinstance(name, str) and name:
        cmod = getattr(objcls, '__module__', None)
        cqn = getattr(objcls, '__qualname__', None)
        if cmod and cqn and '<locals>' not in cqn:
            if getattr(objcls, name, None) == obj:
                return cmod, f'{cqn}.{name}'
            if (
                type(obj) is types.ClassMethodDescriptorType and
                name.isidentifier() and
                objcls.__dict__.get(name) is obj
            ):
                return cmod, f"{cqn}.__dict__['{name}']"

    # Built-in class methods bound to a concrete type (e.g. `object.__new__`, `int.from_bytes`, `dict.fromkeys`).
    self_obj = getattr(obj, '__self__', None)
    if isinstance(self_obj, type) and isinstance(name, str) and name:
        smod = getattr(self_obj, '__module__', None)
        sqn = getattr(self_obj, '__qualname__', None)
        if (
            smod and
            sqn and
            '<locals>' not in sqn and
            getattr(self_obj, name, None) == obj
        ):
            return smod, f'{sqn}.{name}'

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
    """An external runtime object (or derived module-level constant expression) referenced by generated Python."""

    sym: str
    value: ta.Any
    import_module: str | None = None
    import_qualname: str | None = None
    expr: str | None = None


class BindingTable:
    """Deduplicated symbol table mapping external runtime objects to deterministic identifiers and pregen imports."""

    def __init__(self, *, sym_prefix: str = '_') -> None:
        super().__init__()

        self._sym_prefix = sym_prefix
        self._by_id: dict[tuple[str, int], str] = {}
        self._by_ref: dict[tuple[str, str, str], tuple[str, ta.Any]] = {}
        self._const_sets: dict[tuple[str, ...], str] = {}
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
        mod, qn = import_info(value)
        if mod is not None and qn is not None:
            ref_key = (prefix, mod, qn)
            ref_hit = self._by_ref.get(ref_key)
            if ref_hit is not None and type(ref_hit[1]) is type(value) and ref_hit[1] == value:
                self._by_id[key] = ref_hit[0]
                return ref_hit[0]
        sym = self._alloc_sym(prefix, hint)
        self._entries.append(ImportBinding(sym=sym, value=value, import_module=mod, import_qualname=qn))
        self._by_id[key] = sym
        if mod is not None and qn is not None:
            self._by_ref.setdefault((prefix, mod, qn), (sym, value))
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
            if val.name and val.name.isidentifier():
                return self.bind('E', f'{type(val).__name__}_{val.name}', val)
        return self.bind('C', hint, val)

    def bind_in_tuple(self, vals: tuple[ta.Any, ...]) -> str:
        parts = [self.bind_value(v) for v in vals]
        if len(parts) == 1:
            return f'({parts[0]},)'
        return '(' + ', '.join(parts) + ')'

    def bind_in(self, vals: tuple[ta.Any, ...], *, set_threshold: int = 4) -> str:
        """
        Render a membership container for `x in <rhs>`.

        Uses a tuple for small sets (`len <= set_threshold`), an inline `{...}` literal (folded to `LOAD_CONST
        frozenset` by CPython) when all elements are literals, or a hoisted module-level `frozenset(...)` binding
        when non-literal symbols exceed `set_threshold`.
        """

        if len(vals) <= set_threshold:
            return self.bind_in_tuple(vals)
        try:
            fs = frozenset(vals)
        except TypeError:
            return self.bind_in_tuple(vals)

        lits = [inline_literal(v) for v in vals]
        if all(lit is not None for lit in lits):
            return '{' + ', '.join(ta.cast(list[str], lits)) + '}'

        parts = tuple(self.bind_value(v) for v in vals)
        existing = self._const_sets.get(parts)
        if existing is not None:
            return existing

        sym = self._alloc_sym('S', str(len(self._const_sets)))
        inner = f'({parts[0]},)' if len(parts) == 1 else '(' + ', '.join(parts) + ')'
        self._entries.append(ImportBinding(sym=sym, value=fs, expr=f'frozenset({inner})'))
        self._const_sets[parts] = sym
        return sym

    def entries(self) -> tuple[ImportBinding, ...]:
        return tuple(self._entries)

    def as_namespace(self) -> dict[str, ta.Any]:
        return {b.sym: b.value for b in self._entries}

    def render_imports(
            self,
            w: PyWriter,
            *,
            context_name: str = '',
            target_module: str | None = None,
            extra_stdlib_imports: ta.Sequence[str] = (),
    ) -> None:
        """Render top-level import statements and qualified aliases; fail closed on non-importable locals."""

        render_binding_imports(
            w,
            self._entries,
            context_name=context_name,
            target_module=target_module,
            extra_stdlib_imports=extra_stdlib_imports,
        )


def relative_import_spec(from_module: str, target_module: str) -> str | None:
    """
    Compute a relative import module spec from `from_module` to `target_module` when they share a top-level package.

    Returns `None` when `from_module` is not inside a package or the two modules have different top-level roots
    (e.g. stdlib or an external package), in which case callers keep an absolute import.
    """

    from_parts = from_module.split('.')
    if len(from_parts) < 2:
        return None
    from_pkg = from_parts[:-1]
    target_parts = target_module.split('.')
    if not target_parts or from_pkg[0] != target_parts[0]:
        return None

    common = 0
    limit = min(len(from_pkg), len(target_parts))
    while common < limit and from_pkg[common] == target_parts[common]:
        common += 1

    dots = '.' * (len(from_pkg) - common + 1)
    rest = '.'.join(target_parts[common:])
    return f'{dots}{rest}'


def _is_stdlib_module(mod_name: str) -> bool:
    top = mod_name.split('.', 1)[0]
    return top == 'builtins' or top in sys.stdlib_module_names


def _relative_sort_key(stmt: str) -> tuple[int, str, str]:
    # Sort relative imports deepest-upward first (`....`, `...`, `..`, `.`), then alphabetically (matches ruff I001).
    spec = stmt.split(' ', 2)[1]
    dots = len(spec) - len(spec.lstrip('.'))
    return (-dots, spec, stmt)


def render_binding_imports(
        w: PyWriter,
        bindings: ta.Sequence[ImportBinding],
        *,
        context_name: str = '',
        target_module: str | None = None,
        extra_stdlib_imports: ta.Sequence[str] = (),
) -> None:
    """
    Render grouped import statements (`stdlib`, `external`, `internal relative`, and qualified attribute aliases).

    When `target_module` is provided, bindings belonging to the same top-level package are rendered as relative imports
    separated by a blank line from stdlib/external imports. When `target_module` is `None` (or for cross-package
    bindings), absolute imports are emitted so standalone `exec()` and external package generation both work cleanly.
    """

    stdlib_imports: set[str] = set(extra_stdlib_imports)
    external_imports: set[str] = set()
    relative_imports: set[str] = set()
    alias_lines: list[str] = []

    used_syms = {b.sym for b in bindings}
    qual_scope = NameScope('_Q_', reserved=used_syms)
    qual_sym_cache: dict[tuple[str, str], str] = {}

    def _add_stmt(mod_name: str, top_name: str, as_sym: str) -> None:
        rel_spec = relative_import_spec(target_module, mod_name) if target_module is not None else None
        if rel_spec is not None:
            relative_imports.add(f'from {rel_spec} import {top_name} as {as_sym}')
        elif _is_stdlib_module(mod_name):
            stdlib_imports.add(f'from {mod_name} import {top_name} as {as_sym}')
        else:
            external_imports.add(f'from {mod_name} import {top_name} as {as_sym}')

    for b in bindings:
        if b.expr is not None:
            alias_lines.append(f'{b.sym} = {b.expr}')
            continue
        if b.import_module is None or b.import_qualname is None or '<locals>' in b.import_qualname:
            ctx = f' for {context_name!r}' if context_name else ''
            raise ValueError(
                f'Cannot render pregen module{ctx}: binding {b.sym!r} ({b.value!r}) is not top-level importable',
            )
        if '.' not in b.import_qualname:
            _add_stmt(b.import_module, b.import_qualname, b.sym)
        else:
            top, rest = b.import_qualname.split('.', 1)
            qkey = (b.import_module, top)
            qsym = qual_sym_cache.get(qkey)
            if qsym is None:
                qsym = qual_scope.local(top)
                qual_sym_cache[qkey] = qsym
                _add_stmt(b.import_module, top, qsym)
            alias_lines.append(f'{b.sym} = {qsym}.{rest}')

    groups: list[list[str]] = []
    if stdlib_imports:
        # Plain `import ...` statements first, then `from ... import ...` (matches ruff I001 / isort).
        groups.append(sorted(stdlib_imports, key=lambda s: (0 if s.startswith('import ') else 1, s)))
    if external_imports:
        groups.append(sorted(external_imports, key=lambda s: (0 if s.startswith('import ') else 1, s)))
    if relative_imports:
        groups.append(sorted(relative_imports, key=_relative_sort_key))

    for i, grp in enumerate(groups):
        if i:
            w.blank()
        for stmt in grp:
            w.line(stmt)

    if alias_lines:
        if groups:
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
