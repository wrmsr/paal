"""
Destructor synthesis (`DestructorSynth`) and automatic RAII scope-exit / `defer` / `with` / `finally`
cleanup elaboration (`DropElaborator`) for `x.llpy2.sema.lower`.

Guarantees strict C++/Python LIFO destruction order across:
- Automatic scope-exit drops for destructible affine locals and by-value affine parameters
- Composite `@struct` field-by-field destructors (reverse field order) & tag-dispatched sum/enum destructors
- Drop flags (1-byte `bool_`) ONLY for variables that are ever moved, dropped, consumed, or conditionally initialized
- `defer(fn, *args)` (eager argument capture, LIFO execution on normal exit, `return`, `break`, `continue`, `raise`)
- `with expr as var:` guards and `try ... finally:` (`SDeferStmts`) unified on the exact same LIFO unwind stack!
"""
import typing as ta

from paal.utils import dataclasses as dc

from ..enums import EnumInstantiator
from ..nodes import SAddrOf
from ..nodes import SAssign
from ..nodes import SAugAssign
from ..nodes import SBlock
from ..nodes import SBreak
from ..nodes import SBreakBlock
from ..nodes import SCall
from ..nodes import SConst
from ..nodes import SContinue
from ..nodes import SDefer
from ..nodes import SDeferStmts
from ..nodes import SDeref
from ..nodes import SDrop
from ..nodes import SEnumMatch
from ..nodes import SEnumMatchArm
from ..nodes import SExpr
from ..nodes import SExprStmt
from ..nodes import SField
from ..nodes import SFn
from ..nodes import SForRange
from ..nodes import SIf
from ..nodes import SIndex
from ..nodes import SIndirectCall
from ..nodes import SMatch
from ..nodes import SMove
from ..nodes import SourceSpan
from ..nodes import SParam
from ..nodes import SReturn
from ..nodes import SStmt
from ..nodes import SStruct
from ..nodes import SStructInit
from ..nodes import SVar
from ..nodes import SVarDecl
from ..nodes import SWhile
from ..nodes import SWith
from ..types import S_BOOL
from ..types import S_VOID
from ..types import RefSType
from ..types import SemaTypeSystem
from ..types import SFuncSig
from ..types import StructSType
from ..types import VoidSType
from ..unions import SumTypeRegistry


##
# Destructor synthesizer (direct `__del__` / `__exit__`, composite structs, sum types, `@enum`s).


@dc.dataclass(frozen=True, slots=True)
class DtorEntry:
    fn_name: str
    sig: SFuncSig


class DestructorSynth:
    """Resolves or synthesizes destructors for all destructible affine structs, sums, and `@enum`s."""

    def __init__(
            self,
            *,
            types: SemaTypeSystem,
            sums: SumTypeRegistry,
            enums: EnumInstantiator | None = None,
    ) -> None:
        super().__init__()

        self._types = types
        self._sums = sums
        self._enums = enums

    def resolve_all(
            self,
            structs: tuple[SStruct, ...],
            functions: tuple[SFn, ...],
    ) -> tuple[dict[str, DtorEntry], tuple[SFn, ...]]:
        fn_by_name = {f.name: f for f in functions}
        dtors: dict[str, DtorEntry] = {}
        synth_fns: list[SFn] = []

        # 1. Direct `__del__` (preferred) or `__exit__` methods.
        for st in structs:
            for dunder in ('__del__', '__exit__'):
                cand = f'{st.name}__{dunder}'
                if cand in fn_by_name:
                    dtors[st.name] = DtorEntry(fn_name=cand, sig=fn_by_name[cand].sig)
                    break

        # 2. Fixed-point synthesis for composite `@struct`s, structural sum types, and `@enum`s.
        changed = True
        while changed:
            changed = False
            for st in structs:
                if st.name in dtors:
                    continue
                if not st.stype.affine and not st.stype.region:
                    continue

                if st.stype.is_sum:
                    sinst = self._sums.lookup_sum(st.name)
                    if sinst is None:
                        continue
                    aff_variants = [
                        (v, v.ty) for v in sinst.variants
                        if isinstance(v.ty, StructSType) and (v.ty.affine or v.ty.region)
                    ]
                    if not aff_variants or not all(vty.name in dtors for _, vty in aff_variants):
                        continue
                    synth = self._synth_sum_dtor(st.stype, [v for v, _ in aff_variants], dtors)
                    dtors[st.name] = DtorEntry(fn_name=synth.name, sig=synth.sig)
                    synth_fns.append(synth)
                    changed = True
                    continue

                if st.stype.is_enum and self._enums is not None:
                    einst = self._enums.lookup_enum(st.name)
                    if einst is None:
                        continue
                    aff_ev = [
                        v for v in einst.variants
                        if isinstance(v.payload_ty, StructSType) and (v.payload_ty.affine or v.payload_ty.region)
                    ]
                    if not aff_ev or not all(v.payload_ty.name in dtors for v in aff_ev):  # type: ignore[union-attr]
                        continue
                    synth = self._synth_enum_dtor(st.stype, aff_ev, dtors)
                    dtors[st.name] = DtorEntry(fn_name=synth.name, sig=synth.sig)
                    synth_fns.append(synth)
                    changed = True
                    continue

                # Composite struct: check if any field is affine and all affine fields are destructible.
                aff_fields = [
                    (f, f.ty) for f in st.fields
                    if isinstance(f.ty, StructSType) and (f.ty.affine or f.ty.region)
                ]
                if not aff_fields or not all(fty.name in dtors for _, fty in aff_fields):
                    continue
                synth = self._synth_struct_dtor(st, [f for f, _ in aff_fields], dtors)
                dtors[st.name] = DtorEntry(fn_name=synth.name, sig=synth.sig)
                synth_fns.append(synth)
                changed = True

        return dtors, tuple(synth_fns)

    def _synth_struct_dtor(
            self,
            st: SStruct,
            aff_fields: list[ta.Any],
            dtors: dict[str, DtorEntry],
    ) -> SFn:
        sp = SourceSpan('<synth>', 0, 0)
        self_ty = RefSType(st.stype, is_mut=True)
        self_var = SVar(ty=self_ty, span=sp, name='self')
        body: list[SStmt] = []

        # Destroy fields in strict reverse declaration order (C++ standard!).
        for f in reversed(aff_fields):
            fty = f.ty
            dtor = dtors[fty.name]
            fld = SField(ty=fty, span=sp, base=self_var, field=f.name, offset=f.offset, via_ptr=True)
            fld_addr = SAddrOf(ty=RefSType(fty, is_mut=True), span=sp, target=fld)
            body.append(SExprStmt(
                span=sp,
                expr=SCall(
                    ty=dtor.sig.ret,
                    span=sp,
                    callee_name=dtor.fn_name,
                    args=(fld_addr,),
                    callee_sig=dtor.sig,
                    is_extern=False,
                    is_method=True,
                ),
            ))

        return SFn(
            name=f'__llpy2_drop_{st.name}',
            params=(SParam(name='self', ty=self_ty),),
            ret_ty=S_VOID,
            body=tuple(body),
            span=sp,
            export=False,
            inline=True,
            is_method=True,
            mutates_self=True,
        )

    def _synth_sum_dtor(
            self,
            sum_ty: StructSType,
            aff_variants: list[ta.Any],
            dtors: dict[str, DtorEntry],
    ) -> SFn:
        sp = SourceSpan('<synth>', 0, 0)
        self_ty = RefSType(sum_ty, is_mut=True)
        self_var = SVar(ty=self_ty, span=sp, name='self')
        arms: list[SEnumMatchArm] = []

        for v in aff_variants:
            vty = v.ty
            dtor = dtors[vty.name]
            bname = f'_v{v.tag}'
            bty = RefSType(vty, is_mut=True)
            call = SExprStmt(
                span=sp,
                expr=SCall(
                    ty=dtor.sig.ret,
                    span=sp,
                    callee_name=dtor.fn_name,
                    args=(SVar(ty=bty, span=sp, name=bname),),
                    callee_sig=dtor.sig,
                    is_extern=False,
                    is_method=True,
                ),
            )
            arms.append(SEnumMatchArm(
                variant_name=bname,
                tag=v.tag,
                binding_name=bname,
                binding_ty=bty,
                payload_offset=v.payload_offset,
                body=(call,),
                by_ref=True,
            ))

        match_stmt = SEnumMatch(
            span=sp,
            subject=self_var,
            enum_ty=sum_ty,
            via_ptr=True,
            arms=tuple(arms),
            default_body=(),
        )
        return SFn(
            name=f'__llpy2_drop_{sum_ty.name}',
            params=(SParam(name='self', ty=self_ty),),
            ret_ty=S_VOID,
            body=(match_stmt,),
            span=sp,
            export=False,
            inline=True,
            is_method=True,
            mutates_self=True,
        )

    def _synth_enum_dtor(
            self,
            enum_ty: StructSType,
            aff_variants: list[ta.Any],
            dtors: dict[str, DtorEntry],
    ) -> SFn:
        sp = SourceSpan('<synth>', 0, 0)
        self_ty = RefSType(enum_ty, is_mut=True)
        self_var = SVar(ty=self_ty, span=sp, name='self')
        arms: list[SEnumMatchArm] = []

        for v in aff_variants:
            vty = v.payload_ty
            dtor = dtors[vty.name]
            bname = f'_v{v.tag}'
            bty = RefSType(vty, is_mut=True)
            call = SExprStmt(
                span=sp,
                expr=SCall(
                    ty=dtor.sig.ret,
                    span=sp,
                    callee_name=dtor.fn_name,
                    args=(SVar(ty=bty, span=sp, name=bname),),
                    callee_sig=dtor.sig,
                    is_extern=False,
                    is_method=True,
                ),
            )
            arms.append(SEnumMatchArm(
                variant_name=v.name,
                tag=v.tag,
                binding_name=bname,
                binding_ty=bty,
                payload_offset=v.payload_offset,
                body=(call,),
                by_ref=True,
            ))

        match_stmt = SEnumMatch(
            span=sp,
            subject=self_var,
            enum_ty=enum_ty,
            via_ptr=True,
            arms=tuple(arms),
            default_body=(),
        )
        return SFn(
            name=f'__llpy2_drop_{enum_ty.name}',
            params=(SParam(name='self', ty=self_ty),),
            ret_ty=S_VOID,
            body=(match_stmt,),
            span=sp,
            export=False,
            inline=True,
            is_method=True,
            mutates_self=True,
        )


##
# Unified LIFO scope-exit cleanup elaborator (`DropElaborator`).


@dc.dataclass(slots=True)
class _DropVarItem:
    var_name: str
    ty: StructSType
    dtor: DtorEntry
    flag_var: str | None
    always_drop: bool = False


@dc.dataclass(slots=True)
class _DeferCallItem:
    call: SExpr


@dc.dataclass(slots=True)
class _DeferStmtsItem:
    stmts: tuple[SStmt, ...]


_CleanupItem: ta.TypeAlias = _DropVarItem | _DeferCallItem | _DeferStmtsItem


@dc.dataclass(slots=True)
class _CleanupScope:
    label: str | None = None
    is_loop: bool = False
    items: list[_CleanupItem] = dc.field(default_factory=list)


@dc.dataclass(slots=True)
class _DropFnState:
    fn: SFn
    dtors: dict[str, DtorEntry]
    needs_flag: set[str]
    scopes: list[_CleanupScope]
    var_flags: dict[str, str]
    var_types: dict[str, StructSType]
    counter: int = 0

    def fresh(self, prefix: str) -> str:
        self.counter += 1
        return f'__{prefix}_{self.counter}'


def _expr_root_var(e: SExpr) -> str | None:
    if isinstance(e, SVar):
        return e.name
    if isinstance(e, (SField, SIndex)):
        return _expr_root_var(e.base)
    if isinstance(e, SDeref):
        return _expr_root_var(e.ptr)
    if isinstance(e, SAddrOf):
        return _expr_root_var(e.target)
    if isinstance(e, SMove):
        return _expr_root_var(e.target)
    return None


def _collect_moved_or_uninit_vars(fn: SFn) -> set[str]:
    """Identify affine locals that are ever moved, dropped, consumed, reassigned, or declared uninitialized."""

    flagged: set[str] = set()

    def _walk_e(e: SExpr | None) -> None:
        if e is None:
            return
        if isinstance(e, SMove):
            rv = _expr_root_var(e.target)
            if rv is not None:
                flagged.add(rv)
            _walk_e(e.target)
            return
        if isinstance(e, SCall):
            if e.is_method and e.consumes_self and e.args:
                rv = _expr_root_var(e.args[0])
                if rv is not None:
                    flagged.add(rv)
            for a in e.args:
                _walk_e(a)
            return
        for attr in ('args', 'operands', 'values'):
            seq = getattr(e, attr, None)
            if seq is not None:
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
            if isinstance(s, SVarDecl):
                if s.init is None:
                    flagged.add(s.name)
                _walk_e(s.init)
            elif isinstance(s, SDrop):
                flagged.add(s.var_name)
            elif isinstance(s, SAssign):
                if isinstance(s.target, SVar):
                    flagged.add(s.target.name)
                _walk_e(s.target)
                _walk_e(s.value)
            elif isinstance(s, SAugAssign):
                _walk_e(s.target)
                _walk_e(s.value)
            elif isinstance(s, SExprStmt):
                _walk_e(s.expr)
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
            elif isinstance(s, SMatch):
                _walk_e(s.subject)
                for c in s.cases:
                    _walk_e(c.guard)
                    _walk_s(c.body)
                if s.default_body is not None:
                    _walk_s(s.default_body)
            elif isinstance(s, SEnumMatch):
                _walk_e(s.subject)
                for a in s.arms:
                    _walk_e(a.guard)
                    _walk_s(a.body)
                if s.default_body is not None:
                    _walk_s(s.default_body)
            elif isinstance(s, SWith):
                for it in s.items:
                    _walk_e(it.guard_expr)
                _walk_s(s.body)
            elif isinstance(s, SBlock):
                _walk_s(s.body)
            elif isinstance(s, SDefer):
                _walk_e(s.call)
            elif isinstance(s, SDeferStmts):
                _walk_s(s.stmts)

    _walk_s(fn.body)
    return flagged


def _collect_moved_vars_in_expr(e: SExpr | None, out: list[str]) -> None:
    """Find variables moved via `SMove(...)` or `@consume` method calls inside `e`."""

    if e is None:
        return
    if isinstance(e, SMove):
        rv = _expr_root_var(e.target)
        if rv is not None and rv not in out:
            out.append(rv)
        _collect_moved_vars_in_expr(e.target, out)
        return
    if isinstance(e, SCall):
        for a in e.args:
            _collect_moved_vars_in_expr(a, out)
        if e.is_method and e.consumes_self and e.args:
            rv = _expr_root_var(e.args[0])
            if rv is not None and rv not in out:
                out.append(rv)
        return
    for attr in ('args', 'operands', 'values'):
        seq = getattr(e, attr, None)
        if seq is not None:
            for sub in seq:
                _collect_moved_vars_in_expr(sub, out)
    for attr in ('lhs', 'rhs', 'operand', 'cond', 'if_true', 'if_false', 'base', 'index', 'ptr', 'target', 'value', 'callee'):  # noqa: E501
        sub = getattr(e, attr, None)
        if isinstance(sub, SExpr):
            _collect_moved_vars_in_expr(sub, out)
    if isinstance(e, SStructInit):
        for fi in e.field_inits:
            _collect_moved_vars_in_expr(fi.value, out)


def _stmts_end_terminated(stmts: ta.Sequence[SStmt]) -> bool:
    if not stmts:
        return False
    last = stmts[-1]
    if isinstance(last, (SReturn, SBreak, SContinue, SBreakBlock)):
        return True
    if isinstance(last, SIf) and last.orelse:
        return _stmts_end_terminated(last.body) and _stmts_end_terminated(last.orelse)
    return False


class DropElaborator:
    """Elaborates automatic scope-exit drops, drop flags, `defer`, `with`, and `finally` in strict LIFO order."""

    def __init__(self, *, dtors: dict[str, DtorEntry]) -> None:
        super().__init__()

        self._dtors = dtors

    def elaborate_fn(self, fn: SFn) -> SFn:
        # Never re-elaborate synthesized drop helpers or `__del__` / `__exit__` methods (they drop fields manually).
        if fn.name.startswith('__llpy2_drop_') or fn.name.endswith(('____del__', '____exit__')):
            return fn

        needs_flag = _collect_moved_or_uninit_vars(fn)
        st = _DropFnState(
            fn=fn,
            dtors=self._dtors,
            needs_flag=needs_flag,
            scopes=[_CleanupScope()],
            var_flags={},
            var_types={},
        )

        # Register by-value affine parameters on the function's root cleanup scope.
        prelude: list[SStmt] = []
        for p in fn.params:
            if isinstance(p.ty, StructSType) and p.ty.name in self._dtors:
                flag: str | None = None
                if p.name in needs_flag:
                    flag = st.fresh(f'alive_{p.name}')
                    prelude.append(SVarDecl(span=fn.span, name=flag, ty=S_BOOL, init=SConst(S_BOOL, fn.span, True, cval=True)))  # noqa: E501
                    st.var_flags[p.name] = flag
                st.var_types[p.name] = p.ty
                st.scopes[0].items.append(_DropVarItem(
                    var_name=p.name,
                    ty=p.ty,
                    dtor=self._dtors[p.ty.name],
                    flag_var=flag,
                ))

        body = self._elab_stmts(fn.body, st)
        if not _stmts_end_terminated(body):
            body = (*body, *self._emit_unwind_down_to(0, st, fn.span))

        if prelude:
            body = (*prelude, *body)

        return dc.replace(fn, body=body)

    def _emit_drop_call(
            self,
            var_name: str,
            ty: StructSType,
            dtor: DtorEntry,
            flag_var: str | None,
            sp: SourceSpan,
    ) -> list[SStmt]:
        addr = SAddrOf(ty=RefSType(ty, is_mut=True), span=sp, target=SVar(ty=ty, span=sp, name=var_name))
        call_stmt = SExprStmt(
            span=sp,
            expr=SCall(
                ty=dtor.sig.ret,
                span=sp,
                callee_name=dtor.fn_name,
                args=(addr,),
                callee_sig=dtor.sig,
                is_extern=False,
                is_method=True,
            ),
        )
        if flag_var is None:
            return [call_stmt]

        clear_flag = SAssign(
            span=sp,
            target=SVar(ty=S_BOOL, span=sp, name=flag_var),
            value=SConst(ty=S_BOOL, span=sp, value=False, cval=False),
        )
        return [SIf(
            span=sp,
            cond=SVar(ty=S_BOOL, span=sp, name=flag_var),
            body=(clear_flag, call_stmt),
            orelse=(),
        )]

    def _emit_unwind_down_to(self, target_depth: int, st: _DropFnState, sp: SourceSpan) -> list[SStmt]:
        out: list[SStmt] = []
        for idx in range(len(st.scopes) - 1, target_depth - 1, -1):
            for item in reversed(st.scopes[idx].items):
                if isinstance(item, _DropVarItem):
                    flag = None if item.always_drop else item.flag_var
                    out.extend(self._emit_drop_call(item.var_name, item.ty, item.dtor, flag, sp))
                elif isinstance(item, _DeferCallItem):
                    out.append(SExprStmt(span=sp, expr=item.call))
                elif isinstance(item, _DeferStmtsItem):
                    out.extend(item.stmts)
        return out

    def _emit_clear_moved_flags(self, expr: SExpr | None, st: _DropFnState, sp: SourceSpan) -> list[SStmt]:
        moved: list[str] = []
        _collect_moved_vars_in_expr(expr, moved)
        out: list[SStmt] = []
        for vn in moved:
            if (fvar := st.var_flags.get(vn)) is not None:
                out.append(SAssign(
                    span=sp,
                    target=SVar(ty=S_BOOL, span=sp, name=fvar),
                    value=SConst(ty=S_BOOL, span=sp, value=False, cval=False),
                ))
        return out

    def _elab_stmts(self, stmts: tuple[SStmt, ...], st: _DropFnState) -> tuple[SStmt, ...]:
        out: list[SStmt] = []
        for s in stmts:
            out.extend(self._elab_stmt(s, st))
        return tuple(out)

    def _elab_stmt(self, s: SStmt, st: _DropFnState) -> list[SStmt]:
        if isinstance(s, SExprStmt):
            post_clear = self._emit_clear_moved_flags(s.expr, st, s.span)
            return [s, *post_clear]

        if isinstance(s, SVarDecl):
            out: list[SStmt] = [s]
            out.extend(self._emit_clear_moved_flags(s.init, st, s.span))

            if isinstance(s.ty, StructSType) and s.ty.name in self._dtors:
                dtor = self._dtors[s.ty.name]
                flag: str | None = None
                if s.name in st.needs_flag:
                    flag = st.fresh(f'alive_{s.name}')
                    init_alive = s.init is not None
                    out.append(SVarDecl(
                        span=s.span,
                        name=flag,
                        ty=S_BOOL,
                        init=SConst(ty=S_BOOL, span=s.span, value=init_alive, cval=init_alive),
                    ))
                    st.var_flags[s.name] = flag
                st.var_types[s.name] = s.ty
                st.scopes[-1].items.append(_DropVarItem(
                    var_name=s.name,
                    ty=s.ty,
                    dtor=dtor,
                    flag_var=flag,
                ))
            return out

        if isinstance(s, SAssign):
            if isinstance(s.target, SVar) and s.target.name in st.var_types:
                vname = s.target.name
                vty = st.var_types[vname]
                dtor = self._dtors[vty.name]
                fvar = st.var_flags.get(vname)

                # Evaluate RHS first (in case RHS reads/borrows old `v`), drop old `v`, then store new `v`!
                tmp = st.fresh('rhs')
                out = [
                    SVarDecl(span=s.span, name=tmp, ty=vty, init=s.value),
                    *self._emit_clear_moved_flags(s.value, st, s.span),
                    *self._emit_drop_call(vname, vty, dtor, fvar, s.span),
                    SAssign(span=s.span, target=s.target, value=SVar(ty=vty, span=s.span, name=tmp)),
                ]
                if fvar is not None:
                    out.append(SAssign(
                        span=s.span,
                        target=SVar(ty=S_BOOL, span=s.span, name=fvar),
                        value=SConst(ty=S_BOOL, span=s.span, value=True, cval=True),
                    ))
                return out

            post_clear = self._emit_clear_moved_flags(s.value, st, s.span)
            return [s, *post_clear]

        if isinstance(s, SAugAssign):
            return [s, *self._emit_clear_moved_flags(s.value, st, s.span)]

        if isinstance(s, SDrop):
            if s.var_name in st.var_types:
                vty = st.var_types[s.var_name]
                dtor = self._dtors[vty.name]
                fvar = st.var_flags.get(s.var_name)
                return self._emit_drop_call(s.var_name, vty, dtor, fvar, s.span)
            return [s]

        if isinstance(s, SDefer):
            return self._elab_defer(s, st)

        if isinstance(s, SDeferStmts):
            # Lower any inner drops inside the `finally` statements in a fresh isolated scope.
            st.scopes.append(_CleanupScope())
            try:
                fin_body = self._elab_stmts(s.stmts, st)
                if not _stmts_end_terminated(fin_body):
                    fin_body = (*fin_body, *self._emit_unwind_down_to(len(st.scopes) - 1, st, s.span))
            finally:
                st.scopes.pop()
            st.scopes[-1].items.append(_DeferStmtsItem(stmts=fin_body))
            return []

        if isinstance(s, SWith):
            return self._elab_with(s, st)

        if isinstance(s, SReturn):
            has_cleanups = any(sc.items for sc in st.scopes)
            if not has_cleanups:
                return [s]

            if s.value is None or isinstance(st.fn.ret_ty, VoidSType):
                out = []
                if s.value is not None:
                    out.append(SExprStmt(span=s.span, expr=s.value))
                    out.extend(self._emit_clear_moved_flags(s.value, st, s.span))
                out.extend(self._emit_unwind_down_to(0, st, s.span))
                out.append(SReturn(span=s.span, value=None))
                return out

            ret_tmp = st.fresh('ret')
            out = [
                SVarDecl(span=s.span, name=ret_tmp, ty=st.fn.ret_ty, init=s.value),
                *self._emit_clear_moved_flags(s.value, st, s.span),
                *self._emit_unwind_down_to(0, st, s.span),
                SReturn(span=s.span, value=SVar(ty=st.fn.ret_ty, span=s.span, name=ret_tmp)),
            ]
            return out

        if isinstance(s, (SBreak, SContinue)):
            loop_idx = self._find_innermost_loop_scope(st)
            if loop_idx is None:
                return [s]
            unwind = self._emit_unwind_down_to(loop_idx, st, s.span)
            return [*unwind, s]

        if isinstance(s, SBreakBlock):
            blk_idx = self._find_block_scope(st, s.label)
            if blk_idx is None:
                return [s]
            unwind = self._emit_unwind_down_to(blk_idx, st, s.span)
            return [*unwind, s]

        if isinstance(s, SBlock):
            st.scopes.append(_CleanupScope(label=s.label))
            saved_flags = dict(st.var_flags)
            saved_types = dict(st.var_types)
            try:
                body = self._elab_stmts(s.body, st)
                if not _stmts_end_terminated(body):
                    body = (*body, *self._emit_unwind_down_to(len(st.scopes) - 1, st, s.span))
            finally:
                st.scopes.pop()
                st.var_flags = saved_flags
                st.var_types = saved_types
            return [dc.replace(s, body=body)]

        if isinstance(s, SIf):
            cond_clear = self._emit_clear_moved_flags(s.cond, st, s.span)
            body = self._elab_branch_stmts(s.body, st, s.span)
            orelse = self._elab_branch_stmts(s.orelse, st, s.span) if s.orelse else ()
            return [*cond_clear, dc.replace(s, body=body, orelse=orelse)]

        if isinstance(s, SWhile):
            st.scopes.append(_CleanupScope(is_loop=True))
            saved_flags = dict(st.var_flags)
            saved_types = dict(st.var_types)
            try:
                body = self._elab_stmts(s.body, st)
                if not _stmts_end_terminated(body):
                    body = (*body, *self._emit_unwind_down_to(len(st.scopes) - 1, st, s.span))
            finally:
                st.scopes.pop()
                st.var_flags = saved_flags
                st.var_types = saved_types
            return [dc.replace(s, body=body)]

        if isinstance(s, SForRange):
            st.scopes.append(_CleanupScope(is_loop=True))
            saved_flags = dict(st.var_flags)
            saved_types = dict(st.var_types)
            try:
                body = self._elab_stmts(s.body, st)
                if not _stmts_end_terminated(body):
                    body = (*body, *self._emit_unwind_down_to(len(st.scopes) - 1, st, s.span))
            finally:
                st.scopes.pop()
                st.var_flags = saved_flags
                st.var_types = saved_types
            return [dc.replace(s, body=body)]

        if isinstance(s, SMatch):
            cases = tuple(
                dc.replace(c, body=self._elab_branch_stmts(c.body, st, s.span))
                for c in s.cases
            )
            def_body = self._elab_branch_stmts(s.default_body, st, s.span) if s.default_body is not None else None
            return [dc.replace(s, cases=cases, default_body=def_body)]

        if isinstance(s, SEnumMatch):
            subj_clear = self._emit_clear_moved_flags(s.subject, st, s.span)
            new_arms: list[SEnumMatchArm] = []
            for arm in s.arms:
                st.scopes.append(_CleanupScope())
                saved_flags = dict(st.var_flags)
                saved_types = dict(st.var_types)
                arm_prelude: list[SStmt] = []
                try:
                    if (
                        not s.via_ptr and
                        not arm.by_ref and
                        arm.binding_name is not None and
                        isinstance(arm.binding_ty, StructSType) and
                        arm.binding_ty.name in self._dtors
                    ):
                        arm_flag: str | None = None
                        if arm.binding_name in st.needs_flag:
                            arm_flag = st.fresh(f'alive_{arm.binding_name}')
                            arm_prelude.append(SVarDecl(
                                span=s.span,
                                name=arm_flag,
                                ty=S_BOOL,
                                init=SConst(S_BOOL, s.span, True, cval=True),
                            ))
                            st.var_flags[arm.binding_name] = arm_flag
                        st.var_types[arm.binding_name] = arm.binding_ty
                        st.scopes[-1].items.append(_DropVarItem(
                            var_name=arm.binding_name,
                            ty=arm.binding_ty,
                            dtor=self._dtors[arm.binding_ty.name],
                            flag_var=arm_flag,
                        ))
                    ab = self._elab_stmts(arm.body, st)
                    if not _stmts_end_terminated(ab):
                        ab = (*ab, *self._emit_unwind_down_to(len(st.scopes) - 1, st, s.span))
                    if arm_prelude:
                        ab = (*arm_prelude, *ab)
                finally:
                    st.scopes.pop()
                    st.var_flags = saved_flags
                    st.var_types = saved_types
                new_arms.append(dc.replace(arm, body=ab))

            def_body = self._elab_branch_stmts(s.default_body, st, s.span) if s.default_body is not None else None
            # Note: clear subject flag AFTER subject tag+payload extraction. Because subject was moved BEFORE arms run,
            # clearing subject's flag right before `SEnumMatch` only touches `__alive_subj` (not the subject bytes)
            # and guarantees `subj` will not be double-dropped if an arm returns early.
            return [*subj_clear, dc.replace(s, arms=tuple(new_arms), default_body=def_body)]

        return [s]

    def _elab_branch_stmts(self, stmts: tuple[SStmt, ...], st: _DropFnState, sp: SourceSpan) -> tuple[SStmt, ...]:
        if not stmts:
            return ()
        st.scopes.append(_CleanupScope())
        saved_flags = dict(st.var_flags)
        saved_types = dict(st.var_types)
        try:
            body = self._elab_stmts(stmts, st)
            if not _stmts_end_terminated(body):
                body = (*body, *self._emit_unwind_down_to(len(st.scopes) - 1, st, sp))
        finally:
            st.scopes.pop()
            st.var_flags = saved_flags
            st.var_types = saved_types
        return body

    def _elab_defer(self, s: SDefer, st: _DropFnState) -> list[SStmt]:
        """Evaluate `defer(fn, *args)` arguments eagerly at the defer site and push the call onto the LIFO stack."""

        call = s.call
        setup: list[SStmt] = []

        if isinstance(call, SCall):
            captured_args: list[SExpr] = []
            for a in call.args:
                if isinstance(a, SConst):
                    captured_args.append(a)
                else:
                    tmp = st.fresh('defarg')
                    setup.append(SVarDecl(span=s.span, name=tmp, ty=a.ty, init=a))
                    captured_args.append(SVar(ty=a.ty, span=s.span, name=tmp))
            st.scopes[-1].items.append(_DeferCallItem(call=dc.replace(call, args=tuple(captured_args))))
            return setup

        if isinstance(call, SIndirectCall):
            ctmp = st.fresh('defcallee')
            setup.append(SVarDecl(span=s.span, name=ctmp, ty=call.callee.ty, init=call.callee))
            captured_args = []
            for a in call.args:
                if isinstance(a, SConst):
                    captured_args.append(a)
                else:
                    tmp = st.fresh('defarg')
                    setup.append(SVarDecl(span=s.span, name=tmp, ty=a.ty, init=a))
                    captured_args.append(SVar(ty=a.ty, span=s.span, name=tmp))
            st.scopes[-1].items.append(_DeferCallItem(
                call=dc.replace(
                    call,
                    callee=SVar(ty=call.callee.ty, span=s.span, name=ctmp),
                    args=tuple(captured_args),
                ),
            ))
            return setup

        st.scopes[-1].items.append(_DeferCallItem(call=call))
        return setup

    def _elab_with(self, s: SWith, st: _DropFnState) -> list[SStmt]:
        """Lower `with expr as var:` onto the unified LIFO cleanup stack so `defer`, `raise`, and auto-drop compose."""

        blk_lbl = st.fresh('with')
        st.scopes.append(_CleanupScope(label=blk_lbl))
        saved_flags = dict(st.var_flags)
        saved_types = dict(st.var_types)
        blk_stmts: list[SStmt] = []

        try:
            for it in s.items:
                gname = st.fresh('wg')
                blk_stmts.append(SVarDecl(span=s.span, name=gname, ty=it.guard_ty, init=it.guard_expr))
                blk_stmts.extend(self._emit_clear_moved_flags(it.guard_expr, st, s.span))

                g_addr = SAddrOf(
                    ty=RefSType(it.guard_ty, is_mut=True),
                    span=s.span,
                    target=SVar(ty=it.guard_ty, span=s.span, name=gname),
                )

                if it.enter_fn is not None and it.enter_sig is not None:
                    blk_stmts.append(SExprStmt(
                        span=s.span,
                        expr=SCall(
                            ty=it.enter_sig.ret,
                            span=s.span,
                            callee_name=it.enter_fn,
                            args=(g_addr,),
                            callee_sig=it.enter_sig,
                            is_extern=False,
                            is_method=True,
                        ),
                    ))

                if it.var_name is not None and it.var_ty is not None:
                    blk_stmts.append(SVarDecl(span=s.span, name=it.var_name, ty=it.var_ty, init=g_addr))

                if it.exit_fn is not None and it.exit_sig is not None:
                    st.scopes[-1].items.append(_DropVarItem(
                        var_name=gname,
                        ty=it.guard_ty,
                        dtor=DtorEntry(fn_name=it.exit_fn, sig=it.exit_sig),
                        flag_var=None,
                        always_drop=True,
                    ))

            body = self._elab_stmts(s.body, st)
            blk_stmts.extend(body)
            if not _stmts_end_terminated(blk_stmts):
                blk_stmts.extend(self._emit_unwind_down_to(len(st.scopes) - 1, st, s.span))
        finally:
            st.scopes.pop()
            st.var_flags = saved_flags
            st.var_types = saved_types

        return [SBlock(span=s.span, label=blk_lbl, body=tuple(blk_stmts))]

    def _find_innermost_loop_scope(self, st: _DropFnState) -> int | None:
        for idx in range(len(st.scopes) - 1, -1, -1):
            if st.scopes[idx].is_loop:
                return idx
        return None

    def _find_block_scope(self, st: _DropFnState, label: str) -> int | None:
        for idx in range(len(st.scopes) - 1, -1, -1):
            if st.scopes[idx].label == label:
                return idx
        return None
