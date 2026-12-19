"""
The definitions the emitters were written against.

An emitter (paal.rote.uops) is a hand transcription of a micro-op's body in bytecodes.c, and nothing can check a
transcription but a person. What can be checked is that the body is still the one that was transcribed: each
emitter's micro-op has the digest of its definition (dsl.uop_fingerprint) pinned in `_pins.py`, and a test holds the
two together. On a CPython bump the test names every micro-op whose definition moved; each is read against its emitter
again, and then - only then - re-pinned:

    python -m paal.rote.pins            rewrite _pins.py from the definitions as they are now
    python -m paal.rote.pins --check    list the emitters whose pin is missing or stale
"""
import os.path
import sys
import typing as ta

from . import dsl
from . import uops  # noqa: F401  (the emitters register themselves)
from .site import UOPS


##


def current() -> dict[str, str]:
    return {name: dsl.uop_fingerprint(name) for name in sorted(UOPS)}


def pinned() -> ta.Mapping[str, str]:
    try:
        from ._pins import PINS  # noqa: PLC0415
    except ImportError:
        return {}

    return PINS


def stale() -> list[str]:
    """The emitters whose micro-op's definition is not the one pinned (or has no pin), and pins with no emitter."""

    cur, pin = current(), pinned()
    return sorted(n for n in cur.keys() | pin.keys() if cur.get(n) != pin.get(n))


def write() -> None:
    lines = [
        '"""The definition each micro-op emitter was written against (generated: python -m paal.rote.pins)."""',
        '',
        '',
        'PINS: frozendict[str, str] = frozendict({',
        *(f'    {name!r}: {fp!r},' for name, fp in current().items()),
        '})',
        '',
    ]
    with open(os.path.join(os.path.dirname(__file__), '_pins.py'), 'w') as f:
        f.write('\n'.join(lines))


def _main(argv: ta.Sequence[str]) -> int:
    if '--check' in argv:
        names = stale()
        for n in names:
            print(n)
        print(f'{len(names)} stale of {len(current())} emitters')
        return 1 if names else 0

    write()
    print(f'{len(current())} emitters pinned')
    return 0


if __name__ == '__main__':
    raise SystemExit(_main(sys.argv[1:]))
