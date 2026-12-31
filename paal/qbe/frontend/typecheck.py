"""
IR type checking and temporary-class inference for freshly built QBE functions.

Extracted from `frontend/build.py` (qbe's `parse.c` `typecheck`/`usecheck`) so validation of a finished `Fn`
stands independently from record-stream construction.
"""
import typing as ta

from ..analysis import cfg
from ..ir.ops import J
from ..ir.ops import O
from ..ir.ops import is_ret
from ..ir.ops import optab
from ..ir.types import KL
from ..ir.types import KW
from ..ir.types import KX
from ..ir.types import RCON
from ..ir.types import RINT
from ..ir.types import RTMP
from ..ir.types import RTYPE
from ..ir.types import BSet
from ..ir.types import Fn
from ..ir.types import Ref
from ..ir.types import ref_type
from ..ir.types import ref_val
from ..ir.types import rsval
from ..ir.types import rtype


##


def fill_tmp_cls(fn: Fn) -> None:
    """Fast temporary-class assignment used when `CompileOptions.trusted_ir` skips full typechecking."""

    tmp = fn.tmp
    b = fn.start
    while b is not None:
        p = b.phi
        while p is not None:
            tmp[ref_val(p.to)].cls = p.cls
            p = p.link

        for i in b.ins:
            to = i.to
            if ref_type(to) == RTMP and ref_val(to) != 0:
                t = tmp[ref_val(to)]
                k1 = t.cls
                k = i.cls
                if k1 == KX:
                    t.cls = k

                elif k1 != k and ((k1 == KW and k == KL) or (k1 == KL and k == KW)):
                    t.cls = KW

        b = b.link


def usecheck(r: Ref, k: int, fn: Fn) -> bool:
    return rtype(r) != RTMP or fn.tmp[ref_val(r)].cls == k or (fn.tmp[ref_val(r)].cls == KL and k == KW)


def typecheck(fn: Fn, err_fn: ta.Callable[[str], ta.NoReturn]) -> None:
    """Validate temporary classes, phi predecessor matching, operand typing, and jump targets for `fn`."""

    cfg.fill_preds(fn)
    tmp = fn.tmp
    pb = BSet(fn.nblk)
    ppb = BSet(fn.nblk)
    for b in cfg.iter_blks(fn):
        p = b.phi
        while p is not None:
            tmp[ref_val(p.to)].cls = p.cls
            p = p.link

        for i in b.ins:
            to = i.to
            if ref_type(to) == RTMP and ref_val(to) != 0:
                # (util.clsmerge of the temporary's class and the instruction's)
                t = tmp[ref_val(to)]
                k1 = t.cls
                k = i.cls
                if k1 == KX:
                    t.cls = k

                elif k1 != k:
                    if (k1 == KW and k == KL) or (k1 == KL and k == KW):
                        t.cls = KW
                    else:
                        err_fn(f'temporary %{t.name} is assigned with multiple types')

    for b in cfg.iter_blks(fn):
        pb.zero()
        for bp in b.pred:
            pb.set(bp.id)
        p = b.phi
        while p is not None:
            ppb.zero()
            t = fn.tmp[ref_val(p.to)]
            for n in range(p.narg):
                k = t.cls
                if ppb.has(p.blk[n].id):
                    err_fn(f'multiple entries for @{p.blk[n].name} in phi %{t.name}')
                if not usecheck(p.arg[n], k, fn):
                    err_fn(f'invalid type for operand %{fn.tmp[ref_val(p.arg[n])].name} in phi %{t.name}')
                ppb.set(p.blk[n].id)

            if not pb.equal(ppb):
                err_fn(f'predecessors not matched in phi %{t.name}')
            p = p.link

        for i in b.ins:
            if i.op == O.coldmap:
                for vr in fn.cold_sites[rsval(i.arg0)].vals:
                    if ref_type(vr) == RTMP and ref_val(vr) != 0 and tmp[ref_val(vr)].cls == KX:
                        err_fn(f'temporary %{tmp[ref_val(vr)].name} has no type')
                continue
            acls = optab[i.op].argcls
            cls = i.cls
            for n in range(2):
                k = acls[n][cls]
                rr = i.arg0 if n == 0 else i.arg1

                # (the usual operands pass every check below: a temporary of the class wanted, a constant, none
                # where none is wanted)
                if ref_type(rr) == RTMP:
                    if ref_val(rr) == 0:
                        if k == KX:
                            continue

                    elif k >= 0 and ((tk := tmp[ref_val(rr)].cls) == k or (tk == KL and k == KW)):
                        continue

                elif ref_type(rr) == RCON and k >= 0:
                    continue

                if k == -2:  # Ke
                    err_fn(f'invalid instruction type in {optab[i.op].name}')
                if rtype(rr) == RTYPE or (i.op == O.call and n == 1 and rtype(rr) == RINT):
                    continue
                if rtype(rr) != -1 and k == KX:
                    err_fn(f'no {"second" if n == 1 else "first"} operand expected in {optab[i.op].name}')
                if rtype(rr) == -1 and k != KX:
                    err_fn(f'missing {"second" if n == 1 else "first"} operand in {optab[i.op].name}')

                if not usecheck(rr, k, fn):
                    name = fn.tmp[ref_val(rr)].name
                    err_fn(
                        f'invalid type for {"second" if n == 1 else "first"} operand %{name} in {optab[i.op].name}',
                    )

        rr = b.jmp.arg
        bad = False
        if is_ret(b.jmp.type):
            if b.jmp.type == J.retc:
                k = KL

            elif b.jmp.type >= J.retsb:
                k = KW

            else:
                k = b.jmp.type - J.retw

            if not usecheck(rr, k, fn):
                bad = True

        if b.jmp.type in (J.jnz, J.jmptab) and not usecheck(rr, KW, fn):
            bad = True
        if bad:
            err_fn(f'invalid type for jump argument %{fn.tmp[ref_val(rr)].name} in block @{b.name}')
        if b.s1 is not None and b.s1.jmp.type == J.xxx:
            err_fn(f'block @{b.s1.name} is used undefined')
        if b.s2 is not None and b.s2.jmp.type == J.xxx:
            err_fn(f'block @{b.s2.name} is used undefined')
        if b.targets is not None:
            for tb in b.targets:
                if tb.jmp.type == J.xxx:
                    err_fn(f'block @{tb.name} is used undefined')
