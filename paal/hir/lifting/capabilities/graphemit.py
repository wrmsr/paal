"""
Layer-1 lifting capability: `GraphEmitter` interface and `StandardGraphEmitter` implementation.

Owns the HIR `Graph` under construction, current insertion `Block`, op emission, object pinning, vault class
assumptions, and transactional `GraphMark` rollback for speculative inlining/splitting attempts.
"""
import abc
import typing as ta

from ....utils import dataclasses as dc
from ....utils.abstract import Abstract
from ....workers.threads import is_scratch_thread
from ...ir import ops as _ops
from ...ir.graphs import Block
from ...ir.graphs import Graph
from ...ir.graphs import Return
from ...ir.ops import Close
from ...ir.ops import Dup
from ...ir.ops import Generic
from ...ir.ops import MaterializeLocal
from ...ir.ops import Op
from ...ir.ops import Release
from ...ir.ops import SetFuncAttr
from ...ir.ops import StoreLocal
from ...ir.ops import SwapLocal
from ...ir.optraits import CALL_OPS
from ...ir.values import Value
from .inliningstate import InliningState


##


_UNESCAPED_LOCAL_FUNC_OPS = frozenset({
    StoreLocal,
    SwapLocal,
    Release,
    Close,
    Dup,
    MaterializeLocal,
})

_VARKW_CLOBBER_OPS = CALL_OPS | frozenset({
    _ops.StoreDictItem,
    _ops.DictPop,
    Generic,
    _ops.Leaf,
    _ops.CallGetter,
    _ops.CallMapCtor,
})


@dc.dataclass(frozen=True, slots=True)
class GraphMark:
    """Rollback watermark over `GraphEmitter`'s current block, ops, pins, class assumptions, and blocks."""

    start: Block = dc.field() | dc.field_options(repr_fn='short')
    ops_mark: int
    pins_mark: int
    assumptions_mark: int
    blocks_mark: int


class GraphEmitter(Abstract):
    """Leaf HIR graph builder: current block, op emission, pinning, assumptions, and transactional rollback."""

    @property
    @abc.abstractmethod
    def graph(self) -> Graph:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def cur(self) -> Block:
        raise NotImplementedError

    @cur.setter
    @abc.abstractmethod
    def cur(self, value: Block) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def init_graph(self, graph: Graph) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def dispose_graph(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def emit(self, op: Op) -> Op:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_at(self, op: Op, *, block: Block | None = None) -> Op:
        raise NotImplementedError

    @abc.abstractmethod
    def pin(self, obj: object) -> None:
        """Keep `obj` alive for as long as the code made from the graph: it is named there by address."""

        raise NotImplementedError

    @abc.abstractmethod
    def record_class_assumption(
            self,
            kind: str,
            cls: type,
            attr: str,
            expected: object = None,
            *,
            flag: bool = False,
            extra_obj: object = None,
            extra_str: str = '',
    ) -> None:
        """Record a class-level MRO lookup baked behind a type-version guard for vault load-time validation."""

        raise NotImplementedError

    @abc.abstractmethod
    def pin_synth_tuple(self, tup: tuple[ta.Any, ...]) -> None:
        """
        Pin a compile-synthesized tuple without retaining a scratch-allocated tuple on `paal-scratch`: on scratch
        threads, elements are pinned and the tuple is reconstructed on the clean heap.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def mark(self) -> GraphMark:
        raise NotImplementedError

    @abc.abstractmethod
    def rollback(self, mark: GraphMark) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def is_local_func_unescaped(self, fn_val: Value, *, observed: bool) -> bool:
        """Whether `fn_val` (from MAKE_FUNCTION) has never escaped to any call, heap store, or container."""

        raise NotImplementedError


class StandardGraphEmitter(GraphEmitter):
    """Concrete Layer-1 `GraphEmitter` implementation (zero upward collaborator references)."""

    def __init__(self, inlining_state: InliningState) -> None:
        super().__init__()

        self._inlining_state = inlining_state
        self._graph: Graph = None  # type: ignore[assignment]
        self._cur: Block = None  # type: ignore[assignment]

    @property
    def graph(self) -> Graph:
        return self._graph

    @property
    def cur(self) -> Block:
        return self._cur

    @cur.setter
    def cur(self, value: Block) -> None:
        self._cur = value

    def init_graph(self, graph: Graph) -> None:
        self._graph = graph

    def dispose_graph(self) -> None:
        graph = self._graph
        if graph is not None:
            self._graph = None  # type: ignore[assignment]
            graph.dispose()

    def emit(self, op: Op) -> Op:
        return self.emit_at(op)

    def emit_at(self, op: Op, *, block: Block | None = None) -> Op:
        fresh = self._inlining_state.fresh_varkw_dicts
        if fresh and type(op) in _VARKW_CLOBBER_OPS:
            fresh.clear()
        self._graph.add(op)
        (block if block is not None else self._cur).ops.append(op)
        return op

    def pin(self, obj: object) -> None:
        self._graph.pins.append(obj)

    def record_class_assumption(
            self,
            kind: str,
            cls: type,
            attr: str,
            expected: object = None,
            *,
            flag: bool = False,
            extra_obj: object = None,
            extra_str: str = '',
    ) -> None:
        self._graph.class_assumptions.append((kind, cls, attr, expected, flag, extra_obj, extra_str))

    def pin_synth_tuple(self, tup: tuple[ta.Any, ...]) -> None:
        graph = self._graph
        if is_scratch_thread():
            for item in tup:
                graph.pins.append(item)
            graph.synth_tuples.add(id(tup))
        else:
            graph.pins.append(tup)

    def mark(self) -> GraphMark:
        start = self._cur
        return GraphMark(
            start=start,
            ops_mark=len(start.ops),
            pins_mark=len(self._graph.pins),
            assumptions_mark=len(self._graph.class_assumptions),
            blocks_mark=len(self._graph.blocks),
        )

    def rollback(self, mark: GraphMark) -> None:
        self._cur = mark.start
        mark.start.term = None
        del mark.start.ops[mark.ops_mark:]
        del self._graph.pins[mark.pins_mark:]
        del self._graph.class_assumptions[mark.assumptions_mark:]
        self._graph.truncate_blocks(mark.blocks_mark)

    def is_local_func_unescaped(self, fn_val: Value, *, observed: bool) -> bool:
        if observed:
            return False

        for blk in self._graph.blocks:
            for op in blk.ops:
                if fn_val not in op.args:
                    continue
                if type(op) in _UNESCAPED_LOCAL_FUNC_OPS:
                    continue
                if isinstance(op, SetFuncAttr) and op.args[0] is fn_val and fn_val not in op.args[1:]:
                    continue
                return False

            if isinstance(blk.term, Return) and blk.term.value is fn_val:
                return False

        return True
