"""
The CLI and per-function pass pipeline — the translation of qbe's ``main.c``.

The pass sequence in ``_func`` is the contract the passes rely on (each requires invariants the interleaved
fill_cfg/fill_use/fill_dom/ssacheck calls establish); it must match main.c exactly.
"""
import argparse
import platform
import sys
import typing as ta

from .amd64 import targ as amd64_targ
from .arm64 import targ as arm64_targ
from .check import QbeParseError
from .check import nn
from .driver import Driver
from .rv64 import targ as rv64_targ
from .types import Target
from .util import Context
from .util import set_target


##


def _targets() -> list[Target]:
    return [
        amd64_targ.t_amd64_sysv(),
        amd64_targ.t_amd64_apple(),
        amd64_targ.t_amd64_win(),
        arm64_targ.t_arm64(),
        arm64_targ.t_arm64_apple(),
        rv64_targ.t_rv64(),
    ]


def _deftgt() -> Target:
    m = platform.machine()
    s = platform.system()
    if s == 'Darwin':
        if m == 'arm64':
            return arm64_targ.t_arm64_apple()
        return amd64_targ.t_amd64_apple()
    if m in ('aarch64', 'arm64'):
        return arm64_targ.t_arm64()
    if m == 'riscv64':
        return rv64_targ.t_rv64()
    return amd64_targ.t_amd64_sysv()


def main(argv: ta.Sequence[str] | None = None) -> int:
    sys.setrecursionlimit(100000)

    ap = argparse.ArgumentParser(prog='pyqbe', add_help=True)
    ap.add_argument('-d', metavar='<flags>', default='', help='dump debug information')
    ap.add_argument('-o', metavar='file', default='-', help='output to file')
    ap.add_argument('-t', metavar='<target>', default=None, help='generate for a target')
    ap.add_argument('files', nargs='*', default=['-'])
    ns = ap.parse_args(argv)

    #

    ctx = Context()

    dbg = False
    for c in ns.d:
        if c.isalpha():
            ctx.debug[c.upper()] = True
            dbg = True

    if ns.t is not None:
        if ns.t == '?':
            print(_deftgt().name)
            return 0
        for t in _targets():
            if t.name == ns.t:
                set_target(ctx, t)
                break
        else:
            sys.stderr.write(f"unknown target '{ns.t}'\n")
            return 1
    else:
        set_target(ctx, _deftgt())

    outf: ta.TextIO = sys.stdout
    if ns.o != '-':
        outf = open(ns.o, 'w')  # noqa

    try:
        drv = Driver(
            ctx,
            outf,
            dbg,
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
            nn(ctx.T.emitfin)(ctx, outf)

    finally:
        if outf is not sys.stdout:
            outf.close()

    return 0


def _main() -> None:
    sys.exit(main())


if __name__ == '__main__':
    _main()
