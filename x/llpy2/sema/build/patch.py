"""
Post-worklist pass propagating inferred `mutates_self` onto calls to methods lowered later in the worklist.
"""
import typing as ta

from paal.utils import dataclasses as dc

from ..nodes import SAddrOf
from ..nodes import SAssign
from ..nodes import SAtomicOp
from ..nodes import SAugAssign
from ..nodes import SBinOp
from ..nodes import SBlock
from ..nodes import SBoolOp
from ..nodes import SCall
from ..nodes import SCast
from ..nodes import SCompare
from ..nodes import SDefer
from ..nodes import SDeref
from ..nodes import SEnumMatch
from ..nodes import SExpr
from ..nodes import SExprStmt
from ..nodes import SField
from ..nodes import SFn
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
from ..nodes import SVarDecl
from ..nodes import SWhile
from ..nodes import SWith


##


def patch_mutates_calls(fn: SFn, defined_fns: ta.Mapping[str, SFn]) -> SFn:
    return dc.replace(fn, body=_patch_stmts(fn.body, defined_fns))


def _patch_stmts(stmts: tuple[SStmt, ...], defined_fns: ta.Mapping[str, SFn]) -> tuple[SStmt, ...]:
    return tuple(_patch_stmt(s, defined_fns) for s in stmts)


def _patch_stmt(s: SStmt, defined_fns: ta.Mapping[str, SFn]) -> SStmt:
    if isinstance(s, SExprStmt):
        return dc.replace(s, expr=_patch_expr(s.expr, defined_fns))

    if isinstance(s, SVarDecl):
        return dc.replace(s, init=_patch_expr(s.init, defined_fns) if s.init is not None else None)

    if isinstance(s, SAssign):
        return dc.replace(
            s,
            target=_patch_expr(s.target, defined_fns),
            value=_patch_expr(s.value, defined_fns),
        )

    if isinstance(s, SAugAssign):
        return dc.replace(
            s,
            target=_patch_expr(s.target, defined_fns),
            value=_patch_expr(s.value, defined_fns),
        )

    if isinstance(s, SReturn):
        return dc.replace(s, value=_patch_expr(s.value, defined_fns) if s.value is not None else None)

    if isinstance(s, SIf):
        return dc.replace(
            s,
            cond=_patch_expr(s.cond, defined_fns),
            body=_patch_stmts(s.body, defined_fns),
            orelse=_patch_stmts(s.orelse, defined_fns),
        )

    if isinstance(s, SWhile):
        return dc.replace(
            s,
            cond=_patch_expr(s.cond, defined_fns),
            body=_patch_stmts(s.body, defined_fns),
        )

    if isinstance(s, SForRange):
        return dc.replace(
            s,
            start=_patch_expr(s.start, defined_fns),
            stop=_patch_expr(s.stop, defined_fns),
            step=_patch_expr(s.step, defined_fns),
            body=_patch_stmts(s.body, defined_fns),
        )

    if isinstance(s, SMatch):
        return dc.replace(
            s,
            subject=_patch_expr(s.subject, defined_fns),
            cases=tuple(
                dc.replace(
                    c,
                    guard=_patch_expr(c.guard, defined_fns) if c.guard is not None else None,
                    body=_patch_stmts(c.body, defined_fns),
                )
                for c in s.cases
            ),
            default_body=_patch_stmts(s.default_body, defined_fns) if s.default_body is not None else None,
        )

    if isinstance(s, SEnumMatch):
        return dc.replace(
            s,
            subject=_patch_expr(s.subject, defined_fns),
            arms=tuple(
                dc.replace(
                    a,
                    guard=_patch_expr(a.guard, defined_fns) if a.guard is not None else None,
                    body=_patch_stmts(a.body, defined_fns),
                )
                for a in s.arms
            ),
            default_body=_patch_stmts(s.default_body, defined_fns) if s.default_body is not None else None,
        )

    if isinstance(s, SWith):
        return dc.replace(
            s,
            items=tuple(dc.replace(it, guard_expr=_patch_expr(it.guard_expr, defined_fns)) for it in s.items),
            body=_patch_stmts(s.body, defined_fns),
        )

    if isinstance(s, SBlock):
        return dc.replace(s, body=_patch_stmts(s.body, defined_fns))

    if isinstance(s, SDefer):
        return dc.replace(s, call=_patch_expr(s.call, defined_fns))

    if isinstance(s, SRaise):
        return dc.replace(s, value=_patch_expr(s.value, defined_fns) if s.value is not None else None)

    if isinstance(s, STry):
        return dc.replace(
            s,
            body=_patch_stmts(s.body, defined_fns),
            handlers=tuple(dc.replace(h, body=_patch_stmts(h.body, defined_fns)) for h in s.handlers),
            orelse=_patch_stmts(s.orelse, defined_fns),
            finalbody=_patch_stmts(s.finalbody, defined_fns),
        )

    return s


def _patch_expr(e: SExpr, defined_fns: ta.Mapping[str, SFn]) -> SExpr:
    if isinstance(e, SCall):
        patched_args = tuple(_patch_expr(a, defined_fns) for a in e.args)
        mut = e.mutates_self
        if e.is_method and not mut and e.callee_name in defined_fns:
            mut = defined_fns[e.callee_name].mutates_self
        return dc.replace(e, args=patched_args, mutates_self=mut)

    if isinstance(e, SIndirectCall):
        return dc.replace(
            e,
            callee=_patch_expr(e.callee, defined_fns),
            args=tuple(_patch_expr(a, defined_fns) for a in e.args),
        )

    if isinstance(e, SField):
        return dc.replace(e, base=_patch_expr(e.base, defined_fns))

    if isinstance(e, SIndex):
        return dc.replace(
            e,
            base=_patch_expr(e.base, defined_fns),
            index=_patch_expr(e.index, defined_fns),
        )

    if isinstance(e, SDeref):
        return dc.replace(e, ptr=_patch_expr(e.ptr, defined_fns))

    if isinstance(e, SAddrOf):
        return dc.replace(e, target=_patch_expr(e.target, defined_fns))

    if isinstance(e, SUnary):
        return dc.replace(e, operand=_patch_expr(e.operand, defined_fns))

    if isinstance(e, SBinOp):
        return dc.replace(
            e,
            lhs=_patch_expr(e.lhs, defined_fns),
            rhs=_patch_expr(e.rhs, defined_fns),
        )

    if isinstance(e, SBoolOp):
        return dc.replace(e, values=tuple(_patch_expr(v, defined_fns) for v in e.values))

    if isinstance(e, SCompare):
        return dc.replace(e, operands=tuple(_patch_expr(v, defined_fns) for v in e.operands))

    if isinstance(e, SIfExp):
        return dc.replace(
            e,
            cond=_patch_expr(e.cond, defined_fns),
            if_true=_patch_expr(e.if_true, defined_fns),
            if_false=_patch_expr(e.if_false, defined_fns),
        )

    if isinstance(e, SStructInit):
        return dc.replace(
            e,
            field_inits=tuple(dc.replace(fi, value=_patch_expr(fi.value, defined_fns)) for fi in e.field_inits),
        )

    if isinstance(e, SCast):
        return dc.replace(e, value=_patch_expr(e.value, defined_fns))

    if isinstance(e, SAtomicOp):
        return dc.replace(
            e,
            ptr=_patch_expr(e.ptr, defined_fns) if e.ptr is not None else None,
            value=_patch_expr(e.value, defined_fns) if e.value is not None else None,
            expected_ptr=_patch_expr(e.expected_ptr, defined_fns) if e.expected_ptr is not None else None,
        )

    if isinstance(e, SMove):
        return dc.replace(e, target=_patch_expr(e.target, defined_fns))

    if isinstance(e, SIntrinsicCall):
        return dc.replace(e, args=tuple(_patch_expr(a, defined_fns) for a in e.args))

    return e
