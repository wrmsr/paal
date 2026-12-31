"""
A store read back: as the lifter's `Profile`, and as the readout the shared site planners take.

A compile works from one picture: each instruction's words are read once, the first time anything asks, and the
answer kept - the code that writes them may well be running meanwhile.
"""
import types
import typing as ta

from ... import _rt
from ...bytecode.decoding import DecodedCode
from ...feedback import KNOWN_BUILTINS
from ...feedback import SiteFeedback
from ...feedback import TypeFeedback
from ...workers.threads import defer_clean_warm
from ...workers.threads import is_scratch_thread
from .kinds.callees import Callee
from .kinds.callees import Callees
from .kinds.operand_types import OperandTypes
from .kinds.operand_types import Seen
from .kinds.receivers import Receiver
from .kinds.receivers import Receivers
from .probes import Lookup
from .probes import Probe
from .probes import the
from .profile import Profile
from .store import ProfileStore


T = ta.TypeVar('T')

ResolveCode: ta.TypeAlias = ta.Callable[[int], types.CodeType | None]


##


def _no_code(addr: int) -> types.CodeType | None:
    return None


class RecordedProfile(Profile):
    """What this engine's own code recorded of a code object (its store), as a profile."""

    def __init__(
            self,
            store: ProfileStore,
            *,
            resolve_code: ResolveCode | None = None,
            big_ints: frozenset[int] = frozenset(),
            despecialized: frozenset[int] = frozenset(),
            managed_dict: frozenset[int] = frozenset(),
    ) -> None:
        super().__init__()

        self._store = store
        self._big_ints = big_ints
        self._despecialized = despecialized
        self._managed_dict = managed_dict

        # A readout is a point of rest (docs/63): the types running code noted since the last one are held weakly
        # from here on, and an address resolves to the type noted at it while that type lives. One answer an
        # address, for the picture's sake.
        # On ephemeral `paal-scratch` threads, defer settling to the clean `paal-jit` thread so permanent
        # `PyWeakref_NewRef` objects never land in scratch mimalloc segments (`paal_noted_type` already resolves
        # unsettled strong entries directly).
        if is_scratch_thread():
            defer_clean_warm(_rt.settle_noted_types)
        else:
            _rt.settle_noted_types()
        noted_at: dict[int, ta.Any] = {}

        def _noted(addr: int) -> ta.Any:
            try:
                return noted_at[addr]
            except KeyError:
                obj = noted_at[addr] = _rt.noted_type(addr)
                return obj

        def live(addr: int) -> type | None:
            obj = _noted(addr)
            return obj if isinstance(obj, type) else None

        def live_func(addr: int) -> types.FunctionType | None:
            obj = _noted(addr)
            return obj if type(obj) is types.FunctionType else None

        self._look = Lookup(live, resolve_code if resolve_code is not None else _no_code, live_func)
        self._answers: dict[tuple[str, int], ta.Any] = {}

    @property
    def store(self) -> ProfileStore:
        return self._store

    def big_int_sites(self) -> frozenset[int]:
        return self._big_ints

    def despecialized_sites(self) -> frozenset[int]:
        return self._despecialized

    def managed_dict_sites(self) -> frozenset[int]:
        return self._managed_dict

    def read(self, probe: type[Probe[T]], offset: int) -> T | None:
        key = (probe.name, offset)
        try:
            return ta.cast('T | None', self._answers[key])
        except KeyError:
            words = self._store.read(*key)
            answer = self._answers[key] = None if words is None else the(probe).read(words, self._look)
            return answer


##


def _operand(seen: Seen) -> TypeFeedback:
    if seen.types == 0:
        return TypeFeedback('unobserved')

    if seen.types > 1:
        return TypeFeedback('polymorphic')

    return TypeFeedback('monomorphic', seen.cls)


def _owner(owner: Receiver) -> TypeFeedback:
    if owner.things == 0:
        return TypeFeedback('unobserved')

    if owner.things == 1:
        return TypeFeedback('monomorphic', owner.cls, receiver=owner.itself)

    if owner.things == 2:
        return TypeFeedback('bimorphic', owner.cls, type2=owner.second)

    return TypeFeedback('polymorphic')


def _callee(callee: Callee) -> TypeFeedback:
    kind = callee.kind

    if kind == 'never':
        return TypeFeedback('unobserved')

    if kind in ('several', 'poly'):
        return TypeFeedback('polymorphic')

    if kind == 'function':
        return TypeFeedback('monomorphic', None, code=callee.code)

    if kind == 'bound':
        return TypeFeedback('monomorphic', None, code=callee.code, bound=True)

    if kind == 'builtin':
        # (one of the builtins the planners know by their method definition - or just "a builtin")
        return TypeFeedback('monomorphic', None, builtin=KNOWN_BUILTINS.get(callee.addr), c_function=True)

    if kind == 'instance':
        return TypeFeedback('monomorphic', callee.cls, instance=True)

    if kind == 'class':
        return TypeFeedback('monomorphic', callee.cls)

    return TypeFeedback('monomorphic', None, addr=callee.addr)


class SiteReadout:
    """
    A recorded profile in the terms the site planners every engine shares are written in (paal.sites, which ask a
    `readout()` of their feedback): each instruction's operands as `TypeFeedback`. The one place this engine's own
    answers are put into that vocabulary - and only the kinds those planners plan from.
    """

    def __init__(self, profile: Profile, decoded: DecodedCode) -> None:
        super().__init__()

        sites: dict[int, SiteFeedback] = {}
        for instr in decoded.instrs:
            operands: tuple[TypeFeedback, ...] | None = None

            if (callee := profile.read(Callees, instr.offset)) is not None:
                operands = (_callee(callee),)

            elif (seen := profile.read(OperandTypes, instr.offset)) is not None:
                operands = tuple(_operand(s) for s in seen)

            elif (owner := profile.read(Receivers, instr.offset)) is not None:
                operands = (_owner(owner),)

            if operands is not None:
                sites[instr.offset] = SiteFeedback(instr.offset, instr.opinfo.name, operands)

        self._sites = sites

        # What to hand a planner that asks for a resolver of code addresses beside the readout - and takes None to
        # mean that no call target can be vouched for: the targets in this readout are code objects already.
        self.resolved: ResolveCode = _no_code

    def readout(self, resolve_code: ResolveCode | None = None) -> dict[int, SiteFeedback]:
        # (the profile resolved what it recorded with the session's own resolver already)
        return self._sites
