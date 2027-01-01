"""
Runtime materializer, `CompiledMatcher`, and lazy pre-compile pregen loader (`ModulePrebuiltLoader`, `define_matcher`).

Checks `PrebuiltLoader` using the pre-compile SHA-256 `ruleset_key` BEFORE calling `compile_ruleset()` or
`generate_source()`. On cache miss (or when tracing), materializes generated Python into a `types.ModuleType` via
`paal.utils.pygen.runtime.exec_module` (with `ephemeral=is_scratch_thread()` to preserve `paal.clean` zero-leak
invariants).
"""
import abc
import importlib
import threading
import types
import typing as ta

from ...utils import dataclasses as dc
from ...utils.abstract import Abstract
from ...utils.cached import locked_cached_nullary
from ...utils.pygen import UncacheableKeyError
from ...utils.pygen import exec_module
from ...utils.pygen import sanitize_ident
from ...workers.threads import is_scratch_thread
from .keys import matcher_implementation_key
from .keys import ruleset_key
from .rules import DispatchBy
from .rules import RuleSet


if ta.TYPE_CHECKING:
    from .codegen import CompiledSource
    from .tree import CompiledRuleTree


def compile_ruleset(ruleset: RuleSet[ta.Any, ta.Any]) -> CompiledRuleTree:
    from .tree import compile_ruleset as _compile_ruleset
    return _compile_ruleset(ruleset)


def generate_source(
        tree: CompiledRuleTree,
        *,
        trace: bool = False,
        fingerprint: str | None = None,
) -> CompiledSource:
    from .codegen import generate_source as _generate_source
    return _generate_source(tree, trace=trace, fingerprint=fingerprint)


CtxT = ta.TypeVar('CtxT')
ResT = ta.TypeVar('ResT')


##


MATCHER_DEF_ATTR = '__paal_matcher_def__'


class PrebuiltLoader(Abstract):
    """
    Hook for loading a prebuilt pregen `.py`/`.pyc` matcher module BEFORE compiling the decision tree or source.

    A returned module must expose `FINGERPRINT: str`, `DISPATCH: Mapping[type, Callable]`, and `FALLBACK`, and
    (if present) `IMPLEMENTATION_KEY: str`.
    """

    @abc.abstractmethod
    def try_load(self, name: str, fingerprint: str) -> types.ModuleType | None:
        raise NotImplementedError


def sibling_pregen_module_name(owner_module: str) -> str:
    """Compute default sibling pregen module name: `pkg.foo` -> `pkg._matchers_foo`."""

    pkg, dot, base = owner_module.rpartition('.')
    pregen_base = f'_matchers_{base}'
    return f'{pkg}{dot}{pregen_base}' if dot else pregen_base


@ta.final
class ModulePrebuiltLoader(PrebuiltLoader):
    """Loads a prebuilt sibling `_matchers_<mod>.py` pregen module by dotted import name."""

    def __init__(self, module_name: str) -> None:
        super().__init__()

        self._module_name = module_name

    @property
    def module_name(self) -> str:
        return self._module_name

    def try_load(self, name: str, fingerprint: str) -> types.ModuleType | None:
        try:
            mod = importlib.import_module(self._module_name)
        except ModuleNotFoundError as e:
            if e.name == self._module_name:
                return None
            raise

        if getattr(mod, 'IMPLEMENTATION_KEY', None) != matcher_implementation_key():
            return None
        if getattr(mod, 'FINGERPRINT', None) != fingerprint:
            return None
        if (mname := getattr(mod, 'MATCHER_NAME', None)) is not None and mname != name:
            return None
        return mod


@dc.dataclass(frozen=True, slots=True)
class MatcherDefinition:
    """Declarative pregen registration metadata attached by `define_matcher(...)`."""

    rules_fn: ta.Callable[[], RuleSet[ta.Any, ta.Any]]
    owner_module: str
    pregen_module: str


def define_matcher(
        rules_fn: ta.Callable[[], RuleSet[CtxT, ResT]],
        *,
        module: str,
        pregen_module: str | None = None,
) -> ta.Callable[[], CompiledMatcher[CtxT, ResT]]:
    """
    Declare a lazy, thread-safe, pregen-enabled compiled matcher factory for a production `RuleSet`.

    Looks up the prebuilt sibling `_matchers_<module>.py` BEFORE compiling the decision tree or generating Python
    source; transparently falls back to runtime compilation when the pregen file is absent or stale.
    """

    target_mod = pregen_module or sibling_pregen_module_name(module)
    loader = ModulePrebuiltLoader(target_mod)

    @locked_cached_nullary
    def _get_matcher() -> CompiledMatcher[CtxT, ResT]:
        return compile_matcher(rules_fn(), prebuilt=loader)

    setattr(
        _get_matcher,
        MATCHER_DEF_ATTR,
        MatcherDefinition(
            rules_fn=rules_fn,
            owner_module=module,
            pregen_module=target_mod,
        ),
    )
    return _get_matcher


##


@dc.dataclass(frozen=True, slots=True)
class RuleStat:
    name: str
    attempts: int
    hits: int


@ta.final
class MatcherStats:
    """Mutable per-rule execution counters attached only when `compile_matcher(..., trace=True)` is requested."""

    def __init__(
            self,
            rule_names: tuple[str, ...],
            attempts: list[int],
            hits: list[int],
    ) -> None:
        super().__init__()

        self._rule_names = rule_names
        self._attempts = attempts
        self._hits = hits

    def snapshot(self) -> tuple[RuleStat, ...]:
        return tuple(
            RuleStat(name=n, attempts=a, hits=h)
            for n, a, h in zip(self._rule_names, self._attempts, self._hits)
        )

    def reset(self) -> None:
        for i in range(len(self._attempts)):
            self._attempts[i] = 0
            self._hits[i] = 0

    def total_attempts(self) -> int:
        return sum(self._attempts)

    def total_hits(self) -> int:
        return sum(self._hits)

    def format_report(self) -> str:
        lines = [f'{s.hits:7d} / {s.attempts:7d}  {s.name}' for s in self.snapshot() if s.attempts > 0]
        lines.append(f'{self.total_hits():7d} / {self.total_attempts():7d}  TOTAL')
        return '\n'.join(lines)


@ta.final
@dc.dataclass(frozen=True, slots=True)
class CompiledMatcher(ta.Generic[CtxT, ResT]):
    """
    Immutable, lock-free compiled rule matcher.

    `table` is a `frozendict[type, Callable]` so hot pass loops can hoist `dispatch = matcher.table` into a local
    and dispatch via `dispatch.get(type(op))` with zero synchronization and inline probe-0 lookup under HIR.

    When loaded from a prebuilt pregen module, `.source` is constructed lazily on first access so normal runtime imports
    never run `compile_ruleset()` or `generate_source()`.
    """

    name: str
    fingerprint: str
    table: ta.Mapping[ta.Any, ta.Callable[..., ResT | None]] = (
        dc.field() | dc.field_options(repr_fn='short')
    )
    fallback: ta.Callable[..., ResT | None] | None = dc.field() | dc.field_options(repr_fn='or_none')
    module: types.ModuleType
    stats: MatcherStats | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    prebuilt: bool = False
    dispatch_by: DispatchBy = 'type'
    _source: CompiledSource | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    _ruleset: RuleSet[CtxT, ResT] | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    @property
    def source(self) -> CompiledSource:
        if (src := self._source) is not None:
            return src
        if self._ruleset is None:
            raise RuntimeError(f'CompiledMatcher {self.name!r} has neither compiled source nor ruleset')
        src = generate_source(compile_ruleset(self._ruleset), fingerprint=self.fingerprint)
        object.__setattr__(self, '_source', src)
        return src

    def _extract_key(self, node: ta.Any) -> ta.Any:
        db = self.dispatch_by
        if db == 'type':
            return type(node)
        if db == 'value':
            return node
        if len(db) == 1:
            return getattr(node, db[0])
        v = node
        for attr in db:
            v = getattr(v, attr)
        return v

    def match(self, ctx: CtxT, node: ta.Any) -> ResT | None:
        key = type(node) if self.dispatch_by == 'type' else self._extract_key(node)
        try:
            fn = self.table.get(key)
        except TypeError:
            fn = None
        if fn is not None:
            return fn(ctx, node)
        fb = self.fallback
        if fb is not None:
            return fb(ctx, node)
        return None

    def match_key(self, ctx: CtxT, key: ta.Any, node: ta.Any) -> ResT | None:
        try:
            fn = self.table.get(key)
        except TypeError:
            fn = None
        if fn is not None:
            return fn(ctx, node)
        fb = self.fallback
        if fb is not None:
            return fb(ctx, node)
        return None

    def match_stateless(self, node: ta.Any) -> ResT | None:
        key = type(node) if self.dispatch_by == 'type' else self._extract_key(node)
        try:
            fn = self.table.get(key)
        except TypeError:
            fn = None
        if fn is not None:
            return fn(node)
        fb = self.fallback
        if fb is not None:
            return fb(node)
        return None

    def match_key_stateless(self, key: ta.Any, node: ta.Any) -> ResT | None:
        try:
            fn = self.table.get(key)
        except TypeError:
            fn = None
        if fn is not None:
            return fn(node)
        fb = self.fallback
        if fb is not None:
            return fb(node)
        return None

    def dispatch_for(self, key: ta.Any) -> ta.Callable[..., ResT | None] | None:
        try:
            return self.table.get(key)
        except TypeError:
            return None

    def render_pregen_module(self, *, target_module: str | None = None) -> str:
        return self.source.render_pregen_module(target_module=target_module)


##
# Runtime module cache & materializer


_MOD_LOCK = threading.Lock()
_MOD_CACHE: dict[str, types.ModuleType] = {}
_TRACE_SEQ = 0


def _build_module(
        mod_name: str,
        source: CompiledSource,
        *,
        ephemeral: bool,
        trace_arrays: tuple[list[int], list[int]] | None = None,
) -> types.ModuleType:
    safe = sanitize_ident(source.name or 'rules')
    init_ns: dict[str, ta.Any] = {b.sym: b.value for b in source.bindings}
    if trace_arrays is not None:
        init_ns['_trace_attempts'] = trace_arrays[0]
        init_ns['_trace_hits'] = trace_arrays[1]

    mod = exec_module(
        mod_name,
        source.module_source,
        package=f'{__package__}._gen',
        filename=f'<paal.matching:{safe}>',
        namespace=init_ns,
        ephemeral=ephemeral,
    )
    ns = mod.__dict__

    table_d: dict[ta.Any, ta.Callable[..., ta.Any]] = {}
    for spec in source.root_specs:
        if spec.direct_sym is not None:
            table_d[spec.root_key] = ns[spec.direct_sym]
        else:
            table_d[spec.root_key] = ns[spec.fn_name]

    ns['MATCHER_NAME'] = source.name
    ns['IMPLEMENTATION_KEY'] = matcher_implementation_key()
    ns['FINGERPRINT'] = source.fingerprint
    ns['DISPATCH_BY'] = source.dispatch_by
    ns['DISPATCH'] = frozendict(table_d)
    ns['FALLBACK'] = ns[source.fallback_fn_name] if source.fallback_fn_name is not None else None
    return mod


def _materialize_module(
        source: CompiledSource,
        *,
        trace_arrays: tuple[list[int], list[int]] | None = None,
) -> types.ModuleType:
    global _TRACE_SEQ

    if trace_arrays is None:
        with _MOD_LOCK:
            cached = _MOD_CACHE.get(source.fingerprint)
            if cached is not None:
                return cached

    # Never pin GC-tracked module/function objects allocated on an ephemeral `paal-scratch` thread in global
    # `sys.modules` or `_MOD_CACHE` (preserves zero surviving scratch objects per `paal.clean`).
    if is_scratch_thread():
        safe = sanitize_ident(source.name or 'rules')
        mod_name = f'{__package__}._gen._scratch_{safe}_{source.fingerprint[:12]}'
        return _build_module(mod_name, source, ephemeral=True, trace_arrays=trace_arrays)

    with _MOD_LOCK:
        if trace_arrays is None:
            cached = _MOD_CACHE.get(source.fingerprint)
            if cached is not None:
                return cached

        safe = sanitize_ident(source.name or 'rules')
        if trace_arrays is not None:
            _TRACE_SEQ += 1
            mod_name = f'{__package__}._gen.{safe}_{source.fingerprint[:12]}_t{_TRACE_SEQ}'
            return _build_module(mod_name, source, ephemeral=True, trace_arrays=trace_arrays)

        mod_name = f'{__package__}._gen.{safe}_{source.fingerprint[:12]}'
        mod = _build_module(mod_name, source, ephemeral=False, trace_arrays=None)
        _MOD_CACHE[source.fingerprint] = mod
        return mod


def compile_matcher(
        ruleset: RuleSet[CtxT, ResT],
        *,
        trace: bool = False,
        prebuilt: PrebuiltLoader | None = None,
) -> CompiledMatcher[CtxT, ResT]:
    """
    Compile an immutable `RuleSet` into a `CompiledMatcher`.

    When `prebuilt` is supplied and `trace=False`, computes the pre-compile SHA-256 `ruleset_key` and checks `prebuilt`
    BEFORE running `compile_ruleset()` or `generate_source()`.
    """

    pre_key: str | None = None
    try:
        pre_key = ruleset_key(ruleset, trace=trace)
    except UncacheableKeyError:
        pre_key = None

    if not trace and prebuilt is not None and pre_key is not None:
        loaded = prebuilt.try_load(ruleset.name, pre_key)
        if loaded is not None:
            impl = getattr(loaded, 'IMPLEMENTATION_KEY', None)
            impl_ok = impl is None or impl == matcher_implementation_key()
            db_ok = getattr(loaded, 'DISPATCH_BY', 'type') == ruleset.dispatch_by
            if impl_ok and db_ok and getattr(loaded, 'FINGERPRINT', None) == pre_key:
                return CompiledMatcher(
                    name=ruleset.name,
                    fingerprint=pre_key,
                    table=loaded.__dict__['DISPATCH'],
                    fallback=loaded.__dict__.get('FALLBACK'),
                    module=loaded,
                    stats=None,
                    prebuilt=True,
                    dispatch_by=ruleset.dispatch_by,
                    _source=None,
                    _ruleset=ruleset,
                )

    tree = compile_ruleset(ruleset)
    source = generate_source(tree, trace=trace, fingerprint=pre_key)

    stats: MatcherStats | None = None
    trace_arrays: tuple[list[int], list[int]] | None = None
    if trace:
        n_rules = len(source.rule_names)
        attempts = [0] * n_rules
        hits = [0] * n_rules
        trace_arrays = (attempts, hits)
        stats = MatcherStats(source.rule_names, attempts, hits)

    mod = _materialize_module(source, trace_arrays=trace_arrays)
    return CompiledMatcher(
        name=source.name,
        fingerprint=source.fingerprint,
        table=mod.__dict__['DISPATCH'],
        fallback=mod.__dict__.get('FALLBACK'),
        module=mod,
        stats=stats,
        prebuilt=False,
        dispatch_by=ruleset.dispatch_by,
        _source=source,
        _ruleset=ruleset,
    )
