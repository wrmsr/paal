"""
The hir engine, as the runtime sees it (paal.engines).

Every compile request of a session is this engine's to serve, and every compile it makes is its own (docs/84). A
function starts in the first tier (runtime.tiers): every instruction as itself, and what its code sees recorded
(profiling). When that code has run a while the runtime asks again, and the function is made in the next tier -
from what was recorded. What happens to it after that is its own history, kept with its code: an instruction
whose typed form keeps failing is lifted as itself the next time, a frame that turns out to be looked at is
treated as one, a body spliced in whose ways out are taken is counted and given up.

What the engine cannot compile, it does not hand to another engine. A function the first tier refuses is the
interpreter's. A function the next tier refuses keeps its first-tier code; one whose optimized code keeps
leaving, past what a recompile can answer, goes back to the first tier for good.
"""
import threading
import time
import types
import typing as ta
import weakref

from ... import _rt
from ...bytecode.codeattrs import warm_code_attrs
from ...clean import EMPTY_DICT
from ...clean import clone_clean
from ...clean import clone_clean_metadata
from ...clean import format_exc_clean
from ...clean import is_scratch_thread
from ...compiler import CompileFailure
from ...compiler import format_instructions
from ...runtime import CodeMap
from ...runtime import JitRuntime
from ...symbols import SymbolTable
from ...targets import get_native_target
from ...utils import dataclasses as dc
from ..lifting.errors import HirUnsupportedError
from ..lifting.tracking import SplicedSites
from ..lowering.entries import has_direct_entry
from ..lowering.entries import stubs
from ..profiling.hints import InterpreterHints
from ..profiling.hints import take as take_hints
from ..profiling.kinds.callees import Callees
from ..profiling.kinds.executions import Executions
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.receivers import Receivers
from ..profiling.probes import the
from ..profiling.profile import EmptyProfile
from ..profiling.profile import Profile
from ..profiling.reading import RecordedProfile
from ..profiling.recording import Recording
from ..profiling.store import ProfileStore
from ..profiling.store import new_profile_store
from ..profiling.store import recycle_profile_store
from .compiling import CompileReport
from .compiling import Inputs
from .compiling import compile_code
from .compiling import plan_sites
from .compiling import warm_compiler
from .tiers import BY_KIND
from .tiers import ENTRY
from .tiers import TIERS
from .tiers import Tier


##


# Times a compile's code has left for the interpreter before something is done about it (the runtime asks again
# every so many). What is done is said by where it left (the runtime counts leaves by the instruction the
# interpreter went on from): an instruction that took a quarter of them is lifted as itself in the next compile -
# its typed form, or the plan under it, is what kept failing - and a guard on the frame after Python ran is
# answered with `observed`. A storm that names nothing new, or the last of MAX_STORMS, sends the function back to
# the first tier, where nothing is taken for granted, and it stays there.
STORM = 64
MAX_STORMS = 8

# the instructions of one function lifted as themselves because a compile said their typed form cannot be made
# (HirUnsupportedError.site), at most: past that the tier refuses the function
MAX_SITES_GIVEN_UP = 16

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

MAX_ERRORS_KEPT = 16

_REPROF_TAGS: tuple[str, ...] = (Receivers.name, OperandTypes.name, Callees.name)
_REPROF_BITS: ta.Mapping[str, int] = {Receivers.name: 0, OperandTypes.name: 1, Callees.name: 2}


def _native_keepalive(md: ta.Mapping[str, ta.Any]) -> tuple[ta.Any, ...]:
    """
    Minimal keepalive tuple passed to `_rt.attach_code` (and held in `retired_metadata` after a code object promotes
    or retiers). Pins every object referenced by raw C address from generated native code while allowing superseded
    `md` dicts, `SitePlans`/`CallPlans`, `callee_profiles`, `compile_snaps`, and diagnostics to be reclaimed at once.
    """

    sp = md.get('site_plans')
    sp_keep = sp.keepalive if sp is not None else ()
    items = (
        md.get('pins'),
        md.get('site_words'),
        md.get('body_cells'),
        md.get('deopt_table'),
        md.get('deps'),
        sp_keep,
        md.get('frameless_keepalive'),
        md.get('unboxed_keepalive'),
        md.get('records_into'),
        md.get('profile'),
        md.get('miss_store'),
    )
    return tuple(x for x in items if x)


class HirError(ta.NamedTuple):
    """A compile of this engine's that raised what it should not have."""

    qualname: str
    traceback: str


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


class HirEngine:
    # its code can be reached with no eval-frame hook (paal.hookless)
    hookless = True

    def __init__(self) -> None:
        super().__init__()

        # Compiled functions get direct entries, and calls of known functions use them (docs/80): said at install,
        # Direct entries and generator resume stubs (docs/80, lowering.entries): on by default for hir.
        self.direct_entries = True
        self.compiled = 0  # compiles made from a profile (observability: tests, benches)
        self.by_tier: dict[str, int] = {}  # tier's name -> compiles

        # compiles made from the interpreter's hints ('taken'); those made again from nothing because the code of
        # one had left ('wrong'), or because one could not be made at all ('failed')
        self.hints: dict[str, int] = {}
        self.refused: dict[str, int] = {}  # reason -> how many compiles
        self.errors: list[HirError] = []  # the last compiles that failed as none should
        # Explicit opt-in instrumentation hook invoked with `(code, CompileReport)` after each real compile.
        self.on_compile: ta.Callable[[types.CodeType, CompileReport], None] | None = None
        # callees whose missing profile held back a caller's splice -> callers to wake when that callee optimizes
        # (stored in clean-heap `CodeMap` + clean-heap weakref lists instead of `WeakKeyDictionary`/`WeakSet` so
        # compiler worker threads never pin 4 MB mimalloc segments with `DictRemover` / `WeakSet` objects).
        self._waiting_lock = threading.Lock()
        self._waiting: CodeMap[list[weakref.ref[types.CodeType]]] = CodeMap()
        self._fl_waiting: dict[int, list[weakref.ref[types.CodeType]]] = {}
        self._ub_waiting: dict[int, list[weakref.ref[types.CodeType]]] = {}
        # callees whose body was spliced into callers -> callers to wake if that callee later learns big_int_sites
        self._splicers: CodeMap[list[weakref.ref[types.CodeType]]] = CodeMap()

    @property
    def name(self) -> str:
        return 'hir'

    def compile_one(
            self,
            runtime: JitRuntime,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
    ) -> None:
        prev = runtime.get_compiled_metadata(code)
        if prev is not None and not _rt.get_code_state(code)['has_code']:
            prev = None
        tier = BY_KIND.get(str(prev.get('kind'))) if prev is not None else None
        plan: Plan | None
        if prev is None or tier is None:
            plan = Plan(ENTRY)  # (nothing of this engine's is attached: the function begins)
        else:
            # Its code is asked about again. Something to answer in the tier it is in - it keeps leaving, a count
            # has been read - is answered there; else the count it was attached with has run out, and it has run
            # long enough for the next tier, which is made knowing what the function's history says of it.
            plan = self._review(code, prev, runtime=runtime) if tier.speculates else None
            if plan is None and not tier.speculates:
                obs_now = bool(prev.get('observed'))
                big_ints_now = frozenset(prev.get('big_int_sites', ()))
                st_now = _rt.get_code_state(code)
                before_now = prev.get('deopt_sites_at_compile', {})
                delta_first = st_now['deopts'] - prev.get('deopts_at_compile', 0)
                if delta_first >= STORM:
                    stormed_now = frozenset(
                        off
                        for off, n in st_now['deopt_sites'].items()
                        if n - before_now.get(off, 0) >= STORM // 4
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
                        rp_now = RecordedProfile(store_now)
                        ovf = frozenset(
                            off
                            for off in int_bin_now
                            if off not in big_ints_now
                            and st_now['deopt_sites'].get(off, 0) - before_now.get(off, 0) >= 1
                            and rp_now.operand_types(off) in ((int, int), (int,))
                        )
                        if ovf:
                            big_ints_now |= ovf

                            # A 59-bit overflow in `hir_first` signals wide-int bitset/64-bit math in this function:
                            # pre-seed bitwise/shift bytecode offsets so the first OPTIMIZING compile doesn't storm.
                            from ...bytecode.decoding import decode as _decode_bc  # noqa: PLC0415
                            _bit_opargs = frozenset((1, 3, 7, 9, 12, 14, 16, 20, 22, 25))
                            bit_offs = frozenset(
                                ins.offset for ins in _decode_bc(code).instrs
                                if ins.opinfo.name == 'UNARY_INVERT' or
                                (ins.opinfo.name == 'BINARY_OP' and ins.oparg in _bit_opargs)
                            )
                            if bit_offs and (ovf & bit_offs or len(bit_offs) <= 32):
                                big_ints_now |= bit_offs

                if prev.get('hints') and self._left(code, prev):
                    # Code made from the interpreter's hints has left for the interpreter: a hint was wrong. What an
                    # execution did after it left was not recorded, so what was recorded leans the hint's way - not
                    # something to make the next tier from. The same tier again, from nothing, to run - and record -
                    # for as long again.
                    # (If a frame-guard storm already happened, carry `observed=True` right away.)
                    plan = Plan(
                        tier, hinted=False, observed=obs_now, storms=prev.get('storms', 0),
                        despecialize=frozenset(prev.get('despecialized', ())),
                        big_ints=big_ints_now,
                        managed_dict=frozenset(prev.get('managed_dict_sites', ())),
                        quiet=frozenset(prev.get('quiet_sites', ())),
                        use_deps=bool(prev.get('use_deps', True)),
                        dep_invalidations=int(prev.get('dep_invalidations', 0)),
                        reprofiles=int(prev.get('reprofiles', 0)),
                    )
                    self.hints['wrong'] = self.hints.get('wrong', 0) + 1

                elif tier.then is not None and not prev.get('settled'):
                    plan = Plan(
                        TIERS[tier.then],
                        observed=obs_now,
                        despecialize=frozenset(prev.get('despecialized', ())),
                        big_ints=big_ints_now,
                        managed_dict=frozenset(prev.get('managed_dict_sites', ())),
                        storms=prev.get('storms', 0),
                        quiet=frozenset(prev.get('quiet_sites', ())),
                        use_deps=bool(prev.get('use_deps', True)),
                        dep_invalidations=int(prev.get('dep_invalidations', 0)),
                        reprofiles=int(prev.get('reprofiles', 0)),
                    )

            elif plan is None and tier.then is not None and not prev.get('settled'):
                plan = Plan(
                    TIERS[tier.then],
                    observed=bool(prev.get('observed')),
                    despecialize=frozenset(prev.get('despecialized', ())),
                    big_ints=frozenset(prev.get('big_int_sites', ())),
                    managed_dict=frozenset(prev.get('managed_dict_sites', ())),
                    storms=prev.get('storms', 0),
                    quiet=frozenset(prev.get('quiet_sites', ())),
                    use_deps=bool(prev.get('use_deps', True)),
                    dep_invalidations=int(prev.get('dep_invalidations', 0)),
                    reprofiles=int(prev.get('reprofiles', 0)),
                )

        if plan is None:
            runtime.engine_compiled_nothing()
            return

        self._compile(runtime, code, dicts, prev, plan)

    @staticmethod
    def _left(code: types.CodeType, prev: ta.Mapping[str, ta.Any]) -> bool:
        """Whether the code whose metadata is `prev` has left for the interpreter since it was attached."""

        return _rt.get_code_state(code)['deopts'] - prev.get('deopts_at_compile', 0) > 0

    ##
    # a function whose optimized code is asked about again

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
    def _identify_storm(
            prev: ta.Mapping[str, ta.Any],
            state: ta.Mapping[str, ta.Any],
            before: ta.Mapping[int, int],
            delta_deopts: int,
            delta_calls: int,
            *,
            reprofiling: frozenset[int],
            despecialize: frozenset[int],
            quiet: frozenset[int],
            decided: set[int],
            int_binary_sites: frozenset[int],
            big_ints: frozenset[int],
    ) -> tuple[frozenset[int], bool, bool, bool]:
        early_storm = delta_deopts >= 24 and delta_calls >= 24 and delta_deopts * 4 >= delta_calls * 3
        big_int_early = (
            delta_deopts >= 24 and
            delta_deopts < STORM // 2 and
            not reprofiling and
            bool(int_binary_sites - big_ints)
        )
        site_thresh = (
            max(6, delta_deopts // 4)
            if ((early_storm or big_int_early) and delta_deopts < STORM // 2) else
            STORM // 4
        )
        stormed = (
            frozenset(off for off, n in state['deopt_sites'].items() if n - before.get(off, 0) >= site_thresh)
            if (delta_deopts >= STORM // 2 or early_storm or big_int_early) else
            frozenset()
        )
        sites = (stormed & frozenset(prev.get('site_leaves', ()))) - despecialize - quiet - decided - reprofiling
        frame = bool((stormed - sites) & frozenset(prev.get('frame_guards', ())))
        if not sites and not frame and delta_deopts >= STORM:
            # Multi-site storm fallback: when 5+ sites split a full storm evenly, prompt detachment halts deopts
            # near `STORM` so no single site reaches `STORM // 4`. Attribute to candidate leaf sites (or frame
            # guards) when they account for at least half the storm instead of falsely setting `observed`/demoting.
            leaf_candidates = frozenset(prev.get('site_leaves', ())) - despecialize - quiet - decided - reprofiling
            leaf_deltas = {
                off: d
                for off, n in state['deopt_sites'].items()
                if off in leaf_candidates
                and (d := n - before.get(off, 0)) >= 4
            }
            if leaf_deltas and sum(leaf_deltas.values()) >= delta_deopts // 2:
                rel_thresh = max(4, max(leaf_deltas.values()) // 2)
                sites = frozenset(off for off, d in leaf_deltas.items() if d >= rel_thresh)
            else:
                fg_candidates = frozenset(prev.get('frame_guards', ()))
                fg_sum = sum(
                    d
                    for off, n in state['deopt_sites'].items()
                    if off in fg_candidates and (d := n - before.get(off, 0)) >= 4
                )
                if fg_sum >= delta_deopts // 2:
                    frame = True
        regular_storm = delta_deopts >= STORM or (
            (delta_deopts >= STORM // 2 or early_storm) and
            bool(sites or frame)
        )
        return sites, frame, regular_storm, big_int_early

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

    @staticmethod
    def _review_storm(
            prev: ta.Mapping[str, ta.Any],
            tier: Tier,
            store: ta.Any,
            counts: dict[int, int] | None,
            decided: set[int],
            *,
            observed: bool,
            despecialize: frozenset[int],
            big_ints: frozenset[int],
            int_binary_sites: frozenset[int],
            managed_dict: frozenset[int],
            inline_attr_sites: frozenset[int],
            storms: int,
            retiers: int,
            counted: tuple[int, ...],
            quiet: frozenset[int],
            reprofiling: frozenset[int],
            reprofile_done: bool,
            reprofiles: int,
            instant_reprofiles: int,
            sites: frozenset[int],
            frame: bool,
            regular_storm: bool,
    ) -> Plan | None:
        reprof_map = HirEngine._build_reprof_map(prev, despecialize)
        miss_store = prev.get('miss_store')
        spliced_set = frozenset(prev.get('spliced_sites', ()))
        if regular_storm and counts is None:
            # If a spliced dynamic call site recorded a callee miss in `miss_store` (`GuardIs` missed because a
            # new function arrived, not because the spliced body exited), let it merge & upgrade directly to
            # `_call_poly_profiled` instead of burning a `COUNT_FOR = 256` counting compile.
            callee_miss_upgradable = (
                frozenset(
                    off
                    for off in (sites & spliced_set)
                    if reprof_map.get(off) == Callees.name and
                    isinstance(store, ProfileStore) and
                    isinstance(miss_store, ProfileStore) and
                    instant_reprofiles < MAX_INSTANT_REPROFILES and
                    miss_store.address_and_count(Callees.name, off)[0] != 0 and
                    any(miss_store.read(Callees.name, off) or ())
                )
                if not reprofiling else frozenset()
            )
            # The ways out of a body spliced in are not leaves of this code - it goes on - and a count of
            # them says nothing without the count of what did not take them: the function is made again
            # to count those sites, for a while, and the rest is decided when that is read (above).
            counted = tuple(sorted((sites & spliced_set) - callee_miss_upgradable))
            sites -= frozenset(counted)
        for off in spliced_set:
            if off not in sites:
                reprof_map.pop(off, None)

        use_deps = bool(prev.get('use_deps', True))
        dep_inv = int(prev.get('dep_invalidations', 0))

        # Compact-range (>59-bit) int overflow on IntBinary/UnboxInt when profile only saw ints: promote directly
        # to `big_ints` (`IntBitop`/`IntArithObj`) in one compile without spending a reprofiling round. If the
        # storm was actually an int->float transition, the promoted `IntArithObj` is already in `big_ints`, so
        # its next storm skips `direct_big` and enters `can_reprofile` below to specialize for floats.
        promoted_big = False
        if isinstance(store, ProfileStore) and int_binary_sites and not reprofiling:
            rp_check = RecordedProfile(store)
            direct_big = frozenset(
                off
                for off in (sites & int_binary_sites)
                if off not in big_ints
                and rp_check.operand_types(off) in ((int, int), (int,))
            )
            if direct_big:
                promoted_big = True
                # A >59-bit overflow at any bitop/shift site (or alongside bitop sites in the same function)
                # signals wide-integer bitset/64-bit arithmetic: promote all bitop sites in the function together
                # in one compile instead of cascading 1 site per storm round (e.g. _rotate_right, reuse_slots).
                bitop_sites = frozenset(prev.get('bitop_int_sites', ()))
                if bitop_sites and (direct_big & bitop_sites or len(bitop_sites) <= 32):
                    extra_big = frozenset(
                        off
                        for off in bitop_sites
                        if off not in big_ints
                        and rp_check.operand_types(off) in ((int, int), (int,))
                    )
                    direct_big |= extra_big

                big_ints |= direct_big
                sites -= direct_big
                if not regular_storm or (not sites and not frame and not counted):
                    return Plan(
                        tier,
                        observed=observed,
                        despecialize=despecialize,
                        big_ints=big_ints,
                        managed_dict=managed_dict,
                        storms=storms,
                        retiers=retiers,
                        counted=counted,
                        quiet=quiet,
                        use_deps=use_deps,
                        dep_invalidations=dep_inv,
                        reprofiles=reprofiles,
                        instant_reprofiles=instant_reprofiles,
                    )

        if not regular_storm:
            return None

        reprof_candidates = (
            sites & frozenset(reprof_map)
            if counts is None and not counted and not reprofiling and isinstance(store, ProfileStore) else
            frozenset()
        )
        raw_snaps = prev.get('compile_snaps')
        compile_snaps: ta.Mapping[int, bytes] = (
            dict(zip(raw_snaps[::2], raw_snaps[1::2]))
            if isinstance(raw_snaps, tuple) else
            (raw_snaps or EMPTY_DICT)
        )
        if (
            reprof_candidates and
            isinstance(store, ProfileStore) and
            isinstance(miss_store, ProfileStore) and
            instant_reprofiles < MAX_INSTANT_REPROFILES
        ):
            for off in reprof_candidates:
                store.merge_miss(miss_store, reprof_map[off], off)

        # If an inline_attr_site had cold-path miss recording armed and recorded ZERO type misses, the storm was
        # caused by `valid == 0` (materialized managed dict) rather than a new receiver type: promote directly to
        # `managed_dict` in one compile instead of spending a wasted probe-reprofile round!
        direct_md = (
            frozenset(
                off
                for off in (reprof_candidates & (inline_attr_sites - managed_dict))
                if reprof_map[off] == Receivers.name
                and isinstance(miss_store, ProfileStore)
                and miss_store.address_and_count(Receivers.name, off)[0] != 0
                and not any(miss_store.read(Receivers.name, off) or ())
            )
            if reprof_candidates and inline_attr_sites - managed_dict else
            frozenset()
        )
        if direct_md:
            managed_dict |= direct_md
            sites -= direct_md
            reprof_candidates -= direct_md
            if not sites and not frame and not counted:
                return Plan(
                    tier,
                    observed=observed,
                    despecialize=despecialize,
                    big_ints=big_ints,
                    managed_dict=managed_dict,
                    storms=storms,
                    retiers=retiers,
                    counted=counted,
                    quiet=quiet,
                    use_deps=use_deps,
                    dep_invalidations=dep_inv,
                    reprofiles=reprofiles,
                    instant_reprofiles=instant_reprofiles,
                )

        already_updated = (
            frozenset(
                off
                for off in reprof_candidates
                if (skey := (off << 2) | _REPROF_BITS[reprof_map[off]]) in compile_snaps
                and store.read_bytes(reprof_map[off], off) != compile_snaps[skey]
            )
            if (
                reprof_candidates and
                isinstance(store, ProfileStore) and
                instant_reprofiles < MAX_INSTANT_REPROFILES
            ) else
            frozenset()
        )
        if already_updated and already_updated == reprof_candidates:
            # Cold-path miss recording (or concurrent execution) already populated new type(s) into ProfileStore:
            # recompile OPTIMIZING immediately with zero probe round!
            give_up = sites - already_updated
            promote_md = give_up & inline_attr_sites - managed_dict
            if promote_md:
                managed_dict |= promote_md
                give_up -= promote_md
            if give_up or frame:
                storms += 1
                if storms > MAX_STORMS:
                    return Plan(ENTRY, settled=True, observed=True, storms=storms)
                despecialize |= give_up
                if frame:
                    observed = True
            return Plan(
                tier,
                observed=observed,
                despecialize=despecialize,
                big_ints=big_ints,
                managed_dict=managed_dict,
                storms=storms,
                retiers=retiers,
                counted=counted,
                quiet=quiet,
                use_deps=use_deps,
                dep_invalidations=dep_inv,
                reprofiles=reprofiles,
                instant_reprofiles=instant_reprofiles + 1,
            )

        can_reprofile = reprof_candidates if reprofiles < MAX_REPROFILES else frozenset()
        if can_reprofile and isinstance(store, ProfileStore):
            give_up = sites - can_reprofile
            promote_md = give_up & inline_attr_sites - managed_dict
            if promote_md:
                managed_dict |= promote_md
                give_up -= promote_md
            if give_up or frame:
                storms += 1
                if storms > MAX_STORMS:
                    return Plan(ENTRY, settled=True, observed=True, storms=storms)
                despecialize |= give_up
                if frame:
                    observed = True
            reprof_receivers = any(reprof_map[off] == Receivers.name for off in can_reprofile)
            reprof_ops = any(reprof_map[off] == OperandTypes.name for off in can_reprofile)
            reprof_callees = any(reprof_map[off] == Callees.name for off in can_reprofile)
            reprofile = tuple(sorted(
                (off, pname)
                for off, pname in reprof_map.items()
                if off in can_reprofile
                or (reprof_receivers and pname == Receivers.name)
                or (reprof_ops and pname == OperandTypes.name)
                or (reprof_callees and pname == Callees.name)
            ))
            reprofile_snap = tuple(
                (off, reprof_map[off], store.read(reprof_map[off], off))
                for off in sorted(can_reprofile)
            )
            return Plan(
                tier,
                observed=observed,
                despecialize=despecialize,
                big_ints=big_ints,
                managed_dict=managed_dict,
                storms=storms,
                retiers=retiers,
                counted=counted,
                quiet=quiet,
                use_deps=use_deps,
                dep_invalidations=dep_inv,
                reprofile=reprofile,
                reprofiles=reprofiles + 1,
                instant_reprofiles=instant_reprofiles,
                reprofile_snap=reprofile_snap,
            )

        promote_md_direct = sites & inline_attr_sites - managed_dict
        if promote_md_direct:
            managed_dict |= promote_md_direct
            sites -= promote_md_direct

        if (
            sites or
            frame or
            not (
                counted or
                decided or
                reprofiling or
                promote_md_direct or
                direct_md or
                promoted_big
            )
        ):
            storms += 1
            if storms > MAX_STORMS or (not sites and observed):
                # nothing more a compile from a profile can do: the first tier, with nothing asked of the
                # frame either (what it kept leaving at may have been just that)
                return Plan(ENTRY, settled=True, observed=True, storms=storms)
            # An instruction named is lifted as itself from now on. And where the guard after a call is
            # what left - or nothing was named at all - the wager every call is followed by is taken back:
            # that nothing looked at the frame meanwhile (the lifter's `observed`). A frame an exception
            # passes through, or one something walks the stack past, loses it every time.
            despecialize |= sites
            if frame or not (sites or promote_md_direct or direct_md or promoted_big):
                observed = True

        keep_reprof = reprofiling and not reprofile_done
        return Plan(
            tier,
            observed=observed,
            despecialize=despecialize, big_ints=big_ints,
            managed_dict=managed_dict,
            storms=storms,
            retiers=retiers,
            counted=counted,
            quiet=quiet,
            use_deps=use_deps,
            dep_invalidations=dep_inv,
            reprofile=tuple(prev.get('reprofile_sites', ())) if keep_reprof else (),
            reprofiles=reprofiles,
            instant_reprofiles=instant_reprofiles,
            reprofile_snap=tuple(prev.get('reprofile_snap', ())) if keep_reprof else (),
        )

    def _review_reprofile_and_counts(
            self,
            prev: ta.Mapping[str, ta.Any],
            state: ta.Mapping[str, ta.Any],
            before: ta.Mapping[int, int],
            store: ta.Any,
            delta_calls: int,
            *,
            reprofiling: frozenset[int],
            despecialize: frozenset[int],
            big_ints: frozenset[int],
            int_binary_sites: frozenset[int],
            managed_dict: frozenset[int],
            inline_attr_sites: frozenset[int],
            quiet: frozenset[int],
    ) -> tuple[
        bool,
        dict[int, int] | None,
        set[int],
        tuple[int, ...],
        frozenset[int],
        frozenset[int],
        frozenset[int],
        frozenset[int],
    ]:
        reprofile_done = False
        if reprofiling and isinstance(store, ProfileStore):
            prev_snap = prev.get('reprofile_snap', ())
            reprofile_done = (
                delta_calls >= REPROFILE_FOR or
                (bool(prev_snap) and all(store.read(pname, off) != old for off, pname, old in prev_snap))
            )
            if reprofile_done:
                rp_now = RecordedProfile(store)
                for off, pname, old in prev_snap:
                    if (
                        pname == OperandTypes.name and
                        off in int_binary_sites and
                        off not in big_ints and
                        (rp_now.operand_types(off) in ((int, int), (int,)) or store.read(pname, off) == old)
                    ):
                        big_ints |= {off}
                    elif store.read(pname, off) == old:
                        if pname == Receivers.name and off in inline_attr_sites and off not in managed_dict:
                            managed_dict |= {off}
                        else:
                            despecialize |= {off}

        # Code made to count (docs/81): each counted site's ways out, held against how often it ran. More than
        # one in KEEP_ONE_IN, and the splice is given up - the site is a call from now on. Fewer, of enough
        # executions to say, and it is kept for good: its ways out are not counted any more.
        counts = self._counts(prev)
        decided: set[int] = set()
        counted: tuple[int, ...] = ()
        if counts is not None:
            for site, ran in counts.items():
                out = state['deopt_sites'].get(site, 0) - before.get(site, 0)
                if out * KEEP_ONE_IN > ran and (delta_calls >= COUNT_FOR or out >= 8):
                    decided.add(site)
                    if site in inline_attr_sites and site not in managed_dict:
                        managed_dict |= {site}
                    else:
                        despecialize |= {site}
                elif ran >= COUNTED_ENOUGH:
                    decided.add(site)
                    quiet |= {site}
                elif (ran == 0 and out == 0) or delta_calls < COUNT_FOR:
                    counted = (*counted, site)
                else:
                    decided.add(site)

        return reprofile_done, counts, decided, counted, despecialize, big_ints, managed_dict, quiet

    def _review(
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

        tier = BY_KIND[str(prev.get('kind'))]
        state = _rt.get_code_state(code)
        observed = bool(prev.get('observed'))
        reprofiling = frozenset(off for off, _ in prev.get('reprofile_sites', ()))
        despecialize = frozenset(prev.get('despecialized', ())) - reprofiling
        big_ints = frozenset(prev.get('big_int_sites', ()))
        int_binary_sites = frozenset(prev.get('reprofile_int_sites', ())) | frozenset(prev.get('int_binary_sites', ()))
        managed_dict = frozenset(prev.get('managed_dict_sites', ()))
        inline_attr_sites = (
            frozenset(prev.get('reprofile_attr_sites', ())) |
            frozenset(prev.get('inline_attr_sites', ()))
        )
        storms = prev.get('storms', 0)
        retiers = prev.get('retiers', 0)
        reprofiles = int(prev.get('reprofiles', 0))
        instant_reprofiles = int(prev.get('instant_reprofiles', 0))
        quiet = frozenset(prev.get('quiet_sites', ()))
        if self._callee_invalidated(prev, runtime):
            return Plan(
                tier,
                observed=observed,
                despecialize=despecialize,
                big_ints=big_ints,
                managed_dict=managed_dict,
                storms=storms,
                retiers=retiers,
                counted=(),
                quiet=quiet,
                use_deps=bool(prev.get('use_deps', True)),
                dep_invalidations=int(prev.get('dep_invalidations', 0)),
                reprofiles=reprofiles,
                instant_reprofiles=instant_reprofiles,
                keep_deopt_base=True,
            )

        before = prev.get('deopt_sites_at_compile', {})
        store = prev.get('profile')
        delta_deopts = state['deopts'] - prev.get('deopts_at_compile', 0)
        delta_calls = state.get('native_calls', 0) - prev.get('native_calls_at_compile', 0)
        (
            reprofile_done,
            counts,
            decided,
            counted,
            despecialize,
            big_ints,
            managed_dict,
            quiet,
        ) = self._review_reprofile_and_counts(
            prev,
            state,
            before,
            store,
            delta_calls,
            reprofiling=reprofiling,
            despecialize=despecialize,
            big_ints=big_ints,
            int_binary_sites=int_binary_sites,
            managed_dict=managed_dict,
            inline_attr_sites=inline_attr_sites,
            quiet=quiet,
        )

        deps = prev.get('deps')
        if deps is not None and not deps.is_valid():
            inv = prev.get('dep_invalidations', 0) + 1
            return Plan(
                tier,
                observed=observed,
                despecialize=despecialize,
                big_ints=big_ints,
                managed_dict=managed_dict,
                storms=storms,
                retiers=retiers,
                counted=counted,
                quiet=quiet,
                use_deps=inv <= 2,
                dep_invalidations=inv,
                reprofile=tuple(prev.get('reprofile_sites', ())) if (reprofiling and not reprofile_done) else (),
                reprofiles=reprofiles,
                instant_reprofiles=instant_reprofiles,
                reprofile_snap=tuple(prev.get('reprofile_snap', ())) if (reprofiling and not reprofile_done) else (),
            )

        sites, frame, regular_storm, big_int_early = self._identify_storm(
            prev,
            state,
            before,
            delta_deopts,
            delta_calls,
            reprofiling=reprofiling,
            despecialize=despecialize,
            quiet=quiet,
            decided=decided,
            int_binary_sites=int_binary_sites,
            big_ints=big_ints,
        )
        if regular_storm or (big_int_early and bool(sites & (int_binary_sites - big_ints))):
            return self._review_storm(
                prev,
                tier,
                store,
                counts,
                decided,
                observed=observed,
                despecialize=despecialize,
                big_ints=big_ints,
                int_binary_sites=int_binary_sites,
                managed_dict=managed_dict,
                inline_attr_sites=inline_attr_sites,
                storms=storms,
                retiers=retiers,
                counted=counted,
                quiet=quiet,
                reprofiling=reprofiling,
                reprofile_done=reprofile_done,
                reprofiles=reprofiles,
                instant_reprofiles=instant_reprofiles,
                sites=sites,
                frame=frame,
                regular_storm=regular_storm,
            )

        if (counts is not None and (decided or delta_calls >= COUNT_FOR)) or (reprofiling and reprofile_done):
            pass  # (the count's or re-profile's time is up with no storm: read above, and re-optimized)

        elif counts is not None or reprofiling:
            # Woke up early (e.g. an unrelated site's deopts) before the counting/reprofiling window elapsed and
            # nothing was ready to decide: keep running the current code so the measurement window completes.
            return None

        elif not prev.get('held_back') or retiers >= MAX_RETIERS:
            fl_waits = prev.get('fl_wait_states')
            ub_waits = prev.get('ub_wait_states')
            ub_ready = False
            if ub_waits:
                if prev.get('ub_wait_all'):
                    ub_ready = (
                        retiers == 0 and
                        all(_rt.state_unboxed_sig(sa) != 0 for sa in ub_waits) and
                        any(_rt.state_unboxed_sig(sa) > 0 for sa in ub_waits)
                    )
                else:
                    ub_ready = retiers < MAX_RETIERS and any(_rt.state_unboxed_sig(sa) > 0 for sa in ub_waits)
            if (
                (
                    retiers < MAX_RETIERS and
                    fl_waits and
                    prev.get('frameless_offset') is None and
                    all(_rt.state_frameless_status(sa) == 1 for sa in fl_waits)
                ) or
                ub_ready
            ):
                retiers += 1
                return Plan(
                    tier,
                    observed=observed,
                    despecialize=despecialize,
                    big_ints=big_ints,
                    managed_dict=managed_dict,
                    storms=storms,
                    retiers=retiers,
                    counted=counted,
                    quiet=quiet,
                    use_deps=bool(prev.get('use_deps', True)),
                    dep_invalidations=int(prev.get('dep_invalidations', 0)),
                    reprofiles=reprofiles,
                    instant_reprofiles=instant_reprofiles,
                    keep_deopt_base=True,
                )
            return None

        else:
            retiers += 1  # (compiled again: its callees may have profiles by now)
            return Plan(
                tier,
                observed=observed,
                despecialize=despecialize,
                big_ints=big_ints,
                managed_dict=managed_dict,
                storms=storms,
                retiers=retiers,
                counted=counted,
                quiet=quiet,
                use_deps=bool(prev.get('use_deps', True)),
                dep_invalidations=int(prev.get('dep_invalidations', 0)),
                reprofiles=reprofiles,
                instant_reprofiles=instant_reprofiles,
                keep_deopt_base=True,
            )

        keep_reprof = reprofiling and not reprofile_done
        return Plan(
            tier,
            observed=observed,
            despecialize=despecialize,
            big_ints=big_ints,
            managed_dict=managed_dict,
            storms=storms,
            retiers=retiers,
            counted=counted,
            quiet=quiet,
            use_deps=bool(prev.get('use_deps', True)),
            dep_invalidations=int(prev.get('dep_invalidations', 0)),
            reprofile=tuple(prev.get('reprofile_sites', ())) if keep_reprof else (),
            reprofiles=reprofiles,
            instant_reprofiles=instant_reprofiles,
            reprofile_snap=tuple(prev.get('reprofile_snap', ())) if keep_reprof else (),
        )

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
            words = store.read(Executions.name, site)
            out[site] = (words[0] if words else 0) - base.get(site, 0)

        return out

    ##
    # one compile

    def _compile(
            self,
            runtime: JitRuntime,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
    ) -> None:
        tier = plan.tier
        # the code object's profile: made with its first compile, kept with every one after
        store = prev.get('profile') if prev is not None else None
        if not isinstance(store, ProfileStore):
            store = runtime.run_clean(new_profile_store)
        probes = () if plan.settled else tier.probes()
        only: dict[str, frozenset[int]] = {}
        if plan.counted:
            # the sites whose executions this compile counts, whatever else its tier records (docs/81)
            probes = (*probes, the(Executions))
            only[Executions.name] = frozenset(plan.counted)

        if plan.reprofile:
            by_probe: dict[str, set[int]] = {}
            for off, pname in plan.reprofile:
                by_probe.setdefault(pname, set()).add(off)

            if Receivers.name in by_probe:
                recv = the(Receivers)
                if recv not in probes:
                    probes = (*probes, recv)
                only[Receivers.name] = frozenset(by_probe[Receivers.name])

            if OperandTypes.name in by_probe:
                op_p = the(OperandTypes)
                if op_p not in probes:
                    probes = (*probes, op_p)
                only[OperandTypes.name] = frozenset(by_probe[OperandTypes.name])

            if Callees.name in by_probe:
                cal_p = the(Callees)
                if cal_p not in probes:
                    probes = (*probes, cal_p)
                only[Callees.name] = frozenset(by_probe[Callees.name])

        recording = Recording(probes, store, only) if probes else None

        # What the tier takes for granted, it is given; a tier that speculates on nothing is given nothing.
        hinted = False  # the compile is made from the interpreter's hints
        hints_snap: ta.Mapping[int, ta.Any] | None = None
        if not tier.speculates:
            dicts = None
            if tier.hints and plan.hinted and not plan.settled:
                # what the interpreter's own specialization says of the code, there before anything of ours ran
                raw_hints = take_hints(code)
                if raw_hints:
                    hints_snap = raw_hints
                    hinted = True
                    self.hints['taken'] = self.hints.get('taken', 0) + 1

        miss_store = (
            runtime.run_clean(new_profile_store)
            if (tier.speculates and not plan.settled and not plan.reprofile) else None
        )
        base_made = Inputs(
            tier=tier,
            profile=EmptyProfile(),
            profiles=None,
            recording=recording,
            dicts=dicts,
            observed=plan.observed,
            despecialize=plan.despecialize | frozenset(off for off, _ in plan.reprofile),
            big_ints=plan.big_ints,
            managed_dict=plan.managed_dict,
            spliced=SplicedSites(plan.quiet),
            use_deps=plan.use_deps,
            miss_store=miss_store,
        )
        began = time.perf_counter()
        pre_snaps: dict[int, bytes] | None = None
        if tier.speculates and not plan.reprofile and not plan.settled:
            pre_snaps = {}
            for kind_bit, pname in ((0, Receivers.name), (1, OperandTypes.name), (2, Callees.name)):
                for off in store.offsets(pname):
                    raw = store.read_bytes(pname, off)
                    if raw is not None:
                        pre_snaps[(off << 2) | kind_bit] = raw

        warm_compiler(
            direct_entries=self.direct_entries and tier.speculates,
            run_scratch=runtime.run_scratch,
            run_clean=runtime.run_clean,
        )
        runtime.run_clean(lambda: warm_code_attrs(code))

        def _compile_on_scratch() -> tuple[str, ta.Any]:
            # Keep `s_profile` (`RecordedProfile._answers`), `cur_made`, `s_callees`, `s_callee_big`, `s_waited`,
            # and any caught exceptions/tracebacks strictly local to `paal-scratch` so zero scratch objects ever
            # drop to refcount 0 on `paal-jit` (preventing CPython 3.15t cross-thread freelist contamination).
            s_callees: dict[types.CodeType, ProfileStore] = {}
            s_callee_miss: dict[types.CodeType, ProfileStore] = {}
            s_callee_big: dict[types.CodeType, ta.Sequence[int]] = {}
            s_callee_despec: dict[types.CodeType, ta.Sequence[int]] = {}
            s_callee_md: dict[types.CodeType, ta.Sequence[int]] = {}
            s_callee_rev: dict[types.CodeType, int] = {}
            s_waited: set[types.CodeType] = set()
            if tier.speculates:
                s_profile: Profile = RecordedProfile(store, resolve_code=runtime.resolve_code)

                def spliced_profile(callee: types.CodeType) -> Profile | None:
                    # the profile of a function whose body the compile splices in (kept with it: what it was made from)
                    cmd = runtime.get_compiled_metadata(callee)
                    theirs = cmd.get('profile') if cmd is not None else None
                    if not isinstance(theirs, ProfileStore):
                        if callee is not code:
                            s_waited.add(callee)
                        return None
                    if cmd is not None and cmd.get('tier') == 'first':
                        # A Tier-1 recording callee that has not yet run even a single native call has an all-zero
                        # ProfileStore; treat it as unprofiled so callers do not treat live calls/loops inside it
                        # as `never` and splice permanent Leave traps.
                        c_st = _rt.get_code_state(callee)
                        if c_st is None or c_st['native_calls'] <= cmd.get('native_calls_at_compile', 0):
                            if callee is not code:
                                s_waited.add(callee)
                            return None

                    s_callees[callee] = theirs
                    c_miss = cmd.get('miss_store') if cmd is not None else None
                    if isinstance(c_miss, ProfileStore):
                        s_callee_miss[callee] = c_miss
                    c_big = frozenset(cmd.get('big_int_sites', ())) if cmd is not None else frozenset()
                    if c_big:
                        s_callee_big[callee] = sorted(c_big)
                    c_reprof = (
                        frozenset(off for off, _ in cmd.get('reprofile_sites', ()))
                        if cmd is not None else
                        frozenset()
                    )
                    c_despec = (frozenset(cmd.get('despecialized', ())) - c_reprof) if cmd is not None else frozenset()
                    if c_despec:
                        s_callee_despec[callee] = sorted(c_despec)
                    c_md = frozenset(cmd.get('managed_dict_sites', ())) if cmd is not None else frozenset()
                    if c_md:
                        s_callee_md[callee] = sorted(c_md)
                    c_rev = int(cmd.get('splice_rev', 0)) if cmd is not None else 0
                    if c_rev:
                        s_callee_rev[callee] = c_rev
                    return RecordedProfile(
                        theirs,
                        resolve_code=runtime.resolve_code,
                        big_ints=c_big,
                        despecialized=c_despec,
                        managed_dict=c_md,
                    )

                cur_made = dc.replace(
                    base_made,
                    profile=s_profile,
                    profiles=spliced_profile,
                    callee_stores=s_callee_miss,
                )
            elif hints_snap is not None:
                s_profile = InterpreterHints(hints_snap)
                cur_made = dc.replace(base_made, profile=s_profile)
            else:
                s_profile = base_made.profile
                cur_made = base_made

            try:
                enable_self = runtime.self_accel and is_scratch_thread()
                if enable_self:
                    _rt.set_thread_self_accel(True)
                    _rt.set_thread_disabled(False)
                try:
                    while True:
                        if tier.speculates:
                            cur_made = dc.replace(cur_made, site_plans=plan_sites(
                                code,
                                s_profile,
                                # (the one pair of dicts the runtime found the code running with, if it found one)
                                global_dicts=(id(dicts[0]), id(dicts[1])) if dicts is not None else None,
                                despecialize=cur_made.despecialize,
                            ))

                        try:
                            rep_out: list[CompileReport] | None = [] if self.on_compile is not None else None
                            out = compile_code(
                                code,
                                cur_made,
                                direct_entries=self.direct_entries and tier.speculates,
                                check_stop=lambda: runtime.is_stopping,
                                report_out=rep_out,
                            )
                            s_report = rep_out[0] if rep_out else None
                            return (
                                'ok',
                                (
                                    out,
                                    s_callees,
                                    s_callee_big,
                                    s_callee_despec,
                                    s_callee_md,
                                    s_callee_rev,
                                    s_waited,
                                    s_report,
                                ),
                            )
                        except HirUnsupportedError as e:
                            # one instruction whose typed form cannot be made: compiled again with it lifted as itself
                            given_up = cur_made.despecialize
                            if e.site is None or e.site in given_up or len(given_up) >= MAX_SITES_GIVEN_UP:
                                return 'unsupported', (e.reason, e.detail)
                            cur_made = dc.replace(cur_made, despecialize=frozenset(given_up) | {e.site})
                finally:
                    if enable_self:
                        _rt.set_thread_disabled(True)
                        _rt.set_thread_self_accel(False)
            except MemoryError:
                raise
            except Exception as e:  # noqa: BLE001
                return 'error', (type(e).__name__, format_exc_clean(e))

        def _commit_on_clean(raw: tuple[str, ta.Any]) -> tuple[str, ta.Any]:
            status, payload = raw
            if status != 'ok':
                a, b = payload
                return status, (a, b)
            (
                s_compiled,
                s_callees,
                s_callee_big,
                s_callee_despec,
                s_callee_md,
                s_callee_rev,
                s_waited,
                s_report,
            ) = payload
            clean_report = (
                CompileReport(
                    qualname=str(clone_clean(s_report.qualname)),
                    tier=str(clone_clean(s_report.tier)),
                    kind=str(clone_clean(s_report.kind)),
                    code_bytes=int(s_report.code_bytes),
                    frameless=bool(s_report.frameless),
                    leaves=int(s_report.leaves),
                    generic=int(s_report.generic),
                    op_counts=tuple((str(clone_clean(k)), int(v)) for k, v in s_report.op_counts),
                    unchecked_int_ops=tuple((str(clone_clean(k)), int(v)) for k, v in s_report.unchecked_int_ops),
                    graph_text=str(clone_clean(s_report.graph_text)),
                )
                if s_report is not None else None
            )
            return 'ok', (
                s_compiled.mem,
                clone_clean_metadata(s_compiled.metadata),
                dict(s_callees) if s_callees else EMPTY_DICT,
                {k: tuple(v) for k, v in s_callee_big.items()} if s_callee_big else EMPTY_DICT,
                {k: tuple(v) for k, v in s_callee_despec.items()} if s_callee_despec else EMPTY_DICT,
                {k: tuple(v) for k, v in s_callee_md.items()} if s_callee_md else EMPTY_DICT,
                {k: clone_clean(v) for k, v in s_callee_rev.items()} if s_callee_rev else EMPTY_DICT,
                tuple(s_waited) if s_waited else (),
                clean_report,
            )

        status, payload = runtime.run_scratch(
            _compile_on_scratch,
            commit=_commit_on_clean,
        )
        if status == 'unsupported':
            u_reason, u_detail = payload
            if u_reason == 'shutdown':
                return
            runtime.run_clean(lambda: self.refused.__setitem__(u_reason, self.refused.get(u_reason, 0) + 1))
            self._cannot(runtime, code, dicts, prev, plan, hinted, u_reason, u_detail)
            return
        if status == 'error':
            exc_name, tb_str = payload
            # A compile that failed for no reason it should have - this engine's bug - is kept to be looked at
            # (`errors`, and under `refused` by its type), and the function goes where a refused one goes.
            reason = f'error: {exc_name}'

            def _record_err() -> None:
                self.refused[reason] = self.refused.get(reason, 0) + 1
                self.errors.append(HirError(code.co_qualname, str(tb_str)))
                del self.errors[:-MAX_ERRORS_KEPT]

            runtime.run_clean(_record_err)
            self._cannot(
                runtime,
                code,
                dicts,
                prev,
                plan,
                hinted,
                'internal_error',
                tb_str,
            )
            return

        (
            compiled_mem,
            md,
            callees,
            callee_big_ints,
            callee_despecialized,
            callee_managed_dict,
            callee_splice_rev,
            waited_for,
            compile_report,
        ) = payload

        def _finish_on_clean() -> tuple[bool, list[types.CodeType]]:
            self._populate_compile_md(
                code, md, prev, plan, store, miss_store, callees,
                callee_big_ints, callee_despecialized, callee_managed_dict, callee_splice_rev,
                hints_snap, pre_snaps, began,
            )
            self.by_tier[tier.name] = self.by_tier.get(tier.name, 0) + 1
            if tier.speculates:
                self.compiled += 1
            runtime.engine_compiled(code, md, optimizing=tier.speculates)
            hook = self.on_compile
            if hook is not None and compile_report is not None:
                hook(code, compile_report)

            again = self._compute_reenter_again(md, plan, tier, waited_for)
            self._attach_compiled_code(code, compiled_mem, md, prev, plan, tier, again, runtime)
            if not tier.speculates:
                return False, []
            return self._update_wait_queues(code, md, prev, plan, tier, callees, waited_for, runtime)

        wake_self, to_wake = runtime.run_clean(_finish_on_clean)
        if wake_self:
            _rt.request_tier_up(code)

        for caller in to_wake:
            if caller is not code:
                _rt.request_tier_up(caller)

    @staticmethod
    def _populate_compile_md(
            code: types.CodeType,
            md: dict[str, ta.Any],
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            store: ProfileStore,
            miss_store: ProfileStore | None,
            callees: ta.Mapping[types.CodeType, ProfileStore],
            callee_big_ints: ta.Mapping[types.CodeType, tuple[int, ...]],
            callee_despecialized: ta.Mapping[types.CodeType, tuple[int, ...]],
            callee_managed_dict: ta.Mapping[types.CodeType, tuple[int, ...]],
            callee_splice_rev: ta.Mapping[types.CodeType, int],
            hints_snap: ta.Mapping[ta.Any, ta.Any] | None,
            pre_snaps: ta.Mapping[int, bytes] | None,
            began: float,
    ) -> None:
        md['profile'] = store
        md['miss_store'] = miss_store
        md['callee_profiles'] = callees
        md['callee_big_ints'] = callee_big_ints
        md['callee_despecialized'] = callee_despecialized
        md['callee_managed_dict'] = callee_managed_dict
        md['callee_splice_rev'] = callee_splice_rev
        md['retiers'] = plan.retiers
        md['storms'] = plan.storms
        md['settled'] = plan.settled
        md['use_deps'] = plan.use_deps
        md['dep_invalidations'] = plan.dep_invalidations
        md['reprofile_sites'] = (
            tuple((clone_clean(off), pn) for off, pn in plan.reprofile)
            if plan.reprofile else ()
        )
        md['reprofiles'] = plan.reprofiles
        md['instant_reprofiles'] = plan.instant_reprofiles
        md['reprofile_snap'] = (
            clone_clean(tuple(
                (off, pn, tuple(old) if old is not None else None)
                for off, pn, old in plan.reprofile_snap
            ))
            if plan.reprofile_snap else ()
        )
        md['reprofile_int_sites'] = (
            tuple(sorted(prev.get('int_binary_sites', ())))
            if plan.reprofile and prev is not None else ()
        )
        md['reprofile_attr_sites'] = (
            tuple(sorted(prev.get('inline_attr_sites', ())))
            if plan.reprofile and prev is not None else ()
        )
        md['hints'] = clone_clean(dict(hints_snap)) if hints_snap is not None else None
        if miss_store is not None and not miss_store.has_entries:
            md['miss_store'] = None
            recycle_profile_store(miss_store)
        md['compile_seconds'] = time.perf_counter() - began
        if pre_snaps is not None:
            snaps_flat: list[int | bytes] = []
            for entry in md.get('reprofilable_sites', ()):
                skey = (
                    entry
                    if isinstance(entry, int) else
                    (entry[0] << 2) | _REPROF_BITS.get(entry[1], 0)
                )
                if skey in pre_snaps:
                    snaps_flat.append((skey + 1) - 1 if skey > 256 else skey)
                    snaps_flat.append(bytes(bytearray(pre_snaps[skey])))
            if snaps_flat:
                # Flat `(int, bytes, ...)` tuple is untracked by CPython's GC (zero `dict_traverse` overhead).
                md['compile_snaps'] = tuple(snaps_flat)

        landed = _rt.get_code_state(code)
        if plan.keep_deopt_base and prev is not None and 'deopts_at_compile' in prev:
            md['deopts_at_compile'] = prev['deopts_at_compile']
            prev_deopt_sites = prev.get('deopt_sites_at_compile', EMPTY_DICT)
            md['deopt_sites_at_compile'] = dict(prev_deopt_sites) if prev_deopt_sites else EMPTY_DICT
            md['native_calls_at_compile'] = prev.get('native_calls_at_compile', landed['native_calls'])
        else:
            md['deopts_at_compile'] = landed['deopts']
            landed_deopt_sites = landed['deopt_sites']
            md['deopt_sites_at_compile'] = dict(landed_deopt_sites) if landed_deopt_sites else EMPTY_DICT
            md['native_calls_at_compile'] = landed['native_calls']

        # (a count is the code object's, and goes on from one compile to the next: this code's runs are what
        # the count gains from here)
        counted_sites = md.get('counted_sites', ())
        md['counts_at_compile'] = (
            {site: (store.read(Executions.name, site) or (0,))[0] for site in counted_sites}
            if counted_sites else EMPTY_DICT
        )

    @staticmethod
    def _compute_reenter_again(
            md: ta.Mapping[str, ta.Any],
            plan: Plan,
            tier: Tier,
            waited_for: ta.Sequence[types.CodeType],
    ) -> int:
        # When the runtime asks about the function again, by entries of this code (0: only if it keeps leaving).
        if md.get('counted_sites'):
            return COUNT_FOR  # (code made to count: read, and made again without, after this many calls of it)
        if md.get('reprofile_sites'):
            return REPROFILE_FOR  # (code re-profiling Receivers sites in-tier before upgrading to PIC)
        if md.get('held_back') and plan.retiers < MAX_RETIERS and not waited_for:
            # Fallback timer only when held_back has no tracked waited_for callees; otherwise `_waiting` wakes
            # this caller event-drivenly the instant any waited callee finishes optimizing (avoiding redundant
            # timer-driven recompiles and immediately unlocking direct/frameless/generator fast entries).
            return RETIER_AFTER
        if plan.settled or tier.then is None:
            return 0
        if md.get('has_loop') and tier.promote_after > 4:
            # Looped functions gather many loop-body samples per call, while 4 calls keep outer branches
            # below `_COLD_BRANCH_MIN` so non-loop branches are not prematurely pruned.
            return 4
        return tier.promote_after

    def _attach_compiled_code(
            self,
            code: types.CodeType,
            compiled_mem: _rt.CodeMemory,
            md: dict[str, ta.Any],
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            tier: Tier,
            again: int,
            runtime: JitRuntime,
    ) -> None:
        # The direct entry (lowering.entries: one for the process) is made this code's too, once the code is
        # attached - where the code is one it can enter. Not for code whose calls are being counted toward another
        # compile - a direct call is not counted - nor for code made to run with its events watched.
        watched = runtime.runs_under_monitoring(code)
        deps_obj = md.get('deps')
        dep_addr = deps_obj.addr if deps_obj is not None and deps_obj.has_deps else 0
        deopt_bytes = int(md.get('deopt_table_bytes', 0))
        _rt.attach_code(code, compiled_mem, 0, _native_keepalive(md), again, watched, dep_addr, deopt_bytes)
        if not (plan.keep_deopt_base and prev is not None and 'deopts_at_compile' in prev):
            # Re-stamp deopt baseline AFTER attach_code so in-flight deopts from the retired version do not count
            # against the freshly attached code.
            attached = _rt.get_code_state(code)
            md['deopts_at_compile'] = attached['deopts']
            attached_deopt_sites = attached['deopt_sites']
            md['deopt_sites_at_compile'] = dict(attached_deopt_sites) if attached_deopt_sites else EMPTY_DICT
            md['native_calls_at_compile'] = attached['native_calls']

        if self.direct_entries and tier.speculates and not again and not watched:
            if has_direct_entry(code):
                _rt.set_direct_entry(code, stubs(SymbolTable(_rt.get_helper_addrs()), get_native_target()).known)
            if (fl_off := md.get('frameless_offset')) is not None:
                _rt.set_frameless_entry(code, compiled_mem.addr + fl_off)
            if (ub_off := md.get('unboxed_offset')) is not None and (ub_sig := md.get('unboxed_sig')):
                _rt.set_unboxed_entry(code, compiled_mem.addr + ub_off, ub_sig)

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

    def _update_wait_queues(
            self,
            code: types.CodeType,
            md: dict[str, ta.Any],
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            tier: Tier,
            callees: ta.Mapping[types.CodeType, ProfileStore],
            waited_for: ta.Sequence[types.CodeType],
            runtime: JitRuntime,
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
        with self._waiting_lock:
            for spliced_callee in callees:
                if spliced_callee is not code:
                    _add_weak(self._splicers, spliced_callee)

            if md.get('held_back') and plan.retiers < MAX_RETIERS and waited_for:
                for callee in waited_for:
                    callee_md = runtime.get_compiled_metadata(callee)
                    if callee_md is not None and callee_md.get('kind') == tier.kind:
                        wake_self = True
                        break
                    _add_weak(self._waiting, callee)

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
            elif (fl_waits := md.get('fl_wait_states')) and plan.retiers < MAX_RETIERS:
                if all(_rt.state_frameless_status(sa) == 1 for sa in fl_waits):
                    wake_self = True
                else:
                    code_ref = self._register_state_waiters(
                        self._fl_waiting, code, code_ref, fl_waits,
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
                (plan.retiers == 0 if md.get('ub_wait_all') else plan.retiers < MAX_RETIERS)
            ):
                ub_ready = (
                    all(_rt.state_unboxed_sig(sa) != 0 for sa in ub_waits) and
                    any(_rt.state_unboxed_sig(sa) > 0 for sa in ub_waits)
                ) if md.get('ub_wait_all') else any(_rt.state_unboxed_sig(sa) > 0 for sa in ub_waits)
                if ub_ready:
                    wake_self = True
                else:
                    code_ref = self._register_state_waiters(
                        self._ub_waiting, code, code_ref, ub_waits,
                        lambda sa: _rt.state_unboxed_sig(sa) != 0,
                    )

        return wake_self, to_wake

    def _cannot(
            self,
            runtime: JitRuntime,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
            prev: ta.Mapping[str, ta.Any] | None,
            plan: Plan,
            hinted: bool,
            reason: str,
            detail: str,
    ) -> None:
        """A compile could not be made: where the function goes."""

        if hinted:
            # It was made from the interpreter's hints: the same compile from nothing, before the function loses
            # anything for a guess. (A hint makes typed code, and typed code can ask of the back end what the
            # plain code does not: seventy locals held as machine numbers round one loop are more values across
            # an edge than its parallel move takes - docs/84.)
            self.hints['failed'] = self.hints.get('failed', 0) + 1
            self._compile(runtime, code, dicts, prev, dc.replace(plan, hinted=False))
            return

        was = BY_KIND.get(str(prev.get('kind'))) if prev is not None else None
        if plan.tier.speculates and was is not None and was.speculates:
            # optimized code that could not be made again: back to the first tier, for good
            self._compile(
                runtime, code, dicts, prev, Plan(ENTRY, settled=True, observed=plan.observed, storms=plan.storms))
            return

        def _commit_failure() -> None:
            failure = CompileFailure(reason=str(reason), detail=str(detail), instructions=format_instructions(code))
            # this engine's code is attached and still right - the first tier's, which goes on running: kept. With
            # nothing attached the function is the interpreter's from here on.
            runtime.engine_failed(code, failure, keep_code=was is not None)

        runtime.run_clean(_commit_failure)


# Pre-populate `dc.replace` field-name caches for `Plan` and `Inputs` on import (clean heap) so worker threads never
# allocate `_FieldNames` NamedTuples into temporary compiler segments.
dc.replace(Plan(ENTRY))
dc.replace(Inputs())
