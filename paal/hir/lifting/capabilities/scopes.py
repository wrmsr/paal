"""
Layer-1 lifting capability: `LiftScope`, `LiftScopeStack` interface, and `StandardLiftScopeStack` implementation.

Replaces the 11 mutable per-function cursor fields manually saved/restored by `LifterSnapshot` during splicing with
an explicit stack of `LiftScope` records and a clean `enter_callee(...)` context manager.
"""
import abc
import contextlib
import types
import typing as ta

from ....bytecode.consumers import consuming_call_across
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....utils import dataclasses as dc
from ....utils.abstract import Abstract
from ...profiling.profile import EmptyProfile
from ...profiling.profile import Profile
from ..bigints import find_wide_chain_sites
from ..bigints import infer_profile_big_ints
from ..errors import HirUnsupportedError
from ..plans import CallPlans
from ..tracking import Inline


##


@dc.dataclass(slots=True)
class LiftScope:
    """Per-function bytecode, profile, call-plan, and inlining scope pushed onto `LiftScopeStack`."""

    code: types.CodeType
    decoded: DecodedCode = dc.field() | dc.field_options(repr_fn='short')
    profile: Profile = dc.field() | dc.field_options(repr_fn='short')
    call_plans: CallPlans = dc.field() | dc.field_options(repr_fn='short')
    big_ints: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    despecialized: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    managed_dict: frozenset[int] = dc.field() | dc.field_options(repr_fn='short')
    wide_chain_sites: frozenset[int] = dc.field(default=frozenset()) | dc.field_options(repr_fn='short')
    inline: Inline | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    ordered: list[DecodedInstr] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    at: dict[int, int] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    sites: dict[int, tuple[DecodedBlock, int]] | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    @classmethod
    def make(
            cls,
            *,
            code: types.CodeType,
            decoded: DecodedCode,
            profile: Profile,
            call_plans: CallPlans,
            big_ints: frozenset[int],
            wide_chain_sites: frozenset[int] = frozenset(),
            despecialized: frozenset[int],
            managed_dict: frozenset[int],
            inline: Inline | None = None,
    ) -> LiftScope:
        ordered = sorted(decoded.instrs, key=lambda i: i.offset)
        return cls(
            code=code,
            decoded=decoded,
            profile=profile,
            call_plans=call_plans,
            big_ints=big_ints,
            wide_chain_sites=wide_chain_sites - big_ints,
            despecialized=despecialized,
            managed_dict=managed_dict,
            inline=inline,
            ordered=ordered,
            at={instr.offset: idx for idx, instr in enumerate(ordered)},
        )

    @classmethod
    def for_callee(
            cls,
            *,
            code: types.CodeType,
            decoded: DecodedCode,
            inline: Inline,
            profile: Profile | None,
            call_plans: CallPlans,
    ) -> LiftScope:
        eff_profile = profile if profile is not None else EmptyProfile()
        wide_sites = find_wide_chain_sites(code, decoded, profile) if profile is not None else frozenset()
        big_ints = (
            profile.big_int_sites() | infer_profile_big_ints(code, decoded, profile, wide_sites=wide_sites)
            if profile is not None else
            frozenset()
        )
        despecialized = profile.despecialized_sites() if profile is not None else frozenset()
        managed_dict = profile.managed_dict_sites() if profile is not None else frozenset()
        return cls.make(
            code=code,
            decoded=decoded,
            profile=eff_profile,
            call_plans=call_plans,
            big_ints=big_ints,
            wide_chain_sites=wide_sites,
            despecialized=despecialized,
            managed_dict=managed_dict,
            inline=inline,
        )


class LiftScopeStack(Abstract):
    """Explicit stack of active outer/callee lifting scopes and bytecode-cursor lookahead helpers."""

    @property
    @abc.abstractmethod
    def current(self) -> LiftScope:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def root(self) -> LiftScope:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def code(self) -> types.CodeType:
        """The code whose instruction is being lifted: the function's own, or - in a spliced body - the callee's."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def decoded(self) -> DecodedCode:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def profile(self) -> Profile:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def call_plans(self) -> CallPlans:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def big_ints(self) -> frozenset[int]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def wide_chain_sites(self) -> frozenset[int]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def despecialized(self) -> frozenset[int]:
        """Despecialized site offsets for the current scope (outer function or spliced callee)."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def managed_dict(self) -> frozenset[int]:
        """Managed-dict site offsets for the current scope (outer function or spliced callee)."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def inline(self) -> Inline | None:
        raise NotImplementedError

    @inline.setter
    @abc.abstractmethod
    def inline(self, value: Inline | None) -> None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def ordered(self) -> list[DecodedInstr]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def at(self) -> dict[int, int]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def taken(self) -> set[tuple[int, int]]:
        raise NotImplementedError

    @taken.setter
    @abc.abstractmethod
    def taken(self, value: set[tuple[int, int]]) -> None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def null_done(self) -> tuple[int, int] | None:
        raise NotImplementedError

    @null_done.setter
    @abc.abstractmethod
    def null_done(self, value: tuple[int, int] | None) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def enter_callee(
            self,
            *,
            code: types.CodeType,
            decoded: DecodedCode,
            inline: Inline,
            profile: Profile | None,
            call_plans: CallPlans,
    ) -> contextlib.AbstractContextManager[LiftScope]:
        """Push a callee `LiftScope` for the duration of a `with` block and always pop it on exit."""

        raise NotImplementedError

    @abc.abstractmethod
    def site(self, instr: DecodedInstr) -> tuple[DecodedBlock, int] | None:
        raise NotImplementedError

    @abc.abstractmethod
    def after(self, instr: DecodedInstr) -> DecodedInstr:
        raise NotImplementedError

    @abc.abstractmethod
    def next_in_block(self, instr: DecodedInstr) -> DecodedInstr | None:
        raise NotImplementedError

    @abc.abstractmethod
    def paired_null(self, instr: DecodedInstr) -> DecodedInstr | None:
        raise NotImplementedError

    @abc.abstractmethod
    def take(self, instr: DecodedInstr) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def skip(self, instr: DecodedInstr) -> None:
        raise NotImplementedError


class StandardLiftScopeStack(LiftScopeStack):
    """Concrete Layer-1 `LiftScopeStack` implementation (zero upward collaborator references)."""

    def __init__(self, root: LiftScope) -> None:
        super().__init__()

        self._stack: list[LiftScope] = [root]
        self._cur: LiftScope = root
        self._taken: set[tuple[int, int]] = set()
        self._null_done: tuple[int, int] | None = None

    @property
    def current(self) -> LiftScope:
        return self._cur

    @property
    def root(self) -> LiftScope:
        return self._stack[0]

    @property
    def code(self) -> types.CodeType:
        return self._cur.code

    @property
    def decoded(self) -> DecodedCode:
        return self._cur.decoded

    @property
    def profile(self) -> Profile:
        return self._cur.profile

    @property
    def call_plans(self) -> CallPlans:
        return self._cur.call_plans

    @property
    def big_ints(self) -> frozenset[int]:
        return self._cur.big_ints

    @property
    def wide_chain_sites(self) -> frozenset[int]:
        return self._cur.wide_chain_sites

    @property
    def despecialized(self) -> frozenset[int]:
        return self._cur.despecialized

    @property
    def managed_dict(self) -> frozenset[int]:
        return self._cur.managed_dict

    @property
    def inline(self) -> Inline | None:
        return self._cur.inline

    @inline.setter
    def inline(self, value: Inline | None) -> None:
        self._cur.inline = value

    @property
    def ordered(self) -> list[DecodedInstr]:
        return self._cur.ordered

    @property
    def at(self) -> dict[int, int]:
        return self._cur.at

    @property
    def taken(self) -> set[tuple[int, int]]:
        return self._taken

    @taken.setter
    def taken(self, value: set[tuple[int, int]]) -> None:
        self._taken = value

    @property
    def null_done(self) -> tuple[int, int] | None:
        return self._null_done

    @null_done.setter
    def null_done(self, value: tuple[int, int] | None) -> None:
        self._null_done = value

    @contextlib.contextmanager
    def enter_callee(
            self,
            *,
            code: types.CodeType,
            decoded: DecodedCode,
            inline: Inline,
            profile: Profile | None,
            call_plans: CallPlans,
    ) -> ta.Iterator[LiftScope]:
        scope = LiftScope.for_callee(
            code=code,
            decoded=decoded,
            inline=inline,
            profile=profile,
            call_plans=call_plans,
        )
        self._stack.append(scope)
        self._cur = scope
        try:
            yield scope
        finally:
            self._stack.pop()
            self._cur = self._stack[-1]

    def site(self, instr: DecodedInstr) -> tuple[DecodedBlock, int] | None:
        cur = self._cur
        sites = cur.sites
        if sites is None:
            sites = cur.sites = {
                i.offset: (block, k)
                for block in cur.decoded.blocks
                for k, i in enumerate(block.instrs)
            }

        pair = sites.get(instr.offset)
        return pair if pair is not None and pair[0].instrs[pair[1]] is instr else None

    def after(self, instr: DecodedInstr) -> DecodedInstr:
        cur = self._cur
        at = cur.at[instr.offset] + 1
        if at >= len(cur.ordered):
            raise HirUnsupportedError('layout', f'nothing follows {instr.opinfo.name} at {instr.offset}')
        return cur.ordered[at]

    def next_in_block(self, instr: DecodedInstr) -> DecodedInstr | None:
        site = self.site(instr)
        if site is None or site[1] + 1 >= len(site[0].instrs):
            return None
        return site[0].instrs[site[1] + 1]

    def paired_null(self, instr: DecodedInstr) -> DecodedInstr | None:
        site = self.site(instr)
        if site is None:
            return None
        block, k = site
        if k + 2 >= len(block.instrs) or block.instrs[k + 1].opinfo.name != 'PUSH_NULL':
            return None
        if consuming_call_across(self._cur.decoded, block, k) is None:
            return None
        return block.instrs[k + 1]

    def take(self, instr: DecodedInstr) -> None:
        self._taken.add((id(self._cur.code), instr.offset))

    def skip(self, instr: DecodedInstr) -> None:
        self._null_done = (id(self._cur.code), instr.offset)
