"""
Per-function QBE analysis validity tracker (`Analyses`, docs/137 §8).

Owned locally by `Driver._compile_func_body` for the duration of a single function (never stored on `Context`), so
references are released immediately on completion, error, or cancellation.
"""
import typing as ta

from ..ir.check import check
from ..ir.types import TMP0
from ..ir.types import Fn
from . import cfg
from . import ssa


##


CFG = 1
DOM = 2
COUNTS = 4
LISTS = 8


def _snapshot_cfg(fn: Fn) -> tuple[ta.Any, ...]:
    blks: list[ta.Any] = []
    b = fn.start
    while b is not None:
        phis: list[tuple[int, tuple[int, ...], tuple[int, ...]]] = []
        p = b.phi
        while p is not None:
            phis.append((p.to, tuple(id(pb) for pb in p.blk), tuple(p.arg)))
            p = p.link
        blks.append((
            id(b),
            b.id,
            id(b.s1) if b.s1 is not None else 0,
            id(b.s2) if b.s2 is not None else 0,
            tuple(id(tb) for tb in b.targets) if b.targets is not None else (),
            tuple(id(pb) for pb in b.pred),
            tuple(phis),
        ))
        b = b.link
    rpo = tuple((id(rb), rb.id) for rb in fn.rpo[:fn.nblk])
    return (fn.nblk, tuple(blks), rpo)


def _snapshot_dom(fn: Fn) -> tuple[tuple[int, int, int, int], ...]:
    out: list[tuple[int, int, int, int]] = []
    b = fn.start
    while b is not None:
        out.append((
            id(b),
            id(b.idom) if b.idom is not None else 0,
            id(b.dom) if b.dom is not None else 0,
            id(b.dlink) if b.dlink is not None else 0,
        ))
        b = b.link
    return tuple(out)


def _snapshot_counts(fn: Fn) -> tuple[ta.Any, ...]:
    iids: list[tuple[int, ...]] = []
    b = fn.start
    while b is not None:
        iids.append(tuple(i.iid for i in b.ins))
        b = b.link
    tmps = tuple(
        (
            id(tm.def_) if tm.def_ is not None else 0,
            tm.bid,
            tm.ndef,
            tm.nuse,
            tm.cls,
            tm.phi,
            tm.width,
        )
        for tm in fn.tmp[TMP0:]
    )
    return (tuple(iids), tmps)


def _snapshot_use_lists(fn: Fn) -> tuple[ta.Any, ...]:
    counts = _snapshot_counts(fn)
    use_tag = fn.use_tag
    use_obj = fn.use_obj
    lists: list[tuple[tuple[int, int], ...]] = []
    for tm in fn.tmp[TMP0:]:
        if tm.nuse == 0:
            lists.append(())
        else:
            uoff = tm.use_off
            lists.append(tuple(
                (use_tag[k], id(use_obj[k]) if use_obj[k] is not None else 0)
                for k in range(uoff, uoff + tm.nuse)
            ))
    return (counts, tuple(lists))


class Analyses:
    """Explicit per-function validity bits for CFG, dominators, def-use counts, and flat use lists."""

    __slots__ = (
        'fn',
        'has_phi',
        'stats',
        'valid',
        'verify',
    )

    def __init__(
            self,
            fn: Fn,
            *,
            verify: bool = False,
            stats: dict[str, int] | None = None,
    ) -> None:
        super().__init__()

        self.fn = fn
        self.valid = 0
        self.has_phi = False
        self.verify = verify
        self.stats = stats

    def _bump(self, key: str) -> None:
        if self.stats is not None:
            self.stats[key] = self.stats.get(key, 0) + 1

    def invalidate_all(self) -> None:
        self.valid = 0

    def invalidate_cfg(self) -> None:
        self.valid = 0

    def invalidate_cfg_order(self) -> None:
        """
        Mark CFG traversal order (RPO / block IDs) stale after loop-weight changes (`fill_loop`) while preserving
        current edge/dominator validity until the next `ensure_cfg()` runs `fill_cfg`.
        """

        self.valid &= ~CFG

    def invalidate_uses(self) -> None:
        self.valid &= ~(COUNTS | LISTS)

    def invalidate_lists(self) -> None:
        self.valid &= ~LISTS

    def mark_cfg_valid(self) -> None:
        """Record that a pass internally rebuilt the CFG (`fill_cfg`), invalidating DOM and def-use facts."""

        self.valid = CFG

    def mark_dom_valid(self) -> None:
        """Record that a pass internally computed dominators (`fill_dom`) on the current valid CFG."""

        check(bool(self.valid & CFG))
        self.valid |= DOM

    def record_repair(self, name: str) -> None:
        self._bump(f'repaired:{name}')

    def ensure_cfg(self, point: str = '') -> None:
        if self.valid & CFG:
            self._bump(f'reused:cfg:{point}' if point else 'reused:cfg')
            if self.verify:
                before = _snapshot_cfg(self.fn)
                cfg.fill_cfg(self.fn)
                after = _snapshot_cfg(self.fn)
                check(before == after, f'Analyses CFG verification failed at {point!r}')
            return
        self._bump(f'rebuilt:cfg:{point}' if point else 'rebuilt:cfg')
        cfg.fill_cfg(self.fn)
        self.valid = CFG

    def ensure_dom(self, point: str = '') -> None:
        self.ensure_cfg(point)
        if self.valid & DOM:
            self._bump(f'reused:dom:{point}' if point else 'reused:dom')
            if self.verify:
                before = _snapshot_dom(self.fn)
                cfg.fill_dom(self.fn)
                after = _snapshot_dom(self.fn)
                check(before == after, f'Analyses DOM verification failed at {point!r}')
            return
        self._bump(f'rebuilt:dom:{point}' if point else 'rebuilt:dom')
        cfg.fill_dom(self.fn)
        self.valid |= DOM

    def ensure_counts(self, point: str = '') -> bool:
        self.ensure_cfg(point)
        if self.valid & COUNTS:
            self._bump(f'reused:counts:{point}' if point else 'reused:counts')
            if self.verify:
                if self.valid & LISTS:
                    before = _snapshot_use_lists(self.fn)
                    has_phi = ssa.count_use(self.fn)
                    ssa.scatter_use(self.fn, has_phi)
                    after = _snapshot_use_lists(self.fn)
                    check(
                        has_phi == self.has_phi and before == after,
                        f'Analyses LISTS verification failed at {point!r}',
                    )
                else:
                    before = _snapshot_counts(self.fn)
                    has_phi = ssa.count_use(self.fn)
                    after = _snapshot_counts(self.fn)
                    check(
                        has_phi == self.has_phi and before == after,
                        f'Analyses COUNTS verification failed at {point!r}',
                    )
            return self.has_phi
        self._bump(f'rebuilt:counts:{point}' if point else 'rebuilt:counts')
        self.has_phi = ssa.count_use(self.fn)
        self.valid = (self.valid & ~LISTS) | COUNTS
        return self.has_phi

    def ensure_use_lists(self, point: str = '') -> None:
        has_phi = self.ensure_counts(point)
        if self.valid & LISTS:
            self._bump(f'reused:lists:{point}' if point else 'reused:lists')
            if self.verify:
                before = _snapshot_use_lists(self.fn)
                ref_has_phi = ssa.count_use(self.fn)
                ssa.scatter_use(self.fn, ref_has_phi)
                after = _snapshot_use_lists(self.fn)
                check(
                    ref_has_phi == self.has_phi and before == after,
                    f'Analyses LISTS verification failed at {point!r}',
                )
            return
        self._bump(f'rebuilt:lists:{point}' if point else 'rebuilt:lists')
        ssa.scatter_use(self.fn, has_phi)
        self.valid |= LISTS

    def refresh_use_lists_on_current_cfg(self, point: str = '') -> None:
        """
        Rebuild counts + use lists using the current block IDs without triggering a `fill_cfg` (for `ssacheck`
        immediately after `gcm`, before `ifconvert`'s `fill_cfg`).
        """

        self._bump(f'rebuilt:lists:{point}' if point else 'rebuilt:lists')
        self.has_phi = ssa.count_use(self.fn)
        ssa.scatter_use(self.fn, self.has_phi)
        self.valid |= COUNTS | LISTS
