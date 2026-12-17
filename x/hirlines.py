"""hirlines.py PROGRAM [top] : what the generated code a request executes FROM is made of, by instruction of the graph.

docs/81: on the real programs hir runs at about one instruction a cycle, and what it pays for is the code a request
passes through - some fifty cycles a 64-byte line of generated code - more than the instructions it executes. This
says which instructions of hir's graph that code is: one request is single-stepped (paal.tools.footprint), every
function compiled with its comments on (each instruction of the graph is a heading in the asm, `hir GuardType #12`,
said again at the top of every block that instruction opens), and each machine instruction executed is put down to
the heading it stands under.

    ./python x/hirlines.py http_ping

    kind                      the instruction of the graph (a `Generic` by its bytecode; `(entry)` is a function's
                              prologue and the checks it is entered through; `(block)` a block's phis; `(leave)`,
                              `(way out)`, `(handler)`, `(error exit)` the cold ends)
    executed                  machine instructions executed, one request
    bytes                     distinct bytes of machine code those were
    lines                     64-byte lines they lie on (a line shared between kinds is shared out by its bytes)
    sites                     how many instructions of the graph (places in the code) those bytes came from
    bytes a site              bytes executed at one such place, on average

Read `lines` first.

Right to the block, not to the instruction: the backend keeps a block's comments at its label, so a block of
machine code is put down to the last instruction of the graph that starts in it. One with no branch of its own (a
local read, a constant, a copy) is counted with what follows it; and the few bytes a block the backend made
itself (the moves on an edge) are counted with the block laid out before it.

It needs comments, so every compile goes through the asm text and takes longer; the code is the same
(paal/tests/test_comments.py, under either engine).
Written and used on amd64 Linux; on arm64 it has not been tried (the padding it skips is amd64's).
"""
import collections
import json
import os
import re
import subprocess
import sys
import tempfile
import typing as ta


LINE = 64


def one(name: str) -> None:
    from paal.tools import footprint

    def prepare():
        import gc

        import paal
        from paal.runtime import shutdown_runtime
        from paal.testing import wait_jit_idle
        from paal.tools.bench import bench

        src, arg = bench.SUITES['real'][name]
        fn, a = bench._make(src, arg)
        paal.install(threshold=20, compile_workers=0, engine='hir')
        for _ in range(30):
            for _ in range(5):
                fn(a)
            wait_jit_idle(timeout=600.0)
        for _ in range(20):
            fn(1)
        wait_jit_idle(timeout=600.0)
        shutdown_runtime()
        gc.collect()
        for _ in range(3):
            fn(1)
        # (each compiled function's symbol in the dump, by where its code is)
        import types

        from paal.bytecode.naming import sym_name

        symbols = {}
        for o in gc.get_objects():
            if isinstance(o, types.FunctionType):
                md = paal.get_compiled_metadata(o)
                state = paal.get_code_state(o.__code__) or {}
                if md and state.get('entry'):
                    symbols[state['entry']] = sym_name(o.__code__, str(md.get('kind')))
        with open(symbols_path, 'w') as f:
            json.dump(symbols, f)
        return lambda: fn(1)

    with tempfile.NamedTemporaryFile(prefix='paal-hirlines-', suffix='.json', delete=False) as tmp:
        symbols_path = tmp.name
    fp = footprint.measure(prepare, detail=True)
    with open(symbols_path) as f:
        symbols = {int(entry): symbol for entry, symbol in json.load(f).items()}
    os.unlink(symbols_path)
    gen = fp.region('generated code')
    print('JSON ' + json.dumps({
        'instructions': fp.instructions,
        'generated': [gen.instructions, gen.lines],
        'functions': [
            [symbols.get(f.entry, ''), f.kind, f.entry, f.code.hex(), sorted(f.counts.items())] for f in fp.executed
        ],
    }), flush=True)


# what an alignment directive is assembled to
_PADDING = frozenset({'nop', 'nopw', 'nopl', 'xchgw', 'data16'})


def _kind(mnemonic: str) -> str:
    return 'call' if mnemonic.startswith('call') else 'ret' if mnemonic.startswith('ret') else \
        'j' if mnemonic.startswith('j') or mnemonic in ('b', 'bl', 'blr', 'br', 'cbz', 'cbnz', 'tbz', 'tbnz') or \
        mnemonic.startswith('b.') else '.'


_FUNCTION = re.compile(r'^(paal_\w+):$')
_HEADING = re.compile(r'^hir (.+) #(\d+)$')


class Under(ta.NamedTuple):
    """An instruction of the dumped text: the comment it stands under, which such comment of its function, itself."""

    tag: str
    place: int
    mnemonic: str


def parse_dump(path: str) -> dict[str, list[list[Under]]]:
    """Symbol -> each compile of it dumped: its instructions in order, each with the comment it stands under."""

    out: dict[str, list[list[Under]]] = collections.defaultdict(list)
    symbol = None
    tags: list[Under] = []
    cur = '(entry)'
    place = 0
    with open(path, errors='replace') as f:
        for raw in f:
            line = raw.strip()
            if symbol is None:
                m = _FUNCTION.match(line)
                if m:
                    symbol, tags, cur, place = m.group(1), [], '(entry)', 0
                continue
            if line.startswith('/* end function'):
                out[symbol].append(tags)
                symbol = None
                continue
            if not line or line.startswith('.') or line.endswith(':'):
                continue
            if line.startswith('#'):
                text = line[1:].strip()
                if (m := _HEADING.match(text)) is not None:
                    cur, place = m.group(1), int(m.group(2))
                continue
            tags.append(Under(cur, place, line.split(None, 1)[0]))
    return out


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == '--one':
        one(sys.argv[2])
        return
    name = sys.argv[1]
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 30

    from paal.asm.arches import Arch
    from paal.asm.disasm.sweeps import disassemble
    from paal.targets import get_native_target

    arch = Arch(get_native_target().arch)
    with tempfile.NamedTemporaryFile(prefix='paal-hirlines-', suffix='.asm', delete=False) as dump:
        pass
    try:
        proc = subprocess.run(
            [sys.executable, __file__, '--one', name],
            stdout=subprocess.PIPE, stderr=open(dump.name, 'w'), check=True, text=True,  # noqa: SIM115
            env={**os.environ, 'PAAL_DIAG': 'comments,dump=asm'})
        data = json.loads([line for line in proc.stdout.splitlines() if line.startswith('JSON ')][-1][5:])
        dumped = parse_dump(dump.name)
    finally:
        os.unlink(dump.name)

    executed: collections.Counter[str] = collections.Counter()
    nbytes: collections.Counter[str] = collections.Counter()
    lines: collections.Counter[str] = collections.Counter()
    sites: dict[str, set] = collections.defaultdict(set)
    unmatched = matched = 0
    for symbol, kind, entry, code_hex, counts in data['functions']:
        if kind != 'hir':
            continue
        decoded = disassemble(arch, bytes.fromhex(code_hex), forensic=True)
        starts = [d.address for d in decoded]
        # The compile whose code this is: the last one dumped under the symbol that the code decodes to. The
        # assembler encodes the text one instruction for one; what the code has besides is padding - the nops an
        # alignment directive makes, and whatever follows the last instruction. Held by where the calls, the jumps
        # and the returns are.
        real = [k for k, d in enumerate(decoded) if (d.mnemonic or '?') not in _PADDING]
        shape = [_kind(decoded[k].mnemonic or '?') for k in real]
        found = [
            tags for tags in dumped.get(symbol, ())
            if 0 <= len(real) - len(tags) <= 8 and [_kind(u.mnemonic) for u in tags] == shape[:len(tags)]
        ]
        if not found:
            unmatched += 1
            if os.environ.get('HIRLINES_DEBUG'):
                print(f'  ?? {symbol}: {len(decoded)} decoded; dumped {[len(t) for t in dumped.get(symbol, ())]}',
                      file=sys.stderr)
                for t in dumped.get(symbol, ())[-1:]:
                    for k, (at, u) in enumerate(zip(real, t)):
                        if _kind(decoded[at].mnemonic or '?') != _kind(u.mnemonic):
                            print(f'     at {k}: decoded {[decoded[x].mnemonic for x in real[max(0, k - 3):k + 3]]} '
                                  f'dumped {[x.mnemonic for x in t[max(0, k - 3):k + 3]]}', file=sys.stderr)
                            break
            continue
        matched += 1
        # (each decoded instruction's line of the text; padding is its own kind)
        text = iter(found[-1])
        padding = set(range(len(decoded))) - set(real[:len(found[-1])])
        under = [Under('(padding)', -1, '') if k in padding else next(text) for k in range(len(decoded))]
        index = {at: k for k, at in enumerate(starts)}
        in_line: dict[int, collections.Counter[str]] = collections.defaultdict(collections.Counter)
        for offset, count in counts:
            k = index.get(offset)
            if k is None:
                continue
            tag = under[k].tag
            size = (starts[k + 1] if k + 1 < len(starts) else len(code_hex) // 2) - offset
            executed[tag] += count
            nbytes[tag] += size
            in_line[(entry + offset) // LINE][tag] += size
            sites[tag].add((entry, under[k].place))
        for shares in in_line.values():
            total = sum(shares.values())
            for tag, size in shares.items():
                lines[tag] += size / total

    total_lines = sum(lines.values())
    print(f'{name}: one request, {data["instructions"]} instructions; generated code {data["generated"][0]} '
          f'instructions from {data["generated"][1]} lines')
    print(f'  {matched} functions of hir\'s put down to their comments ({unmatched} not matched to a dump): '
          f'{sum(executed.values())} instructions, {sum(nbytes.values())} bytes, {total_lines:.0f} lines')
    print(f'  {"kind":34} {"executed":>9} {"bytes":>8} {"lines":>7} {"of all":>7} {"sites":>6} {"bytes a site":>13}')
    def row(name: str, tags: list[str]) -> str:
        share = sum(lines[t] for t in tags)
        places = sum(len(sites[t]) for t in tags)
        size = sum(nbytes[t] for t in tags)
        return (f'  {name:34} {sum(executed[t] for t in tags):9d} {size:8d} {share:7.0f} '
                f'{100 * share / total_lines:6.1f}% {places:6d} {size / max(1, places):13.0f}')

    for tag, _ in sorted(lines.items(), key=lambda kv: -kv[1])[:top]:
        print(row(tag, [tag]))
    print('  together:')
    print(row('every Generic (the embedded lowering)', [t for t in lines if t.startswith('Generic')]))
    print(row('every Guard', [t for t in lines if t.startswith('Guard')]))
    print(row('every call (Call*)', [t for t in lines if t.startswith('Call')]))


if __name__ == '__main__':
    main()
