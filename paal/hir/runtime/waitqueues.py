"""
Wait-queue dependency index and scratch-local spliced-callee tracker for HIR tiering and retiering.

Kept free of heavy compiler imports so thin warm Vault restarts (`lazy_compiler=True`) can load `HirEngine`
and `CachingHirEngine` without importing `hir.ir`, `hir.passes`, `mir`, `qbe`, or `asm`.
"""
import threading
import types
import typing as ta
import weakref

from ... import _rt
from ...runtime import CodeMap
from ...runtime import JitRuntime
from ..profiling.store import ProfileStore
from .storms import Plan
from .tiers import Tier


if ta.TYPE_CHECKING:
    from ..profiling.profile import Profile


##


class ScratchCalleeState:
    """Scratch-local accumulator for callees inspected or spliced during one optimizing compile."""

    __slots__ = (
        'callees',
        'callee_miss',
        'callee_big',
        'callee_despec',
        'callee_md',
        'callee_rev',
        'waited',
    )

    def __init__(self) -> None:
        super().__init__()

        self.callees: dict[types.CodeType, ProfileStore] = {}
        self.callee_miss: dict[types.CodeType, ProfileStore] = {}
        self.callee_big: dict[types.CodeType, tuple[int, ...]] = {}
        self.callee_despec: dict[types.CodeType, tuple[int, ...]] = {}
        self.callee_md: dict[types.CodeType, tuple[int, ...]] = {}
        self.callee_rev: dict[types.CodeType, int] = {}
        self.waited: set[types.CodeType] = set()

    def make_lookup(
            self,
            runtime: JitRuntime,
            caller_code: types.CodeType,
            *,
            skip_unexecuted_first_tier: bool = True,
            retired_profiles: CodeMap[ProfileStore] | None = None,
    ) -> ta.Callable[[types.CodeType], Profile | None]:
        def spliced_profile(callee: types.CodeType) -> Profile | None:
            # The profile of a function whose body the compile splices in (kept with it: what it was made from).
            cmd = runtime.get_compiled_metadata(callee)
            theirs = cmd.get('profile') if cmd is not None else None
            if not isinstance(theirs, ProfileStore):
                retained = retired_profiles.get(callee) if retired_profiles is not None else None
                if isinstance(retained, ProfileStore):
                    self.callees[callee] = retained
                    from ..profiling.reading import RecordedProfile  # noqa: PLC0415

                    return RecordedProfile(retained, resolve_code=runtime.resolve_code)
                if callee is not caller_code:
                    self.waited.add(callee)
                return None

            if skip_unexecuted_first_tier and cmd is not None and cmd.get('tier') == 'first':
                # A Tier-1 recording callee that has not yet run even a single native call has an all-zero
                # ProfileStore; treat it as unprofiled so callers do not treat live calls/loops inside it
                # as `never` and splice permanent Leave traps.
                c_st = _rt.get_code_state(callee)
                if c_st is None or c_st['native_calls'] <= cmd.get('native_calls_at_compile', 0):
                    if callee is not caller_code:
                        self.waited.add(callee)
                    return None

            if cmd is not None and cmd.get('reprofile_sites'):
                # Do not splice a callee while it is actively re-profiling sites: callers must invoke the
                # callee's own recording entry so it reaches `reprofile_for` calls and finishes re-profiling
                # instead of starving under stale spliced copies.
                if callee is not caller_code:
                    self.waited.add(callee)
                return None

            self.callees[callee] = theirs
            c_miss = cmd.get('miss_store') if cmd is not None else None
            if isinstance(c_miss, ProfileStore):
                self.callee_miss[callee] = c_miss

            c_big = frozenset(cmd.get('big_int_sites', ())) if cmd is not None else frozenset()
            if c_big:
                self.callee_big[callee] = tuple(sorted(c_big))

            c_reprof = (
                frozenset(off for off, _ in cmd.get('reprofile_sites', ()))
                if cmd is not None else
                frozenset()
            )
            c_despec = (frozenset(cmd.get('despecialized', ())) - c_reprof) if cmd is not None else frozenset()
            if c_despec:
                self.callee_despec[callee] = tuple(sorted(c_despec))

            c_md = frozenset(cmd.get('managed_dict_sites', ())) if cmd is not None else frozenset()
            if c_md:
                self.callee_md[callee] = tuple(sorted(c_md))

            c_rev = int(cmd.get('splice_rev', 0)) if cmd is not None else 0
            if c_rev:
                self.callee_rev[callee] = c_rev

            from ..profiling.reading import RecordedProfile  # noqa: PLC0415

            return RecordedProfile(
                theirs,
                resolve_code=runtime.resolve_code,
                big_ints=c_big,
                despecialized=c_despec,
                managed_dict=c_md,
            )

        return spliced_profile


class WaitQueueIndex:
    """
    Thread-safe weak-reference wait queues coordinating cross-function HIR retiering:
    - `_waiting`: callees whose missing profile held back a caller's splice -> callers to wake on optimize
    - `_fl_waiting`: callee `state_addr`s blocking a caller's frameless entry -> callers to wake on frameless attach
    - `_ub_waiting`: callee `state_addr`s blocking a caller's unboxed entry -> callers to wake on unboxed attach
    - `_splicers`: callees whose body was spliced into callers -> callers to wake if callee learns new guards

    Stored in clean-heap `CodeMap` + weakref lists instead of `WeakKeyDictionary`/`WeakSet` so worker threads never
    pin 4 MB mimalloc segments with `DictRemover` / `WeakSet` objects.
    """

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()
        self._waiting: CodeMap[list[weakref.ref[types.CodeType]]] = CodeMap()
        self._fl_waiting: dict[int, list[weakref.ref[types.CodeType]]] = {}
        self._ub_waiting: dict[int, list[weakref.ref[types.CodeType]]] = {}
        self._splicers: CodeMap[list[weakref.ref[types.CodeType]]] = CodeMap()

    @staticmethod
    def _register_state_waiters(
            table: dict[int, list[weakref.ref[types.CodeType]]],
            code: types.CodeType,
            code_ref: weakref.ref[types.CodeType] | None,
            states: ta.Sequence[int],
            skip_pred: ta.Callable[[int], bool],
    ) -> weakref.ref[types.CodeType] | None:
        for sa in states:
            if skip_pred(sa):
                continue

            refs = table.get(sa)
            if refs is None:
                refs = []
                table[sa] = refs
            else:
                alive = [r for r in refs if r() is not None]
                if len(alive) != len(refs):
                    refs[:] = alive
                if any(r() is code for r in refs):
                    continue

            if code_ref is None:
                code_ref = weakref.ref(code)
            refs.append(code_ref)
        return code_ref

    def pop_frameless_waiters(self, state_addr: int) -> list[types.CodeType]:
        with self._lock:
            return [
                c for r in self._fl_waiting.pop(state_addr, ())
                if (c := r()) is not None
            ]

    def pop_unboxed_waiters(self, state_addr: int) -> list[types.CodeType]:
        with self._lock:
            return [
                c for r in self._ub_waiting.pop(state_addr, ())
                if (c := r()) is not None
            ]

    def update_after_compile(
            self,
            code: types.CodeType,
            md: dict[str, ta.Any],
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            tier: Tier,
            *,
            max_retiers: int,
            callees: ta.Mapping[types.CodeType, ProfileStore],
            callee_splice_rev: ta.Mapping[types.CodeType, int],
            waited_for: ta.Sequence[types.CodeType],
            get_metadata: ta.Callable[[types.CodeType], ta.Mapping[str, ta.Any] | None],
    ) -> tuple[bool, list[types.CodeType]]:
        now_reprof = frozenset(off for off, _ in md.get('reprofile_sites', ()))
        prev_reprof = (
            frozenset(off for off, _ in prev.get('reprofile_sites', ()))
            if prev is not None else
            frozenset()
        )
        gained_splice_guard = bool(
            (plan.big_ints - frozenset(prev.get('big_int_sites', ()) if prev is not None else ())) or
            (
                (frozenset(md.get('despecialized', ())) - now_reprof) -
                (frozenset(prev.get('despecialized', ()) if prev is not None else ()) - prev_reprof)
            ) or
            (plan.managed_dict - frozenset(prev.get('managed_dict_sites', ()) if prev is not None else ())) or
            (prev is not None and plan.instant_reprofiles > int(prev.get('instant_reprofiles', 0))) or
            (now_reprof - prev_reprof) or
            (prev is not None and bool(prev_reprof) and not now_reprof),
        )
        prev_rev = int(prev.get('splice_rev', 0)) if prev is not None else 0
        md['splice_rev'] = prev_rev + 1 if gained_splice_guard else prev_rev
        code_ref: weakref.ref[types.CodeType] | None = None

        def _add_weak(cmap: CodeMap[list[weakref.ref[types.CodeType]]], key_code: types.CodeType) -> None:
            nonlocal code_ref
            refs = cmap.get(key_code)
            if refs is None:
                refs = []
                cmap[key_code] = refs
            else:
                alive = [r for r in refs if r() is not None]
                if len(alive) != len(refs):
                    refs[:] = alive
                for r in refs:
                    if r() is code:
                        return
            if code_ref is None:
                code_ref = weakref.ref(code)
            refs.append(code_ref)

        wake_self = False
        to_wake: list[types.CodeType] = []
        with self._lock:
            for spliced_callee in callees:
                if spliced_callee is not code:
                    _add_weak(self._splicers, spliced_callee)
                    callee_md = get_metadata(spliced_callee)
                    if (
                        callee_md is not None and
                        int(callee_md.get('splice_rev', 0)) > callee_splice_rev.get(spliced_callee, 0)
                    ):
                        wake_self = True

            if md.get('held_back') and plan.retiers < max_retiers and waited_for:
                for callee in waited_for:
                    callee_md = get_metadata(callee)
                    if (
                        callee_md is not None and
                        callee_md.get('kind') == tier.kind and
                        not callee_md.get('reprofile_sites')
                    ):
                        wake_self = True
                        break
                    _add_weak(self._waiting, callee)

            if not now_reprof:
                for ref in self._waiting.pop(code) or ():
                    if (caller := ref()) is not None:
                        to_wake.append(caller)

            if gained_splice_guard:
                for ref in self._splicers.get(code) or ():
                    if (caller := ref()) is not None and caller not in to_wake:
                        to_wake.append(caller)

            self_sa = _rt.code_state_addr(code)
            if md.get('frameless_offset') is not None:
                for ref in self._fl_waiting.pop(self_sa, ()):
                    if (caller := ref()) is not None and caller not in to_wake:
                        to_wake.append(caller)

            elif (fl_waits := md.get('fl_wait_states')) and plan.retiers < max_retiers:
                if all(_rt.state_frameless_status(sa) == 1 for sa in fl_waits):
                    wake_self = True
                else:
                    code_ref = self._register_state_waiters(
                        self._fl_waiting,
                        code,
                        code_ref,
                        fl_waits,
                        lambda sa: _rt.state_frameless_status(sa) == 1,
                    )

            if (
                (md.get('unboxed_offset') is not None and md.get('unboxed_sig')) or
                (self_sa in self._ub_waiting and _rt.state_unboxed_sig(self_sa) != 0)
            ):
                for ref in self._ub_waiting.pop(self_sa, ()):
                    if (caller := ref()) is not None and caller not in to_wake:
                        to_wake.append(caller)

            if (
                (ub_waits := md.get('ub_wait_states')) and
                (plan.retiers == 0 if md.get('ub_wait_all') else plan.retiers < max_retiers)
            ):
                ub_ready = (
                    all(_rt.state_unboxed_sig(sa) != 0 for sa in ub_waits) and
                    any(_rt.state_unboxed_sig(sa) > 0 for sa in ub_waits)
                ) if md.get('ub_wait_all') else any(_rt.state_unboxed_sig(sa) > 0 for sa in ub_waits)
                if ub_ready:
                    wake_self = True
                else:
                    code_ref = self._register_state_waiters(
                        self._ub_waiting,
                        code,
                        code_ref,
                        ub_waits,
                        lambda sa: _rt.state_unboxed_sig(sa) != 0,
                    )

        return wake_self, to_wake
