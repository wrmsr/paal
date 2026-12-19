"""Compiled block-terminator control-kind keyed dispatch rules for `ControlLifter.block`."""
import typing as ta

from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedInstr
from ...ir.graphs import Term
from ...matching import RuleBuilder
from ...matching import RuleSet
from ...matching import define_matcher
from ..errors import HirUnsupportedError
from ..inlining.common import LiftInstrFn


if ta.TYPE_CHECKING:
    from .control import ControlLifter

    _TermCtx: ta.TypeAlias = tuple[ControlLifter, DecodedBlock, LiftInstrFn]
else:
    _TermCtx: ta.TypeAlias = tuple[ta.Any, DecodedBlock, ta.Any]


##


_rb: RuleBuilder[_TermCtx, Term] = RuleBuilder(
    name='lifter_control',
    dispatch_by=('opinfo', 'control'),
    infallible=True,
)


@_rb.on_key('next')
def _r_next(ctx: _TermCtx, last: DecodedInstr) -> Term:
    return ctx[0].term_next(ctx[1], last, ctx[2])


@_rb.on_key('jump')
def _r_jump(ctx: _TermCtx, last: DecodedInstr) -> Term:
    return ctx[0].term_jump(ctx[1], last)


@_rb.on_key('return')
def _r_return(ctx: _TermCtx, last: DecodedInstr) -> Term:
    return ctx[0].term_return(ctx[1], last)


@_rb.on_key('branch')
def _r_branch(ctx: _TermCtx, last: DecodedInstr) -> Term:
    return ctx[0].branch(ctx[1], last)


@_rb.on_key('for_iter')
def _r_for_iter(ctx: _TermCtx, last: DecodedInstr) -> Term:
    return ctx[0].for_iter(ctx[1], last)


@_rb.on_key('yield')
def _r_yield(ctx: _TermCtx, last: DecodedInstr) -> Term:
    return ctx[0].yield_term(ctx[1], last)


@_rb.on_key('send')
def _r_send(ctx: _TermCtx, last: DecodedInstr) -> Term:
    return ctx[0].send_term(ctx[1], last)


@_rb.on_key('raise', 'reraise')
def _r_raise(ctx: _TermCtx, last: DecodedInstr) -> Term:
    return ctx[0].term_raise(ctx[1], last)


@_rb.on_default()
def _r_unsupported(ctx: _TermCtx, last: DecodedInstr) -> Term:
    raise HirUnsupportedError('control', f'{last.opinfo.name} at {last.offset}')


_DEFAULT_CONTROL_RULES: RuleSet[_TermCtx, Term] = _rb.build()


def default_control_rules() -> RuleSet[_TermCtx, Term]:
    return _DEFAULT_CONTROL_RULES


default_control_matcher = define_matcher(default_control_rules, module=__name__)
