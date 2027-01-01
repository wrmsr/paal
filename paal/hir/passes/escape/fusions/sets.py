"""Ephemeral set-operation peephole fusion rules (`dst |= a - b`, `len(a & b)`)."""
from .....utils.cached import locked_cached_nullary
from ....ir.graphs import Block
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Dup
from ....ir.ops import GuardType
from ....ir.ops import Length
from ....ir.ops import LoadLocal
from ....ir.ops import Null
from ....ir.ops import Op
from ....ir.ops import SetAndLen
from ....ir.ops import SetBinop
from ....ir.ops import SetIorSub
from ....ir.values import Value
from ....matching import FusionContext
from ....matching import FusionRule
from ....matching import FusionRuleSet
from ....matching import find_sole_kill_index
from ....matching import scrub_drops_in_range


##


_SET_PURE_BETWEEN: frozenset[type[Op]] = frozenset((
    Const,
    ConstInt,
    ConstFloat,
    ConstBool,
    Null,
    LoadLocal,
    Dup,
))


class SetIorSubFusion(FusionRule):
    """Fuse `sub = SetBinop('sub', [a, b])` -> `SetBinop('ior', [dst, sub])` + kill -> `SetIorSub(dst, a, b)`."""

    @property
    def name(self) -> str:
        return 'set-ior-sub'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (SetBinop,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if not (
            isinstance(op, SetBinop) and
            op.op == 'sub' and
            op.state is not None and
            op.state.callee is None and
            ctx.uses.is_block_local(op, block)
        ):
            return None

        j = -1
        del_between: set[int] = set()
        hoist_gt: list[int] = []
        defined_between: set[Value] = set()
        for m in range(idx + 1, len(block.ops)):
            mop = block.ops[m]
            if (
                isinstance(mop, SetBinop) and
                mop.op == 'ior' and
                mop.args[1] is op and
                mop.args[0] is not op and
                mop.args[0] not in defined_between
            ):
                j = m
                break
            if isinstance(mop, GuardType) and (mop.cls is set or mop.cls is frozenset) and mop.args[0] is op:
                del_between.add(m)
                continue
            if (
                isinstance(mop, GuardType) and
                mop.cls is set and
                mop.args[0] not in defined_between and
                mop.args[0] is not op
            ):
                hoist_gt.append(m)
                continue
            if isinstance(mop, Close) and mop.args[0] is not op:
                continue
            if (
                type(mop) in _SET_PURE_BETWEEN and
                mop.state is None and
                not any(a is op for a in mop.args)
            ):
                defined_between.add(mop)
                continue
            return None

        if j < 0:
            return None

        consumer = block.ops[j]
        dst = consumer.args[0]
        if any(
            isinstance(block.ops[m], Close) and block.ops[m].args[0] is dst
            for m in range(idx + 1, j)
        ):
            return None
        if any(block.ops[m].args[0] is not dst for m in hoist_gt):
            return None

        kill_idx = find_sole_kill_index(block.ops, j + 1, op)
        if kill_idx < 0:
            return None

        fused: Op = SetIorSub(
            args=[dst, op.args[0], op.args[1]],
            state=op.state,
        )
        ctx.graph.add(fused)
        scrub_drops_in_range(ctx.graph, block.ops, j + 1, kill_idx, op)

        hoisted_ops: list[Op] = []
        hoist_set = set(hoist_gt)
        for m in hoist_gt:
            gt_op = block.ops[m]
            gt_op.state = op.state
            hoisted_ops.append(gt_op)

        mid_ops = [
            block.ops[m] for m in range(idx + 1, j)
            if m not in del_between and m not in hoist_set
        ]
        after_ops = [block.ops[m] for m in range(j + 1, len(block.ops)) if m != kill_idx]
        block.ops[idx:] = [*hoisted_ops, fused, *mid_ops, *after_ops]

        ctx.graph.replace({consumer: fused})
        ctx.uses.drop(op)
        ctx.uses.transfer(consumer, fused)
        return idx + len(hoisted_ops) + 1


class SetAndLenFusion(FusionRule):
    """Fuse `inter = SetBinop('and', [a, b])` -> `Length(set, [inter])` + kill -> `SetAndLen(a, b)`."""

    @property
    def name(self) -> str:
        return 'set-and-len'

    @property
    def producer_types(self) -> tuple[type[Op], ...]:
        return (SetBinop,)

    def try_fuse(self, ctx: FusionContext, block: Block, idx: int, op: Op) -> int | None:
        if not (
            isinstance(op, SetBinop) and
            op.op == 'and' and
            op.state is not None and
            op.state.callee is None and
            ctx.uses.is_block_local(op, block)
        ):
            return None

        j = -1
        del_between: set[int] = set()
        for m in range(idx + 1, len(block.ops)):
            mop = block.ops[m]
            if isinstance(mop, Length) and (mop.kind is set or mop.kind is frozenset) and mop.args[0] is op:
                j = m
                break
            if isinstance(mop, GuardType) and (mop.cls is set or mop.cls is frozenset) and mop.args[0] is op:
                del_between.add(m)
                continue
            if isinstance(mop, Close) and mop.args[0] is not op:
                continue
            if (
                type(mop) in _SET_PURE_BETWEEN and
                mop.state is None and
                not any(a is op for a in mop.args)
            ):
                continue
            return None

        if j < 0:
            return None

        consumer = block.ops[j]
        kill_idx = find_sole_kill_index(block.ops, j + 1, op)
        if kill_idx < 0:
            return None

        fused: Op = SetAndLen(
            args=[op.args[0], op.args[1]],
            state=op.state,
        )
        ctx.graph.add(fused)
        scrub_drops_in_range(ctx.graph, block.ops, j + 1, kill_idx, op)

        mid_ops = [block.ops[m] for m in range(idx + 1, j) if m not in del_between]
        after_ops = [block.ops[m] for m in range(j + 1, len(block.ops)) if m != kill_idx]
        block.ops[idx:] = [fused, *mid_ops, *after_ops]

        ctx.graph.replace({consumer: fused})
        ctx.uses.drop(op)
        ctx.uses.transfer(consumer, fused)
        return idx + 1


@locked_cached_nullary
def default_set_fusions() -> FusionRuleSet:
    return FusionRuleSet.of(
        SetIorSubFusion(),
        SetAndLenFusion(),
        name='set_fusions',
    )
