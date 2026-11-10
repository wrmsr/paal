"""
The inline-cache plans the optimizing tier compiles in: what a guarded fast path was planned against. Planned in
codegen from recorded feedback (with the _rt layer's analysis of the real types), consumed by the lowering and the
inliner, and kept in the compiled metadata for observability.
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

    # the cached plain function (pinned by the compiled metadata)
    func_addr: int

    # 0 for a dict-less type; else the shared-keys version taken with the method's name absent from them
    keys_version: int = 0

    # byte offset of the inline values' `valid` flag in an instance (ordinary classes only)
    valid_offset: int = 0

    @property
    def guards_shadowing(self) -> bool:
        """True for an ordinary class: the instance-shadowing guards (inline values valid, keys version) apply."""

        return self.keys_version != 0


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

    kind: str  # 'isinstance' | 'len'
    func_addr: int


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

    @property
    def filled(self) -> bool:
        return self.guard != 0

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


def record_ctor_key(offset: int) -> tuple[int, int]:
    """The cache-cell key of a RecordCtor CALL site: its __new__'s namespace entry for _tuple_new (docs/45)."""

    return (-2, offset)


def module_attr_key(offset: int) -> tuple[int, int]:
    """The cache-cell key of a LOAD_ATTR_MODULE site (docs/45): a module's dict read through a global-style cell."""

    return (-1, offset)


class GlobalCacheCells:
    """
    The LOAD_GLOBAL sites' self-filling cache cells (docs/42): three machine words per site, zeroed (empty), whose
    addresses are baked into the generated code. The fast path reads them; only the C slow path writes them. Like the
    feedback buffer, kept alive by the compiled metadata (co_extra) for exactly the code's lifetime, and never resized.
    """

    _WORDS = 3
    _WORD = 8

    def __init__(self, offsets: ta.Iterable[int | tuple[int, int]]) -> None:
        super().__init__()

        # keys: the code's own LOAD_GLOBAL offsets, and (callee code id, offset) for an inlined body's (docs/44)
        self._index = {off: i for i, off in enumerate(dict.fromkeys(offsets))}
        self._buf = bytearray(max(1, len(self._index)) * self._WORDS * self._WORD)
        self._view = (ctypes.c_char * len(self._buf)).from_buffer(self._buf)  # pins the bytearray against resize
        self._addr = ctypes.addressof(self._view)

    @property
    def offsets(self) -> ta.KeysView[int | tuple[int, int]]:
        return self._index.keys()

    def addr(self, offset: int | tuple[int, int]) -> int:
        """The cell address for the LOAD_GLOBAL at this bytecode offset."""

        return self._addr + self._index[offset] * self._WORDS * self._WORD

    def read(self, offset: int | tuple[int, int]) -> GlobalCell:
        base = self._index[offset] * self._WORDS * self._WORD
        words = [int.from_bytes(self._buf[base + k * self._WORD:base + (k + 1) * self._WORD], 'little')
                 for k in range(self._WORDS)]
        return GlobalCell(*words)
