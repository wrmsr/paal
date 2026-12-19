"""
Shared site-feedback readout types for the site planners (paal.sites) and engine profiles (paal.hir.profiling.reading).
"""
import builtins
import ctypes as ct
import types
import typing as ta

from .utils import dataclasses as dc


##


# opcodes whose single feedback word records the callee's code object instead of an operand type (docs/43)
CALLEE_OPS: frozenset[str] = frozenset({
    'CALL',
    'CALL_KW',
})


@dc.dataclass(frozen=True, slots=True)
class TypeFeedback:
    """A readout of one observed operand."""

    state: str                          # 'unobserved' | 'monomorphic' | 'bimorphic' | 'polymorphic'
    type: builtins.type | None = None   # the observed type when monomorphic and still resolvable
    type2: builtins.type | None = None  # the second type when bimorphic (a bimorphic site's `type` is the first)
    code: types.CodeType | None = None  # a CALL site's: the callee's code, when monomorphic and resolvable
    builtin: ta.Any = None              # a CALL site's: one of KNOWN_BUILTINS, when that was the callable
    bound: bool = False                 # a CALL site's: the callable was a bound method of a function running `code`
    addr: int = 0                       # a CALL site's: the recorded address when it resolved to nothing (docs/50)
    receiver: builtins.type | None = None  # a LOAD_ATTR site's: the one class the receiver was, itself (docs/52)
    # a CALL site's: the callable was an instance of `type` (not a function, class or builtin - a weakref, a callable
    # object; docs/53)
    instance: bool = False
    # a CALL site's: the callable was a builtin_function_or_method - a builtin or a bound builtin method - whichever one
    # (docs/54: called directly)
    c_function: bool = False

    @property
    def is_monomorphic(self) -> bool:
        return self.state == 'monomorphic'


@dc.dataclass(frozen=True, slots=True)
class SiteFeedback:
    """A readout of one instrumented site: its op and one TypeFeedback per operand (stack order)."""

    offset: int                         # the site's bytecode offset
    op: str                             # the instrumented opcode name
    operands: tuple[TypeFeedback, ...]  # one per size-1 input (BINARY_OP: (left, right))

    @property
    def is_monomorphic(self) -> bool:
        return bool(self.operands) and all(o.is_monomorphic for o in self.operands)

    @property
    def left(self) -> TypeFeedback:
        return self.operands[0]

    @property
    def right(self) -> TypeFeedback:
        return self.operands[1]


class Readout(ta.Protocol):
    """What the site planners (paal.sites) ask of an engine's profile: each site's readout, by bytecode offset."""

    def readout(
            self,
            resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
    ) -> dict[int, SiteFeedback]:
        ...


def _cfunction_def(fn: ta.Any) -> int:
    # the PyMethodDef address of a builtin_function_or_method (PyCFunctionObject.m_ml), read where the layout says
    from .cpy.layout import object_layout  # noqa: PLC0415  (the runtime extension; imported lazily)

    return ct.c_void_p.from_address(id(fn) + object_layout().cfunction_ml_offset).value or 0


# The builtin functions a CALL site's feedback resolves (docs/50): a recorded method-definition address is compared with
# these - never dereferenced. Each is static for the life of the process.
KNOWN_BUILTINS: ta.Mapping[int, ta.Any] = frozendict({
    _cfunction_def(builtins.isinstance): builtins.isinstance,
    _cfunction_def(builtins.len): builtins.len,
})
