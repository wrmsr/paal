# ruff: noqa: S101
"""
Zero-mock declarative harness for the HIR Optimization Garden.

Every garden case compiles real Python code end-to-end through Tier 1 -> Tier 2 HIR and checks:
1. HIR graph guarantees (required ops, forbidden ops, per-op upper bounds, optional custom predicate),
2. Optional entry-tier guarantees (frameless `[FL]`, unboxed `[UB]`),
3. Zero hot-path deopts on typical inputs once compiled,
4. Full interpreter parity, forced-leave/forced-side/observed/first-tier equivalence, and `--hir-refs` refcount safety
   via `paal.hir.testing.check`.
"""
import re
import typing as ta

from .... import _rt
from .... import get_compiled_metadata
from ...testing import Args
from ...testing import check
from ...testing import drive
from ...testing import graph_of
from ...testing import hir_session


##


def _op_token_re(op_name: str) -> re.Pattern[str]:
    return re.compile(rf'(?<![A-Za-z0-9_]){re.escape(op_name)}(?![A-Za-z0-9_])')


def count_op(graph_text: str, op_name: str) -> int:
    """Count occurrences of HIR op mnemonic `op_name` (whole-token match, ignoring block headers and state suffixes)."""

    pat = _op_token_re(op_name)
    total = 0
    for line in graph_text.splitlines():
        if not line or not line.startswith('  '):
            continue
        s = line.lstrip()
        if s.startswith('phi ') or ' = phi ' in s:
            continue
        # Strip trailing `  @offset[...]` frame-state annotation so function/class names in states don't false-match.
        head = s.split('  @', 1)[0]
        if ' ' in op_name:
            if op_name in head:
                total += 1
        elif pat.search(head):
            total += 1
    return total


def block_sections(graph_text: str) -> dict[str, str]:
    """Split formatted HIR graph text into `{block_label: block_body}`."""

    out: dict[str, list[str]] = {}
    cur: str | None = None
    for line in graph_text.splitlines():
        if line and not line.startswith(' ') and ':' in line and not line.startswith('function '):
            cur = line.split(':', 1)[0]
            out[cur] = [line]
        elif cur is not None:
            out[cur].append(line)
    return {k: '\n'.join(v) for k, v in out.items()}


def assert_garden(
        fn: ta.Callable[..., ta.Any],
        typical: ta.Sequence[Args],
        others: ta.Sequence[Args] = (),
        *,
        require_ops: ta.Sequence[str] = (),
        forbid_ops: ta.Sequence[str] = (),
        max_ops: ta.Mapping[str, int] | None = None,
        require_frameless: bool = False,
        require_unboxed: bool = False,
        zero_deopts: bool = True,
        check_graph: ta.Callable[[str], None] | None = None,
        check_parity: bool = True,
        leaves: bool = True,
        direct_entries: bool = True,
        memory_model: ta.Literal['strict', 'relaxed'] | None = None,
        subject: ta.Callable[..., ta.Any] | None = None,
) -> str:
    """Compile `fn` end-to-end, assert its Tier-2 HIR graph & entry tier, then run full parity + refcount checks."""

    target = subject if subject is not None else fn
    name = getattr(target, '__name__', repr(target))

    with hir_session(threshold=2, direct_entries=direct_entries, memory_model=memory_model):
        md = drive(fn, typical, until=target)
        g = graph_of(target)

        for op_name in require_ops:
            assert count_op(g, op_name) >= 1, f'{name}: expected {op_name!r} in HIR:\n{g}'

        for op_name in forbid_ops:
            assert count_op(g, op_name) == 0, f'{name}: unexpected {op_name!r} in HIR:\n{g}'

        if max_ops:
            for op_name, limit in max_ops.items():
                got = count_op(g, op_name)
                assert got <= limit, f'{name}: expected at most {limit}x {op_name!r}, got {got} in HIR:\n{g}'

        if check_graph is not None:
            check_graph(g)

        md = get_compiled_metadata(target) or md
        if require_frameless:
            assert md.get('frameless_offset') is not None, f'{name}: expected frameless entry, md={md}\n{g}'

        if require_unboxed:
            assert md.get('unboxed_sig', 0) != 0, f'{name}: expected unboxed entry, md={md}\n{g}'

        if zero_deopts:
            d0 = _rt.get_code_state(target.__code__)['deopts']
            for _ in range(5):
                for a in typical:
                    fn(*(a() if callable(a) else a))
            d1 = _rt.get_code_state(target.__code__)['deopts']
            assert d1 == d0, f'{name}: hot-path deopts ({d0} -> {d1}) on typical inputs\n{g}'

    if check_parity:
        check(fn, typical, others, leaves=leaves, subject=subject)

    return g
