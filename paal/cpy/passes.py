"""
Passes over the runtime ops - the start of paal's refcount virtualization: work out, statically, what each stackref's
ownership is, and stop paying at run time for what is already known.

- `tag_states`: for each stackref temp, whether its tag bit is known set (a borrowed / deferred / NULL ref - closing it
  is a no-op), known clear (an owned PyObject* - closing it is a real Py_DECREF), or unknown (loaded from memory, or
  PyStackRef_FromPyObjectNew of an object whose deferred bit is only known at run time).
- `resolve_known_tags`: drop the closes of known-borrowed refs, and dups of them (a borrowed ref dup'd is itself).
  Each dropped close is also one fewer frame-observing op for the next pass.
- `drop_dead_frame_stores`: frame->stackpointer / frame->instr_ptr only matter where something can look at the frame -
  a call (Python code, a GC, a traceback) or a return. Within a block, a store overwritten by a later one with nothing
  observing in between is dead. The eager baseline syncs the stackpointer after every instruction; this leaves only the
  syncs that precede a call or end a block.
- `sink_frame_stores`: the same across blocks, and after the other ops are expanded (docs/69). A store is held back
  until something that can look at the frame is reached, and made there - so a path of guards and inline fast paths,
  each its own block, stores the stackpointer once before its call instead of once at every block's end; a store
  only a cold path needs (a decref's deallocation, a guard's miss) moves onto that path. `expand_frame_stores` then
  makes plain stores of what is left.
"""
import array
import typing as ta

from ..mir.nodes import Add
from ..mir.nodes import Block
from ..mir.nodes import Call
from ..mir.nodes import ColdCall
from ..mir.nodes import ColdExit
from ..mir.nodes import Const
from ..mir.nodes import Copy
from ..mir.nodes import Function
from ..mir.nodes import Inst
from ..mir.nodes import Jmp
from ..mir.nodes import Jnz
from ..mir.nodes import Load
from ..mir.nodes import Macro
from ..mir.nodes import Or
from ..mir.nodes import Phi
from ..mir.nodes import Ret
from ..mir.nodes import Store
from ..mir.nodes import Temp
from ..mir.nodes import Ty
from ..mir.nodes import Value
from ..utils.enum import Enum
from .layout import object_layout
from .ops import SetInstrPtr
from .ops import SetStackTop
from .ops import SrBorrow
from .ops import SrClose
from .ops import SrDup
from .ops import SrSteal
from .ops import SrTryNewCompareStrong
from .ops import SrXClose


##


class Tag(Enum):
    TAGGED = 'tagged'      # low bit known set: closing is a no-op
    UNTAGGED = 'untagged'  # low bit known clear: an owned object pointer
    UNKNOWN = 'unknown'


def definitions(fn: Function) -> dict[Temp, Inst]:
    out: dict[Temp, Inst] = {}
    for blk in fn.blocks:
        for inst in blk.insts:
            d = inst.dst
            if d is not None:
                out[d] = inst
    return out


def tag_states(fn: Function) -> dict[Temp, Tag]:
    """Every temp whose stackref tag bit is statically known. Temps are single-definition (FunctionBuilder.tmp)."""

    defs = definitions(fn)
    memo: dict[Temp, Tag] = {}

    for d in defs:
        if d in memo:
            continue
        chain: list[Temp] = []
        v: Value = d
        while True:
            if isinstance(v, Const):
                t = Tag.TAGGED if v.value & 1 else Tag.UNTAGGED
                break
            if not isinstance(v, Temp) or len(chain) > 64:
                t = Tag.UNKNOWN
                break
            if v in memo:
                t = memo[v]
                break
            chain.append(v)
            inst = defs.get(v)
            if isinstance(inst, SrBorrow):
                t = Tag.TAGGED
                break
            if isinstance(inst, (SrSteal, SrTryNewCompareStrong)):
                t = Tag.UNTAGGED  # the object pointer itself, never tagged (0 on a strong try's miss - never closed)
                break
            if isinstance(inst, SrDup):
                v = inst.args[0]  # PyStackRef_DUP returns the same bits
            elif isinstance(inst, Copy):
                v = inst.src
            elif isinstance(inst, Or) and isinstance(inst.rhs, Const) and inst.rhs.value & 1:
                t = Tag.TAGGED
                break
            else:
                t = Tag.UNKNOWN
                break
        for node in chain:
            memo[node] = t
    return {t: s for t, s in memo.items() if s is not Tag.UNKNOWN}


def resolve_known_tags(fn: Function) -> int:
    """Drop closes of known-borrowed refs; turn dups of them into copies. Returns the number of ops removed."""

    tags = tag_states(fn)

    def tagged(v: Value) -> bool:
        if isinstance(v, Const):
            return bool(v.value & 1)
        return isinstance(v, Temp) and tags.get(v) is Tag.TAGGED

    removed = 0
    arena = fn.arena
    for blk in fn.blocks:
        out: list[Inst] = []
        for inst in blk.insts:
            if isinstance(inst, (SrClose, SrXClose)) and tagged(inst.args[0]):
                removed += 1
                continue
            if isinstance(inst, SrDup) and tagged(inst.args[0]) and inst.dst is not None:
                out.append(arena.alloc(Copy, inst.dst, Ty.L, inst.args[0]))
                removed += 1
                continue
            out.append(inst)
        blk.insts = out
    return removed


def observes_frame(inst: Inst) -> bool:
    if isinstance(inst, (Call, ColdCall)):
        return True
    if isinstance(inst, Macro):
        return inst.observes_frame
    return False


def drop_dead_frame_stores(fn: Function) -> int:
    """Remove stackpointer / instr_ptr stores overwritten later in the block with no observer in between."""

    removed = 0
    for blk in fn.blocks:
        later: set[type] = set()
        kept: list[Inst] = []
        for inst in reversed(blk.insts):
            if isinstance(inst, (SetStackTop, SetInstrPtr)):
                if type(inst) in later:
                    removed += 1
                    continue
                later.add(type(inst))
            elif observes_frame(inst):
                later.clear()
            kept.append(inst)
        kept.reverse()
        blk.insts = kept
    return removed


_FrameField = tuple[type, Value]            # which field of which frame: (SetStackTop | SetInstrPtr, the frame)
_FieldState = tuple[bool, tuple[Value, ...]]  # (held back and still to be stored?, the op's operands)
_FrameState = dict[_FrameField, _FieldState]


def _fs_succs(blk: Block) -> tuple[str, ...]:
    term = blk.term
    if isinstance(term, Jmp):
        return (term.target,)
    if isinstance(term, Jnz):
        t1 = term.if_true
        t2 = term.if_false
        return (t1,) if t1 == t2 else (t1, t2)
    return ()


def _fs_step(
        inst: Inst,
        state: _FrameState,
        out: list[Inst] | None,
        within: dict[Value, Value],
        raw: dict[Temp, _FrameField],
) -> None:
    if isinstance(inst, (SetStackTop, SetInstrPtr)):
        args = inst.args
        key = (type(inst), args[0])
        if state.get(key) != (False, args):
            state[key] = (True, args)
        return  # (never emitted here: made at an observer, or dropped)

    if isinstance(inst, Call):
        if state:
            if out is not None:
                for key, (held, args) in state.items():
                    if held:
                        out.append(key[0](None, args))

            handed0: Value | None = None
            handed_set: set[Value] | None = None
            for a in inst.args:
                fr = within.get(a.val)
                if fr is not None:
                    if handed0 is None or handed0 == fr:
                        handed0 = fr
                    else:
                        if handed_set is None:
                            handed_set = {handed0}
                        handed_set.add(fr)

            fr_fn = within.get(inst.fn)
            if fr_fn is not None:
                if handed0 is None or handed0 == fr_fn:
                    handed0 = fr_fn
                else:
                    if handed_set is None:
                        handed_set = {handed0}
                    handed_set.add(fr_fn)

            if handed0 is None:
                for key, (held, args) in state.items():
                    if held:
                        state[key] = (False, args)

            elif handed_set is None:
                for key in list(state):
                    if key[1] == handed0:
                        del state[key]
                    else:
                        st_v = state[key]
                        if st_v[0]:
                            state[key] = (False, st_v[1])

            else:
                for key in list(state):
                    if key[1] in handed_set:
                        del state[key]
                    else:
                        st_v = state[key]
                        if st_v[0]:
                            state[key] = (False, st_v[1])

    elif isinstance(inst, Store):
        if state and isinstance(inst.addr, Temp) and inst.addr in raw:
            state.pop(raw[inst.addr], None)

    elif isinstance(inst, Load):
        if state and isinstance(inst.addr, Temp):
            key_r = raw.get(inst.addr)
            if key_r is not None:
                st_r = state.get(key_r)
                if st_r is not None and st_r[0]:
                    if out is not None:
                        out.append(key_r[0](None, st_r[1]))
                    state[key_r] = (False, st_r[1])

    elif isinstance(inst, ColdCall) or (isinstance(inst, Macro) and inst.observes_frame):
        # (a runtime op not yet expanded, or a resuming coldmap call: it may do anything a call may)
        if state:
            if out is not None:
                for key, (held, args) in state.items():
                    if held:
                        out.append(key[0](None, args))
            state.clear()

    if out is not None:
        out.append(inst)


def _fs_leave(blk: Block, state: _FrameState, out: list[Inst] | None) -> None:
    term = blk.term
    if term is None or isinstance(term, (Ret, ColdExit)):
        if out is not None and state:
            for key, (held, args) in state.items():
                if held:
                    out.append(key[0](None, args))
        state.clear()


def _fs_meet(states: list[_FrameState]) -> _FrameState:
    first = states[0]
    n = len(states)
    if n == 1:
        return dict(first)
    met: _FrameState = {}
    for key, (held, args) in first.items():
        h = held
        ok = True
        for i in range(1, n):
            o = states[i]
            ov = o.get(key)
            if ov is None or ov[1] != args:
                ok = False
                break
            if ov[0]:
                h = True
        if ok:
            met[key] = (h, args)
    return met


def _sink_single_frame(  # noqa: C901
        fn: Function,
        frame0: Value,
        cands: list[Inst],
        before: int,
        sp_off: int,
        ip_off: int,
) -> int:
    """Fast scalar, integer-indexed path for `sink_frame_stores` when `fn` has a single frame (99.9% of compiles)."""

    raw_sp: set[Temp] = set()
    raw_ip: set[Temp] = set()
    within: set[Value] = {frame0}
    grew = True
    while grew:
        grew = False

        for inst in cands:
            if isinstance(inst, Add):
                dst = inst.dst
                if dst not in within and inst.lhs in within and isinstance(inst.rhs, Const):
                    within.add(dst)
                    if inst.lhs == frame0:
                        rv = inst.rhs.value
                        if rv == sp_off:
                            raw_sp.add(dst)
                        elif rv == ip_off:
                            raw_ip.add(dst)
                    grew = True

            elif isinstance(inst, Copy):
                dst = inst.dst
                if dst not in within and inst.src in within:
                    within.add(dst)
                    grew = True

            elif isinstance(inst, Phi):
                dst = inst.dst
                if dst not in within:
                    for _, pv in inst.incoming:
                        if pv in within:
                            within.add(dst)
                            grew = True
                            break

    blocks = fn.blocks
    nb = len(blocks)
    label_to_id: dict[str, int] = {blocks[i].label: i for i in range(nb)}
    preds: list[list[int]] = [[] for _ in range(nb)]
    succs_by_id: list[tuple[int, ...]] = [()] * nb

    for bi in range(nb):
        term = blocks[bi].term

        if isinstance(term, Jmp):
            ti = label_to_id.get(term.target)
            if ti is not None:
                succs_by_id[bi] = (ti,)
                preds[ti].append(bi)

        elif isinstance(term, Jnz):
            t1 = term.if_true
            t2 = term.if_false
            i1 = label_to_id.get(t1)
            if t1 == t2:
                if i1 is not None:
                    succs_by_id[bi] = (i1,)
                    preds[i1].append(bi)
            else:
                i2 = label_to_id.get(t2)
                if i1 is not None and i2 is not None:
                    succs_by_id[bi] = (i1, i2)
                    preds[i1].append(bi)
                    preds[i2].append(bi)
                elif i1 is not None:
                    succs_by_id[bi] = (i1,)
                    preds[i1].append(bi)
                elif i2 is not None:
                    succs_by_id[bi] = (i2,)
                    preds[i2].append(bi)

    # Reverse postorder from entry block 0
    order: list[int] = []
    seen = bytearray(nb)
    seen[0] = 1
    stk_b: list[int] = [0]
    stk_i: list[int] = [0]
    while stk_b:
        bi = stk_b[-1]
        si = stk_i[-1]
        sc = succs_by_id[bi]
        if si < len(sc):
            succ = sc[si]
            stk_i[-1] = si + 1
            if not seen[succ]:
                seen[succ] = 1
                stk_b.append(succ)
                stk_i.append(0)
        else:
            order.append(bi)
            stk_b.pop()
            stk_i.pop()
    order.reverse()

    en_sp_s = bytearray(nb)  # 0=unknown, 1=written, 2=held
    en_sp_d = array.array('i', bytes(nb * 4))
    en_sp_a: list[tuple[Value, ...]] = [()] * nb
    en_ip_s = bytearray(nb)
    en_ip_o = array.array('i', bytes(nb * 4))
    en_ip_b: list[Value | None] = [None] * nb
    en_ip_a: list[tuple[Value, ...]] = [()] * nb

    ex_sp_s = bytearray(nb)
    ex_sp_d = array.array('i', bytes(nb * 4))
    ex_sp_a: list[tuple[Value, ...]] = [()] * nb
    ex_ip_s = bytearray(nb)
    ex_ip_o = array.array('i', bytes(nb * 4))
    ex_ip_b: list[Value | None] = [None] * nb
    ex_ip_a: list[tuple[Value, ...]] = [()] * nb
    has_exit = bytearray(nb)

    changed = True
    while changed:
        changed = False

        for bi in order:
            if bi == 0:
                sp_s = 0
                sp_d = 0
                sp_a: tuple[Value, ...] = ()
                ip_s = 0
                ip_o = 0
                ip_b: Value | None = None
                ip_a: tuple[Value, ...] = ()

            else:
                ps = preds[bi]
                first_k = True
                sp_s = 0
                sp_d = 0
                sp_a = ()
                ip_s = 0
                ip_o = 0
                ip_b = None
                ip_a = ()

                for p in ps:
                    if not has_exit[p]:
                        continue

                    if first_k:
                        sp_s = ex_sp_s[p]
                        sp_d = ex_sp_d[p]
                        sp_a = ex_sp_a[p]
                        ip_s = ex_ip_s[p]
                        ip_o = ex_ip_o[p]
                        ip_b = ex_ip_b[p]
                        ip_a = ex_ip_a[p]
                        first_k = False

                    else:
                        if sp_s:
                            ps_s = ex_sp_s[p]
                            if not ps_s or ex_sp_d[p] != sp_d:
                                sp_s = 0
                                sp_a = ()
                            elif ps_s == 2:
                                sp_s = 2

                        if ip_s:
                            pi_s = ex_ip_s[p]
                            if not pi_s or ex_ip_o[p] != ip_o:
                                ip_s = 0
                                ip_b = None
                                ip_a = ()
                            else:
                                pb = ex_ip_b[p]
                                if pb is not ip_b and pb != ip_b:
                                    ip_s = 0
                                    ip_b = None
                                    ip_a = ()
                                elif pi_s == 2:
                                    ip_s = 2

            en_diff = (
                not has_exit[bi] or
                en_sp_s[bi] != sp_s or
                en_ip_s[bi] != ip_s or
                (sp_s != 0 and en_sp_d[bi] != sp_d) or
                (ip_s != 0 and en_ip_o[bi] != ip_o)
            )
            if not en_diff and ip_s:
                eb = en_ip_b[bi]
                if eb is not ip_b and eb != ip_b:
                    en_diff = True

            if en_diff:
                en_sp_s[bi] = sp_s
                en_sp_d[bi] = sp_d
                en_sp_a[bi] = sp_a
                en_ip_s[bi] = ip_s
                en_ip_o[bi] = ip_o
                en_ip_b[bi] = ip_b
                en_ip_a[bi] = ip_a

                blk = blocks[bi]
                for inst in blk.insts:
                    if isinstance(inst, SetStackTop):
                        args = inst.args
                        nd = ta.cast(Const, args[1]).value
                        if sp_s != 1 or sp_d != nd:
                            sp_d = nd
                            sp_a = args
                            sp_s = 2

                    elif isinstance(inst, SetInstrPtr):
                        args = inst.args
                        nb_v = args[1]
                        no = ta.cast(Const, args[2]).value
                        if ip_s != 1 or ip_o != no or (ip_b is not nb_v and ip_b != nb_v):
                            ip_o = no
                            ip_b = nb_v
                            ip_a = args
                            ip_s = 2

                    elif isinstance(inst, Call):
                        if sp_s or ip_s:
                            handed = inst.fn in within
                            if not handed:
                                for a in inst.args:
                                    if a.val in within:
                                        handed = True
                                        break
                            if handed:
                                sp_a = ()
                                sp_s = 0
                                ip_b = None
                                ip_a = ()
                                ip_s = 0
                            else:
                                if sp_s == 2:
                                    sp_s = 1
                                if ip_s == 2:
                                    ip_s = 1

                    elif isinstance(inst, Store):
                        if (sp_s or ip_s) and isinstance(inst.addr, Temp):
                            if inst.addr in raw_sp:
                                sp_a = ()
                                sp_s = 0
                            elif inst.addr in raw_ip:
                                ip_b = None
                                ip_a = ()
                                ip_s = 0

                    elif isinstance(inst, Load):
                        if (sp_s == 2 or ip_s == 2) and isinstance(inst.addr, Temp):
                            if sp_s == 2 and inst.addr in raw_sp:
                                sp_s = 1
                            elif ip_s == 2 and inst.addr in raw_ip:
                                ip_s = 1

                    elif isinstance(inst, ColdCall) or (isinstance(inst, Macro) and inst.observes_frame):
                        sp_a = ()
                        sp_s = 0
                        ip_b = None
                        ip_a = ()
                        ip_s = 0

                term = blk.term
                if term is None or isinstance(term, (Ret, ColdExit)):
                    sp_a = ()
                    sp_s = 0
                    ip_b = None
                    ip_a = ()
                    ip_s = 0

                ex_diff = (
                    not has_exit[bi] or
                    ex_sp_s[bi] != sp_s or
                    ex_ip_s[bi] != ip_s or
                    (sp_s != 0 and ex_sp_d[bi] != sp_d) or
                    (ip_s != 0 and ex_ip_o[bi] != ip_o)
                )
                if not ex_diff and ip_s:
                    xb = ex_ip_b[bi]
                    if xb is not ip_b and xb != ip_b:
                        ex_diff = True

                if ex_diff:
                    has_exit[bi] = 1
                    ex_sp_s[bi] = sp_s
                    ex_sp_d[bi] = sp_d
                    ex_sp_a[bi] = sp_a
                    ex_ip_s[bi] = ip_s
                    ex_ip_o[bi] = ip_o
                    ex_ip_b[bi] = ip_b
                    ex_ip_a[bi] = ip_a
                    changed = True

    ar = fn.arena
    edge_by_target: dict[str, list[Block]] = {}
    renamed: dict[tuple[str, str], str] = {}
    n_edge = 0
    for bi in order:
        blk = blocks[bi]
        sp_s = en_sp_s[bi]
        sp_d = en_sp_d[bi]
        sp_a = en_sp_a[bi]
        ip_s = en_ip_s[bi]
        ip_o = en_ip_o[bi]
        ip_b = en_ip_b[bi]
        ip_a = en_ip_a[bi]
        out: list[Inst] = []

        for inst in blk.insts:
            if isinstance(inst, SetStackTop):
                args = inst.args
                nd = ta.cast(Const, args[1]).value
                if sp_s != 1 or sp_d != nd:
                    sp_d = nd
                    sp_a = args
                    sp_s = 2
                continue

            if isinstance(inst, SetInstrPtr):
                args = inst.args
                nb_v = args[1]
                no = ta.cast(Const, args[2]).value
                if ip_s != 1 or ip_o != no or (ip_b is not nb_v and ip_b != nb_v):
                    ip_o = no
                    ip_b = nb_v
                    ip_a = args
                    ip_s = 2
                continue

            if isinstance(inst, Call):
                if sp_s or ip_s:
                    if sp_s == 2:
                        out.append(ar.alloc(SetStackTop, None, sp_a))
                    if ip_s == 2:
                        out.append(ar.alloc(SetInstrPtr, None, ip_a))
                    handed = inst.fn in within
                    if not handed:
                        for a in inst.args:
                            if a.val in within:
                                handed = True
                                break
                    if handed:
                        sp_a = ()
                        sp_s = 0
                        ip_b = None
                        ip_a = ()
                        ip_s = 0
                    else:
                        if sp_s == 2:
                            sp_s = 1
                        if ip_s == 2:
                            ip_s = 1

            elif isinstance(inst, Store):
                if (sp_s or ip_s) and isinstance(inst.addr, Temp):
                    if inst.addr in raw_sp:
                        sp_a = ()
                        sp_s = 0
                    elif inst.addr in raw_ip:
                        ip_b = None
                        ip_a = ()
                        ip_s = 0

            elif isinstance(inst, Load):
                if (sp_s == 2 or ip_s == 2) and isinstance(inst.addr, Temp):
                    if sp_s == 2 and inst.addr in raw_sp:
                        out.append(ar.alloc(SetStackTop, None, sp_a))
                        sp_s = 1
                    elif ip_s == 2 and inst.addr in raw_ip:
                        out.append(ar.alloc(SetInstrPtr, None, ip_a))
                        ip_s = 1

            elif isinstance(inst, ColdCall) or (isinstance(inst, Macro) and inst.observes_frame):
                if sp_s == 2:
                    out.append(ar.alloc(SetStackTop, None, sp_a))
                if ip_s == 2:
                    out.append(ar.alloc(SetInstrPtr, None, ip_a))
                sp_a = ()
                sp_s = 0
                ip_b = None
                ip_a = ()
                ip_s = 0

            out.append(inst)

        term = blk.term
        if term is None or isinstance(term, (Ret, ColdExit)):
            if sp_s == 2:
                out.append(ar.alloc(SetStackTop, None, sp_a))
            if ip_s == 2:
                out.append(ar.alloc(SetInstrPtr, None, ip_a))
            sp_s = 0
            ip_s = 0

        sc = succs_by_id[bi]
        if sc and (sp_s == 2 or ip_s == 2):
            ns = len(sc)
            if ns == 1:
                si0 = sc[0]
                if sp_s == 2 and (en_sp_s[si0] != 2 or en_sp_d[si0] != sp_d):
                    out.append(ar.alloc(SetStackTop, None, sp_a))
                if ip_s == 2 and (
                        en_ip_s[si0] != 2
                        or en_ip_o[si0] != ip_o
                        or (en_ip_b[si0] is not ip_b and en_ip_b[si0] != ip_b)
                ):
                    out.append(ar.alloc(SetInstrPtr, None, ip_a))

            else:
                # Jnz with 2 distinct reachable targets
                si0 = sc[0]
                si1 = sc[1]
                m0 = (
                    (1 if (sp_s == 2 and (en_sp_s[si0] != 2 or en_sp_d[si0] != sp_d)) else 0)
                    | (
                        2
                        if (
                            ip_s == 2
                            and (
                                en_ip_s[si0] != 2
                                or en_ip_o[si0] != ip_o
                                or (en_ip_b[si0] is not ip_b and en_ip_b[si0] != ip_b)
                            )
                        )
                        else 0
                    )
                )
                m1 = (
                    (1 if (sp_s == 2 and (en_sp_s[si1] != 2 or en_sp_d[si1] != sp_d)) else 0)
                    | (
                        2
                        if (
                            ip_s == 2
                            and (
                                en_ip_s[si1] != 2
                                or en_ip_o[si1] != ip_o
                                or (en_ip_b[si1] is not ip_b and en_ip_b[si1] != ip_b)
                            )
                        )
                        else 0
                    )
                )
                if m0 and m0 == m1:
                    if m0 & 1:
                        out.append(ar.alloc(SetStackTop, None, sp_a))
                    if m0 & 2:
                        out.append(ar.alloc(SetInstrPtr, None, ip_a))
                else:
                    label = blk.label
                    if not isinstance(term, Jnz):
                        raise TypeError(term)
                    for si, m in ((si0, m0), (si1, m1)):
                        if not m:
                            continue
                        ow: list[Inst] = []
                        if m & 1:
                            ow.append(ar.alloc(SetStackTop, None, sp_a))
                        if m & 2:
                            ow.append(ar.alloc(SetInstrPtr, None, ip_a))
                        s_blk = blocks[si]
                        s_lbl = s_blk.label
                        n_edge += 1
                        via = ar.alloc(
                            Block, f'{label}.fs{n_edge}', ow, ar.alloc(Jmp, s_lbl), cold=s_blk.cold or blk.cold,
                        )
                        eb_list = edge_by_target.get(s_lbl)
                        if eb_list is None:
                            edge_by_target[s_lbl] = [via]
                        else:
                            eb_list.append(via)
                        renamed[(label, s_lbl)] = via.label
                        term = blk.term = ar.alloc(
                            Jnz,
                            term.cond,
                            via.label if term.if_true == s_lbl else term.if_true,
                            via.label if term.if_false == s_lbl else term.if_false,
                        )

        blk.insts = out

    if edge_by_target:
        placed: list[Block] = []
        for blk in blocks:
            vias = edge_by_target.get(blk.label)
            if vias is not None:
                placed.extend(vias)
            placed.append(blk)
        fn.blocks[:] = placed
        for (r_pred, r_succ), via_label in renamed.items():
            blk = blocks[label_to_id[r_succ]]
            new_insts: list[Inst] = []
            for i in blk.insts:
                if isinstance(i, Phi):
                    new_inc = [(via_label if src == r_pred else src, v) for src, v in i.incoming]
                    new_insts.append(ar.alloc(Phi, i.dst, i.ty, tuple(new_inc)))
                else:
                    new_insts.append(i)
            blk.insts = new_insts

    after = 0
    for b in fn.blocks:
        for i in b.insts:
            if isinstance(i, (SetStackTop, SetInstrPtr)):
                after += 1
    return before - after


def sink_frame_stores(fn: Function) -> int:
    """
    Hold each frame->stackpointer / frame->instr_ptr store back until something can look at the frame, across blocks
    (docs/69). Returns how many stores it removed, net of those it put back.

    Run on the function with every other runtime op expanded (pipeline.legalize): a stackref's close is then its
    inline refcount arithmetic and, on a cold path of its own, the call that deallocates - and only that call can
    look.

    What can look: a call (Python code, a collection - another thread's too, which stops this one only inside a
    call - a traceback), a return (the runtime tears the frame down, or hands it to the interpreter, by what these
    two fields say), and a plain load of the field. Nothing else can: between two of those the fields are this
    function's private business. So a store need only be *made* immediately before the next observer on each path,
    and a later store to the same field on the way replaces it unmade.

    Forward, per (field, frame), a block's state is: nothing known; "the field holds V" (a second store of V is
    dropped); or "V is to be stored" (held back). A call makes what is held back. If it was handed the frame, or an
    address in it, it may have written the fields itself - the call helpers move the caller's stackpointer - and
    nothing is known after it; any other call leaves them holding what was made (nothing reaches a running frame's
    stackpointer or instr_ptr but through the frame: rt's helpers write them only in a frame they are passed). A
    plain store to the field (RERAISE's instr_ptr) replaces what was held back. Where paths meet, a value every
    predecessor agrees on carries on - held back if any of them holds it back - and a value they do not agree on is
    made on the edges that hold it: at the end of the predecessor when all its successors want that, else in a block
    of its own on that edge (cold, as the edge's target is: a guard's miss is the usual one). Back-edges are met by
    iterating to a fixed point, from the optimistic start.

    Never worse than the eager form on any path: a store is made at most once between two observers, where the eager
    form made one at every block's end.
    """

    lay = object_layout()
    sp_off = lay.frame_stackpointer_offset
    ip_off = lay.frame_instr_ptr_offset
    # the address temps of plain accesses to the two fields: t = frame + offset
    raw: dict[Temp, _FrameField] = {}
    frames: set[Value] = set()
    cands: list[Inst] = []
    before = 0
    const_fs = True

    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, SetStackTop):
                frames.add(inst.args[0])
                before += 1
                if len(inst.args) != 2 or not isinstance(inst.args[1], Const):
                    const_fs = False
            elif isinstance(inst, SetInstrPtr):
                frames.add(inst.args[0])
                before += 1
                if len(inst.args) != 3 or not isinstance(inst.args[2], Const):
                    const_fs = False
            elif isinstance(inst, (Add, Copy, Phi)):
                cands.append(inst)
    if not frames:
        return 0
    if len(frames) == 1 and const_fs:
        return _sink_single_frame(fn, next(iter(frames)), cands, before, sp_off, ip_off)

    # ... and every temp that is a frame or an address in one: frame + k, and copies and phis of those
    within: dict[Value, Value] = {f: f for f in frames}
    grew = True
    while grew:
        grew = False

        for inst in cands:
            if isinstance(inst, Add):
                dst = inst.dst
                if dst not in within and inst.lhs in within and isinstance(inst.rhs, Const):
                    within[dst] = within[inst.lhs]
                    if inst.lhs in frames:
                        rv = inst.rhs.value
                        if rv == sp_off:
                            raw[dst] = (SetStackTop, inst.lhs)
                        elif rv == ip_off:
                            raw[dst] = (SetInstrPtr, inst.lhs)
                    grew = True

            elif isinstance(inst, Copy):
                dst = inst.dst
                if dst not in within and inst.src in within:
                    within[dst] = within[inst.src]
                    grew = True

            elif isinstance(inst, Phi):
                dst = inst.dst
                if dst not in within:
                    for _, pv in inst.incoming:
                        if pv in within:
                            within[dst] = within[pv]
                            grew = True
                            break

    by_label = {b.label: b for b in fn.blocks}
    preds: dict[str, list[str]] = {b.label: [] for b in fn.blocks}
    succs_by_label: dict[str, tuple[str, ...]] = {}
    for b in fn.blocks:
        sc = _fs_succs(b)
        succs_by_label[b.label] = sc
        for succ in sc:
            ps = preds.get(succ)
            if ps is not None:
                ps.append(b.label)

    entry = fn.blocks[0].label
    # reverse postorder from the entry (what is not reached keeps its eager stores, minus nothing)
    order: list[str] = []
    seen = {entry}
    stk_lbl: list[str] = [entry]
    stk_idx: list[int] = [0]
    while stk_lbl:
        label = stk_lbl[-1]
        si = stk_idx[-1]
        sc = succs_by_label[label]
        advanced = False
        while si < len(sc):
            succ = sc[si]
            si += 1
            if succ in by_label and succ not in seen:
                stk_idx[-1] = si
                seen.add(succ)
                stk_lbl.append(succ)
                stk_idx.append(0)
                advanced = True
                break
        if not advanced:
            order.append(label)
            stk_lbl.pop()
            stk_idx.pop()
    order.reverse()

    exits: dict[str, _FrameState] = {}
    enters: dict[str, _FrameState] = {}
    changed = True
    while changed:
        changed = False
        for label in order:
            if label == entry:
                state: _FrameState = {}
            else:
                known: list[_FrameState] = []
                for p in preds[label]:
                    ep = exits.get(p)
                    if ep is not None:
                        known.append(ep)
                state = _fs_meet(known) if known else {}
            if enters.get(label) != state or label not in exits:
                enters[label] = dict(state)
                blk = by_label[label]
                for inst in blk.insts:
                    _fs_step(inst, state, None, within, raw)
                _fs_leave(blk, state, None)
                if exits.get(label) != state:
                    exits[label] = state
                    changed = True

    edge_by_target: dict[str, list[Block]] = {}  # target label -> new edge blocks placed before it
    renamed: dict[tuple[str, str], str] = {}   # (pred, succ) -> the block now between them
    n = 0
    for label in order:
        blk = by_label[label]
        state = dict(enters[label])
        out: list[Inst] = []
        for inst in blk.insts:
            _fs_step(inst, state, out, within, raw)
        _fs_leave(blk, state, out)
        term = blk.term
        succs = [s for s in succs_by_label[label] if s in enters]

        # what each edge must make: held back here, and not held back (as the same value) where the edge goes
        if succs and state:
            owed: list[list[Inst]] = []
            for s in succs:
                es = enters[s]
                ow: list[Inst] = []
                for key, (held, args) in state.items():
                    if held and es.get(key) != (True, args):
                        ow.append(key[0](None, args))
                owed.append(ow)

            all_nonempty = True
            all_same = True
            ow0 = owed[0]
            for ow in owed:
                if not ow:
                    all_nonempty = False
                if ow != ow0:
                    all_same = False

            if all_nonempty and all_same:
                out.extend(ow0)

            else:
                ns = len(succs)
                for si in range(ns):
                    ow = owed[si]
                    if not ow:
                        continue
                    if ns == 1:
                        out.extend(ow)
                        continue
                    s = succs[si]
                    n += 1
                    ar = fn.arena
                    via = ar.alloc(
                        Block,
                        f'{label}.fs{n}',
                        list(ow),
                        ar.alloc(Jmp, s),
                        cold=by_label[s].cold or blk.cold,
                    )
                    eb_list = edge_by_target.get(s)
                    if eb_list is None:
                        edge_by_target[s] = [via]
                    else:
                        eb_list.append(via)
                    renamed[(label, s)] = via.label
                    if not isinstance(term, Jnz):
                        raise TypeError(term)
                    term = blk.term = ar.alloc(
                        Jnz,
                        term.cond,
                        via.label if term.if_true == s else term.if_true,
                        via.label if term.if_false == s else term.if_false,
                    )

        blk.insts = out

    if edge_by_target:
        ar = fn.arena
        # an edge's block sits just before its target (layout only), and the target's phis name it as their source
        placed: list[Block] = []
        for blk in fn.blocks:
            vias = edge_by_target.get(blk.label)
            if vias is not None:
                placed.extend(vias)
            placed.append(blk)
        fn.blocks[:] = placed
        for (pred, succ), via_label in renamed.items():
            blk = by_label[succ]
            new_insts: list[Inst] = []
            for i in blk.insts:
                if isinstance(i, Phi):
                    new_inc = [(via_label if src == pred else src, v) for src, v in i.incoming]
                    new_insts.append(ar.alloc(Phi, i.dst, i.ty, tuple(new_inc)))
                else:
                    new_insts.append(i)
            blk.insts = new_insts

    after = 0
    for b in fn.blocks:
        for i in b.insts:
            if isinstance(i, (SetStackTop, SetInstrPtr)):
                after += 1
    return before - after


def expand_frame_stores(fn: Function) -> None:
    """SetStackTop / SetInstrPtr as the plain stores they are (the expansion `expand` was asked to leave, in place)."""

    lay = object_layout()
    ar = fn.arena
    n = 0
    for blk in fn.blocks:
        has_fs = False
        for i in blk.insts:
            if isinstance(i, (SetStackTop, SetInstrPtr)):
                has_fs = True
                break
        if not has_fs:
            continue
        out: list[Inst] = []
        for inst in blk.insts:
            if isinstance(inst, SetStackTop):
                frame, depth = inst.args
                if not isinstance(depth, Const):
                    raise TypeError('SetStackTop depth must be a constant')
                value: Value = ar.alloc(Const, lay.frame_localsplus_offset + depth.value * lay.stackref_size)
                base, field = frame, lay.frame_stackpointer_offset
            elif isinstance(inst, SetInstrPtr):
                frame, base, value = inst.args
                if not isinstance(value, Const):
                    raise TypeError('SetInstrPtr offset must be a constant')
                field = lay.frame_instr_ptr_offset
            else:
                out.append(inst)
                continue
            n += 2
            top, addr = ar.alloc(Temp, f'fs{n - 1}'), ar.alloc(Temp, f'fs{n}')
            out.append(ar.alloc(Add, top, Ty.L, base, value))
            out.append(ar.alloc(Add, addr, Ty.L, frame, ar.alloc(Const, field)))
            out.append(ar.alloc(Store, Ty.L, top, addr))
        blk.insts = out


def forward_frame_slots(fn: Function) -> int:
    """
    Forward a value stored to a frame slot to later loads of that slot in the same block, so what is known about the
    value (its stackref tag, above all) survives the eager lowering's store-then-reload between instructions. A load
    becomes a Copy of the stored value. QBE forwards these too, for the machine code; this is for the passes.

    Slots are addressed as base + constant: the frame's localsplus (fn.meta['localsplus']) or a private scratch frame
    (fn.meta['private_bases'], an inline body's - nothing outside this function can reach it). What can change a slot
    between the store and the load, and so ends a fact:
      - a store to the same slot (the new value replaces the fact);
      - for a *local* (index < nlocalsplus): any op that may run arbitrary code - Python can write a caller's locals
        through frame.f_locals (PEP 667) - i.e. a call or a frame-observing runtime op;
      - for any frame slot: a call handed the frame, localsplus, or a slot address (a helper may write the window -
        unpack, the call helpers). Operand-stack slots are otherwise written only by this function's own code. A call
        the lowering declares a writer of locals only (fn.meta['writes_locals_only'], by its `fn` temp: the deferred
        locals' write-back, docs/58) ends the facts of locals alone, handed localsplus or not.

    A fact reaches a block from its only predecessor, when that one is already processed (the eager lowering splits a
    continuation block after every may-error call, which would otherwise end every fact at each of them). And at the
    joins the lowering names (fn.meta['forward_joins'], by label), from all of them, where they agree: a write-back
    that is only sometimes needed is a diamond between an operand's store and the op that reloads it (docs/58).
    Temps are single-definition, and a fact is only ever about a temp defined on the way, so one that every
    predecessor holds is true however the block was reached - never around a back-edge, whose source is not yet
    processed. (Not at every join: a forwarded value is one more kept in a register across whatever the arms call,
    and over all of them that cost more than the reloads it saved - fannkuch ran 4% more generated instructions.)
    """

    lp = fn.meta.get('localsplus')
    nlocals = fn.meta.get('nlocalsplus')
    if not isinstance(lp, Temp) or not isinstance(nlocals, int):
        return 0
    private = {b for b in fn.meta.get('private_bases', ()) if isinstance(b, Temp)}
    frame = next((p.temp for p in fn.params if p.temp.name == 'frame'), None)

    # address temps: t = base + k (base a tracked base), across the whole function (temps are single-definition)
    addr: dict[Temp, tuple[Temp, int]] = {}
    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, Add) and isinstance(inst.lhs, Temp) and isinstance(inst.rhs, Const):
                if inst.lhs == lp or inst.lhs in private:
                    addr[inst.dst] = (inst.lhs, inst.rhs.value)

    def frame_handed_over(args: ta.Iterable[Value]) -> bool:
        return any(
            isinstance(a, Temp) and (a in (lp, frame) or (a in addr and addr[a][0] == lp))
            for a in args
        )

    locals_only = fn.meta.get('writes_locals_only', ())
    joins = fn.meta.get('forward_joins', ())

    preds: dict[str, list[str]] = {b.label: [] for b in fn.blocks}
    for b in fn.blocks:
        for succ in _successors(b):
            preds.setdefault(succ, []).append(b.label)
    exit_facts: dict[str, dict[tuple[Temp, int], Value]] = {}

    forwarded = 0
    for blk in fn.blocks:
        ps = preds.get(blk.label, [])
        known: dict[tuple[Temp, int], Value] = {}
        if ps and (len(ps) == 1 or blk.label in joins) and all(p in exit_facts for p in ps):
            known = dict(exit_facts[ps[0]])
            for p in ps[1:]:
                if not known:
                    break
                other = exit_facts[p]
                known = {k: v for k, v in known.items() if other.get(k) == v}

        out: list[Inst] = []
        for inst in blk.insts:
            if isinstance(inst, Store) and isinstance(inst.addr, Temp) and inst.addr in addr and inst.ty is Ty.L:
                known[addr[inst.addr]] = inst.val

            elif isinstance(inst, Store) and isinstance(inst.addr, Temp) and inst.addr in addr:
                known.pop(addr[inst.addr], None)

            elif (
                    isinstance(inst, Load) and inst.op is None and inst.ty is Ty.L and
                    isinstance(inst.addr, Temp) and addr.get(inst.addr) in known
            ):
                out.append(fn.arena.alloc(Copy, inst.dst, Ty.L, known[addr[inst.addr]]))
                forwarded += 1
                continue

            elif isinstance(inst, (Call, ColdCall)) or (isinstance(inst, Macro) and inst.observes_frame):
                if isinstance(inst, ColdCall):
                    known = {k: v for k, v in known.items() if k[0] != lp}
                else:
                    args = [a.val for a in inst.args] if isinstance(inst, Call) else list(inst.args)
                    if isinstance(inst, Call) and inst.fn not in locals_only and frame_handed_over([*args, inst.fn]):
                        known = {k: v for k, v in known.items() if k[0] != lp}
                    else:
                        # arbitrary code can rebind a local through f_locals; operand-stack and private slots are safe
                        known = {k: v for k, v in known.items() if k[0] != lp or k[1] // 8 >= nlocals}

            out.append(inst)

        blk.insts = out
        exit_facts[blk.label] = known

    return forwarded


def _successors(blk: ta.Any) -> tuple[str, ...]:
    t = blk.term
    if isinstance(t, Jmp):
        return (t.target,)
    if isinstance(t, Jnz):
        return (t.if_true, t.if_false)
    return ()


def run_passes(fn: Function) -> dict[str, int]:
    """The runtime-op passes, in order. Returns per-pass change counts (observability / tests)."""

    stats: dict[str, int] = {}
    stats['forward_frame_slots'] = forward_frame_slots(fn)
    stats['resolve_known_tags'] = resolve_known_tags(fn)
    stats['drop_dead_frame_stores'] = drop_dead_frame_stores(fn)
    return stats
