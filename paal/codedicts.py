"""
Where a code object's functions run: the globals and builtins dicts of the frames compile requests came from
(docs/63).

A function is one of any number over a code object, and a compile is of the code object - so "the globals this code
reads" is a prediction, which whatever is compiled from it guards. The session's runtime notes the pair of dicts
with each compile request the eval hook makes (`note_function_dicts`, `note_other_dicts`; `dicts_by_address` finds
a frame's dicts again from their addresses when its function is gone), and any engine's planner reads what was
noted (`code_dicts`, `function_dicts`). Nothing is searched for and nothing is kept alive: a function, or the module
the globals are the namespace of, is held weakly, and the dicts are found again through it.

The session's, and every engine's: it lived in the built-in tier's inlining analysis (paal/baseline/inline.py) until
docs/83, when the engine that does not import that tier turned out to be handed its answers.
"""
import builtins
import sys
import threading
import types
import typing as ta
import weakref

from .pool import clean_weakref
from .pool import new_list
from .pool import run_on_clean_heap


##


class _DictsRef(weakref.ref):
    __slots__ = ('_key',)
    _key: int

    def __new__(
            cls,
            obj: types.CodeType,
            callback: ta.Callable[[weakref.ref], None],
            key: int,
    ) -> ta.Self:
        self = super().__new__(cls, obj, callback)
        self._key = key
        return self

    def __init__(
            self,
            obj: types.CodeType,
            callback: ta.Callable[[weakref.ref], None],
            key: int,
    ) -> None:
        pass


class CodeDicts(ta.NamedTuple):
    """The globals and builtins a code object's functions run in, as last noted (docs/63)."""

    globals: dict
    builtins: dict
    several: bool  # functions of the code have been seen running in more than this one pair


# {id(code): [code_ref, fn_ref, mod_ref, several]} stored in clean-heap mutable lists (no per-entry closure/tuple).
# A re-entrant lock: an entry is dropped by its code's weakref callback, which a collection can run on a thread that is
# inside one of the locked regions below.
_CODE_DICTS: dict[int, list[ta.Any]] = {}
_CODE_DICTS_LOCK = threading.RLock()


def _drop_code_dicts(ref: weakref.ref) -> None:
    lock: ta.Any = _CODE_DICTS_LOCK
    dicts: ta.Any = _CODE_DICTS
    if lock is None or dicts is None:
        return
    key = ref._key  # type: ignore[attr-defined]  # noqa: SLF001
    with lock:
        note = dicts.get(key)
        if note is not None and note[0] is ref:
            del dicts[key]


# (the slots themselves: reading `__dict__` off a lazy module as an attribute would import it)
_MODULE_DICT: ta.Any = vars(types.ModuleType)['__dict__']
_BUILTINS_DICT: dict = _MODULE_DICT.__get__(builtins)


def _module_of(globals_: dict, builtins_: dict) -> types.ModuleType | None:
    # the module `globals_` is the namespace of, when the builtins are the ordinary ones: something the dicts can be
    # found again through that - unlike a dict - can be held weakly, and that outlives any one function (a closure
    # made per call is gone long before its code is next compiled)
    if builtins_ is not _BUILTINS_DICT:
        return None
    name = globals_.get('__name__')
    mod = sys.modules.get(name) if type(name) is str else None
    if mod is None or not issubclass(type(mod), types.ModuleType) or _MODULE_DICT.__get__(mod) is not globals_:
        return None
    return mod


# {id(a module's namespace): the module}, weakly - sys.modules as last looked through, and how many it held then
_MODULES_BY_DICT: dict[int, weakref.ref[types.ModuleType]] = {}
_MODULES_INDEXED = [-1]


def _module_at(globals_addr: int) -> types.ModuleType | None:
    # the module whose namespace is the dict at this address, if one is. Looked up in what the last pass over
    # sys.modules found; a miss with modules imported since makes another pass - on a compile thread, a few
    # thousand entries, nothing stopped for it.
    for again in (False, True):
        with _CODE_DICTS_LOCK:
            ref = _MODULES_BY_DICT.get(globals_addr)
            mod = ref() if ref is not None else None
            if mod is not None and id(_MODULE_DICT.__get__(mod)) == globals_addr:
                return mod
            if again or len(sys.modules) == _MODULES_INDEXED[0]:
                return None
            snap = list(sys.modules.values())
            n_mods = len(snap)
            mods = [m for m in snap if issubclass(type(m), types.ModuleType)]

        # Allocate weakrefs on the clean heap OUTSIDE `_CODE_DICTS_LOCK` so GC/weakref callbacks on `paal-pool`
        # never block on this thread's RLock.
        pairs = run_on_clean_heap(lambda: [(id(_MODULE_DICT.__get__(m)), weakref.ref(m)) for m in mods])

        with _CODE_DICTS_LOCK:
            _MODULES_INDEXED[0] = n_mods
            _MODULES_BY_DICT.clear()
            _MODULES_BY_DICT.update(pairs)
    return None


def dicts_by_address(globals_addr: int, builtins_addr: int) -> tuple[dict, dict] | None:
    """
    The dicts at those two addresses, if they are a module's namespace and the ordinary builtins (docs/63) - how a
    compile request finds its frame's dicts again when the function that ran is gone, without having held them.
    """

    if not globals_addr or builtins_addr != id(_BUILTINS_DICT):
        return None
    mod = _module_at(globals_addr)
    if mod is None:
        return None
    globals_ = _MODULE_DICT.__get__(mod)
    if type(globals_) is not dict:
        return None
    return globals_, _BUILTINS_DICT


def _noted_dicts(code: types.CodeType, note: list[ta.Any]) -> tuple[dict, dict] | None:
    fn_ref = note[1]
    fn = fn_ref() if fn_ref is not None else None
    if fn is not None and fn.__code__ is code:
        g, b = fn.__globals__, fn.__builtins__  # type: ignore[attr-defined,unused-ignore]
    elif note[2] is not None and (mod := note[2]()) is not None:
        g, b = _MODULE_DICT.__get__(mod), _BUILTINS_DICT
    else:
        return None
    if type(g) is not dict or type(b) is not dict:
        return None
    return g, b


def note_function_dicts(
        code: types.CodeType,
        globals_: dict,
        builtins_: dict,
        function_ref: weakref.ref[types.FunctionType] | None,
) -> bool:
    """
    Note where a function of `code` runs (docs/63): the globals and builtins of a frame the eval hook made a compile
    request for, and a weak reference to that frame's function. Nothing is kept alive by it - the function, or the
    module the globals are the namespace of, is what the dicts are found again through (`code_dicts`). Returns
    whether the code's functions have been seen in more than one pair of dicts: the pair last noted is still there,
    and is another.
    """

    key = id(code)
    module = _module_of(globals_, builtins_)

    slot: list[ta.Any] | None = None
    dref: _DictsRef | None = None
    mref: weakref.ref[types.ModuleType] | None = None

    while True:
        need_entry = False
        need_mref = False

        with _CODE_DICTS_LOCK:
            old = _CODE_DICTS.get(key)
            if old is not None and old[0]() is not code:
                old = None
            several = False
            if old is not None:
                if module is not None and (old[2] is None or old[2]() is not module) and mref is None:
                    need_mref = True
                else:
                    was = _noted_dicts(code, old)
                    several = bool(old[3]) or (was is not None and (was[0] is not globals_ or was[1] is not builtins_))
                    if function_ref is None and not several:
                        function_ref = old[1]
                    old[1] = function_ref
                    if module is not None:
                        if old[2] is None or old[2]() is not module:
                            old[2] = mref
                    else:
                        old[2] = None
                    old[3] = several
                    return several
            elif slot is None or dref is None or (module is not None and mref is None):
                need_entry = True
            else:
                slot.append(dref)
                slot.append(function_ref)
                slot.append(mref)
                slot.append(several)
                _CODE_DICTS[key] = slot
                return several

        # Allocate clean-heap objects OUTSIDE `_CODE_DICTS_LOCK`.
        if need_entry:
            if slot is None:
                slot = new_list()
            if dref is None:
                dref, mref = run_on_clean_heap(
                    lambda: (
                        _DictsRef(code, _drop_code_dicts, key),
                        weakref.ref(module) if (module is not None and mref is None) else mref,
                    ),
                )
            elif module is not None and mref is None:
                mref = clean_weakref(module)
        elif need_mref and module is not None:
            mref = clean_weakref(module)


def note_other_dicts(code: types.CodeType, globals_addr: int, builtins_addr: int) -> bool:
    """
    A frame of `code` ran in the dicts at these addresses, which could not be found again (docs/63). Returns - and
    notes - whether that makes two pairs: the dicts last noted for the code are still there, and are others.
    """

    with _CODE_DICTS_LOCK:
        note = _CODE_DICTS.get(id(code))
        if note is None or note[0]() is not code:
            return False
        if not note[3]:
            was = _noted_dicts(code, note)
            if was is None or (id(was[0]), id(was[1])) == (globals_addr, builtins_addr):
                return False
            note[3] = True
        return True


def code_dicts(code: types.CodeType) -> CodeDicts | None:
    """
    The globals and builtins of the functions running `code`, as last noted (docs/63), or None: nothing noted, or
    nothing left to find them through. A prediction - a function is one of any number over a code object - which
    whatever is compiled from it guards.
    """

    with _CODE_DICTS_LOCK:
        note = _CODE_DICTS.get(id(code))
        if note is None or note[0]() is not code:
            return None
        several = bool(note[3])
        dicts = _noted_dicts(code, note)
    if dicts is None:
        return None
    return CodeDicts(dicts[0], dicts[1], several)


def function_dicts(code: types.CodeType) -> tuple[dict, dict] | None:
    """
    The globals and builtins of a function running `code` (docs/62), or None. A CALL site's feedback names its callee
    by code object - a function is one of any number over the same code - so the dicts a function-call plan's body
    reads its globals in are a prediction: those the callee's own compile requests came from (docs/63: the eval hook
    notes them; nothing is searched for). The plan's guard compares them with those of the function actually called,
    as a method plan's does (docs/54); a function over the same code in other dicts is simply called.
    """

    noted = code_dicts(code)
    return (noted.globals, noted.builtins) if noted is not None else None
