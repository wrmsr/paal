"""
Attribute sites planned from recorded receiver types: method reads, class members, and `super()` reads.

Planned from what the first tier recorded (paal.feedback), for any engine: each plan says what a guarded fast path
at one instruction may assume, and nothing about how an engine lowers it.
"""
import ctypes as ct
import types

from .. import _rt
from ..bytecode.decoding import DecodedCode
from ..feedback import Readout
from .caches import MethodCacheEntry
from .caches import SuperAttrEntry


##


def resolve_method(
        recv_type: type,
        name: str,
        version_offset: int,
        managed_flag: int,
) -> tuple[object, int] | None:
    if (recv_type.__flags__ & managed_flag) or getattr(recv_type, '__dictoffset__', -1) != 0:
        return None

    if not _rt.has_generic_getattr(recv_type):
        return None

    member = None
    for klass in recv_type.__mro__:
        if name in klass.__dict__:
            member = klass.__dict__[name]
            break

    if type(member) not in (types.FunctionType, types.MethodDescriptorType):
        return None

    version = ct.c_uint32.from_address(id(recv_type) + version_offset).value
    if version == 0:
        return None

    return member, version


def class_member(cls: type, name: str) -> tuple[MethodCacheEntry, object] | None:
    meta = type(cls)
    meta_version = 0
    if meta is not type:
        meta_mro = meta.__mro__
        if (
                any(name in vars(k) for k in meta_mro if k is not object) or
                any(
                    h in vars(k)
                    for k in meta_mro
                    if k is not type
                    and k is not object
                    for h in ('__getattribute__', '__getattr__')
                )
        ):
            return None

        meta_version = _rt.type_version(meta)
        if meta_version == 0:
            return None

    value = next((k.__dict__[name] for k in cls.__mro__ if name in k.__dict__), None)
    func: object
    if type(value) is classmethod and type(value.__func__) is types.FunctionType:
        func, mode = value.__func__, 1

    elif type(value) is staticmethod and type(value.__func__) is types.FunctionType:
        func, mode = value.__func__, 2

    elif type(value) in (types.FunctionType, types.WrapperDescriptorType, types.MethodDescriptorType):
        func, mode = value, 2

    elif type(value) is types.ClassMethodDescriptorType and issubclass(cls, value.__objclass__):
        func, mode = value, 1

    elif issubclass(type(value), type) and not hasattr(type(value), '__get__'):
        func, mode = value, 2

    else:
        return None

    version = _rt.type_version(cls)
    if version == 0:
        return None
    return (
        MethodCacheEntry(
            id(cls),
            version,
            id(func),
            keys_version=meta_version,
            class_receiver=mode,
        ),
        func,
    )


def instance_method(recv_type: type, name: str) -> tuple[MethodCacheEntry, object] | None:
    layout = _rt.get_type_layout()
    resolved = resolve_method(
        recv_type,
        name,
        layout['version_offset'],
        layout['managed_dict_flag'],
    )
    if resolved is not None:
        func, version = resolved
        return (
            MethodCacheEntry(
                id(recv_type),
                version,
                id(func),
            ),
            func,
        )

    planned = _rt.plan_instance_method(recv_type, name)
    if planned is not None:
        func, version, keys_version, valid_off = planned
        return (
            MethodCacheEntry(
                id(recv_type),
                version,
                id(func),
                keys_version,
                valid_off,
            ),
            func,
        )

    return None


_METHOD_DESCRIPTOR_FLAG = 1 << 17  # Py_TPFLAGS_METHOD_DESCRIPTOR


def plan_super_attrs(
        decoded: DecodedCode,
        fb: Readout,
        code: types.CodeType,
) -> tuple[dict[int, SuperAttrEntry], list[object]]:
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
