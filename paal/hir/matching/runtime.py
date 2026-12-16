"""
Runtime materializer and `CompiledMatcher` for compiled decision trees.

Materializes generated Python into a `sys.modules`-registered `types.ModuleType` (enabling `DepSet` watched globals,
`[FL]` frameless entries, and inline handler splicing under HIR self-acceleration), with a clean `PrebuiltLoader`
hook ready for future build-time AOT `.py`/`.pyc` modules.
"""
import abc
import sys
import threading
import types
import typing as ta

from ...clean import is_scratch_thread
from ...utils import dataclasses as dc
from ...utils.abstract import Abstract
from .codegen import CompiledSource
from .codegen import _sanitize_ident
from .codegen import generate_source
from .rules import RuleSet
from .tree import compile_ruleset


CtxT = ta.TypeVar('CtxT')
ResT = ta.TypeVar('ResT')


##


class PrebuiltLoader(Abstract):
    """
    Optional hook for loading a prebuilt AOT `.py`/`.pyc` matcher module before falling back to runtime `exec`.

    A returned module must expose `FINGERPRINT: str`, `DISPATCH: Mapping[type, Callable]`, and `FALLBACK`.
    """

    @abc.abstractmethod
    def try_load(self, name: str, fingerprint: str) -> types.ModuleType | None:
        raise NotImplementedError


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
    """

    name: str
    fingerprint: str
    table: ta.Mapping[type, ta.Callable[..., ResT | None]]
    fallback: ta.Callable[..., ResT | None] | None
    source: CompiledSource
    module: types.ModuleType
    stats: MatcherStats | None = None
    prebuilt: bool = False

    def match(self, ctx: CtxT, node: ta.Any) -> ResT | None:
        fn = self.table.get(type(node))
        if fn is not None:
            return fn(ctx, node)
        fb = self.fallback
        if fb is not None:
            return fb(ctx, node)
        return None

    def match_stateless(self, node: ta.Any) -> ResT | None:
        fn = self.table.get(type(node))
        if fn is not None:
            return fn(node)
        fb = self.fallback
        if fb is not None:
            return fb(node)
        return None

    def dispatch_for(self, cls: type) -> ta.Callable[..., ResT | None] | None:
        return self.table.get(cls)

    def render_aot_module(self) -> str:
        return self.source.render_aot_module()


# Runtime module cache & materializer


_MOD_LOCK = threading.Lock()
_MOD_CACHE: dict[str, types.ModuleType] = {}
_TRACE_SEQ = 0


def _ensure_gen_parent_pkg() -> None:
    pkg_name = f'{__package__}._gen'
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__package__ = pkg_name
        pkg.__path__ = []
        sys.modules[pkg_name] = pkg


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
        safe = _sanitize_ident(source.name or 'rules')
        mod_name = f'{__package__}._gen._scratch_{safe}_{source.fingerprint[:12]}'
        mod = types.ModuleType(mod_name)
        mod.__package__ = f'{__package__}._gen'
        ns = mod.__dict__
        for b in source.bindings:
            ns[b.sym] = b.value
        if trace_arrays is not None:
            ns['_trace_attempts'] = trace_arrays[0]
            ns['_trace_hits'] = trace_arrays[1]

        if source.module_source:
            code = compile(source.module_source, f'<paal.matching:{safe}>', 'exec')
            exec(code, ns)  # noqa: S102

        table_d: dict[type, ta.Callable[..., ta.Any]] = {}
        for spec in source.root_specs:
            if spec.direct_sym is not None:
                table_d[spec.root_cls] = ns[spec.direct_sym]
            else:
                table_d[spec.root_cls] = ns[spec.fn_name]

        ns['FINGERPRINT'] = source.fingerprint
        ns['DISPATCH'] = frozendict(table_d)
        ns['FALLBACK'] = ns[source.fallback_fn_name] if source.fallback_fn_name is not None else None
        return mod

    with _MOD_LOCK:
        if trace_arrays is None:
            cached = _MOD_CACHE.get(source.fingerprint)
            if cached is not None:
                return cached

        _ensure_gen_parent_pkg()
        safe = _sanitize_ident(source.name or 'rules')
        if trace_arrays is not None:
            _TRACE_SEQ += 1
            mod_name = f'{__package__}._gen.{safe}_{source.fingerprint[:12]}_t{_TRACE_SEQ}'
        else:
            mod_name = f'{__package__}._gen.{safe}_{source.fingerprint[:12]}'

        mod = types.ModuleType(mod_name)
        mod.__package__ = f'{__package__}._gen'
        ns = mod.__dict__
        for b in source.bindings:
            ns[b.sym] = b.value
        if trace_arrays is not None:
            ns['_trace_attempts'] = trace_arrays[0]
            ns['_trace_hits'] = trace_arrays[1]

        if source.module_source:
            code = compile(source.module_source, f'<paal.matching:{safe}>', 'exec')
            exec(code, ns)  # noqa: S102

        table_d = {}
        for spec in source.root_specs:
            if spec.direct_sym is not None:
                table_d[spec.root_cls] = ns[spec.direct_sym]
            else:
                table_d[spec.root_cls] = ns[spec.fn_name]

        ns['FINGERPRINT'] = source.fingerprint
        ns['DISPATCH'] = frozendict(table_d)
        ns['FALLBACK'] = ns[source.fallback_fn_name] if source.fallback_fn_name is not None else None

        # Register in sys.modules so HIR watches globals via DepSet and compiles `[FL]` frameless entries.
        if trace_arrays is None:
            sys.modules[mod_name] = mod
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

    If `prebuilt` is supplied and returns a module matching the ruleset's `fingerprint` (when `trace=False`),
    uses that module directly without runtime codegen execution.
    """

    tree = compile_ruleset(ruleset)
    source = generate_source(tree, trace=trace)

    if not trace and prebuilt is not None:
        loaded = prebuilt.try_load(source.name, source.fingerprint)
        if loaded is not None and getattr(loaded, 'FINGERPRINT', None) == source.fingerprint:
            return CompiledMatcher(
                name=source.name,
                fingerprint=source.fingerprint,
                table=loaded.__dict__['DISPATCH'],
                fallback=loaded.__dict__.get('FALLBACK'),
                source=source,
                module=loaded,
                stats=None,
                prebuilt=True,
            )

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
        source=source,
        module=mod,
        stats=stats,
        prebuilt=False,
    )
