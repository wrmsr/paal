"""
The inline-cache plans the optimizing tier compiles in: what a guarded fast path was planned against. Planned in
codegen from recorded feedback (with the _rt layer's analysis of the real types), consumed by the lowering and the
inliner, and kept in the compiled metadata for observability.
"""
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
    An attribute read off an ordinary instance, planned as CPython's LOAD_ATTR_INSTANCE_VALUE (docs/39): guard the
    type's version and the instance's inline values still valid, then read the value slot.
    """

    # the receiver type's tp_version_tag (unique per type state: it also pins tp_basicsize, which places the values)
    version: int

    # byte offsets from the instance: the attribute's inline value slot, and the inline values' `valid` flag
    value_offset: int
    valid_offset: int
