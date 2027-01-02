"""
Expression ownership, borrow-origin propagation, and lvalue-write checking (`ExprOwnershipChecker`).
"""
from ...errors import OwnershipError
from ..nodes import SAddrOf
from ..nodes import SAtomicOp
from ..nodes import SBinOp
from ..nodes import SBoolOp
from ..nodes import SCall
from ..nodes import SCast
from ..nodes import SCompare
from ..nodes import SDeref
from ..nodes import SExpr
from ..nodes import SField
from ..nodes import SGlobalRef
from ..nodes import SIfExp
from ..nodes import SIndex
from ..nodes import SIndirectCall
from ..nodes import SIntrinsicCall
from ..nodes import SMove
from ..nodes import SourceSpan
from ..nodes import SStructInit
from ..nodes import SUnary
from ..nodes import SVar
from ..types import PtrSType
from ..types import RefSType
from .rules import OwnershipRules
from .state import MoveKind
from .state import MoveState
from .state import Origin
from .state import VarInfo
from .state import clone_env
from .state import join_envs
from .state import root_var


##


class ExprOwnershipChecker:
    """Checks expressions for affine use-after-move, borrow exclusivity, and lexical region origin provenance."""

    def __init__(self, *, rules: OwnershipRules) -> None:
        super().__init__()

        self._rules = rules

    def check_expr(
            self,
            expr: SExpr,
            env: dict[str, VarInfo],
            fn_name: str,
            *,
            live_after: frozenset[str],
            expect_move: bool = False,
    ) -> frozenset[Origin]:
        if isinstance(expr, SVar):
            info = env.get(expr.name)
            if info is None:
                return frozenset()
            self._rules.ensure_live(info, expr.span, fn_name, action='use')
            if expect_move and info.is_affine:
                raise OwnershipError(
                    f'{self._rules.loc(fn_name, expr.span)}: moving affine variable {info.name!r} '
                    f'requires explicit `move({info.name})`',
                )
            return info.origins

        if isinstance(expr, SMove):
            root = root_var(expr.target)
            if root is not None and root in env:
                info = env[root]
                self._rules.ensure_live(info, expr.span, fn_name, action='move')
                self._rules.check_not_borrowed(
                    info.name,
                    env,
                    live_after,
                    expr.span,
                    fn_name,
                    action='move',
                    is_destroy=True,
                )
                info.move = MoveState(MoveKind.MOVED, span=expr.span, reason='moved via move()')
                return frozenset()
            return self.check_expr(expr.target, env, fn_name, live_after=live_after, expect_move=True)

        if isinstance(expr, SGlobalRef):
            return frozenset((Origin(expr.name, 0, is_region=False),))

        if isinstance(expr, SAddrOf):
            return self.check_addr_of(expr.target, env, fn_name, live_after=live_after, span=expr.span)

        if isinstance(expr, SField):
            if expect_move and self._rules.is_affine(expr.ty):
                root = root_var(expr.base)
                if root is not None and root in env and env[root].is_affine:
                    raise OwnershipError(
                        f'{self._rules.loc(fn_name, expr.span)}: moving affine value from {root!r} '
                        f'requires explicit `move({root})`',
                    )
            return self.check_expr(expr.base, env, fn_name, live_after=live_after)

        if isinstance(expr, SIndex):
            base_orig = self.check_expr(expr.base, env, fn_name, live_after=live_after)
            self.check_expr(expr.index, env, fn_name, live_after=live_after)
            return base_orig

        if isinstance(expr, SDeref):
            return self.check_expr(expr.ptr, env, fn_name, live_after=live_after)

        if isinstance(expr, SUnary):
            self.check_expr(expr.operand, env, fn_name, live_after=live_after)
            return frozenset()

        if isinstance(expr, SBinOp):
            lo = self.check_expr(expr.lhs, env, fn_name, live_after=live_after)
            self.check_expr(expr.rhs, env, fn_name, live_after=live_after)
            return lo if expr.ptr_stride else frozenset()

        if isinstance(expr, SBoolOp):
            for v in expr.values:
                self.check_expr(v, env, fn_name, live_after=live_after)
            return frozenset()

        if isinstance(expr, SCompare):
            for v in expr.operands:
                self.check_expr(v, env, fn_name, live_after=live_after)
            return frozenset()

        if isinstance(expr, SIfExp):
            return self._check_ifexp(expr, env, fn_name, live_after=live_after, expect_move=expect_move)

        if isinstance(expr, SCast):
            vo = self.check_expr(expr.value, env, fn_name, live_after=live_after)
            if self._rules.is_borrow_carrying(expr.ty) or isinstance(expr.ty, PtrSType):
                return vo
            return frozenset()

        if isinstance(expr, SStructInit):
            return self._check_struct_init(expr, env, fn_name, live_after=live_after)

        if isinstance(expr, SCall):
            return self._check_call(expr, env, fn_name, live_after=live_after)

        if isinstance(expr, SIndirectCall):
            self.check_expr(expr.callee, env, fn_name, live_after=live_after)
            for idx, arg in enumerate(expr.args):
                param_ty = expr.callee_sig.params[idx][1] if idx < len(expr.callee_sig.params) else arg.ty
                self.check_expr(arg, env, fn_name, live_after=live_after, expect_move=self._rules.is_affine(param_ty))
            return frozenset()

        if isinstance(expr, SAtomicOp):
            if expr.ptr is not None:
                self.check_expr(expr.ptr, env, fn_name, live_after=live_after)
            if expr.value is not None:
                self.check_expr(expr.value, env, fn_name, live_after=live_after)
            if expr.expected_ptr is not None:
                self.check_expr(expr.expected_ptr, env, fn_name, live_after=live_after)
            return frozenset()

        if isinstance(expr, SIntrinsicCall):
            for a in expr.args:
                self.check_expr(a, env, fn_name, live_after=live_after)
            return frozenset()

        return frozenset()

    def _check_ifexp(
            self,
            expr: SIfExp,
            env: dict[str, VarInfo],
            fn_name: str,
            *,
            live_after: frozenset[str],
            expect_move: bool,
    ) -> frozenset[Origin]:
        self.check_expr(expr.cond, env, fn_name, live_after=live_after)
        t_env = clone_env(env)
        f_env = clone_env(env)
        to = self.check_expr(expr.if_true, t_env, fn_name, live_after=live_after, expect_move=expect_move)
        fo = self.check_expr(expr.if_false, f_env, fn_name, live_after=live_after, expect_move=expect_move)
        merged = join_envs([t_env, f_env])
        env.clear()
        env.update(merged)
        return to | fo

    def _check_struct_init(
            self,
            expr: SStructInit,
            env: dict[str, VarInfo],
            fn_name: str,
            *,
            live_after: frozenset[str],
    ) -> frozenset[Origin]:
        acc_orig: set[Origin] = set()
        for fi in expr.field_inits:
            fo = self.check_expr(
                fi.value,
                env,
                fn_name,
                live_after=live_after,
                expect_move=self._rules.is_affine(fi.ty),
            )
            if self._rules.is_borrow_carrying(fi.ty) or isinstance(fi.ty, PtrSType):
                acc_orig.update(fo)

        return frozenset(acc_orig) if self._rules.is_borrow_carrying(expr.ty) else frozenset()

    def _check_call(
            self,
            expr: SCall,
            env: dict[str, VarInfo],
            fn_name: str,
            *,
            live_after: frozenset[str],
    ) -> frozenset[Origin]:
        arg_origins: list[frozenset[Origin]] = []
        for idx, arg in enumerate(expr.args):
            param_ty = expr.callee_sig.params[idx][1] if idx < len(expr.callee_sig.params) else arg.ty
            move_arg = self._rules.is_affine(param_ty)
            ao = self.check_expr(arg, env, fn_name, live_after=live_after, expect_move=move_arg)
            arg_origins.append(ao)
            if (
                not (expr.is_method and idx == 0) and
                isinstance(param_ty, RefSType) and
                param_ty.is_mut
            ):
                aroot = root_var(arg)
                if aroot is not None and aroot in env and not env[aroot].is_region:
                    self._rules.check_not_borrowed(
                        aroot,
                        env,
                        live_after,
                        expr.span,
                        fn_name,
                        action=f'mutably borrow for {expr.callee_name}()',
                    )

        if expr.is_method and expr.args:
            recv_root = root_var(expr.args[0])
            if recv_root is not None and recv_root in env:
                rinfo = env[recv_root]
                if expr.consumes_self:
                    self._rules.check_not_borrowed(
                        rinfo.name,
                        env,
                        live_after,
                        expr.span,
                        fn_name,
                        action=f'consume via {expr.callee_name}()',
                        is_destroy=True,
                    )
                    rinfo.move = MoveState(
                        MoveKind.MOVED,
                        span=expr.span,
                        reason=f'consumed by {expr.callee_name}()',
                    )
                elif expr.mutates_self and not rinfo.is_region:
                    self._rules.check_not_borrowed(
                        rinfo.name,
                        env,
                        live_after,
                        expr.span,
                        fn_name,
                        action=f'mutate via {expr.callee_name}()',
                    )

        if self._rules.is_borrow_carrying(expr.ty):
            ret_orig: set[Origin] = set()
            for b_idx in expr.borrows_from:
                if b_idx < len(arg_origins):
                    ret_orig.update(arg_origins[b_idx])
            return frozenset(ret_orig)

        return frozenset()

    def check_addr_of(
            self,
            target: SExpr,
            env: dict[str, VarInfo],
            fn_name: str,
            *,
            live_after: frozenset[str],
            span: SourceSpan,
    ) -> frozenset[Origin]:
        if isinstance(target, SVar):
            info = env.get(target.name)
            if info is None:
                return frozenset()
            self._rules.ensure_live(info, span, fn_name, action='borrow')
            if isinstance(info.ty, RefSType):
                return info.origins
            return frozenset((Origin(info.name, info.depth, is_region=info.is_region),))

        if isinstance(target, SGlobalRef):
            return frozenset((Origin(target.name, 0, is_region=False),))

        if isinstance(target, SField):
            if not target.via_ptr:
                return self.check_addr_of(target.base, env, fn_name, live_after=live_after, span=span)
            return self.check_expr(target.base, env, fn_name, live_after=live_after)

        if isinstance(target, SIndex):
            self.check_expr(target.index, env, fn_name, live_after=live_after)
            if isinstance(target.base.ty, (PtrSType, RefSType)):
                return self.check_expr(target.base, env, fn_name, live_after=live_after)
            return self.check_addr_of(target.base, env, fn_name, live_after=live_after, span=span)

        if isinstance(target, SDeref):
            return self.check_expr(target.ptr, env, fn_name, live_after=live_after)

        return self.check_expr(target, env, fn_name, live_after=live_after)

    def check_lval_write(
            self,
            target: SExpr,
            env: dict[str, VarInfo],
            fn_name: str,
            *,
            live_after: frozenset[str],
            span: SourceSpan,
    ) -> None:
        if isinstance(target, SVar):
            info = env.get(target.name)
            if info is not None:
                self._rules.ensure_live(info, span, fn_name, action='mutate')
                self._rules.check_not_borrowed(info.name, env, live_after, span, fn_name, action='mutate')
            return

        if isinstance(target, SField):
            self.check_expr(target.base, env, fn_name, live_after=live_after)
            root = root_var(target.base)
            if root is not None and root in env and not env[root].is_region:
                self._rules.check_not_borrowed(root, env, live_after, span, fn_name, action='mutate')
            return

        if isinstance(target, SIndex):
            self.check_expr(target.base, env, fn_name, live_after=live_after)
            self.check_expr(target.index, env, fn_name, live_after=live_after)
            root = root_var(target.base)
            if root is not None and root in env and not env[root].is_region:
                self._rules.check_not_borrowed(root, env, live_after, span, fn_name, action='mutate')
            return

        if isinstance(target, SDeref):
            self.check_expr(target.ptr, env, fn_name, live_after=live_after)
