"""
The optimizing tier.

Distinct from the baseline tier, but sharing its front-end (decode -> the CFG/recipe IR) and its back-end (MIR -> native
via pyqbe/pyasm). Where the baseline is a dumb, correct, eager-localsplus 1:1 executor whose job is to *enable* this
tier, the opto tier is free to specialize and rearrange the profiled code however it likes - its only obligation is that
it can always fall back to the baseline or to ceval.

This first carveout establishes the tier boundary and its *policy*: given a code object plus the type feedback the
baseline recorded, it recompiles with the optimizations on - register decoupling (values kept in machine registers off
localsplus) and feedback-driven specialization (guarded unboxed int/float arithmetic, int comparison, and the method
inline cache). Each fast path carries an inline deopt to the generic lowering today; the deopt-to-ceval escape hatch
(paal._rt's sentinel, see docs/22) is the mechanism the fuller optimizer - trace formation, CFG explosion, guard/rebox
elimination across ops - will use as it grows here. The baseline tier does none of this; it stays the worrystone.
"""
import dataclasses as dc
import types
import typing as ta

from ..baseline.codegen import build_compiled
from ..baseline.codegen import codegen
from ..baseline.frontend import UnsupportedError
from ..compiler import CompileFailure
from ..compiler import CompileResult
from ..compiler import format_instructions
from ..feedback import FeedbackBuffer
from ..targets import Target
from ..targets import get_native_target


##


class OptoCompiler:
    """The optimizing tier's runtime-facing compiler: (code, recorded feedback) -> an optimized native CodeMemory."""

    def __init__(self, *, target: Target | None = None, registers: bool = True) -> None:
        super().__init__()

        self._target = target if target is not None else get_native_target()
        # register decoupling is part of the optimizing policy (the baseline never uses it); on by default here.
        self._registers = registers

    def compile(
            self,
            code: types.CodeType,
            *,
            feedback: FeedbackBuffer,
            callee_feedback: ta.Callable[[types.CodeType], FeedbackBuffer | None] | None = None,
            resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
            allow_cold: bool = True,
            despecialize: frozenset[int] | None = None,
            global_forms: ta.Mapping[int, str] | None = None,
            global_dicts: tuple[int, int] | None = None,
    ) -> CompileResult:
        # `feedback` is the buffer the baseline recorded while the function ran hot; the opto tier specializes on it.
        # `callee_feedback` looks up another code object's recorded feedback - how an inlined callee's spliced body gets
        # its own specialization plan (see codegen._specialize_inline_plan).
        try:
            cg = codegen(
                code,
                target=self._target,
                registers=self._registers,
                specialize=feedback,
                callee_feedback=callee_feedback,
                resolve_code=resolve_code,
                allow_cold=allow_cold,
                global_forms_hint=global_forms,
                global_dicts_hint=global_dicts,
                despecialize=despecialize,
            )
        except UnsupportedError as e:
            return CompileFailure(
                reason=e.reason,
                detail=e.detail,
                instructions=format_instructions(code),
            )

        # Carry the consumed feedback buffer forward into the optimized metadata. Load-bearing beyond observability:
        # a *caller's* later opto compile finds an inline candidate's recorded feedback through the candidate's
        # compiled metadata - which, once the candidate has itself tiered up, is THIS metadata. (It also keeps the
        # buffer pinned for the optimized code's lifetime, and get_type_feedback() working after tier-up.)
        return build_compiled(
            code,
            dc.replace(
                cg,
                feedback=feedback,
            ),
            kind='optimized',
        )
