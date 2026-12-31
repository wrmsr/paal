import io

from ..analysis import cfg
from ..analysis import live
from ..analysis import ssa
from ..arch.amd64.targ import t_amd64_sysv
from ..frontend import parse
from ..ir.strings import StringTable
from ..ir.types import TMP0
from ..ir.types import Fn


##


def test_variable_liveness_matches_whole_function():
    # A loop-carried read/modify/write, multiple definitions, an observation, a jump use, and a
    # use that is live on only one of the two incoming phi edges.
    il = """
export function l $f(w %c, l %n) {
@start
    %x =l copy 1
    %y =l copy 2
    jmp @head
@head
    %x =l add %x, 1
    %done =w csgel %x, %n
    jnz %done, @exit, @test
@test
    jnz %c, @left, @right
@left
    %y =l copy %x
    %y =l add %y, 12
    jmp @join
@right
    coldmap 1, 1, 2 (%y)
    jmp @join
@join
    %z =l phi @left %x, @right %n
    %x =l add %z, %y
    jmp @head
@exit
    ret %x
}
"""
    target = t_amd64_sysv()
    fns: list[Fn] = []
    parse.parse(target, StringTable(), [], io.StringIO(il), '-', lambda _: None, lambda _: None, fns.append)
    fn, = fns
    try:
        cfg.fill_cfg(fn)
        ssa.fill_use(fn)
        live.fill_live(fn, target)
        defblks, phi_defids = ssa._defblks(fn)  # noqa: SLF001
        for t in range(TMP0, fn.ntmp):
            defs = defblks.get(t, [])
            if defs:
                live_in, live_out = ssa._single_tmp_live(  # noqa: SLF001
                    fn,
                    t,
                    defs,
                    phi_defids.get(t, frozenset()),
                )
                assert live_in == {b.id for b in fn.rpo if b.in_.has(t)}, fn.tmp[t].name
                assert live_out == {b.id for b in fn.rpo if b.out.has(t)}, fn.tmp[t].name
    finally:
        cfg.free_fn(fn)
