"""
Attribute sites planned from recorded receiver types: method reads, instance values and slots, class
attributes, stores, module attributes, `super()` reads, property getters called directly.

Planned from what the first tier recorded (paal.feedback), for any engine: each plan says what a guarded fast path
at one instruction may assume, and nothing about how an engine lowers it.
"""
import ctypes
import types
import typing as ta

from .. import _rt
from ..bytecode.consumers import consuming_call_across
from ..bytecode.decoding import DecodedCode
from ..feedback import FeedbackBuffer
from .caches import AttrCacheEntry
from .caches import ClassAttrEntry
from .caches import ClassValueEntry
from .caches import MethodCacheEntry
from .caches import PropertyCall
from .caches import StoreAttrEntry
from .caches import SuperAttrEntry


##


def resolve_method(recv_type: type, name: str, version_offset: int, managed_flag: int) -> tuple[object, int] | None:
    # Resolve `recv_type.name` for the method inline cache - but ONLY for the case that is correct with a mere
    # type-identity + version guard (CPython's LOAD_ATTR_METHOD_NO_DICT): a *dict-less* type (no managed dict,
    # tp_dictoffset == 0) with the generic getattr, whose instances therefore cannot shadow a class method with an
    # instance attribute. Returns the resolved method + the type's current tp_version_tag, or None to leave the site
    # generic. The method is a plain Python function (which the inliner may splice) or a builtin type's method
    # descriptor (dict.get, list.append, str.join: the CALL then vectorcalls the descriptor with self as its first
    # argument - no bound method). Ordinary classes are planned by _rt.plan_instance_method instead.
    if (recv_type.__flags__ & managed_flag) or getattr(recv_type, '__dictoffset__', -1) != 0:
        return None

    if not _rt.has_generic_getattr(recv_type):
        return None  # a __getattr__ hook or __getattribute__ override: attribute lookup runs user code

    member = None
    for klass in recv_type.__mro__:
        if name in klass.__dict__:
            member = klass.__dict__[name]
            break

    if type(member) not in (types.FunctionType, types.MethodDescriptorType):
        return None  # a data descriptor, a classmethod/staticmethod, a slot wrapper: not a plain method call

    version = ctypes.c_uint32.from_address(id(recv_type) + version_offset).value
    if version == 0:  # unversioned type -> nothing stable to guard on
        return None

    return member, version


def plan_method_cache(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
) -> tuple[dict[int, MethodCacheEntry], list[object], dict[int, tuple[MethodCacheEntry, ...]], dict[int, int]]:
    # From recorded feedback, build the method inline cache: {LOAD_ATTR (method form) offset -> MethodCacheEntry} for
    # monomorphic-receiver sites: dict-less types per resolve_method, ordinary classes per _rt.plan_instance_method.
    # Also returns the type/func objects to keep alive (their addresses are baked into the code), pinned by the
    # compiled metadata. A plain-form LOAD_ATTR followed by PUSH_NULL - `check.not_none(x)` on an import-bound
    # instance, which the compiler never emits in the method form (docs/52) - is planned the same way and fused with
    # its PUSH_NULL: {LOAD_ATTR offset -> that PUSH_NULL's offset} is the fourth result, the PUSH_NULL then a no-op.
    layout = _rt.get_type_layout()
    readout = fb.readout()
    cache: dict[int, MethodCacheEntry] = {}
    poly: dict[int, tuple[MethodCacheEntry, ...]] = {}
    keepalive: list[object] = []
    fused: dict[int, int] = {}
    # (only when a CALL consumes the pair: CALL_FUNCTION_EX takes [callable, NULL, args] with no self slot, so the
    # pair would lose its receiver - `self._lock.__exit__(*args)`)
    push_null_after: dict[int, int] = {
        la.offset: pn.offset
        for b in decoded.blocks
        for k, (la, pn) in enumerate(zip(b.instrs, b.instrs[1:]))
        if la.opinfo.name == 'LOAD_ATTR' and not (la.oparg & 1) and pn.opinfo.name == 'PUSH_NULL' and
        consuming_call_across(decoded, b, k) is not None
    }

    def plan_class_receiver(cls: type, name: str) -> tuple[MethodCacheEntry, object] | None:
        # `Cls.f(x)` with Cls one class, itself (docs/54): a classmethod pushes (its function, Cls), a staticmethod or
        # a plain function on the class (its function, NULL) - no bound method made. Metaclass exactly `type` (a
        # metaclass descriptor of the name would win over the class); the class's version pins the attribute on it.
        # Another metaclass (docs/55: CPython's LOAD_ATTR_CLASS_WITH_METACLASS_CHECK) when it resolves attributes as
        # `type` does and has nothing of the name anywhere in its MRO - its version then guarded too (keys_version).
        # And more than functions (docs/55): whatever the class lookup hands back as it stands, pushed with NULL - a
        # nested class (`Messages.Error(...)`), a slot wrapper or C method read off the class
        # (`object.__setattr__(self, ...)`, `socket.close(self)`): all descriptors that return themselves for no
        # instance, or no descriptors at all.
        meta = type(cls)
        meta_version = 0
        if meta is not type:
            meta_mro = ta.cast('tuple[type, ...]', meta.__mro__)
            if any(name in vars(k) for k in meta_mro if k is not object) or any(
                    h in vars(k) for k in meta_mro if k is not type and k is not object
                    for h in ('__getattribute__', '__getattr__')):
                return None
            meta_version = _rt.type_version(meta)
            if meta_version == 0:
                return None
        value = next((k.__dict__[name] for k in cls.__mro__ if name in k.__dict__), None)
        func: object
        # Exactly a classmethod, exactly a staticmethod (docs/76): a subclass of either may have a `__get__` of its
        # own - `class classproperty(classmethod)` whose `__get__` calls the function - and read off the class it
        # is then whatever that returns, not the function and the class. (And `type(x) is`, not isinstance, which
        # asks the object for its `__class__`.)
        if type(value) is classmethod and type(value.__func__) is types.FunctionType:
            func, mode = value.__func__, 1
        elif type(value) is staticmethod and type(value.__func__) is types.FunctionType:
            func, mode = value.__func__, 2
        elif type(value) in (types.FunctionType, types.WrapperDescriptorType, types.MethodDescriptorType):
            func, mode = value, 2
        elif issubclass(type(value), type) and not hasattr(type(value), '__get__'):
            func, mode = value, 2
        else:
            return None
        version = _rt.type_version(cls)
        if version == 0:
            return None
        return MethodCacheEntry(id(cls), version, id(func), keys_version=meta_version, class_receiver=mode), func

    def plan_one(recv_type: type, name: str) -> tuple[MethodCacheEntry, object] | None:
        resolved = resolve_method(
            recv_type,
            name,
            layout['version_offset'],
            layout['managed_dict_flag'],
        )
        if resolved is not None:
            func, version = resolved
            return MethodCacheEntry(id(recv_type), version, id(func)), func
        planned = _rt.plan_instance_method(recv_type, name)
        if planned is not None:
            func, version, keys_version, valid_off = planned
            return MethodCacheEntry(id(recv_type), version, id(func), keys_version, valid_off), func
        return None

    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_ATTR':
            continue
        method_form = bool(instr.oparg & 1)
        if not method_form and instr.offset not in push_null_after:
            continue

        site = readout.get(instr.offset)
        if site is None:
            continue
        operand = site.operands[0]
        name = co_names[instr.oparg >> 1]

        if operand.is_monomorphic and operand.receiver is not None:
            if (one := plan_class_receiver(operand.receiver, name)) is not None:
                cache[instr.offset] = one[0]
                keepalive += [operand.receiver, one[1]]
                if not method_form:
                    fused[instr.offset] = push_null_after[instr.offset]
            continue
        if operand.is_monomorphic and operand.type is not None:
            if (one := plan_one(operand.type, name)) is not None:
                cache[instr.offset] = one[0]
                keepalive += [operand.type, one[1]]
                if not method_form:
                    fused[instr.offset] = push_null_after[instr.offset]

        elif method_form and operand.state == 'bimorphic' and operand.type is not None and \
                operand.type2 is not None:
            # two receiver classes (docs/43): a two-way cache, each entry with its own guards
            first, second = plan_one(operand.type, name), plan_one(operand.type2, name)
            if first is not None and second is not None:
                poly[instr.offset] = (first[0], second[0])
                keepalive += [operand.type, first[1], operand.type2, second[1]]

    return cache, keepalive, poly, fused


def plan_property_calls(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
        *,
        planned: ta.Container[int],
) -> tuple[dict[int, PropertyCall], list[object]]:
    # {LOAD_ATTR offset -> PropertyCall} for each plain-form read of a property off one receiver type whose getter
    # was not spliced (docs/55) - too big, impure, not yet compiled: the getter is called directly, CPython's
    # LOAD_ATTR_PROPERTY, where the generic read went through the descriptor, a vectorcall and the eval hook. The
    # getter a plain function of exactly one parameter.
    readout = fb.readout()
    plans: dict[int, PropertyCall] = {}
    keepalive: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_ATTR' or (instr.oparg & 1) or instr.offset in planned:
            continue
        site = readout.get(instr.offset)
        if site is None or not site.is_monomorphic or site.operands[0].type is None or \
                site.operands[0].receiver is not None:
            continue
        recv_type = site.operands[0].type
        name = co_names[instr.oparg >> 1]
        mro = getattr(recv_type, '__mro__', None)
        if not mro:
            continue
        prop = next((vars(k)[name] for k in mro if name in vars(k)), None)
        if type(prop) is not property or type(prop.fget) is not types.FunctionType:
            continue
        if any(h in vars(k) for k in mro if k is not object for h in ('__getattribute__', '__getattr__')):
            continue  # the type resolves attributes its own way: the generic path keeps that
        fget = prop.fget
        code = fget.__code__
        # CO_OPTIMIZED alone of (CO_OPTIMIZED, CO_VARARGS, CO_VARKEYWORDS); no generator / coroutine flags
        if (code.co_flags & 0x0D) != 0x01 or (code.co_flags & 0x2A0) or code.co_argcount != 1 or \
                code.co_kwonlyargcount:
            continue
        version = _rt.type_version(recv_type)
        state_addr = _rt.code_state_addr(code)
        if not version or not state_addr:
            continue
        plans[instr.offset] = PropertyCall(version, id(fget), state_addr)
        keepalive += [recv_type, prop, fget, code]
    return plans, keepalive


def plan_attr_cache(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
) -> tuple[dict[int, AttrCacheEntry], list[object], dict[int, ClassValueEntry], dict[int, ClassAttrEntry]]:
    # From recorded feedback, plan an attribute inline cache at each attribute-form LOAD_ATTR (oparg & 1 == 0) whose
    # receiver stayed one type, when CPython would read it as LOAD_ATTR_INSTANCE_VALUE: the name absent from the type
    # (no descriptor), stored in the instance's inline values. _rt does the analysis against the real type (the shared
    # keys index is not reachable from Python). The guards it implies - type version, inline values valid, slot set -
    # are emitted by the lowering, each miss falling back to the generic getattr (docs/39).
    readout = fb.readout()
    cache: dict[int, AttrCacheEntry] = {}
    class_values: dict[int, ClassValueEntry] = {}
    class_attrs: dict[int, ClassAttrEntry] = {}
    keepalive: list[object] = []

    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_ATTR' or (instr.oparg & 1):
            continue

        site = readout.get(instr.offset)
        if site is None or not site.is_monomorphic or site.operands[0].type is None:
            continue

        recv_type = site.operands[0].type
        name = co_names[instr.oparg >> 1]
        if (recv := site.operands[0].receiver) is not None:
            # the receiver was one class, itself (docs/52): its attribute, guarded by the class's version
            if (ca := _rt.plan_class_attr(recv, name)) is not None:
                class_attrs[instr.offset] = ClassAttrEntry(ca[0], ca[1], id(ca[2]), ca[3])
                keepalive += [recv, ca[2]]
            continue
        plan = _rt.plan_instance_attr(recv_type, name)
        if plan is not None:
            cache[instr.offset], pinned = AttrCacheEntry.from_plan(plan)
            if pinned is not None:
                keepalive.append(pinned)  # the shadowed default, whose type the guard reads (docs/52)
        elif (slot := _rt.plan_slot_attr(recv_type, name)) is not None:
            cache[instr.offset] = AttrCacheEntry(slot[0], slot[1], 0)  # LOAD_ATTR_SLOT (docs/42)
        elif (field := _rt.plan_tuple_field(recv_type, name)) is not None:
            cache[instr.offset] = AttrCacheEntry.tuple_field(*field)  # a NamedTuple field (docs/45)
        elif (cv := _rt.plan_class_value(recv_type, name)) is not None:
            # a class constant through the instance (docs/52): the value pinned with the type
            class_values[instr.offset] = ClassValueEntry(cv[0], cv[1], cv[2], id(cv[3]))
            keepalive.append(cv[3])
        else:
            continue
        keepalive.append(recv_type)

    return cache, keepalive, class_values, class_attrs


def plan_method_form_values(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
        planned: ta.Container[int],
) -> tuple[dict[int, AttrCacheEntry], list[object]]:
    # Method-form LOAD_ATTR sites whose attribute is an instance value, not a method (docs/55): a callable kept in an
    # attribute and called - `self._clock()`, `self.__ref()`. CPython reads it as LOAD_ATTR_INSTANCE_VALUE whatever
    # the form (the method form pushes a NULL beside the value); the method cache plans only what it finds on the
    # type, so these went to the generic lookup. Planned exactly as the attribute form's instance values are - and
    # kept apart from that cache, whose sites the loop and inline analyses take to push one value.
    readout = fb.readout()
    cache: dict[int, AttrCacheEntry] = {}
    keepalive: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_ATTR' or not (instr.oparg & 1) or instr.offset in planned:
            continue
        site = readout.get(instr.offset)
        if site is None or not site.is_monomorphic or site.operands[0].type is None or \
                site.operands[0].receiver is not None:
            continue
        recv_type = site.operands[0].type
        plan = _rt.plan_instance_attr(recv_type, co_names[instr.oparg >> 1])
        if plan is None:
            continue
        cache[instr.offset], pinned = AttrCacheEntry.from_plan(plan)
        if pinned is not None:
            keepalive.append(pinned)
        keepalive.append(recv_type)
    return cache, keepalive


def plan_module_attrs(decoded: DecodedCode, fb: FeedbackBuffer) -> list[int]:
    # LOAD_ATTR sites (either form) whose recorded receiver stayed exactly the module type (docs/45): each reads the
    # module's dict through a self-filling cell, as LOAD_GLOBAL reads globals - CPython's LOAD_ATTR_MODULE
    readout = fb.readout()
    return [
        instr.offset
        for instr in decoded.instrs
        if instr.opinfo.name == 'LOAD_ATTR'
        and (site := readout.get(instr.offset)) is not None
        and site.is_monomorphic
        and site.operands[0].type is types.ModuleType
    ]


def plan_store_cache(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
) -> tuple[dict[int, StoreAttrEntry], list[object]]:
    # STORE_ATTR sites whose owner (the second operand) stayed one type that _rt can plan a store for (docs/43)
    readout = fb.readout()
    cache: dict[int, StoreAttrEntry] = {}
    keepalive: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'STORE_ATTR':
            continue
        site = readout.get(instr.offset)
        if site is None or len(site.operands) != 2 or not site.operands[1].is_monomorphic:
            continue
        owner_type = site.operands[1].type
        if owner_type is None:
            continue
        plan = _rt.plan_store_attr(owner_type, co_names[instr.oparg])
        if plan is None:
            continue
        cache[instr.offset] = StoreAttrEntry(*plan)
        keepalive.append(owner_type)
    return cache, keepalive


_METHOD_DESCRIPTOR_FLAG = 1 << 17  # Py_TPFLAGS_METHOD_DESCRIPTOR


def plan_super_attrs(
        decoded: DecodedCode, fb: FeedbackBuffer, code: types.CodeType,
) -> tuple[dict[int, SuperAttrEntry], list[object]]:
    # Each method-form LOAD_SUPER_ATTR whose self stayed one type T (docs/54): the class is the one of T's MRO that
    # owns this very code (the method being compiled - `super()` names no other), and `super(cls, self).name` is then
    # the first `name` after cls in T's MRO, fixed while T's version holds (a base's dict changing invalidates it). A
    # method descriptor there (a function, a slot wrapper such as object.__init__, a C method) is what CPython's
    # LOAD_SUPER_ATTR_METHOD pushes with self: planned; anything else - a property, a classmethod, absent - is not.
    readout = fb.readout()
    plans: dict[int, SuperAttrEntry] = {}
    keepalive: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_SUPER_ATTR' or not (instr.oparg & 1):
            continue
        site = readout.get(instr.offset)
        if site is None or len(site.operands) != 3:
            continue
        self_fb = site.operands[2]
        if not self_fb.is_monomorphic or self_fb.type is None or self_fb.receiver is not None:
            continue
        self_type = self_fb.type
        mro = getattr(self_type, '__mro__', None)
        if not mro:
            continue
        owner = next((k for k in mro if any(getattr(v, '__code__', None) is code for v in vars(k).values())), None)
        if owner is None:
            continue
        name = code.co_names[instr.oparg >> 2]
        attr = next((vars(k)[name] for k in mro[mro.index(owner) + 1:] if name in vars(k)), None)
        if attr is None or not (type(attr).__flags__ & _METHOD_DESCRIPTOR_FLAG):
            continue
        version = _rt.type_version(self_type)
        if not version:
            continue
        plans[instr.offset] = SuperAttrEntry(id(owner), version, id(attr))
        keepalive += [owner, self_type, attr]
    return plans, keepalive
