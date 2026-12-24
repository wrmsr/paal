"""
What a call called (CALL, CALL_KW): the one thing, or that there were several.

One word, and five things a callable can be recorded as - by what is the same from call to call, not by the
object, which for a bound method is made anew at every read:

- a plain function: its code object (a function is one of any number over a code object; the plan guards it);
- a bound method of a plain function: that function's code object, marked;
- a builtin function or bound builtin method: its method definition, marked - static for the process's life;
- a class called as `type` calls one - its metaclass `type`, or one with no `__call__` of its own: the class;
- anything else - an instance with a `__call__`, a weakref, a method descriptor: its type, marked.
"""
import types
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Ty
from ....utils import dataclasses as dc
from ...ir.ops import Const
from ...ir.values import Value
from ...lowering.assets import RuntimeAssets
from ...lowering.mirstate import MirEmitter
from ..emitting import IMPURE_TUPLE
from ..emitting import SEVERAL
from ..emitting import is_pure_key_const_tuple
from ..emitting import record_now
from ..emitting import static_type
from ..probes import Lookup
from ..probes import Probe
from ..probes import kind


##


# What a word holds besides an address, in bits 1 and 2 (bit 0 is SEVERAL's; eight-byte alignment is all a static
# type or method definition is sure of): a code, not flags.
_KIND = 6
_BOUND = 2  # a code object's address: called through a bound method
_BUILTIN = 4  # a method definition's address
_INSTANCE = 6  # a type's address: an instance of it was what was called
MAX_POLY_CALLEES = 4


@dc.dataclass(frozen=True, slots=True)
class Callee:
    """What was called at a site."""

    # 'never' (not run), 'several', 'poly' (2..4 distinct functions/bound methods), or what the one thing was:
    # 'function', 'bound' (a bound method of a function), 'builtin', 'class', 'instance' - or 'gone': one thing,
    # which no longer resolves
    kind: str
    code: types.CodeType | None = None  # 'function', 'bound': the function's code
    cls: type | None = None  # 'class': the class; 'instance': the type of what was called
    addr: int = 0  # 'builtin': its method definition's address; 'gone': the address recorded
    # 'function', 'bound': the single PyFunctionObject seen (or None if several closures / gone)
    func: ta.Any = dc.field(default=None, compare=False)
    # for CALL with oparg in (1, 2, 3) (e.g. len(x), bool(x), object.__setattr__): single observed type of arg 0
    arg0_cls: type | None = dc.field(default=None, compare=False)
    # True when arg0_cls is tuple and at least one observed tuple arg0 was not a pure hash/eq key
    arg0_impure_tuple: bool = dc.field(default=False, compare=False)
    # 'poly': 2..4 distinct ('function'|'bound', PyFunctionObject) targets for dynamic callee PICs
    funcs: tuple[tuple[str, ta.Any], ...] = dc.field(default=(), compare=False)


@kind
class Callees(Probe[Callee]):
    name = 'callees'

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        if instr.opinfo.name == 'CALL' and instr.oparg in (1, 2, 3):
            return (0, 2)  # (callable and first positional argument)
        return (0,) if instr.opinfo.name in ('CALL', 'CALL_KW') else None  # (the callable is the window's first)

    def words(self, instr: DecodedInstr) -> int:
        # Layout: [0]=mono word, [1]=mono func, [2]=arg0_cls (CALL 1..3), [3..6]=up to 4 poly PyFunctionObject|bound
        return 3 + MAX_POLY_CALLEES

    def record(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            seen: ta.Sequence[Value],
            words: int,
    ) -> None:
        # Delegate to shared `paal/llpy` profiling stubs (0 extra CFG blocks in `hir_first`, avoiding 20-block-per-call
        # CFG bloat in functions with nested code objects like `sympy.Mul.flatten`).
        b = mir.b
        callee = mir.obj(seen[0])
        w = b.copy(words)
        has_nested = any(isinstance(nc, types.CodeType) for nc in mir.code.co_consts)
        caller_code = MirConst(id(mir.code) if has_nested else 0)
        if len(seen) > 1:
            known = static_type(seen[1])
            if known is not None:
                is_impure = known is tuple and isinstance(seen[1], Const) and not is_pure_key_const_tuple(seen[1].obj)
                record_now(words + 16, known, impure_tuple=is_impure)
                b.call(assets.helper('ll_profile_callee_ex'), [(Ty.L, w), (Ty.L, callee), (Ty.L, caller_code)], ty=None)
            else:
                b.call(
                    assets.helper('ll_profile_callee_arg0'),
                    [(Ty.L, w), (Ty.L, callee), (Ty.L, mir.obj(seen[1])), (Ty.L, caller_code)],
                    ty=None,
                )
        else:
            b.call(assets.helper('ll_profile_callee_ex'), [(Ty.L, w), (Ty.L, callee), (Ty.L, caller_code)], ty=None)

    def read(self, words: ta.Sequence[int], look: Lookup) -> Callee:
        word = words[0]
        func_word = words[1] if len(words) > 1 else 0
        arg0_word = words[2] if len(words) > 2 else 0
        arg0_impure = arg0_word == IMPURE_TUPLE
        arg0_cls = tuple if arg0_impure else (look.type(arg0_word) if arg0_word > 1 else None)
        if word == 0:
            return Callee('never', arg0_cls=arg0_cls, arg0_impure_tuple=arg0_impure)

        if word == SEVERAL:
            if len(words) >= 3 + MAX_POLY_CALLEES:
                poly_entries: list[tuple[str, ta.Any]] = []
                overflow = False
                for pw in words[3:3 + MAX_POLY_CALLEES]:
                    if pw == 0:
                        break

                    if pw == SEVERAL:
                        overflow = True
                        break

                    tag = 'bound' if (pw & _BOUND) else 'function'
                    fn_p = look.func(pw & ~_KIND)
                    if fn_p is None:
                        overflow = True
                        break

                    if not any(t == tag and f is fn_p for t, f in poly_entries):
                        poly_entries.append((tag, fn_p))

                if not overflow and 2 <= len(poly_entries) <= MAX_POLY_CALLEES:
                    return Callee(
                        'poly',
                        funcs=tuple(poly_entries),
                        arg0_cls=arg0_cls,
                        arg0_impure_tuple=arg0_impure,
                    )

                if poly_entries:
                    return Callee(
                        'several',
                        funcs=tuple(poly_entries),
                        arg0_cls=arg0_cls,
                        arg0_impure_tuple=arg0_impure,
                    )

            return Callee('several', arg0_cls=arg0_cls, arg0_impure_tuple=arg0_impure)

        what, addr = word & _KIND, word & ~_KIND
        if what == _BOUND:
            code = look.code(addr)
            if code is None:
                return Callee('gone', addr=addr, arg0_cls=arg0_cls, arg0_impure_tuple=arg0_impure)
            fn = look.func(func_word) if func_word > 1 else None
            if fn is not None and fn.__code__ is not code:
                fn = None
            return Callee('bound', code=code, func=fn, arg0_cls=arg0_cls, arg0_impure_tuple=arg0_impure)

        if what == _BUILTIN:
            return Callee('builtin', addr=addr, arg0_cls=arg0_cls, arg0_impure_tuple=arg0_impure)

        if what == _INSTANCE:
            tp = look.type(addr)
            return (
                Callee(
                    'instance',
                    cls=tp,
                    addr=func_word if func_word > 1 else 0,
                    arg0_cls=arg0_cls,
                    arg0_impure_tuple=arg0_impure,
                )
                if tp is not None else
                Callee(
                    'gone',
                    addr=addr,
                    arg0_cls=arg0_cls,
                    arg0_impure_tuple=arg0_impure,
                )
            )

        code = look.code(addr)
        if code is not None:
            fn = look.func(func_word) if func_word > 1 else None
            if fn is not None and fn.__code__ is not code:
                fn = None
            return Callee('function', code=code, func=fn, arg0_cls=arg0_cls, arg0_impure_tuple=arg0_impure)

        tp = look.type(addr)
        return (
            Callee('class', cls=tp, arg0_cls=arg0_cls, arg0_impure_tuple=arg0_impure)
            if tp is not None else
            Callee('gone', addr=addr, arg0_cls=arg0_cls, arg0_impure_tuple=arg0_impure)
        )
