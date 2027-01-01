"""
Deopt-storm review, re-profiling, spliced-site counting, and tier-transition policy for `HirEngine`.

Every optimizing compile carries its execution history forward in a `Plan`. When the runtime re-enters the engine
because compiled code kept leaving or a counting/re-profiling window expired, `StormReviewer` inspects the runtime
counters and `ProfileStore` and produces the next `Plan` (or `None` to stay on the current code).
"""
import types
import typing as ta

from ... import _rt
from ...bytecode.codeattrs import code_bytes
from ...bytecode.decoding import decode as decode_bytecode
from ...clean import EMPTY_DICT
from ...runtime import JitRuntime
from ...utils import dataclasses as dc
from ..profiling.store import ProfileStore
from ..profiling.tags import PROBE_CALLEES
from ..profiling.tags import PROBE_EXECUTIONS
from ..profiling.tags import PROBE_OPERAND_TYPES
from ..profiling.tags import PROBE_RECEIVERS
from ..profiling.tags import SEVERAL
from . import tiers
from .tiers import Tier


##


def _recorded_profile(store: ProfileStore) -> ta.Any:
    from ..profiling.reading import RecordedProfile  # noqa: PLC0415

    return RecordedProfile(store)


def _is_int_operand_types(ot: tuple[type, ...] | None) -> bool:
    if ot is None:
        return False
    if len(ot) == 2:
        return ot[0] is int and ot[1] is int
    return len(ot) == 1 and ot[0] is int


# Times a compile's code has left for the interpreter before something is done about it (the runtime asks again
# every so many). What is done is said by where it left (the runtime counts leaves by the instruction the
# interpreter went on from): an instruction that took a quarter of them is lifted as itself in the next compile -
# its typed form, or the plan under it, is what kept failing - and a guard on the frame after Python ran is
# answered with `observed`. A storm that names nothing new, or the last of MAX_STORMS, sends the function back to
# the first tier, where nothing is taken for granted, and it stays there.
STORM = 64
MAX_STORMS = 8

# a compile held back for want of a callee's profile is made again after this many more calls, at most this often
RETIER_AFTER = 64
MAX_RETIERS = 3

# a function whose specialized site storms on a newly arriving type briefly returns to ENTRY (without hints) to record
# the new type(s) into its ProfileStore before re-optimizing into a polymorphic inline cache, at most this often;
# zero-probe instant upgrades (when cold-path miss recording already populated ProfileStore) get a higher cap up to
# `MAX_RECEIVERS`.
REPROFILE_FOR = 32
MAX_REPROFILES = 2
MAX_INSTANT_REPROFILES = 6

# The ways out of a body spliced in, counted (docs/81). A site whose ways out come to a storm is not given up on
# their number: the function is made again to count the site's executions as well, for COUNT_FOR calls of it (or
# until its next storm), and then: more than one execution in KEEP_ONE_IN took the way out - the splice goes, the
# site is a call; fewer, of at least COUNTED_ENOUGH executions - the splice stays for good and its ways out are not
# counted again. Settled code counts nothing.
KEEP_ONE_IN = 4
COUNTED_ENOUGH = 64
COUNT_FOR = 256

_REPROF_TAGS: tuple[str, ...] = (PROBE_RECEIVERS, PROBE_OPERAND_TYPES, PROBE_CALLEES)
_REPROF_BITS: ta.Mapping[str, int] = frozendict({
    PROBE_RECEIVERS: 0,
    PROBE_OPERAND_TYPES: 1,
    PROBE_CALLEES: 2,
})
_BIT_OPARGS: frozenset[int] = frozenset((1, 3, 7, 9, 12, 14, 16, 20, 22, 25))

# Functions at or above this bytecode size cost seconds per optimizing compile; tighten their re-tier, re-profile, and
# storm recompile budgets so polymorphic mega-functions (e.g. sympy `Mul.flatten`) don't serialize 6-8 consecutive
# ~10s recompiles.
LARGE_CODE_BYTES = 4096
LARGE_MAX_STORMS = 2
LARGE_MAX_RETIERS = 0
LARGE_MAX_REPROFILES = 0
LARGE_MAX_INSTANT_REPROFILES = 1

# Hard per-code ceiling on total optimizing compiles (across storms, instant/probe reprofiles, retiers, and dep
# invalidations) so pathological factories (e.g. per-call local classes sharing one PyCodeObject) always settle rapidly.
MAX_OPT_COMPILES = 12
LARGE_MAX_OPT_COMPILES = 4

_LOAD_FAST_SINGLE: frozenset[str] = frozenset(('LOAD_FAST', 'LOAD_FAST_BORROW', 'LOAD_FAST_CHECK'))
_LOAD_FAST_PAIR: frozenset[str] = frozenset(('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'))
_RECEIVER_OPS: frozenset[str] = frozenset(('LOAD_ATTR', 'STORE_ATTR', 'LOAD_SPECIAL', 'TO_BOOL'))
_CONTROL_FLOW_PREFIXES: tuple[str, ...] = ('JUMP_', 'POP_JUMP_', 'FOR_ITER', 'END_FOR', 'RETURN_', 'RAISE_')


##


@dc.dataclass(frozen=True, slots=True)
class StormPolicy:
    """Localized tuning thresholds for deopt-storm review, re-profiling, counting, and retiering."""

    storm: int = STORM
    max_storms: int = MAX_STORMS
    retier_after: int = RETIER_AFTER
    max_retiers: int = MAX_RETIERS
    reprofile_for: int = REPROFILE_FOR
    max_reprofiles: int = MAX_REPROFILES
    max_instant_reprofiles: int = MAX_INSTANT_REPROFILES
    keep_one_in: int = KEEP_ONE_IN
    counted_enough: int = COUNTED_ENOUGH
    count_for: int = COUNT_FOR
    large_code_bytes: int = LARGE_CODE_BYTES
    max_opt_compiles: int = MAX_OPT_COMPILES


DEFAULT_STORM_POLICY = StormPolicy()


@dc.dataclass(frozen=True, slots=True)
class Plan:
    """The next compile of a function: its tier, and what the function's history says of it."""

    tier: Tier
    # the function stays in this tier whatever the tier's own `then`: nothing asks for it again
    settled: bool = False
    # where the tier may be made from the interpreter's hints (profiling.hints): this compile is - until one has
    # been wrong
    hinted: bool = True
    # a frame that is looked at (the lifter's `observed`), instructions lifted as themselves
    observed: bool = False
    despecialize: frozenset[int] = frozenset()
    big_ints: frozenset[int] = frozenset()
    managed_dict: frozenset[int] = frozenset()
    storms: int = 0
    retiers: int = 0
    # the spliced sites whose executions this compile counts, and those whose ways out are no longer counted
    counted: tuple[int, ...] = ()
    quiet: frozenset[int] = frozenset()
    # watcher-driven dependency elision (disabled for functions whose globals/types/functions keep mutating)
    use_deps: bool = True
    dep_invalidations: int = 0
    # bounded in-tier re-profiling rounds when a Receivers or numeric OperandTypes site storms on a newly-arriving type
    reprofile: tuple[tuple[int, str], ...] = ()
    reprofiles: int = 0
    instant_reprofiles: int = 0
    reprofile_snap: tuple[tuple[int, str, tuple[int, ...] | None], ...] = ()
    # preserve deopt baseline across pure retiers (which splice newly-compiled callees without fixing deopt sites)
    keep_deopt_base: bool = False


@dc.dataclass(frozen=True, slots=True)
class _StormFinding:
    """Classification of a deopt burst across sites and frame guards."""

    sites: frozenset[int]
    frame: bool
    regular_storm: bool
    big_int_early: bool


@dc.dataclass(slots=True)
class _ReviewState:
    """Mutable working snapshot carried through one `StormReviewer.review` decision."""

    prev: ta.Mapping[str, ta.Any] = dc.field() | dc.field_options(repr_fn='short')
    tier: Tier
    state: ta.Mapping[str, ta.Any] = dc.field() | dc.field_options(repr_fn='short')
    before: ta.Mapping[int, int] = dc.field() | dc.field_options(repr_fn='short')
    store: ta.Any = dc.field() | dc.field_options(repr_fn='short')
    delta_deopts: int
    delta_calls: int
    observed: bool
    reprofiling: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    despecialize: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    big_ints: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    int_binary_sites: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    managed_dict: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    inline_attr_sites: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    storms: int
    retiers: int
    reprofiles: int
    instant_reprofiles: int
    opt_compiles: int
    quiet: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    use_deps: bool
    dep_invalidations: int
    is_large: bool = False
    reprofile_done: bool = False
    counts: dict[int, int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    decided: set[int] = dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    counted: tuple[int, ...] = dc.field(default=()) | dc.field_options(repr_fn='short')

    @classmethod
    def from_prev(
            cls,
            prev: ta.Mapping[str, ta.Any],
            tier: Tier,
            state: ta.Mapping[str, ta.Any],
    ) -> _ReviewState:
        reprofiling = frozenset(off for off, _ in prev.get('reprofile_sites', ()))
        return cls(
            prev=prev,
            tier=tier,
            state=state,
            before=prev.get('deopt_sites_at_compile', {}),
            store=prev.get('profile'),
            delta_deopts=state['deopts'] - prev.get('deopts_at_compile', 0),
            delta_calls=state.get('native_calls', 0) - prev.get('native_calls_at_compile', 0),
            observed=bool(prev.get('observed')),
            reprofiling=reprofiling,
            despecialize=frozenset(prev.get('despecialized', ())) - reprofiling,
            big_ints=frozenset(prev.get('big_int_sites', ())),
            int_binary_sites=(
                frozenset(prev.get('reprofile_int_sites', ())) |
                frozenset(prev.get('int_binary_sites', ()))
            ),
            managed_dict=frozenset(prev.get('managed_dict_sites', ())),
            inline_attr_sites=(
                frozenset(prev.get('reprofile_attr_sites', ())) |
                frozenset(prev.get('inline_attr_sites', ()))
            ),
            storms=prev.get('storms', 0),
            retiers=prev.get('retiers', 0),
            reprofiles=int(prev.get('reprofiles', 0)),
            instant_reprofiles=int(prev.get('instant_reprofiles', 0)),
            opt_compiles=int(prev.get('opt_compiles', 0)),
            quiet=frozenset(prev.get('quiet_sites', ())),
            use_deps=bool(prev.get('use_deps', True)),
            dep_invalidations=int(prev.get('dep_invalidations', 0)),
        )

    def make_plan(
            self,
            *,
            counted: tuple[int, ...] | None = None,
            use_deps: bool | None = None,
            dep_invalidations: int | None = None,
            reprofile: tuple[tuple[int, str], ...] = (),
            reprofiles: int | None = None,
            instant_reprofiles: int | None = None,
            reprofile_snap: tuple[tuple[int, str, tuple[int, ...] | None], ...] = (),
            keep_deopt_base: bool = False,
            preserve_reprofile: bool = False,
    ) -> Plan:
        if preserve_reprofile and self.reprofiling and not self.reprofile_done:
            reprofile = tuple(self.prev.get('reprofile_sites', ()))
            reprofile_snap = tuple(self.prev.get('reprofile_snap', ()))

        return Plan(
            self.tier,
            observed=self.observed,
            despecialize=self.despecialize,
            big_ints=self.big_ints,
            managed_dict=self.managed_dict,
            storms=self.storms,
            retiers=self.retiers,
            counted=self.counted if counted is None else counted,
            quiet=self.quiet,
            use_deps=self.use_deps if use_deps is None else use_deps,
            dep_invalidations=self.dep_invalidations if dep_invalidations is None else dep_invalidations,
            reprofile=reprofile,
            reprofiles=self.reprofiles if reprofiles is None else reprofiles,
            instant_reprofiles=self.instant_reprofiles if instant_reprofiles is None else instant_reprofiles,
            reprofile_snap=reprofile_snap,
            keep_deopt_base=keep_deopt_base,
        )


##


class StormReviewer:
    """Evaluates runtime deopt/profile counters to plan the next compile for a code object."""

    def __init__(self, policy: StormPolicy = DEFAULT_STORM_POLICY) -> None:
        super().__init__()

        self._policy = policy

    @property
    def policy(self) -> StormPolicy:
        return self._policy

    # First-tier review (non-speculating tier promoting or retrying after a wrong hint)

    def review_first_tier(
            self,
            code: types.CodeType,
            prev: ta.Mapping[str, ta.Any],
            tier: Tier,
            *,
            runtime: JitRuntime,
            left: bool,
    ) -> tuple[Plan | None, bool]:
        """
        Review a non-speculating tier (`hir_first`) when asked about again.
        Returns `(plan, hint_was_wrong)`.
        """

        p = self._policy
        obs_now = bool(prev.get('observed'))
        big_ints_now = frozenset(prev.get('big_int_sites', ()))
        st_now = _rt.get_code_state(code)
        before_now = prev.get('deopt_sites_at_compile', {})
        delta_first = st_now['deopts'] - prev.get('deopts_at_compile', 0)

        if delta_first >= p.storm:
            stormed_now = frozenset(
                off
                for off, n in st_now['deopt_sites'].items()
                if n - before_now.get(off, 0) >= p.storm // 4
            )
            if (
                not obs_now and
                stormed_now &
                (frozenset(prev.get('frame_guards', ())) - frozenset(prev.get('site_leaves', ())))
            ):
                obs_now = True

        if delta_first > 0:
            store_now = prev.get('profile')
            int_bin_now = frozenset(prev.get('int_binary_sites', ()))
            if isinstance(store_now, ProfileStore) and int_bin_now:
                rp_now = _recorded_profile(store_now)
                ovf = frozenset(
                    off
                    for off in int_bin_now
                    if (
                        off not in big_ints_now and
                        st_now['deopt_sites'].get(off, 0) - before_now.get(off, 0) >= 1 and
                        _is_int_operand_types(rp_now.operand_types(off))
                    )
                )
                if ovf:
                    big_ints_now |= ovf

                    # A 59-bit overflow in `hir_first` signals wide-int bitset/64-bit math in this function:
                    # pre-seed bitwise/shift bytecode offsets so the first OPTIMIZING compile doesn't storm.
                    decoded = decode_bytecode(
                        code,
                        refuse_instrumented=not runtime.compiles_under_monitoring(code),
                    )
                    bit_offs = frozenset(
                        ins.offset
                        for ins in decoded.instrs
                        if (
                            ins.opinfo.name == 'UNARY_INVERT' or
                            (ins.opinfo.name == 'BINARY_OP' and ins.oparg in _BIT_OPARGS)
                        )
                    )
                    if bit_offs and (ovf & bit_offs or len(bit_offs) <= 32):
                        big_ints_now |= bit_offs

        if prev.get('hints') and left:
            # Code made from the interpreter's hints has left for the interpreter: a hint was wrong. What an
            # execution did after it left was not recorded, so what was recorded leans the hint's way - not
            # something to make the next tier from. The same tier again, from nothing, to run - and record -
            # for as long again.
            # (If a frame-guard storm already happened, carry `observed=True` right away.)
            return Plan(
                tier,
                hinted=False,
                observed=obs_now,
                storms=prev.get('storms', 0),
                despecialize=frozenset(prev.get('despecialized', ())),
                big_ints=big_ints_now,
                managed_dict=frozenset(prev.get('managed_dict_sites', ())),
                quiet=frozenset(prev.get('quiet_sites', ())),
                use_deps=bool(prev.get('use_deps', True)),
                dep_invalidations=int(prev.get('dep_invalidations', 0)),
                reprofiles=int(prev.get('reprofiles', 0)),
            ), True

        if tier.then is not None and not prev.get('settled'):
            return Plan(
                tiers.TIERS[tier.then],
                observed=obs_now,
                despecialize=frozenset(prev.get('despecialized', ())),
                big_ints=big_ints_now,
                managed_dict=frozenset(prev.get('managed_dict_sites', ())),
                storms=prev.get('storms', 0),
                quiet=frozenset(prev.get('quiet_sites', ())),
                use_deps=bool(prev.get('use_deps', True)),
                dep_invalidations=int(prev.get('dep_invalidations', 0)),
                reprofiles=int(prev.get('reprofiles', 0)),
            ), False

        return None, False

    # Speculating-tier review

    def review(
            self,
            code: types.CodeType,
            prev: ta.Mapping[str, ta.Any],
            *,
            runtime: JitRuntime | None = None,
    ) -> Plan | None:
        """
        What to do about code made from a profile that the runtime asks about again - because it keeps leaving for
        the interpreter, or because the count it was attached with has run out. None: nothing.
        """

        tier = tiers.BY_KIND[str(prev.get('kind'))]
        state = _rt.get_code_state(code)
        rs = _ReviewState.from_prev(prev, tier, state)
        rs.is_large = (
            self._policy.large_code_bytes > 0 and
            len(code_bytes(code)) >= self._policy.large_code_bytes
        )

        if self._callee_invalidated(prev, runtime):
            return rs.make_plan(counted=())

        self._review_reprofile_and_counts(rs)

        deps = prev.get('deps')
        if deps is not None and not deps.is_valid():
            inv = rs.dep_invalidations + 1
            return rs.make_plan(
                use_deps=inv <= 2,
                dep_invalidations=inv,
                preserve_reprofile=True,
            )

        finding = self._identify_storm(rs)
        if (
            finding.regular_storm or
            (
                finding.big_int_early and
                bool(finding.sites & (rs.int_binary_sites - rs.big_ints))
            )
        ):
            return self._review_storm(code, rs, finding)

        if (
            (rs.counts is not None and (rs.decided or rs.delta_calls >= self._policy.count_for)) or
            (rs.reprofiling and rs.reprofile_done)
        ):
            # (the count's or re-profile's time is up with no storm: read above, and re-optimized)
            return rs.make_plan(preserve_reprofile=True)

        if rs.counts is not None or rs.reprofiling:
            # Woke up early (e.g. an unrelated site's deopts) before the counting/reprofiling window elapsed and
            # nothing was ready to decide: keep running the current code so the measurement window completes.
            return None

        return self._try_retier(rs)

    #

    @staticmethod
    def _callee_invalidated(prev: ta.Mapping[str, ta.Any], runtime: JitRuntime | None) -> bool:
        prev_callees: ta.Mapping[types.CodeType, ta.Any] = prev.get('callee_profiles', {})
        if runtime is None or not prev_callees:
            return False

        prev_c_big: ta.Mapping[types.CodeType, ta.Sequence[int]] = prev.get('callee_big_ints', {})
        prev_c_despec: ta.Mapping[types.CodeType, ta.Sequence[int]] = prev.get('callee_despecialized', {})
        prev_c_md: ta.Mapping[types.CodeType, ta.Sequence[int]] = prev.get('callee_managed_dict', {})
        prev_c_rev: ta.Mapping[types.CodeType, int] = prev.get('callee_splice_rev', {})

        for callee_code in prev_callees:
            callee_md = runtime.get_compiled_metadata(callee_code)
            if callee_md is None:
                continue

            now_big = frozenset(callee_md.get('big_int_sites', ()))
            c_reprof = frozenset(off for off, _ in callee_md.get('reprofile_sites', ()))
            now_despec = frozenset(callee_md.get('despecialized', ())) - c_reprof
            now_md = frozenset(callee_md.get('managed_dict_sites', ()))
            now_rev = int(callee_md.get('splice_rev', 0))
            if (
                (now_big - frozenset(prev_c_big.get(callee_code, ()))) or
                (now_despec - frozenset(prev_c_despec.get(callee_code, ()))) or
                (now_md - frozenset(prev_c_md.get(callee_code, ()))) or
                (now_rev > prev_c_rev.get(callee_code, 0))
            ):
                return True

        return False

    @staticmethod
    def _counts(prev: ta.Mapping[str, ta.Any]) -> dict[int, int] | None:
        """In code made to count some of its sites' executions (docs/81): site -> how often it has run. Else None."""

        counted = prev.get('counted_sites')
        store = prev.get('profile')
        if not counted or not isinstance(store, ProfileStore):
            return None

        base = prev.get('counts_at_compile', {})
        out: dict[int, int] = {}
        for site in counted:
            words = store.read(PROBE_EXECUTIONS, site)
            out[site] = (words[0] if words else 0) - base.get(site, 0)

        return out

    @staticmethod
    def _build_reprof_map(prev: ta.Mapping[str, ta.Any], despecialize: frozenset[int]) -> dict[int, str]:
        reprof_map: dict[int, str] = {}
        for entry in prev.get('reprofilable_sites', ()):
            if isinstance(entry, int):
                off = entry >> 2
                pname = _REPROF_TAGS[entry & 3]
            else:
                off, pname = entry
            if off not in despecialize:
                reprof_map[off] = pname
        return reprof_map

    def _review_reprofile_and_counts(self, rs: _ReviewState) -> None:
        p = self._policy
        if rs.reprofiling and isinstance(rs.store, ProfileStore):
            prev_snap = rs.prev.get('reprofile_snap', ())
            rs.reprofile_done = (
                rs.delta_calls >= p.reprofile_for or
                (bool(prev_snap) and all(rs.store.read(pname, off) != old for off, pname, old in prev_snap))
            )
            if rs.reprofile_done:
                rp_now = _recorded_profile(rs.store)
                for off, pname, old in prev_snap:
                    if (
                        pname == PROBE_OPERAND_TYPES and
                        off in rs.int_binary_sites and
                        off not in rs.big_ints and
                        (_is_int_operand_types(rp_now.operand_types(off)) or rs.store.read(pname, off) == old)
                    ):
                        rs.big_ints |= {off}

                    elif rs.store.read(pname, off) == old:
                        if pname == PROBE_RECEIVERS and off in rs.inline_attr_sites and off not in rs.managed_dict:
                            rs.managed_dict |= {off}
                        else:
                            rs.despecialize |= {off}

        # Code made to count (docs/81): each counted site's ways out, held against how often it ran. More than
        # one in KEEP_ONE_IN, and the splice is given up - the site is a call from now on. Fewer, of enough
        # executions to say, and it is kept for good: its ways out are not counted any more.
        counts = self._counts(rs.prev)
        rs.counts = counts
        if counts is None:
            return

        for site, ran in counts.items():
            out = rs.state['deopt_sites'].get(site, 0) - rs.before.get(site, 0)
            if out * p.keep_one_in > ran and (rs.delta_calls >= p.count_for or out >= 8):
                rs.decided.add(site)
                if site in rs.inline_attr_sites and site not in rs.managed_dict:
                    rs.managed_dict |= {site}
                else:
                    rs.despecialize |= {site}

            elif ran >= p.counted_enough:
                rs.decided.add(site)
                rs.quiet |= {site}

            elif (ran == 0 and out == 0) or rs.delta_calls < p.count_for:
                rs.counted = (*rs.counted, site)

            else:
                rs.decided.add(site)

    def _identify_storm(self, rs: _ReviewState) -> _StormFinding:
        p = self._policy
        delta_deopts = rs.delta_deopts
        delta_calls = rs.delta_calls
        early_storm = delta_deopts >= 24 and delta_calls >= 24 and delta_deopts * 4 >= delta_calls * 3
        big_int_early = (
            delta_deopts >= 24 and
            delta_deopts < p.storm // 2 and
            not rs.reprofiling and
            bool(rs.int_binary_sites - rs.big_ints)
        )
        site_thresh = (
            max(6, delta_deopts // 4)
            if ((early_storm or big_int_early) and delta_deopts < p.storm // 2) else
            p.storm // 4
        )
        stormed = (
            frozenset(off for off, n in rs.state['deopt_sites'].items() if n - rs.before.get(off, 0) >= site_thresh)
            if (delta_deopts >= p.storm // 2 or early_storm or big_int_early) else
            frozenset()
        )
        sites = (
            (stormed & frozenset(rs.prev.get('site_leaves', ()))) -
            rs.despecialize -
            rs.quiet -
            rs.decided -
            rs.reprofiling
        )
        frame = bool((stormed - sites) & frozenset(rs.prev.get('frame_guards', ())))

        if not sites and not frame and delta_deopts >= p.storm:
            # Multi-site storm fallback: when 5+ sites split a full storm evenly, prompt detachment halts deopts
            # near `STORM` so no single site reaches `STORM // 4`. Attribute to candidate leaf sites (or frame
            # guards) when they account for at least half the storm instead of falsely setting `observed`/demoting.
            leaf_candidates = (
                frozenset(rs.prev.get('site_leaves', ())) -
                rs.despecialize -
                rs.quiet -
                rs.decided -
                rs.reprofiling
            )
            leaf_deltas = {
                off: d
                for off, n in rs.state['deopt_sites'].items()
                if off in leaf_candidates and (d := n - rs.before.get(off, 0)) >= 4
            }
            if leaf_deltas and sum(leaf_deltas.values()) >= delta_deopts // 2:
                rel_thresh = max(4, max(leaf_deltas.values()) // 2)
                sites = frozenset(off for off, d in leaf_deltas.items() if d >= rel_thresh)
            else:
                fg_candidates = frozenset(rs.prev.get('frame_guards', ()))
                fg_sum = sum(
                    d
                    for off, n in rs.state['deopt_sites'].items()
                    if off in fg_candidates and (d := n - rs.before.get(off, 0)) >= 4
                )
                if fg_sum >= delta_deopts // 2:
                    frame = True

        regular_storm = delta_deopts >= p.storm or (
            (delta_deopts >= p.storm // 2 or early_storm) and
            bool(sites or frame)
        )
        return _StormFinding(
            sites=sites,
            frame=frame,
            regular_storm=regular_storm,
            big_int_early=big_int_early,
        )

    def _max_storms(self, rs: _ReviewState) -> int:
        return min(self._policy.max_storms, LARGE_MAX_STORMS) if rs.is_large else self._policy.max_storms

    def _max_retiers(self, rs: _ReviewState) -> int:
        return min(self._policy.max_retiers, LARGE_MAX_RETIERS) if rs.is_large else self._policy.max_retiers

    def _max_reprofiles(self, rs: _ReviewState) -> int:
        return min(self._policy.max_reprofiles, LARGE_MAX_REPROFILES) if rs.is_large else self._policy.max_reprofiles

    def _max_instant_reprofiles(self, rs: _ReviewState) -> int:
        return (
            min(self._policy.max_instant_reprofiles, LARGE_MAX_INSTANT_REPROFILES)
            if rs.is_large else
            self._policy.max_instant_reprofiles
        )

    def _max_opt_compiles(self, rs: _ReviewState) -> int:
        return (
            min(self._policy.max_opt_compiles, LARGE_MAX_OPT_COMPILES)
            if rs.is_large else
            self._policy.max_opt_compiles
        )

    @staticmethod
    def _is_receiver_several(store: ta.Any, off: int) -> bool:
        if not isinstance(store, ProfileStore):
            return False
        words = store.read(PROBE_RECEIVERS, off)
        return bool(words and words[-1] == SEVERAL)

    @staticmethod
    def _is_megamorphic_without_common_base(store: ta.Any, off: int) -> bool:
        """
        True when a `Receivers` site has already overflowed to `SEVERAL` and its recorded sample types share no
        common non-`object` base class (e.g. independent per-call local classes), so subtype specialization cannot
        cover it and further PIC/reprofile rounds will only churn.
        """

        if not isinstance(store, ProfileStore):
            return False
        words = store.read(PROBE_RECEIVERS, off)
        if not words or words[-1] != SEVERAL:
            return False
        samples = _recorded_profile(store).receiver_sample_types(off)
        if samples is None or len(samples) < 2:
            return True
        common = set(samples[0].__mro__)
        for cls in samples[1:]:
            common &= set(cls.__mro__)
        common.discard(object)
        return not common

    @staticmethod
    def _has_receiver_type_miss(
            rs: _ReviewState,
            off: int,
            reprof_map: ta.Mapping[int, str],
            miss_store: ta.Any,
    ) -> bool:
        if reprof_map.get(off) != PROBE_RECEIVERS:
            return False
        if (
            isinstance(miss_store, ProfileStore) and
            miss_store.address_and_count(PROBE_RECEIVERS, off)[0] != 0 and
            any(miss_store.read(PROBE_RECEIVERS, off) or ())
        ):
            return True
        return StormReviewer._is_receiver_several(rs.store, off)

    @staticmethod
    def _is_poly_receiver_site(
            rs: _ReviewState,
            off: int,
            reprof_map: ta.Mapping[int, str],
            miss_store: ta.Any,
    ) -> bool:
        if reprof_map.get(off) != PROBE_RECEIVERS:
            return False
        if StormReviewer._has_receiver_type_miss(rs, off, reprof_map, miss_store):
            return True
        if isinstance(rs.store, ProfileStore):
            words = rs.store.read(PROBE_RECEIVERS, off)
            if words and sum(1 for w in words if w != 0) >= 2:
                return True
        return False

    @staticmethod
    def _load_fast_tos_slot(instr: ta.Any) -> int | None:
        name = instr.opinfo.name
        if name in _LOAD_FAST_SINGLE:
            return int(instr.oparg)
        if name in _LOAD_FAST_PAIR:
            return int(instr.oparg & 0xF)
        return None

    @staticmethod
    def _same_local_receiver_siblings(
            code: types.CodeType,
            trigger_sites: frozenset[int],
            reprof_map: ta.Mapping[int, str],
    ) -> frozenset[int]:
        """
        Find non-despecialized `Receivers` sites in `code` whose receiver object comes from the exact same `LOAD_FAST*`
        local slot as any site in `trigger_sites` (e.g. sibling `self.*` accesses in a per-call local-class method).
        """

        if not trigger_sites:
            return frozenset()
        decoded = decode_bytecode(code, refuse_instrumented=False)
        instrs = decoded.instrs
        slot_by_off: dict[int, int] = {}
        for i, ins in enumerate(instrs):
            opname = ins.opinfo.name
            if opname not in _RECEIVER_OPS or i == 0:
                continue
            prev = instrs[i - 1]
            slot = StormReviewer._load_fast_tos_slot(prev)
            if slot is not None:
                slot_by_off[ins.offset] = slot
            elif prev.opinfo.name == 'COPY' and prev.oparg == 1 and i >= 2:
                slot2 = StormReviewer._load_fast_tos_slot(instrs[i - 2])
                if slot2 is not None:
                    slot_by_off[ins.offset] = slot2
            elif opname == 'STORE_ATTR' and prev.opinfo.name == 'SWAP' and prev.oparg == 2:
                # Augmented attribute assignment (`self.x += expr`): `LOAD_FAST_BORROW; COPY 1; LOAD_ATTR x; ...;
                # SWAP 2; STORE_ATTR x`.
                want_name = ins.oparg
                lo = max(1, i - 10)
                for j in range(i - 2, lo - 1, -1):
                    cand = instrs[j]
                    cname = cand.opinfo.name
                    if cname.startswith(_CONTROL_FLOW_PREFIXES):
                        break
                    if (
                        cname == 'COPY' and
                        cand.oparg == 1 and
                        j + 1 < i and
                        instrs[j + 1].opinfo.name == 'LOAD_ATTR' and
                        (instrs[j + 1].oparg >> 1) == want_name
                    ):
                        slot3 = StormReviewer._load_fast_tos_slot(instrs[j - 1])
                        if slot3 is not None:
                            slot_by_off[ins.offset] = slot3
                        break

        trigger_slots = {slot_by_off[off] for off in trigger_sites if off in slot_by_off}
        if not trigger_slots:
            return frozenset()
        return frozenset(
            off
            for off, pname in reprof_map.items()
            if pname == PROBE_RECEIVERS and slot_by_off.get(off) in trigger_slots
        )

    def _review_storm(self, code: types.CodeType, rs: _ReviewState, finding: _StormFinding) -> Plan | None:
        sites = finding.sites
        frame = finding.frame
        regular_storm = finding.regular_storm

        reprof_map = self._build_reprof_map(rs.prev, rs.despecialize)
        miss_store = rs.prev.get('miss_store')
        spliced_set = frozenset(rs.prev.get('spliced_sites', ()))
        max_inst_reprof = self._max_instant_reprofiles(rs)
        max_opt = self._max_opt_compiles(rs)

        if regular_storm and rs.counts is None:
            # If a spliced dynamic call site recorded a callee miss in `miss_store` (`GuardIs` missed because a
            # new function arrived, not because the spliced body exited), let it merge & upgrade directly to
            # `_call_poly_profiled` instead of burning a `COUNT_FOR = 256` counting compile.
            callee_miss_upgradable = (
                frozenset(
                    off
                    for off in (sites & spliced_set)
                    if (
                        reprof_map.get(off) == PROBE_CALLEES and
                        isinstance(rs.store, ProfileStore) and
                        isinstance(miss_store, ProfileStore) and
                        rs.instant_reprofiles < max_inst_reprof and
                        rs.opt_compiles < max_opt and
                        miss_store.address_and_count(PROBE_CALLEES, off)[0] != 0 and
                        any(miss_store.read(PROBE_CALLEES, off) or ())
                    )
                )
                if not rs.reprofiling else frozenset()
            )
            # The ways out of a body spliced in are not leaves of this code - it goes on - and a count of
            # them says nothing without the count of what did not take them: the function is made again
            # to count those sites, for a while, and the rest is decided when that is read (above).
            rs.counted = tuple(sorted((sites & spliced_set) - callee_miss_upgradable))
            sites = sites - frozenset(rs.counted)

        for off in spliced_set:
            if off not in sites:
                reprof_map.pop(off, None)

        # Compact-range (>59-bit) int overflow on IntBinary/UnboxInt when profile only saw ints: promote directly
        # to `big_ints` (`IntBitop`/`IntArithObj`) in one compile without spending a reprofiling round.
        sites, promoted_big = self._promote_big_ints(rs, sites)
        if promoted_big and (not regular_storm or (not sites and not frame and not rs.counted)):
            return rs.make_plan()

        if not regular_storm:
            return None

        reprof_candidates = (
            sites & frozenset(reprof_map)
            if rs.counts is None and not rs.counted and not rs.reprofiling and isinstance(rs.store, ProfileStore) else
            frozenset()
        )
        sites, reprof_candidates, direct_md = self._merge_misses_and_direct_md(
            rs,
            sites,
            reprof_candidates,
            reprof_map,
            miss_store,
        )
        if direct_md and not sites and not frame and not rs.counted:
            return rs.make_plan()

        # If any storming `Receivers` site just overflowed to `SEVERAL` with unrelated receiver classes (no common
        # non-`object` base, e.g. per-call local classes), despecialize it and all sibling `Receivers` sites on the
        # same local variable in one shot instead of churning through PIC upgrades and one-site-at-a-time storms.
        mega_recv = frozenset(
            off
            for off in reprof_candidates
            if (
                reprof_map.get(off) == PROBE_RECEIVERS and
                self._is_megamorphic_without_common_base(rs.store, off)
            )
        )
        if mega_recv:
            cascade = mega_recv | self._same_local_receiver_siblings(code, mega_recv, reprof_map)
            rs.despecialize |= cascade
            sites = sites - cascade
            reprof_candidates = reprof_candidates - cascade
            if not sites and not frame and not rs.counted:
                rs.storms += 1
                if rs.storms > self._max_storms(rs) or rs.opt_compiles >= max_opt:
                    return Plan(tiers.ENTRY, settled=True, observed=True, storms=rs.storms)
                return rs.make_plan(preserve_reprofile=True)

        reprof_plan = self._maybe_reprofile(code, rs, sites, frame, reprof_candidates, reprof_map, miss_store)
        if reprof_plan is not None:
            return reprof_plan

        promote_md_direct = frozenset(
            off
            for off in (sites & rs.inline_attr_sites - rs.managed_dict)
            if not self._has_receiver_type_miss(rs, off, reprof_map, miss_store)
        )
        if promote_md_direct:
            rs.managed_dict |= promote_md_direct
            sites = sites - promote_md_direct

        if (
            sites or
            frame or
            not (
                rs.counted or
                rs.decided or
                rs.reprofiling or
                promote_md_direct or
                direct_md or
                promoted_big or
                mega_recv
            )
        ):
            rs.storms += 1
            if rs.storms > self._max_storms(rs) or rs.opt_compiles >= max_opt or (not sites and rs.observed):
                # nothing more a compile from a profile can do: the first tier, with nothing asked of the
                # frame either (what it kept leaving at may have been just that)
                return Plan(tiers.ENTRY, settled=True, observed=True, storms=rs.storms)

            # When a polymorphic/megamorphic receiver site gives up and despecializes (not monomorphic `_SubDict`),
            # cascade to sibling `Receivers` sites reading the exact same local slot so multi-attribute methods on
            # per-call local classes settle in one compile instead of cascading one site per storm.
            poly_despec = frozenset(
                off
                for off in sites
                if self._is_poly_receiver_site(rs, off, reprof_map, miss_store)
            )
            if poly_despec:
                sites = sites | self._same_local_receiver_siblings(code, poly_despec, reprof_map)

            # An instruction named is lifted as itself from now on. And where the guard after a call is
            # what left - or nothing was named at all - the wager every call is followed by is taken back:
            # that nothing looked at the frame meanwhile (the lifter's `observed`). A frame an exception
            # passes through, or one something walks the stack past, loses it every time.
            rs.despecialize |= sites
            if frame or not (sites or promote_md_direct or direct_md or promoted_big or mega_recv):
                rs.observed = True

        elif (
            rs.reprofiling and
            not (rs.counted or rs.decided or promote_md_direct or direct_md or promoted_big or mega_recv)
        ):
            # Stormed site(s) are already actively reprofiling and no other site changed: keep the attached
            # recording entry running instead of burning an identical no-op recompile.
            return None

        return rs.make_plan(preserve_reprofile=True)

    @staticmethod
    def _promote_big_ints(rs: _ReviewState, sites: frozenset[int]) -> tuple[frozenset[int], bool]:
        if not (isinstance(rs.store, ProfileStore) and rs.int_binary_sites and not rs.reprofiling):
            return sites, False

        rp_check = _recorded_profile(rs.store)
        direct_big = frozenset(
            off
            for off in (sites & rs.int_binary_sites)
            if off not in rs.big_ints and _is_int_operand_types(rp_check.operand_types(off))
        )
        if not direct_big:
            return sites, False

        # Promote only the specific site(s) that overflowed `[-2**59, 2**59 - 1]`. Dataflow in `ArithLifter`
        # propagates wide ints to immediate consumers while `IntMask` breaks contagion at compact `& mask` sites,
        # avoiding blanket promotion of unrelated 32-bit/59-bit loops in the same function.
        rs.big_ints |= direct_big
        return sites - direct_big, True

    def _merge_misses_and_direct_md(
            self,
            rs: _ReviewState,
            sites: frozenset[int],
            reprof_candidates: frozenset[int],
            reprof_map: ta.Mapping[int, str],
            miss_store: ta.Any,
    ) -> tuple[frozenset[int], frozenset[int], frozenset[int]]:
        if (
            reprof_candidates and
            isinstance(rs.store, ProfileStore) and
            isinstance(miss_store, ProfileStore) and
            rs.instant_reprofiles < self._max_instant_reprofiles(rs)
        ):
            for off in reprof_candidates:
                rs.store.merge_miss(miss_store, reprof_map[off], off)
                if (
                    reprof_map[off] == PROBE_RECEIVERS and
                    miss_store.address_and_count(PROBE_OPERAND_TYPES, off)[0] != 0
                ):
                    rs.store.merge_miss(miss_store, PROBE_OPERAND_TYPES, off)

        # If an inline_attr_site had cold-path miss recording armed and recorded ZERO type misses, the storm was
        # caused by `valid == 0` (materialized managed dict) rather than a new receiver type: promote directly to
        # `managed_dict` in one compile instead of spending a wasted probe-reprofile round.
        direct_md = (
            frozenset(
                off
                for off in (reprof_candidates & (rs.inline_attr_sites - rs.managed_dict))
                if (
                    reprof_map[off] == PROBE_RECEIVERS and
                    isinstance(miss_store, ProfileStore) and
                    miss_store.address_and_count(PROBE_RECEIVERS, off)[0] != 0 and
                    not any(miss_store.read(PROBE_RECEIVERS, off) or ())
                )
            )
            if reprof_candidates and rs.inline_attr_sites - rs.managed_dict else
            frozenset()
        )
        if direct_md:
            rs.managed_dict |= direct_md
            sites = sites - direct_md
            reprof_candidates = reprof_candidates - direct_md

        return sites, reprof_candidates, direct_md

    def _maybe_reprofile(
            self,
            code: types.CodeType,
            rs: _ReviewState,
            sites: frozenset[int],
            frame: bool,
            reprof_candidates: frozenset[int],
            reprof_map: ta.Mapping[int, str],
            miss_store: ta.Any,
    ) -> Plan | None:
        if not reprof_candidates or not isinstance(rs.store, ProfileStore):
            return None

        max_opt = self._max_opt_compiles(rs)
        if rs.opt_compiles >= max_opt:
            return None

        raw_snaps = rs.prev.get('compile_snaps')
        compile_snaps: ta.Mapping[int, bytes] = (
            dict(zip(raw_snaps[::2], raw_snaps[1::2]))
            if isinstance(raw_snaps, tuple) else
            (raw_snaps or EMPTY_DICT)
        )
        max_inst_reprof = self._max_instant_reprofiles(rs)
        already_updated = (
            frozenset(
                off
                for off in reprof_candidates
                if (
                    (
                        (skey := (off << 2) | _REPROF_BITS[reprof_map[off]]) in compile_snaps and
                        rs.store.read_bytes(reprof_map[off], off) != compile_snaps[skey]
                    ) or
                    (
                        reprof_map[off] == PROBE_RECEIVERS and
                        (okey := (off << 2) | _REPROF_BITS[PROBE_OPERAND_TYPES]) in compile_snaps and
                        rs.store.read_bytes(PROBE_OPERAND_TYPES, off) != compile_snaps[okey]
                    )
                )
            )
            if rs.instant_reprofiles < max_inst_reprof else
            frozenset()
        )
        if already_updated and already_updated == reprof_candidates:
            # Cold-path miss recording (or concurrent execution) already populated new type(s) into ProfileStore:
            # recompile OPTIMIZING immediately with zero probe round.
            demote = self._apply_remaining_give_up(code, rs, sites - already_updated, frame, reprof_map, miss_store)
            if demote is not None:
                return demote
            return rs.make_plan(instant_reprofiles=rs.instant_reprofiles + 1)

        # Once instant reprofiles are already exhausted (6+ type widenings) or all candidates are already at `SEVERAL`,
        # don't burn 2-compile probe-reprofile rounds that can only widen further or churn.
        if rs.instant_reprofiles >= max_inst_reprof or rs.reprofiles >= self._max_reprofiles(rs):
            return None

        can_reprofile = frozenset(
            off
            for off in reprof_candidates
            if not (reprof_map.get(off) == PROBE_RECEIVERS and self._is_receiver_several(rs.store, off))
        )
        if not can_reprofile:
            return None

        demote = self._apply_remaining_give_up(code, rs, sites - can_reprofile, frame, reprof_map, miss_store)
        if demote is not None:
            return demote

        reprof_receivers = any(reprof_map[off] == PROBE_RECEIVERS for off in can_reprofile)
        reprof_ops = any(reprof_map[off] == PROBE_OPERAND_TYPES for off in can_reprofile)
        reprof_callees = any(reprof_map[off] == PROBE_CALLEES for off in can_reprofile)
        reprofile = tuple(sorted(
            (off, pname)
            for off, pname in reprof_map.items()
            if (
                off in can_reprofile or
                (reprof_receivers and pname == PROBE_RECEIVERS) or
                (reprof_ops and pname == PROBE_OPERAND_TYPES) or
                (reprof_callees and pname == PROBE_CALLEES)
            )
        ))
        reprofile_snap = tuple(
            (off, reprof_map[off], rs.store.read(reprof_map[off], off))
            for off in sorted(can_reprofile)
        )
        return rs.make_plan(
            reprofile=reprofile,
            reprofiles=rs.reprofiles + 1,
            reprofile_snap=reprofile_snap,
        )

    def _apply_remaining_give_up(
            self,
            code: types.CodeType,
            rs: _ReviewState,
            give_up: frozenset[int],
            frame: bool,
            reprof_map: ta.Mapping[int, str],
            miss_store: ta.Any,
    ) -> Plan | None:
        promote_md = frozenset(
            off
            for off in (give_up & rs.inline_attr_sites - rs.managed_dict)
            if not self._has_receiver_type_miss(rs, off, reprof_map, miss_store)
        )
        if promote_md:
            rs.managed_dict |= promote_md
            give_up = give_up - promote_md

        if give_up or frame:
            rs.storms += 1
            if rs.storms > self._max_storms(rs) or rs.opt_compiles >= self._max_opt_compiles(rs):
                return Plan(tiers.ENTRY, settled=True, observed=True, storms=rs.storms)
            poly_give_up = frozenset(
                off
                for off in give_up
                if self._is_poly_receiver_site(rs, off, reprof_map, miss_store)
            )
            if poly_give_up:
                give_up = give_up | self._same_local_receiver_siblings(code, poly_give_up, reprof_map)
            rs.despecialize |= give_up
            if frame:
                rs.observed = True

        return None

    def _try_retier(self, rs: _ReviewState) -> Plan | None:
        max_retiers = self._max_retiers(rs)
        if max_retiers <= 0 or rs.opt_compiles >= self._max_opt_compiles(rs):
            return None
        if rs.prev.get('held_back') and rs.retiers < max_retiers:
            rs.retiers += 1  # (compiled again: its callees may have profiles by now)
            return rs.make_plan(keep_deopt_base=True)

        fl_waits = rs.prev.get('fl_wait_states')
        ub_waits = rs.prev.get('ub_wait_states')
        ub_ready = False
        if ub_waits:
            if rs.prev.get('ub_wait_all'):
                ub_ready = (
                    rs.retiers == 0 and
                    all(_rt.state_unboxed_sig(sa) != 0 for sa in ub_waits) and
                    any(_rt.state_unboxed_sig(sa) > 0 for sa in ub_waits)
                )
            else:
                ub_ready = rs.retiers < max_retiers and any(_rt.state_unboxed_sig(sa) > 0 for sa in ub_waits)

        fl_ready = bool(
            rs.retiers < max_retiers and
            fl_waits and
            rs.prev.get('frameless_offset') is None and
            all(_rt.state_frameless_status(sa) == 1 for sa in fl_waits),
        )
        if fl_ready or ub_ready:
            rs.retiers += 1
            return rs.make_plan(keep_deopt_base=True)

        return None


# Pre-populate `dc.replace` field-name cache for `Plan` on import (clean heap) so worker threads never allocate
# `_FieldNames` NamedTuples into temporary compiler segments.
dc.replace(Plan(tiers.ENTRY))
