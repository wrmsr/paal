"""
Zero-cost typed exception lowering (`ExceptionLowerer`) for `x.llpy2.sema.lower`.

Transforms:
- Functions with `raises != ()` -> standard C-ABI functions returning canonical `ErrReturnSpec` (`{u32 _tag; union}`).
- Fallible `SCall` expressions -> tagged return check + dispatch to enclosing `try` (`SBreakBlock`) or caller return.
- `SRaise` -> direct dispatch to enclosing `try` (`SBreakBlock`) or caller `SReturn(ErrReturn)`.
- `STry` (`try / except / else / finally`) -> `SBlock` + `SDeferStmts` (`finally`) + `SIf` handler chain.

Runs BEFORE `DropElaborator`, so every `SBreakBlock` / `SReturn` produced here automatically unwinds all live
affine locals, `defer`s, `with` guards, and `finally` blocks in exact LIFO order!
"""
import typing as ta

from paal.utils import check
from paal.utils import dataclasses as dc

from ...errors import SemaError
from ..build.sumops import coerce_to_expected
from ..nodes import SAddrOf
from ..nodes import SAssign
from ..nodes import SAtomicOp
from ..nodes import SAugAssign
from ..nodes import SBinOp
from ..nodes import SBlock
from ..nodes import SBoolOp
from ..nodes import SBreakBlock
from ..nodes import SCall
from ..nodes import SCast
from ..nodes import SCmpOp
from ..nodes import SCompare
from ..nodes import SConst
from ..nodes import SDefer
from ..nodes import SDeferStmts
from ..nodes import SDeref
from ..nodes import SEnumMatch
from ..nodes import SExceptHandler
from ..nodes import SExpr
from ..nodes import SExprStmt
from ..nodes import SField
from ..nodes import SFieldInit
from ..nodes import SFn
from ..nodes import SForRange
from ..nodes import SIf
from ..nodes import SIfExp
from ..nodes import SIndex
from ..nodes import SIndirectCall
from ..nodes import SIntrinsicCall
from ..nodes import SMatch
from ..nodes import SMove
from ..nodes import SourceSpan
from ..nodes import SRaise
from ..nodes import SReturn
from ..nodes import SStmt
from ..nodes import SStruct
from ..nodes import SStructField
from ..nodes import SStructInit
from ..nodes import STry
from ..nodes import SUnary
from ..nodes import SVar
from ..nodes import SVarDecl
from ..nodes import SWhile
from ..nodes import SWith
from ..nodes import SZeroInit
from ..types import S_BOOL
from ..types import S_NONE
from ..types import S_U32
from ..types import SemaTypeSystem
from ..types import StructSType
from ..types import SType
from ..types import VoidSType
from ..unions import ErrReturnSpec
from ..unions import SumTypeRegistry


##


@dc.dataclass(slots=True)
class _TryCtx:
    label: str
    err_tag_var: str
    err_payload_var: str | None
    err_payload_ty: SType | None
    handled_tags: dict[SType, int]
    catch_all: bool


@dc.dataclass(slots=True)
class _ExceptActive:
    var_name: str | None
    err_ty: SType
    is_unit: bool


@dc.dataclass(slots=True)
class _FnLowerState:
    fn: SFn
    err_ret: ErrReturnSpec | None
    try_stack: list[_TryCtx]
    except_stack: list[_ExceptActive]
    counter: int = 0

    def fresh(self, prefix: str) -> str:
        self.counter += 1
        return f'__{prefix}_{self.counter}'


def _expr_has_fallible_call(e: SExpr | None) -> bool:
    if e is None:
        return False
    if isinstance(e, SCall) and e.raises:
        return True
    for attr in ('args', 'operands', 'values'):
        seq = getattr(e, attr, None)
        if seq is not None and any(_expr_has_fallible_call(sub) for sub in seq):
            return True
    for attr in ('lhs', 'rhs', 'operand', 'cond', 'if_true', 'if_false', 'base', 'index', 'ptr', 'target', 'value', 'callee'):  # noqa: E501
        sub = getattr(e, attr, None)
        if isinstance(sub, SExpr) and _expr_has_fallible_call(sub):
            return True
    if isinstance(e, SStructInit):
        return any(_expr_has_fallible_call(fi.value) for fi in e.field_inits)
    return False


def _collect_err_tys_in_stmts(stmts: ta.Sequence[SStmt]) -> list[SType]:
    found: dict[SType, None] = {}

    def _walk_e(e: SExpr | None) -> None:
        if e is None:
            return
        if isinstance(e, SCall):
            for r in e.raises:
                found[r] = None
            for a in e.args:
                _walk_e(a)
        for attr in ('args', 'operands', 'values'):
            seq = getattr(e, attr, None)
            if seq is not None and not isinstance(e, SCall):
                for sub in seq:
                    _walk_e(sub)
        for attr in ('lhs', 'rhs', 'operand', 'cond', 'if_true', 'if_false', 'base', 'index', 'ptr', 'target', 'value', 'callee'):  # noqa: E501
            sub = getattr(e, attr, None)
            if isinstance(sub, SExpr):
                _walk_e(sub)
        if isinstance(e, SStructInit):
            for fi in e.field_inits:
                _walk_e(fi.value)

    def _walk_s(ss: ta.Sequence[SStmt]) -> None:
        for s in ss:
            if isinstance(s, SRaise) and s.error_ty is not None:
                found[s.error_ty] = None
                _walk_e(s.value)
            elif isinstance(s, SExprStmt):
                _walk_e(s.expr)
            elif isinstance(s, SVarDecl):
                _walk_e(s.init)
            elif isinstance(s, (SAssign, SAugAssign)):
                _walk_e(s.target)
                _walk_e(s.value)
            elif isinstance(s, SReturn):
                _walk_e(s.value)
            elif isinstance(s, SIf):
                _walk_e(s.cond)
                _walk_s(s.body)
                _walk_s(s.orelse)
            elif isinstance(s, SWhile):
                _walk_e(s.cond)
                _walk_s(s.body)
            elif isinstance(s, SForRange):
                _walk_e(s.start)
                _walk_e(s.stop)
                _walk_e(s.step)
                _walk_s(s.body)
            elif isinstance(s, SWith):
                for it in s.items:
                    _walk_e(it.guard_expr)
                _walk_s(s.body)
            elif isinstance(s, SMatch):
                _walk_e(s.subject)
                for c in s.cases:
                    _walk_e(c.guard)
                    _walk_s(c.body)
                if s.default_body is not None:
                    _walk_s(s.default_body)
            elif isinstance(s, SEnumMatch):
                _walk_e(s.subject)
                for arm in s.arms:
                    _walk_e(arm.guard)
                    _walk_s(arm.body)
                if s.default_body is not None:
                    _walk_s(s.default_body)
            elif isinstance(s, SBlock):
                _walk_s(s.body)
            elif isinstance(s, SDeferStmts):
                _walk_s(s.stmts)
            elif isinstance(s, STry):
                inner = set(_collect_err_tys_in_stmts(s.body))
                if not any(h.catch_all for h in s.handlers):
                    caught = {et for h in s.handlers for et in h.error_tys}
                    for unc in inner - caught:
                        found[unc] = None
                for h in s.handlers:
                    _walk_s(h.body)
                _walk_s(s.orelse)
                _walk_s(s.finalbody)

    _walk_s(stmts)
    return list(found.keys())


##


class ExceptionLowerer:
    """Lowers `@raises` functions, fallible calls, `raise`, and `try/except/else/finally` into zero-cost IR."""

    def __init__(self, *, types: SemaTypeSystem, sums: SumTypeRegistry) -> None:
        super().__init__()

        self._types = types
        self._sums = sums

    def lower_module(
            self,
            functions: tuple[SFn, ...],
            structs: tuple[SStruct, ...],
    ) -> tuple[tuple[SFn, ...], tuple[SStruct, ...]]:
        err_ret_by_fn: dict[str, ErrReturnSpec] = {}
        for fn in functions:
            if fn.raises:
                err_ret_by_fn[fn.name] = self._sums.make_err_return(fn.ret_ty, fn.raises)

        lowered_fns = tuple(self._lower_fn(fn, err_ret_by_fn) for fn in functions)

        existing_names = {st.name for st in structs}
        extra_structs: list[SStruct] = []
        for er in self._sums.instantiated_err_returns:
            if er.name not in existing_names:
                extra_structs.append(SStruct(
                    name=er.name,
                    stype=er.stype,
                    size=er.size,
                    align=er.align,
                    fields=(SStructField(name='_tag', offset=0, ty=S_U32),),
                ))
                existing_names.add(er.name)
        for si in self._sums.instantiated_sums:
            if si.name not in existing_names:
                extra_structs.append(SStruct(
                    name=si.name,
                    stype=si.stype,
                    size=si.size,
                    align=si.align,
                    fields=(SStructField(name='_tag', offset=0, ty=S_U32),),
                ))
                existing_names.add(si.name)

        return lowered_fns, structs + tuple(extra_structs)

    def _lower_fn(self, fn: SFn, err_ret_by_fn: dict[str, ErrReturnSpec]) -> SFn:
        fn_err_ret = err_ret_by_fn.get(fn.name)
        st = _FnLowerState(fn=fn, err_ret=fn_err_ret, try_stack=[], except_stack=[])
        body = self._lower_stmts(fn.body, st, err_ret_by_fn)

        if fn_err_ret is not None:
            if isinstance(fn.ret_ty, VoidSType):
                ok_init = SStructInit(
                    ty=fn_err_ret.stype,
                    span=fn.span,
                    struct_name=fn_err_ret.name,
                    field_inits=(
                        SFieldInit(name='_tag', offset=0, ty=S_U32, value=SConst(S_U32, fn.span, 0, cval=0)),
                    ),
                )
                body = (*body, SReturn(span=fn.span, value=ok_init))
            return dc.replace(fn, ret_ty=fn_err_ret.stype, body=body, raises=())

        return dc.replace(fn, body=body)

    def _lower_stmts(
            self,
            stmts: tuple[SStmt, ...],
            st: _FnLowerState,
            err_ret_by_fn: dict[str, ErrReturnSpec],
    ) -> tuple[SStmt, ...]:
        out: list[SStmt] = []
        for s in stmts:
            out.extend(self._lower_stmt(s, st, err_ret_by_fn))
        return tuple(out)

    def _lower_stmt(
            self,
            s: SStmt,
            st: _FnLowerState,
            err_ret_by_fn: dict[str, ErrReturnSpec],
    ) -> list[SStmt]:
        if isinstance(s, SExprStmt):
            pre, e = self._lower_expr(s.expr, st, err_ret_by_fn)
            if isinstance(s.expr, SCall) and s.expr.raises and isinstance(s.expr.ty, VoidSType):
                return pre
            return [*pre, dc.replace(s, expr=e)]

        if isinstance(s, SVarDecl):
            if s.init is None:
                return [s]
            pre, init = self._lower_expr(s.init, st, err_ret_by_fn)
            return [*pre, dc.replace(s, init=init)]

        if isinstance(s, SAssign):
            pre_v, val = self._lower_expr(s.value, st, err_ret_by_fn)
            pre_t, tgt = self._lower_expr(s.target, st, err_ret_by_fn)
            return [*pre_v, *pre_t, dc.replace(s, target=tgt, value=val)]

        if isinstance(s, SAugAssign):
            pre_v, val = self._lower_expr(s.value, st, err_ret_by_fn)
            pre_t, tgt = self._lower_expr(s.target, st, err_ret_by_fn)
            return [*pre_v, *pre_t, dc.replace(s, target=tgt, value=val)]

        if isinstance(s, SReturn):
            ret_pre: list[SStmt] = []
            ret_val: SExpr | None = None
            if s.value is not None:
                ret_pre, ret_val = self._lower_expr(s.value, st, err_ret_by_fn)

            if st.err_ret is not None:
                er = st.err_ret
                inits: list[SFieldInit] = [
                    SFieldInit(name='_tag', offset=0, ty=S_U32, value=SConst(S_U32, s.span, 0, cval=0)),
                ]
                if not er.ok_is_unit and ret_val is not None:
                    inits.append(SFieldInit(name='_ok', offset=er.ok_offset, ty=er.ok_ty, value=ret_val))
                wrapped = SStructInit(ty=er.stype, span=s.span, struct_name=er.name, field_inits=tuple(inits))
                return [*ret_pre, SReturn(span=s.span, value=wrapped)]

            return [*ret_pre, SReturn(span=s.span, value=ret_val)]

        if isinstance(s, SIf):
            pre, cond = self._lower_expr(s.cond, st, err_ret_by_fn)
            body = self._lower_stmts(s.body, st, err_ret_by_fn)
            orelse = self._lower_stmts(s.orelse, st, err_ret_by_fn)
            return [*pre, dc.replace(s, cond=cond, body=body, orelse=orelse)]

        if isinstance(s, SWhile):
            if _expr_has_fallible_call(s.cond):
                pre_c, cond = self._lower_expr(s.cond, st, err_ret_by_fn)
                inv = SUnary(ty=S_BOOL, span=s.span, op=SUnaryOp_NOT(), operand=cond)
                break_check = SIf(span=s.span, cond=inv, body=(SBreak_at(s.span),), orelse=())
                body = (*pre_c, break_check, *self._lower_stmts(s.body, st, err_ret_by_fn))
                return [SWhile(span=s.span, cond=SConst(S_BOOL, s.span, True, cval=True), body=body)]
            body = self._lower_stmts(s.body, st, err_ret_by_fn)
            return [dc.replace(s, body=body)]

        if isinstance(s, SForRange):
            pre1, start = self._lower_expr(s.start, st, err_ret_by_fn)
            pre2, stop = self._lower_expr(s.stop, st, err_ret_by_fn)
            pre3, step = self._lower_expr(s.step, st, err_ret_by_fn)
            body = self._lower_stmts(s.body, st, err_ret_by_fn)
            return [*pre1, *pre2, *pre3, dc.replace(s, start=start, stop=stop, step=step, body=body)]

        if isinstance(s, SMatch):
            pre, subj = self._lower_expr(s.subject, st, err_ret_by_fn)
            cases = tuple(
                dc.replace(c, body=self._lower_stmts(c.body, st, err_ret_by_fn))
                for c in s.cases
            )
            def_body = self._lower_stmts(s.default_body, st, err_ret_by_fn) if s.default_body is not None else None
            return [*pre, dc.replace(s, subject=subj, cases=cases, default_body=def_body)]

        if isinstance(s, SEnumMatch):
            pre, subj = self._lower_expr(s.subject, st, err_ret_by_fn)
            arms = tuple(
                dc.replace(a, body=self._lower_stmts(a.body, st, err_ret_by_fn))
                for a in s.arms
            )
            def_body = self._lower_stmts(s.default_body, st, err_ret_by_fn) if s.default_body is not None else None
            return [*pre, dc.replace(s, subject=subj, arms=arms, default_body=def_body)]

        if isinstance(s, SWith):
            pre_all: list[SStmt] = []
            new_items = []
            for it in s.items:
                pre_g, ge = self._lower_expr(it.guard_expr, st, err_ret_by_fn)
                pre_all.extend(pre_g)
                new_items.append(dc.replace(it, guard_expr=ge))
            body = self._lower_stmts(s.body, st, err_ret_by_fn)
            return [*pre_all, dc.replace(s, items=tuple(new_items), body=body)]

        if isinstance(s, SBlock):
            return [dc.replace(s, body=self._lower_stmts(s.body, st, err_ret_by_fn))]

        if isinstance(s, SDefer):
            pre, call = self._lower_expr(s.call, st, err_ret_by_fn)
            return [*pre, dc.replace(s, call=call)]

        if isinstance(s, SDeferStmts):
            return [dc.replace(s, stmts=self._lower_stmts(s.stmts, st, err_ret_by_fn))]

        if isinstance(s, SRaise):
            return self._lower_raise(s, st, err_ret_by_fn)

        if isinstance(s, STry):
            return self._lower_try(s, st, err_ret_by_fn)

        return [s]

    def _lower_raise(
            self,
            s: SRaise,
            st: _FnLowerState,
            err_ret_by_fn: dict[str, ErrReturnSpec],
    ) -> list[SStmt]:
        if s.value is None:
            if not st.except_stack:
                raise SemaError(f'{s.span.fmt()}: bare `raise` outside except handler')
            act = st.except_stack[-1]
            err_val: SExpr | None = None
            if act.var_name is not None and not act.is_unit:
                err_val = SVar(ty=act.err_ty, span=s.span, name=act.var_name)
            return self._emit_dispatch_error(act.err_ty, err_val, s.span, st)

        pre, val = self._lower_expr(s.value, st, err_ret_by_fn)
        err_ty = check.not_none(s.error_ty)
        return [*pre, *self._emit_dispatch_error(err_ty, val, s.span, st)]

    def _emit_dispatch_error(
            self,
            err_ty: SType,
            err_val: SExpr | None,
            sp: SourceSpan,
            st: _FnLowerState,
    ) -> list[SStmt]:
        # If raising a multi-error union value (e.g. re-raising `e: E1 | E2`), dispatch each variant by tag.
        if isinstance(err_ty, StructSType) and err_ty.is_sum and err_val is not None:
            sinst = check.not_none(self._sums.lookup_sum(err_ty.name))
            tmp = st.fresh('reraise')
            out: list[SStmt] = [SVarDecl(span=sp, name=tmp, ty=err_ty, init=err_val)]
            tag_f = SField(ty=S_U32, span=sp, base=SVar(ty=err_ty, span=sp, name=tmp), field='_tag', offset=0, via_ptr=False)  # noqa: E501
            chain: tuple[SStmt, ...] = ()
            for v in reversed(sinst.variants):
                vval: SExpr | None = (
                    None if v.is_unit
                    else SField(ty=v.ty, span=sp, base=SVar(ty=err_ty, span=sp, name=tmp), field=f'_v{v.tag}', offset=v.payload_offset, via_ptr=False)  # noqa: E501
                )
                disp = tuple(self._emit_dispatch_error(v.ty, vval, sp, st))
                cond = SCompare(
                    ty=S_BOOL,
                    span=sp,
                    ops=(SCmpOp.EQ,),
                    operands=(tag_f, SConst(S_U32, sp, v.tag, cval=v.tag)),
                    common_tys=(S_U32,),
                )
                chain = (SIf(span=sp, cond=cond, body=disp, orelse=chain),)
            out.extend(chain)
            return out

        # Search enclosing `try` blocks from innermost to outermost.
        for ctx in reversed(st.try_stack):
            if err_ty in ctx.handled_tags:
                tag_num = ctx.handled_tags[err_ty]
                stmts: list[SStmt] = [
                    SAssign(
                        span=sp,
                        target=SVar(ty=S_U32, span=sp, name=ctx.err_tag_var),
                        value=SConst(ty=S_U32, span=sp, value=tag_num, cval=tag_num),
                    ),
                ]
                if ctx.err_payload_var is not None and ctx.err_payload_ty is not None and err_val is not None:
                    if not self._sums.is_unit_variant(err_ty):
                        packed = coerce_to_expected(err_val, ctx.err_payload_ty, sp, self._sums)
                        stmts.append(SAssign(
                            span=sp,
                            target=SVar(ty=ctx.err_payload_ty, span=sp, name=ctx.err_payload_var),
                            value=packed,
                        ))
                stmts.append(SBreakBlock(span=sp, label=ctx.label))
                return stmts

        # Not caught by any enclosing `try`: propagate out of the current `@raises` function!
        er = st.err_ret
        if er is None:
            raise SemaError(f'{sp.fmt()}: internal error: uncaught {err_ty!r} in non-raising function {st.fn.name!r}')

        ev = er.error_for(err_ty)
        if ev is None:
            raise SemaError(f'{sp.fmt()}: error {err_ty!r} not in declared raises of {st.fn.name!r}')

        inits: list[SFieldInit] = [
            SFieldInit(name='_tag', offset=0, ty=S_U32, value=SConst(S_U32, sp, ev.tag, cval=ev.tag)),
        ]
        if not ev.is_unit and err_val is not None:
            inits.append(SFieldInit(name=f'_e{ev.tag}', offset=ev.payload_offset, ty=ev.ty, value=err_val))

        ret_val = SStructInit(ty=er.stype, span=sp, struct_name=er.name, field_inits=tuple(inits))
        return [SReturn(span=sp, value=ret_val)]

    def _lower_try(
            self,
            s: STry,
            st: _FnLowerState,
            err_ret_by_fn: dict[str, ErrReturnSpec],
    ) -> list[SStmt]:
        sp = s.span
        if not s.handlers:
            # Pure `try: ... finally: ...` with no `except` handlers!
            fin_lbl = st.fresh('fin')
            lowered_fin = self._lower_stmts(s.finalbody, st, err_ret_by_fn)
            lowered_body = self._lower_stmts(s.body, st, err_ret_by_fn)
            blk_stmts: list[SStmt] = []
            if lowered_fin:
                blk_stmts.append(SDeferStmts(span=sp, stmts=lowered_fin))
            blk_stmts.extend(lowered_body)
            return [SBlock(span=sp, label=fin_lbl, body=tuple(blk_stmts))]

        # Collect all error types caught by any handler of this `try`.
        raised_in_body = _collect_err_tys_in_stmts(s.body)
        has_catch_all = any(h.catch_all for h in s.handlers)
        caught_ordered: list[SType] = []
        for h in s.handlers:
            for et in h.error_tys:
                if et not in caught_ordered:
                    caught_ordered.append(et)
        if has_catch_all:
            for et in raised_in_body:
                if et not in caught_ordered:
                    caught_ordered.append(et)

        handled_tags: dict[SType, int] = {et: idx for idx, et in enumerate(caught_ordered, start=1)}
        non_unit_errs = [et for et in caught_ordered if not self._sums.is_unit_variant(et)]

        err_payload_ty: SType | None = None
        err_payload_var: str | None = None
        if len(non_unit_errs) == 1:
            err_payload_ty = non_unit_errs[0]
            err_payload_var = st.fresh('eval')
        elif len(non_unit_errs) > 1:
            err_payload_ty = self._sums.make_union(non_unit_errs)
            err_payload_var = st.fresh('eval')

        try_lbl = st.fresh('try')
        etag_var = st.fresh('etag')

        ctx = _TryCtx(
            label=try_lbl,
            err_tag_var=etag_var,
            err_payload_var=err_payload_var,
            err_payload_ty=err_payload_ty,
            handled_tags=handled_tags,
            catch_all=has_catch_all,
        )

        st.try_stack.append(ctx)
        try:
            lowered_body = self._lower_stmts(s.body, st, err_ret_by_fn)
        finally:
            st.try_stack.pop()

        inner_stmts: list[SStmt] = [
            SVarDecl(span=sp, name=etag_var, ty=S_U32, init=SConst(S_U32, sp, 0, cval=0)),
        ]
        if err_payload_var is not None and err_payload_ty is not None:
            inner_stmts.append(
                SVarDecl(span=sp, name=err_payload_var, ty=err_payload_ty, init=SZeroInit(ty=err_payload_ty, span=sp)),
            )

        inner_stmts.append(SBlock(span=sp, label=try_lbl, body=lowered_body))

        if s.orelse:
            lowered_orelse = self._lower_stmts(s.orelse, st, err_ret_by_fn)
            no_err = SCompare(
                ty=S_BOOL,
                span=sp,
                ops=(SCmpOp.EQ,),
                operands=(SVar(ty=S_U32, span=sp, name=etag_var), SConst(S_U32, sp, 0, cval=0)),
                common_tys=(S_U32,),
            )
            inner_stmts.append(SIf(span=sp, cond=no_err, body=lowered_orelse, orelse=()))

        # Build the `if / elif` handler chain for `etag_var`.
        handler_chain: tuple[SStmt, ...] = ()
        for h in reversed(s.handlers):
            cond = self._handler_cond(h, etag_var, handled_tags)
            if cond is None:
                continue
            h_stmts = self._lower_except_handler(h, err_payload_var, err_payload_ty, st, err_ret_by_fn)
            handler_chain = (SIf(span=h.span, cond=cond, body=h_stmts, orelse=handler_chain),)

        inner_stmts.extend(handler_chain)

        if s.finalbody:
            fin_lbl = st.fresh('fin')
            lowered_fin = self._lower_stmts(s.finalbody, st, err_ret_by_fn)
            return [SBlock(
                span=sp,
                label=fin_lbl,
                body=(SDeferStmts(span=sp, stmts=lowered_fin), *inner_stmts),
            )]

        return inner_stmts

    def _handler_cond(
            self,
            h: SExceptHandler,
            etag_var: str,
            handled_tags: dict[SType, int],
    ) -> SExpr | None:
        tag_ref = SVar(ty=S_U32, span=h.span, name=etag_var)
        if h.catch_all:
            return SCompare(
                ty=S_BOOL,
                span=h.span,
                ops=(SCmpOp.NE,),
                operands=(tag_ref, SConst(S_U32, h.span, 0, cval=0)),
                common_tys=(S_U32,),
            )

        tags = [handled_tags[et] for et in h.error_tys if et in handled_tags]
        if not tags:
            return None

        cmps = tuple(
            SCompare(
                ty=S_BOOL,
                span=h.span,
                ops=(SCmpOp.EQ,),
                operands=(tag_ref, SConst(S_U32, h.span, tg, cval=tg)),
                common_tys=(S_U32,),
            )
            for tg in tags
        )
        return cmps[0] if len(cmps) == 1 else SBoolOp(ty=S_BOOL, span=h.span, is_and=False, values=cmps)

    def _lower_except_handler(
            self,
            h: SExceptHandler,
            err_payload_var: str | None,
            err_payload_ty: SType | None,
            st: _FnLowerState,
            err_ret_by_fn: dict[str, ErrReturnSpec],
    ) -> tuple[SStmt, ...]:
        bind_stmts: list[SStmt] = []
        active_var = err_payload_var

        if h.var_name is not None and h.var_ty is not None:
            active_var = h.var_name
            if self._sums.is_unit_variant(h.var_ty):
                if isinstance(h.var_ty, StructSType):
                    init_e: SExpr = SStructInit(ty=h.var_ty, span=h.span, struct_name=h.var_ty.name, field_inits=())
                else:
                    init_e = SZeroInit(ty=h.var_ty, span=h.span)
            elif err_payload_var is not None and err_payload_ty is not None:
                if err_payload_ty == h.var_ty:
                    init_e = SVar(ty=err_payload_ty, span=h.span, name=err_payload_var)
                elif isinstance(err_payload_ty, StructSType) and err_payload_ty.is_sum:
                    sinst = check.not_none(self._sums.lookup_sum(err_payload_ty.name))
                    vspec = sinst.variant_for(h.var_ty)
                    if vspec is not None:
                        init_e = SField(
                            ty=h.var_ty,
                            span=h.span,
                            base=SVar(ty=err_payload_ty, span=h.span, name=err_payload_var),
                            field=f'_v{vspec.tag}',
                            offset=vspec.payload_offset,
                            via_ptr=False,
                        )
                    else:
                        init_e = SZeroInit(ty=h.var_ty, span=h.span)
                else:
                    init_e = SZeroInit(ty=h.var_ty, span=h.span)
            else:
                init_e = SZeroInit(ty=h.var_ty, span=h.span)

            bind_stmts.append(SVarDecl(span=h.span, name=h.var_name, ty=h.var_ty, init=init_e))

        pushed = False
        if h.var_ty is not None:
            st.except_stack.append(_ExceptActive(
                var_name=active_var,
                err_ty=h.var_ty,
                is_unit=self._sums.is_unit_variant(h.var_ty),
            ))
            pushed = True
        try:
            body = self._lower_stmts(h.body, st, err_ret_by_fn)
        finally:
            if pushed:
                st.except_stack.pop()

        return (*bind_stmts, *body)

    ##
    # Expression lowering (hoisting fallible `SCall`s into checked statements).

    def _lower_expr(
            self,
            e: SExpr,
            st: _FnLowerState,
            err_ret_by_fn: dict[str, ErrReturnSpec],
    ) -> tuple[list[SStmt], SExpr]:
        if not _expr_has_fallible_call(e):
            return [], e

        if isinstance(e, SCall):
            return self._lower_call_expr(e, st, err_ret_by_fn)

        if isinstance(e, SIndirectCall):
            pre, callee = self._lower_expr(e.callee, st, err_ret_by_fn)
            args_out: list[SExpr] = []
            for a in e.args:
                ap, ae = self._lower_expr(a, st, err_ret_by_fn)
                pre.extend(ap)
                args_out.append(ae)
            return pre, dc.replace(e, callee=callee, args=tuple(args_out))

        if isinstance(e, SUnary):
            pre, op = self._lower_expr(e.operand, st, err_ret_by_fn)
            return pre, dc.replace(e, operand=op)

        if isinstance(e, SBinOp):
            pre_l, lhs = self._lower_expr(e.lhs, st, err_ret_by_fn)
            pre_r, rhs = self._lower_expr(e.rhs, st, err_ret_by_fn)
            return [*pre_l, *pre_r], dc.replace(e, lhs=lhs, rhs=rhs)

        if isinstance(e, SBoolOp):
            return self._lower_boolop(e, st, err_ret_by_fn)

        if isinstance(e, SCompare):
            cmp_pre: list[SStmt] = []
            ops_out: list[SExpr] = []
            for op in e.operands:
                op_pre, op_e = self._lower_expr(op, st, err_ret_by_fn)
                cmp_pre.extend(op_pre)
                ops_out.append(op_e)
            return cmp_pre, dc.replace(e, operands=tuple(ops_out))

        if isinstance(e, SIfExp):
            pre_c, cond = self._lower_expr(e.cond, st, err_ret_by_fn)
            pre_t, tv = self._lower_expr(e.if_true, st, err_ret_by_fn)
            pre_f, fv = self._lower_expr(e.if_false, st, err_ret_by_fn)
            tmp = st.fresh('ifexp')
            t_body = (*pre_t, SAssign(span=e.span, target=SVar(e.ty, e.span, tmp), value=tv))
            f_body = (*pre_f, SAssign(span=e.span, target=SVar(e.ty, e.span, tmp), value=fv))
            stmts: list[SStmt] = [
                *pre_c,
                SVarDecl(span=e.span, name=tmp, ty=e.ty, init=None),
                SIf(span=e.span, cond=cond, body=t_body, orelse=f_body),
            ]
            return stmts, SVar(ty=e.ty, span=e.span, name=tmp)

        if isinstance(e, SField):
            pre, base = self._lower_expr(e.base, st, err_ret_by_fn)
            return pre, dc.replace(e, base=base)

        if isinstance(e, SIndex):
            pre_b, base = self._lower_expr(e.base, st, err_ret_by_fn)
            pre_i, idx = self._lower_expr(e.index, st, err_ret_by_fn)
            return [*pre_b, *pre_i], dc.replace(e, base=base, index=idx)

        if isinstance(e, SDeref):
            pre, ptr = self._lower_expr(e.ptr, st, err_ret_by_fn)
            return pre, dc.replace(e, ptr=ptr)

        if isinstance(e, SAddrOf):
            pre, tgt = self._lower_expr(e.target, st, err_ret_by_fn)
            return pre, dc.replace(e, target=tgt)

        if isinstance(e, SCast):
            pre, val = self._lower_expr(e.value, st, err_ret_by_fn)
            return pre, dc.replace(e, value=val)

        if isinstance(e, SMove):
            pre, tgt = self._lower_expr(e.target, st, err_ret_by_fn)
            return pre, dc.replace(e, target=tgt)

        if isinstance(e, SStructInit):
            pre = []
            inits = []
            for fi in e.field_inits:
                fp, fv = self._lower_expr(fi.value, st, err_ret_by_fn)
                pre.extend(fp)
                inits.append(dc.replace(fi, value=fv))
            return pre, dc.replace(e, field_inits=tuple(inits))

        if isinstance(e, SAtomicOp):
            apre: list[SStmt] = []
            a_ptr: SExpr | None = e.ptr
            a_val: SExpr | None = e.value
            a_exp: SExpr | None = e.expected_ptr
            if a_ptr is not None:
                p1, a_ptr = self._lower_expr(a_ptr, st, err_ret_by_fn)
                apre.extend(p1)
            if a_val is not None:
                p2, a_val = self._lower_expr(a_val, st, err_ret_by_fn)
                apre.extend(p2)
            if a_exp is not None:
                p3, a_exp = self._lower_expr(a_exp, st, err_ret_by_fn)
                apre.extend(p3)
            return apre, dc.replace(e, ptr=a_ptr, value=a_val, expected_ptr=a_exp)

        if isinstance(e, SIntrinsicCall):
            pre = []
            args_out = []
            for a in e.args:
                ap, ae = self._lower_expr(a, st, err_ret_by_fn)
                pre.extend(ap)
                args_out.append(ae)
            return pre, dc.replace(e, args=tuple(args_out))

        return [], e

    def _lower_boolop(
            self,
            e: SBoolOp,
            st: _FnLowerState,
            err_ret_by_fn: dict[str, ErrReturnSpec],
    ) -> tuple[list[SStmt], SExpr]:
        tmp = st.fresh('boolop')
        pre0, v0 = self._lower_expr(e.values[0], st, err_ret_by_fn)
        stmts: list[SStmt] = [
            *pre0,
            SVarDecl(span=e.span, name=tmp, ty=S_BOOL, init=SCast(ty=S_BOOL, span=e.span, value=v0, to_bool=True)),
        ]
        for nxt in e.values[1:]:
            pre_n, vn = self._lower_expr(nxt, st, err_ret_by_fn)
            cond: SExpr = SVar(ty=S_BOOL, span=e.span, name=tmp)
            if not e.is_and:
                cond = SUnary(ty=S_BOOL, span=e.span, op=SUnaryOp_NOT(), operand=cond)
            body = (
                *pre_n,
                SAssign(
                    span=e.span,
                    target=SVar(ty=S_BOOL, span=e.span, name=tmp),
                    value=SCast(ty=S_BOOL, span=e.span, value=vn, to_bool=True),
                ),
            )
            stmts.append(SIf(span=e.span, cond=cond, body=body, orelse=()))
        return stmts, SVar(ty=S_BOOL, span=e.span, name=tmp)

    def _lower_call_expr(
            self,
            e: SCall,
            st: _FnLowerState,
            err_ret_by_fn: dict[str, ErrReturnSpec],
    ) -> tuple[list[SStmt], SExpr]:
        pre: list[SStmt] = []
        args_out: list[SExpr] = []
        for a in e.args:
            ap, ae = self._lower_expr(a, st, err_ret_by_fn)
            pre.extend(ap)
            args_out.append(ae)

        if not e.raises:
            return pre, dc.replace(e, args=tuple(args_out))

        er = err_ret_by_fn.get(e.callee_name)
        if er is None:
            er = self._sums.make_err_return(e.ty, e.raises)

        new_sig = dc.replace(e.callee_sig, ret=er.stype, raises=())
        raw_call = dc.replace(e, ty=er.stype, args=tuple(args_out), callee_sig=new_sig, raises=())

        res_var = st.fresh('call')
        pre.append(SVarDecl(span=e.span, name=res_var, ty=er.stype, init=raw_call))
        res_ref = SVar(ty=er.stype, span=e.span, name=res_var)
        tag_field = SField(ty=S_U32, span=e.span, base=res_ref, field='_tag', offset=0, via_ptr=False)

        if len(er.error_variants) == 1:
            ev = er.error_variants[0]
            ev_val: SExpr | None = (
                None if ev.is_unit
                else SField(ty=ev.ty, span=e.span, base=res_ref, field=f'_e{ev.tag}', offset=ev.payload_offset, via_ptr=False)  # noqa: E501
            )
            disp = tuple(self._emit_dispatch_error(ev.ty, ev_val, e.span, st))
            err_cond = SCompare(
                ty=S_BOOL,
                span=e.span,
                ops=(SCmpOp.NE,),
                operands=(tag_field, SConst(S_U32, e.span, 0, cval=0)),
                common_tys=(S_U32,),
            )
            pre.append(SIf(span=e.span, cond=err_cond, body=disp, orelse=(), hint='unlikely'))
        else:
            chain: tuple[SStmt, ...] = ()
            for ev in reversed(er.error_variants):
                ev_val = (
                    None if ev.is_unit
                    else SField(ty=ev.ty, span=e.span, base=res_ref, field=f'_e{ev.tag}', offset=ev.payload_offset, via_ptr=False)  # noqa: E501
                )
                disp = tuple(self._emit_dispatch_error(ev.ty, ev_val, e.span, st))
                cond = SCompare(
                    ty=S_BOOL,
                    span=e.span,
                    ops=(SCmpOp.EQ,),
                    operands=(tag_field, SConst(S_U32, e.span, ev.tag, cval=ev.tag)),
                    common_tys=(S_U32,),
                )
                chain = (SIf(span=e.span, cond=cond, body=disp, orelse=chain),)

            outer_cond = SCompare(
                ty=S_BOOL,
                span=e.span,
                ops=(SCmpOp.NE,),
                operands=(tag_field, SConst(S_U32, e.span, 0, cval=0)),
                common_tys=(S_U32,),
            )
            pre.append(SIf(span=e.span, cond=outer_cond, body=chain, orelse=(), hint='unlikely'))

        if isinstance(e.ty, VoidSType):
            return pre, SConst(ty=S_NONE, span=e.span, value=0, cval=0)

        if er.ok_is_unit:
            if isinstance(e.ty, StructSType):
                return pre, SStructInit(ty=e.ty, span=e.span, struct_name=e.ty.name, field_inits=())
            return pre, SConst(ty=S_NONE, span=e.span, value=0, cval=0)

        ok_field = SField(
            ty=er.ok_ty,
            span=e.span,
            base=res_ref,
            field='_ok',
            offset=er.ok_offset,
            via_ptr=False,
        )
        return pre, ok_field


def SUnaryOp_NOT() -> ta.Any:  # noqa: N802
    from ..nodes import SUnaryOp
    return SUnaryOp.NOT


def SBreak_at(sp: SourceSpan) -> SStmt:  # noqa: N802
    from ..nodes import SBreak
    return SBreak(span=sp)
