"""Guard-field fusion, borrowed `Dup` elimination, and borrowed tuple item promotion."""
import bisect
import typing as ta

from ....utils import check
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import Graph
from ...ir.graphs import Leave
from ...ir.graphs import is_graph_immortal
from ...ir.ops import ArrayBuf
from ...ir.ops import ArrayCacheSuspend
from ...ir.ops import ArrayUnlock
from ...ir.ops import BoxBool
from ...ir.ops import BuildDict
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import CopyFreeVars
from ...ir.ops import Dup
from ...ir.ops import GuardFieldIs
from ...ir.ops import GuardIs
from ...ir.ops import IsNone
from ...ir.ops import Item
from ...ir.ops import ListAppend
from ...ir.ops import ListExtend
from ...ir.ops import ListReversePrefix
from ...ir.ops import LoadField
from ...ir.ops import LoadLocal
from ...ir.ops import LoadTupleItem
from ...ir.ops import MaterializeLocal
from ...ir.ops import Null
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import SetFuncAttr
from ...ir.ops import StoreDictItem
from ...ir.ops import StoreField
from ...ir.ops import StoreListInt
from ...ir.ops import StoreListSlice
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import TupleItem
from ...ir.ops import VirtualRecord
from ...ir.ops import VirtualTupleIter
from ...ir.ops import VirtualZipIter
from ...ir.ops import is_raw_int_list_val
from ...ir.ops import viter_owned_ref_args
from ...ir.optraits import FRESH_OWNED_OPS
from ...ir.optraits import is_virtual_ref_iter
from ...ir.reps import Rep
from ...ir.states import CalleeFrame
from ...ir.states import FrameState
from ...ir.values import Value
from ...lifting.tracking import fixed_type
from ..guards import is_non_clobbering
from .common import PURE_NO_LEAVE
from .common import is_kill_op
from .common import op_borrows_arg
from .common import op_has_ref
from .common import op_kills_src
from .common import rewrite_op_dup
from .common import state_has_ctor_inst
from .common import state_has_live_stack_use


##


def _record_op_src_events(
        op: Op,
        idx: int,
        src_events: dict[Value, list[int]],
        *,
        insort: bool = False,
) -> None:
    """Record `idx` into `src_events[v]` for every `v` that `op` could kill, move to a local, or clobber-consume."""

    def _add(v: Value) -> None:
        ev = src_events.get(v)
        if ev is None:
            src_events[v] = [idx]
        elif insort:
            pos = bisect.bisect_left(ev, idx)
            if pos >= len(ev) or ev[pos] != idx:
                ev.insert(pos, idx)
        elif ev[-1] != idx:
            ev.append(idx)

    if isinstance(op, Close):
        _add(op.args[0])
        return

    if isinstance(op, Release):
        for a in op.args:
            _add(a)
        if not is_non_clobbering(op) and op.state is not None:
            for e in op.state.stack:
                _add(e.value)
        return

    if isinstance(op, (StoreLocal, SwapLocal)):
        _add(op.args[0])
        return

    if isinstance(op, (MaterializeLocal, CopyFreeVars)):
        return

    if isinstance(op, (BuildTuple, BuildList, BuildDict)):
        for a, owned in zip(op.args, op.owned):
            if owned:
                _add(a)
        return

    if isinstance(op, (ListAppend, SetFuncAttr, StoreField)):
        if op.owned:
            _add(op.args[1])
        return

    if isinstance(op, (StoreListInt, StoreDictItem)):
        if op.owned:
            _add(op.args[2])
        return

    if is_virtual_ref_iter(op):
        if not is_raw_int_list_val(op.args[0]):
            _add(op.args[0])
        return

    if isinstance(op, (VirtualTupleIter, VirtualZipIter)):
        for a in viter_owned_ref_args(op):
            _add(a)
        return

    if not is_non_clobbering(op):
        for a in op.args:
            _add(a)
        if op.state is not None:
            for e in op.state.stack:
                _add(e.value)


@ta.final
class _BlockIndex:
    """
    Per-block O(1)/O(log N) def/use/clobber/local-write index with fixed-index tombstoning so intra-block
    refcount passes avoid quadratic tail scans and repeated `del b.ops[k]` list shifts.
    """

    __slots__ = (
        'block',
        'ops',
        'deleted',
        'def_idx',
        'phi_uses',
        'term_uses',
        'use_idxs',
        'max_use',
        'clobber_idxs',
        'clobber_set',
        '_deleted_clobbers',
        'local_write_idxs',
        'any_local_write_idxs',
        'src_events',
    )

    def __init__(self, b: Block, *, track_src_events: bool) -> None:
        self.block = b
        self.ops = b.ops
        self.deleted: set[int] = set()
        self.def_idx: dict[Value, int] = {}
        self.phi_uses: set[Value] = set()
        self.term_uses: set[Value] = set()
        self.use_idxs: dict[Value, list[int]] = {}
        self.max_use: dict[Value, int] = {}
        self.clobber_idxs: list[int] = []
        self.clobber_set: set[int] = set()
        self._deleted_clobbers = 0
        self.local_write_idxs: dict[int, list[int]] = {}
        self.any_local_write_idxs: list[int] = []
        self.src_events: dict[Value, list[int]] = {}

        for phi in b.phis:
            for v in phi.incoming:
                self.phi_uses.add(v)

        if b.term is not None:
            for v in b.term.operands():
                self.term_uses.add(v)

        use_idxs = self.use_idxs
        max_use = self.max_use
        def_idx = self.def_idx
        clobber_idxs = self.clobber_idxs
        clobber_set = self.clobber_set
        local_write_idxs = self.local_write_idxs
        any_local_write_idxs = self.any_local_write_idxs
        src_events = self.src_events

        for j, op in enumerate(b.ops):
            def_idx[op] = j
            for v in op.operands():
                ul = use_idxs.get(v)
                if ul is None:
                    use_idxs[v] = [j]
                elif ul[-1] != j:
                    ul.append(j)
                max_use[v] = j

            if track_src_events:
                if not is_non_clobbering(op):
                    clobber_idxs.append(j)
                    clobber_set.add(j)

                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    any_local_write_idxs.append(j)
                    local_write_idxs.setdefault(op.index, []).append(j)
                elif isinstance(op, CopyFreeVars):
                    any_local_write_idxs.append(j)
                    for ci in range(op.base, op.base + op.count):
                        local_write_idxs.setdefault(ci, []).append(j)

                _record_op_src_events(op, j, src_events)

    def mark_deleted(self, idx: int) -> None:
        if idx in self.deleted:
            return
        self.deleted.add(idx)
        if idx in self.clobber_set:
            self._deleted_clobbers += 1
            if self._deleted_clobbers >= 64:
                self.clobber_idxs = [k for k in self.clobber_idxs if k not in self.deleted]
                self._deleted_clobbers = 0

    def add_use(self, v: Value, idx: int) -> None:
        ul = self.use_idxs.get(v)
        if ul is None:
            self.use_idxs[v] = [idx]
        else:
            ul.append(idx)
        if idx > self.max_use.get(v, -1):
            self.max_use[v] = idx

    def last_use(self, v: Value) -> int:
        mu = self.max_use.get(v, -1)
        if mu >= 0 and mu not in self.deleted:
            return mu
        ul = self.use_idxs.get(v)
        if not ul:
            self.max_use[v] = -1
            return -1
        kept: list[int] = []
        best = -1
        deleted = self.deleted
        for u in ul:
            if u not in deleted:
                kept.append(u)
                if u > best:
                    best = u
        self.use_idxs[v] = kept
        self.max_use[v] = best
        return best

    def iter_live_uses(self, v: Value, *, lo: int = -1, hi: int | None = None) -> list[int]:
        """Deduplicated non-deleted op indices in `(lo, hi)` that reference `v`."""

        ul = self.use_idxs.get(v)
        if not ul:
            return []
        deleted = self.deleted
        seen: set[int] = set()
        out: list[int] = []
        for u in ul:
            if u <= lo or (hi is not None and u >= hi) or u in deleted or u in seen:
                continue
            seen.add(u)
            out.append(u)
        return out

    def first_in_range(self, sorted_idxs: list[int], lo: int, hi: int) -> int:
        pos = bisect.bisect_right(sorted_idxs, lo)
        n = len(sorted_idxs)
        deleted = self.deleted
        while pos < n:
            k = sorted_idxs[pos]
            if k >= hi:
                return -1
            if k not in deleted:
                return k
            pos += 1
        return -1

    def has_clobber_between(self, lo: int, hi: int) -> bool:
        return self.first_in_range(self.clobber_idxs, lo, hi) >= 0

    def has_local_write_between(self, loc_idx: int, lo: int, hi: int) -> bool:
        lw = self.local_write_idxs.get(loc_idx)
        return lw is not None and self.first_in_range(lw, lo, hi) >= 0

    def classify_src(self, i_def: int, src: Value) -> str | tuple[str, int]:
        if isinstance(src, (Const, Null, BoxBool)):
            return 'const'

        if getattr(src, 'borrowed', False):
            return 'borrowed'

        if isinstance(src, (LoadLocal, MaterializeLocal)):
            return ('local', src.index)

        if not (type(src) in FRESH_OWNED_OPS or (isinstance(src, StoreField) and op_has_ref(src))):
            return 'any_local'

        j = self.def_idx.get(src, -1)
        if j < 0 or j >= i_def or j in self.deleted:
            return 'any_local'

        kind: str | tuple[str, int] = 'ssa'
        prev_k = j
        events = self.src_events.get(src)
        if events:
            pos = bisect.bisect_right(events, j)
            n_ev = len(events)
            deleted = self.deleted
            ops = self.ops
            while pos < n_ev:
                k = events[pos]
                pos += 1
                if k >= i_def:
                    break
                if k in deleted:
                    continue
                mid = ops[k]
                if not is_non_clobbering(mid):
                    if kind != 'ssa':
                        return 'any_local'
                    continue
                if isinstance(kind, tuple):
                    if self.has_clobber_between(prev_k, k) or self.has_local_write_between(kind[1], prev_k, k):
                        return 'any_local'
                if isinstance(mid, (StoreLocal, SwapLocal)) and mid.args[0] is src:
                    kind = ('local', mid.index)
                    prev_k = k
                elif op_kills_src(mid, src, kind):
                    return 'any_local'

        if isinstance(kind, tuple):
            if self.has_clobber_between(prev_k, i_def) or self.has_local_write_between(kind[1], prev_k, i_def):
                return 'any_local'

        return kind

    def first_src_kill_or_clobber_between(
            self,
            src: Value,
            src_kind: str | tuple[str, int],
            lo: int,
            hi: int,
    ) -> int:
        """
        Smallest non-deleted index `k` in `(lo, hi)` where either `op_kills_src(ops[k], src, src_kind)` holds or
        (`src_kind != 'ssa'` and `not is_non_clobbering(ops[k])`). Returns `-1` if none exists.
        """

        best = hi
        if src_kind == 'borrowed':
            return lo
        if src_kind != 'ssa':
            kc = self.first_in_range(self.clobber_idxs, lo, best)
            if kc >= 0:
                best = kc

        if isinstance(src_kind, tuple):
            lw = self.local_write_idxs.get(src_kind[1])
            if lw:
                kl = self.first_in_range(lw, lo, best)
                if kl >= 0:
                    best = kl
        elif src_kind == 'any_local':
            kl = self.first_in_range(self.any_local_write_idxs, lo, best)
            if kl >= 0:
                best = kl

        events = self.src_events.get(src)
        if events:
            pos = bisect.bisect_right(events, lo)
            n_ev = len(events)
            deleted = self.deleted
            ops = self.ops
            while pos < n_ev:
                k = events[pos]
                pos += 1
                if k >= best:
                    break
                if k in deleted:
                    continue
                if op_kills_src(ops[k], src, src_kind):
                    best = k
                    break

        return best if best < hi else -1

    def compact(self) -> None:
        if not self.deleted:
            return
        deleted = self.deleted
        self.block.ops = [op for k, op in enumerate(self.ops) if k not in deleted]
        self.ops = self.block.ops
        deleted.clear()


def _build_indices(
        order: list[Block],
        *,
        track_src_events: bool,
) -> tuple[dict[Value, set[Block]], dict[Block, _BlockIndex]]:
    use_blocks: dict[Value, set[Block]] = {}
    idx_by_block: dict[Block, _BlockIndex] = {}
    for b in order:
        bi = _BlockIndex(b, track_src_events=track_src_events)
        idx_by_block[b] = bi
        for v in bi.phi_uses:
            use_blocks.setdefault(v, set()).add(b)
        for v in bi.use_idxs:
            use_blocks.setdefault(v, set()).add(b)
        for v in bi.term_uses:
            use_blocks.setdefault(v, set()).add(b)
    return use_blocks, idx_by_block


def fuse_guard_field_is(graph: Graph, order: list[Block]) -> bool:
    """
    Fuse `lf = LoadField(obj, off, voff)` + `GuardIs(lf, target)` + `Close(lf)`/`Release(lf)` into a single
    zero-refcount `GuardFieldIs(obj, off, voff, target)`.
    """

    has_cand = False
    for b in order:
        for op in b.ops:
            if (
                    isinstance(op, LoadField) and
                    not op.has_default and
                    op.landing is None and
                    not op.cold_attr and
                    op.state is not None
            ):
                has_cand = True
                break
        if has_cand:
            break
    if not has_cand:
        return False

    use_blocks, idx_by_block = _build_indices(order, track_src_events=False)
    phi_or_term_uses: set[Value] = set()
    for b in order:
        bi = idx_by_block[b]
        phi_or_term_uses.update(bi.phi_uses)
        phi_or_term_uses.update(bi.term_uses)

    changed = False
    for b in order:
        bi = idx_by_block[b]
        ops = b.ops
        n_ops = len(ops)
        deleted = bi.deleted
        insert_after: dict[int, Op] = {}

        for i in range(n_ops):
            if i in deleted:
                continue
            lf = ops[i]
            if not (
                    isinstance(lf, LoadField) and
                    not lf.has_default and
                    lf.landing is None and
                    not lf.cold_attr and
                    lf.state is not None
            ):
                continue

            if lf in phi_or_term_uses or use_blocks.get(lf) != {b}:
                continue

            # Scan across pure non-leaving, non-`lf`-using ops to find `GuardIs(lf, target)`.
            j = i + 1
            while j < n_ops:
                if j in deleted:
                    j += 1
                    continue
                if isinstance(ops[j], PURE_NO_LEAVE) and not any(v is lf for v in ops[j].operands()):
                    j += 1
                    continue
                break

            if j >= n_ops or not (isinstance(ops[j], GuardIs) and ops[j].args[0] is lf):
                continue

            gi = ta.cast(GuardIs, ops[j])
            target = gi.obj
            imm = is_graph_immortal(graph, target)

            # Verify all uses of `lf` after `gi` are only FrameState / Release.args[1:] up to a single kill op.
            kill_idx = -1
            safe = True
            need_const = False
            after_uses = bi.iter_live_uses(lf, lo=j)
            for m in after_uses:
                mop = ops[m]
                if kill_idx >= 0:
                    safe = False
                    break
                if is_kill_op(mop, lf):
                    kill_idx = m
                    continue
                if state_has_ctor_inst(mop, lf):
                    safe = False
                    break
                if isinstance(mop, Release):
                    if mop.args[0] is lf:
                        safe = False
                        break
                elif any(a is lf for a in mop.args):
                    safe = False
                    break

                if mop.state is not None and (
                        any(e.value is lf for e in mop.state.stack) or
                        (mop.state.callee is not None and any(v is lf for v in mop.state.callee.values()))
                ):
                    need_const = True

            if not safe or (kill_idx < 0 and not imm):
                continue

            gfi = ta.cast(Op, graph.add(GuardFieldIs(
                args=[lf.args[0]],
                offset=lf.offset,
                valid_offset=lf.valid_offset,
                obj=target,
                state=lf.state,
            )))
            graph.pins.append(target)
            const_val: Value = lf
            if need_const:
                const_val = graph.add(Const(obj=target, type=fixed_type(target)))
            end_scan = kill_idx if kill_idx >= 0 else n_ops
            for m in after_uses:
                if m >= end_scan:
                    break
                mop = ops[m]
                if isinstance(mop, Release) and any(a is lf for a in mop.args[1:]):
                    mop.args = [mop.args[0], *(a for a in mop.args[1:] if a is not lf)]
                if mop.state is not None:
                    mop.state = mop.state.replace_borrowed_dup(lf, const_val)

            if kill_idx >= 0:
                bi.mark_deleted(kill_idx)
            bi.mark_deleted(j)
            ops[i] = gfi
            if need_const:
                insert_after[i] = ta.cast(Op, const_val)

            use_blocks.pop(lf, None)
            changed = True

        if deleted or insert_after:
            new_ops: list[Op] = []
            for k, op in enumerate(ops):
                if k not in deleted:
                    new_ops.append(op)
                    if (ins := insert_after.get(k)) is not None:
                        new_ops.append(ins)
            b.ops = new_ops

    return changed


def eliminate_borrowed_dups(order: list[Block]) -> bool:
    """
    Eliminate `d = Dup(src)` + matching `Close(d)`/`Release(d)` pairs when `d` only has read-only borrowing uses
    and `src` remains strictly alive across `d`'s lifetime.
    """

    has_dup = False
    for b in order:
        for op in b.ops:
            if isinstance(op, Dup):
                has_dup = True
                break
        if has_dup:
            break
    if not has_dup:
        return False

    use_blocks, idx_by_block = _build_indices(order, track_src_events=True)
    changed = False
    for b in order:
        if not b.ops:
            continue
        bi = idx_by_block[b]
        ops = bi.ops
        deleted = bi.deleted
        for i in range(len(ops)):
            if i in deleted:
                continue
            op = ops[i]
            if not isinstance(op, Dup):
                continue

            d = op
            src = d.args[0]
            if src is d or src.rep is not Rep.REF:
                continue

            ub = use_blocks.get(d)
            if not ub:
                continue

            if _try_elim_transfer_dup(b, bi, i, d, src, use_blocks, idx_by_block):
                changed = True
                continue

            if ub == {b}:
                if _try_elim_intra_block(b, bi, i, d, src, use_blocks):
                    changed = True
                    continue

            elif len(ub) <= 3 and b in ub and isinstance(b.term, Branch):
                if _try_elim_branch_dup(b, bi, i, d, src, ub, use_blocks, idx_by_block):
                    changed = True
                    continue

    if changed:
        for b in order:
            idx_by_block[b].compact()

    return changed


def _is_transfer_src_kill(op: Op, src: Value) -> bool:
    return (
        (isinstance(op, Close) and len(op.args) == 1 and op.args[0] is src) or
        (
            isinstance(op, Release) and
            op.quiet and
            not op.observed and
            len(op.args) == 1 and
            is_kill_op(op, src)
        )
    )


def _try_elim_transfer_dup(
        b: Block,
        bi: _BlockIndex,
        i_def: int,
        d: Dup,
        src: Value,
        use_blocks: dict[Value, set[Block]],
        idx_by_block: dict[Block, _BlockIndex],
) -> bool:
    """
    Eliminate a trivial SSA ownership transfer `d = Dup(src); ...non-leaving...; Close(src)/Release(quiet, src)`
    where `src` is a fresh SSA-owned value in `b` with no remaining uses after the kill: deleting both `Dup` and
    the kill of `src` and replacing `d -> src` transfers `src`'s single owned reference directly to `d`'s uses.
    """

    if d.type is not None and d.type is not src.type:
        return False
    if use_blocks.get(src) != {b}:
        return False
    if src in bi.phi_uses or src in bi.term_uses:
        return False

    # `src` must have zero uses after `i_src_kill`, so `i_src_kill` must be `src`'s very last live use in `b`.
    i_src_kill = bi.last_use(src)
    if i_src_kill <= i_def:
        return False
    ops = bi.ops
    if not _is_transfer_src_kill(ops[i_src_kill], src):
        return False

    if bi.classify_src(i_def, src) != 'ssa':
        return False

    deleted = bi.deleted
    mid_drop_idxs: set[int] = set()
    mid_drop_ops: list[Op] = []
    for k in range(i_def + 1, i_src_kill):
        if k in deleted:
            continue
        mid = ops[k]
        if _is_transfer_src_kill(mid, src):
            return False

        if is_kill_op(mid, d):
            return False

        if not mid.LEAVES and mid.state is None:
            if any(v is src for v in mid.operands()):
                return False
            continue

        if not is_non_clobbering(mid) or mid.state is None:
            return False
        if any(a is src or a is d for a in mid.args):
            return False

        st = mid.state
        if sum(1 for v in st.drops if v is d) != 1:
            return False

        if (
                any(e.value is d for e in st.stack) or
                any(pv is d for _, pv in st.pending) or
                any(lv is d for _, lv in st.live) or
                (st.callee is not None and any(cv is d for cv in st.callee.values()))
        ):
            return False

        # Ensure `mid` does not leave with an already-constructed virtual wrapper holding `d` while `src` is live.
        if any(isinstance(e.value, VirtualRecord) and any(a is d for a in e.value.args) for e in st.stack):
            return False

        mid_drop_idxs.add(k)
        mid_drop_ops.append(mid)

    for mid in mid_drop_ops:
        st = check.not_none(mid.state)
        mid.state = FrameState(
            st.instr,
            st.stack,
            st.pending,
            st.live,
            tuple(v for v in st.drops if v is not d),
            st.callee,
        )

    bi.mark_deleted(i_src_kill)
    bi.mark_deleted(i_def)

    repl: dict[Value, Value] = {d: src}
    d_blocks = use_blocks.pop(d, set())
    for ub_blk in d_blocks:
        ubi = idx_by_block[ub_blk]
        if d in ubi.phi_uses:
            for phi in ub_blk.phis:
                phi.replace_operands(repl)
            ubi.phi_uses.discard(d)
            ubi.phi_uses.add(src)
        for u in ubi.iter_live_uses(d):
            if ub_blk is b and u in mid_drop_idxs:
                continue
            uop = ubi.ops[u]
            uop.replace_operands(repl)
            ubi.add_use(src, u)
            _record_op_src_events(uop, u, ubi.src_events, insort=True)
        ubi.use_idxs.pop(d, None)
        ubi.max_use.pop(d, None)
        if d in ubi.term_uses and ub_blk.term is not None:
            ub_blk.term.replace_operands(repl)
            ubi.term_uses.discard(d)
            ubi.term_uses.add(src)

    use_blocks.setdefault(src, set()).update(d_blocks)
    return True


def _try_elim_intra_block(
        b: Block,
        bi: _BlockIndex,
        i_def: int,
        d: Dup,
        src: Value,
        use_blocks: dict[Value, set[Block]],
) -> bool:
    if d in bi.phi_uses or d in bi.term_uses:
        return False

    i_kill = bi.last_use(d)
    if i_kill <= i_def:
        return False
    ops = bi.ops
    if not is_kill_op(ops[i_kill], d):
        return False

    src_kind = bi.classify_src(i_def, src)
    if src_kind == 'borrowed':
        return False
    deleted = bi.deleted
    k_sk = bi.first_src_kill_or_clobber_between(src, src_kind, i_def, i_kill)
    check_end = i_kill
    if k_sk >= 0:
        sk_op = ops[k_sk]
        # Allow `Close(src)` after the last non-kill use of `d` when only pure `Close` ops precede `Close(d)`.
        if (
                isinstance(sk_op, Close) and
                len(sk_op.args) == 1 and
                sk_op.args[0] is src and
                isinstance(ops[i_kill], Close) and
                all(
                    isinstance(ops[k], Close) and not any(a is d for a in ops[k].args)
                    for k in range(k_sk + 1, i_kill)
                    if k not in deleted
                )
        ):
            check_end = k_sk
        else:
            return False

    d_uses = bi.iter_live_uses(d, lo=i_def, hi=i_kill)
    for j in d_uses:
        if j >= check_end:
            return False
        mid = ops[j]
        if not is_non_clobbering(mid):
            if src_kind != 'ssa':
                return False
            if isinstance(mid, Release):
                if mid.args[0] is d or state_has_live_stack_use(mid, d):
                    return False
            elif any(a is d for a in mid.args) or state_has_live_stack_use(mid, d):
                return False
            if state_has_ctor_inst(mid, d):
                return False
            continue

        if any(a is d for a in mid.args) and not op_borrows_arg(mid, d):
            return False
        if state_has_ctor_inst(mid, d):
            return False

    for j in d_uses:
        mid = ops[j]
        if isinstance(mid, Release) and any(a is d for a in mid.args[1:]):
            mid.args = [mid.args[0], *(a for a in mid.args[1:] if a is not d)]
            if mid.state is not None:
                mid.state = mid.state.replace_borrowed_dup(d, src)
                bi.add_use(src, j)
        else:
            rewrite_op_dup(mid, d, src)
            bi.add_use(src, j)

    bi.mark_deleted(i_kill)
    bi.mark_deleted(i_def)
    bi.use_idxs.pop(d, None)
    bi.max_use.pop(d, None)
    use_blocks.pop(d, None)
    use_blocks.setdefault(src, set()).add(b)
    return True


def _try_elim_branch_dup(
        b: Block,
        bi: _BlockIndex,
        i_def: int,
        d: Dup,
        src: Value,
        ub: set[Block],
        use_blocks: dict[Value, set[Block]],
        idx_by_block: dict[Block, _BlockIndex],
) -> bool:
    """
    Handle the `POP_JUMP_IF_NONE` / 2-arm diamond pattern: `d = Dup(src)` in `b` ending in `Branch(cond, t, f)`
    where `t` and `f` have `preds == [b]`, `d` is never used outside `{b, t, f}`, and each arm either closes `d`
    within a non-clobbering prefix or proves `d is None` (immortal) via `cond = IsNone(d)`.
    """

    term = b.term
    if not isinstance(term, Branch):
        return False
    t_blk, f_blk = term.then, term.orelse
    if t_blk is b or f_blk is b or t_blk is f_blk:
        return False
    if not (ub <= {b, t_blk, f_blk}):
        return False
    if d in bi.phi_uses:
        return False
    if term.cond is d:
        return False

    ops = bi.ops
    n_ops = len(ops)
    src_kind = bi.classify_src(i_def, src)
    if src_kind == 'borrowed':
        return False
    if bi.has_clobber_between(i_def, n_ops):
        return False
    if bi.first_src_kill_or_clobber_between(src, src_kind, i_def, n_ops) >= 0:
        return False

    b_d_uses = bi.iter_live_uses(d, lo=i_def)
    for j in b_d_uses:
        mid = ops[j]
        if any(a is d for a in mid.args) and not op_borrows_arg(mid, d):
            return False
        if state_has_ctor_inst(mid, d):
            return False

    is_none_on_then = isinstance(term.cond, IsNone) and (term.cond.args[0] is d or term.cond.args[0] is src)

    def check_mid_d(mid: Op) -> bool:
        if not is_non_clobbering(mid):
            if src_kind != 'ssa':
                return False
            if isinstance(mid, Release):
                if mid.args[0] is d or state_has_live_stack_use(mid, d):
                    return False
            elif any(a is d for a in mid.args) or state_has_live_stack_use(mid, d):
                return False
            return not state_has_ctor_inst(mid, d)
        if any(a is d for a in mid.args) and not op_borrows_arg(mid, d):
            return False
        return not state_has_ctor_inst(mid, d)

    def check_arm(arm: Block, allow_none_skip: bool) -> tuple[int, int, list[int]] | None:
        if arm.preds != [b]:
            return None
        ai = idx_by_block[arm]
        if d in ai.phi_uses:
            return None
        aops = ai.ops
        adeleted = ai.deleted

        if isinstance(arm.term, Leave):
            if ai.first_src_kill_or_clobber_between(src, src_kind, -1, len(aops)) >= 0:
                return None
            arm_d_uses = ai.iter_live_uses(d)
            for j in arm_d_uses:
                if not check_mid_d(aops[j]):
                    return None
            if d in ai.term_uses and arm.term.state.callee is not None:
                cf: CalleeFrame | None = arm.term.state.callee
                while cf is not None:
                    if cf.ctor_inst is d:
                        return None
                    cf = cf.parent
            return (-1, -1, arm_d_uses)

        if d in ai.term_uses:
            return None

        last_use = ai.last_use(d)
        if last_use < 0:
            return (-1, -1, []) if allow_none_skip else None
        if not is_kill_op(aops[last_use], d):
            return None

        early_src_close = -1
        k_sk = ai.first_src_kill_or_clobber_between(src, src_kind, -1, last_use)
        if k_sk >= 0:
            sk_op = aops[k_sk]
            if src_kind == 'ssa' and isinstance(sk_op, Close) and sk_op.args[0] is src:
                can_sink = True
                for k in range(k_sk + 1, last_use):
                    if k in adeleted:
                        continue
                    between = aops[k]
                    if op_kills_src(between, src, src_kind):
                        can_sink = False
                        break
                    if isinstance(between, Release):
                        if between.observed or between.args[0] is d or not any(a is d for a in between.args[1:]):
                            can_sink = False
                            break
                        if state_has_live_stack_use(between, d) or state_has_ctor_inst(between, d):
                            can_sink = False
                            break
                    elif (
                            between.state is not None or
                            not is_non_clobbering(between) or
                            any(a is d for a in between.args)
                    ):
                        can_sink = False
                        break
                if not can_sink:
                    return None
                early_src_close = k_sk
            else:
                return None

        arm_d_uses = ai.iter_live_uses(d, hi=last_use)
        check_limit = early_src_close if early_src_close >= 0 else last_use
        for j in arm_d_uses:
            if j < check_limit and not check_mid_d(aops[j]):
                return None

        return (last_use, early_src_close, arm_d_uses)

    def rewrite_arm(arm: Block, kill_idx: int, early_src_close: int, arm_d_uses: list[int]) -> None:
        ai = idx_by_block[arm]
        aops = ai.ops
        for j in arm_d_uses:
            if j == early_src_close:
                continue
            mid = aops[j]
            if isinstance(mid, Release) and any(a is d for a in mid.args[1:]):
                if early_src_close >= 0 and j > early_src_close:
                    mid.args = [mid.args[0], *(src if a is d else a for a in mid.args[1:])]
                    ai.add_use(src, j)
                    _record_op_src_events(mid, j, ai.src_events, insort=True)
                else:
                    mid.args = [mid.args[0], *(a for a in mid.args[1:] if a is not d)]
                if mid.state is not None:
                    mid.state = mid.state.replace_borrowed_dup(d, src)
                    ai.add_use(src, j)
            else:
                rewrite_op_dup(mid, d, src)
                ai.add_use(src, j)

        if early_src_close >= 0:
            moved = aops[early_src_close]
            aops[kill_idx] = moved
            ai.def_idx[moved] = kill_idx
            if kill_idx in ai.clobber_set:
                ai.clobber_set.discard(kill_idx)
                pos_c = bisect.bisect_left(ai.clobber_idxs, kill_idx)
                if pos_c < len(ai.clobber_idxs) and ai.clobber_idxs[pos_c] == kill_idx:
                    del ai.clobber_idxs[pos_c]
            ai.mark_deleted(early_src_close)
            ai.add_use(src, kill_idx)
            _record_op_src_events(moved, kill_idx, ai.src_events, insort=True)
        elif kill_idx >= 0:
            ai.mark_deleted(kill_idx)
        elif isinstance(arm.term, Leave):
            arm.term.state = arm.term.state.replace_borrowed_dup(d, src)
            if d in ai.term_uses:
                ai.term_uses.discard(d)
                ai.term_uses.add(src)

        ai.use_idxs.pop(d, None)
        ai.max_use.pop(d, None)
        use_blocks.setdefault(src, set()).add(arm)

    t_res = check_arm(t_blk, allow_none_skip=is_none_on_then)
    if t_res is None:
        return False
    f_res = check_arm(f_blk, allow_none_skip=False)
    if f_res is None:
        return False

    for j in b_d_uses:
        rewrite_op_dup(ops[j], d, src)
        bi.add_use(src, j)
    rewrite_arm(t_blk, t_res[0], t_res[1], t_res[2])
    rewrite_arm(f_blk, f_res[0], f_res[1], f_res[2])
    bi.mark_deleted(i_def)
    bi.use_idxs.pop(d, None)
    bi.max_use.pop(d, None)
    use_blocks.pop(d, None)
    use_blocks.setdefault(src, set()).add(b)
    return True


def borrow_tuple_items(order: list[Block]) -> bool:
    """
    Mark intra-block `Item(tuple)`, `TupleItem`, and `LoadTupleItem` as `borrowed=True` and delete their matching
    `Close`/`Release` when all uses before the kill are strictly borrowing and the immutable parent tuple stays
    alive across the entire lifetime (zero INCREF/DECREF on the hot path; cold leaves materialize via `sr_dup`).
    """

    has_ti = False
    for b in order:
        for op in b.ops:
            if (
                    (isinstance(op, (TupleItem, LoadTupleItem)) and not op.borrowed) or
                    (isinstance(op, Item) and op.kind is tuple and not op.borrowed)
            ):
                has_ti = True
                break
        if has_ti:
            break
    if not has_ti:
        return False

    use_blocks, idx_by_block = _build_indices(order, track_src_events=True)
    changed = False
    for b in order:
        if not b.ops:
            continue
        bi = idx_by_block[b]
        ops = bi.ops
        deleted = bi.deleted
        for i in range(len(ops)):
            if i in deleted:
                continue
            op = ops[i]
            if not (
                    (isinstance(op, (TupleItem, LoadTupleItem)) and not op.borrowed) or
                    (isinstance(op, Item) and op.kind is tuple and not op.borrowed)
            ):
                continue

            tup = op.args[0]
            if tup is op or tup.rep is not Rep.REF or use_blocks.get(op) != {b}:
                continue
            if op in bi.phi_uses or op in bi.term_uses:
                continue

            i_kill = bi.last_use(op)
            if i_kill <= i:
                continue
            kill_op = ops[i_kill]
            if not is_kill_op(kill_op, op) or (isinstance(kill_op, Release) and len(kill_op.args) > 1):
                continue

            tup_kind = bi.classify_src(i, tup)
            if tup_kind == 'borrowed':
                continue
            if bi.first_src_kill_or_clobber_between(tup, tup_kind, i, i_kill) >= 0:
                continue

            op_uses = bi.iter_live_uses(op, lo=i, hi=i_kill)
            ok = True
            for j in op_uses:
                mid = ops[j]
                if not is_non_clobbering(mid):
                    if tup_kind != 'ssa':
                        ok = False
                        break
                    if isinstance(mid, Release):
                        if mid.args[0] is op or state_has_live_stack_use(mid, op):
                            ok = False
                            break
                    elif any(a is op for a in mid.args) or state_has_live_stack_use(mid, op):
                        ok = False
                        break
                    if state_has_ctor_inst(mid, op):
                        ok = False
                        break
                    if mid.state is not None and (
                            any(v is op for _, v in mid.state.pending) or
                            any(v is op for _, v in mid.state.live)
                    ):
                        ok = False
                        break
                    continue

                if any(a is op for a in mid.args) and not op_borrows_arg(mid, op):
                    ok = False
                    break
                if state_has_ctor_inst(mid, op):
                    ok = False
                    break
                if mid.state is not None and (
                        any(v is op for _, v in mid.state.pending) or
                        any(v is op for _, v in mid.state.live)
                ):
                    ok = False
                    break

            if not ok:
                continue

            op.borrowed = True
            for j in op_uses:
                mid = ops[j]
                if isinstance(mid, Release) and any(a is op for a in mid.args[1:]):
                    mid.args = [mid.args[0], *(a for a in mid.args[1:] if a is not op)]
                if mid.state is not None:
                    mid.state = mid.state.replace_borrowed_dup(op, op)

            bi.mark_deleted(i_kill)
            changed = True

        bi.compact()

    return changed


_LOCKED_LIST_MUT_OPS = (
    StoreListInt,
    ListAppend,
    ListExtend,
    ListReversePrefix,
    StoreListSlice,
    ArrayUnlock,
    ArrayCacheSuspend,
)


def borrow_locked_list_items(order: list[Block]) -> bool:
    """
    Mark intra-block locked `Item(list, lst, idx, ArrayBuf(lock_slot>=0), ArrayLen)` as `borrowed=True` and delete
    their matching `Close`/`Release` when all uses before the kill strictly borrow the element and no list mutation,
    unlock, or clobbering op occurs in between (zero INCREF/DECREF on the hot path; cold leaves materialize via
    `sr_dup`, and contended `buf == NULL` leaves cleanly without leaking).
    """

    has_li = False
    for b in order:
        for op in b.ops:
            if (
                    isinstance(op, Item) and
                    op.kind is list and
                    not op.borrowed and
                    op.landing is None and
                    len(op.args) == 4 and
                    isinstance(op.args[2], ArrayBuf) and
                    op.args[2].lock_slot >= 0
            ):
                has_li = True
                break
        if has_li:
            break
    if not has_li:
        return False

    use_blocks, idx_by_block = _build_indices(order, track_src_events=True)
    changed = False
    for b in order:
        if not b.ops:
            continue
        bi = idx_by_block[b]
        ops = bi.ops
        deleted = bi.deleted
        for i in range(len(ops)):
            if i in deleted:
                continue
            op = ops[i]
            if not (
                    isinstance(op, Item) and
                    op.kind is list and
                    not op.borrowed and
                    op.landing is None and
                    len(op.args) == 4 and
                    isinstance(op.args[2], ArrayBuf) and
                    op.args[2].lock_slot >= 0
            ):
                continue

            lst = op.args[0]
            if lst is op or lst.rep is not Rep.REF or use_blocks.get(op) != {b}:
                continue
            if op in bi.phi_uses or op in bi.term_uses:
                continue

            i_kill = bi.last_use(op)
            if i_kill <= i:
                continue
            kill_op = ops[i_kill]
            if not is_kill_op(kill_op, op) or (isinstance(kill_op, Release) and len(kill_op.args) > 1):
                continue

            lst_kind = bi.classify_src(i, lst)
            if lst_kind == 'borrowed':
                continue
            if bi.first_src_kill_or_clobber_between(lst, lst_kind, i, i_kill) >= 0:
                continue

            # Ensure no list mutation, unlock, or clobbering op runs while borrowing from the locked ob_item array.
            ok = True
            for j in range(i + 1, i_kill):
                if j in deleted:
                    continue
                mid = ops[j]
                if not is_non_clobbering(mid) or isinstance(mid, _LOCKED_LIST_MUT_OPS):
                    ok = False
                    break
            if not ok:
                continue

            op_uses = bi.iter_live_uses(op, lo=i, hi=i_kill)
            for j in op_uses:
                mid = ops[j]
                if any(a is op for a in mid.args) and not op_borrows_arg(mid, op):
                    ok = False
                    break
                if state_has_ctor_inst(mid, op):
                    ok = False
                    break
                if mid.state is not None and (
                        any(v is op for _, v in mid.state.pending) or
                        any(v is op for _, v in mid.state.live)
                ):
                    ok = False
                    break

            if not ok:
                continue

            op.borrowed = True
            for j in op_uses:
                mid = ops[j]
                if mid.state is not None:
                    mid.state = mid.state.replace_borrowed_dup(op, op)

            bi.mark_deleted(i_kill)
            changed = True

        bi.compact()

    return changed
