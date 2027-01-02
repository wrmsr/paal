"""
Pure backward variable liveness analysis over structured `SStmt` trees for Non-Lexical Lifetimes (NLL).
"""
from ..nodes import SAddrOf
from ..nodes import SAssign
from ..nodes import SAtomicOp
from ..nodes import SAugAssign
from ..nodes import SBinOp
from ..nodes import SBlock
from ..nodes import SBoolOp
from ..nodes import SBreak
from ..nodes import SBreakBlock
from ..nodes import SCall
from ..nodes import SCast
from ..nodes import SCompare
from ..nodes import SContinue
from ..nodes import SDefer
from ..nodes import SDeref
from ..nodes import SDrop
from ..nodes import SEnumMatch
from ..nodes import SExpr
from ..nodes import SExprStmt
from ..nodes import SField
from ..nodes import SForRange
from ..nodes import SIf
from ..nodes import SIfExp
from ..nodes import SIndex
from ..nodes import SIndirectCall
from ..nodes import SIntrinsicCall
from ..nodes import SMatch
from ..nodes import SMove
from ..nodes import SRaise
from ..nodes import SReturn
from ..nodes import SStmt
from ..nodes import SStructInit
from ..nodes import STry
from ..nodes import SUnary
from ..nodes import SVar
from ..nodes import SVarDecl
from ..nodes import SWhile
from ..nodes import SWith


##


def expr_reads(expr: SExpr | None, acc: set[str]) -> None:
    if expr is None:
        return

    if isinstance(expr, SVar):
        acc.add(expr.name)

    elif isinstance(expr, SField):
        expr_reads(expr.base, acc)

    elif isinstance(expr, SIndex):
        expr_reads(expr.base, acc)
        expr_reads(expr.index, acc)

    elif isinstance(expr, SDeref):
        expr_reads(expr.ptr, acc)

    elif isinstance(expr, SAddrOf):
        expr_reads(expr.target, acc)

    elif isinstance(expr, SUnary):
        expr_reads(expr.operand, acc)

    elif isinstance(expr, SBinOp):
        expr_reads(expr.lhs, acc)
        expr_reads(expr.rhs, acc)

    elif isinstance(expr, SBoolOp):
        for v in expr.values:
            expr_reads(v, acc)

    elif isinstance(expr, SCompare):
        for v in expr.operands:
            expr_reads(v, acc)

    elif isinstance(expr, SIfExp):
        expr_reads(expr.cond, acc)
        expr_reads(expr.if_true, acc)
        expr_reads(expr.if_false, acc)

    elif isinstance(expr, SCall):
        for a in expr.args:
            expr_reads(a, acc)

    elif isinstance(expr, SIndirectCall):
        expr_reads(expr.callee, acc)
        for a in expr.args:
            expr_reads(a, acc)

    elif isinstance(expr, SStructInit):
        for fi in expr.field_inits:
            expr_reads(fi.value, acc)

    elif isinstance(expr, SCast):
        expr_reads(expr.value, acc)

    elif isinstance(expr, SAtomicOp):
        expr_reads(expr.ptr, acc)
        expr_reads(expr.value, acc)
        expr_reads(expr.expected_ptr, acc)

    elif isinstance(expr, SMove):
        expr_reads(expr.target, acc)

    elif isinstance(expr, SIntrinsicCall):
        for a in expr.args:
            expr_reads(a, acc)


def lval_reads_for_write(target: SExpr, acc: set[str]) -> None:
    """For `lhs = rhs`, writing directly to `SVar(x)` kills `x`, while `x.f = rhs` or `p[i] = rhs` reads `x`/`p`/`i`."""

    if isinstance(target, SVar):
        return

    if isinstance(target, SField):
        expr_reads(target.base, acc)

    elif isinstance(target, SIndex):
        expr_reads(target.base, acc)
        expr_reads(target.index, acc)

    elif isinstance(target, SDeref):
        expr_reads(target.ptr, acc)


def stmt_live_in(
        stmt: SStmt,
        live_out: frozenset[str],
        loop_break_live: frozenset[str],
        loop_cont_live: frozenset[str],
) -> frozenset[str]:
    if isinstance(stmt, SReturn):
        reads: set[str] = set()
        expr_reads(stmt.value, reads)
        return frozenset(reads)

    if isinstance(stmt, SBreak):
        return loop_break_live

    if isinstance(stmt, SContinue):
        return loop_cont_live

    if isinstance(stmt, SExprStmt):
        reads = set(live_out)
        expr_reads(stmt.expr, reads)
        return frozenset(reads)

    if isinstance(stmt, SVarDecl):
        reads = set(live_out)
        reads.discard(stmt.name)
        expr_reads(stmt.init, reads)
        return frozenset(reads)

    if isinstance(stmt, SAssign):
        reads = set(live_out)
        if isinstance(stmt.target, SVar):
            reads.discard(stmt.target.name)
        else:
            lval_reads_for_write(stmt.target, reads)
        expr_reads(stmt.value, reads)
        return frozenset(reads)

    if isinstance(stmt, SAugAssign):
        reads = set(live_out)
        expr_reads(stmt.target, reads)
        expr_reads(stmt.value, reads)
        return frozenset(reads)

    if isinstance(stmt, SDrop):
        reads = set(live_out)
        reads.add(stmt.var_name)
        return frozenset(reads)

    if isinstance(stmt, SIf):
        t_in = stmts_live_in(stmt.body, live_out, loop_break_live, loop_cont_live)
        f_in = stmts_live_in(stmt.orelse, live_out, loop_break_live, loop_cont_live)
        reads = set(t_in | f_in)
        expr_reads(stmt.cond, reads)
        return frozenset(reads)

    if isinstance(stmt, SWhile):
        return _while_live_in(stmt, live_out)

    if isinstance(stmt, SForRange):
        return _for_range_live_in(stmt, live_out)

    if isinstance(stmt, SMatch):
        merged: set[str] = set()
        for c in stmt.cases:
            c_in = set(stmts_live_in(c.body, live_out, loop_break_live, loop_cont_live))
            expr_reads(c.guard, c_in)
            merged.update(c_in)
        if stmt.default_body is not None:
            d_in = set(stmts_live_in(stmt.default_body, live_out, loop_break_live, loop_cont_live))
            if stmt.default_binding_name is not None:
                d_in.discard(stmt.default_binding_name)
            merged.update(d_in)
        else:
            merged.update(live_out)
        expr_reads(stmt.subject, merged)
        return frozenset(merged)

    if isinstance(stmt, SEnumMatch):
        merged = set()
        for arm in stmt.arms:
            arm_in = set(stmts_live_in(arm.body, live_out, loop_break_live, loop_cont_live))
            expr_reads(arm.guard, arm_in)
            if arm.binding_name is not None:
                arm_in.discard(arm.binding_name)
            for sname, _, _ in arm.sub_bindings:
                arm_in.discard(sname)
            merged.update(arm_in)
        if stmt.default_body is not None:
            merged.update(stmts_live_in(stmt.default_body, live_out, loop_break_live, loop_cont_live))
        expr_reads(stmt.subject, merged)
        return frozenset(merged)

    if isinstance(stmt, SWith):
        w_in = set(stmts_live_in(stmt.body, live_out, loop_break_live, loop_cont_live))
        for it in reversed(stmt.items):
            if it.var_name is not None:
                w_in.discard(it.var_name)
            expr_reads(it.guard_expr, w_in)
        return frozenset(w_in)

    if isinstance(stmt, SBlock):
        return stmts_live_in(stmt.body, live_out, loop_break_live, loop_cont_live)

    if isinstance(stmt, SBreakBlock):
        return live_out

    if isinstance(stmt, SDefer):
        reads = set(live_out)
        expr_reads(stmt.call, reads)
        return frozenset(reads)

    if isinstance(stmt, SRaise):
        reads = set()
        expr_reads(stmt.value, reads)
        return frozenset(reads)

    if isinstance(stmt, STry):
        fin_in = stmts_live_in(stmt.finalbody, live_out, loop_break_live, loop_cont_live)
        orelse_in = stmts_live_in(stmt.orelse, fin_in, loop_break_live, loop_cont_live)
        handler_union: set[str] = set()
        for h in stmt.handlers:
            h_in = set(stmts_live_in(h.body, fin_in, loop_break_live, loop_cont_live))
            if h.var_name is not None:
                h_in.discard(h.var_name)
            handler_union.update(h_in)
        body_out = frozenset(orelse_in | handler_union)
        return stmts_live_in(stmt.body, body_out, loop_break_live, loop_cont_live)

    return live_out


def _while_live_in(stmt: SWhile, live_out: frozenset[str]) -> frozenset[str]:
    cond_reads: set[str] = set()
    expr_reads(stmt.cond, cond_reads)
    head = frozenset(live_out | cond_reads)

    for _ in range(3):
        b_in = stmts_live_in(stmt.body, head, live_out, head)
        nxt = frozenset(live_out | cond_reads | b_in)
        if nxt == head:
            break
        head = nxt

    return head


def _for_range_live_in(stmt: SForRange, live_out: frozenset[str]) -> frozenset[str]:
    hdr_reads: set[str] = set()
    expr_reads(stmt.stop, hdr_reads)
    expr_reads(stmt.step, hdr_reads)
    head = frozenset(live_out | hdr_reads)

    for _ in range(3):
        b_in = stmts_live_in(stmt.body, head, live_out, head)
        nxt = frozenset(live_out | hdr_reads | b_in)
        if nxt == head:
            break
        head = nxt

    init_reads = set(head)
    if stmt.var_is_new:
        init_reads.discard(stmt.var_name)
    expr_reads(stmt.start, init_reads)
    return frozenset(init_reads)


def stmts_live_in(
        stmts: tuple[SStmt, ...],
        live_out: frozenset[str],
        loop_break_live: frozenset[str],
        loop_cont_live: frozenset[str],
) -> frozenset[str]:
    cur = live_out
    for stmt in reversed(stmts):
        cur = stmt_live_in(stmt, cur, loop_break_live, loop_cont_live)
    return cur


def compute_live_after(
        stmts: tuple[SStmt, ...],
        live_out: frozenset[str],
        loop_break_live: frozenset[str],
        loop_cont_live: frozenset[str],
) -> list[frozenset[str]]:
    out: list[frozenset[str]] = [frozenset()] * len(stmts)
    cur = live_out

    for idx in range(len(stmts) - 1, -1, -1):
        out[idx] = cur
        cur = stmt_live_in(stmts[idx], cur, loop_break_live, loop_cont_live)

    return out
