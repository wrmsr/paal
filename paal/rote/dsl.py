"""
What rote takes from CPython's instruction definitions (paal.pyops, over its copy of Python/bytecodes.c).

The interpreter's specialized instructions are defined there as sequences of micro-ops, each with the inline-cache
entries it reads: `LOAD_ATTR_INSTANCE_VALUE = unused/1 + _GUARD_TYPE_VERSION + _CHECK_MANAGED_OBJECT_HAS_VALUES +
_LOAD_ATTR_INSTANCE_VALUE + unused/5 + _PUSH_NULL_CONDITIONAL`. rote lowers a specialized instruction as that sequence:
it has an emitter per micro-op (paal.rote.uops), and everything about how they go together - which micro-ops, in what
order, where each one's cache entries are in the instruction, how many stack items each takes and leaves - is read
here, from the definitions, not written down again.
"""
import functools
import hashlib
import opcode
import os.path
import typing as ta

from .. import pyops
from ..pyops.analyzer import Analysis
from ..pyops.analyzer import Skip
from ..pyops.analyzer import Uop
from ..pyops.analyzer import analyze_files


##


class CacheOperand(ta.NamedTuple):
    name: str
    size: int  # in code units (16 bits each): 1, 2 or 4
    unit: int  # where it is: code units from the instruction's own (so the first cache entry is 1)


class Part(ta.NamedTuple):
    uop: str
    caches: tuple[CacheOperand, ...]


class Form(ta.NamedTuple):
    """A specialized instruction: a member of an adaptive family."""

    name: str
    family: str  # the family's head - the instruction as the compiler emits it, and its adaptive form: 'LOAD_ATTR'
    opcode: int
    parts: tuple[Part, ...]
    cache_units: int


class Family(ta.NamedTuple):
    """
    A family the specializer works on: its head starts with a `_SPECIALIZE_*` micro-op, whose adaptive counter is the
    head's - and every member's - first cache entry. (The definitions also call LOAD_CONST, RESUME and JUMP_BACKWARD
    families: instructions that rewrite themselves once, with no counter and nothing to guard. They are not here.)
    """

    name: str
    opcode: int
    cache_units: int
    members: tuple[str, ...]


@functools.cache
def analysis() -> Analysis:
    src = os.path.join(os.path.dirname(pyops.__file__), 'csrc', 'bytecodes.c')
    return analyze_files([src])


def _opcode_of(name: str) -> int:
    # (the running interpreter's numbering: `opcode` is generated from the same definitions)
    if name in opcode.opmap:
        return opcode.opmap[name]
    return opcode._specialized_opmap[name]  # type: ignore[attr-defined]  # noqa: SLF001


@functools.cache
def families() -> ta.Mapping[str, Family]:
    out: dict[str, Family] = {}
    a = analysis()
    for fam in a.families.values():
        head = a.instructions[fam.name]
        first = next((p for p in head.parts if isinstance(p, (Uop, Skip))), None)
        if not (
                isinstance(first, Uop) and
                first.name.startswith('_SPECIALIZE_') and
                first.caches and
                first.caches[0].name == 'counter' and
                first.caches[0].size == 1
        ):
            continue

        out[fam.name] = Family(
            fam.name,
            _opcode_of(fam.name),
            head.size - 1,
            tuple(m.name for m in fam.members),
        )

    return out


@functools.cache
def forms() -> ta.Mapping[str, Form]:
    out: dict[str, Form] = {}
    a = analysis()
    for fam in a.families.values():
        if fam.name not in families():
            continue

        for member in fam.members:
            unit = 1
            parts: list[Part] = []
            for part in member.parts:
                if isinstance(part, Skip):
                    unit += part.size

                elif isinstance(part, Uop):
                    caches = []
                    for c in part.caches:
                        caches.append(CacheOperand(c.name, c.size, unit))
                        unit += c.size

                    parts.append(Part(part.name, tuple(caches)))

                else:  # (Flush, Label: nothing of an instruction's lowering)
                    pass

            out[member.name] = Form(
                member.name,
                fam.name,
                _opcode_of(member.name),
                tuple(parts),
                member.size - 1,
            )

    return out


def uop(name: str) -> Uop:
    """
    A micro-op, by the name a form's parts give it. An instruction the definitions give whole - `inst(NOP, ...)`, not
    a `macro` of `op`s - has its body as the one micro-op `_NOP`, which the definitions' table files under the
    instruction's name: found here under its own.
    """

    uops = analysis().uops
    found = uops.get(name)
    if found is None and name.startswith('_'):
        whole = uops.get(name[1:])
        if whole is not None and whole.name == name:
            found = whole

    if found is None:
        raise KeyError(name)
    return found


def uop_fingerprint(name: str) -> str:
    """
    A digest of a micro-op's definition - annotations, stack effect, cache entries, body tokens (no comments, no
    whitespace). An emitter is a hand transcription of the body; the digest it was written against is pinned
    (paal.rote.uops.pins), so that a body changed by a version bump is found by name, not by a miscompile.
    """

    u = uop(name)
    ins = ' '.join(f'{i.name}::{i.size}:{int(i.peek)}' for i in u.stack.inputs)
    outs = ' '.join(f'{i.name}::{i.size}:{int(i.peek)}' for i in u.stack.outputs)
    caches = ' '.join(f'{c.name}/{c.size}' for c in u.caches)
    body = ' '.join(t.text for t in u.body.tokens())
    text = f'uop {u.name} [{" ".join(u.annotations)}] ({ins} -- {outs}) caches[{caches}] {body}'
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def uop_text(name: str) -> str:
    """A micro-op's body as the definitions have it, for reading beside its emitter."""

    return ' '.join(t.text for t in uop(name).body.tokens())


def _main(argv: ta.Sequence[str]) -> None:
    """`python -m paal.rote.dsl NAME ...`: a form's micro-ops and cache entries, or a micro-op's definition."""

    import re  # noqa: PLC0415

    for name in argv:
        if name in forms():
            f = forms()[name]
            print(f'{f.name} (family {f.family}, opcode {f.opcode}, {f.cache_units} cache units):')
            for part in f.parts:
                caches = ' '.join(f'{c.name}/{c.size}@{c.unit}' for c in part.caches)
                print(f'    {part.uop}  {caches}')

        elif name in families():
            fam = families()[name]
            print(f'family {fam.name}: {" ".join(fam.members)}')

        else:
            u = uop(name)
            ins = ', '.join(i.name + (f'[{i.size}]' if i.size else '') for i in u.stack.inputs)
            outs = ', '.join(i.name + (f'[{i.size}]' if i.size else '') for i in u.stack.outputs)
            caches = ' '.join(f'{c.name}/{c.size}' for c in u.caches)
            body = re.sub(r'\s*;\s*', ';\n    ', uop_text(name))
            print(f'{name} ({caches}) ({ins} -- {outs})  [{uop_fingerprint(name)}]\n    {body}')


if __name__ == '__main__':
    import sys

    _main(sys.argv[1:])
