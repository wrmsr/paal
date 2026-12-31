"""
Layer-2 lifting capability: `CompilePolicy` interface and `StandardCompilePolicy` implementation.

Read-only compilation flags, environment settings, external callbacks, runtime frameless/unboxed caches,
and site-level policy checks (`use_managed_dict`, `can_call_out`, `runs_no_python`).
"""
import abc
import types
import typing as ta

from .... import _rt
from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....utils.abstract import Abstract
from ...profiling.kinds.callees import Callees
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.receivers import Receivers
from ...profiling.profile import Profile
from ..plans import CallPlans
from ..tracking import SplicedSites
from .constants import _NO_PYTHON
from .constants import _STOPITERATION_ERROR
from .inliningstate import InliningConfig
from .inputs import LiftCallbacks
from .inputs import LiftEnvironment
from .inputs import LiftFeedback
from .inputs import LiftTarget
from .scopes import LiftScopeStack


if ta.TYPE_CHECKING:
    from ...ir.ops import UnboxedRetShape


##


class CompilePolicy(Abstract):
    """Read-only compile configuration, callbacks, runtime state caches, and site policy queries."""

    @property
    @abc.abstractmethod
    def nlocalsplus(self) -> int:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def observed(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def rereads(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def speculates(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def direct_entries(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def dicts(self) -> tuple[dict, dict] | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def watched(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def spliced(self) -> SplicedSites:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def profiles(self) -> ta.Callable[[types.CodeType], Profile | None] | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def plan_callee(
            self,
    ) -> ta.Callable[[types.CodeType, Profile, DecodedCode], tuple[CallPlans, ta.Sequence[object]]] | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def runnable(self) -> ta.Callable[[DecodedInstr], bool] | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def calls_python(self) -> ta.Callable[[DecodedInstr], bool] | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def check_abort(self) -> ta.Callable[[], None] | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def allow_instrumented(self) -> bool:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def inlining(self) -> InliningConfig:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def no_splice(self) -> ta.AbstractSet[int]:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def is_recording(self) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def is_counted_splice(self, offset: int) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def inlining_limits(self) -> tuple[int, int, int, int, int]:
        raise NotImplementedError

    @abc.abstractmethod
    def is_state_frameless(self, state_addr: int) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def state_unboxed_sig(self, state_addr: int) -> int:
        raise NotImplementedError

    @abc.abstractmethod
    def lookup_unboxed_ret_shape(self, state_addr: int, expected_sig: int) -> UnboxedRetShape | None:
        raise NotImplementedError

    @abc.abstractmethod
    def use_managed_dict(self, instr: DecodedInstr, cls: type) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def can_call_out(self, instr: DecodedInstr) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def runs_no_python(self, instr: DecodedInstr) -> bool:
        raise NotImplementedError


class StandardCompilePolicy(CompilePolicy):
    """Concrete Layer-2 `CompilePolicy` depending strictly downward on `LiftScopeStack`."""

    def __init__(
            self,
            target: LiftTarget,
            feedback: LiftFeedback,
            env: LiftEnvironment,
            callbacks: LiftCallbacks,
            *,
            inlining_config: InliningConfig,
            scopes: LiftScopeStack,
    ) -> None:
        super().__init__()

        self._nlocalsplus = target.nlocalsplus
        self._observed = env.observed
        self._speculates = env.speculates
        self._direct_entries = env.direct_entries
        self._dicts = env.dicts
        self._watched = env.watched and env.dicts is not None
        self._allow_instrumented = env.allow_instrumented
        self._inlining = inlining_config
        self._no_splice: frozenset[int] = frozenset(env.no_splice) if env.no_splice else frozenset()

        self._spliced = feedback.spliced
        self._profiles = feedback.profiles
        rec = feedback.recording
        self._is_recording = rec is not None and bool(rec.probes)
        self._counted_splice_offsets: ta.AbstractSet[int] = (
            rec.only.get('executions', frozenset())
            if self._is_recording and rec is not None else
            frozenset()
        )

        self._plan_callee = callbacks.plan_callee
        self._runnable = callbacks.runnable
        self._calls_python = callbacks.calls_python
        self._check_abort = callbacks.check_abort
        self._frameless_cache = callbacks.frameless_cache
        self._unboxed_sig_cache = callbacks.unboxed_sig_cache
        self._unboxed_shapes = callbacks.unboxed_shapes

        self._scopes = scopes

    @property
    def nlocalsplus(self) -> int:
        return self._nlocalsplus

    @property
    def observed(self) -> bool:
        return self._observed

    @property
    def rereads(self) -> bool:
        return not self._observed

    @property
    def speculates(self) -> bool:
        return self._speculates

    @property
    def direct_entries(self) -> bool:
        return self._direct_entries

    @property
    def dicts(self) -> tuple[dict, dict] | None:
        return self._dicts

    @property
    def watched(self) -> bool:
        return self._watched

    @property
    def spliced(self) -> SplicedSites:
        return self._spliced

    @property
    def profiles(self) -> ta.Callable[[types.CodeType], Profile | None] | None:
        return self._profiles

    @property
    def plan_callee(
            self,
    ) -> ta.Callable[[types.CodeType, Profile, DecodedCode], tuple[CallPlans, ta.Sequence[object]]] | None:
        return self._plan_callee

    @property
    def runnable(self) -> ta.Callable[[DecodedInstr], bool] | None:
        return self._runnable

    @property
    def calls_python(self) -> ta.Callable[[DecodedInstr], bool] | None:
        return self._calls_python

    @property
    def check_abort(self) -> ta.Callable[[], None] | None:
        return self._check_abort

    @property
    def allow_instrumented(self) -> bool:
        return self._allow_instrumented

    @property
    def inlining(self) -> InliningConfig:
        return self._inlining

    @property
    def no_splice(self) -> ta.AbstractSet[int]:
        return self._no_splice

    @property
    def is_recording(self) -> bool:
        return self._is_recording

    def is_counted_splice(self, offset: int) -> bool:
        return offset in self._counted_splice_offsets

    def inlining_limits(self) -> tuple[int, int, int, int, int]:
        cfg = self._inlining
        return (
            cfg.max_unconditional_callouts,
            cfg.max_mono_callouts,
            cfg.max_conditional_callouts,
            cfg.max_loop_callouts,
            cfg.max_varargs_wrapper_ops,
        )

    def is_state_frameless(self, state_addr: int) -> bool:
        cache = self._frameless_cache
        if cache is not None:
            cached = cache.get(state_addr)
            if cached is not None:
                return cached
            res = _rt.state_frameless_status(state_addr) == 1
            cache[state_addr] = res
            return res

        return _rt.state_frameless_status(state_addr) == 1

    def state_unboxed_sig(self, state_addr: int) -> int:
        cache = self._unboxed_sig_cache
        if cache is not None:
            cached = cache.get(state_addr)
            if cached is not None:
                return cached
            res = _rt.state_unboxed_sig(state_addr)
            cache[state_addr] = res
            return res

        return _rt.state_unboxed_sig(state_addr)

    def lookup_unboxed_ret_shape(self, state_addr: int, expected_sig: int) -> UnboxedRetShape | None:
        shapes = self._unboxed_shapes
        if shapes is None:
            return None
        return shapes.lookup(state_addr, expected_sig)

    def use_managed_dict(self, instr: DecodedInstr, cls: type) -> bool:
        scopes = self._scopes
        root_md = scopes.root.managed_dict
        inline = scopes.inline
        if inline is None:
            if instr.offset in root_md:
                return True
        elif inline.call_state.instr.offset in root_md or instr.offset in scopes.managed_dict:
            return True

        return _rt.type_keys_overflowed(cls)

    def can_call_out(self, instr: DecodedInstr) -> bool:
        scopes = self._scopes
        inline = scopes.inline
        if inline is None:
            return True
        if inline.resumed is None or self._observed:
            return False

        prof = scopes.profile
        callee = prof.read(Callees, instr.offset)
        if callee is not None:
            return callee.kind != 'never'
        seen = prof.read(OperandTypes, instr.offset)
        if seen is not None:
            return all(s.types > 0 for s in seen)
        recv = prof.read(Receivers, instr.offset)
        if recv is not None:
            return recv.things > 0
        return True

    def runs_no_python(self, instr: DecodedInstr) -> bool:
        name = instr.opinfo.name
        return name in _NO_PYTHON or (name == 'CALL_INTRINSIC_1' and instr.oparg == _STOPITERATION_ERROR)
