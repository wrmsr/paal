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
    installer_sha1='bb581c58c95dbe91499b27279e5fa7800a42a819',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('e', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.iterables', 'IterableMarshaler'),
        ('paal.utils.marshal.composite.maybes', 'MaybeMarshaler'),
        ('paal.utils.marshal.composite.maybes', 'MaybeUnmarshaler'),
        ('paal.utils.marshal.composite.optionals', 'OptionalMarshaler'),
        ('paal.utils.marshal.composite.optionals', 'OptionalUnmarshaler'),
        ('paal.utils.marshal.composite.tuples', 'VariadicTupleMarshaler'),
        ('paal.utils.marshal.composite.tuples', 'VariadicTupleUnmarshaler'),
    ),
)
def _process_dataclass__bb581c58c95dbe91499b27279e5fa7800a42a819():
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
                    self.e == other.e
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('e',))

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
                self.e,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            e,
        ):
            __dc_gen__object_setattr__(self, 'e', e)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'e',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"e={self.e!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='afe7e8c3232fe14790f56d69aeb3d72f2b4ee425',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('e', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ctor', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add'"
            ",), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.iterables', 'IterableUnmarshaler'),
    ),
)
def _process_dataclass__afe7e8c3232fe14790f56d69aeb3d72f2b4ee425():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ctor__ = __dc_gen__spec__.fields[2].default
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
                    self.cls == other.cls and
                    self.e == other.e and
                    self.ctor == other.ctor
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'e', 'ctor'))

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
                self.cls,
                self.e,
                self.ctor,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            e,
            ctor=__dc_gen__init__default__ctor__,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'e', e)
            __dc_gen__object_setattr__(self, 'ctor', ctor)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'e',
                'ctor',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"e={self.e!r}, "
                f"ctor={self.ctor!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='11f35500a6a91a37108dc83cbc37425015a578ba',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('e', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('vs', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fals"
            "e,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.literals', 'LiteralMarshaler'),
        ('paal.utils.marshal.composite.literals', 'LiteralUnmarshaler'),
    ),
)
def _process_dataclass__11f35500a6a91a37108dc83cbc37425015a578ba():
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
                    self.e == other.e and
                    self.vs == other.vs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('e', 'vs'))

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
                self.e,
                self.vs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            e,
            vs,
        ):
            __dc_gen__object_setattr__(self, 'e', e)
            __dc_gen__object_setattr__(self, 'vs', vs)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'e',
                'vs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"e={self.e!r}, "
                f"vs={self.vs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='83305636bab70451d711013ff10f89412d2129b1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('ke', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('ve', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.mappings', 'MappingMarshaler'),
    ),
)
def _process_dataclass__83305636bab70451d711013ff10f89412d2129b1():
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
                    self.ke == other.ke and
                    self.ve == other.ve
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ke', 've'))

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
                self.ke,
                self.ve,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ke,
            ve,
        ):
            __dc_gen__object_setattr__(self, 'ke', ke)
            __dc_gen__object_setattr__(self, 've', ve)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ke',
                've',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ke={self.ke!r}, "
                f"ve={self.ve!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='732f75a19e1565a199e8f7efc78072e6c7b89eac',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('ke', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ve', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('ctor', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, Fal"
            "se), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.mappings', 'MappingUnmarshaler'),
    ),
)
def _process_dataclass__732f75a19e1565a199e8f7efc78072e6c7b89eac():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ctor__ = __dc_gen__spec__.fields[3].default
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
                    self.cls == other.cls and
                    self.ke == other.ke and
                    self.ve == other.ve and
                    self.ctor == other.ctor
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'ke', 've', 'ctor'))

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
                self.cls,
                self.ke,
                self.ve,
                self.ctor,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            ke,
            ve,
            ctor=__dc_gen__init__default__ctor__,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'ke', ke)
            __dc_gen__object_setattr__(self, 've', ve)
            __dc_gen__object_setattr__(self, 'ctor', ctor)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'ke',
                've',
                'ctor',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"ke={self.ke!r}, "
                f"ve={self.ve!r}, "
                f"ctor={self.ctor!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1c6f5a2e540b5f198e35ab9466621451d690ee5c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('es', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.tuples', 'FixedTupleMarshaler'),
        ('paal.utils.marshal.composite.tuples', 'FixedTupleUnmarshaler'),
    ),
)
def _process_dataclass__1c6f5a2e540b5f198e35ab9466621451d690ee5c():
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
                    self.es == other.es
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('es',))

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
                self.es,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            es,
        ):
            __dc_gen__object_setattr__(self, 'es', es)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'es',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"es={self.es!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='32a8e3988d15c814b39769dc91ee2b105ad662a0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('v_ty', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('l', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('x', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add'"
            ",), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.unions.literals', 'LiteralUnionMarshaler'),
        ('paal.utils.marshal.composite.unions.literals', 'LiteralUnionUnmarshaler'),
    ),
)
def _process_dataclass__32a8e3988d15c814b39769dc91ee2b105ad662a0():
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
                    self.v_ty == other.v_ty and
                    self.l == other.l and
                    self.x == other.x
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('v_ty', 'l', 'x'))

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
                self.v_ty,
                self.l,
                self.x,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            v_ty,
            l,
            x,
        ):
            __dc_gen__object_setattr__(self, 'v_ty', v_ty)
            __dc_gen__object_setattr__(self, 'l', l)
            __dc_gen__object_setattr__(self, 'x', x)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'v_ty',
                'l',
                'x',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"v_ty={self.v_ty!r}, "
                f"l={self.l!r}, "
                f"x={self.x!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b300688eca687d7b66dcf883ddc6211fc862bbe5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('tys', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('x', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False"
            ",), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.unions.primitives', 'PrimitiveUnionMarshaler'),
        ('paal.utils.marshal.composite.unions.primitives', 'PrimitiveUnionUnmarshaler'),
    ),
)
def _process_dataclass__b300688eca687d7b66dcf883ddc6211fc862bbe5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__x__ = __dc_gen__spec__.fields[1].default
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
                    self.tys == other.tys and
                    self.x == other.x
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('tys', 'x'))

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
                self.tys,
                self.x,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            tys,
            x=__dc_gen__init__default__x__,
        ):
            __dc_gen__object_setattr__(self, 'tys', tys)
            __dc_gen__object_setattr__(self, 'x', x)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'tys',
                'x',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"tys={self.tys!r}, "
                f"x={self.x!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='baa396478fb4f48175b25df0095d26084fbc2769',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('tys', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.unions.primitives', 'PrimitiveUnionMarshalerFactory'),
        ('paal.utils.marshal.composite.unions.primitives', 'PrimitiveUnionUnmarshalerFactory'),
    ),
)
def _process_dataclass__baa396478fb4f48175b25df0095d26084fbc2769():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__tys__ = __dc_gen__spec__.fields[0].default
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
                    self.tys == other.tys
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('tys',))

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
                self.tys,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            tys=__dc_gen__init__default__tys__,
        ):
            __dc_gen__object_setattr__(self, 'tys', tys)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'tys',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"tys={self.tys!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='db07904f3e751f1e3de304b69f1c2d957f9ab57b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('pred', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('factory', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False)"
            ", ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.factories.filtered', 'FilteredMarshalerFactory'),
        ('paal.utils.marshal.factories.filtered', 'FilteredUnmarshalerFactory'),
    ),
)
def _process_dataclass__db07904f3e751f1e3de304b69f1c2d957f9ab57b():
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
                    self.pred == other.pred and
                    self.factory == other.factory
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('pred', 'factory'))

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
                self.pred,
                self.factory,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            pred,
            factory,
        ):
            __dc_gen__object_setattr__(self, 'pred', pred)
            __dc_gen__object_setattr__(self, 'factory', factory)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'pred',
                'factory',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"pred={self.pred!r}, "
                f"factory={self.factory!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7c6ff8c91498d7acda84d9298a100fbad5e242bd',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('fs', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.factories.multi', 'MultiMarshalerFactory'),
        ('paal.utils.marshal.factories.multi', 'MultiUnmarshalerFactory'),
    ),
)
def _process_dataclass__7c6ff8c91498d7acda84d9298a100fbad5e242bd():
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
                    self.fs == other.fs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('fs',))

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
                self.fs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fs,
        ):
            __dc_gen__object_setattr__(self, 'fs', fs)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'fs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fs={self.fs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='704b11f470f42b50d53e38da2086bcafc2d9c7c5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('m', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.factories.typemap', 'TypeMapDuplexFactory'),
        ('paal.utils.marshal.factories.typemap', 'TypeMapMarshalerFactory'),
        ('paal.utils.marshal.factories.typemap', 'TypeMapUnmarshalerFactory'),
    ),
)
def _process_dataclass__704b11f470f42b50d53e38da2086bcafc2d9c7c5():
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
                    self.m == other.m
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('m',))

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
                self.m,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            m,
        ):
            __dc_gen__object_setattr__(self, 'm', m)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'm',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"m={self.m!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='656f812e660539dc56850c6b2be015b9ef9cf901',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('alts', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('omit_if', True"
            ", True, None, True, True, None, False, None), 'instance', 'value', False), (('default', True, True, None, "
            "False, True, None, False, None), 'instance', 'value', False), (('embed', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', False), (('generic_replace', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('no_marshal', True, True, None, True, True, None, False, None), "
            "'instance', 'value', False), (('no_unmarshal', True, True, None, True, True, None, False, None), 'instance"
            "', 'value', False), (('marshal_via', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('unmarshal_via', True, True, None, True, True, None, False, None), 'instance', 'value', False)"
            ", (('_default_key', False, False, None, True, True, None, False, None), 'instance', 'missing', False)), Fa"
            "lse), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.api', 'FieldOptions'),
    ),
)
def _process_dataclass__656f812e660539dc56850c6b2be015b9ef9cf901():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__alts__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__default__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__embed__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__generic_replace__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__marshal_via__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__name__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__no_marshal__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__no_unmarshal__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__omit_if__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__unmarshal_via__ = __dc_gen__spec__.fields[9].default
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
                    self.alts == other.alts and
                    self.omit_if == other.omit_if and
                    self.embed == other.embed and
                    self.generic_replace == other.generic_replace and
                    self.no_marshal == other.no_marshal and
                    self.no_unmarshal == other.no_unmarshal and
                    self.marshal_via == other.marshal_via and
                    self.unmarshal_via == other.unmarshal_via and
                    self._default_key == other._default_key
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'alts', 'omit_if', 'default', 'embed', 'generic_replace', 'no_marshal', 'no_unmarshal', 'marshal_via', 'unmarshal_via', '_default_key'))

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
                self.alts,
                self.omit_if,
                self.embed,
                self.generic_replace,
                self.no_marshal,
                self.no_unmarshal,
                self.marshal_via,
                self.unmarshal_via,
                self._default_key,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            name=__dc_gen__init__default__name__,
            alts=__dc_gen__init__default__alts__,
            omit_if=__dc_gen__init__default__omit_if__,
            default=__dc_gen__init__default__default__,
            embed=__dc_gen__init__default__embed__,
            generic_replace=__dc_gen__init__default__generic_replace__,
            no_marshal=__dc_gen__init__default__no_marshal__,
            no_unmarshal=__dc_gen__init__default__no_unmarshal__,
            marshal_via=__dc_gen__init__default__marshal_via__,
            unmarshal_via=__dc_gen__init__default__unmarshal_via__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'alts', alts)
            __dc_gen__object_setattr__(self, 'omit_if', omit_if)
            __dc_gen__object_setattr__(self, 'default', default)
            __dc_gen__object_setattr__(self, 'embed', embed)
            __dc_gen__object_setattr__(self, 'generic_replace', generic_replace)
            __dc_gen__object_setattr__(self, 'no_marshal', no_marshal)
            __dc_gen__object_setattr__(self, 'no_unmarshal', no_unmarshal)
            __dc_gen__object_setattr__(self, 'marshal_via', marshal_via)
            __dc_gen__object_setattr__(self, 'unmarshal_via', unmarshal_via)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'alts',
                'omit_if',
                'default',
                'embed',
                'generic_replace',
                'no_marshal',
                'no_unmarshal',
                'marshal_via',
                'unmarshal_via',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"alts={self.alts!r}, "
                f"omit_if={self.omit_if!r}, "
                f"default={self.default!r}, "
                f"embed={self.embed!r}, "
                f"generic_replace={self.generic_replace!r}, "
                f"no_marshal={self.no_marshal!r}, "
                f"no_unmarshal={self.no_unmarshal!r}, "
                f"marshal_via={self.marshal_via!r}, "
                f"unmarshal_via={self.unmarshal_via!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d725fd124d12416a32bb5d3e5a05543a38ad3193',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('field_naming', True, True, None, True, True, None, False, None), 'instance', 'value', "
            "False), (('ignore_unknown', True, True, None, True, True, None, False, None), 'instance', 'value', False),"
            " (('unwrap_if_single_field', True, True, None, True, True, None, False, None), 'instance', 'value', False)"
            ", (('unknown_field', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('sou"
            "rce_field', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('field_defaul"
            "ts', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('fields', True, True"
            ", None, True, True, None, False, None), 'instance', 'value', False), (('_specials', False, False, None, Fa"
            "lse, True, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Tr"
            "ue), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.api', 'ObjectOptions'),
    ),
)
def _process_dataclass__d725fd124d12416a32bb5d3e5a05543a38ad3193():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__field_defaults__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__field_naming__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__fields__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__ignore_unknown__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__source_field__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__unknown_field__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__unwrap_if_single_field__ = __dc_gen__spec__.fields[2].default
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
                    self.field_naming == other.field_naming and
                    self.ignore_unknown == other.ignore_unknown and
                    self.unwrap_if_single_field == other.unwrap_if_single_field and
                    self.unknown_field == other.unknown_field and
                    self.source_field == other.source_field and
                    self.field_defaults == other.field_defaults and
                    self.fields == other.fields
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('field_naming', 'ignore_unknown', 'unwrap_if_single_field', 'unknown_field', 'source_field', 'field_defaults', 'fields', '_specials'))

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
                self.field_naming,
                self.ignore_unknown,
                self.unwrap_if_single_field,
                self.unknown_field,
                self.source_field,
                self.field_defaults,
                self.fields,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            field_naming=__dc_gen__init__default__field_naming__,
            ignore_unknown=__dc_gen__init__default__ignore_unknown__,
            unwrap_if_single_field=__dc_gen__init__default__unwrap_if_single_field__,
            unknown_field=__dc_gen__init__default__unknown_field__,
            source_field=__dc_gen__init__default__source_field__,
            field_defaults=__dc_gen__init__default__field_defaults__,
            fields=__dc_gen__init__default__fields__,
        ):
            __dc_gen__object_setattr__(self, 'field_naming', field_naming)
            __dc_gen__object_setattr__(self, 'ignore_unknown', ignore_unknown)
            __dc_gen__object_setattr__(self, 'unwrap_if_single_field', unwrap_if_single_field)
            __dc_gen__object_setattr__(self, 'unknown_field', unknown_field)
            __dc_gen__object_setattr__(self, 'source_field', source_field)
            __dc_gen__object_setattr__(self, 'field_defaults', field_defaults)
            __dc_gen__object_setattr__(self, 'fields', fields)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'field_naming',
                'ignore_unknown',
                'unwrap_if_single_field',
                'unknown_field',
                'source_field',
                'field_defaults',
                'fields',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"field_naming={self.field_naming!r}, "
                f"ignore_unknown={self.ignore_unknown!r}, "
                f"unwrap_if_single_field={self.unwrap_if_single_field!r}, "
                f"unknown_field={self.unknown_field!r}, "
                f"source_field={self.source_field!r}, "
                f"field_defaults={self.field_defaults!r}, "
                f"fields={self.fields!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0006aa19b601906012d5eeb1fc57f12c54e7536c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('opts', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.api', 'ObjectOptionsMetadata'),
    ),
)
def _process_dataclass__0006aa19b601906012d5eeb1fc57f12c54e7536c():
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
                    self.opts == other.opts
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('opts',))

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
                self.opts,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            opts,
        ):
            __dc_gen__object_setattr__(self, 'opts', opts)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'opts',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"opts={self.opts!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8049fc7e3790483c88da98e3275d15a3b193a287',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('unknown', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            "), (('source', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('_set', Fa"
            "lse, False, None, False, True, None, False, None), 'instance', 'missing', False)), False), ((False,), (), "
            "('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.api', 'ObjectSpecials'),
    ),
)
def _process_dataclass__8049fc7e3790483c88da98e3275d15a3b193a287():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__source__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__unknown__ = __dc_gen__spec__.fields[0].default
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
                    self.unknown == other.unknown and
                    self.source == other.source
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('unknown', 'source', '_set'))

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
                self.unknown,
                self.source,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            unknown=__dc_gen__init__default__unknown__,
            source=__dc_gen__init__default__source__,
        ):
            __dc_gen__object_setattr__(self, 'unknown', unknown)
            __dc_gen__object_setattr__(self, 'source', source)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'unknown',
                'source',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"unknown={self.unknown!r}, "
                f"source={self.source!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7bc29c2471b504c5bbd7f6f9ca7a7d8f305b2e82',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, True, None, False, None), 'instance', 'missing', False)"
            ", (('type', True, True, None, False, True, None, False, None), 'instance', 'missing', False), (('marshal_n"
            "ame', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('unmarshal_names'"
            ", True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('options', True, True"
            ", None, True, True, None, False, None), 'instance', 'value', False), (('_type_key', False, False, None, Tr"
            "ue, True, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Tru"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.infos', 'FieldInfo'),
    ),
)
def _process_dataclass__7bc29c2471b504c5bbd7f6f9ca7a7d8f305b2e82():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__options__ = __dc_gen__spec__.fields[4].default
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
                    self.marshal_name == other.marshal_name and
                    self.unmarshal_names == other.unmarshal_names and
                    self.options == other.options and
                    self._type_key == other._type_key
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'type', 'marshal_name', 'unmarshal_names', 'options', '_type_key'))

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
                self.marshal_name,
                self.unmarshal_names,
                self.options,
                self._type_key,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            name,
            type,
            marshal_name,
            unmarshal_names,
            options=__dc_gen__init__default__options__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'type', type)
            __dc_gen__object_setattr__(self, 'marshal_name', marshal_name)
            __dc_gen__object_setattr__(self, 'unmarshal_names', unmarshal_names)
            __dc_gen__object_setattr__(self, 'options', options)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'type',
                'marshal_name',
                'unmarshal_names',
                'options',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"type={self.type!r}, "
                f"marshal_name={self.marshal_name!r}, "
                f"unmarshal_names={self.unmarshal_names!r}, "
                f"options={self.options!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='efa92ed4eefaa9756b57342cea80c06eb1111902',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('lst', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('_by_name', False, False, None, False, False, None, False, None), 'instance', 'missing', False), (('_"
            "by_marshal_name', False, False, None, False, False, None, False, None), 'instance', 'missing', False), (('"
            "_by_unmarshal_name', False, False, None, False, False, None, False, None), 'instance', 'missing', False)),"
            " False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,), "
            "(None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.infos', 'FieldInfos'),
    ),
)
def _process_dataclass__efa92ed4eefaa9756b57342cea80c06eb1111902():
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
                    self.lst == other.lst
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('lst', '_by_name', '_by_marshal_name', '_by_unmarshal_name'))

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
                self.lst,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            lst,
        ):
            __dc_gen__object_setattr__(self, 'lst', lst)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'lst',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"lst={self.lst!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6a6a3a6ed6418a5214ad450e662d69f6705848aa',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('fields', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('specials', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('attr"
            "_getter', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('unwrap_if_sing"
            "le_field', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False"
            ",), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.marshal', 'ObjectMarshaler'),
    ),
)
def _process_dataclass__6a6a3a6ed6418a5214ad450e662d69f6705848aa():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attr_getter__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__specials__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__unwrap_if_single_field__ = __dc_gen__spec__.fields[3].default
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
                    self.fields == other.fields and
                    self.specials == other.specials and
                    self.attr_getter == other.attr_getter and
                    self.unwrap_if_single_field == other.unwrap_if_single_field
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('fields', 'specials', 'attr_getter', 'unwrap_if_single_field'))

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
                self.fields,
                self.specials,
                self.attr_getter,
                self.unwrap_if_single_field,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fields,
            *,
            specials=__dc_gen__init__default__specials__,
            attr_getter=__dc_gen__init__default__attr_getter__,
            unwrap_if_single_field=__dc_gen__init__default__unwrap_if_single_field__,
        ):
            __dc_gen__object_setattr__(self, 'fields', fields)
            __dc_gen__object_setattr__(self, 'specials', specials)
            __dc_gen__object_setattr__(self, 'attr_getter', attr_getter)
            __dc_gen__object_setattr__(self, 'unwrap_if_single_field', unwrap_if_single_field)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'fields',
                'specials',
                'attr_getter',
                'unwrap_if_single_field',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fields={self.fields!r}, "
                f"specials={self.specials!r}, "
                f"attr_getter={self.attr_getter!r}, "
                f"unwrap_if_single_field={self.unwrap_if_single_field!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9c9b359b75819ca24f78cb193890813ef71517cc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('dct', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('specials', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ("
            "(False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.marshal', 'SimpleObjectMarshalerFactory'),
        ('paal.utils.marshal.objects.unmarshal', 'SimpleObjectUnmarshalerFactory'),
    ),
)
def _process_dataclass__9c9b359b75819ca24f78cb193890813ef71517cc():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__specials__ = __dc_gen__spec__.fields[1].default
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
                    self.dct == other.dct and
                    self.specials == other.specials
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dct', 'specials'))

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
                self.dct,
                self.specials,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dct,
            *,
            specials=__dc_gen__init__default__specials__,
        ):
            __dc_gen__object_setattr__(self, 'dct', dct)
            __dc_gen__object_setattr__(self, 'specials', specials)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dct',
                'specials',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dct={self.dct!r}, "
                f"specials={self.specials!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0fc9e6e61b81dab5a80d10cef967b2e9317e69de',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, True, False, False, False, "
            "False, False), ((('ty', True, True, None, True, True, None, False, None), 'instance', 'missing', False), ("
            "('fields', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('specials', "
            "True, True, None, True, True, None, False, None), 'instance', 'value', False), (('ignore_unknown', True, T"
            "rue, None, True, True, None, False, None), 'instance', 'value', False), (('unwrap_if_single_field', True, "
            "True, None, True, True, None, False, None), 'instance', 'value', False), (('embeds', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', False)), False), ((False,), (), ('add',), (False, True"
            "), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.specs', 'ObjectSpec'),
    ),
)
def _process_dataclass__0fc9e6e61b81dab5a80d10cef967b2e9317e69de():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ignore_unknown__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__specials__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__unwrap_if_single_field__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__factory__embeds__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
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
                    self.ty == other.ty and
                    self.fields == other.fields and
                    self.specials == other.specials and
                    self.ignore_unknown == other.ignore_unknown and
                    self.unwrap_if_single_field == other.unwrap_if_single_field and
                    self.embeds == other.embeds
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ty', 'fields', 'specials', 'ignore_unknown', 'unwrap_if_single_field', 'embeds'))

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
            try:
                return self.__dc_gen__cached_hash__
            except AttributeError:
                pass
            h = hash((
                self.ty,
                self.fields,
                self.specials,
                self.ignore_unknown,
                self.unwrap_if_single_field,
                self.embeds,
            ))
            __dc_gen__object_setattr__(self, '__dc_gen__cached_hash__', h)
            return h

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            ty,
            fields,
            specials=__dc_gen__init__default__specials__,
            ignore_unknown=__dc_gen__init__default__ignore_unknown__,
            unwrap_if_single_field=__dc_gen__init__default__unwrap_if_single_field__,
            embeds=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'fields', fields)
            __dc_gen__object_setattr__(self, 'specials', specials)
            __dc_gen__object_setattr__(self, 'ignore_unknown', ignore_unknown)
            __dc_gen__object_setattr__(self, 'unwrap_if_single_field', unwrap_if_single_field)
            __dc_gen__object_setattr__(self, 'embeds', __dc_gen__init__factory__embeds__() if embeds is __dc_gen__HAS_DEFAULT_FACTORY__ else embeds)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ty',
                'fields',
                'specials',
                'ignore_unknown',
                'unwrap_if_single_field',
                'embeds',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}, "
                f"fields={self.fields!r}, "
                f"specials={self.specials!r}, "
                f"ignore_unknown={self.ignore_unknown!r}, "
                f"unwrap_if_single_field={self.unwrap_if_single_field!r}, "
                f"embeds={self.embeds!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8fb3c5f030c7bc23a83798bebcd94078e2e1ae8c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('factory', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('fields_by_unmarshal_name', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', False), (('specials', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('defaults', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('embeds', T"
            "rue, True, None, True, True, None, False, None), 'instance', 'value', False), (('embeds_by_unmarshal_name'"
            ", True, True, None, True, True, None, False, None), 'instance', 'value', False), (('ignore_unknown', True,"
            " True, None, True, True, None, False, None), 'instance', 'value', False), (('unwrap_if_single_field', True"
            ", True, None, True, True, None, False, None), 'instance', 'value', False), (('is_single_field', True, True"
            ", None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (Fa"
            "lse, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.unmarshal', 'ObjectUnmarshaler'),
    ),
)
def _process_dataclass__8fb3c5f030c7bc23a83798bebcd94078e2e1ae8c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__defaults__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__embeds__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__embeds_by_unmarshal_name__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__ignore_unknown__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__is_single_field__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__specials__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__unwrap_if_single_field__ = __dc_gen__spec__.fields[7].default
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
                    self.factory == other.factory and
                    self.fields_by_unmarshal_name == other.fields_by_unmarshal_name and
                    self.specials == other.specials and
                    self.defaults == other.defaults and
                    self.embeds == other.embeds and
                    self.embeds_by_unmarshal_name == other.embeds_by_unmarshal_name and
                    self.ignore_unknown == other.ignore_unknown and
                    self.unwrap_if_single_field == other.unwrap_if_single_field and
                    self.is_single_field == other.is_single_field
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('factory', 'fields_by_unmarshal_name', 'specials', 'defaults', 'embeds', 'embeds_by_unmarshal_name', 'ignore_unknown', 'unwrap_if_single_field', 'is_single_field'))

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
                self.factory,
                self.fields_by_unmarshal_name,
                self.specials,
                self.defaults,
                self.embeds,
                self.embeds_by_unmarshal_name,
                self.ignore_unknown,
                self.unwrap_if_single_field,
                self.is_single_field,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            factory,
            fields_by_unmarshal_name,
            *,
            specials=__dc_gen__init__default__specials__,
            defaults=__dc_gen__init__default__defaults__,
            embeds=__dc_gen__init__default__embeds__,
            embeds_by_unmarshal_name=__dc_gen__init__default__embeds_by_unmarshal_name__,
            ignore_unknown=__dc_gen__init__default__ignore_unknown__,
            unwrap_if_single_field=__dc_gen__init__default__unwrap_if_single_field__,
            is_single_field=__dc_gen__init__default__is_single_field__,
        ):
            __dc_gen__object_setattr__(self, 'factory', factory)
            __dc_gen__object_setattr__(self, 'fields_by_unmarshal_name', fields_by_unmarshal_name)
            __dc_gen__object_setattr__(self, 'specials', specials)
            __dc_gen__object_setattr__(self, 'defaults', defaults)
            __dc_gen__object_setattr__(self, 'embeds', embeds)
            __dc_gen__object_setattr__(self, 'embeds_by_unmarshal_name', embeds_by_unmarshal_name)
            __dc_gen__object_setattr__(self, 'ignore_unknown', ignore_unknown)
            __dc_gen__object_setattr__(self, 'unwrap_if_single_field', unwrap_if_single_field)
            __dc_gen__object_setattr__(self, 'is_single_field', is_single_field)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'factory',
                'fields_by_unmarshal_name',
                'specials',
                'defaults',
                'embeds',
                'embeds_by_unmarshal_name',
                'ignore_unknown',
                'unwrap_if_single_field',
                'is_single_field',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"factory={self.factory!r}, "
                f"fields_by_unmarshal_name={self.fields_by_unmarshal_name!r}, "
                f"specials={self.specials!r}, "
                f"defaults={self.defaults!r}, "
                f"embeds={self.embeds!r}, "
                f"embeds_by_unmarshal_name={self.embeds_by_unmarshal_name!r}, "
                f"ignore_unknown={self.ignore_unknown!r}, "
                f"unwrap_if_single_field={self.unwrap_if_single_field!r}, "
                f"is_single_field={self.is_single_field!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5f45be0dadd3ab0ce11b392c5a140502124b40d0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), (), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,)"
            ", (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'ConfigsSubtypeSource'),
        ('paal.utils.marshal.polymorphism.api', 'SubclassesSubtypeSource'),
        ('paal.utils.marshal.polymorphism.api', 'TypeTagging'),
        ('paal.utils.marshal.polymorphism.api', 'WrapperTypeTagging'),
    ),
)
def _process_dataclass__5f45be0dadd3ab0ce11b392c5a140502124b40d0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return True
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__:
                raise __dc_gen__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __dc_gen__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__:
                raise __dc_gen__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __dc_gen__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash(())

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(self):
            pass

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return f"{self.__class__.__qualname__}()"

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='083864ad519b9370f0114899cca8251f9a9f2338',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('polymorphisms', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', False),), False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'DisjointPolymorphism'),
    ),
)
def _process_dataclass__083864ad519b9370f0114899cca8251f9a9f2338():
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
                    self.polymorphisms == other.polymorphisms
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('polymorphisms',))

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
                self.polymorphisms,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            polymorphisms,
        ):
            __dc_gen__object_setattr__(self, 'polymorphisms', polymorphisms)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'polymorphisms',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"polymorphisms={self.polymorphisms!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='337aaad9656f933b646b76b8ef6616a12ea73118',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('subtypes', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,),"
            " (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'ExplicitSubtypeSource'),
    ),
)
def _process_dataclass__337aaad9656f933b646b76b8ef6616a12ea73118():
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
                    self.subtypes == other.subtypes
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('subtypes',))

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
                self.subtypes,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            subtypes,
        ):
            __dc_gen__object_setattr__(self, 'subtypes', subtypes)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'subtypes',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"subtypes={self.subtypes!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cacfbd891ba7b1645d8afe349dcf1253c386c37d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('field', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (N"
            "one,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'FieldTypeTagging'),
    ),
)
def _process_dataclass__cacfbd891ba7b1645d8afe349dcf1253c386c37d():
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
                    self.field == other.field
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('field',))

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
                self.field,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            field,
        ):
            __dc_gen__object_setattr__(self, 'field', field)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'field',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"field={self.field!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='da42ab2a0d85cc434cca8958f82861451403a625',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('fqcn', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('resolver', True, False, None, False, False, None, False, None), 'instance', 'missing', False), (('_"
            "lock', False, False, None, False, False, None, False, None), 'instance', 'factory', False), (('_resolved',"
            " False, False, None, False, False, None, False, None), 'instance', 'value', False)), False), ((False,), ()"
            ", ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'LazySubtype'),
    ),
)
def _process_dataclass__da42ab2a0d85cc434cca8958f82861451403a625():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___resolved__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__factory___lock__ = __dc_gen__spec__.fields[2].default_factory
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
                    self.fqcn == other.fqcn
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('fqcn', 'resolver', '_lock', '_resolved'))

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
                self.fqcn,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fqcn,
            resolver,
        ):
            __dc_gen__object_setattr__(self, 'fqcn', fqcn)
            __dc_gen__object_setattr__(self, 'resolver', resolver)
            __dc_gen__object_setattr__(self, '_lock', __dc_gen__init__factory___lock__())
            __dc_gen__object_setattr__(self, '_resolved', __dc_gen__init__default___resolved__)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'fqcn',
                'resolver',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fqcn={self.fqcn!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='352d61c90ae8997c81c795fcbf955a347b9e72a7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('loader', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'ManifestsSubtypeSource'),
    ),
)
def _process_dataclass__352d61c90ae8997c81c795fcbf955a347b9e72a7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loader__ = __dc_gen__spec__.fields[0].default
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
                    self.loader == other.loader
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('loader',))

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
                self.loader,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            loader=__dc_gen__init__default__loader__,
        ):
            __dc_gen__object_setattr__(self, 'loader', loader)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'loader',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"loader={self.loader!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1c7a7414a2c6b5072a3b8b8eb1f3f7ef8f80aec8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('root', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('subtypes', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False"
            "), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'Polymorphism'),
    ),
)
def _process_dataclass__1c7a7414a2c6b5072a3b8b8eb1f3f7ef8f80aec8():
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
                    self.root == other.root and
                    self.subtypes == other.subtypes
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('root', 'subtypes'))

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
                self.root,
                self.subtypes,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            root,
            subtypes,
        ):
            __dc_gen__object_setattr__(self, 'root', root)
            __dc_gen__object_setattr__(self, 'subtypes', subtypes)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'root',
                'subtypes',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"root={self.root!r}, "
                f"subtypes={self.subtypes!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3e5c82d3ca304c75f07bc6505f827e17ac636cba',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('sources', True, True, None, True, True, None, False, None), 'instance', 'missing', Fal"
            "se), (('type_tagging', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('n"
            "aming', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('suffix_stripping"
            "', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'PolymorphismMetadata'),
    ),
)
def _process_dataclass__3e5c82d3ca304c75f07bc6505f827e17ac636cba():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__naming__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__suffix_stripping__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__type_tagging__ = __dc_gen__spec__.fields[1].default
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
                    self.sources == other.sources and
                    self.type_tagging == other.type_tagging and
                    self.naming == other.naming and
                    self.suffix_stripping == other.suffix_stripping
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('sources', 'type_tagging', 'naming', 'suffix_stripping'))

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
                self.sources,
                self.type_tagging,
                self.naming,
                self.suffix_stripping,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            sources,
            type_tagging=__dc_gen__init__default__type_tagging__,
            naming=__dc_gen__init__default__naming__,
            suffix_stripping=__dc_gen__init__default__suffix_stripping__,
        ):
            __dc_gen__object_setattr__(self, 'sources', sources)
            __dc_gen__object_setattr__(self, 'type_tagging', type_tagging)
            __dc_gen__object_setattr__(self, 'naming', naming)
            __dc_gen__object_setattr__(self, 'suffix_stripping', suffix_stripping)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'sources',
                'type_tagging',
                'naming',
                'suffix_stripping',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"sources={self.sources!r}, "
                f"type_tagging={self.type_tagging!r}, "
                f"naming={self.naming!r}, "
                f"suffix_stripping={self.suffix_stripping!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='73c172e95e70b1d8ab8aece8cebf3f6ec316ac84',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('tag', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('alts', True, "
            "True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',),"
            " (False, True), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'SubtypeConfig'),
    ),
)
def _process_dataclass__73c172e95e70b1d8ab8aece8cebf3f6ec316ac84():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__alts__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__tag__ = __dc_gen__spec__.fields[1].default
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
                    self.ty == other.ty and
                    self.tag == other.tag and
                    self.alts == other.alts
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ty', 'tag', 'alts'))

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
                self.ty,
                self.tag,
                self.alts,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ty,
            *,
            tag=__dc_gen__init__default__tag__,
            alts=__dc_gen__init__default__alts__,
        ):
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'tag', tag)
            __dc_gen__object_setattr__(self, 'alts', alts)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ty',
                'tag',
                'alts',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}, "
                f"tag={self.tag!r}, "
                f"alts={self.alts!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f2fdb61ba61501f96627a3fb4e3bc3b6099783ff',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('tag', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('alts', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add"
            "',), (False, True), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'SubtypeInfo'),
    ),
)
def _process_dataclass__f2fdb61ba61501f96627a3fb4e3bc3b6099783ff():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__alts__ = __dc_gen__spec__.fields[2].default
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
                    self.ty == other.ty and
                    self.tag == other.tag and
                    self.alts == other.alts
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ty', 'tag', 'alts'))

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
                self.ty,
                self.tag,
                self.alts,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ty,
            tag,
            alts=__dc_gen__init__default__alts__,
        ):
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'tag', tag)
            __dc_gen__object_setattr__(self, 'alts', alts)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ty',
                'tag',
                'alts',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}, "
                f"tag={self.tag!r}, "
                f"alts={self.alts!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1237e93e520f3b3dc8c358e04a15a9095fb72351',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('lst', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('_by_ty', False, False, None, False, False, None, False, None), 'instance', 'missing', False), (('_la"
            "zy_by_fqcn', False, False, None, False, False, None, False, None), 'instance', 'missing', False), (('_by_t"
            "ag', False, False, None, False, False, None, False, None), 'instance', 'missing', False)), False), ((False"
            ",), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'SubtypeInfos'),
    ),
)
def _process_dataclass__1237e93e520f3b3dc8c358e04a15a9095fb72351():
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
                    self.lst == other.lst
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('lst', '_by_ty', '_lazy_by_fqcn', '_by_tag'))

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
                self.lst,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            lst,
        ):
            __dc_gen__object_setattr__(self, 'lst', lst)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'lst',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"lst={self.lst!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='12c379418676b8d41760450e43a7f8ba24b6bf5c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('suffix', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('mode', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'SuffixStripping'),
    ),
)
def _process_dataclass__12c379418676b8d41760450e43a7f8ba24b6bf5c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__mode__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__suffix__ = __dc_gen__spec__.fields[0].default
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
                    self.suffix == other.suffix and
                    self.mode == other.mode
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('suffix', 'mode'))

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
                self.suffix,
                self.mode,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            suffix=__dc_gen__init__default__suffix__,
            *,
            mode=__dc_gen__init__default__mode__,
        ):
            __dc_gen__object_setattr__(self, 'suffix', suffix)
            __dc_gen__object_setattr__(self, 'mode', mode)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'suffix',
                'mode',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"suffix={self.suffix!r}, "
                f"mode={self.mode!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='158eb0f8aadd7a9a3ec5c1573e335d29238c25dc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('module', True, True, None, True, True, None, False, None), 'instance', 'missing', Fal"
            "se), (('attr', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('base', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('tag', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False), (('alts', True, True, None, True, False, "
            "None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, True), ((), (),"
            " False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.manifests', 'SubtypeManifest'),
    ),
)
def _process_dataclass__158eb0f8aadd7a9a3ec5c1573e335d29238c25dc():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__alts__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__tag__ = __dc_gen__spec__.fields[3].default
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
                    self.module == other.module and
                    self.attr == other.attr and
                    self.base == other.base and
                    self.tag == other.tag and
                    self.alts == other.alts
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('module', 'attr', 'base', 'tag', 'alts'))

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
                self.module,
                self.attr,
                self.base,
                self.tag,
                self.alts,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            base,
            tag=__dc_gen__init__default__tag__,
            alts=__dc_gen__init__default__alts__,
            *,
            module,
            attr,
        ):
            __dc_gen__object_setattr__(self, 'module', module)
            __dc_gen__object_setattr__(self, 'attr', attr)
            __dc_gen__object_setattr__(self, 'base', base)
            __dc_gen__object_setattr__(self, 'tag', tag)
            __dc_gen__object_setattr__(self, 'alts', alts)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'module',
                'attr',
                'base',
                'tag',
                'alts',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"module={self.module!r}, "
                f"attr={self.attr!r}, "
                f"base={self.base!r}, "
                f"tag={self.tag!r}, "
                f"alts={self.alts!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2a2744125d1e1aee117e76a6da42b715531515d4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('p', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('tt', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,"
            "), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.marshal', 'PolymorphismMarshalerFactory'),
        ('paal.utils.marshal.polymorphism.unmarshal', 'PolymorphismUnmarshalerFactory'),
    ),
)
def _process_dataclass__2a2744125d1e1aee117e76a6da42b715531515d4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__tt__ = __dc_gen__spec__.fields[1].default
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
                    self.p == other.p and
                    self.tt == other.tt
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('p', 'tt'))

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
                self.p,
                self.tt,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            p,
            tt=__dc_gen__init__default__tt__,
        ):
            __dc_gen__object_setattr__(self, 'p', p)
            __dc_gen__object_setattr__(self, 'tt', tt)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'p',
                'tt',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"p={self.p!r}, "
                f"tt={self.tt!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='819053418887fd8fb157627e8291f74920404225',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, True, False, False, False,"
            " False, False), ((('specs', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.specs', 'DisjointPolymorphismSpec'),
    ),
)
def _process_dataclass__819053418887fd8fb157627e8291f74920404225():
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
                    self.specs == other.specs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('specs',))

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
            try:
                return self.__dc_gen__cached_hash__
            except AttributeError:
                pass
            h = hash((
                self.specs,
            ))
            __dc_gen__object_setattr__(self, '__dc_gen__cached_hash__', h)
            return h

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            specs,
        ):
            __dc_gen__object_setattr__(self, 'specs', specs)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'specs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"specs={self.specs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7841553460526426ca4631c844e817eb4ae3ddb6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, True, False, False, False, "
            "False, False), ((('root', True, True, None, True, True, None, False, None), 'instance', 'missing', False),"
            " (('sources', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('tagging'"
            ", True, True, None, True, True, None, False, None), 'instance', 'value', False), (('naming', True, True, N"
            "one, True, True, None, False, None), 'instance', 'value', False), (('suffix_stripping', True, True, None, "
            "True, True, None, False, None), 'instance', 'value', False), (('only', True, True, None, True, True, None,"
            " False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, True), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.specs', 'PolymorphismSpec'),
    ),
)
def _process_dataclass__7841553460526426ca4631c844e817eb4ae3ddb6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__naming__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__only__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__suffix_stripping__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__tagging__ = __dc_gen__spec__.fields[2].default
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
                    self.root == other.root and
                    self.sources == other.sources and
                    self.tagging == other.tagging and
                    self.naming == other.naming and
                    self.suffix_stripping == other.suffix_stripping and
                    self.only == other.only
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('root', 'sources', 'tagging', 'naming', 'suffix_stripping', 'only'))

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
            try:
                return self.__dc_gen__cached_hash__
            except AttributeError:
                pass
            h = hash((
                self.root,
                self.sources,
                self.tagging,
                self.naming,
                self.suffix_stripping,
                self.only,
            ))
            __dc_gen__object_setattr__(self, '__dc_gen__cached_hash__', h)
            return h

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            root,
            sources,
            tagging=__dc_gen__init__default__tagging__,
            naming=__dc_gen__init__default__naming__,
            suffix_stripping=__dc_gen__init__default__suffix_stripping__,
            only=__dc_gen__init__default__only__,
        ):
            __dc_gen__object_setattr__(self, 'root', root)
            __dc_gen__object_setattr__(self, 'sources', sources)
            __dc_gen__object_setattr__(self, 'tagging', tagging)
            __dc_gen__object_setattr__(self, 'naming', naming)
            __dc_gen__object_setattr__(self, 'suffix_stripping', suffix_stripping)
            __dc_gen__object_setattr__(self, 'only', only)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'root',
                'sources',
                'tagging',
                'naming',
                'suffix_stripping',
                'only',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"root={self.root!r}, "
                f"sources={self.sources!r}, "
                f"tagging={self.tagging!r}, "
                f"naming={self.naming!r}, "
                f"suffix_stripping={self.suffix_stripping!r}, "
                f"only={self.only!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='02611f8100df0990a7f5e2147360f096ebf11cee',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('lz', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.unmarshal', '_LazySubtypeUnmarshaler'),
    ),
)
def _process_dataclass__02611f8100df0990a7f5e2147360f096ebf11cee():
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
                    self.lz == other.lz
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('lz',))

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
                self.lz,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            lz,
        ):
            __dc_gen__object_setattr__(self, 'lz', lz)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'lz',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"lz={self.lz!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='70ab40d2679cb4d559ecb12dee344972bd7f91fc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.singular.base64', 'Base64MarshalerUnmarshaler'),
        ('paal.utils.marshal.singular.base64', 'BytesMarshalerUnmarshaler'),
        ('paal.utils.marshal.singular.enums', 'EnumNameMarshaler'),
        ('paal.utils.marshal.singular.enums', 'EnumNameUnmarshaler'),
        ('paal.utils.marshal.singular.enums', 'EnumValueMarshaler'),
        ('paal.utils.marshal.singular.enums', 'EnumValueUnmarshaler'),
        ('paal.utils.marshal.singular.primitives', 'PrimitiveMarshalerUnmarshaler'),
    ),
)
def _process_dataclass__70ab40d2679cb4d559ecb12dee344972bd7f91fc():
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
                    self.ty == other.ty
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ty',))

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
                self.ty,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ty,
        ):
            __dc_gen__object_setattr__(self, 'ty', ty)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ty',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ea48e4178917b2317eb0c4f3618d1cc7d3dd1065',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('mode', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.singular.enums', 'EnumMarshalerFactory'),
        ('paal.utils.marshal.singular.enums', 'EnumUnmarshalerFactory'),
    ),
)
def _process_dataclass__ea48e4178917b2317eb0c4f3618d1cc7d3dd1065():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__mode__ = __dc_gen__spec__.fields[0].default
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
                    self.mode == other.mode
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('mode',))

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
                self.mode,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mode=__dc_gen__init__default__mode__,
        ):
            __dc_gen__object_setattr__(self, 'mode', mode)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mode',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"mode={self.mode!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a630c48c7140956cd15ce1f81ec6990179f2224a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('lst', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.standard.api', 'StandardMarshalerFactories'),
        ('paal.utils.marshal.standard.api', 'StandardUnmarshalerFactories'),
    ),
)
def _process_dataclass__a630c48c7140956cd15ce1f81ec6990179f2224a():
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
                    self.lst == other.lst
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('lst',))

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
                self.lst,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            lst,
        ):
            __dc_gen__object_setattr__(self, 'lst', lst)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'lst',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"lst={self.lst!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7526dc86fce174063b46d98c4ebf2062257c92e7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('v', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.trivial.const', 'ConstMarshalerUnmarshaler'),
    ),
)
def _process_dataclass__7526dc86fce174063b46d98c4ebf2062257c92e7():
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
                    self.v == other.v
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('v',))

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
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            v,
        ):
            __dc_gen__object_setattr__(self, 'v', v)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'v',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"v={self.v!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
