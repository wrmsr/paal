"""
Cross-block sinking of `SetStackTop` / `SetInstrPtr` frame stores (docs/69).

A store to `frame->stackpointer` or `frame->instr_ptr` is held back until something that can observe the frame is
reached (a call, a return, a plain load of the field, or a control-flow merge where predecessors disagree). The
common single-frame constant-operand case runs on an integer-indexed scalar fast path; multi-frame or dynamic-operand
functions fall back to the general map-based path.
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
from ..mir.nodes import Phi
from ..mir.nodes import Ret
from ..mir.nodes import Store
from ..mir.nodes import Temp
from ..mir.nodes import Value
from ..utils import dataclasses as dc
from .layout import object_layout
from .ops import SetInstrPtr
from .ops import SetStackTop


##
# Shared helpers


_FrameField = tuple[type, Value]  # which field of which frame: (SetStackTop | SetInstrPtr, the frame)
_FieldState = tuple[bool, tuple[Value, ...]]  # (held back and still to be stored?, the op's operands)
_FrameState = dict[_FrameField, _FieldState]


def _splice_edge_blocks_and_count(
        fn: Function,
        by_label: ta.Mapping[str, Block],
        edge_by_target: dict[str, list[Block]],
        renamed: dict[tuple[str, str], str],
        before: int,
) -> int:
    if edge_by_target:
        # An edge's block sits just before its target (layout only), and the target's phis name it as their source.
        placed: list[Block] = []
        for blk in fn.blocks:
            vias = edge_by_target.get(blk.label)
            if vias is not None:
                placed.extend(vias)
            placed.append(blk)
        fn.blocks[:] = placed

        for (r_pred, r_succ), via_label in renamed.items():
            blk = by_label[r_succ]
            new_insts: list[Inst] = []
            for inst in blk.insts:
                if isinstance(inst, Phi):
                    new_inc = [(via_label if src == r_pred else src, v) for src, v in inst.incoming]
                    new_insts.append(Phi(inst.dst, inst.ty, tuple(new_inc)))
                else:
                    new_insts.append(inst)
            blk.insts = new_insts

    after = 0
    for b in fn.blocks:
        for inst in b.insts:
            if isinstance(inst, (SetStackTop, SetInstrPtr)):
                after += 1
    return before - after


##
# Single-frame scalar fast path (99.9% of compiles)


@dc.dataclass(slots=True)
class _SingleFrameFlow:
    en_sp_s: bytearray = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    en_sp_d: array.array = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    en_sp_a: list[tuple[Value, ...]] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    en_ip_s: bytearray = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    en_ip_o: array.array = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    en_ip_b: list[Value | None] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    en_ip_a: list[tuple[Value, ...]] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)


def _collect_single_frame_addrs(
        frame0: Value,
        cands: list[Inst],
        sp_off: int,
        ip_off: int,
) -> tuple[set[Value], set[Temp], set[Temp]]:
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

    return within, raw_sp, raw_ip


def _build_int_cfg_and_rpo(
        blocks: list[Block],
) -> tuple[dict[str, int], list[list[int]], list[tuple[int, ...]], list[int]]:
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
    return label_to_id, preds, succs_by_id, order


def _solve_single_frame_dataflow(
        blocks: list[Block],
        order: list[int],
        preds: list[list[int]],
        within: set[Value],
        raw_sp: set[Temp],
        raw_ip: set[Temp],
) -> _SingleFrameFlow:
    nb = len(blocks)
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

            if not en_diff:
                continue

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

    return _SingleFrameFlow(
        en_sp_s=en_sp_s,
        en_sp_d=en_sp_d,
        en_sp_a=en_sp_a,
        en_ip_s=en_ip_s,
        en_ip_o=en_ip_o,
        en_ip_b=en_ip_b,
        en_ip_a=en_ip_a,
    )


def _rewrite_single_frame_blocks(
        fn: Function,
        flow: _SingleFrameFlow,
        succs_by_id: list[tuple[int, ...]],
        order: list[int],
        within: set[Value],
        raw_sp: set[Temp],
        raw_ip: set[Temp],
        label_to_id: dict[str, int],
        before: int,
) -> int:
    blocks = fn.blocks
    en_sp_s = flow.en_sp_s
    en_sp_d = flow.en_sp_d
    en_sp_a = flow.en_sp_a
    en_ip_s = flow.en_ip_s
    en_ip_o = flow.en_ip_o
    en_ip_b = flow.en_ip_b
    en_ip_a = flow.en_ip_a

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
                        out.append(SetStackTop(None, sp_a))
                    if ip_s == 2:
                        out.append(SetInstrPtr(None, ip_a))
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
                        out.append(SetStackTop(None, sp_a))
                        sp_s = 1
                    elif ip_s == 2 and inst.addr in raw_ip:
                        out.append(SetInstrPtr(None, ip_a))
                        ip_s = 1

            elif isinstance(inst, ColdCall) or (isinstance(inst, Macro) and inst.observes_frame):
                if sp_s == 2:
                    out.append(SetStackTop(None, sp_a))
                if ip_s == 2:
                    out.append(SetInstrPtr(None, ip_a))
                sp_a = ()
                sp_s = 0
                ip_b = None
                ip_a = ()
                ip_s = 0

            out.append(inst)

        term = blk.term
        if term is None or isinstance(term, (Ret, ColdExit)):
            if sp_s == 2:
                out.append(SetStackTop(None, sp_a))
            if ip_s == 2:
                out.append(SetInstrPtr(None, ip_a))
            sp_s = 0
            ip_s = 0

        sc = succs_by_id[bi]
        if sc and (sp_s == 2 or ip_s == 2):
            if len(sc) == 1:
                si0 = sc[0]
                if sp_s == 2 and (en_sp_s[si0] != 2 or en_sp_d[si0] != sp_d):
                    out.append(SetStackTop(None, sp_a))
                if ip_s == 2 and (
                        en_ip_s[si0] != 2 or
                        en_ip_o[si0] != ip_o or
                        (en_ip_b[si0] is not ip_b and en_ip_b[si0] != ip_b)
                ):
                    out.append(SetInstrPtr(None, ip_a))
            else:
                # Jnz with 2 distinct reachable targets
                si0, si1 = sc[0], sc[1]
                m0 = _edge_owed_mask(flow, si0, sp_s, sp_d, ip_s, ip_o, ip_b)
                m1 = _edge_owed_mask(flow, si1, sp_s, sp_d, ip_s, ip_o, ip_b)
                if m0 and m0 == m1:
                    if m0 & 1:
                        out.append(SetStackTop(None, sp_a))
                    if m0 & 2:
                        out.append(SetInstrPtr(None, ip_a))
                else:
                    label = blk.label
                    if not isinstance(term, Jnz):
                        raise TypeError(term)
                    for si, m in ((si0, m0), (si1, m1)):
                        if not m:
                            continue
                        ow: list[Inst] = []
                        if m & 1:
                            ow.append(SetStackTop(None, sp_a))
                        if m & 2:
                            ow.append(SetInstrPtr(None, ip_a))
                        s_blk = blocks[si]
                        s_lbl = s_blk.label
                        n_edge += 1
                        via = Block(
                            f'{label}.fs{n_edge}',
                            ow,
                            Jmp(s_lbl),
                            cold=s_blk.cold or blk.cold,
                        )
                        edge_by_target.setdefault(s_lbl, []).append(via)
                        renamed[(label, s_lbl)] = via.label
                        term = blk.term = Jnz(
                            term.cond,
                            via.label if term.if_true == s_lbl else term.if_true,
                            via.label if term.if_false == s_lbl else term.if_false,
                        )

        blk.insts = out

    by_label = {lbl: blocks[idx] for lbl, idx in label_to_id.items()}
    return _splice_edge_blocks_and_count(fn, by_label, edge_by_target, renamed, before)


def _edge_owed_mask(
        flow: _SingleFrameFlow,
        si: int,
        sp_s: int,
        sp_d: int,
        ip_s: int,
        ip_o: int,
        ip_b: Value | None,
) -> int:
    mask = 0
    if sp_s == 2 and (flow.en_sp_s[si] != 2 or flow.en_sp_d[si] != sp_d):
        mask |= 1
    if ip_s == 2 and (
            flow.en_ip_s[si] != 2 or
            flow.en_ip_o[si] != ip_o or
            (flow.en_ip_b[si] is not ip_b and flow.en_ip_b[si] != ip_b)
    ):
        mask |= 2
    return mask


def _sink_single_frame(
        fn: Function,
        frame0: Value,
        cands: list[Inst],
        before: int,
        sp_off: int,
        ip_off: int,
) -> int:
    """Fast scalar, integer-indexed path for `sink_frame_stores` when `fn` has a single frame (99.9% of compiles)."""

    within, raw_sp, raw_ip = _collect_single_frame_addrs(frame0, cands, sp_off, ip_off)
    label_to_id, preds, succs_by_id, order = _build_int_cfg_and_rpo(fn.blocks)
    flow = _solve_single_frame_dataflow(fn.blocks, order, preds, within, raw_sp, raw_ip)
    return _rewrite_single_frame_blocks(
        fn,
        flow,
        succs_by_id,
        order,
        within,
        raw_sp,
        raw_ip,
        label_to_id,
        before,
    )


##
# General multi-frame fallback path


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
            ov = states[i].get(key)
            if ov is None or ov[1] != args:
                ok = False
                break
            if ov[0]:
                h = True
        if ok:
            met[key] = (h, args)
    return met


def _collect_multi_frame_addrs(
        frames: set[Value],
        cands: list[Inst],
        sp_off: int,
        ip_off: int,
) -> tuple[dict[Value, Value], dict[Temp, _FrameField]]:
    # Every temp that is a frame or an address in one: frame + k, and copies and phis of those.
    raw: dict[Temp, _FrameField] = {}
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

    return within, raw


def _build_label_cfg_and_rpo(
        blocks: list[Block],
) -> tuple[dict[str, Block], dict[str, list[str]], dict[str, tuple[str, ...]], list[str]]:
    by_label = {b.label: b for b in blocks}
    preds: dict[str, list[str]] = {b.label: [] for b in blocks}
    succs_by_label: dict[str, tuple[str, ...]] = {}
    for b in blocks:
        sc = _fs_succs(b)
        succs_by_label[b.label] = sc
        for succ in sc:
            ps = preds.get(succ)
            if ps is not None:
                ps.append(b.label)

    entry = blocks[0].label
    # Reverse postorder from the entry (what is not reached keeps its eager stores, minus nothing)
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
    return by_label, preds, succs_by_label, order


def _solve_multi_frame_dataflow(
        by_label: dict[str, Block],
        entry: str,
        order: list[str],
        preds: dict[str, list[str]],
        within: dict[Value, Value],
        raw: dict[Temp, _FrameField],
) -> dict[str, _FrameState]:
    exits: dict[str, _FrameState] = {}
    enters: dict[str, _FrameState] = {}
    changed = True

    while changed:
        changed = False
        for label in order:
            if label == entry:
                state: _FrameState = {}
            else:
                known = [ep for p in preds[label] if (ep := exits.get(p)) is not None]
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

    return enters


def _rewrite_multi_frame_blocks(
        fn: Function,
        by_label: dict[str, Block],
        order: list[str],
        succs_by_label: dict[str, tuple[str, ...]],
        enters: dict[str, _FrameState],
        within: dict[Value, Value],
        raw: dict[Temp, _FrameField],
        before: int,
) -> int:
    edge_by_target: dict[str, list[Block]] = {}
    renamed: dict[tuple[str, str], str] = {}
    n_edge = 0

    for label in order:
        blk = by_label[label]
        state = dict(enters[label])
        out: list[Inst] = []
        for inst in blk.insts:
            _fs_step(inst, state, out, within, raw)
        _fs_leave(blk, state, out)

        term = blk.term
        succs = [s for s in succs_by_label[label] if s in enters]

        # What each edge must make: held back here, and not held back (as the same value) where the edge goes.
        if succs and state:
            owed: list[list[Inst]] = []
            for s in succs:
                es = enters[s]
                ow: list[Inst] = []
                for key, (held, args) in state.items():
                    if held and es.get(key) != (True, args):
                        ow.append(key[0](None, args))
                owed.append(ow)

            ow0 = owed[0]
            all_nonempty = all(owed)
            all_same = all(ow == ow0 for ow in owed)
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
                    n_edge += 1
                    via = Block(
                        f'{label}.fs{n_edge}',
                        list(ow),
                        Jmp(s),
                        cold=by_label[s].cold or blk.cold,
                    )
                    edge_by_target.setdefault(s, []).append(via)
                    renamed[(label, s)] = via.label
                    if not isinstance(term, Jnz):
                        raise TypeError(term)
                    term = blk.term = Jnz(
                        term.cond,
                        via.label if term.if_true == s else term.if_true,
                        via.label if term.if_false == s else term.if_false,
                    )

        blk.insts = out

    return _splice_edge_blocks_and_count(fn, by_label, edge_by_target, renamed, before)


##
# Public entry point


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

    within, raw = _collect_multi_frame_addrs(frames, cands, sp_off, ip_off)
    by_label, preds, succs_by_label, order = _build_label_cfg_and_rpo(fn.blocks)
    enters = _solve_multi_frame_dataflow(by_label, fn.blocks[0].label, order, preds, within, raw)
    return _rewrite_multi_frame_blocks(fn, by_label, order, succs_by_label, enters, within, raw, before)
