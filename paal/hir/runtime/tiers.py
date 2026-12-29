"""
The tiers of this engine: each a policy for one compiler, not a compiler.

A tier says what a compile of it may take for granted and what its code records. The first makes every
instruction itself - nothing speculated, so nothing of it can turn out wrong - and records; the optimizing tier is
made from what was recorded. Everything else about a compile - an instruction a storm named, a frame that is
looked at, sites that are counted - is the function's own history, kept with its code, and applies in any tier.

A tier is data: another one is another entry here, and the engine goes from one to the next by `then`.
"""
import typing as ta

from ...utils import dataclasses as dc


if ta.TYPE_CHECKING:
    from ..profiling.probes import Probe


##


@dc.dataclass(frozen=True, slots=True)
class Tier:
    name: str
    # what its code's metadata says it is (`kind`: what the session, the tests and the tools ask after)
    kind: str
    # made from the profile: typed forms and guards that leave, calls planned, bodies spliced in, globals held
    # constant - where False the compile asks nothing of what was recorded and leans on none of it
    speculates: bool
    # where it is not made from the profile: it may be made from what the interpreter's own specialization says
    # of the code instead (profiling.hints) - a guess, there before anything of ours has run
    hints: bool
    # the kinds of profiling its code records, by name: None for every kind there is (that is recorded as a matter
    # of course: profiling.probes, `always`)
    records: frozenset[str] | None
    # after this many entries of its code the next tier's compile is asked for (0: never)
    promote_after: int
    # the tier a function goes to from this one
    then: str | None

    def probes(self) -> tuple[Probe, ...]:
        from ..profiling.probes import kinds  # noqa: PLC0415

        have = kinds()
        if self.records is None:
            return tuple(p for p in have.values() if p.always)
        return tuple(have[name] for name in sorted(self.records))


# every instruction as itself - or typed where the interpreter already knew its operands - and everything recorded
FIRST = Tier(
    name='first',
    kind='hir_first',
    speculates=False,
    hints=True,
    records=None,
    promote_after=16,
    then='optimizing',
)

# made from what the first recorded; records nothing
OPTIMIZING = Tier(
    name='optimizing',
    kind='hir',
    speculates=True,
    hints=False,
    records=frozenset(),
    promote_after=0,
    then=None,
)

TIERS: ta.Mapping[str, Tier] = frozendict({t.name: t for t in (FIRST, OPTIMIZING)})
BY_KIND: ta.Mapping[str, Tier] = frozendict({t.kind: t for t in TIERS.values()})

# where a function starts
ENTRY = FIRST
