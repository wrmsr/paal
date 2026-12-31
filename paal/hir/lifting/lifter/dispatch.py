"""
Internal instruction-dispatch context (`InstrRuleCtx`) for `instrrules.py`.

Holds the narrow lifting rule families and dispatch table with zero reference back to `Lifter` so `Lifter` exposes
only its narrow public API (`lift`, `dispose_graph`) while remaining strictly acyclic under GC-disabled refcounting.
"""
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ..capabilities.constants import _SPECULATED
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..errors import HirUnsupportedError
from ..tracking import NotInlinedError


if ta.TYPE_CHECKING:
    from ...profiling.recording import Recorder
    from ..attributes import AttributeRules
    from ..builtins import BuiltinRules
    from ..calls import CallRules
    from ..inlining import Inliner
    from ..leaves import LeafRules
    from .arith import ArithLifter
    from .containers import ContainerAndOpLifter
    from .locals import LocalsLifter


##


class InstrRuleCtx:
    """Internal dispatch context handed to opcode-keyed lifting rules (`instrrules.py`)."""

    __slots__ = (
        'graph',
        'scopes',
        'policy',
        'frames',
        'effects',
        'locals',
        'leaves',
        'recorder',
        'attributes',
        'builtins',
        'calls',
        'arith',
        'containers',
        'inliner',
        '_instr_table',
        '_instr_fallback',
        '__weakref__',
    )

    def __init__(
            self,
            *,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            effects: FrameEffects,
            locals_: LocalsLifter,
            leaves: LeafRules,
            recorder: Recorder | None,
            attributes: AttributeRules,
            builtins: BuiltinRules,
            calls: CallRules,
            arith: ArithLifter,
            containers: ContainerAndOpLifter,
            inliner: Inliner,
            instr_table: ta.Mapping[str, ta.Callable[[InstrRuleCtx, DecodedInstr], None]],
            instr_fallback: ta.Callable[[InstrRuleCtx, DecodedInstr], None] | None,
    ) -> None:
        super().__init__()

        self.graph = graph
        self.scopes = scopes
        self.policy = policy
        self.frames = frames
        self.effects = effects
        self.locals = locals_
        self.leaves = leaves
        self.recorder = recorder
        self.attributes = attributes
        self.builtins = builtins
        self.calls = calls
        self.arith = arith
        self.containers = containers
        self.inliner = inliner
        self._instr_table = instr_table
        self._instr_fallback = instr_fallback

    def lift_instr(self, instr: DecodedInstr) -> None:
        scopes = self.scopes
        name = instr.opinfo.name
        code_id = id(scopes.code)
        if scopes.null_done is not None:
            done, scopes.null_done = scopes.null_done, None
            if done != (code_id, instr.offset) or name != 'PUSH_NULL':
                raise HirUnsupportedError('fused', f'{name} at {instr.offset} follows a read that took its PUSH_NULL')
            return

        if (code_id, instr.offset) in scopes.taken:
            scopes.taken.discard((code_id, instr.offset))
            return

        if self.recorder is not None:
            self.recorder.before(instr)

        if instr.offset in scopes.despecialized and name in _SPECULATED:
            if name == 'CALL' and self.calls.call(instr, self.lift_instr, speculate=False):
                return
            if name == 'CALL_KW' and self.calls.call_kw(instr):
                return
            if scopes.inline is None:
                self.leaves.as_itself(instr)
                return
            raise NotInlinedError('callee site despecialized')

        fn = self._instr_table.get(name)
        if fn is not None:
            fn(self, instr)
        elif (fb := self._instr_fallback) is not None:
            fb(self, instr)
