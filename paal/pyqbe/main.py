"""
The CLI and per-function pass pipeline — the translation of qbe's ``main.c``.

The pass sequence in ``_func`` is the contract the passes rely on (each requires invariants the interleaved
fill_cfg/fill_use/fill_dom/ssacheck calls establish); it must match main.c exactly.
"""
import argparse
import platform
import sys
import typing as ta

from . import alias
from . import cfg
from . import gcm
from . import gvn
from . import ifopt
from . import live
from . import load
from . import mem
from . import parse
from . import rega
from . import simpl
from . import spill
from . import ssa
from . import util
from .amd64 import targ as amd64_targ
from .arm64 import targ as arm64_targ
from .check import QbeParseError
from .check import die
from .check import nn
from .emit import emitdat
from .emit import emitdbgfile
from .rv64 import targ as rv64_targ
from .types import DEND
from .types import Dat
from .types import Fn
from .types import Target


##


_outf: ta.TextIO = sys.stdout
_dbg: bool = False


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


def _data(d: Dat) -> None:
    if _dbg:
        return
    emitdat(d, _outf)
    if d.type == DEND:
        _outf.write('/* end data */\n\n')


def _func(fn: Fn) -> None:
    t_ = util.T
    if _dbg:
        sys.stderr.write(f'**** Function {fn.name} ****')
    if util.debug['P']:
        sys.stderr.write('\n> After parsing:\n')
        parse.print_fn(fn, sys.stderr)
    nn(t_.abi0)(fn)
    cfg.fill_cfg(fn)
    ssa.fill_use(fn)
    mem.promote(fn)
    ssa.fill_use(fn)
    ssa.ssa(fn)
    ssa.fill_use(fn)
    ssa.ssacheck(fn)
    alias.fill_alias(fn)
    load.load_opt(fn)
    ssa.fill_use(fn)
    alias.fill_alias(fn)
    mem.coalesce(fn)
    ssa.fill_use(fn)
    cfg.fill_dom(fn)
    ssa.ssacheck(fn)
    gvn.gvn(fn)
    cfg.fill_cfg(fn)
    cfg.simpl_cfg(fn)
    ssa.fill_use(fn)
    cfg.fill_dom(fn)
    gcm.gcm(fn)
    ssa.fill_use(fn)
    ssa.ssacheck(fn)
    if t_.cansel:
        ifopt.ifconvert(fn)
        cfg.fill_cfg(fn)
        ssa.fill_use(fn)
        cfg.fill_dom(fn)
        ssa.ssacheck(fn)
    nn(t_.abi1)(fn)
    simpl.simpl(fn)
    cfg.fill_cfg(fn)
    ssa.fill_use(fn)
    nn(t_.isel)(fn)
    cfg.fill_cfg(fn)
    live.fill_live(fn)
    cfg.fill_loop(fn)
    spill.fill_cost(fn)
    spill.spill(fn)
    rega.rega(fn)
    cfg.fill_cfg(fn)
    cfg.simpl_jmp(fn)
    cfg.fill_cfg(fn)
    if fn.rpo[0] is not fn.start:
        die('start block must be first in rpo')
    # Block layout: reverse postorder, as qbe lays blocks out - except that a block whose label ends in `.cold` (a
    # layout hint a producer spells into the label: a guard's miss, a fallback, an error pad) goes after every other
    # block of the function, so the hot path is contiguous code. Every block ends in its own terminator (emit adds
    # the jump a non-fall-through successor needs), so the order is layout only. An extension over qbe.
    order = [b for b in fn.rpo[:fn.nblk] if not b.name.endswith('.cold')] + \
        [b for b in fn.rpo[:fn.nblk] if b.name.endswith('.cold')]
    for n in range(fn.nblk):
        if n == fn.nblk - 1:
            order[n].link = None
        else:
            order[n].link = order[n + 1]
    if not _dbg:
        nn(t_.emitfn)(fn, _outf)
        _outf.write(f'/* end function {fn.name} */\n\n')
    else:
        sys.stderr.write('\n')


def _dbgfile(fn: str) -> None:
    emitdbgfile(fn, _outf)


def main(argv: ta.Sequence[str] | None = None) -> int:
    global _outf, _dbg

    sys.setrecursionlimit(100000)

    ap = argparse.ArgumentParser(prog='pyqbe', add_help=True)
    ap.add_argument('-d', metavar='<flags>', default='', help='dump debug information')
    ap.add_argument('-o', metavar='file', default='-', help='output to file')
    ap.add_argument('-t', metavar='<target>', default=None, help='generate for a target')
    ap.add_argument('files', nargs='*', default=['-'])
    ns = ap.parse_args(argv)

    _dbg = False
    for c in ns.d:
        if c.isalpha():
            util.debug[c.upper()] = True
            _dbg = True

    if ns.t is not None:
        if ns.t == '?':
            print(_deftgt().name)
            return 0
        for t in _targets():
            if t.name == ns.t:
                util.set_target(t)
                break
        else:
            sys.stderr.write(f"unknown target '{ns.t}'\n")
            return 1
    else:
        util.set_target(_deftgt())

    _outf = sys.stdout
    if ns.o != '-':
        _outf = open(ns.o, 'w')  # noqa: SIM115

    files = ns.files or ['-']
    try:
        for f in files:
            if f == '-':
                parse.parse(sys.stdin, '-', _dbgfile, _data, _func)
            else:
                with open(f) as inf:
                    parse.parse(inf, f, _dbgfile, _data, _func)
    except QbeParseError as e:
        sys.stderr.write(f'{e}\n')
        return 1

    if not _dbg:
        nn(util.T.emitfin)(_outf)

    if _outf is not sys.stdout:
        _outf.close()
    return 0


def _main() -> None:
    sys.exit(main())


if __name__ == '__main__':
    _main()
