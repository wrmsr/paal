# ruff: noqa: S101
"""Despecialized calls in a batch where a callee may gain or lose a frameless entry."""
import contextlib
import dis
import typing as ta

from ... import _rt
from ..ir.graphs import Graph
from ..ir.ops import CallKnown
from ..lowering.framelessplan import can_frameless
from ..lowering.framelessplan import frameless_waiting_states
from ..lowering.framelessplan import is_frameless_op_allowed
from ..lowering.framelessplan import unboxed_waiting_states
from ..profiling.profile import EmptyProfile
from ..runtime.compiling import Inputs
from ..runtime.compiling import build_graph
from ..runtime.compiling import plan_sites
from ..testing import drive
from ..testing import hir_session


##


def _leaf(x: int) -> int:
    return x + 1


def _caller(x: object, y: object) -> int:
    return x is y or _leaf(1)


async def _coro(x: int) -> int:
    return x


async def _await_coro(x: int) -> int:
    return await _coro(x)


@contextlib.contextmanager
def _settled_call(fn: ta.Any) -> ta.Iterator[tuple[Graph, CallKnown]]:
    _rt.set_thread_disabled(True)
    try:
        code = fn.__code__
        off, = (i.offset for i in dis.get_instructions(code) if i.opname == 'CALL')
        dicts = (fn.__globals__, fn.__builtins__)
        sites = frozenset({off})
        plans = plan_sites(code, EmptyProfile(), global_dicts=(id(dicts[0]), id(dicts[1])), despecialize=sites)
        graph = build_graph(code, Inputs(dicts=dicts, site_plans=plans, despecialize=sites))
        try:
            op, = (op for b in graph.reachable() for op in b.ops if isinstance(op, CallKnown))
            yield graph, op
        finally:
            graph.dispose()
    finally:
        _rt.set_thread_disabled(False)


def test_despecialized_known_call_uses_boxed_fallback() -> None:
    with hir_session(direct_entries=True, fresh=True):
        # Before the target is published, neither convention should ask to recompile the caller later.
        with _settled_call(_caller) as (graph, op):
            assert _rt.state_unboxed_sig(op.state_addr) == 0
            assert not unboxed_waiting_states(graph, _caller.__code__)
            assert not frameless_waiting_states(graph, _caller.__code__)

        # The previous generation may still be installed as all the replacements are compiled.
        drive(_leaf, [(1,), (3,)])
        with _settled_call(_caller) as (graph, op):
            assert _rt.state_unboxed_sig(op.state_addr) > 0
            assert is_frameless_op_allowed(op, self_code_addr=id(_caller.__code__))
            assert not can_frameless(graph, _caller.__code__)
            assert not op.unboxed_sig


def test_despecialized_await_keeps_the_send_loop() -> None:
    def run() -> None:
        _coro(1).send(None)  # drive catches StopIteration

    with hir_session(direct_entries=True, fresh=True):
        drive(run, [()], until=_coro)
        with _settled_call(_await_coro) as (graph, op):
            assert _rt.state_frameless_status(op.state_addr) == 1
            assert not op.await_coro
            assert not frameless_waiting_states(graph, _await_coro.__code__)
