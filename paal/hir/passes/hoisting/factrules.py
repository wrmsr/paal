"""Declarative dominator-chain entry-fact propagation rules for `HoistInvariants`."""
import typing as ta

from ....utils import dataclasses as dc
from ...ir.graphs import NON_CLOBBERING_TERM_SET
from ...ir.graphs import Block
from ...ir.graphs import Graph
from ...ir.ops import BuildTuple
from ...ir.ops import Dup
from ...ir.ops import Generic
from ...ir.ops import GuardTupleLen
from ...ir.ops import GuardType
from ...ir.ops import GuardVersionSet
from ...ir.ops import LoadLocal
from ...ir.ops import LoadStack
from ...ir.ops import MaterializeLocal
from ...ir.ops import Op
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.ops import UnboxFloat
from ...ir.ops import UnboxInt
from ...ir.ops import UnboxNumber
from ...ir.optraits import NON_NULL_DEF_OPS
from ...ir.optraits import PROVES_NON_NULL_ARG0_OPS
from ...ir.values import Value
from ...lifting.tracking import IMMUTABLE_TYPES
from ...lifting.tracking import type_in
from ...matching import CompiledMatcher
from ...matching import RuleBuilder
from ...matching import RuleSet
from ...matching import define_matcher
from ..guards import is_non_clobbering
from .common import IMMUTABLE_OB_TYPE_CLASSES


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(default_repr_fn='short')
class EntryFacts:
    non_null: set[Value]
    imm_types: dict[Value, type]
    tuple_lens: dict[Value, int]
    guarded_types: dict[Value, tuple[type, int]]
    guarded_vsets: set[Value]


class EntryFactCtx:
    __slots__ = (
        'non_null',
        'imm_types',
        'tuple_lens',
        'guarded_types',
        'guarded_vsets',
        'bound_locals',
        'deleted_locals',
    )

    def __init__(
            self,
            total_args: int,
            deleted_locals: ta.AbstractSet[int],
    ) -> None:
        self.non_null: set[Value] = set()
        self.imm_types: dict[Value, type] = {}
        self.tuple_lens: dict[Value, int] = {}
        self.guarded_types: dict[Value, tuple[type, int]] = {}
        self.guarded_vsets: set[Value] = set()
        self.bound_locals: set[int] = {i for i in range(total_args) if i not in deleted_locals}
        self.deleted_locals = deleted_locals


##


_NON_NULL_ONLY_OPS: tuple[type[Op], ...] = tuple(sorted(
    NON_NULL_DEF_OPS - {BuildTuple},
    key=lambda c: c.__name__,
))

_PROVES_ARG0_ONLY_OPS: tuple[type[Op], ...] = tuple(sorted(
    PROVES_NON_NULL_ARG0_OPS - NON_NULL_DEF_OPS - {GuardType, GuardVersionSet},
    key=lambda c: c.__name__,
))


def _f_non_null_def(ctx: EntryFactCtx, op: Op) -> None:
    ctx.non_null.add(op)


def _f_build_tuple(ctx: EntryFactCtx, op: BuildTuple) -> None:
    ctx.non_null.add(op)
    ctx.tuple_lens[op] = len(op.args)


def _f_load_local(ctx: EntryFactCtx, op: LoadLocal) -> None:
    if op.index in ctx.bound_locals:
        ctx.non_null.add(op)


def _f_load_stack(ctx: EntryFactCtx, op: LoadStack) -> None:
    if op.non_null:
        ctx.non_null.add(op)


def _f_bind_local(ctx: EntryFactCtx, op: StoreLocal | SwapLocal | MaterializeLocal) -> None:
    if op.index not in ctx.deleted_locals:
        ctx.bound_locals.add(op.index)


def _f_generic(ctx: EntryFactCtx, op: Generic) -> None:
    if op.instr.opinfo.name == 'DELETE_FAST':
        ctx.bound_locals.discard(op.instr.oparg)


def _f_dup(ctx: EntryFactCtx, op: Dup) -> None:
    a0 = op.args[0]
    if a0 in ctx.non_null:
        ctx.non_null.add(op)
    if a0 in ctx.imm_types:
        ctx.imm_types[op] = ctx.imm_types[a0]
    if a0 in ctx.guarded_types:
        ctx.guarded_types[op] = ctx.guarded_types[a0]
    if a0 in ctx.guarded_vsets:
        ctx.guarded_vsets.add(op)


def _f_guard_type(ctx: EntryFactCtx, op: GuardType) -> None:
    a0 = op.args[0]
    ctx.non_null.add(a0)
    ctx.guarded_types[a0] = (op.cls, op.version)
    if type_in(op.cls, IMMUTABLE_TYPES):
        ctx.imm_types[a0] = op.cls


def _f_guard_version_set(ctx: EntryFactCtx, op: GuardVersionSet) -> None:
    a0 = op.args[0]
    ctx.non_null.add(a0)
    ctx.guarded_vsets.add(a0)


def _f_guard_tuple_len(ctx: EntryFactCtx, op: GuardTupleLen) -> None:
    a0 = op.args[0]
    ctx.non_null.add(a0)
    ctx.tuple_lens[a0] = op.size


def _f_proves_arg0(ctx: EntryFactCtx, op: Op) -> None:
    ctx.non_null.add(op.args[0])


def _f_unbox(ctx: EntryFactCtx, op: UnboxInt | UnboxFloat | UnboxNumber) -> None:
    if not getattr(op, 'maybe_null', False):
        a0 = op.args[0]
        ctx.non_null.add(a0)
        ctx.imm_types[a0] = int if isinstance(op, UnboxInt) else float


def _entry_fact_rules() -> RuleSet[EntryFactCtx, None]:
    rb: RuleBuilder[EntryFactCtx, None] = RuleBuilder(name='hoist_entry_facts')
    rb.dispatch(_NON_NULL_ONLY_OPS, _f_non_null_def)
    rb.dispatch(BuildTuple, _f_build_tuple)
    rb.dispatch(LoadLocal, _f_load_local)
    rb.dispatch(LoadStack, _f_load_stack)
    rb.dispatch((StoreLocal, SwapLocal, MaterializeLocal), _f_bind_local)
    rb.dispatch(Generic, _f_generic)
    rb.dispatch(Dup, _f_dup)
    rb.dispatch(GuardType, _f_guard_type)
    rb.dispatch(GuardVersionSet, _f_guard_version_set)
    rb.dispatch(GuardTupleLen, _f_guard_tuple_len)
    rb.dispatch(_PROVES_ARG0_ONLY_OPS, _f_proves_arg0)
    rb.dispatch((UnboxInt, UnboxFloat, UnboxNumber), _f_unbox)
    return rb.build()


default_entry_fact_matcher = define_matcher(_entry_fact_rules, module=__name__)


##


def _paths_clobber_free(
        idom: dict[Block, Block | None],
        parent: Block,
        child: Block,
) -> bool:
    """
    True iff NO path from the end of dominator `parent` to the entry of `child` (without re-entering `parent`)
    executes a clobbering op or clobbering terminator. Catches side-arm and cold `Resumed` clobbers missed by
    walking `idom` alone (`HIR-B2`).
    """

    if type(parent.term) not in NON_CLOBBERING_TERM_SET:
        return False

    seen: set[Block] = set()
    work: list[Block] = [p for p in child.preds if p in idom]
    while work:
        u = work.pop()
        if u is parent or u in seen:
            continue
        seen.add(u)
        if type(u.term) not in NON_CLOBBERING_TERM_SET:
            return False
        for op in u.ops:
            if not is_non_clobbering(op):
                return False
        for p in u.preds:
            if p in idom and p is not parent and p not in seen:
                work.append(p)
    return True


def _clear_mutable_guards(
        guarded_types: dict[Value, tuple[type, int]],
        guarded_vsets: set[Value],
) -> None:
    # Built-in C types in `IMMUTABLE_OB_TYPE_CLASSES` (e.g. `array.array`, `list`, `dict`, `bytearray`) have
    # immutable `ob_type` and `tp_version_tag`, so calls cannot invalidate their `GuardType`.
    if guarded_types:
        stale = [k for k, (cls, _) in guarded_types.items() if not type_in(cls, IMMUTABLE_OB_TYPE_CLASSES)]
        for k in stale:
            del guarded_types[k]
    guarded_vsets.clear()


def entry_facts(
        graph: Graph,
        idom: dict[Block, Block | None],
        block: Block,
        deleted_locals: ta.AbstractSet[int] = frozenset(),
        *,
        matcher: CompiledMatcher | None = None,
) -> EntryFacts:
    """
    Facts proven at the end of `block`:
    - `non_null`, `imm_types`, `tuple_lens`: monotonic/immutable facts proven along `block`'s dominator chain.
    - `guarded_types`, `guarded_vsets`: mutable type/version-set guards proven with no intervening clobber on ANY
      reachable path from the guarding dominator to `block` (immutable-`ob_type` builtin C classes survive clobbers).
    """

    chain: list[Block] = []
    cur: Block | None = block
    while cur is not None:
        chain.append(cur)
        cur = idom.get(cur)

    ctx = EntryFactCtx(graph.argcount, deleted_locals)
    imm_types = ctx.imm_types
    guarded_types = ctx.guarded_types
    guarded_vsets = ctx.guarded_vsets
    dispatch = (matcher or default_entry_fact_matcher()).table

    fwd = list(reversed(chain))
    for idx, b in enumerate(fwd):
        if idx > 0 and (guarded_types or guarded_vsets):
            if not _paths_clobber_free(idom, fwd[idx - 1], b):
                _clear_mutable_guards(guarded_types, guarded_vsets)

        for phi in b.phis:
            if phi.type is not None and type_in(phi.type, IMMUTABLE_TYPES):
                imm_types[phi] = phi.type

        for op in b.ops:
            if not is_non_clobbering(op):
                _clear_mutable_guards(guarded_types, guarded_vsets)
            if op.type is not None and type_in(op.type, IMMUTABLE_TYPES):
                imm_types[op] = op.type

            fn = dispatch.get(type(op))
            if fn is not None:
                fn(ctx, op)

    return EntryFacts(
        ctx.non_null,
        imm_types,
        ctx.tuple_lens,
        guarded_types,
        guarded_vsets,
    )
