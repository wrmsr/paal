"""
Three-address additions as `lea` - not in C qbe (docs/69).

After register allocation an integer `add` whose result is in neither operand's register is emitted as a `mov` and
an `add`: x86's add is two-address. `lea` is the three-address form the machine does have, and the JIT's code is
full of the case: an address in the frame - `frame + 0x68` for the stack pointer's store, a slot's address for a
call - computed into a scratch register from a base that stays live.

`lea` leaves the flags alone, and `add` sets them - which the selector uses: a `jnz` on the sum, or a conditional
move, straight after the addition tests the flags the addition left (isel's _seljmp / _selsel), with no compare
emitted. So an addition is rewritten only where the next thing that looks at the flags is not looking at its own:
some instruction that sets them comes first, or the block ends in a jump that does not read them.
"""
from ...utils.arena import Arena
from ..ops import JJF
from ..ops import JJF1
from ..ops import OFLAG
from ..ops import OFLAG1
from ..ops import O
from ..ops import is_xsel
from ..types import CBITS
from ..types import KL
from ..types import KW
from ..types import MEM
from ..types import RCON
from ..types import RTMP
from ..types import Addr
from ..types import Con
from ..types import Fn
from ..types import R
from ..types import Ref
from ..types import is_reg
from ..types import kbase
from .types import RSP


##


_LFLAG: tuple[bool, ...] = ()


def ensure_lflag() -> tuple[bool, ...]:
    global _LFLAG  # noqa: PLW0603
    if not _LFLAG:
        from .targ import amd64_op  # noqa: PLC0415  (deferred: targ imports the emitters, which import this)

        _LFLAG = tuple(bool(o.lflag) for o in amd64_op())
    return _LFLAG


def lea_adds(fn: Fn) -> int:
    """
    Post-RA flag-aware amd64 peepholes run before emission (both text and asm):
    - 3-address integer `add` and `sub reg, imm32` -> `lea` when flags are dead
    - `mov $0, %reg` -> `xorl %eXX, %eXX` when flags are dead
    - `cmp $0, %reg` -> `test %reg, %reg` (flag-identical for all integer conditions)
    """

    lflag = _LFLAG or ensure_lflag()
    add = O.add
    sub = O.sub
    shl = O.shl
    mul = O.mul
    and_ = O.and_
    copy = O.copy
    xcmp = O.xcmp
    con = fn.con
    mem = fn.mem
    arena = fn.arena
    n = 0
    b = fn.start
    while b is not None:
        ins = b.ins
        read = JJF <= b.jmp.type <= JJF1  # are the flags, as left here, read further on?
        for k in range(len(ins) - 1, -1, -1):
            i = ins[k]
            op = i.op
            if OFLAG <= op <= OFLAG1 or is_xsel(op):
                read = True

            elif op == xcmp:
                if kbase(i.cls) == 0 and is_reg(i.arg[1]) and i.arg[0].type == RCON:
                    c = con[i.arg[0].val]
                    if c.type == CBITS and c.bits == 0:
                        i.op = O.xtest
                        i.arg = [i.arg[1], i.arg[1]]
                        n += 1

                read = False

            elif op == and_:
                # `andq $imm, %reg` with 0 <= imm <= 0x7fffffff is bit- and flag-identical to `andl $imm, %reg32`
                # (zero-extends upper 32 bits, drops REX.W on both `mov` and `and`).
                if i.cls == KL and is_reg(i.to):
                    a0, a1 = i.arg
                    rc = a1 if a1.type == RCON else (a0 if a0.type == RCON else R)
                    if rc.type == RCON:
                        c = con[rc.val]
                        if c.type == CBITS and 0 <= c.bits <= 0x7FFFFFFF:
                            i.cls = KW
                            n += 1

                read = False

            elif op == mul:
                if not read and kbase(i.cls) == 0 and is_reg(i.to):
                    a0, a1 = i.arg
                    if a0.type == RCON:
                        a0, a1 = a1, a0
                    if a0.type == RTMP and is_reg(a0) and a0.val != RSP and a1.type == RCON:
                        c = con[a1.val]
                        if c.type == CBITS and c.bits in (3, 5, 9):
                            mem.append(arena.alloc(Addr, arena.alloc(Con), a0, a0, c.bits - 1))
                            i.op = O.addr
                            i.arg = [MEM(len(mem) - 1), R]
                            n += 1

                read = False

            elif op == shl:
                if not read and kbase(i.cls) == 0 and is_reg(i.to):
                    a0, a1 = i.arg
                    if a0.type == RTMP and is_reg(a0) and a0.val != i.to.val and a0.val != RSP and a1.type == RCON:
                        c = con[a1.val]
                        if c.type == CBITS and c.bits in (1, 2, 3):
                            shl_addr = (
                                arena.alloc(Addr, arena.alloc(Con), a0, a0, 1)
                                if c.bits == 1
                                else arena.alloc(Addr, arena.alloc(Con), R, a0, 1 << c.bits)
                            )
                            mem.append(shl_addr)
                            i.op = O.addr
                            i.arg = [MEM(len(mem) - 1), R]
                            n += 1

                read = False

            elif op == add:
                if not read and kbase(i.cls) == 0 and is_reg(i.to):
                    a0, a1 = i.arg
                    to = i.to.val
                    addr = _sum(a0, a1, to, con, arena)
                    if addr is not None:
                        mem.append(addr)
                        i.op = O.addr
                        i.arg = [MEM(len(mem) - 1), R]
                        n += 1

                read = False

            elif op == sub:
                if not read and kbase(i.cls) == 0 and is_reg(i.to):
                    a0, a1 = i.arg
                    if a0.type == RTMP and is_reg(a0) and a0.val != i.to.val and a1.type == RCON:
                        c = con[a1.val]
                        if c.type == CBITS and -(1 << 31) < c.bits <= (1 << 31) - 1:
                            mem.append(arena.alloc(Addr, arena.alloc(Con, type=CBITS, bits=-c.bits), a0, R, 1))
                            i.op = O.addr
                            i.arg = [MEM(len(mem) - 1), R]
                            n += 1

                read = False

            elif op == copy:
                if not read and kbase(i.cls) == 0 and is_reg(i.to) and i.arg[0].type == RCON:
                    c = con[i.arg[0].val]
                    if c.type == CBITS and c.bits == 0:
                        i.op = O.xor
                        i.cls = KW
                        i.arg = [i.to, i.to]
                        n += 1
                        read = False

            elif not lflag[op]:
                read = False

        b = b.link

    return n


def _sum(a0: Ref, a1: Ref, to: int, con: list[Con], arena: Arena) -> Addr | None:
    # base + displacement, or base + index: both operands' registers other than the result's
    if a0.type == RCON:
        a0, a1 = a1, a0
    if not (a0.type == RTMP and is_reg(a0)) or a0.val == to:
        return None

    if a1.type == RCON:
        c = con[a1.val]
        if c.type != CBITS or not -(1 << 31) <= c.bits < (1 << 31):
            return None
        return arena.alloc(Addr, arena.alloc(Con, type=CBITS, bits=c.bits), a0, R, 1)

    if a1.type == RTMP and is_reg(a1) and a1.val != to:
        return arena.alloc(Addr, arena.alloc(Con), a0, a1, 1)
    return None
