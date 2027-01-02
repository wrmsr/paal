"""
Static Ownership, Affine Move, NLL Borrow Exclusivity, and Lexical Region/Lifetime Checker (`OwnershipChecker`).

Operates directly on the typed semantic IR (`SModule` / `SFn`) BEFORE any backend emits code, composing
`OwnershipRules`, `ExprOwnershipChecker`, and backward NLL liveness analysis (`liveness.py`).
"""
from paal.utils import dataclasses as dc

from ...errors import OwnershipError
from ...errors import RegionError
from ..nodes import SAssign
from ..nodes import SAugAssign
from ..nodes import SBreak
from ..nodes import SContinue
from ..nodes import SDrop
from ..nodes import SEnumMatch
from ..nodes import SExprStmt
from ..nodes import SFn
from ..nodes import SForRange
from ..nodes import SGlobalRef
from ..nodes import SIf
from ..nodes import SMatch
from ..nodes import SModule
from ..nodes import SMove
from ..nodes import SReturn
from ..nodes import SStmt
from ..nodes import SVar
from ..nodes import SVarDecl
from ..nodes import SWhile
from ..nodes import SWith
from ..types import PtrSType
from ..types import SType
from ..types import is_region_st
from .exprs import ExprOwnershipChecker
from .liveness import compute_live_after
from .liveness import expr_reads
from .liveness import stmts_live_in
from .rules import OwnershipRules
from .state import MoveKind
from .state import MoveState
from .state import Origin
from .state import VarInfo
from .state import clone_env
from .state import join_envs


##


@dc.dataclass(frozen=True, slots=True)
class _FnCheckCtx:
    fn_name: str
    ret_ty: SType
    rules: OwnershipRules
    exprs: ExprOwnershipChecker


class OwnershipChecker:
    """Verifies affine ownership, NLL borrow exclusivity, and lexical region lifetimes on an `SModule`."""

    def __init__(self, *, strict_raw_ptrs: bool = False) -> None:
        super().__init__()

        self._strict_raw_ptrs = strict_raw_ptrs

    def check_module(self, mod: SModule) -> None:
        struct_fields = {
            st.name: tuple(f.ty for f in st.fields)
            for st in mod.structs
        }
        rules = OwnershipRules(strict_raw_ptrs=self._strict_raw_ptrs, struct_fields=struct_fields)
        exprs = ExprOwnershipChecker(rules=rules)

        for fn in mod.functions:
            self.check_function(fn, rules=rules, exprs=exprs)

    def check_function(
            self,
            fn: SFn,
            *,
            rules: OwnershipRules | None = None,
            exprs: ExprOwnershipChecker | None = None,
    ) -> None:
        eff_rules = rules if rules is not None else OwnershipRules(strict_raw_ptrs=self._strict_raw_ptrs)
        eff_exprs = exprs if exprs is not None else ExprOwnershipChecker(rules=eff_rules)
        ctx = _FnCheckCtx(fn_name=fn.name, ret_ty=fn.ret_ty, rules=eff_rules, exprs=eff_exprs)

        env: dict[str, VarInfo] = {}
        for p in fn.params:
            aff = eff_rules.is_affine(p.ty)
            bc = eff_rules.is_borrow_carrying(p.ty)
            reg = is_region_st(p.ty)
            tracks_orig = bc or reg or isinstance(p.ty, PtrSType)
            origins = frozenset((Origin(p.name, 0, is_region=reg),)) if tracks_orig else frozenset()
            env[p.name] = VarInfo(
                name=p.name,
                ty=p.ty,
                depth=0,
                is_affine=aff,
                is_borrow_carrying=bc,
                is_region=reg,
                origins=origins,
            )

        res_env, terminated = self._check_stmts(
            ctx,
            fn.body,
            env,
            depth=1,
            live_out=frozenset(),
            loop_break_live=frozenset(),
            loop_cont_live=frozenset(),
            break_envs=None,
            cont_envs=None,
            min_exit_depth=0,
        )
        if not terminated:
            eff_rules.check_no_leaks(res_env, min_depth=0, span=fn.span, fn_name=fn.name)

    def _check_stmts(
            self,
            ctx: _FnCheckCtx,
            stmts: tuple[SStmt, ...],
            env: dict[str, VarInfo],
            *,
            depth: int,
            live_out: frozenset[str],
            loop_break_live: frozenset[str],
            loop_cont_live: frozenset[str],
            break_envs: list[dict[str, VarInfo]] | None,
            cont_envs: list[dict[str, VarInfo]] | None,
            min_exit_depth: int,
    ) -> tuple[dict[str, VarInfo], bool]:
        live_afters = compute_live_after(stmts, live_out, loop_break_live, loop_cont_live)
        cur = clone_env(env)

        for idx, stmt in enumerate(stmts):
            cur, term = self._check_stmt(
                ctx,
                stmt,
                cur,
                depth=depth,
                live_after=live_afters[idx],
                loop_break_live=loop_break_live,
                loop_cont_live=loop_cont_live,
                break_envs=break_envs,
                cont_envs=cont_envs,
                min_exit_depth=min_exit_depth,
            )
            if term:
                return cur, True

        return cur, False

    def _check_stmt(
            self,
            ctx: _FnCheckCtx,
            stmt: SStmt,
            env: dict[str, VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
            loop_break_live: frozenset[str],
            loop_cont_live: frozenset[str],
            break_envs: list[dict[str, VarInfo]] | None,
            cont_envs: list[dict[str, VarInfo]] | None,
            min_exit_depth: int,
    ) -> tuple[dict[str, VarInfo], bool]:
        rules = ctx.rules
        exprs = ctx.exprs

        if isinstance(stmt, SExprStmt):
            exprs.check_expr(stmt.expr, env, ctx.fn_name, live_after=live_after)
            return env, False

        if isinstance(stmt, SVarDecl):
            return self._check_var_decl(ctx, stmt, env, depth=depth, live_after=live_after)

        if isinstance(stmt, SAssign):
            return self._check_assign(ctx, stmt, env, live_after=live_after)

        if isinstance(stmt, SAugAssign):
            exprs.check_expr(stmt.value, env, ctx.fn_name, live_after=live_after)
            exprs.check_lval_write(stmt.target, env, ctx.fn_name, live_after=live_after, span=stmt.span)
            return env, False

        if isinstance(stmt, SDrop):
            info = env.get(stmt.var_name)
            if info is not None:
                rules.ensure_live(info, stmt.span, ctx.fn_name, action='drop')
                rules.check_not_borrowed(
                    info.name,
                    env,
                    live_after,
                    stmt.span,
                    ctx.fn_name,
                    action='drop',
                    is_destroy=True,
                )
                info.move = MoveState(MoveKind.MOVED, span=stmt.span, reason='dropped')
            return env, False

        if isinstance(stmt, SReturn):
            return self._check_return(ctx, stmt, env)

        if isinstance(stmt, SBreak):
            rules.check_no_leaks(env, min_depth=min_exit_depth, span=stmt.span, fn_name=ctx.fn_name)
            if break_envs is not None:
                break_envs.append(clone_env(env))
            return env, True

        if isinstance(stmt, SContinue):
            rules.check_no_leaks(env, min_depth=min_exit_depth, span=stmt.span, fn_name=ctx.fn_name)
            if cont_envs is not None:
                cont_envs.append(clone_env(env))
            return env, True

        if isinstance(stmt, SIf):
            return self._check_if(
                ctx,
                stmt,
                env,
                depth=depth,
                live_after=live_after,
                loop_break_live=loop_break_live,
                loop_cont_live=loop_cont_live,
                break_envs=break_envs,
                cont_envs=cont_envs,
                min_exit_depth=min_exit_depth,
            )

        if isinstance(stmt, (SWhile, SForRange)):
            return self._check_loop(ctx, stmt, env, depth=depth, live_after=live_after)

        if isinstance(stmt, SMatch):
            return self._check_match(
                ctx,
                stmt,
                env,
                depth=depth,
                live_after=live_after,
                loop_break_live=loop_break_live,
                loop_cont_live=loop_cont_live,
                break_envs=break_envs,
                cont_envs=cont_envs,
                min_exit_depth=min_exit_depth,
            )

        if isinstance(stmt, SEnumMatch):
            return self._check_enum_match(
                ctx,
                stmt,
                env,
                depth=depth,
                live_after=live_after,
                loop_break_live=loop_break_live,
                loop_cont_live=loop_cont_live,
                break_envs=break_envs,
                cont_envs=cont_envs,
                min_exit_depth=min_exit_depth,
            )

        if isinstance(stmt, SWith):
            return self._check_with(
                ctx,
                stmt,
                env,
                depth=depth,
                live_after=live_after,
                loop_break_live=loop_break_live,
                loop_cont_live=loop_cont_live,
                break_envs=break_envs,
                cont_envs=cont_envs,
            )

        return env, False

    def _check_var_decl(
            self,
            ctx: _FnCheckCtx,
            stmt: SVarDecl,
            env: dict[str, VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
    ) -> tuple[dict[str, VarInfo], bool]:
        origins: frozenset[Origin] = frozenset()
        if stmt.init is not None:
            origins = ctx.exprs.check_expr(
                stmt.init,
                env,
                ctx.fn_name,
                live_after=live_after,
                expect_move=ctx.rules.is_affine(stmt.ty),
            )
            if ctx.rules.is_borrow_carrying(stmt.ty):
                ctx.rules.check_region_fit(origins, depth, stmt.name, stmt.span, ctx.fn_name)

        aff = ctx.rules.is_affine(stmt.ty)
        bc = ctx.rules.is_borrow_carrying(stmt.ty)
        reg = is_region_st(stmt.ty)
        tracks_orig = bc or isinstance(stmt.ty, PtrSType)
        env[stmt.name] = VarInfo(
            name=stmt.name,
            ty=stmt.ty,
            depth=depth,
            is_affine=aff,
            is_borrow_carrying=bc,
            is_region=reg,
            origins=origins if tracks_orig else frozenset(),
        )
        return env, False

    def _check_assign(
            self,
            ctx: _FnCheckCtx,
            stmt: SAssign,
            env: dict[str, VarInfo],
            *,
            live_after: frozenset[str],
    ) -> tuple[dict[str, VarInfo], bool]:
        val_origins = ctx.exprs.check_expr(
            stmt.value,
            env,
            ctx.fn_name,
            live_after=live_after,
            expect_move=ctx.rules.is_affine(stmt.target.ty),
        )

        if isinstance(stmt.target, SVar):
            info = env.get(stmt.target.name)
            if info is not None:
                if info.is_affine and not info.managed_with and info.move.kind is not MoveKind.MOVED:
                    raise OwnershipError(
                        f'{ctx.rules.loc(ctx.fn_name, stmt.span)}: cannot overwrite unconsumed affine variable '
                        f'{info.name!r} without moving or dropping it first',
                    )

                ctx.rules.check_not_borrowed(info.name, env, live_after, stmt.span, ctx.fn_name, action='mutate')
                if info.is_borrow_carrying:
                    ctx.rules.check_region_fit(val_origins, info.depth, info.name, stmt.span, ctx.fn_name)
                    info.origins = val_origins
                elif isinstance(info.ty, PtrSType):
                    info.origins = val_origins

                info.move = MoveState(MoveKind.LIVE)

        elif isinstance(stmt.target, SGlobalRef):
            if ctx.rules.is_borrow_carrying(stmt.target.ty):
                ctx.rules.check_region_fit(val_origins, 0, stmt.target.name, stmt.span, ctx.fn_name)

        else:
            ctx.exprs.check_lval_write(stmt.target, env, ctx.fn_name, live_after=live_after, span=stmt.span)
            if ctx.rules.is_borrow_carrying(stmt.target.ty):
                owner_depth = ctx.rules.lval_owner_depth(stmt.target, env)
                ctx.rules.check_region_fit(val_origins, owner_depth, '<field>', stmt.span, ctx.fn_name)

        return env, False

    def _check_return(
            self,
            ctx: _FnCheckCtx,
            stmt: SReturn,
            env: dict[str, VarInfo],
    ) -> tuple[dict[str, VarInfo], bool]:
        if stmt.value is not None:
            ret_origins = ctx.exprs.check_expr(
                stmt.value,
                env,
                ctx.fn_name,
                live_after=frozenset(),
                expect_move=ctx.rules.is_affine(ctx.ret_ty),
            )
            if ctx.rules.is_borrow_carrying(ctx.ret_ty):
                for o in ret_origins:
                    if o.depth >= 1:
                        raise RegionError(
                            f'{ctx.rules.loc(ctx.fn_name, stmt.span)}: cannot return borrowed value referencing '
                            f'local/region {o.var!r} (scope depth {o.depth})',
                        )

        ctx.rules.check_no_leaks(env, min_depth=0, span=stmt.span, fn_name=ctx.fn_name)
        return env, True

    def _check_if(
            self,
            ctx: _FnCheckCtx,
            stmt: SIf,
            env: dict[str, VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
            loop_break_live: frozenset[str],
            loop_cont_live: frozenset[str],
            break_envs: list[dict[str, VarInfo]] | None,
            cont_envs: list[dict[str, VarInfo]] | None,
            min_exit_depth: int,
    ) -> tuple[dict[str, VarInfo], bool]:
        ctx.exprs.check_expr(stmt.cond, env, ctx.fn_name, live_after=live_after)
        t_env, t_term = self._check_stmts(
            ctx,
            stmt.body,
            env,
            depth=depth,
            live_out=live_after,
            loop_break_live=loop_break_live,
            loop_cont_live=loop_cont_live,
            break_envs=break_envs,
            cont_envs=cont_envs,
            min_exit_depth=min_exit_depth,
        )
        f_env, f_term = self._check_stmts(
            ctx,
            stmt.orelse,
            env,
            depth=depth,
            live_out=live_after,
            loop_break_live=loop_break_live,
            loop_cont_live=loop_cont_live,
            break_envs=break_envs,
            cont_envs=cont_envs,
            min_exit_depth=min_exit_depth,
        )

        if t_term and f_term:
            return env, True

        if t_term:
            return f_env, False

        if f_term:
            return t_env, False

        return join_envs([t_env, f_env]), False

    def _check_match(
            self,
            ctx: _FnCheckCtx,
            stmt: SMatch,
            env: dict[str, VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
            loop_break_live: frozenset[str],
            loop_cont_live: frozenset[str],
            break_envs: list[dict[str, VarInfo]] | None,
            cont_envs: list[dict[str, VarInfo]] | None,
            min_exit_depth: int,
    ) -> tuple[dict[str, VarInfo], bool]:
        ctx.exprs.check_expr(stmt.subject, env, ctx.fn_name, live_after=live_after)
        out_envs: list[dict[str, VarInfo]] = []

        for c in stmt.cases:
            c_env, c_term = self._check_stmts(
                ctx,
                c.body,
                env,
                depth=depth,
                live_out=live_after,
                loop_break_live=loop_break_live,
                loop_cont_live=loop_cont_live,
                break_envs=break_envs,
                cont_envs=cont_envs,
                min_exit_depth=min_exit_depth,
            )
            if not c_term:
                out_envs.append(c_env)

        if stmt.default_body is not None:
            d_env, d_term = self._check_stmts(
                ctx,
                stmt.default_body,
                env,
                depth=depth,
                live_out=live_after,
                loop_break_live=loop_break_live,
                loop_cont_live=loop_cont_live,
                break_envs=break_envs,
                cont_envs=cont_envs,
                min_exit_depth=min_exit_depth,
            )
            if not d_term:
                out_envs.append(d_env)
        else:
            out_envs.append(clone_env(env))

        if not out_envs:
            return env, True

        return join_envs(out_envs), False

    def _check_enum_match(
            self,
            ctx: _FnCheckCtx,
            stmt: SEnumMatch,
            env: dict[str, VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
            loop_break_live: frozenset[str],
            loop_cont_live: frozenset[str],
            break_envs: list[dict[str, VarInfo]] | None,
            cont_envs: list[dict[str, VarInfo]] | None,
            min_exit_depth: int,
    ) -> tuple[dict[str, VarInfo], bool]:
        binds_affine_payload = (
            not stmt.via_ptr and
            any(
                arm.binding_name is not None and
                arm.binding_ty is not None and
                ctx.rules.is_affine(arm.binding_ty)
                for arm in stmt.arms
            )
        )

        if (
            binds_affine_payload and
            ctx.rules.is_affine(stmt.enum_ty) and
            isinstance(stmt.subject, SVar)
        ):
            raise OwnershipError(
                f'{ctx.rules.loc(ctx.fn_name, stmt.span)}: extracting affine payload from {stmt.subject.name!r} '
                f'requires explicit `match move({stmt.subject.name}):`',
            )

        subj_origins = ctx.exprs.check_expr(
            stmt.subject,
            env,
            ctx.fn_name,
            live_after=live_after,
            expect_move=binds_affine_payload and isinstance(stmt.subject, SMove),
        )

        out_envs: list[dict[str, VarInfo]] = []
        arm_depth = depth + 1

        for arm in stmt.arms:
            arm_env = clone_env(env)
            prev_binding: VarInfo | None = None

            if arm.binding_name is not None and arm.binding_ty is not None:
                prev_binding = arm_env.get(arm.binding_name)
                b_aff = (not stmt.via_ptr) and ctx.rules.is_affine(arm.binding_ty)
                b_bc = ctx.rules.is_borrow_carrying(arm.binding_ty)
                b_reg = is_region_st(arm.binding_ty)
                arm_env[arm.binding_name] = VarInfo(
                    name=arm.binding_name,
                    ty=arm.binding_ty,
                    depth=arm_depth,
                    is_affine=b_aff,
                    is_borrow_carrying=b_bc,
                    is_region=b_reg,
                    origins=subj_origins if (b_bc or isinstance(arm.binding_ty, PtrSType)) else frozenset(),
                )

            c_env, c_term = self._check_stmts(
                ctx,
                arm.body,
                arm_env,
                depth=arm_depth,
                live_out=live_after,
                loop_break_live=loop_break_live,
                loop_cont_live=loop_cont_live,
                break_envs=break_envs,
                cont_envs=cont_envs,
                min_exit_depth=min_exit_depth,
            )

            if not c_term:
                ctx.rules.check_no_leaks(c_env, min_depth=arm_depth, span=stmt.span, fn_name=ctx.fn_name)
                if arm.binding_name is not None:
                    if prev_binding is not None:
                        c_env[arm.binding_name] = prev_binding.copy()
                    else:
                        c_env.pop(arm.binding_name, None)
                out_envs.append(c_env)

        if stmt.default_body is not None:
            d_env, d_term = self._check_stmts(
                ctx,
                stmt.default_body,
                env,
                depth=depth,
                live_out=live_after,
                loop_break_live=loop_break_live,
                loop_cont_live=loop_cont_live,
                break_envs=break_envs,
                cont_envs=cont_envs,
                min_exit_depth=min_exit_depth,
            )
            if not d_term:
                out_envs.append(d_env)

        if not out_envs:
            return env, True

        return join_envs(out_envs), False

    def _check_loop(
            self,
            ctx: _FnCheckCtx,
            stmt: SWhile | SForRange,
            env: dict[str, VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
    ) -> tuple[dict[str, VarInfo], bool]:
        pre_env = clone_env(env)
        if isinstance(stmt, SWhile):
            ctx.exprs.check_expr(stmt.cond, pre_env, ctx.fn_name, live_after=live_after)
            body = stmt.body
            hdr_reads: set[str] = set()
            expr_reads(stmt.cond, hdr_reads)
        else:
            ctx.exprs.check_expr(stmt.start, pre_env, ctx.fn_name, live_after=live_after)
            ctx.exprs.check_expr(stmt.stop, pre_env, ctx.fn_name, live_after=live_after)
            ctx.exprs.check_expr(stmt.step, pre_env, ctx.fn_name, live_after=live_after)
            if stmt.var_is_new:
                pre_env[stmt.var_name] = VarInfo(
                    name=stmt.var_name,
                    ty=stmt.var_ty,
                    depth=depth,
                    is_affine=False,
                    is_borrow_carrying=False,
                    is_region=False,
                )
            body = stmt.body
            hdr_reads = set()
            expr_reads(stmt.stop, hdr_reads)
            expr_reads(stmt.step, hdr_reads)

        loop_head_live = frozenset(live_after | hdr_reads)
        for _ in range(2):
            b_in = stmts_live_in(body, loop_head_live, live_after, loop_head_live)
            loop_head_live = frozenset(loop_head_live | b_in)

        break_envs: list[dict[str, VarInfo]] = []
        cont_envs: list[dict[str, VarInfo]] = []

        body_out, body_term = self._check_stmts(
            ctx,
            body,
            pre_env,
            depth=depth,
            live_out=loop_head_live,
            loop_break_live=live_after,
            loop_cont_live=loop_head_live,
            break_envs=break_envs,
            cont_envs=cont_envs,
            min_exit_depth=depth + 1,
        )

        back_envs = list(cont_envs)
        if not body_term:
            back_envs.append(body_out)

        for b_env in back_envs:
            for name, pre_info in pre_env.items():
                if not pre_info.is_affine or pre_info.move.kind is not MoveKind.LIVE:
                    continue
                post_info = b_env.get(name)
                if post_info is not None and post_info.move.kind is not MoveKind.LIVE:
                    raise OwnershipError(
                        f'{ctx.rules.loc(ctx.fn_name, post_info.move.span or stmt.span)}: cannot move/consume outer '
                        f'affine variable {name!r} inside a loop without re-initializing it',
                    )

        exit_envs = [pre_env, *break_envs]
        if not body_term:
            exit_envs.append(body_out)
        return join_envs(exit_envs), False

    def _check_with(
            self,
            ctx: _FnCheckCtx,
            stmt: SWith,
            env: dict[str, VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
            loop_break_live: frozenset[str],
            loop_cont_live: frozenset[str],
            break_envs: list[dict[str, VarInfo]] | None,
            cont_envs: list[dict[str, VarInfo]] | None,
    ) -> tuple[dict[str, VarInfo], bool]:
        inner_depth = depth + 1
        inner_env = clone_env(env)
        added_vars: list[str] = []

        for item in stmt.items:
            ctx.exprs.check_expr(
                item.guard_expr,
                inner_env,
                ctx.fn_name,
                live_after=live_after,
                expect_move=ctx.rules.is_affine(item.guard_ty),
            )
            if item.var_name is not None and item.var_ty is not None:
                reg = is_region_st(item.guard_ty)
                aff = ctx.rules.is_affine(item.guard_ty)
                inner_env[item.var_name] = VarInfo(
                    name=item.var_name,
                    ty=item.var_ty,
                    depth=inner_depth,
                    is_affine=aff,
                    is_borrow_carrying=False,
                    is_region=reg,
                    managed_with=True,
                    origins=frozenset((Origin(item.var_name, inner_depth, is_region=reg),)),
                )
                added_vars.append(item.var_name)

        body_out, body_term = self._check_stmts(
            ctx,
            stmt.body,
            inner_env,
            depth=inner_depth,
            live_out=live_after,
            loop_break_live=loop_break_live,
            loop_cont_live=loop_cont_live,
            break_envs=break_envs,
            cont_envs=cont_envs,
            min_exit_depth=inner_depth,
        )

        if not body_term:
            ctx.rules.check_no_leaks(body_out, min_depth=inner_depth, span=stmt.span, fn_name=ctx.fn_name)

        out_env = clone_env(body_out)
        for vname in added_vars:
            if vname in env:
                out_env[vname] = env[vname].copy()
            else:
                out_env.pop(vname, None)

        if not body_term:
            for vname, vinfo in out_env.items():
                if vinfo.is_borrow_carrying and vname in live_after:
                    ctx.rules.check_region_fit(vinfo.origins, depth, vname, stmt.span, ctx.fn_name)

        return out_env, body_term
