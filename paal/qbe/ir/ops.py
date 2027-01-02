"""
The operation table - the translation of qbe's ``ops.h`` X-macro file.

``OPS`` transcribes one row per operation, in ops.h order: (name, argcls letters, flag bits, amd64 X(nmem, zflag,
lflag), rv64 V(imm)). From it we build the core ``optab`` (indexed by ``O``); the per-arch columns are consumed by
``amd64.targ``/``rv64.targ``. The ``O``/``J`` IntEnums give every op/jump a debuggable name while remaining plain
ints for the arithmetic and range checks qbe relies on; their member order is verified against ``OPS`` at import.
"""
import enum
import typing as ta

from .check import check
from .types import KD
from .types import KE
from .types import KL
from .types import KM
from .types import KS
from .types import KV
from .types import KW
from .types import KX
from .types import Op


##
# Operations (qbe enum O). 'and'/'or' are python keywords, hence 'and_'/'or_'.


class O(enum.IntEnum):
    xxx = 0

    add = enum.auto()
    sub = enum.auto()
    neg = enum.auto()
    div = enum.auto()
    rem = enum.auto()
    udiv = enum.auto()
    urem = enum.auto()
    mul = enum.auto()
    and_ = enum.auto()
    or_ = enum.auto()
    xor = enum.auto()
    sar = enum.auto()
    shr = enum.auto()
    shl = enum.auto()
    ceqw = enum.auto()
    cnew = enum.auto()
    csgew = enum.auto()
    csgtw = enum.auto()
    cslew = enum.auto()
    csltw = enum.auto()
    cugew = enum.auto()
    cugtw = enum.auto()
    culew = enum.auto()
    cultw = enum.auto()
    ceql = enum.auto()
    cnel = enum.auto()
    csgel = enum.auto()
    csgtl = enum.auto()
    cslel = enum.auto()
    csltl = enum.auto()
    cugel = enum.auto()
    cugtl = enum.auto()
    culel = enum.auto()
    cultl = enum.auto()
    ceqs = enum.auto()
    cges = enum.auto()
    cgts = enum.auto()
    cles = enum.auto()
    clts = enum.auto()
    cnes = enum.auto()
    cos = enum.auto()
    cuos = enum.auto()
    ceqd = enum.auto()
    cged = enum.auto()
    cgtd = enum.auto()
    cled = enum.auto()
    cltd = enum.auto()
    cned = enum.auto()
    cod = enum.auto()
    cuod = enum.auto()
    storeb = enum.auto()
    storeh = enum.auto()
    storew = enum.auto()
    storel = enum.auto()
    stores = enum.auto()
    stored = enum.auto()
    loadsb = enum.auto()
    loadub = enum.auto()
    loadsh = enum.auto()
    loaduh = enum.auto()
    loadsw = enum.auto()
    loaduw = enum.auto()
    load = enum.auto()
    extsb = enum.auto()
    extub = enum.auto()
    extsh = enum.auto()
    extuh = enum.auto()
    extsw = enum.auto()
    extuw = enum.auto()
    exts = enum.auto()
    truncd = enum.auto()
    stosi = enum.auto()
    stoui = enum.auto()
    dtosi = enum.auto()
    dtoui = enum.auto()
    swtof = enum.auto()
    uwtof = enum.auto()
    sltof = enum.auto()
    ultof = enum.auto()
    cast = enum.auto()
    alloc4 = enum.auto()
    alloc8 = enum.auto()
    alloc16 = enum.auto()
    vaarg = enum.auto()
    vastart = enum.auto()
    copy = enum.auto()
    dbgloc = enum.auto()
    nop = enum.auto()
    addr = enum.auto()
    blit0 = enum.auto()
    blit1 = enum.auto()
    sel0 = enum.auto()
    sel1 = enum.auto()
    swap = enum.auto()
    sign = enum.auto()
    salloc = enum.auto()
    xidiv = enum.auto()
    xdiv = enum.auto()
    xcmp = enum.auto()
    xtest = enum.auto()
    acmp = enum.auto()
    acmn = enum.auto()
    afcmp = enum.auto()
    reqz = enum.auto()
    rnez = enum.auto()
    par = enum.auto()
    parsb = enum.auto()
    parub = enum.auto()
    parsh = enum.auto()
    paruh = enum.auto()
    parc = enum.auto()
    pare = enum.auto()
    arg = enum.auto()
    argsb = enum.auto()
    argub = enum.auto()
    argsh = enum.auto()
    arguh = enum.auto()
    argc = enum.auto()
    arge = enum.auto()
    argv = enum.auto()
    call = enum.auto()
    flagieq = enum.auto()
    flagine = enum.auto()
    flagisge = enum.auto()
    flagisgt = enum.auto()
    flagisle = enum.auto()
    flagislt = enum.auto()
    flagiuge = enum.auto()
    flagiugt = enum.auto()
    flagiule = enum.auto()
    flagiult = enum.auto()
    flagfeq = enum.auto()
    flagfge = enum.auto()
    flagfgt = enum.auto()
    flagfle = enum.auto()
    flagflt = enum.auto()
    flagfne = enum.auto()
    flagfo = enum.auto()
    flagfuo = enum.auto()
    xselieq = enum.auto()
    xseline = enum.auto()
    xselisge = enum.auto()
    xselisgt = enum.auto()
    xselisle = enum.auto()
    xselislt = enum.auto()
    xseliuge = enum.auto()
    xseliugt = enum.auto()
    xseliule = enum.auto()
    xseliult = enum.auto()
    xselfeq = enum.auto()
    xselfge = enum.auto()
    xselfgt = enum.auto()
    xselfle = enum.auto()
    xselflt = enum.auto()
    xselfne = enum.auto()
    xselfo = enum.auto()
    xselfuo = enum.auto()

    # Paal extension ops (not in upstream qbe ops.h): acquire/release load/store, memory fence, atomic RMW/CAS,
    # f64 sqrt, caller return address (for TSan __tsan_func_entry).
    ldarl = enum.auto()
    stlrl = enum.auto()
    stlrb = enum.auto()
    casb = enum.auto()
    sqrtd = enum.auto()
    retaddr = enum.auto()
    readtp = enum.auto()
    ctz = enum.auto()
    clz = enum.auto()
    bswap = enum.auto()
    popcnt = enum.auto()
    rotl = enum.auto()
    rotr = enum.auto()
    ldarb = enum.auto()
    ldarh = enum.auto()
    ldarw = enum.auto()
    stlrh = enum.auto()
    stlrw = enum.auto()
    fence = enum.auto()
    xchgb = enum.auto()
    xchgh = enum.auto()
    xchgw = enum.auto()
    xchgl = enum.auto()
    xaddb = enum.auto()
    xaddh = enum.auto()
    xaddw = enum.auto()
    xaddl = enum.auto()
    cmpxchgb = enum.auto()
    cmpxchgh = enum.auto()
    cmpxchgw = enum.auto()
    cmpxchgl = enum.auto()
    xcasb = enum.auto()  # post-isel lowered form (amd64 lock cmpxchgb / arm64 nonzero-desired LL/SC)
    xxchgb = enum.auto()
    xxchgh = enum.auto()
    xxchgw = enum.auto()
    xxchgl = enum.auto()
    xxaddb = enum.auto()
    xxaddh = enum.auto()
    xxaddw = enum.auto()
    xxaddl = enum.auto()
    xcmpxchgb = enum.auto()
    xcmpxchgh = enum.auto()
    xcmpxchgw = enum.auto()
    xcmpxchgl = enum.auto()
    coldmap = enum.auto()  # generic cold stackmap exit / call (arg0 = INT(cold_site_idx), arg1 = R | RCALL)
    jtaddr = enum.auto()  # PC-relative address of jump table INT(jt_id) (internal, amd64 isel)
    xaddm = enum.auto()  # internal amd64 memory-dest RMW: add{l,q} arg0, [arg1]
    xsubm = enum.auto()  # internal amd64 memory-dest RMW: sub{l,q} arg0, [arg1]
    xandm = enum.auto()  # internal amd64 memory-dest RMW: and{l,q} arg0, [arg1]
    xorm = enum.auto()  # internal amd64 memory-dest RMW: or{l,q} arg0, [arg1]
    xxorm = enum.auto()  # internal amd64 memory-dest RMW: xor{l,q} arg0, [arg1]

    # Internal vector ops (class is KV for vector results; element type is carried by the opcode).
    vload = enum.auto()
    vloadzxbw = enum.auto()
    vloadsxbw = enum.auto()
    vloadzxbd = enum.auto()
    vloadsxbd = enum.auto()
    vloadzxwd = enum.auto()
    vloadsxwd = enum.auto()
    vloadzxbq = enum.auto()
    vloadsxbq = enum.auto()
    vloadzxwq = enum.auto()
    vloadsxwq = enum.auto()
    vloadzxdq = enum.auto()
    vloadsxdq = enum.auto()
    vloadsd = enum.auto()
    vstore = enum.auto()
    vstorehb = enum.auto()
    vstoredb = enum.auto()
    vstoredh = enum.auto()
    vstoreqw = enum.auto()
    vstoreqh = enum.auto()
    vstoreds = enum.auto()
    vsplatl = enum.auto()
    vsplatd = enum.auto()
    vsplatw = enum.auto()
    vsplats = enum.auto()
    vsplath = enum.auto()
    vsplatb = enum.auto()
    vaddl = enum.auto()
    vsubl = enum.auto()
    vand = enum.auto()
    vor = enum.auto()
    vxor = enum.auto()
    vaddd = enum.auto()
    vsubd = enum.auto()
    vmuld = enum.auto()
    vdivd = enum.auto()
    vmind = enum.auto()
    vmaxd = enum.auto()
    vaddw = enum.auto()
    vsubw = enum.auto()
    vmulw = enum.auto()
    vminsw = enum.auto()
    vmaxsw = enum.auto()
    vminuw = enum.auto()
    vmaxuw = enum.auto()
    vadds = enum.auto()
    vsubs = enum.auto()
    vmuls = enum.auto()
    vdivs = enum.auto()
    vmins = enum.auto()
    vmaxs = enum.auto()
    vaddh = enum.auto()
    vsubh = enum.auto()
    vmulh = enum.auto()
    vminsh = enum.auto()
    vmaxsh = enum.auto()
    vminuh = enum.auto()
    vmaxuh = enum.auto()
    vaddb = enum.auto()
    vsubb = enum.auto()
    vminsb = enum.auto()
    vmaxsb = enum.auto()
    vminub = enum.auto()
    vmaxub = enum.auto()
    vnegl = enum.auto()
    vnegw = enum.auto()
    vnegh = enum.auto()
    vnegb = enum.auto()
    vnegd = enum.auto()
    vnegs = enum.auto()
    vabsd = enum.auto()
    vabss = enum.auto()
    vabsl = enum.auto()
    vabsw = enum.auto()
    vabsh = enum.auto()
    vabsb = enum.auto()
    vsqrtd = enum.auto()
    vswtofs = enum.auto()
    vstosiw = enum.auto()
    vswtofd = enum.auto()
    vdtosiw = enum.auto()
    vshll = enum.auto()
    vshrl = enum.auto()
    vshlw = enum.auto()
    vshrw = enum.auto()
    vsarw = enum.auto()
    vshlh = enum.auto()
    vshrh = enum.auto()
    vsarh = enum.auto()
    vredaddl = enum.auto()
    vredandl = enum.auto()
    vredorl = enum.auto()
    vredxorl = enum.auto()
    vredaddd = enum.auto()
    vredaddw = enum.auto()
    vredandw = enum.auto()
    vredorw = enum.auto()
    vredxorw = enum.auto()
    vredadds = enum.auto()
    vredaddh = enum.auto()
    vredandh = enum.auto()
    vredorh = enum.auto()
    vredxorh = enum.auto()
    vredaddb = enum.auto()
    vredandb = enum.auto()
    vredorb = enum.auto()
    vredxorb = enum.auto()
    vget0 = enum.auto()


NOP = len(O)  # qbe NOp


##
# Jumps (qbe enum J).


class J(enum.IntEnum):
    xxx = 0

    retw = enum.auto()
    retl = enum.auto()
    rets = enum.auto()
    retd = enum.auto()
    retsb = enum.auto()
    retub = enum.auto()
    retsh = enum.auto()
    retuh = enum.auto()
    retc = enum.auto()
    ret0 = enum.auto()
    jmp = enum.auto()
    jnz = enum.auto()
    jfieq = enum.auto()
    jfine = enum.auto()
    jfisge = enum.auto()
    jfisgt = enum.auto()
    jfisle = enum.auto()
    jfislt = enum.auto()
    jfiuge = enum.auto()
    jfiugt = enum.auto()
    jfiule = enum.auto()
    jfiult = enum.auto()
    jffeq = enum.auto()
    jffge = enum.auto()
    jffgt = enum.auto()
    jffle = enum.auto()
    jfflt = enum.auto()
    jffne = enum.auto()
    jffo = enum.auto()
    jffuo = enum.auto()
    hlt = enum.auto()

    # Not in qbe: jnz's kin, for a target that branches on a register's being zero or not without a compare (arm64's
    # cbz/cbnz; arm64/isel.py). Like jnz - whose test is of a word that is not zero - each takes its argument in a
    # register through spilling and register allocation, and goes to s1 when its test holds.
    jz = enum.auto()  # a word that is zero
    jnzl = enum.auto()  # a long that is not zero
    jzl = enum.auto()  # a long that is zero
    jtbz = enum.auto()  # bit b.jmp.bit of arg is zero (arm64 tbz/tbnz)
    jtbnz = enum.auto()  # bit b.jmp.bit of arg is not zero (arm64 tbz/tbnz)
    jmptab = enum.auto()  # dense jump table indexed by b.jmp.arg into b.targets


NJMP = len(J)  # qbe NJmp


##
# Range markers (qbe's anonymous enum of aliases).

OCMPW = O.ceqw
OCMPW1 = O.cultw
OCMPL = O.ceql
OCMPL1 = O.cultl
OCMPS = O.ceqs
OCMPS1 = O.cuos
OCMPD = O.ceqd
OCMPD1 = O.cuod
OALLOC = O.alloc4
OALLOC1 = O.alloc16
OFLAG = O.flagieq
OFLAG1 = O.flagfuo
OXSEL = O.xselieq
OXSEL1 = O.xselfuo
NPUBOP = O.nop
JJF = J.jfieq
JJF1 = J.jffuo


##
# The raw rows of ops.h: (name, T() argcls letters, F() flags, X(nmem, zflag, lflag), V(imm)).

OpRow: ta.TypeAlias = tuple[str, str, str, tuple[int, int, int], int]

OPS: tuple[OpRow, ...] = (
    ('add', 'wlsdwlsd', '1101100000', (2, 1, 0), 1),
    ('sub', 'wlsdwlsd', '1100000000', (2, 1, 0), 0),
    ('neg', 'wlsdxxxx', '1000000000', (1, 1, 0), 0),
    ('div', 'wlsdwlsd', '1110000000', (0, 0, 0), 0),
    ('rem', 'wleewlee', '1000000000', (0, 0, 0), 0),
    ('udiv', 'wleewlee', '1110000000', (0, 0, 0), 0),
    ('urem', 'wleewlee', '1000000000', (0, 0, 0), 0),
    ('mul', 'wlsdwlsd', '1111000000', (2, 0, 0), 0),
    ('and', 'wleewlee', '1001110000', (2, 1, 0), 1),
    ('or', 'wleewlee', '1101110000', (2, 1, 0), 1),
    ('xor', 'wleewlee', '1101100000', (2, 1, 0), 1),
    ('sar', 'wleewwee', '1100000000', (1, 1, 0), 1),
    ('shr', 'wleewwee', '1100000000', (1, 1, 0), 1),
    ('shl', 'wleewwee', '1100000000', (1, 1, 0), 1),
    ('ceqw', 'wweewwee', '1111001010', (0, 1, 0), 0),
    ('cnew', 'wweewwee', '1101001000', (0, 1, 0), 0),
    ('csgew', 'wweewwee', '1000000110', (0, 1, 0), 0),
    ('csgtw', 'wweewwee', '1000000100', (0, 1, 0), 0),
    ('cslew', 'wweewwee', '1000000110', (0, 1, 0), 0),
    ('csltw', 'wweewwee', '1000000100', (0, 1, 0), 1),
    ('cugew', 'wweewwee', '1000000110', (0, 1, 0), 0),
    ('cugtw', 'wweewwee', '1000000100', (0, 1, 0), 0),
    ('culew', 'wweewwee', '1000000110', (0, 1, 0), 0),
    ('cultw', 'wweewwee', '1000000100', (0, 1, 0), 1),
    ('ceql', 'lleellee', '1001001010', (0, 1, 0), 0),
    ('cnel', 'lleellee', '1001001000', (0, 1, 0), 0),
    ('csgel', 'lleellee', '1000000110', (0, 1, 0), 0),
    ('csgtl', 'lleellee', '1000000100', (0, 1, 0), 0),
    ('cslel', 'lleellee', '1000000110', (0, 1, 0), 0),
    ('csltl', 'lleellee', '1000000100', (0, 1, 0), 1),
    ('cugel', 'lleellee', '1000000110', (0, 1, 0), 0),
    ('cugtl', 'lleellee', '1000000100', (0, 1, 0), 0),
    ('culel', 'lleellee', '1000000110', (0, 1, 0), 0),
    ('cultl', 'lleellee', '1000000100', (0, 1, 0), 1),
    ('ceqs', 'sseessee', '1001000000', (0, 1, 0), 0),
    ('cges', 'sseessee', '1000000000', (0, 1, 0), 0),
    ('cgts', 'sseessee', '1000000000', (0, 1, 0), 0),
    ('cles', 'sseessee', '1000000000', (0, 1, 0), 0),
    ('clts', 'sseessee', '1000000000', (0, 1, 0), 0),
    ('cnes', 'sseessee', '1001000000', (0, 1, 0), 0),
    ('cos', 'sseessee', '1001000000', (0, 1, 0), 0),
    ('cuos', 'sseessee', '1001000000', (0, 1, 0), 0),
    ('ceqd', 'ddeeddee', '1001000000', (0, 1, 0), 0),
    ('cged', 'ddeeddee', '1000000000', (0, 1, 0), 0),
    ('cgtd', 'ddeeddee', '1000000000', (0, 1, 0), 0),
    ('cled', 'ddeeddee', '1000000000', (0, 1, 0), 0),
    ('cltd', 'ddeeddee', '1000000000', (0, 1, 0), 0),
    ('cned', 'ddeeddee', '1001000000', (0, 1, 0), 0),
    ('cod', 'ddeeddee', '1001000000', (0, 1, 0), 0),
    ('cuod', 'ddeeddee', '1001000000', (0, 1, 0), 0),
    ('storeb', 'weeemeee', '0000000001', (0, 0, 1), 0),
    ('storeh', 'weeemeee', '0000000001', (0, 0, 1), 0),
    ('storew', 'weeemeee', '0000000001', (0, 0, 1), 0),
    ('storel', 'leeemeee', '0000000001', (0, 0, 1), 0),
    ('stores', 'seeemeee', '0000000001', (0, 0, 1), 0),
    ('stored', 'deeemeee', '0000000001', (0, 0, 1), 0),
    ('loadsb', 'mmeexxee', '0000000001', (0, 0, 1), 0),
    ('loadub', 'mmeexxee', '0000000001', (0, 0, 1), 0),
    ('loadsh', 'mmeexxee', '0000000001', (0, 0, 1), 0),
    ('loaduh', 'mmeexxee', '0000000001', (0, 0, 1), 0),
    ('loadsw', 'mmeexxee', '0000000001', (0, 0, 1), 0),
    ('loaduw', 'mmeexxee', '0000000001', (0, 0, 1), 0),
    ('load', 'mmmmxxxx', '0000000001', (0, 0, 1), 0),
    ('extsb', 'wweexxee', '1000000000', (0, 0, 1), 0),
    ('extub', 'wweexxee', '1000000000', (0, 0, 1), 0),
    ('extsh', 'wweexxee', '1000000000', (0, 0, 1), 0),
    ('extuh', 'wweexxee', '1000000000', (0, 0, 1), 0),
    ('extsw', 'eweeexee', '1000000000', (0, 0, 1), 0),
    ('extuw', 'eweeexee', '1000000000', (0, 0, 1), 0),
    ('exts', 'eeeseeex', '1000000000', (0, 0, 1), 0),
    ('truncd', 'eedeeexe', '1000000000', (0, 0, 1), 0),
    ('stosi', 'sseexxee', '1000000000', (0, 0, 1), 0),
    ('stoui', 'sseexxee', '1000000000', (0, 0, 1), 0),
    ('dtosi', 'ddeexxee', '1000000000', (0, 0, 1), 0),
    ('dtoui', 'ddeexxee', '1000000000', (0, 0, 1), 0),
    ('swtof', 'eewweexx', '1000000000', (0, 0, 1), 0),
    ('uwtof', 'eewweexx', '1000000000', (0, 0, 1), 0),
    ('sltof', 'eelleexx', '1000000000', (0, 0, 1), 0),
    ('ultof', 'eelleexx', '1000000000', (0, 0, 1), 0),
    ('cast', 'sdwlxxxx', '1000000000', (0, 0, 1), 0),
    ('alloc4', 'eleeexee', '0000000001', (0, 0, 0), 0),
    ('alloc8', 'eleeexee', '0000000001', (0, 0, 0), 0),
    ('alloc16', 'eleeexee', '0000000001', (0, 0, 0), 0),
    ('vaarg', 'mmmmxxxx', '0000000001', (0, 0, 0), 0),
    ('vastart', 'meeexeee', '0000000001', (0, 0, 0), 0),
    ('copy', 'wlsdxxxx', '0000000000', (0, 0, 1), 0),
    ('dbgloc', 'weeeweee', '0000000001', (0, 0, 1), 0),
    ('nop', 'xxxxxxxx', '0000000000', (0, 0, 1), 0),
    ('addr', 'mmeexxee', '0000000000', (0, 0, 1), 0),
    ('blit0', 'meeemeee', '0000000001', (0, 1, 0), 0),
    ('blit1', 'weeexeee', '0000000001', (0, 1, 0), 0),
    ('sel0', 'weeexeee', '0000000001', (0, 0, 0), 0),
    ('sel1', 'wleewlee', '0000000001', (0, 0, 0), 0),
    ('swap', 'wlsdwlsd', '0000000000', (1, 0, 0), 0),
    ('sign', 'wleexxee', '0000000000', (0, 0, 0), 0),
    ('salloc', 'eleeexee', '0000000000', (0, 0, 0), 0),
    ('xidiv', 'wleexxee', '0000000000', (1, 0, 0), 0),
    ('xdiv', 'wleexxee', '0000000000', (1, 0, 0), 0),
    ('xcmp', 'wlsdwlsd', '0000000000', (1, 1, 0), 0),
    ('xtest', 'wleewlee', '0000000000', (1, 1, 0), 0),
    ('acmp', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('acmn', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('afcmp', 'eesdeesd', '0000000000', (0, 0, 0), 0),
    ('reqz', 'wleexxee', '0000000000', (0, 0, 0), 0),
    ('rnez', 'wleexxee', '0000000000', (0, 0, 0), 0),
    ('par', 'xxxxxxxx', '0000000001', (0, 0, 0), 0),
    ('parsb', 'xxxxxxxx', '0000000001', (0, 0, 0), 0),
    ('parub', 'xxxxxxxx', '0000000001', (0, 0, 0), 0),
    ('parsh', 'xxxxxxxx', '0000000001', (0, 0, 0), 0),
    ('paruh', 'xxxxxxxx', '0000000001', (0, 0, 0), 0),
    ('parc', 'exeeexee', '0000000001', (0, 0, 0), 0),
    ('pare', 'exeeexee', '0000000001', (0, 0, 0), 0),
    ('arg', 'wlsdxxxx', '0000000001', (0, 0, 0), 0),
    ('argsb', 'weeexxxx', '0000000001', (0, 0, 0), 0),
    ('argub', 'weeexxxx', '0000000001', (0, 0, 0), 0),
    ('argsh', 'weeexxxx', '0000000001', (0, 0, 0), 0),
    ('arguh', 'weeexxxx', '0000000001', (0, 0, 0), 0),
    ('argc', 'exeeelee', '0000000001', (0, 0, 0), 0),
    ('arge', 'eleeexee', '0000000001', (0, 0, 0), 0),
    ('argv', 'xxxxxxxx', '0000000001', (0, 0, 0), 0),
    ('call', 'mmmmxxxx', '0000000001', (0, 0, 0), 0),
    ('flagieq', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagine', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagisge', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagisgt', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagisle', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagislt', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagiuge', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagiugt', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagiule', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagiult', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagfeq', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagfge', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagfgt', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagfle', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagflt', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagfne', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagfo', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('flagfuo', 'xxeexxee', '0000000000', (0, 0, 1), 0),
    ('xselieq', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('xseline', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('xselisge', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('xselisgt', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('xselisle', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('xselislt', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('xseliuge', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('xseliugt', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('xseliule', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('xseliult', 'wleewlee', '0000000000', (0, 0, 0), 0),
    ('xselfeq', 'eesdeesd', '0000000000', (0, 0, 0), 0),
    ('xselfge', 'eesdeesd', '0000000000', (0, 0, 0), 0),
    ('xselfgt', 'eesdeesd', '0000000000', (0, 0, 0), 0),
    ('xselfle', 'eesdeesd', '0000000000', (0, 0, 0), 0),
    ('xselflt', 'eesdeesd', '0000000000', (0, 0, 0), 0),
    ('xselfne', 'eesdeesd', '0000000000', (0, 0, 0), 0),
    ('xselfo', 'eesdeesd', '0000000000', (0, 0, 0), 0),
    ('xselfuo', 'eesdeesd', '0000000000', (0, 0, 0), 0),
)


def _tv(ks: int | tuple[int, ...], a0: str, a1: str) -> str:
    """Build a 16-char argcls spec for one or more result classes (slots 0..7 for arg0 and arg1)."""

    s0 = ['e'] * 8
    s1 = ['e'] * 8
    for k in ((ks,) if isinstance(ks, int) else ks):
        s0[k] = a0
        s1[k] = a1
    return ''.join(s0) + ''.join(s1)


PAAL_OPS: tuple[OpRow, ...] = (
    ('ldarl', 'emeeexee', '0000000001', (0, 0, 1), 0),
    ('stlrl', 'leeemeee', '0000000001', (0, 0, 1), 0),
    ('stlrb', 'weeemeee', '0000000001', (0, 0, 1), 0),
    ('casb', 'meeeweee', '0000000001', (0, 0, 0), 0),
    ('sqrtd', 'eeedxxxx', '0000000000', (0, 0, 1), 0),
    ('retaddr', 'exeeexee', '0000000001', (0, 0, 1), 0),
    ('readtp', 'exeeexee', '0000000000', (0, 0, 1), 0),
    ('ctz', 'wleexxxx', '1000000000', (0, 0, 0), 0),
    ('clz', 'wleexxxx', '1000000000', (0, 0, 0), 0),
    ('bswap', 'wleexxxx', '1000000000', (0, 0, 1), 0),
    ('popcnt', 'wleexxxx', '1000000000', (0, 0, 0), 0),
    ('rotl', 'wleewwee', '1100000000', (0, 0, 0), 0),
    ('rotr', 'wleewwee', '1100000000', (0, 0, 0), 0),
    ('ldarb', 'meeexeee', '0000000001', (0, 0, 1), 0),
    ('ldarh', 'meeexeee', '0000000001', (0, 0, 1), 0),
    ('ldarw', 'meeexeee', '0000000001', (0, 0, 1), 0),
    ('stlrh', 'weeemeee', '0000000001', (0, 0, 1), 0),
    ('stlrw', 'weeemeee', '0000000001', (0, 0, 1), 0),
    ('fence', 'xeeexeee', '0000000001', (0, 0, 0), 0),
    ('xchgb', 'weeemeee', '0000000001', (0, 0, 0), 0),
    ('xchgh', 'weeemeee', '0000000001', (0, 0, 0), 0),
    ('xchgw', 'weeemeee', '0000000001', (0, 0, 0), 0),
    ('xchgl', 'eleeemee', '0000000001', (0, 0, 0), 0),
    ('xaddb', 'weeemeee', '0000000001', (0, 0, 0), 0),
    ('xaddh', 'weeemeee', '0000000001', (0, 0, 0), 0),
    ('xaddw', 'weeemeee', '0000000001', (0, 0, 0), 0),
    ('xaddl', 'eleeemee', '0000000001', (0, 0, 0), 0),
    ('cmpxchgb', 'meeemeee', '0000000001', (0, 0, 0), 0),
    ('cmpxchgh', 'meeemeee', '0000000001', (0, 0, 0), 0),
    ('cmpxchgw', 'meeemeee', '0000000001', (0, 0, 0), 0),
    ('cmpxchgl', 'emeeemee', '0000000001', (0, 0, 0), 0),
    ('xcasb', 'meeeweee', '0000000001', (0, 1, 0), 0),
    ('xxchgb', 'meeexeee', '0000000001', (0, 0, 0), 0),
    ('xxchgh', 'meeexeee', '0000000001', (0, 0, 0), 0),
    ('xxchgw', 'meeexeee', '0000000001', (0, 0, 0), 0),
    ('xxchgl', 'emeeexee', '0000000001', (0, 0, 0), 0),
    ('xxaddb', 'meeexeee', '0000000001', (0, 1, 0), 0),
    ('xxaddh', 'meeexeee', '0000000001', (0, 1, 0), 0),
    ('xxaddw', 'meeexeee', '0000000001', (0, 1, 0), 0),
    ('xxaddl', 'emeeexee', '0000000001', (0, 1, 0), 0),
    ('xcmpxchgb', 'meeeweee', '0000000001', (0, 1, 0), 0),
    ('xcmpxchgh', 'meeeweee', '0000000001', (0, 1, 0), 0),
    ('xcmpxchgw', 'meeeweee', '0000000001', (0, 1, 0), 0),
    ('xcmpxchgl', 'emeeelee', '0000000001', (0, 1, 0), 0),
    ('coldmap', 'eeeeeeee', '0000000001', (0, 0, 0), 0),
    ('jtaddr', 'exeeexee', '0000000001', (0, 0, 1), 0),
    ('xaddm', 'wleemmee', '0000000001', (0, 1, 0), 0),
    ('xsubm', 'wleemmee', '0000000001', (0, 1, 0), 0),
    ('xandm', 'wleemmee', '0000000001', (0, 1, 0), 0),
    ('xorm', 'wleemmee', '0000000001', (0, 1, 0), 0),
    ('xxorm', 'wleemmee', '0000000001', (0, 1, 0), 0),
    ('vload', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadzxbw', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadsxbw', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadzxbd', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadsxbd', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadzxwd', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadsxwd', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadzxbq', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadsxbq', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadzxwq', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadsxwq', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadzxdq', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadsxdq', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vloadsd', _tv(KV, 'm', 'x'), '0000000001', (0, 0, 1), 0),
    ('vstore', _tv(KW, 'v', 'm'), '0000000001', (0, 0, 1), 0),
    ('vstorehb', _tv(KW, 'v', 'm'), '0000000001', (0, 0, 1), 0),
    ('vstoredb', _tv(KW, 'v', 'm'), '0000000001', (0, 0, 1), 0),
    ('vstoredh', _tv(KW, 'v', 'm'), '0000000001', (0, 0, 1), 0),
    ('vstoreqw', _tv(KW, 'v', 'm'), '0000000001', (0, 0, 1), 0),
    ('vstoreqh', _tv(KW, 'v', 'm'), '0000000001', (0, 0, 1), 0),
    ('vstoreds', _tv(KW, 'v', 'm'), '0000000001', (0, 0, 1), 0),
    ('vsplatl', _tv(KV, 'l', 'x'), '0000000000', (0, 0, 1), 0),
    ('vsplatd', _tv(KV, 'd', 'x'), '0000000000', (0, 0, 1), 0),
    ('vsplatw', _tv(KV, 'w', 'x'), '0000000000', (0, 0, 1), 0),
    ('vsplats', _tv(KV, 's', 'x'), '0000000000', (0, 0, 1), 0),
    ('vsplath', _tv(KV, 'w', 'x'), '0000000000', (0, 0, 1), 0),
    ('vsplatb', _tv(KV, 'w', 'x'), '0000000000', (0, 0, 1), 0),
    ('vaddl', _tv(KV, 'v', 'v'), '0001100000', (0, 0, 1), 0),
    ('vsubl', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vand', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vor', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vxor', _tv(KV, 'v', 'v'), '0001100000', (0, 0, 1), 0),
    ('vaddd', _tv(KV, 'v', 'v'), '0001000000', (0, 0, 1), 0),
    ('vsubd', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vmuld', _tv(KV, 'v', 'v'), '0001000000', (0, 0, 1), 0),
    ('vdivd', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vmind', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vmaxd', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vaddw', _tv(KV, 'v', 'v'), '0001100000', (0, 0, 1), 0),
    ('vsubw', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vmulw', _tv(KV, 'v', 'v'), '0001100000', (0, 0, 1), 0),
    ('vminsw', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vmaxsw', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vminuw', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vmaxuw', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vadds', _tv(KV, 'v', 'v'), '0001000000', (0, 0, 1), 0),
    ('vsubs', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vmuls', _tv(KV, 'v', 'v'), '0001000000', (0, 0, 1), 0),
    ('vdivs', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vmins', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vmaxs', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vaddh', _tv(KV, 'v', 'v'), '0001100000', (0, 0, 1), 0),
    ('vsubh', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vmulh', _tv(KV, 'v', 'v'), '0001100000', (0, 0, 1), 0),
    ('vminsh', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vmaxsh', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vminuh', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vmaxuh', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vaddb', _tv(KV, 'v', 'v'), '0001100000', (0, 0, 1), 0),
    ('vsubb', _tv(KV, 'v', 'v'), '0000000000', (0, 0, 1), 0),
    ('vminsb', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vmaxsb', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vminub', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vmaxub', _tv(KV, 'v', 'v'), '0001110000', (0, 0, 1), 0),
    ('vnegl', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vnegw', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vnegh', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vnegb', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vnegd', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vnegs', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vabsd', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vabss', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vabsl', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vabsw', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vabsh', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vabsb', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vsqrtd', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vswtofs', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vstosiw', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vswtofd', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vdtosiw', _tv(KV, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vshll', _tv(KV, 'v', 'w'), '0000000000', (0, 0, 1), 0),
    ('vshrl', _tv(KV, 'v', 'w'), '0000000000', (0, 0, 1), 0),
    ('vshlw', _tv(KV, 'v', 'w'), '0000000000', (0, 0, 1), 0),
    ('vshrw', _tv(KV, 'v', 'w'), '0000000000', (0, 0, 1), 0),
    ('vsarw', _tv(KV, 'v', 'w'), '0000000000', (0, 0, 1), 0),
    ('vshlh', _tv(KV, 'v', 'w'), '0000000000', (0, 0, 1), 0),
    ('vshrh', _tv(KV, 'v', 'w'), '0000000000', (0, 0, 1), 0),
    ('vsarh', _tv(KV, 'v', 'w'), '0000000000', (0, 0, 1), 0),
    ('vredaddl', _tv((KL, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredandl', _tv((KL, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredorl', _tv((KL, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredxorl', _tv((KL, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredaddd', _tv(KD, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredaddw', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredandw', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredorw', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredxorw', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredadds', _tv(KS, 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredaddh', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredandh', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredorh', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredxorh', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredaddb', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredandb', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredorb', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vredxorb', _tv((KW, KV), 'v', 'x'), '0000000000', (0, 0, 1), 0),
    ('vget0', _tv((KW, KL), 'v', 'x'), '0000000000', (0, 0, 1), 0),
)

ALL_OPS: tuple[OpRow, ...] = OPS + PAAL_OPS


_ARGCLS_LETTERS: ta.Mapping[str, int] = frozendict({
    'w': KW,
    'l': KL,
    's': KS,
    'd': KD,
    'v': KV,
    'x': KX,
    'e': KE,
    'm': KM,
})

_KE4 = (KE, KE, KE, KE)
_KV_ARGCLS: ta.Mapping[str, tuple[int, int]] = frozendict({
    'load': (KM, KX),
    'copy': (KV, KX),
    'swap': (KV, KV),
})


def _build_optab() -> list[Op]:
    # optab[O.xxx] mirrors C's zero-initialized row (argcls all Kw, empty name).
    tab = [
        Op(
            name='',
            argcls=(
                (KW,) * 8,
                (KW,) * 8,
            ),
        ),
    ]

    for i, (name, t, f, _, _) in enumerate(ALL_OPS):
        member = O(i + 1)
        pyname = name + '_' if name in ('and', 'or') else name
        check(member.name == pyname, f'O enum out of sync with OPS at {name!r}')
        a = tuple(_ARGCLS_LETTERS[c] for c in t)
        ac0: tuple[int, ...]
        ac1: tuple[int, ...]
        if len(a) == 8:
            if (kv := _KV_ARGCLS.get(name)) is not None:
                ac0 = (*a[:4], KE, KE, KE, kv[0])
                ac1 = (*a[4:], KE, KE, KE, kv[1])
            else:
                ac0 = a[:4] + _KE4
                ac1 = a[4:] + _KE4
        else:
            check(len(a) == 16, f'invalid argcls spec length {len(a)} for {name!r}')
            ac0 = a[:8]
            ac1 = a[8:]
        fb = tuple(c == '1' for c in f)
        tab.append(Op(
            name=name,
            argcls=(ac0, ac1),
            canfold=fb[0],
            hasid=fb[1],
            idval=int(fb[2]),
            commutes=fb[3],
            assoc=fb[4],
            idemp=fb[5],
            cmpeqwl=fb[6],
            cmplgtewl=fb[7],
            eqval=int(fb[8]),
            pinned=fb[9],
        ))

    return tab


optab: ta.Sequence[Op] = _build_optab()


##
# Range predicates (qbe all.h INRANGE macros).


def is_store(o: int) -> bool:
    return O.storeb <= o <= O.stored


def is_load(o: int) -> bool:
    return O.loadsb <= o <= O.load


def is_vec(o: int) -> bool:
    return O.vload <= o <= O.vget0


def is_vload(o: int) -> bool:
    return O.vload <= o <= O.vloadsd


def is_vstore(o: int) -> bool:
    return O.vstore <= o <= O.vstoreds


def is_vabs(o: int) -> bool:
    return O.vabsd <= o <= O.vabsb


def is_vcvt(o: int) -> bool:
    return O.vswtofs <= o <= O.vdtosiw


def is_vred(o: int) -> bool:
    return O.vredaddl <= o <= O.vredxorb


def is_vshift(o: int) -> bool:
    return O.vshll <= o <= O.vsarh


def is_alloc(o: int) -> bool:
    return O.alloc4 <= o <= O.alloc16


def is_ext(o: int) -> bool:
    return O.extsb <= o <= O.extuw


def is_par(o: int) -> bool:
    return O.par <= o <= O.pare


def is_arg(o: int) -> bool:
    return O.arg <= o <= O.argv


def is_ret(j: int) -> bool:
    return J.retw <= j <= J.ret0


def is_parbh(o: int) -> bool:
    return O.parsb <= o <= O.paruh


def is_argbh(o: int) -> bool:
    return O.argsb <= o <= O.arguh


def is_retbh(j: int) -> bool:
    return J.retsb <= j <= J.retuh


def is_xsel(o: int) -> bool:
    return OXSEL <= o <= OXSEL1


def is_pub_op(o: int) -> bool:
    return (0 < o < NPUBOP) or (O.ldarl <= o <= O.cmpxchgl)


def is_atomic_load(o: int) -> bool:
    return o == O.ldarl or (O.ldarb <= o <= O.ldarw)


def is_atomic_store(o: int) -> bool:
    return o in (O.stlrl, O.stlrb, O.stlrh, O.stlrw)


def is_atomic_rmw(o: int) -> bool:
    return o in (O.casb, O.xcasb) or (O.xchgb <= o <= O.cmpxchgl) or (O.xxchgb <= o <= O.xcmpxchgl)


def is_atomic_op(o: int) -> bool:
    return is_atomic_load(o) or is_atomic_store(o) or o == O.fence or is_atomic_rmw(o)
