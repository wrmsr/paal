"""
Baseline coverage census.

Over a corpus of .py files, compile each and walk every (nested) code object - functions, methods, comprehensions,
lambdas, the PEP-649 `__annotate__` scopes - asking whether the baseline front-end can decode it. Reports the fraction
compilable and ranks the unsupported opcodes by how many code objects they block (`usage`) and by how many they *solely*
block (`sole` - the marginal unlock of adding just that one op). This is how the coverage push is prioritized, and a
standing regression signal: point it at our own tree and watch the number climb as op support grows.

    python -m paal.tools.census paal pyasm pyqbe pyops        # our own code (the self-hosting corpus)
    python -m paal.tools.census $(python -c 'import os,sysconfig;print(sysconfig.get_path("stdlib"))')
"""
import collections
import dataclasses as dc
import dis
import glob
import os
import sys
import types
import typing as ta

from ..bytecode.decoding import _SKIP  # noqa: PLC2701
from ..bytecode.decoding import UnsupportedError
from ..bytecode.decoding import decode
from ..opinfo import OP_INFO_BY_NAME


_SUPPORTED = set(OP_INFO_BY_NAME) | set(_SKIP) | {'CACHE', 'EXTENDED_ARG'}


def _walk(code: types.CodeType) -> ta.Iterator[types.CodeType]:
    yield code
    for c in code.co_consts:
        if isinstance(c, types.CodeType):
            yield from _walk(c)


@dc.dataclass(frozen=True)
class Census:
    total: int        # code objects (excluding module bodies)
    compilable: int   # of which the baseline front-end decodes
    usage: collections.Counter  # unsupported op -> # code objects using it
    sole: collections.Counter   # unsupported op -> # code objects blocked ONLY by it
    reasons: collections.Counter  # decode failure reason -> count


def census(pyfiles: list[str]) -> Census:
    total = compilable = 0
    usage: collections.Counter = collections.Counter()    # unsupported op -> # code objects using it
    sole: collections.Counter = collections.Counter()     # unsupported op -> # code objects blocked ONLY by it
    reasons: collections.Counter = collections.Counter()  # decode failure reason -> count
    for path in pyfiles:
        try:
            with open(path) as f:
                top = compile(f.read(), path, 'exec')
        except (SyntaxError, ValueError, UnicodeDecodeError):
            continue
        for code in _walk(top):
            if code.co_name == '<module>':
                continue
            total += 1
            unsup = {i.opname for i in dis.get_instructions(code)} - _SUPPORTED
            try:
                decode(code, refuse_instrumented=False)
                compilable += 1
                continue
            except UnsupportedError as e:
                reasons[e.reason] += 1
            for op in unsup:
                usage[op] += 1
            if len(unsup) == 1:
                sole[next(iter(unsup))] += 1
    return Census(total, compilable, usage, sole, reasons)


def _expand(roots: list[str]) -> list[str]:
    files: list[str] = []
    for root in roots:
        if os.path.isfile(root):
            files.append(root)
        else:
            files += glob.glob(os.path.join(root, '**', '*.py'), recursive=True)
    return [p for p in files if 'test' not in os.path.basename(p) and '/tests/' not in p]


def main(roots: list[str]) -> None:
    pyfiles = _expand(roots)
    c = census(pyfiles)
    total, ok, usage, sole, reasons = c.total, c.compilable, c.usage, c.sole, c.reasons
    pct = (100 * ok / total) if total else 0.0
    print(f'corpus: {len(pyfiles)} files, {total} code objects')
    print(f'compilable by the baseline: {ok}/{total} = {pct:.1f}%')
    print(f'\nfailure reasons: {dict(reasons.most_common())}')
    print('\ntop blocking opcodes (usage = # code objs using it; sole = # blocked only by it):')
    print(f'  {"opcode":<28} {"usage":>6} {"sole":>6}')
    for op, n in usage.most_common(30):
        print(f'  {op:<28} {n:>6} {sole.get(op, 0):>6}')


if __name__ == '__main__':
    main(sys.argv[1:] or ['paal'])
