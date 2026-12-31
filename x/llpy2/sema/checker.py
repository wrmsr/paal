"""
Static Ownership, Affine Move, NLL Borrow Exclusivity, and Lexical Region/Lifetime Checker for `x.llpy2`.

Operates directly on the typed semantic IR (`SModule` / `SFn`) BEFORE any backend emits code, enforcing three
zero-annotation safety guarantees:
1. **Affine ownership (`OwnershipError`):** Values of `@struct(affine=True)` types (e.g. `PyRef`, `Vec[T]`,
   `HashMap[K, V]`, `Arena`) cannot be used after `move()` / `@consume` (e.g. `PyRef.steal()`), cannot be moved
   repeatedly across loop iterations, and cannot silently leak at scope exit unless managed by `with`, returned, moved,
   or explicitly `drop()`ped.
2. **Lexical regions (`RegionError`):** Checked borrows (`Ref[T]`, `MutRef[T]`, `@struct(borrow=True)` like `Slice[T]`)
   track the lexical depth of their owner/region (depth 0 = caller params/globals, depth 1 = function locals,
   depth 2+ = `with` scopes such as `with Arena.new(...) as a:`). Returning a local/region borrow or assigning it into
   an outer variable that outlives the region is rejected at compile time.
3. **NLL borrow exclusivity (`BorrowError`):** Using backward liveness over the structured statement tree, mutating a
   non-region owner (e.g. `v.push(...)` on `Vec[T]`) or moving/dropping any owner while a borrow derived from it is
   still live later in the function (or on a subsequent loop iteration) is rejected at compile time.
"""
import typing as ta

from paal.utils import dataclasses as dc
from paal.utils.enum import Enum

from ..errors import BorrowError
from ..errors import OwnershipError
from ..errors import RegionError
from .nodes import SAddrOf
from .nodes import SAssign
from .nodes import SAtomicOp
from .nodes import SAugAssign
from .nodes import SBinOp
from .nodes import SBoolOp
from .nodes import SBreak
from .nodes import SCall
from .nodes import SCast
from .nodes import SCompare
from .nodes import SContinue
from .nodes import SDeref
from .nodes import SDrop
from .nodes import SEnumMatch
from .nodes import SExpr
from .nodes import SExprStmt
from .nodes import SField
from .nodes import SFn
from .nodes import SForRange
from .nodes import SGlobalRef
from .nodes import SIf
from .nodes import SIfExp
from .nodes import SIndex
from .nodes import SIndirectCall
from .nodes import SIntrinsicCall
from .nodes import SMatch
from .nodes import SModule
from .nodes import SMove
from .nodes import SourceSpan
from .nodes import SReturn
from .nodes import SStmt
from .nodes import SStructInit
from .nodes import SUnary
from .nodes import SVar
from .nodes import SVarDecl
from .nodes import SWhile
from .nodes import SWith
from .types import PtrSType
from .types import RefSType
from .types import StructSType
from .types import SType
from .types import is_affine_st
from .types import is_borrow_carrying_st
from .types import is_region_st


##
# Checker state records.


class _MoveKind(Enum):
    LIVE = 'live'
    MOVED = 'moved'
    MAYBE_MOVED = 'maybe_moved'


@dc.dataclass(frozen=True, slots=True)
class _MoveState:
    kind: _MoveKind
    span: SourceSpan | None = None
    reason: str = ''


@dc.dataclass(frozen=True, slots=True)
class _Origin:
    var: str
    depth: int
    is_region: bool = False


@dc.dataclass(slots=True)
class _VarInfo:
    name: str
    ty: SType
    depth: int
    is_affine: bool
    is_borrow_carrying: bool
    is_region: bool
    managed_with: bool = False
    move: _MoveState = dc.field(default_factory=lambda: _MoveState(_MoveKind.LIVE))
    origins: frozenset[_Origin] = frozenset()

    def copy(self) -> _VarInfo:
        return _VarInfo(
            name=self.name,
            ty=self.ty,
            depth=self.depth,
            is_affine=self.is_affine,
            is_borrow_carrying=self.is_borrow_carrying,
            is_region=self.is_region,
            managed_with=self.managed_with,
            move=self.move,
            origins=self.origins,
        )


def _clone_env(env: ta.Mapping[str, _VarInfo]) -> dict[str, _VarInfo]:
    return {k: v.copy() for k, v in env.items()}


def _join_move(a: _MoveState, b: _MoveState) -> _MoveState:
    if a.kind is _MoveKind.LIVE and b.kind is _MoveKind.LIVE:
        return a
    if a.kind is _MoveKind.MOVED and b.kind is _MoveKind.MOVED:
        return a
    src = a if a.kind is not _MoveKind.LIVE else b
    return _MoveState(_MoveKind.MAYBE_MOVED, span=src.span, reason=src.reason)


def _join_envs(envs: ta.Sequence[dict[str, _VarInfo]]) -> dict[str, _VarInfo]:
    if not envs:
        return {}
    if len(envs) == 1:
        return _clone_env(envs[0])

    out = _clone_env(envs[0])
    for other in envs[1:]:
        for k in list(out):
            if k not in other:
                del out[k]
                continue
            ov = other[k]
            cur = out[k]
            cur.move = _join_move(cur.move, ov.move)
            cur.origins = cur.origins | ov.origins
    return out


##
# Backward variable liveness for Non-Lexical Lifetimes (NLL).


def _expr_reads(expr: SExpr | None, acc: set[str]) -> None:
    if expr is None:
        return

    if isinstance(expr, SVar):
        acc.add(expr.name)

    elif isinstance(expr, SField):
        _expr_reads(expr.base, acc)

    elif isinstance(expr, SIndex):
        _expr_reads(expr.base, acc)
        _expr_reads(expr.index, acc)

    elif isinstance(expr, SDeref):
        _expr_reads(expr.ptr, acc)

    elif isinstance(expr, SAddrOf):
        _expr_reads(expr.target, acc)

    elif isinstance(expr, SUnary):
        _expr_reads(expr.operand, acc)

    elif isinstance(expr, SBinOp):
        _expr_reads(expr.lhs, acc)
        _expr_reads(expr.rhs, acc)

    elif isinstance(expr, SBoolOp):
        for v in expr.values:
            _expr_reads(v, acc)

    elif isinstance(expr, SCompare):
        for v in expr.operands:
            _expr_reads(v, acc)

    elif isinstance(expr, SIfExp):
        _expr_reads(expr.cond, acc)
        _expr_reads(expr.if_true, acc)
        _expr_reads(expr.if_false, acc)

    elif isinstance(expr, SCall):
        for a in expr.args:
            _expr_reads(a, acc)

    elif isinstance(expr, SIndirectCall):
        _expr_reads(expr.callee, acc)
        for a in expr.args:
            _expr_reads(a, acc)

    elif isinstance(expr, SStructInit):
        for fi in expr.field_inits:
            _expr_reads(fi.value, acc)

    elif isinstance(expr, SCast):
        _expr_reads(expr.value, acc)

    elif isinstance(expr, SAtomicOp):
        _expr_reads(expr.ptr, acc)
        _expr_reads(expr.value, acc)
        _expr_reads(expr.expected_ptr, acc)

    elif isinstance(expr, SMove):
        _expr_reads(expr.target, acc)

    elif isinstance(expr, SIntrinsicCall):
        for a in expr.args:
            _expr_reads(a, acc)


def _lval_reads_for_write(target: SExpr, acc: set[str]) -> None:
    """For `lhs = rhs`, writing directly to `SVar(x)` kills `x`, while `x.f = rhs` or `p[i] = rhs` reads `x`/`p`/`i`."""

    if isinstance(target, SVar):
        return

    if isinstance(target, SField):
        _expr_reads(target.base, acc)

    elif isinstance(target, SIndex):
        _expr_reads(target.base, acc)
        _expr_reads(target.index, acc)

    elif isinstance(target, SDeref):
        _expr_reads(target.ptr, acc)


def _stmt_live_in(
        stmt: SStmt,
        live_out: frozenset[str],
        loop_break_live: frozenset[str],
        loop_cont_live: frozenset[str],
) -> frozenset[str]:
    if isinstance(stmt, SReturn):
        reads: set[str] = set()
        _expr_reads(stmt.value, reads)
        return frozenset(reads)

    if isinstance(stmt, SBreak):
        return loop_break_live

    if isinstance(stmt, SContinue):
        return loop_cont_live

    if isinstance(stmt, SExprStmt):
        reads = set(live_out)
        _expr_reads(stmt.expr, reads)
        return frozenset(reads)

    if isinstance(stmt, SVarDecl):
        reads = set(live_out)
        reads.discard(stmt.name)
        _expr_reads(stmt.init, reads)
        return frozenset(reads)

    if isinstance(stmt, SAssign):
        reads = set(live_out)
        if isinstance(stmt.target, SVar):
            reads.discard(stmt.target.name)
        else:
            _lval_reads_for_write(stmt.target, reads)
        _expr_reads(stmt.value, reads)
        return frozenset(reads)

    if isinstance(stmt, SAugAssign):
        reads = set(live_out)
        _expr_reads(stmt.target, reads)
        _expr_reads(stmt.value, reads)
        return frozenset(reads)

    if isinstance(stmt, SDrop):
        reads = set(live_out)
        reads.add(stmt.var_name)
        return frozenset(reads)

    if isinstance(stmt, SIf):
        t_in = _stmts_live_in(stmt.body, live_out, loop_break_live, loop_cont_live)
        f_in = _stmts_live_in(stmt.orelse, live_out, loop_break_live, loop_cont_live)
        reads = set(t_in | f_in)
        _expr_reads(stmt.cond, reads)
        return frozenset(reads)

    if isinstance(stmt, SWhile):
        cond_reads: set[str] = set()
        _expr_reads(stmt.cond, cond_reads)
        head = frozenset(live_out | cond_reads)
        for _ in range(3):
            b_in = _stmts_live_in(stmt.body, head, live_out, head)
            nxt = frozenset(live_out | cond_reads | b_in)
            if nxt == head:
                break
            head = nxt
        return head

    if isinstance(stmt, SForRange):
        hdr_reads: set[str] = set()
        _expr_reads(stmt.stop, hdr_reads)
        _expr_reads(stmt.step, hdr_reads)
        head = frozenset(live_out | hdr_reads)
        for _ in range(3):
            b_in = _stmts_live_in(stmt.body, head, live_out, head)
            nxt = frozenset(live_out | hdr_reads | b_in)
            if nxt == head:
                break
            head = nxt
        init_reads = set(head)
        if stmt.var_is_new:
            init_reads.discard(stmt.var_name)
        _expr_reads(stmt.start, init_reads)
        return frozenset(init_reads)

    if isinstance(stmt, SMatch):
        merged: set[str] = set()
        for c in stmt.cases:
            merged.update(_stmts_live_in(c.body, live_out, loop_break_live, loop_cont_live))
        if stmt.default_body is not None:
            merged.update(_stmts_live_in(stmt.default_body, live_out, loop_break_live, loop_cont_live))
        else:
            merged.update(live_out)
        _expr_reads(stmt.subject, merged)
        return frozenset(merged)

    if isinstance(stmt, SEnumMatch):
        merged = set()

        for arm in stmt.arms:
            arm_in = set(_stmts_live_in(arm.body, live_out, loop_break_live, loop_cont_live))
            if arm.binding_name is not None:
                arm_in.discard(arm.binding_name)
            merged.update(arm_in)

        if stmt.default_body is not None:
            merged.update(_stmts_live_in(stmt.default_body, live_out, loop_break_live, loop_cont_live))

        _expr_reads(stmt.subject, merged)
        return frozenset(merged)

    if isinstance(stmt, SWith):
        w_in = set(_stmts_live_in(stmt.body, live_out, loop_break_live, loop_cont_live))
        for it in reversed(stmt.items):
            if it.var_name is not None:
                w_in.discard(it.var_name)
            _expr_reads(it.guard_expr, w_in)
        return frozenset(w_in)

    return live_out


def _stmts_live_in(
        stmts: tuple[SStmt, ...],
        live_out: frozenset[str],
        loop_break_live: frozenset[str],
        loop_cont_live: frozenset[str],
) -> frozenset[str]:
    cur = live_out
    for stmt in reversed(stmts):
        cur = _stmt_live_in(stmt, cur, loop_break_live, loop_cont_live)
    return cur


def _compute_live_after(
        stmts: tuple[SStmt, ...],
        live_out: frozenset[str],
        loop_break_live: frozenset[str],
        loop_cont_live: frozenset[str],
) -> list[frozenset[str]]:
    out: list[frozenset[str]] = [frozenset()] * len(stmts)
    cur = live_out
    for idx in range(len(stmts) - 1, -1, -1):
        out[idx] = cur
        cur = _stmt_live_in(stmts[idx], cur, loop_break_live, loop_cont_live)
    return out


##
# Static Ownership, Borrow, & Region Checker.


class OwnershipChecker:
    """Verifies affine ownership, NLL borrow exclusivity, and lexical region lifetimes on an `SModule`."""

    def __init__(self, *, strict_raw_ptrs: bool = False) -> None:
        super().__init__()

        self._strict_raw_ptrs = strict_raw_ptrs
        self._struct_fields: dict[str, tuple[SType, ...]] = {}
        self._cur_fn_name: str = ''
        self._cur_ret_ty: SType = StructSType('', record_ref=None)  # type: ignore[arg-type]

    def check_module(self, mod: SModule) -> None:
        self._struct_fields = {
            st.name: tuple(f.ty for f in st.fields)
            for st in mod.structs
        }
        for fn in mod.functions:
            self.check_function(fn)

    def check_function(self, fn: SFn) -> None:
        self._cur_fn_name = fn.name
        self._cur_ret_ty = fn.ret_ty

        env: dict[str, _VarInfo] = {}
        for p in fn.params:
            aff = self._is_affine(p.ty)
            bc = self._is_borrow_carrying(p.ty)
            reg = is_region_st(p.ty)
            tracks_orig = bc or reg or isinstance(p.ty, PtrSType)
            origins = frozenset((_Origin(p.name, 0, is_region=reg),)) if tracks_orig else frozenset()
            env[p.name] = _VarInfo(
                name=p.name,
                ty=p.ty,
                depth=0,
                is_affine=aff,
                is_borrow_carrying=bc,
                is_region=reg,
                origins=origins,
            )

        res_env, terminated = self._check_stmts(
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
            self._check_no_leaks(res_env, min_depth=0, span=fn.span)

    def _fields_of(self, struct_name: str) -> tuple[SType, ...]:
        return self._struct_fields.get(struct_name, ())

    def _is_affine(self, ty: SType) -> bool:
        return is_affine_st(ty, self._fields_of)

    def _is_borrow_carrying(self, ty: SType) -> bool:
        if self._strict_raw_ptrs and isinstance(ty, PtrSType):
            return True
        return is_borrow_carrying_st(ty, self._fields_of)

    def _root_var(self, expr: SExpr) -> str | None:
        if isinstance(expr, SVar):
            return expr.name

        if isinstance(expr, SField):
            return self._root_var(expr.base)

        if isinstance(expr, SIndex):
            return self._root_var(expr.base)

        if isinstance(expr, SDeref):
            return self._root_var(expr.ptr)

        if isinstance(expr, SAddrOf):
            return self._root_var(expr.target)

        if isinstance(expr, SMove):
            return self._root_var(expr.target)

        return None

    ##
    # Statement checking.

    def _check_stmts(
            self,
            stmts: tuple[SStmt, ...],
            env: dict[str, _VarInfo],
            *,
            depth: int,
            live_out: frozenset[str],
            loop_break_live: frozenset[str],
            loop_cont_live: frozenset[str],
            break_envs: list[dict[str, _VarInfo]] | None,
            cont_envs: list[dict[str, _VarInfo]] | None,
            min_exit_depth: int,
    ) -> tuple[dict[str, _VarInfo], bool]:
        live_afters = _compute_live_after(stmts, live_out, loop_break_live, loop_cont_live)
        cur = _clone_env(env)

        for idx, stmt in enumerate(stmts):
            cur, term = self._check_stmt(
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
            stmt: SStmt,
            env: dict[str, _VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
            loop_break_live: frozenset[str],
            loop_cont_live: frozenset[str],
            break_envs: list[dict[str, _VarInfo]] | None,
            cont_envs: list[dict[str, _VarInfo]] | None,
            min_exit_depth: int,
    ) -> tuple[dict[str, _VarInfo], bool]:
        if isinstance(stmt, SExprStmt):
            self._check_expr(stmt.expr, env, live_after=live_after)
            return env, False

        if isinstance(stmt, SVarDecl):
            origins: frozenset[_Origin] = frozenset()
            if stmt.init is not None:
                origins = self._check_expr(
                    stmt.init,
                    env,
                    live_after=live_after,
                    expect_move=self._is_affine(stmt.ty),
                )
                if self._is_borrow_carrying(stmt.ty):
                    self._check_region_fit(origins, depth, stmt.name, stmt.span)

            aff = self._is_affine(stmt.ty)
            bc = self._is_borrow_carrying(stmt.ty)
            reg = is_region_st(stmt.ty)
            tracks_orig = bc or isinstance(stmt.ty, PtrSType)
            env[stmt.name] = _VarInfo(
                name=stmt.name,
                ty=stmt.ty,
                depth=depth,
                is_affine=aff,
                is_borrow_carrying=bc,
                is_region=reg,
                origins=origins if tracks_orig else frozenset(),
            )
            return env, False

        if isinstance(stmt, SAssign):
            val_origins = self._check_expr(
                stmt.value,
                env,
                live_after=live_after,
                expect_move=self._is_affine(stmt.target.ty),
            )

            if isinstance(stmt.target, SVar):
                info = env.get(stmt.target.name)
                if info is not None:
                    # Re-assigning a LIVE unconsumed non-with affine local would overwrite & leak it!
                    if info.is_affine and not info.managed_with and info.move.kind is not _MoveKind.MOVED:
                        raise OwnershipError(
                            f'{self._loc(stmt.span)}: cannot overwrite unconsumed affine variable '
                            f'{info.name!r} without moving or dropping it first',
                        )

                    self._check_not_borrowed(info.name, env, live_after, stmt.span, action='mutate')
                    if info.is_borrow_carrying:
                        self._check_region_fit(val_origins, info.depth, info.name, stmt.span)
                        info.origins = val_origins
                    elif isinstance(info.ty, PtrSType):
                        info.origins = val_origins

                    info.move = _MoveState(_MoveKind.LIVE)

            elif isinstance(stmt.target, SGlobalRef):
                if self._is_borrow_carrying(stmt.target.ty):
                    self._check_region_fit(val_origins, 0, stmt.target.name, stmt.span)

            else:
                self._check_lval_write(stmt.target, env, live_after, stmt.span)
                if self._is_borrow_carrying(stmt.target.ty):
                    owner_depth = self._lval_owner_depth(stmt.target, env)
                    self._check_region_fit(val_origins, owner_depth, '<field>', stmt.span)

            return env, False

        if isinstance(stmt, SAugAssign):
            self._check_expr(stmt.value, env, live_after=live_after)
            self._check_lval_write(stmt.target, env, live_after, stmt.span)
            return env, False

        if isinstance(stmt, SDrop):
            info = env.get(stmt.var_name)
            if info is not None:
                self._ensure_live(info, stmt.span, action='drop')
                self._check_not_borrowed(info.name, env, live_after, stmt.span, action='drop', is_destroy=True)
                info.move = _MoveState(_MoveKind.MOVED, span=stmt.span, reason='dropped')
            return env, False

        if isinstance(stmt, SReturn):
            if stmt.value is not None:
                ret_origins = self._check_expr(
                    stmt.value,
                    env,
                    live_after=frozenset(),
                    expect_move=self._is_affine(self._cur_ret_ty),
                )
                if self._is_borrow_carrying(self._cur_ret_ty):
                    for o in ret_origins:
                        if o.depth >= 1:
                            raise RegionError(
                                f'{self._loc(stmt.span)}: cannot return borrowed value referencing '
                                f'local/region {o.var!r} (scope depth {o.depth})',
                            )
            self._check_no_leaks(env, min_depth=0, span=stmt.span)
            return env, True

        if isinstance(stmt, SBreak):
            self._check_no_leaks(env, min_depth=min_exit_depth, span=stmt.span)
            if break_envs is not None:
                break_envs.append(_clone_env(env))
            return env, True

        if isinstance(stmt, SContinue):
            self._check_no_leaks(env, min_depth=min_exit_depth, span=stmt.span)
            if cont_envs is not None:
                cont_envs.append(_clone_env(env))
            return env, True

        if isinstance(stmt, SIf):
            self._check_expr(stmt.cond, env, live_after=live_after)
            t_env, t_term = self._check_stmts(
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
            return _join_envs([t_env, f_env]), False

        if isinstance(stmt, (SWhile, SForRange)):
            return self._check_loop(stmt, env, depth=depth, live_after=live_after)

        if isinstance(stmt, SMatch):
            self._check_expr(stmt.subject, env, live_after=live_after)
            out_envs: list[dict[str, _VarInfo]] = []
            for c in stmt.cases:
                c_env, c_term = self._check_stmts(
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
                out_envs.append(_clone_env(env))
            if not out_envs:
                return env, True
            return _join_envs(out_envs), False

        if isinstance(stmt, SEnumMatch):
            return self._check_enum_match(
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

    def _check_enum_match(
            self,
            stmt: SEnumMatch,
            env: dict[str, _VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
            loop_break_live: frozenset[str],
            loop_cont_live: frozenset[str],
            break_envs: list[dict[str, _VarInfo]] | None,
            cont_envs: list[dict[str, _VarInfo]] | None,
            min_exit_depth: int,
    ) -> tuple[dict[str, _VarInfo], bool]:
        binds_affine_payload = (
            not stmt.via_ptr and
            any(
                arm.binding_name is not None and
                arm.binding_ty is not None and
                self._is_affine(arm.binding_ty)
                for arm in stmt.arms
            )
        )

        if (
            binds_affine_payload and
            self._is_affine(stmt.enum_ty) and
            isinstance(stmt.subject, SVar)
        ):
            raise OwnershipError(
                f'{self._loc(stmt.span)}: extracting affine payload from {stmt.subject.name!r} '
                f'requires explicit `match move({stmt.subject.name}):`',
            )

        subj_origins = self._check_expr(
            stmt.subject,
            env,
            live_after=live_after,
            expect_move=binds_affine_payload and isinstance(stmt.subject, SMove),
        )

        out_envs: list[dict[str, _VarInfo]] = []
        arm_depth = depth + 1

        for arm in stmt.arms:
            arm_env = _clone_env(env)
            prev_binding: _VarInfo | None = None

            if arm.binding_name is not None and arm.binding_ty is not None:
                prev_binding = arm_env.get(arm.binding_name)
                b_aff = (not stmt.via_ptr) and self._is_affine(arm.binding_ty)
                b_bc = self._is_borrow_carrying(arm.binding_ty)
                b_reg = is_region_st(arm.binding_ty)
                arm_env[arm.binding_name] = _VarInfo(
                    name=arm.binding_name,
                    ty=arm.binding_ty,
                    depth=arm_depth,
                    is_affine=b_aff,
                    is_borrow_carrying=b_bc,
                    is_region=b_reg,
                    origins=subj_origins if (b_bc or isinstance(arm.binding_ty, PtrSType)) else frozenset(),
                )

            c_env, c_term = self._check_stmts(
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
                self._check_no_leaks(c_env, min_depth=arm_depth, span=stmt.span)
                if arm.binding_name is not None:
                    if prev_binding is not None:
                        c_env[arm.binding_name] = prev_binding.copy()
                    else:
                        c_env.pop(arm.binding_name, None)
                out_envs.append(c_env)

        if stmt.default_body is not None:
            d_env, d_term = self._check_stmts(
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

        return _join_envs(out_envs), False

    def _check_loop(
            self,
            stmt: SWhile | SForRange,
            env: dict[str, _VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
    ) -> tuple[dict[str, _VarInfo], bool]:
        pre_env = _clone_env(env)
        if isinstance(stmt, SWhile):
            self._check_expr(stmt.cond, pre_env, live_after=live_after)
            body = stmt.body
            hdr_reads: set[str] = set()
            _expr_reads(stmt.cond, hdr_reads)
        else:
            self._check_expr(stmt.start, pre_env, live_after=live_after)
            self._check_expr(stmt.stop, pre_env, live_after=live_after)
            self._check_expr(stmt.step, pre_env, live_after=live_after)
            if stmt.var_is_new:
                pre_env[stmt.var_name] = _VarInfo(
                    name=stmt.var_name,
                    ty=stmt.var_ty,
                    depth=depth,
                    is_affine=False,
                    is_borrow_carrying=False,
                    is_region=False,
                )
            body = stmt.body
            hdr_reads = set()
            _expr_reads(stmt.stop, hdr_reads)
            _expr_reads(stmt.step, hdr_reads)

        loop_head_live = frozenset(live_after | hdr_reads)
        for _ in range(2):
            b_in = _stmts_live_in(body, loop_head_live, live_after, loop_head_live)
            loop_head_live = frozenset(loop_head_live | b_in)

        break_envs: list[dict[str, _VarInfo]] = []
        cont_envs: list[dict[str, _VarInfo]] = []

        body_out, body_term = self._check_stmts(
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

        # Every back-edge (fallthrough or `continue`) MUST leave outer LIVE affine variables still LIVE!
        back_envs = list(cont_envs)
        if not body_term:
            back_envs.append(body_out)

        for b_env in back_envs:
            for name, pre_info in pre_env.items():
                if not pre_info.is_affine or pre_info.move.kind is not _MoveKind.LIVE:
                    continue
                post_info = b_env.get(name)
                if post_info is not None and post_info.move.kind is not _MoveKind.LIVE:
                    raise OwnershipError(
                        f'{self._loc(post_info.move.span or stmt.span)}: cannot move/consume outer affine '
                        f'variable {name!r} inside a loop without re-initializing it',
                    )

        exit_envs = [pre_env, *break_envs]
        if not body_term:
            exit_envs.append(body_out)
        return _join_envs(exit_envs), False

    def _check_with(
            self,
            stmt: SWith,
            env: dict[str, _VarInfo],
            *,
            depth: int,
            live_after: frozenset[str],
            loop_break_live: frozenset[str],
            loop_cont_live: frozenset[str],
            break_envs: list[dict[str, _VarInfo]] | None,
            cont_envs: list[dict[str, _VarInfo]] | None,
    ) -> tuple[dict[str, _VarInfo], bool]:
        inner_depth = depth + 1
        inner_env = _clone_env(env)
        added_vars: list[str] = []

        for item in stmt.items:
            # Entering `with` takes ownership of the guard expression!
            self._check_expr(
                item.guard_expr,
                inner_env,
                live_after=live_after,
                expect_move=self._is_affine(item.guard_ty),
            )
            if item.var_name is not None and item.var_ty is not None:
                reg = is_region_st(item.guard_ty)
                aff = self._is_affine(item.guard_ty)
                inner_env[item.var_name] = _VarInfo(
                    name=item.var_name,
                    ty=item.var_ty,
                    depth=inner_depth,
                    is_affine=aff,
                    is_borrow_carrying=False,
                    is_region=reg,
                    managed_with=True,
                    origins=frozenset((_Origin(item.var_name, inner_depth, is_region=reg),)),
                )
                added_vars.append(item.var_name)

        body_out, body_term = self._check_stmts(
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
            # Non-managed affine locals created inside `with` must not leak when `with` exits.
            self._check_no_leaks(body_out, min_depth=inner_depth, span=stmt.span)

        # Merge updates to outer variables while dropping `with`-scoped guard bindings.
        out_env = _clone_env(body_out)
        for vname in added_vars:
            if vname in env:
                out_env[vname] = env[vname].copy()
            else:
                out_env.pop(vname, None)

        # Verify no surviving outer borrow points into the just-exited `with` region!
        if not body_term:
            for vname, vinfo in out_env.items():
                if vinfo.is_borrow_carrying and vname in live_after:
                    self._check_region_fit(vinfo.origins, depth, vname, stmt.span)

        return out_env, body_term

    ##
    # Expression checking & region origin computation.

    def _check_expr(
            self,
            expr: SExpr,
            env: dict[str, _VarInfo],
            *,
            live_after: frozenset[str],
            expect_move: bool = False,
    ) -> frozenset[_Origin]:
        if isinstance(expr, SVar):
            info = env.get(expr.name)
            if info is None:
                return frozenset()
            self._ensure_live(info, expr.span, action='use')
            if expect_move and info.is_affine:
                self._check_not_borrowed(info.name, env, live_after, expr.span, action='move', is_destroy=True)
                info.move = _MoveState(_MoveKind.MOVED, span=expr.span, reason='moved')
                return frozenset()
            return info.origins

        if isinstance(expr, SMove):
            root = self._root_var(expr.target)
            if root is not None and root in env:
                info = env[root]
                self._ensure_live(info, expr.span, action='move')
                self._check_not_borrowed(info.name, env, live_after, expr.span, action='move', is_destroy=True)
                info.move = _MoveState(_MoveKind.MOVED, span=expr.span, reason='moved via move()')
                return frozenset()
            return self._check_expr(expr.target, env, live_after=live_after, expect_move=True)

        if isinstance(expr, SGlobalRef):
            return frozenset((_Origin(expr.name, 0, is_region=False),))

        if isinstance(expr, SAddrOf):
            return self._check_addr_of(expr.target, env, live_after=live_after, span=expr.span)

        if isinstance(expr, SField):
            base_orig = self._check_expr(expr.base, env, live_after=live_after)
            return base_orig

        if isinstance(expr, SIndex):
            base_orig = self._check_expr(expr.base, env, live_after=live_after)
            self._check_expr(expr.index, env, live_after=live_after)
            return base_orig

        if isinstance(expr, SDeref):
            return self._check_expr(expr.ptr, env, live_after=live_after)

        if isinstance(expr, SUnary):
            self._check_expr(expr.operand, env, live_after=live_after)
            return frozenset()

        if isinstance(expr, SBinOp):
            lo = self._check_expr(expr.lhs, env, live_after=live_after)
            self._check_expr(expr.rhs, env, live_after=live_after)
            if expr.ptr_stride:
                return lo
            return frozenset()

        if isinstance(expr, SBoolOp):
            for v in expr.values:
                self._check_expr(v, env, live_after=live_after)
            return frozenset()

        if isinstance(expr, SCompare):
            for v in expr.operands:
                self._check_expr(v, env, live_after=live_after)
            return frozenset()

        if isinstance(expr, SIfExp):
            self._check_expr(expr.cond, env, live_after=live_after)
            t_env = _clone_env(env)
            f_env = _clone_env(env)
            to = self._check_expr(expr.if_true, t_env, live_after=live_after, expect_move=expect_move)
            fo = self._check_expr(expr.if_false, f_env, live_after=live_after, expect_move=expect_move)
            merged = _join_envs([t_env, f_env])
            env.clear()
            env.update(merged)
            return to | fo

        if isinstance(expr, SCast):
            vo = self._check_expr(expr.value, env, live_after=live_after)
            if self._is_borrow_carrying(expr.ty) or isinstance(expr.ty, PtrSType):
                return vo
            return frozenset()

        if isinstance(expr, SStructInit):
            acc_orig: set[_Origin] = set()
            for fi in expr.field_inits:
                fo = self._check_expr(
                    fi.value,
                    env,
                    live_after=live_after,
                    expect_move=self._is_affine(fi.ty),
                )
                if self._is_borrow_carrying(fi.ty) or isinstance(fi.ty, PtrSType):
                    acc_orig.update(fo)
            return frozenset(acc_orig) if self._is_borrow_carrying(expr.ty) else frozenset()

        if isinstance(expr, SCall):
            arg_origins: list[frozenset[_Origin]] = []
            # Evaluate non-receiver arguments first (matching left-to-right semantics while allowing
            # `v.push(s.get(0))` when `s` is not live after the call).
            for idx, arg in enumerate(expr.args):
                param_ty = expr.callee_sig.params[idx][1] if idx < len(expr.callee_sig.params) else arg.ty
                move_arg = self._is_affine(param_ty)
                ao = self._check_expr(arg, env, live_after=live_after, expect_move=move_arg)
                arg_origins.append(ao)

            if expr.is_method and expr.args:
                recv_root = self._root_var(expr.args[0])
                if recv_root is not None and recv_root in env:
                    rinfo = env[recv_root]
                    if expr.consumes_self:
                        self._check_not_borrowed(
                            rinfo.name,
                            env,
                            live_after,
                            expr.span,
                            action=f'consume via {expr.callee_name}()',
                            is_destroy=True,
                        )
                        rinfo.move = _MoveState(
                            _MoveKind.MOVED,
                            span=expr.span,
                            reason=f'consumed by {expr.callee_name}()',
                        )
                    elif expr.mutates_self and not rinfo.is_region:
                        self._check_not_borrowed(
                            rinfo.name,
                            env,
                            live_after,
                            expr.span,
                            action=f'mutate via {expr.callee_name}()',
                        )

            if self._is_borrow_carrying(expr.ty):
                ret_orig: set[_Origin] = set()
                for b_idx in expr.borrows_from:
                    if b_idx < len(arg_origins):
                        ret_orig.update(arg_origins[b_idx])
                return frozenset(ret_orig)
            return frozenset()

        if isinstance(expr, SIndirectCall):
            self._check_expr(expr.callee, env, live_after=live_after)
            for idx, arg in enumerate(expr.args):
                param_ty = expr.callee_sig.params[idx][1] if idx < len(expr.callee_sig.params) else arg.ty
                self._check_expr(arg, env, live_after=live_after, expect_move=self._is_affine(param_ty))
            return frozenset()

        if isinstance(expr, SAtomicOp):
            if expr.ptr is not None:
                self._check_expr(expr.ptr, env, live_after=live_after)
            if expr.value is not None:
                self._check_expr(expr.value, env, live_after=live_after)
            if expr.expected_ptr is not None:
                self._check_expr(expr.expected_ptr, env, live_after=live_after)
            return frozenset()

        if isinstance(expr, SIntrinsicCall):
            for a in expr.args:
                self._check_expr(a, env, live_after=live_after)
            return frozenset()

        return frozenset()

    def _check_addr_of(
            self,
            target: SExpr,
            env: dict[str, _VarInfo],
            *,
            live_after: frozenset[str],
            span: SourceSpan,
    ) -> frozenset[_Origin]:
        if isinstance(target, SVar):
            info = env.get(target.name)
            if info is None:
                return frozenset()
            self._ensure_live(info, span, action='borrow')
            if isinstance(info.ty, RefSType):
                return info.origins
            return frozenset((_Origin(info.name, info.depth, is_region=info.is_region),))

        if isinstance(target, SGlobalRef):
            return frozenset((_Origin(target.name, 0, is_region=False),))

        if isinstance(target, SField):
            if not target.via_ptr:
                return self._check_addr_of(target.base, env, live_after=live_after, span=span)
            return self._check_expr(target.base, env, live_after=live_after)

        if isinstance(target, SIndex):
            self._check_expr(target.index, env, live_after=live_after)
            if isinstance(target.base.ty, (PtrSType, RefSType)):
                return self._check_expr(target.base, env, live_after=live_after)
            return self._check_addr_of(target.base, env, live_after=live_after, span=span)

        if isinstance(target, SDeref):
            return self._check_expr(target.ptr, env, live_after=live_after)

        return self._check_expr(target, env, live_after=live_after)

    ##
    # Invariant assertions & crisp error formatting.

    def _loc(self, span: SourceSpan) -> str:
        return f'{self._cur_fn_name} ({span.fmt()})'

    def _ensure_live(self, info: _VarInfo, span: SourceSpan, *, action: str) -> None:
        if info.move.kind is _MoveKind.MOVED:
            prev = f' (previously {info.move.reason} at {info.move.span.fmt()})' if info.move.span else ''
            raise OwnershipError(
                f'{self._loc(span)}: cannot {action} moved/consumed affine value {info.name!r}{prev}',
            )
        if info.move.kind is _MoveKind.MAYBE_MOVED:
            prev = f' (possibly {info.move.reason} at {info.move.span.fmt()})' if info.move.span else ''
            raise OwnershipError(
                f'{self._loc(span)}: cannot {action} conditionally moved affine value {info.name!r}{prev}',
            )

    def _check_no_leaks(self, env: ta.Mapping[str, _VarInfo], *, min_depth: int, span: SourceSpan) -> None:
        for name, info in env.items():
            if info.depth < min_depth:
                continue
            if not info.is_affine or info.managed_with:
                continue
            if info.move.kind is not _MoveKind.MOVED:
                raise OwnershipError(
                    f'{self._loc(span)}: affine value {name!r} of type {info.ty!r} leaves scope without being '
                    f'moved, returned, dropped, or managed by `with`',
                )

    def _check_region_fit(
            self,
            origins: frozenset[_Origin],
            target_depth: int,
            target_name: str,
            span: SourceSpan,
    ) -> None:
        for o in origins:
            if o.depth > target_depth:
                raise RegionError(
                    f'{self._loc(span)}: borrowed value referencing {o.var!r} (scope depth {o.depth}) '
                    f'cannot escape into {target_name!r} (scope depth {target_depth})',
                )

    def _check_lval_write(
            self,
            target: SExpr,
            env: dict[str, _VarInfo],
            live_after: frozenset[str],
            span: SourceSpan,
    ) -> None:
        if isinstance(target, SVar):
            info = env.get(target.name)
            if info is not None:
                self._ensure_live(info, span, action='mutate')
                self._check_not_borrowed(info.name, env, live_after, span, action='mutate')
            return

        if isinstance(target, SField):
            self._check_expr(target.base, env, live_after=live_after)
            root = self._root_var(target.base)
            if root is not None and root in env and not env[root].is_region:
                self._check_not_borrowed(root, env, live_after, span, action='mutate')
            return

        if isinstance(target, SIndex):
            self._check_expr(target.base, env, live_after=live_after)
            self._check_expr(target.index, env, live_after=live_after)
            root = self._root_var(target.base)
            if root is not None and root in env and not env[root].is_region:
                self._check_not_borrowed(root, env, live_after, span, action='mutate')
            return

        if isinstance(target, SDeref):
            self._check_expr(target.ptr, env, live_after=live_after)

    def _lval_owner_depth(self, target: SExpr, env: ta.Mapping[str, _VarInfo]) -> int:
        root = self._root_var(target)
        if root is not None and root in env:
            return env[root].depth
        return 0

    def _check_not_borrowed(
            self,
            var_name: str,
            env: ta.Mapping[str, _VarInfo],
            live_after: frozenset[str],
            span: SourceSpan,
            *,
            action: str,
            is_destroy: bool = False,
    ) -> None:
        for bname in live_after:
            if bname == var_name:
                continue
            binfo = env.get(bname)
            if binfo is None or not binfo.is_borrow_carrying:
                continue
            for o in binfo.origins:
                if o.var != var_name:
                    continue
                if o.is_region and not is_destroy:
                    continue
                raise BorrowError(
                    f'{self._loc(span)}: cannot {action} {var_name!r} while it is still borrowed by {bname!r}',
                )
