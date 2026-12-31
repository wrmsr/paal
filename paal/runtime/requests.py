"""Compile request origin representation and globals/builtins dict resolution (docs/63)."""
import types
import typing as ta
import weakref

from .. import _rt
from ..codedicts import CodeDictStore


##


class CompileRequest(ta.NamedTuple):
    """
    A code object to compile and where the request came from (docs/63) - the frame the eval hook made it for: a weak
    reference to that frame's function, and the addresses of its globals and builtins. Nothing of the frame's is
    held: these are the means to find its dicts again, if they are still there. None, 0, 0 for a request made from
    outside the hook (the API).
    """

    code: types.CodeType
    function_ref: weakref.ref[types.FunctionType] | None = None
    globals_addr: int = 0
    builtins_addr: int = 0


def dicts_of(store: CodeDictStore, request: CompileRequest) -> tuple[dict, dict] | None:
    """
    The globals and builtins the code's functions run in (docs/63), when there is one pair to name. The requesting
    frame's, found again through its function if that still lives, else as the namespace of the module whose dict
    is at its globals' address - and noted, for the compiles that will ask without a frame: this code's own later
    ones, and its callers' (codedicts.function_dicts). With no frame behind the request, the pair last noted. None
    once the code's functions have been seen in more than one pair (a code object can back functions of different
    modules), and when the frame's dicts cannot be found again (a function made per call, in a namespace that is
    no module's).
    """

    code = request.code
    fn = request.function_ref() if request.function_ref is not None else None
    if fn is not None and fn.__code__ is code:
        found: tuple[dict, dict] | None = (fn.__globals__, fn.__builtins__)  # type: ignore[attr-defined,unused-ignore]
    else:
        found = store.dicts_by_address(request.globals_addr, request.builtins_addr)

    if found is not None and type(found[0]) is dict and type(found[1]) is dict:
        return None if store.note_function_dicts(code, found[0], found[1], request.function_ref) else found

    if request.globals_addr:
        if store.note_other_dicts(code, request.globals_addr, request.builtins_addr):
            return None
        noted = store.code_dicts(code)
        if noted is None or (id(noted.globals), id(noted.builtins)) != (request.globals_addr, request.builtins_addr):
            return None  # (not the dicts that frame ran in: nothing to say about those)
        return noted.globals, noted.builtins

    noted = store.code_dicts(code)
    if noted is None or noted.several:
        return None
    return noted.globals, noted.builtins


def settle_and_dicts(store: CodeDictStore, taken: tuple[ta.Any, ...]) -> tuple[dict, dict] | None:
    _rt.settle_noted_types()
    return dicts_of(store, CompileRequest(taken[0], taken[1], taken[2], taken[3]))
