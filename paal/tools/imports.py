import ast
import importlib.machinery
import importlib.util
import os.path
import sys
import typing as ta

from ..utils import check
from ..utils import dataclasses as dc
from ..utils.filecache import TextFileCache
from ..utils.srccaches import AstCache


ModuleClass: ta.TypeAlias = ta.Literal[
    'bad',
    'builtin',
    'dep',
]

ResolutionKind: ta.TypeAlias = ta.Literal[
    'defined',
    'module',
    'external',
    'unresolved',
    'cycle',
    'star',
]


##


_MODULE_DUNDERS: ta.AbstractSet[str] = frozenset([
    '__annotations__',
    '__builtins__',
    '__cached__',
    '__doc__',
    '__file__',
    '__loader__',
    '__name__',
    '__package__',
    '__spec__',
])

_PACKAGE_DUNDERS: ta.AbstractSet[str] = frozenset([
    '__path__',
])

_EXTENSION_SUFFIXES: ta.Sequence[str] = tuple(importlib.machinery.EXTENSION_SUFFIXES)


def _normalize_search_root(path: str) -> str:
    rp = os.path.realpath(path)
    if os.path.isfile(rp):
        rp = os.path.dirname(rp)

    while os.path.isfile(os.path.join(rp, '__init__.py')):
        parent = os.path.dirname(rp)
        if parent == rp:
            break
        rp = parent

    return rp


def _infer_file_module(path: str) -> tuple[str | None, bool, str]:
    dp = os.path.dirname(path)
    fn = os.path.basename(path)

    pkg_parts: list[str] = []
    cur = dp
    while os.path.isfile(os.path.join(cur, '__init__.py')):
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        pkg_parts.append(os.path.basename(cur))
        cur = parent

    pkg_parts.reverse()

    if fn == '__init__.py':
        return ('.'.join(pkg_parts) if pkg_parts else None, True, cur)

    if fn.endswith('.py'):
        stem = fn[:-3]
        if pkg_parts:
            return ('.'.join([*pkg_parts, stem]), False, cur)
        return (stem, False, dp)

    return (None, False, dp)


def _resolve_relative_module(
        cur_module: str | None,
        is_package: bool,
        level: int,
        module: str | None,
) -> str | None:
    if level == 0:
        return module

    if not cur_module:
        return None

    parts = cur_module.split('.')
    pkg_parts = parts if is_package else parts[:-1]
    if level > len(pkg_parts):
        return None

    base = pkg_parts[:len(pkg_parts) - (level - 1)]
    if module:
        return '.'.join([*base, module])
    return '.'.join(base)


def _iter_target_names(node: ast.AST) -> ta.Iterator[str]:
    if isinstance(node, ast.Name):
        yield node.id

    elif isinstance(node, (ast.Tuple, ast.List)):
        for elt in node.elts:
            yield from _iter_target_names(elt)

    elif isinstance(node, ast.Starred):
        yield from _iter_target_names(node.value)


def _is_type_checking_guard(node: ast.If) -> bool:
    test = node.test
    if isinstance(test, ast.Name) and test.id == 'TYPE_CHECKING':
        return True

    if isinstance(test, ast.Attribute) and test.attr == 'TYPE_CHECKING':
        return True

    return False


def _is_main_guard(node: ast.If) -> bool:
    test = node.test
    if (
            not isinstance(test, ast.Compare) or
            len(test.ops) != 1 or
            len(test.comparators) != 1 or
            not isinstance(test.ops[0], ast.Eq)
    ):
        return False

    left = test.left
    right = test.comparators[0]
    return (
        (
            isinstance(left, ast.Name) and
            left.id == '__name__' and
            isinstance(right, ast.Constant) and
            right.value == '__main__'
        ) or
        (
            isinstance(right, ast.Name) and
            right.id == '__name__' and
            isinstance(left, ast.Constant) and
            left.value == '__main__'
        )
    )


##


@dc.dataclass(frozen=True)
class SymbolRef:
    module: str
    attr: str | None = None
    file: str | None = None
    is_package: bool = False

    def format(self) -> str:
        if self.attr is not None:
            return f'{self.module}:{self.attr}'
        return self.module


@dc.dataclass(frozen=True)
class Import:
    file: str
    module: str | None

    kind: ta.Literal['import', 'from']
    target_module: str | None
    name: str | None
    asname: str | None

    level: int
    raw_module: str | None

    is_lazy: bool
    is_top_level: bool
    in_type_checking: bool

    lineno: int
    col_offset: int
    line: str | None

    @property
    def bound_name(self) -> str | None:
        if self.asname is not None:
            return self.asname

        if self.kind == 'from':
            if self.name == '*':
                return None
            return self.name

        if self.target_module is not None:
            return self.target_module.split('.')[0]

        return None

    @property
    def root_package(self) -> str | None:
        if not self.target_module:
            return None
        return self.target_module.split('.')[0]


@dc.dataclass(frozen=True)
class ResolvedImport:
    imp: Import
    chain: tuple[SymbolRef, ...]
    kind: ResolutionKind

    @property
    def target(self) -> SymbolRef | None:
        if not self.chain:
            return None
        return self.chain[-1]

    @property
    def forwarding_hops(self) -> tuple[SymbolRef, ...]:
        if len(self.chain) <= 1:
            return ()
        return self.chain[:-1]

    @property
    def is_transitive(self) -> bool:
        return len(self.chain) > 1


##


@dc.dataclass(frozen=True)
class _ModuleFile:
    path: str
    is_package: bool
    is_source: bool


@dc.dataclass(frozen=True)
class _Binding:
    kind: ta.Literal['local', 'module', 'attr']
    module: str | None = None
    attr: str | None = None


@dc.dataclass(frozen=True)
class _ParsedFile:
    file: str
    module: str | None
    is_package: bool
    imports: tuple[Import, ...]
    bindings: ta.Mapping[str, _Binding]


##


DEFAULT_BUILTIN_MODULE_NAMES: ta.AbstractSet[str] = frozenset([
    *sys.builtin_module_names,
    *sys.stdlib_module_names,
])


class ImportAnalyzer:
    DEFAULT_BUILTIN_MODULE_NAMES: ta.ClassVar[ta.AbstractSet[str]] = DEFAULT_BUILTIN_MODULE_NAMES

    @dc.dataclass(frozen=True)
    class Config:
        search_paths: ta.Sequence[str] = ()
        builtin_module_names: ta.AbstractSet[str] = DEFAULT_BUILTIN_MODULE_NAMES

    def __init__(
            self,
            config: Config = Config(),
            *,
            text_file_cache: TextFileCache | None = None,
            ast_cache: AstCache | None = None,
    ) -> None:
        super().__init__()

        self._config = config

        if text_file_cache is None:
            text_file_cache = TextFileCache()
        self._tfc = text_file_cache

        if ast_cache is None:
            ast_cache = AstCache(self._tfc)
        self._ast_cache = ast_cache

        self._search_roots: list[str] = []
        self._search_roots_set: set[str] = set()

        self._file_module_cache: dict[str, tuple[str | None, bool]] = {}
        self._module_file_cache: dict[str, _ModuleFile | None] = {}
        self._parsed_cache: dict[str, _ParsedFile] = {}
        self._symbol_cache: dict[tuple[str, str], tuple[tuple[SymbolRef, ...], ResolutionKind]] = {}
        self._resolve_cache: dict[Import, ResolvedImport] = {}
        self._module_class_cache: dict[str, ModuleClass] = {}

        for sp in config.search_paths:
            self._add_search_root(_normalize_search_root(sp))

    #

    def _add_search_root(self, root: str) -> None:
        if root in self._search_roots_set:
            return

        self._search_roots_set.add(root)
        self._search_roots.append(root)

        if self._module_file_cache:
            for k in [k for k, v in self._module_file_cache.items() if v is None]:
                del self._module_file_cache[k]

    def _get_file_module_info(self, norm_path: str) -> tuple[str | None, bool]:
        if (cached := self._file_module_cache.get(norm_path)) is not None:
            return cached

        mod, is_pkg, root = _infer_file_module(norm_path)
        self._add_search_root(root)

        info = (mod, is_pkg)
        self._file_module_cache[norm_path] = info
        return info

    def get_file_module(self, fp: str) -> str | None:
        norm_path = self._tfc.normalize_path(fp)
        return self._get_file_module_info(norm_path)[0]

    def _find_module_file(self, module: str) -> _ModuleFile | None:
        if module in self._module_file_cache:
            return self._module_file_cache[module]

        parts = module.split('.')
        if not parts or any(not p for p in parts):
            self._module_file_cache[module] = None
            return None

        found: _ModuleFile | None = None
        for root in self._search_roots:
            pkg_init = os.path.join(root, *parts, '__init__.py')
            if os.path.isfile(pkg_init):
                found = _ModuleFile(
                    path=self._tfc.normalize_path(pkg_init),
                    is_package=True,
                    is_source=True,
                )
                break

            mod_py = os.path.join(root, *parts[:-1], f'{parts[-1]}.py')
            if os.path.isfile(mod_py):
                found = _ModuleFile(
                    path=self._tfc.normalize_path(mod_py),
                    is_package=False,
                    is_source=True,
                )
                break

            stem = os.path.join(root, *parts[:-1], parts[-1])
            for ext in _EXTENSION_SUFFIXES:
                ext_path = f'{stem}{ext}'
                if os.path.isfile(ext_path):
                    found = _ModuleFile(
                        path=self._tfc.normalize_path(ext_path),
                        is_package=False,
                        is_source=False,
                    )
                    break

            if found is not None:
                break

        self._module_file_cache[module] = found
        return found

    #

    def _parse_file(self, norm_path: str) -> _ParsedFile:
        if (cached := self._parsed_cache.get(norm_path)) is not None:
            return cached

        cur_mod, is_pkg = self._get_file_module_info(norm_path)
        tree = self._ast_cache.get_file_ast(norm_path)
        if not isinstance(tree, ast.Module):
            empty = _ParsedFile(
                file=norm_path,
                module=cur_mod,
                is_package=is_pkg,
                imports=(),
                bindings={},
            )
            self._parsed_cache[norm_path] = empty
            return empty

        lines = self._tfc.get_entry(norm_path).lines()
        imports: list[Import] = []
        bindings: dict[str, _Binding] = {}

        def line_for(lineno: int) -> str | None:
            if 1 <= lineno <= len(lines):
                return lines[lineno - 1]
            return None

        def handle_import(
                node: ast.Import | ast.ImportFrom,
                in_top: bool,
                in_tc: bool,
        ) -> None:
            is_lazy = bool(getattr(node, 'is_lazy', 0))

            if isinstance(node, ast.Import):
                for al in node.names:
                    lineno = al.lineno if al.lineno is not None else node.lineno
                    col_offset = al.col_offset if al.col_offset is not None else node.col_offset
                    imp = Import(
                        file=norm_path,
                        module=cur_mod,
                        kind='import',
                        target_module=al.name,
                        name=None,
                        asname=al.asname,
                        level=0,
                        raw_module=al.name,
                        is_lazy=is_lazy,
                        is_top_level=in_top,
                        in_type_checking=in_tc,
                        lineno=lineno,
                        col_offset=col_offset,
                        line=line_for(lineno),
                    )
                    imports.append(imp)

                    if in_top:
                        if al.asname is not None:
                            bindings[al.asname] = _Binding(kind='module', module=al.name)
                        else:
                            top = al.name.split('.')[0]
                            bindings[top] = _Binding(kind='module', module=top)

            else:
                tgt_mod = _resolve_relative_module(cur_mod, is_pkg, node.level, node.module)

                for al in node.names:
                    lineno = al.lineno if al.lineno is not None else node.lineno
                    col_offset = al.col_offset if al.col_offset is not None else node.col_offset
                    imp = Import(
                        file=norm_path,
                        module=cur_mod,
                        kind='from',
                        target_module=tgt_mod,
                        name=al.name,
                        asname=al.asname,
                        level=node.level,
                        raw_module=node.module,
                        is_lazy=is_lazy,
                        is_top_level=in_top,
                        in_type_checking=in_tc,
                        lineno=lineno,
                        col_offset=col_offset,
                        line=line_for(lineno),
                    )
                    imports.append(imp)

                    if in_top and al.name != '*':
                        bound = al.asname or al.name
                        if (
                                tgt_mod is not None and
                                self._find_module_file(f'{tgt_mod}.{al.name}') is not None
                        ):
                            bindings[bound] = _Binding(kind='module', module=f'{tgt_mod}.{al.name}')
                        else:
                            bindings[bound] = _Binding(kind='attr', module=tgt_mod, attr=al.name)

        def walk_stmts(
                stmts: ta.Sequence[ast.stmt],
                in_top: bool,
                in_tc: bool,
        ) -> None:
            for st in stmts:
                if isinstance(st, (ast.Import, ast.ImportFrom)):
                    handle_import(st, in_top, in_tc)

                elif isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    if in_top:
                        bindings[st.name] = _Binding(kind='local')
                    walk_stmts(st.body, False, in_tc)

                elif isinstance(st, ast.If):
                    if in_top and _is_main_guard(st):
                        walk_stmts(st.body, False, in_tc)
                        walk_stmts(st.orelse, in_top, in_tc)
                    else:
                        body_tc = in_tc or _is_type_checking_guard(st)
                        walk_stmts(st.body, in_top, body_tc)
                        walk_stmts(st.orelse, in_top, in_tc)

                elif isinstance(st, (ast.Try, ast.TryStar)):
                    walk_stmts(st.body, in_top, in_tc)
                    for h in st.handlers:
                        if in_top and h.name is not None:
                            bindings[h.name] = _Binding(kind='local')
                        walk_stmts(h.body, in_top, in_tc)
                    walk_stmts(st.orelse, in_top, in_tc)
                    walk_stmts(st.finalbody, in_top, in_tc)

                elif isinstance(st, (ast.With, ast.AsyncWith)):
                    if in_top:
                        for item in st.items:
                            if item.optional_vars is not None:
                                for n in _iter_target_names(item.optional_vars):
                                    bindings[n] = _Binding(kind='local')
                    walk_stmts(st.body, in_top, in_tc)

                elif isinstance(st, (ast.For, ast.AsyncFor)):
                    if in_top:
                        for n in _iter_target_names(st.target):
                            bindings[n] = _Binding(kind='local')
                    walk_stmts(st.body, in_top, in_tc)
                    walk_stmts(st.orelse, in_top, in_tc)

                elif isinstance(st, ast.While):
                    walk_stmts(st.body, in_top, in_tc)
                    walk_stmts(st.orelse, in_top, in_tc)

                elif isinstance(st, ast.Match):
                    for case in st.cases:
                        walk_stmts(case.body, in_top, in_tc)

                elif isinstance(st, ast.Assign):
                    if in_top:
                        for t in st.targets:
                            for n in _iter_target_names(t):
                                bindings[n] = _Binding(kind='local')

                elif isinstance(st, ast.AnnAssign):
                    if in_top and st.value is not None:
                        for n in _iter_target_names(st.target):
                            bindings[n] = _Binding(kind='local')

                elif isinstance(st, ast.TypeAlias):
                    if in_top:
                        bindings[st.name.id] = _Binding(kind='local')

                else:
                    for sub in ast.walk(st):
                        if isinstance(sub, (ast.Import, ast.ImportFrom)):
                            handle_import(sub, False, in_tc)

        walk_stmts(tree.body, True, False)

        parsed = _ParsedFile(
            file=norm_path,
            module=cur_mod,
            is_package=is_pkg,
            imports=tuple(imports),
            bindings=bindings,
        )
        self._parsed_cache[norm_path] = parsed
        return parsed

    def get_file_imports(self, fp: str) -> ta.Sequence[Import]:
        norm_path = self._tfc.normalize_path(fp)
        return self._parse_file(norm_path).imports

    #

    def _resolve_symbol(
            self,
            module: str,
            attr: str,
    ) -> tuple[tuple[SymbolRef, ...], ResolutionKind]:
        cache_key = (module, attr)
        if (cached := self._symbol_cache.get(cache_key)) is not None:
            return cached

        chain: list[SymbolRef] = []
        seen: set[tuple[str, str]] = set()
        cur_mod = module
        cur_attr = attr
        kind: ResolutionKind

        while True:
            if (cur_mod, cur_attr) in seen:
                mod_file = self._find_module_file(cur_mod)
                chain.append(SymbolRef(
                    module=cur_mod,
                    attr=cur_attr,
                    file=mod_file.path if mod_file is not None else None,
                    is_package=mod_file.is_package if mod_file is not None else False,
                ))
                kind = 'cycle'
                break

            seen.add((cur_mod, cur_attr))

            mod_file = self._find_module_file(cur_mod)
            if mod_file is None or not mod_file.is_source:
                chain.append(SymbolRef(
                    module=cur_mod,
                    attr=cur_attr,
                    file=mod_file.path if mod_file is not None else None,
                    is_package=mod_file.is_package if mod_file is not None else False,
                ))
                kind = 'external'
                break

            parsed = self._parse_file(mod_file.path)
            binding = parsed.bindings.get(cur_attr)

            if binding is None:
                if mod_file.is_package:
                    sub_mod = f'{cur_mod}.{cur_attr}'
                    if (sub_file := self._find_module_file(sub_mod)) is not None:
                        chain.append(SymbolRef(
                            module=sub_mod,
                            attr=None,
                            file=sub_file.path,
                            is_package=sub_file.is_package,
                        ))
                        kind = 'module'
                        break

                if (
                        cur_attr in _MODULE_DUNDERS or
                        (mod_file.is_package and cur_attr in _PACKAGE_DUNDERS)
                ):
                    chain.append(SymbolRef(
                        module=cur_mod,
                        attr=cur_attr,
                        file=mod_file.path,
                        is_package=mod_file.is_package,
                    ))
                    kind = 'defined'
                    break

                chain.append(SymbolRef(
                    module=cur_mod,
                    attr=cur_attr,
                    file=mod_file.path,
                    is_package=mod_file.is_package,
                ))
                kind = 'unresolved'
                break

            if binding.kind == 'local':
                chain.append(SymbolRef(
                    module=cur_mod,
                    attr=cur_attr,
                    file=mod_file.path,
                    is_package=mod_file.is_package,
                ))
                kind = 'defined'
                break

            if binding.kind == 'module':
                tgt_mod = check.not_none(binding.module)
                tgt_file = self._find_module_file(tgt_mod)

                if mod_file.is_package and tgt_mod == f'{cur_mod}.{cur_attr}':
                    chain.append(SymbolRef(
                        module=tgt_mod,
                        attr=None,
                        file=tgt_file.path if tgt_file is not None else None,
                        is_package=tgt_file.is_package if tgt_file is not None else False,
                    ))
                    kind = 'module' if tgt_file is not None else 'external'
                    break

                chain.append(SymbolRef(
                    module=cur_mod,
                    attr=cur_attr,
                    file=mod_file.path,
                    is_package=mod_file.is_package,
                ))
                chain.append(SymbolRef(
                    module=tgt_mod,
                    attr=None,
                    file=tgt_file.path if tgt_file is not None else None,
                    is_package=tgt_file.is_package if tgt_file is not None else False,
                ))
                kind = 'module' if tgt_file is not None else 'external'
                break

            chain.append(SymbolRef(
                module=cur_mod,
                attr=cur_attr,
                file=mod_file.path,
                is_package=mod_file.is_package,
            ))

            if binding.module is None or binding.attr is None:
                kind = 'unresolved'
                break

            cur_mod = binding.module
            cur_attr = binding.attr

        res = (tuple(chain), kind)
        self._symbol_cache[cache_key] = res
        return res

    def resolve_import(self, imp: Import) -> ResolvedImport:
        if (cached := self._resolve_cache.get(imp)) is not None:
            return cached

        res: ResolvedImport
        if imp.kind == 'import':
            tgt_mod = check.not_none(imp.target_module)
            mod_file = self._find_module_file(tgt_mod)
            res = ResolvedImport(
                imp=imp,
                chain=(
                    SymbolRef(
                        module=tgt_mod,
                        attr=None,
                        file=mod_file.path if mod_file is not None else None,
                        is_package=mod_file.is_package if mod_file is not None else False,
                    ),
                ),
                kind='module' if mod_file is not None else 'external',
            )

        elif imp.target_module is None or imp.name is None:
            res = ResolvedImport(
                imp=imp,
                chain=(),
                kind='unresolved',
            )

        elif imp.name == '*':
            mod_file = self._find_module_file(imp.target_module)
            res = ResolvedImport(
                imp=imp,
                chain=(
                    SymbolRef(
                        module=imp.target_module,
                        attr='*',
                        file=mod_file.path if mod_file is not None else None,
                        is_package=mod_file.is_package if mod_file is not None else False,
                    ),
                ),
                kind='star',
            )

        else:
            chain, kind = self._resolve_symbol(imp.target_module, imp.name)
            res = ResolvedImport(
                imp=imp,
                chain=chain,
                kind=kind,
            )

        self._resolve_cache[imp] = res
        return res

    def analyze_file(self, fp: str) -> ta.Sequence[ResolvedImport]:
        return tuple(self.resolve_import(imp) for imp in self.get_file_imports(fp))

    #

    def _classify_module(self, name: str) -> ModuleClass:
        try:
            spec = importlib.util.find_spec(name)
        except (ImportError, ValueError):
            return 'bad'

        if not isinstance(spec, importlib.machinery.ModuleSpec) or not spec.origin:
            return 'bad'

        if name in self._config.builtin_module_names:
            return 'builtin'

        return 'dep'

    def classify_module(self, name: str) -> ModuleClass:
        if (cached := self._module_class_cache.get(name)) is not None:
            return cached

        ret = self._classify_module(name)
        self._module_class_cache[name] = ret
        return ret

    def get_import_deps(self, imports: ta.Iterable[Import]) -> set[str]:
        deps: set[str] = set()
        for imp in imports:
            if imp.target_module is None:
                deps.add(imp.raw_module or '.')
                continue

            top = imp.target_module.split('.')[0]
            if top in sys.builtin_module_names:
                continue

            if self.classify_module(top) != 'builtin':
                deps.add(top)

        return deps
