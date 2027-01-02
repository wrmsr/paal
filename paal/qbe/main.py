"""
The CLI - the translation of qbe's ``main.c`` entry point.

Each invocation makes its own ``Driver``. The per-function pass pipeline and owned-IR cleanup live in ``driver.py``;
library callers use that ``Driver`` directly for text or IL records.
"""
import argparse
import platform
import sys
import typing as ta

from .arch.amd64 import targ as amd64_targ
from .arch.arm64 import targ as arm64_targ
from .arch.rv64 import targ as rv64_targ
from .driver import Driver
from .ir.check import nn
from .ir.options import CompileOptions
from .ir.options import DebugFlags
from .ir.types import Target
from .lite.check import QbeParseError


##


def _targets(*, avx2: bool = False) -> list[Target]:
    return [
        amd64_targ.t_amd64_sysv(avx2=avx2),
        amd64_targ.t_amd64_apple(avx2=avx2),
        amd64_targ.t_amd64_win(avx2=avx2),
        arm64_targ.t_arm64(),
        arm64_targ.t_arm64_apple(),
        rv64_targ.t_rv64(),
    ]


def default_target(*, avx2: bool = False) -> Target:
    m = platform.machine()
    s = platform.system()
    if s == 'Darwin':
        if m == 'arm64':
            return arm64_targ.t_arm64_apple()
        return amd64_targ.t_amd64_apple(avx2=avx2)

    if m in ('aarch64', 'arm64'):
        return arm64_targ.t_arm64()
    if m == 'riscv64':
        return rv64_targ.t_rv64()
    return amd64_targ.t_amd64_sysv(avx2=avx2)


_deftgt = default_target


def main(argv: ta.Sequence[str] | None = None) -> int:
    sys.setrecursionlimit(100000)

    ap = argparse.ArgumentParser(prog='qbe', add_help=True)
    ap.add_argument('-d', metavar='<flags>', default='', help='dump debug information')
    ap.add_argument('-o', metavar='file', default='-', help='output to file')
    ap.add_argument('-t', metavar='<target>', default=None, help='generate for a target')
    ap.add_argument('--vectorize', action='store_true', help='auto-vectorize counted loops')
    ap.add_argument(
        '--vectorize-fast-math',
        action='store_true',
        help='allow reassociating floating-point reductions during auto-vectorization',
    )
    ap.add_argument('--avx2', action='store_true', help='enable 256-bit AVX2 vector codegen on amd64 targets')
    ap.add_argument('files', nargs='*', default=['-'])
    ns = ap.parse_args(argv)

    #

    debug = DebugFlags.from_str(ns.d)
    dbg = debug.any

    if ns.t is not None:
        if ns.t == '?':
            print(_deftgt().name)
            return 0

        for t in _targets(avx2=ns.avx2):
            if t.name == ns.t:
                target = t
                break
        else:
            sys.stderr.write(f"unknown target '{ns.t}'\n")
            return 1
    else:
        target = _deftgt(avx2=ns.avx2)

    outf: ta.TextIO = sys.stdout
    if ns.o != '-':
        outf = open(ns.o, 'w')  # noqa

    try:
        options = CompileOptions(
            vectorize=ns.vectorize,
            vectorize_fast_math=ns.vectorize_fast_math,
        )
        drv = Driver(
            target,
            outf,
            dbg,
            options=options,
            debug=debug,
        )

        files = ns.files or ['-']
        try:
            for f in files:
                if f == '-':
                    drv.parse(
                        sys.stdin,
                        '-',
                    )
                else:
                    with open(f) as inf:
                        drv.parse(
                            inf,
                            f,
                        )
        except QbeParseError as e:
            sys.stderr.write(f'{e}\n')
            return 1

        if not dbg:
            nn(target.emitfin)(target, drv.emit_state, outf)

    finally:
        if outf is not sys.stdout:
            outf.close()

    return 0


def _main() -> None:
    sys.exit(main())


if __name__ == '__main__':
    _main()
