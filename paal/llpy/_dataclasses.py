# @paal-generated
# type: ignore
# ruff: noqa
# flake8: noqa


##


REGISTRY_BY_SPEC_KEY = {}
REGISTRY_BY_CLS_NAME = {}


def _register(**kwargs):
    def inner(fn):
        for key in kwargs['spec_keys']:
            if key in REGISTRY_BY_SPEC_KEY:
                raise RuntimeError('Conflicting dataclass cache key')
            REGISTRY_BY_SPEC_KEY[key] = (kwargs, fn)
        REGISTRY_BY_CLS_NAME.update({cn: (kwargs, fn) for cn in kwargs['cls_names']})
        return fn
    return inner


##


IMPLEMENTATION_KEY = '6edd1e1376cc776e4aa3debbfad8eeba96364f413a2e407e2e770a98876aca8a'


@_register(
    installer_sha1='5d826eb0126f53aa6d9d88a9557ad945905648bc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('addr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('mem', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.llpy.compiler', 'CompiledStub'),
    ),
)
def _process_dataclass__5d826eb0126f53aa6d9d88a9557ad945905648bc():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.name == other.name and
                    self.addr == other.addr and
                    self.size == other.size and
                    self.mem == other.mem
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'addr', 'size', 'mem'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __dc_gen__frozen_field_names__:
                raise __dc_gen__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __dc_gen__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __dc_gen__frozen_field_names__:
                raise __dc_gen__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __dc_gen__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.name,
                self.addr,
                self.size,
                self.mem,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            addr,
            size,
            mem,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'mem', mem)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'addr',
                'size',
                'mem',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"addr={self.addr!r}, "
                f"size={self.size!r}, "
                f"mem={self.mem!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3ec9c9373b7f51c6c3283beede6199b66014d161',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('v', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('mt', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('cval', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',"
            "), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.llpy.intrinsics', 'Val'),
    ),
)
def _process_dataclass__3ec9c9373b7f51c6c3283beede6199b66014d161():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cval__ = __dc_gen__spec__.fields[2].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.v == other.v and
                    self.mt == other.mt and
                    self.cval == other.cval
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('v', 'mt', 'cval'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __dc_gen__frozen_field_names__:
                raise __dc_gen__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __dc_gen__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __dc_gen__frozen_field_names__:
                raise __dc_gen__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __dc_gen__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.v,
                self.mt,
                self.cval,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            v,
            mt,
            cval=__dc_gen__init__default__cval__,
        ):
            __dc_gen__object_setattr__(self, 'v', v)
            __dc_gen__object_setattr__(self, 'mt', mt)
            __dc_gen__object_setattr__(self, 'cval', cval)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'v',
                'mt',
                'cval',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"v={self.v!r}, "
                f"mt={self.mt!r}, "
                f"cval={self.cval!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4535a3afc5c95ee17519f21b7a25e3b601a47c51',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('ret_mt', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('inline_exit', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('inline_returns', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (("
            "'ns', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('declared', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), "
            "('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.llpy.lowering', '_FnCtx'),
    ),
)
def _process_dataclass__4535a3afc5c95ee17519f21b7a25e3b601a47c51():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.ret_mt == other.ret_mt and
                    self.inline_exit == other.inline_exit and
                    self.inline_returns == other.inline_returns and
                    self.ns == other.ns and
                    self.declared == other.declared
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            ret_mt,
            inline_exit,
            inline_returns,
            ns,
            declared,
        ):
            self.ret_mt = ret_mt
            self.inline_exit = inline_exit
            self.inline_returns = inline_returns
            self.ns = ns
            self.declared = declared

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ret_mt',
                'inline_exit',
                'inline_returns',
                'ns',
                'declared',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"ret_mt={self.ret_mt!r}")
            parts.append(f"inline_exit={self.inline_exit!r}")
            if (s := __dc_gen__short_repr__(self.inline_returns)) is not None:
                parts.append(f"inline_returns={s}")
            if (s := __dc_gen__short_repr__(self.ns)) is not None:
                parts.append(f"ns={s}")
            if (s := __dc_gen__short_repr__(self.declared)) is not None:
                parts.append(f"declared={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8d8d333c5d8d0c77eecc8e3cf4f97d1c6c36b668',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('hdr_label', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('exit_label', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('cont_edges', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('b"
            "reak_edges', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), "
            "((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.llpy.lowering', '_LoopCtx'),
    ),
)
def _process_dataclass__8d8d333c5d8d0c77eecc8e3cf4f97d1c6c36b668():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.hdr_label == other.hdr_label and
                    self.exit_label == other.exit_label and
                    self.cont_edges == other.cont_edges and
                    self.break_edges == other.break_edges
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            hdr_label,
            exit_label,
            cont_edges,
            break_edges,
        ):
            self.hdr_label = hdr_label
            self.exit_label = exit_label
            self.cont_edges = cont_edges
            self.break_edges = break_edges

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'hdr_label',
                'exit_label',
                'cont_edges',
                'break_edges',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"hdr_label={self.hdr_label!r}")
            parts.append(f"exit_label={self.exit_label!r}")
            if (s := __dc_gen__short_repr__(self.cont_edges)) is not None:
                parts.append(f"cont_edges={s}")
            if (s := __dc_gen__short_repr__(self.break_edges)) is not None:
                parts.append(f"break_edges={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1373c8016e1947bba03034ca242feed16c3596e7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('elem_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "elem_size', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.llpy.types', 'ArrayField'),
    ),
)
def _process_dataclass__1373c8016e1947bba03034ca242feed16c3596e7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.offset == other.offset and
                    self.elem_type == other.elem_type and
                    self.elem_size == other.elem_size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('offset', 'elem_type', 'elem_size'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __dc_gen__frozen_field_names__:
                raise __dc_gen__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __dc_gen__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __dc_gen__frozen_field_names__:
                raise __dc_gen__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __dc_gen__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.offset,
                self.elem_type,
                self.elem_size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            elem_type,
            elem_size,
        ):
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'elem_type', elem_type)
            __dc_gen__object_setattr__(self, 'elem_size', elem_size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'offset',
                'elem_type',
                'elem_size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"offset={self.offset!r}, "
                f"elem_type={self.elem_type!r}, "
                f"elem_size={self.elem_size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2e06f41e87daaed1f2ffddbc0b1360317dffb49a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('mtype', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('atom"
            "ic', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.llpy.types', 'Field'),
    ),
)
def _process_dataclass__2e06f41e87daaed1f2ffddbc0b1360317dffb49a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__atomic__ = __dc_gen__spec__.fields[2].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.offset == other.offset and
                    self.mtype == other.mtype and
                    self.atomic == other.atomic
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('offset', 'mtype', 'atomic'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __dc_gen__frozen_field_names__:
                raise __dc_gen__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __dc_gen__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __dc_gen__frozen_field_names__:
                raise __dc_gen__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __dc_gen__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.offset,
                self.mtype,
                self.atomic,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            mtype,
            atomic=__dc_gen__init__default__atomic__,
        ):
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'mtype', mtype)
            __dc_gen__object_setattr__(self, 'atomic', atomic)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'offset',
                'mtype',
                'atomic',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"offset={self.offset!r}, "
                f"mtype={self.mtype!r}, "
                f"atomic={self.atomic!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9a5039cd525a4e53ff16dd733cfe3ca25c6397aa',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('bits', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('signed', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'value', False), (('is_float', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'value', False), (('is_ptr', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'value', False), (('struct', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (F"
            "alse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.llpy.types', 'MType'),
    ),
)
def _process_dataclass__9a5039cd525a4e53ff16dd733cfe3ca25c6397aa():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__is_float__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__is_ptr__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__signed__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__struct__ = __dc_gen__spec__.fields[6].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.name == other.name and
                    self.ty == other.ty and
                    self.bits == other.bits and
                    self.signed == other.signed and
                    self.is_float == other.is_float and
                    self.is_ptr == other.is_ptr and
                    self.struct == other.struct
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'ty', 'bits', 'signed', 'is_float', 'is_ptr', 'struct'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __dc_gen__frozen_field_names__:
                raise __dc_gen__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __dc_gen__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __dc_gen__frozen_field_names__:
                raise __dc_gen__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __dc_gen__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.name,
                self.ty,
                self.bits,
                self.signed,
                self.is_float,
                self.is_ptr,
                self.struct,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            ty,
            bits,
            signed=__dc_gen__init__default__signed__,
            is_float=__dc_gen__init__default__is_float__,
            is_ptr=__dc_gen__init__default__is_ptr__,
            struct=__dc_gen__init__default__struct__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'bits', bits)
            __dc_gen__object_setattr__(self, 'signed', signed)
            __dc_gen__object_setattr__(self, 'is_float', is_float)
            __dc_gen__object_setattr__(self, 'is_ptr', is_ptr)
            __dc_gen__object_setattr__(self, 'struct', struct)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'ty',
                'bits',
                'signed',
                'is_float',
                'is_ptr',
                'struct',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"ty={self.ty!r}, "
                f"bits={self.bits!r}, "
                f"signed={self.signed!r}, "
                f"is_float={self.is_float!r}, "
                f"is_ptr={self.is_ptr!r}, "
                f"struct={self.struct!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
