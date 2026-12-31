"""
Grouped frozen input records for HIR bytecode-to-graph lifting.

Replaces the 26-kwarg `Lifter(...)` / `lift(...)` parameter bag with four cohesive frozen input records:
`LiftTarget`, `LiftFeedback`, `LiftEnvironment`, and `LiftCallbacks`.
"""
import types
import typing as ta

from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....utils import dataclasses as dc
from ...lowering.shaperegistry import UnboxedShapeRegistry
from ...profiling.profile import EmptyProfile
from ...profiling.profile import Profile
from ...profiling.recording import Recording
from ..plans import NO_CALL_PLANS
from ..plans import CallPlans
from ..tracking import NO_SPLICED_SITES
from ..tracking import SplicedSites
from .inliningstate import InliningConfig


##


@dc.dataclass(frozen=True, slots=True)
class LiftTarget:
    """What is being lifted: the code object, its decoded CFG, and total localsplus frame slot count."""

    code: types.CodeType
    decoded: DecodedCode = dc.field() | dc.field_options(repr_fn='short')
    nlocalsplus: int


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LiftFeedback:
    """Profile readouts, call plans, spliced-site policy, despecialized/overflow site sets, and recording."""

    profile: Profile = dc.field(default_factory=EmptyProfile) | dc.field_options(repr_fn='short')
    profiles: ta.Callable[[types.CodeType], Profile | None] | None = (
        dc.field(default=None) | dc.field_options(repr_fn='or_none')
    )
    calls: CallPlans = dc.field(default=NO_CALL_PLANS) | dc.field_options(repr_fn='short')
    spliced: SplicedSites = NO_SPLICED_SITES
    despecialized: ta.AbstractSet[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    big_ints: ta.AbstractSet[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    managed_dict: ta.AbstractSet[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    recording: Recording | None = dc.field(default=None) | dc.field_options(repr_fn='short')


DEFAULT_LIFT_FEEDBACK = LiftFeedback()


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LiftEnvironment:
    """Compilation environment flags, watched module dicts, and inlining tuning configuration."""

    observed: bool = False
    dicts: tuple[dict, dict] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    watched: bool = False
    speculates: bool = True
    direct_entries: bool = True
    allow_instrumented: bool = False
    inlining: InliningConfig | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    no_splice: ta.AbstractSet[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')


DEFAULT_LIFT_ENVIRONMENT = LiftEnvironment()


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LiftCallbacks:
    """Optional external planner, generic-instruction predicates, abort hook, and per-compile state caches."""

    plan_callee: ta.Callable[
        [types.CodeType, Profile, DecodedCode],
        tuple[CallPlans, ta.Sequence[object]],
    ] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    runnable: ta.Callable[[DecodedInstr], bool] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    calls_python: ta.Callable[[DecodedInstr], bool] | None = (
        dc.field(default=None) | dc.field_options(repr_fn='or_none')
    )
    check_abort: ta.Callable[[], None] | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    frameless_cache: dict[int, bool] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    unboxed_sig_cache: dict[int, int] | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    unboxed_shapes: UnboxedShapeRegistry | None = dc.field(default=None) | dc.field_options(repr_fn='short')


DEFAULT_LIFT_CALLBACKS = LiftCallbacks()
