"""
PAAL-native JIT runtime introspection for fuzzing guidance.

Extracts exit/deopt density, per-site storm counts, tier transitions, retired compile counts, despecialized/spliced/
big-int site counts, `observed`/`held_back` flags, deopt-table sizes, and executable code-arena reclamation deltas
through PAAL's public runtime APIs. Rewards mutations that provoke JIT instability, deopt storms, and tier churn.
"""
import dataclasses as dc
import math
import types
import typing as ta


##


@dc.dataclass(frozen=True, slots=True)
class ArenaSnapshot:
    reclaimed: int = 0
    evictions: int = 0
    retired_pending: int = 0
    active_bytes: int = 0


@dc.dataclass(frozen=True, slots=True)
class IntrospectionSample:
    """PAAL-native JIT stability and specialization telemetry extracted from one case execution."""

    total_deopts: int = 0
    distinct_deopt_sites: int = 0
    max_site_deopts: int = 0
    retired_compiles: int = 0
    despecialized_sites: int = 0
    reprofilable_sites: int = 0
    spliced_sites: int = 0
    big_int_sites: int = 0
    observed_count: int = 0
    held_back_count: int = 0
    deopt_bytes: int = 0
    arena_reclaimed_delta: int = 0
    arena_evictions_delta: int = 0
    instability_score: float = 0.0

    def to_dict(self) -> dict[str, ta.Any]:
        return dc.asdict(self)

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> IntrospectionSample:
        return cls(
            total_deopts=int(data.get('total_deopts', 0)),
            distinct_deopt_sites=int(data.get('distinct_deopt_sites', 0)),
            max_site_deopts=int(data.get('max_site_deopts', 0)),
            retired_compiles=int(data.get('retired_compiles', 0)),
            despecialized_sites=int(data.get('despecialized_sites', 0)),
            reprofilable_sites=int(data.get('reprofilable_sites', 0)),
            spliced_sites=int(data.get('spliced_sites', 0)),
            big_int_sites=int(data.get('big_int_sites', 0)),
            observed_count=int(data.get('observed_count', 0)),
            held_back_count=int(data.get('held_back_count', 0)),
            deopt_bytes=int(data.get('deopt_bytes', 0)),
            arena_reclaimed_delta=int(data.get('arena_reclaimed_delta', 0)),
            arena_evictions_delta=int(data.get('arena_evictions_delta', 0)),
            instability_score=float(data.get('instability_score', 0.0)),
        )


def snapshot_arena() -> ArenaSnapshot:
    """Capture current code-arena reclamation counters fail-soft."""

    try:
        from ... import code_arena_stats

        st = code_arena_stats()
        reclaim = st.get('reclaim') or {}
        budget = st.get('budget') or {}
        pools = st.get('pools') or {}
        active = 0
        if isinstance(pools, ta.Mapping):
            for pinfo in pools.values():
                if isinstance(pinfo, ta.Mapping):
                    active += int(pinfo.get('active_bytes', 0) or 0)
        return ArenaSnapshot(
            reclaimed=int(reclaim.get('reclaimed', 0) or 0),
            evictions=int(budget.get('evictions', 0) or 0),
            retired_pending=int(reclaim.get('pending', 0) or 0),
            active_bytes=active,
        )
    except Exception:  # noqa: BLE001
        return ArenaSnapshot()


def compute_instability_score(
        *,
        total_deopts: int,
        distinct_deopt_sites: int,
        max_site_deopts: int,
        retired_compiles: int,
        despecialized_sites: int,
        reprofilable_sites: int,
        big_int_sites: int,
        observed_count: int,
        held_back_count: int,
        arena_reclaimed_delta: int,
        arena_evictions_delta: int,
) -> float:
    """
    Compute a bounded scalar score rewarding mutations that provoke interesting JIT transitions:
    deopt density, distinct exit sites, storm-adjacent hot sites, recompiles/retirements,
    despecialization, observed-frame fallback, big-int promotion, and code reclamation/eviction.
    """

    score = 0.0
    if total_deopts > 0:
        score += min(4.0, math.log1p(total_deopts) * 0.75)
    if distinct_deopt_sites > 0:
        score += min(4.0, distinct_deopt_sites * 0.5)
    if max_site_deopts >= 4:
        score += min(3.0, math.log1p(max_site_deopts) * 0.6)
    if retired_compiles > 0:
        score += min(4.0, retired_compiles * 0.6)
    if despecialized_sites > 0:
        score += min(4.0, despecialized_sites * 1.2)
    if reprofilable_sites > 0:
        score += min(2.0, reprofilable_sites * 0.4)
    if big_int_sites > 0:
        score += min(2.0, big_int_sites * 0.6)
    if observed_count > 0:
        score += min(3.0, observed_count * 1.5)
    if held_back_count > 0:
        score += min(2.0, held_back_count * 0.5)
    if arena_reclaimed_delta > 0:
        score += min(2.0, math.log1p(arena_reclaimed_delta) * 0.5)
    if arena_evictions_delta > 0:
        score += min(3.0, math.log1p(arena_evictions_delta) * 0.8)
    return round(score, 3)


def collect_introspection(
        targets: ta.Sequence[ta.Any],
        *,
        arena_before: ArenaSnapshot | None = None,
) -> IntrospectionSample:
    """Inspect compiled target code objects via PAAL runtime APIs without disturbing user state."""

    try:
        from ... import get_code_state
        from ... import get_compiled_metadata
    except Exception:  # noqa: BLE001
        return IntrospectionSample()

    total_deopts = 0
    distinct_sites = 0
    max_site_deopts = 0
    retired_compiles = 0
    despecialized_sites = 0
    reprofilable_sites = 0
    spliced_sites = 0
    big_int_sites = 0
    observed_count = 0
    held_back_count = 0
    deopt_bytes = 0

    seen_codes: set[int] = set()
    for fn in targets:
        code = fn if isinstance(fn, types.CodeType) else getattr(fn, '__code__', None)
        if not isinstance(code, types.CodeType) or id(code) in seen_codes:
            continue
        seen_codes.add(id(code))

        try:
            st = get_code_state(code)
            if isinstance(st, ta.Mapping):
                total_deopts += int(st.get('deopts', 0) or 0)
                retired_compiles += int(st.get('retired', 0) or 0)
                deopt_bytes += int(st.get('deopt_bytes', 0) or 0)
                dsites = st.get('deopt_sites')
                if isinstance(dsites, ta.Mapping):
                    distinct_sites += len(dsites)
                    for cnt in dsites.values():
                        icnt = int(cnt or 0)
                        if icnt > max_site_deopts:
                            max_site_deopts = icnt
        except Exception:  # noqa: BLE001, S110
            pass

        try:
            md = get_compiled_metadata(code)
            if isinstance(md, ta.Mapping):
                desp = md.get('despecialized')
                if isinstance(desp, (tuple, list, set, frozenset)):
                    despecialized_sites += len(desp)
                reprof = md.get('reprofilable_sites')
                if isinstance(reprof, (tuple, list, set, frozenset)):
                    reprofilable_sites += len(reprof)
                spliced = md.get('spliced_sites')
                if isinstance(spliced, (tuple, list, set, frozenset)):
                    spliced_sites += len(spliced)
                bigs = md.get('big_int_sites')
                if isinstance(bigs, (tuple, list, set, frozenset)):
                    big_int_sites += len(bigs)
                if md.get('observed'):
                    observed_count += 1
                if md.get('held_back'):
                    held_back_count += 1
        except Exception:  # noqa: BLE001, S110
            pass

    arena_after = snapshot_arena()
    reclaimed_delta = max(0, arena_after.reclaimed - (arena_before.reclaimed if arena_before else 0))
    evictions_delta = max(0, arena_after.evictions - (arena_before.evictions if arena_before else 0))

    instability = compute_instability_score(
        total_deopts=total_deopts,
        distinct_deopt_sites=distinct_sites,
        max_site_deopts=max_site_deopts,
        retired_compiles=retired_compiles,
        despecialized_sites=despecialized_sites,
        reprofilable_sites=reprofilable_sites,
        big_int_sites=big_int_sites,
        observed_count=observed_count,
        held_back_count=held_back_count,
        arena_reclaimed_delta=reclaimed_delta,
        arena_evictions_delta=evictions_delta,
    )
    return IntrospectionSample(
        total_deopts=total_deopts,
        distinct_deopt_sites=distinct_sites,
        max_site_deopts=max_site_deopts,
        retired_compiles=retired_compiles,
        despecialized_sites=despecialized_sites,
        reprofilable_sites=reprofilable_sites,
        spliced_sites=spliced_sites,
        big_int_sites=big_int_sites,
        observed_count=observed_count,
        held_back_count=held_back_count,
        deopt_bytes=deopt_bytes,
        arena_reclaimed_delta=reclaimed_delta,
        arena_evictions_delta=evictions_delta,
        instability_score=instability,
    )
