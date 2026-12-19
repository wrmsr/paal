"""
The interpreter's own specialization, as a hint.

CPython rewrites the bytecode it runs: an instruction of an adaptive family becomes the form for what it has
seen - `BINARY_OP_ADD_INT`, `TO_BOOL_LIST`, `FOR_ITER_RANGE`. Where the form names builtin types, that is a
profile this engine did nothing to get, there before its first compile: a first tier may be made from it and be
typed from the start (runtime.tiers: a tier's `hints`).

A hint and no more (docs/84):

- It is whatever the interpreter happened to see before the compile, and CPython's business: forms come and go
  with its versions. Nothing depends on a hint being there - with none, a compile is made from nothing - and
  nothing is limited to what it says: this engine's own recording goes on beside it and is what later tiers use.
- Only what the opcode itself says is taken. A form that guards on a type's *version* (an attribute read, a call
  of a Python function) names a number this build of CPython cannot turn back into the type; those are left alone.
- With an eval-frame hook installed the interpreter specializes all of these the same; the forms it withholds
  then (calls that would push a frame) are none of the ones read here.
- A hint can be wrong. What is made from it is a guard and a typed instruction like any other: where it is
  wrong the code leaves for the interpreter - and what that execution went on to do is not recorded. So code made
  from hints that has left even once is made again from nothing before any tier is made from its profile
  (runtime.engine): a hint is taken until it has been wrong.

Each thread specializes its own copy of the bytecode on this build; a hint is what the copies that say anything
agree on.
"""
import opcode
import types
import typing as ta

from ... import _rt
from ...bytecode.codeattrs import code_bytes
from ...bytecode.decoding import UnsupportedError
from ...bytecode.decoding import decode
from .kinds.operand_types import OperandTypes
from .kinds.operand_types import Seen
from .probes import Probe
from .profile import Profile


T = ta.TypeVar('T')

# instruction offset -> the type of each operand (stack order), None for one the form does not say
Snapshot: ta.TypeAlias = ta.Mapping[int, tuple[type | None, ...]]


##


_NONE = type(None)

# a specialized form -> the types of its operands, where the form itself guards on exactly them
_OPERANDS: ta.Mapping[str, tuple[type | None, ...]] = frozendict({
    'BINARY_OP_ADD_INT': (int, int),
    'BINARY_OP_SUBTRACT_INT': (int, int),
    'BINARY_OP_MULTIPLY_INT': (int, int),
    'BINARY_OP_ADD_FLOAT': (float, float),
    'BINARY_OP_SUBTRACT_FLOAT': (float, float),
    'BINARY_OP_MULTIPLY_FLOAT': (float, float),
    'BINARY_OP_ADD_UNICODE': (str, str),
    'BINARY_OP_INPLACE_ADD_UNICODE': (str, str),
    'BINARY_OP_SUBSCR_LIST_INT': (list, int),
    'BINARY_OP_SUBSCR_TUPLE_INT': (tuple, int),
    'BINARY_OP_SUBSCR_STR_INT': (str, int),
    'BINARY_OP_SUBSCR_USTR_INT': (str, int),
    'BINARY_OP_SUBSCR_DICT': (dict, None),
    'COMPARE_OP_INT': (int, int),
    'COMPARE_OP_FLOAT': (float, float),
    'COMPARE_OP_STR': (str, str),
    'CONTAINS_OP_DICT': (None, dict),
    'STORE_SUBSCR_LIST_INT': (None, list, int),
    'STORE_SUBSCR_DICT': (None, dict, None),
})

# a loop's specialized step -> what the loop was made over: said of the GET_ITER before it
_LOOPS: ta.Mapping[str, tuple[type, ...]] = frozendict({
    'FOR_ITER_LIST': (list,),
    'FOR_ITER_TUPLE': (tuple,),
    'FOR_ITER_RANGE': (range,),
})


def _forms(code: types.CodeType) -> dict[int, str]:
    """Offset -> the specialized form there, over every copy of the bytecode: where those that have one agree."""

    canonical = code_bytes(code)
    names = opcode.opname
    seen: dict[int, str | None] = {}
    for copy in _rt.get_bytecode_copies(code):
        if len(copy) != len(canonical):
            continue

        for off in range(0, len(canonical), 2):
            op = copy[off]
            if op == canonical[off]:
                continue
            form = names[op]
            # (a specialized instruction only ever replaces its own family's head)
            if not form.startswith(names[canonical[off]] + '_'):
                continue
            seen[off] = form if seen.get(off, form) == form else None

    return {off: form for off, form in seen.items() if form is not None}


def take(code: types.CodeType, *, allow_instrumented: bool = False) -> Snapshot:
    """
    What the interpreter's forms say of `code`'s operands now. Read while the code may be running and its bytecode
    changing: a torn or stale read is a hint not given, or a wrong one - a guard that fails.
    """

    try:
        decoded = decode(code, refuse_instrumented=not allow_instrumented)
    except UnsupportedError:
        return {}

    forms = _forms(code)
    out: dict[int, tuple[type | None, ...]] = {}
    iters: list[int] = []

    # Track whether the instruction right before each GET_ITER is a CALL whose callee could already return an
    # iterator (`reversed(...)` -> range_iterator, `iter(...)` -> list/tuple/range_iterator), in which case
    # `FOR_ITER_{RANGE,LIST,TUPLE}` does NOT mean `GET_ITER` received a `range`/`list`/`tuple`.
    iter_from_iter_call: dict[int, bool] = {}
    names = code.co_names
    instrs = decoded.instrs
    for idx, instr in enumerate(instrs):
        name = instr.opinfo.name
        form = forms.get(instr.offset)

        if name == 'GET_ITER':
            iters.append(instr.offset)
            from_iter = False

            if idx > 0 and instrs[idx - 1].opinfo.name == 'CALL':
                # Scan backwards a short window for a `LOAD_GLOBAL` of `reversed`/`iter` feeding this CALL.
                for j in range(idx - 2, max(-1, idx - 12), -1):
                    jn = instrs[j].opinfo.name
                    if jn == 'LOAD_GLOBAL':
                        ni = instrs[j].oparg >> 1
                        if 0 <= ni < len(names) and names[ni] in ('reversed', 'iter'):
                            from_iter = True
                            break

                    elif jn in ('GET_ITER', 'FOR_ITER', 'STORE_FAST'):
                        break

            iter_from_iter_call[instr.offset] = from_iter

        if form is None:
            continue

        if form in _OPERANDS:
            out[instr.offset] = _OPERANDS[form]

        elif form in _LOOPS and iters and not iter_from_iter_call.get(iters[-1]):
            out[iters[-1]] = _LOOPS[form]  # (the nearest GET_ITER before it: as the lifter pairs them)

    return out


class InterpreterHints(Profile):
    """A snapshot of the interpreter's forms, as a profile: operand types where a form named them."""

    def __init__(self, snapshot: Snapshot) -> None:
        super().__init__()

        self.snapshot = snapshot

    def read(self, probe: type[Probe[T]], offset: int) -> T | None:
        if probe is not OperandTypes:
            return None
        said = self.snapshot.get(offset)
        if said is None:
            return None
        return ta.cast(T, tuple(Seen(1, tp) if tp is not None else Seen(0) for tp in said))
