"""
What a site was planned against: the record a guarded fast path is compiled from - a receiver type and where its
attribute lives, a known callee, a global's cell. Planned from recorded feedback by this package's planners (with the
_rt layer's analysis of the real types), consumed by whichever engine lowers the site, and kept in the compiled
metadata for observability.
"""
import ctypes
import typing as ta


##


class MethodCacheEntry(ta.NamedTuple):
    """
    A method-form LOAD_ATTR site's cached method: on a guard hit, push (func, receiver) - no attribute lookup, no bound
    method. The guards are CPython's: LOAD_ATTR_METHOD_NO_DICT for a dict-less receiver type (type identity + version),
    LOAD_ATTR_METHOD_WITH_VALUES for an ordinary class, whose instances could shadow the method - which adds the
    instance's inline values still valid, and the type's shared keys still at `keys_version` (docs/39).
    """

    # the receiver type (its address: guarded by identity) and its tp_version_tag
    type_addr: int
    version: int

    # the cached plain function (pinned by the compiled metadata) - for a class receiver in mode 2, whatever the class
    # lookup hands back as it stands: a function, a nested class, a slot wrapper or C method (docs/55)
    func_addr: int

    # 0 for a dict-less type; else the shared-keys version taken with the method's name absent from them. For a class
    # receiver (below) whose metaclass is not `type`: that metaclass's tp_version_tag, guarded too (docs/55)
    keys_version: int = 0

    # byte offset of the inline values' `valid` flag in an instance (ordinary classes only)
    valid_offset: int = 0

    # a class receiver (docs/54): the owner IS the class at type_addr (guarded by identity and the class's version), the
    # attribute a classmethod (1: push the function and the class) or a staticmethod / a plain function read off the
    # class (2: push the function and NULL). 0: an instance receiver as above.
    class_receiver: int = 0

    @property
    def guards_shadowing(self) -> bool:
        """True for an ordinary class: the instance-shadowing guards (inline values valid, keys version) apply."""

        return self.keys_version != 0 and self.class_receiver == 0


class AttrCacheEntry(ta.NamedTuple):
    """
    An attribute read planned as one of CPython's specialized LOAD_ATTRs: LOAD_ATTR_INSTANCE_VALUE off an ordinary
    instance (docs/39) - guard the type's version and the instance's inline values still valid, then read the value
    slot - or LOAD_ATTR_SLOT off a __slots__ member (docs/42), `valid_offset` 0: guard the version, read the member.
    """

    # the receiver type's tp_version_tag (unique per type state: it also pins tp_basicsize, which places the values)
    version: int

    # byte offsets from the instance: the attribute's inline value slot (or member storage), and the inline values'
    # `valid` flag (0 for a slot: nothing to check)
    value_offset: int
    valid_offset: int

    # a NamedTuple field (docs/45): the item index its _tuplegetter reads, guarded against the tuple's size (offsets
    # unused); -1 for the other kinds
    tuple_index: int = -1

    # an instance value shadowing a class default whose own type is mutable (docs/52: `_state: State = State.NEW`,
    # an enum member): the default (pinned by the metadata) and its type's version, guarded too - the type could
    # gain a __set__, which would make the default win, with no change to the owner's version. 0 otherwise.
    descr_addr: int = 0
    descr_version: int = 0
    # the default is a plain value (no __get__): an instance without the attribute reads it, so the empty slot pushes
    # the default instead of taking the generic path (docs/52: `_invalidated = False`)
    fallback: bool = False

    @property
    def is_slot(self) -> bool:
        return self.valid_offset == 0

    @classmethod
    def tuple_field(cls, version: int, index: int) -> AttrCacheEntry:
        return cls(version, 0, 0, index)

    @classmethod
    def from_plan(cls, plan: tuple) -> tuple[AttrCacheEntry, object | None]:
        """An instance-value plan (_rt.plan_instance_attr) as an entry, plus the default to pin, if one."""

        if len(plan) == 3:
            return cls(*plan), None
        version, value_offset, valid_offset, descr, dversion, fallback = plan
        return cls(version, value_offset, valid_offset, -1, id(descr), dversion, bool(fallback)), descr


class ClassAttrEntry(ta.NamedTuple):
    """
    A class receiver's attribute read (docs/52), CPython's LOAD_ATTR_CLASS: the receiver is a type at `version`, its
    metaclass (when mutable) at `meta_version`, and the value - a function, a nested class, a constant, an enum member,
    pinned by the metadata - whose own type, when mutable, is at `value_version`. A hit pushes a new reference.
    """

    version: int
    meta_version: int
    value_addr: int
    value_version: int


class ClassValueEntry(ta.NamedTuple):
    """
    A class attribute read through an instance, planned as CPython's LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES (docs/52): the
    name resolves on the type to a non-descriptor, and no instance shadows it. The guards are the method cache's -
    type version, the instance's inline values still valid, the type's shared keys still at `keys_version` (taken
    with the name absent) - and a hit pushes a new reference to the value, pinned by the compiled metadata.
    """

    version: int
    keys_version: int
    valid_offset: int
    value_addr: int


class BuiltinCall(ta.NamedTuple):
    """
    A CALL of a builtin function recorded by feedback (docs/50): CPython's CALL_ISINSTANCE / CALL_LEN. The callable
    is guarded by identity (the builtin lives as long as the builtins module); the common shapes run inline, the rest
    through the builtin's own C function, and a guard miss is the ordinary call.
    """

    # 'isinstance' | 'len'; and (docs/55) the builtin classes and objects whose call is one C step: 'type1' type(x),
    # 'bool1' bool(x), 'weakref_new' weakref.ref(x), 'weakref_call' a weakref called (func_addr is weakref.ref: the
    # callable's type), 'object_init' object.__init__ with the self a super() lookup pushed
    kind: str
    func_addr: int

    # isinstance against an ABC (docs/54): abc.ABCMeta (its address and the version at which its __instancecheck__ is
    # the standard library's) and _abc._abc_instancecheck, which that method calls - all pinned; 0: no shortcut
    abc_meta_addr: int = 0
    abc_meta_version: int = 0
    abc_check_addr: int = 0


class KnownCall(ta.NamedTuple):
    """
    A CALL whose callee the plan pinned (docs/54): the function's code (by address, pinned), the code's runtime state
    (its address is stable for the code's life), and whether the self slot is expected to hold a self (1) or NULL (0)
    - so that the arguments are exactly the parameters. The generated guard checks all three; a hit calls the known
    entry, no dispatch and no code-state lookup; a miss is the general call. expected_self -1 (docs/55): the call
    leaves trailing parameters to their defaults - the function and its code are guarded, and the entry that binds
    them reads the self slot and the function's __defaults__ at the call (as it does for an exact plan whose self
    slot turns out the other way).
    """

    code_addr: int
    state_addr: int
    expected_self: int


class PropertyCall(ta.NamedTuple):
    """
    A plain-form LOAD_ATTR of a property whose getter is called, not spliced (docs/55): CPython's LOAD_ATTR_PROPERTY.
    The receiver type's version pins the property on it (a data descriptor: no instance shadows it); the getter - a
    plain function of one parameter, pinned - is entered through its code's runtime state (by address; the entry
    checks the function still runs that code), the receiver its self.
    """

    version: int
    func_addr: int
    state_addr: int


class StoreAttrEntry(ta.NamedTuple):
    """
    A STORE_ATTR planned as CPython's STORE_ATTR_INSTANCE_VALUE (`values`) or STORE_ATTR_SLOT (`slot`) (docs/43). The
    guards and the locked store are a C helper's (paal_store_attr_values / _slot); a miss is the generic setattr.
    """

    kind: str      # 'values' | 'slot'
    version: int   # the owner type's tp_version_tag
    offset: int    # byte offset of the value's storage in an instance


class GlobalCell(ta.NamedTuple):
    """A readout of one LOAD_GLOBAL site's cell (docs/42); see PaalGlobalCell in _rt/helpers.cc for the encoding."""

    # (globals keys version << 32) | builtins keys version (0: the name is in globals); 0 = never filled
    guard: int
    # (version of the keys holding the name << 32) | byte offset of its entry's me_value from those keys
    entry: int
    # the slow path's refill throttle
    throttle: int
    # the watched value (docs/55), 0 = none: the object's address, its two low bits its kind when the cell filled -
    # 1 immortal, 3 deferred refcounting, 0 any other - while a dict watcher vouches for it
    ref: int = 0
    # the watched word's own refill throttle
    watch_throttle: int = 0

    @property
    def filled(self) -> bool:
        return self.guard != 0

    @property
    def watched(self) -> str | None:
        """The watched word's kind - 'immortal', 'deferred', 'owned' - or None while it holds no value."""

        if self.ref == 0:
            return None
        return {1: 'immortal', 3: 'deferred'}.get(self.ref & 3, 'owned')

    @property
    def is_builtin(self) -> bool:
        return self.filled and (self.guard & 0xFFFF_FFFF) != 0


class RecordCtor(ta.NamedTuple):
    """
    A CALL constructing a NamedTuple directly (docs/45): the class (guarded by identity and version), its field count
    (the CALL's argument count), and its generated __new__ (the function and its code) - whose private namespace's
    _tuple_new is checked through the site's cell (record_ctor_key).
    """

    type_addr: int
    version: int
    nfields: int
    new_fn_addr: int
    new_code_addr: int

    # 'tuple' (a NamedTuple: new_fn is its __new__) or 'dataclass' (new_fn is its generated __init__; `stores_addr`
    # an int64 array of planned field stores, `cell_addr` the frozen form's __dataclass_builtins_object__ cell or 0)
    kind: str = 'tuple'
    stores_addr: int = 0
    cell_addr: int = 0
    # the class's metaclass where that is not `type` (docs/87) - one that calls the class as `type` does while it
    # is at `meta_version` - else 0: for the code that makes the instance to hold to as well
    meta_addr: int = 0
    meta_version: int = 0


def record_ctor_key(offset: int) -> tuple[int, int]:
    """The cache-cell key of a RecordCtor CALL site: its __new__'s namespace entry for _tuple_new (docs/45)."""

    return (-2, offset)


def module_attr_key(offset: int) -> tuple[int, int]:
    """The cache-cell key of a LOAD_ATTR_MODULE site (docs/45): a module's dict read through a global-style cell."""

    return (-1, offset)


class CCall(ta.NamedTuple):
    """
    A CALL of a C callable made directly from generated code (docs/54): CPython's CALL_BUILTIN_O / _FAST /
    _FAST_WITH_KEYWORDS (`kind` 'builtin': a builtin_function_or_method with no self below it) and
    CALL_METHOD_DESCRIPTOR_O / _NOARGS / _FAST / _FAST_WITH_KEYWORDS (`kind` 'descr': a method descriptor with the
    receiver below it, of the descriptor's own type). Nothing is pinned: the callable's type, its PyMethodDef flags and
    the receiver's type are read and checked at the call, the C function pointer loaded from the object - exactly
    CPython's guards - so a bound builtin method made fresh each time still takes the direct path.
    """

    # 'builtin': the self_or_null slot is NULL (pushed by PUSH_NULL / LOAD_GLOBAL + NULL) and the callable a
    # builtin_function_or_method. 'method': the window came from a method-form LOAD_ATTR - a method descriptor with its
    # receiver below it (the optimizing tier's method cache pushes the pair), or a builtin_function_or_method with NULL
    # below it (the baseline's generic read binds the method, which is what its feedback saw) - either shape taken
    kind: str
    nargs: int  # the explicit arguments (oparg)


class ExcElision(ta.NamedTuple):
    """
    A raise elided into its handler (docs/54): an attribute read or delete whose fast path finds the attribute absent -
    the instance's inline value slot NULL under the type's version - would raise AttributeError into a handler of
    exactly the shape `except AttributeError: <nothing before POP_EXCEPT>` (a `pass`, a `return x`). Instead the code
    unwinds to the handler's depth, pushes what PUSH_EXC_INFO would have (the lasti, the handled exception as it is)
    and enters the handler body at its POP_EXCEPT: no exception object, no traceback, nothing the body could observe.
    The handler's `AttributeError` is read through its own global cache cell and compared with the builtin at the
    raise; a rebinding, or an empty cell, raises for real.
    """

    kind: str          # 'load' (LOAD_ATTR) | 'delete' (DELETE_ATTR)
    version: int       # the owner type's version tag
    value_offset: int  # the inline value slot
    valid_offset: int  # the inline values' valid flag
    global_offset: int  # the handler's LOAD_GLOBAL of the exception class: its cache cell
    exc_addr: int      # the builtin exception the op raises (AttributeError)
    target: int        # the handler body's first instruction (its POP_EXCEPT): the landing label
    level: int         # the handler's operand-stack depth (HandlerInfo.level)
    lasti: bool        # whether the handler wants the faulting offset below the exception


class SuperAttrEntry(ta.NamedTuple):
    """
    A method-form LOAD_SUPER_ATTR planned as CPython's LOAD_SUPER_ATTR_METHOD (docs/54), resolved further: `super`
    the builtin itself, the class the one the plan resolved (pinned), self's type at `version` - which pins the whole
    MRO's dicts - and so the lookup's answer is the pinned `attr`, a method descriptor (a function, a slot wrapper, a
    C method), pushed with self below NULL... as (attr, self): no super object, no bound method. Any miss is the
    generic lookup.
    """

    class_addr: int
    version: int
    attr_addr: int


class GlobalCacheCells:
    """
    The LOAD_GLOBAL sites' self-filling cache cells (docs/42): five machine words per site (PaalGlobalCell), zeroed
    (empty), whose addresses are baked into the generated code. The fast path reads them; only the C slow path - and,
    for the watched word (docs/55), the runtime's dict watcher - writes them. Like the feedback buffer, kept alive by
    the compiled metadata (co_extra) for exactly the code's lifetime, and never resized. With `alloc` / `release`
    (the runtime's) the block is the runtime's own memory: the watcher holds the cells' addresses, so the block must
    leave its registry before it is freed - which `release` does, when this object goes.
    """

    _WORDS = 5
    _WORD = 8

    def __init__(
            self,
            offsets: ta.Iterable[int | tuple[int, int]],
            *,
            alloc: ta.Callable[[int], int] | None = None,
            release: ta.Callable[[int, int], None] | None = None,
    ) -> None:
        super().__init__()

        # keys: the code's own LOAD_GLOBAL offsets, and (callee code id, offset) for an inlined body's (docs/44)
        self._index = {off: i for i, off in enumerate(dict.fromkeys(offsets))}
        self._nbytes = max(1, len(self._index)) * self._WORDS * self._WORD
        self._release: ta.Callable[[int, int], None] | None = None
        if alloc is not None and release is not None:
            self._addr = alloc(self._nbytes)
            self._release = release
        else:
            self._buf = bytearray(self._nbytes)
            self._view = (ctypes.c_char * self._nbytes).from_buffer(self._buf)  # pins the bytearray against resize
            self._addr = ctypes.addressof(self._view)

    def __del__(self) -> None:
        release, self._release = getattr(self, '_release', None), None
        if release is not None:
            release(self._addr, self._nbytes)

    @property
    def watchable(self) -> bool:
        """Whether the cells' watched words may be used (the block is the runtime's, known to its watcher)."""

        return self._release is not None

    @property
    def offsets(self) -> ta.KeysView[int | tuple[int, int]]:
        return self._index.keys()

    def addr(self, offset: int | tuple[int, int]) -> int:
        """The cell address for the LOAD_GLOBAL at this bytecode offset."""

        return self._addr + self._index[offset] * self._WORDS * self._WORD

    def read(self, offset: int | tuple[int, int]) -> GlobalCell:
        raw = ctypes.string_at(self.addr(offset), self._WORDS * self._WORD)
        return GlobalCell(*(
            int.from_bytes(raw[k * self._WORD:(k + 1) * self._WORD], 'little') for k in range(self._WORDS)))
