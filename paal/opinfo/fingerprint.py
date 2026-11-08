"""
DSL fingerprints for the hand-authored recipes. A recipe in recipes.py is a hand transcription of an instruction's
bytecodes.c definition, and _gen can only check its stack effect and properties against the DSL - so a changed body
under an unchanged signature (3.14.10's SET_ADD type check, docs/35) regenerates an identical table while the semantics
drift. Each hand recipe therefore pins the fingerprint of the definition it was written against, and _gen refuses to
build when the two differ: the change must be reviewed, and the recipe re-pinned, by a person.

The fingerprint covers the instruction's whole definition, in order - each uop's name, annotations, stack effect, cache
entries and body tokens, plus the cache skips between uops - but not comments or whitespace (the lexer drops comments;
tokens are joined canonically). It leaves out the _SPECIALIZE_* uops: recipes deliberately ignore specialization and
quickening, so a change there is the adaptive interpreter's business, not a recipe's.
"""
import hashlib

from ..pyops.analyzer import Instruction
from ..pyops.analyzer import Skip
from ..pyops.analyzer import StackItem
from ..pyops.analyzer import Uop


##


_SPECIALIZE_PREFIX = '_SPECIALIZE_'


def _stack_items(items: list[StackItem]) -> str:
    return ' '.join(f'{i.name}:{i.type or ""}:{i.size}:{int(i.peek)}' for i in items)


def _uop_text(uop: Uop) -> str:
    caches = ' '.join(f'{c.name}/{c.size}' for c in uop.caches)
    body = ' '.join(t.text for t in uop.body.tokens())
    return (
        f'uop {uop.name} [{" ".join(uop.annotations)}] '
        f'({_stack_items(uop.stack.inputs)} -- {_stack_items(uop.stack.outputs)}) '
        f'caches[{caches}] {body}'
    )


def dsl_text(inst: Instruction) -> str:
    """The canonical text the fingerprint hashes (exposed for debugging a mismatch)."""

    lines: list[str] = []
    for part in inst.parts:
        if isinstance(part, Uop):
            if not part.name.startswith(_SPECIALIZE_PREFIX):
                lines.append(_uop_text(part))
        elif isinstance(part, Skip):
            lines.append(f'skip {part.size}')
        else:
            lines.append(type(part).__name__.lower())
    return '\n'.join(lines)


def dsl_fingerprint(inst: Instruction) -> str:
    """A short, stable digest of an instruction's DSL definition (see module docstring)."""

    return hashlib.sha256(dsl_text(inst).encode()).hexdigest()[:12]
