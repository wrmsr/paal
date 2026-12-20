"""
Where a code object's functions run: the globals and builtins dicts of the frames compile requests came from
(docs/63).

A function is one of any number over a code object, and a compile is of the code object - so "the globals this code
reads" is a prediction, which whatever is compiled from it guards. The session's runtime owns a `CodeDictStore` that
notes the pair of dicts with each compile request the eval hook makes (`note_function_dicts`, `note_other_dicts`;
`dicts_by_address` finds a frame's dicts again from their addresses when its function is gone), and any engine's
planner reads what was noted (`code_dicts`, `function_dicts`). Nothing is searched for and nothing is kept alive: a
function, or the module the globals are the namespace of, is held weakly, and the dicts are found again through it.
"""
import builtins
import sys
import threading
import types
import typing as ta
import weakref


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


class CodeDicts:
    """The globals and builtins a code object's functions run in, as last noted (docs/63)."""

    __slots__ = ('builtins', 'globals', 'several')
    __hash__ = None  # type: ignore[assignment]

    def __init__(self, globals: dict, builtins: dict, several: bool) -> None:  # noqa: A002
        self.globals = globals
        self.builtins = builtins
        self.several = several

    def __eq__(self, other: object) -> bool:
        if type(other) is not CodeDicts:
            return NotImplemented
        return (
            self.globals == other.globals and
            self.builtins == other.builtins and
            self.several == other.several
        )

    def __repr__(self) -> str:
        return (
            f'CodeDicts(globals=dict<len={len(self.globals)}>, '
            f'builtins=dict<len={len(self.builtins)}>, '
            f'several={self.several!r})'
        )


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


class CodeDictStore:
    """
    Instance-owned weak identity store of observed `(globals, builtins)` per code object, plus a lazy weak reverse
    index of `id(mod.__dict__) -> mod` against `sys.modules`.
    """

    def __init__(self) -> None:
        super().__init__()

        # {id(code): [code_ref, fn_ref, mod_ref, several]} stored in clean-heap mutable lists (no per-entry closure).
        # A re-entrant lock: an entry is dropped by its code's weakref callback, which a collection can run on a
        # thread that is inside one of the locked regions below.
        self._lock = threading.RLock()
        self._entries: dict[int, list[ta.Any]] = {}
        self._cb: ta.Callable[[weakref.ref], None] = self._drop_code_dicts

        # {id(a module's namespace): the module}, weakly - sys.modules as last looked through, and how many it held
        self._modules_by_dict: dict[int, weakref.ref[types.ModuleType]] = {}
        self._modules_indexed: int = -1

    def _drop_code_dicts(self, ref: weakref.ref) -> None:
        key = ref._key  # type: ignore[attr-defined]  # noqa: SLF001
        with self._lock:
            note = self._entries.get(key)
            if note is not None and note[0] is ref:
                del self._entries[key]

    def _module_at(self, globals_addr: int) -> types.ModuleType | None:
        # the module whose namespace is the dict at this address, if one is. Looked up in what the last pass over
        # sys.modules found; a miss with modules imported since makes another pass - on a compile thread, a few
        # thousand entries, nothing stopped for it.
        with self._lock:
            for again in (False, True):
                ref = self._modules_by_dict.get(globals_addr)
                mod = ref() if ref is not None else None
                if mod is not None and id(_MODULE_DICT.__get__(mod)) == globals_addr:
                    return mod
                if again or len(sys.modules) == self._modules_indexed:
                    return None
                snap = list(sys.modules.values())
                self._modules_indexed = len(snap)
                self._modules_by_dict.clear()
                for m in snap:
                    if issubclass(type(m), types.ModuleType):
                        self._modules_by_dict[id(_MODULE_DICT.__get__(m))] = weakref.ref(m)
        return None

    def dicts_by_address(self, globals_addr: int, builtins_addr: int) -> tuple[dict, dict] | None:
        """
        The dicts at those two addresses, if they are a module's namespace and the ordinary builtins (docs/63) - how a
        compile request finds its frame's dicts again when the function that ran is gone, without having held them.
        """

        if not globals_addr or builtins_addr != id(_BUILTINS_DICT):
            return None
        mod = self._module_at(globals_addr)
        if mod is None:
            return None
        globals_ = _MODULE_DICT.__get__(mod)
        if type(globals_) is not dict:
            return None
        return globals_, _BUILTINS_DICT

    def note_function_dicts(
            self,
            code: types.CodeType,
            globals_: dict,
            builtins_: dict,
            function_ref: weakref.ref[types.FunctionType] | None,
    ) -> bool:
        """
        Note where a function of `code` runs (docs/63): the globals and builtins of a frame the eval hook made a
        compile request for, and a weak reference to that frame's function. Returns whether the code's functions have
        been seen in more than one pair of dicts.
        """

        key = id(code)
        module = _module_of(globals_, builtins_)

        with self._lock:
            old = self._entries.get(key)
            if old is not None and old[0]() is not code:
                old = None

            several = False
            if old is not None:
                was = _noted_dicts(code, old)
                several = bool(old[3]) or (was is not None and (was[0] is not globals_ or was[1] is not builtins_))
                if function_ref is None and not several:
                    function_ref = old[1]
                old[1] = function_ref
                if module is not None:
                    if old[2] is None or old[2]() is not module:
                        old[2] = weakref.ref(module)
                else:
                    old[2] = None
                old[3] = several
            else:
                self._entries[key] = [
                    _DictsRef(code, self._cb, key),
                    function_ref,
                    weakref.ref(module) if module is not None else None,
                    several,
                ]
        return several

    def note_other_dicts(self, code: types.CodeType, globals_addr: int, builtins_addr: int) -> bool:
        """
        A frame of `code` ran in the dicts at these addresses, which could not be found again (docs/63). Returns - and
        notes - whether that makes two pairs: the dicts last noted for the code are still there, and are others.
        """

        with self._lock:
            note = self._entries.get(id(code))
            if note is None or note[0]() is not code:
                return False
            if not note[3]:
                was = _noted_dicts(code, note)
                if was is None or (id(was[0]), id(was[1])) == (globals_addr, builtins_addr):
                    return False
                note[3] = True
            return True

    def code_dicts(self, code: types.CodeType) -> CodeDicts | None:
        """
        The globals and builtins of the functions running `code`, as last noted (docs/63), or None: nothing noted, or
        nothing left to find them through.
        """

        with self._lock:
            note = self._entries.get(id(code))
            if note is None or note[0]() is not code:
                return None
            several = bool(note[3])
            dicts = _noted_dicts(code, note)
        if dicts is None:
            return None
        return CodeDicts(dicts[0], dicts[1], several)

    def function_dicts(self, code: types.CodeType) -> tuple[dict, dict] | None:
        noted = self.code_dicts(code)
        return (noted.globals, noted.builtins) if noted is not None else None

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._modules_by_dict.clear()
            self._modules_indexed = -1


##
# Default-runtime convenience wrappers


def _default_store() -> CodeDictStore:
    from .runtime import _RUNTIME  # noqa: PLC0415

    return _RUNTIME.code_dicts


def dicts_by_address(globals_addr: int, builtins_addr: int) -> tuple[dict, dict] | None:
    return _default_store().dicts_by_address(globals_addr, builtins_addr)


def note_function_dicts(
        code: types.CodeType,
        globals_: dict,
        builtins_: dict,
        function_ref: weakref.ref[types.FunctionType] | None,
) -> bool:
    return _default_store().note_function_dicts(code, globals_, builtins_, function_ref)


def note_other_dicts(code: types.CodeType, globals_addr: int, builtins_addr: int) -> bool:
    return _default_store().note_other_dicts(code, globals_addr, builtins_addr)


def code_dicts(code: types.CodeType) -> CodeDicts | None:
    return _default_store().code_dicts(code)


def function_dicts(code: types.CodeType) -> tuple[dict, dict] | None:
    return _default_store().function_dicts(code)
