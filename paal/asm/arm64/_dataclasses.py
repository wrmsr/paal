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


IMPLEMENTATION_KEY = '12630520d04c8733a800cf144fb900b26b7d044ab1293c6bbfaada87b8e9f5a8'


@_register(
    installer_sha1='9c547060574e01ead4d3228ba01e64a1a8095ff2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), (), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), ("
            "False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'AddSubImmField'),
        ('paal.asm.arm64.fields', 'AdrpField'),
        ('paal.asm.arm64.fields', 'BarrierField'),
        ('paal.asm.arm64.fields', 'BitHighField'),
        ('paal.asm.arm64.fields', 'BtiField'),
        ('paal.asm.arm64.fields', 'MemBaseField'),
    ),
)
def _process_dataclass__9c547060574e01ead4d3228ba01e64a1a8095ff2():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return True
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash(())

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(self):
            pass

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return f"{self.__class__.__qualname__}()"

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b45e2c5291130a8b5affad319f6ca81bf051445a',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, True, False, None, False, False, Fa"
            "lse, False, False), (), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), ()"
            ", (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'Arm64OperandField'),
    ),
)
def _process_dataclass__b45e2c5291130a8b5affad319f6ca81bf051445a():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0bc9753c375a26661ae1a5ee74b34e52a93bc4b3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('bits', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('symbol_kind', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fal"
            "se), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'BranchField'),
    ),
)
def _process_dataclass__0bc9753c375a26661ae1a5ee74b34e52a93bc4b3():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__symbol_kind__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.bits == other.bits and
                    self.symbol_kind == other.symbol_kind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('bits', 'symbol_kind'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.bits,
                self.symbol_kind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            bits,
            symbol_kind=__paal_dataclass__init__default__symbol_kind__,
        ):
            __paal_dataclass__object_setattr__(self, 'bits', bits)
            __paal_dataclass__object_setattr__(self, 'symbol_kind', symbol_kind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'bits',
                'symbol_kind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"bits={self.bits!r}, "
                f"symbol_kind={self.symbol_kind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6d3fa2234cfff9a9fe034301a231aeace1124913',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('shift', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('invert', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False),"
            " ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'CondField'),
    ),
)
def _process_dataclass__6d3fa2234cfff9a9fe034301a231aeace1124913():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__invert__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.shift == other.shift and
                    self.invert == other.invert
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('shift', 'invert'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.shift,
                self.invert,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            shift,
            invert=__paal_dataclass__init__default__invert__,
        ):
            __paal_dataclass__object_setattr__(self, 'shift', shift)
            __paal_dataclass__object_setattr__(self, 'invert', invert)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'shift',
                'invert',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"shift={self.shift!r}, "
                f"invert={self.invert!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f7607e3134bc8d169ec1d1f54973401603c4295f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('shift', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('bits', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('limit"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'ImmField'),
    ),
)
def _process_dataclass__f7607e3134bc8d169ec1d1f54973401603c4295f():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__limit__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.shift == other.shift and
                    self.bits == other.bits and
                    self.limit == other.limit
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('shift', 'bits', 'limit'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.shift,
                self.bits,
                self.limit,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            shift,
            bits,
            limit=__paal_dataclass__init__default__limit__,
        ):
            __paal_dataclass__object_setattr__(self, 'shift', shift)
            __paal_dataclass__object_setattr__(self, 'bits', bits)
            __paal_dataclass__object_setattr__(self, 'limit', limit)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'shift',
                'bits',
                'limit',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"shift={self.shift!r}, "
                f"bits={self.bits!r}, "
                f"limit={self.limit!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ccefdcef99a780d08aff546024ce8d8cdd9c3972',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('width', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'LogicalImmField'),
        ('paal.asm.arm64.fields', 'MovImmField'),
        ('paal.asm.arm64.fields', 'ShiftAmountField'),
    ),
)
def _process_dataclass__ccefdcef99a780d08aff546024ce8d8cdd9c3972():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.width == other.width
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('width',))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.width,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            width,
        ):
            __paal_dataclass__object_setattr__(self, 'width', width)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'width',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"width={self.width!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8b1eba97d67d5fcda9aa18624afad330e4993650',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('scale', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('mode', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False),"
            " ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'MemPairField'),
    ),
)
def _process_dataclass__8b1eba97d67d5fcda9aa18624afad330e4993650():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.scale == other.scale and
                    self.mode == other.mode
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('scale', 'mode'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.scale,
                self.mode,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            scale,
            mode,
        ):
            __paal_dataclass__object_setattr__(self, 'scale', scale)
            __paal_dataclass__object_setattr__(self, 'mode', mode)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'scale',
                'mode',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"scale={self.scale!r}, "
                f"mode={self.mode!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='71b45b1a86e70e3e5b886e8930cd3a343886be43',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('mode', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'MemSImm9Field'),
    ),
)
def _process_dataclass__71b45b1a86e70e3e5b886e8930cd3a343886be43():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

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

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('mode',))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.mode,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mode,
        ):
            __paal_dataclass__object_setattr__(self, 'mode', mode)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"mode={self.mode!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='af35eb4adc12a98a272311637bd7126cb99a0510',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('scale', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'MemUImm12Field'),
    ),
)
def _process_dataclass__af35eb4adc12a98a272311637bd7126cb99a0510():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.scale == other.scale
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('scale',))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.scale,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            scale,
        ):
            __paal_dataclass__object_setattr__(self, 'scale', scale)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'scale',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"scale={self.scale!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d331729035a2dcaa84d5bf533a7d6fc9557afb12',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('width', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('negated', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fals"
            "e), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'MovWideAliasField'),
    ),
)
def _process_dataclass__d331729035a2dcaa84d5bf533a7d6fc9557afb12():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.width == other.width and
                    self.negated == other.negated
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('width', 'negated'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.width,
                self.negated,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            width,
            negated,
        ):
            __paal_dataclass__object_setattr__(self, 'width', width)
            __paal_dataclass__object_setattr__(self, 'negated', negated)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'width',
                'negated',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"width={self.width!r}, "
                f"negated={self.negated!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c69116d3d0b5704e1c4372b064306f2386943195',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('shift', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('base', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('alt31"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add', False), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.fields', 'RegField'),
    ),
)
def _process_dataclass__c69116d3d0b5704e1c4372b064306f2386943195():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__alt31__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.shift == other.shift and
                    self.base == other.base and
                    self.alt31 == other.alt31
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('shift', 'base', 'alt31'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.shift,
                self.base,
                self.alt31,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            shift,
            base,
            alt31=__paal_dataclass__init__default__alt31__,
        ):
            __paal_dataclass__object_setattr__(self, 'shift', shift)
            __paal_dataclass__object_setattr__(self, 'base', base)
            __paal_dataclass__object_setattr__(self, 'alt31', alt31)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'shift',
                'base',
                'alt31',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"shift={self.shift!r}, "
                f"base={self.base!r}, "
                f"alt31={self.alt31!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d6a497056bb37d5c90eebfa005aaf9b057409b9d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('mnemonic', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('imm', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False),"
            " ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.immediates', 'WideMovMatch'),
    ),
)
def _process_dataclass__d6a497056bb37d5c90eebfa005aaf9b057409b9d():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.mnemonic == other.mnemonic and
                    self.imm == other.imm
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('mnemonic', 'imm'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.mnemonic,
                self.imm,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mnemonic,
            imm,
        ):
            __paal_dataclass__object_setattr__(self, 'mnemonic', mnemonic)
            __paal_dataclass__object_setattr__(self, 'imm', imm)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mnemonic',
                'imm',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"mnemonic={self.mnemonic!r}, "
                f"imm={self.imm!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f4c28a980dd974bb532d2b3d332210ebe68737ff',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('mnemonic', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('operands', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fals"
            "e), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (True,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.instructions', 'Arm64Instruction'),
    ),
)
def _process_dataclass__f4c28a980dd974bb532d2b3d332210ebe68737ff():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__operands__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.mnemonic == other.mnemonic and
                    self.operands == other.operands
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('mnemonic', 'operands'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.mnemonic,
                self.operands,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mnemonic,
            operands=__paal_dataclass__init__default__operands__,
        ):
            __paal_dataclass__object_setattr__(self, 'mnemonic', mnemonic)
            __paal_dataclass__object_setattr__(self, 'operands', operands)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mnemonic',
                'operands',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='25f170280f74ba4648713836afe4fb6598c2d944',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('base', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('offset', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), (("
            "False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.operands', 'Arm64MemOffset'),
    ),
)
def _process_dataclass__25f170280f74ba4648713836afe4fb6598c2d944():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__offset__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.base == other.base and
                    self.offset == other.offset
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('base', 'offset'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.base,
                self.offset,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            base,
            offset=__paal_dataclass__init__default__offset__,
        ):
            __paal_dataclass__object_setattr__(self, 'base', base)
            __paal_dataclass__object_setattr__(self, 'offset', offset)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'base',
                'offset',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"base={self.base!r}, "
                f"offset={self.offset!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dd8836488942d3c57c05617508556bb84f64c65e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('base', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False)"
            ", ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.operands', 'Arm64MemPostIndex'),
        ('paal.asm.arm64.operands', 'Arm64MemPreIndex'),
    ),
)
def _process_dataclass__dd8836488942d3c57c05617508556bb84f64c65e():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.base == other.base and
                    self.offset == other.offset
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('base', 'offset'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.base,
                self.offset,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            base,
            offset,
        ):
            __paal_dataclass__object_setattr__(self, 'base', base)
            __paal_dataclass__object_setattr__(self, 'offset', offset)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'base',
                'offset',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"base={self.base!r}, "
                f"offset={self.offset!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8593b00913438cf5af734620e1d534bd67643548',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('shift', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), "
            "((False,), (), ('add', False), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.operands', 'Arm64ShiftedImmediate'),
    ),
)
def _process_dataclass__8593b00913438cf5af734620e1d534bd67643548():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__shift__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.value == other.value and
                    self.shift == other.shift
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('value', 'shift'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.value,
                self.shift,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            shift=__paal_dataclass__init__default__shift__,
        ):
            __paal_dataclass__object_setattr__(self, 'value', value)
            __paal_dataclass__object_setattr__(self, 'shift', shift)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'shift',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"shift={self.shift!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='29f72f168c963f0efc3f82cb7e8d616d618753f5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('index'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ()"
            ", ('add', False), (False, False), ((), (), False, False), (), (False,), (True,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.registers', 'Arm64Register'),
    ),
)
def _process_dataclass__29f72f168c963f0efc3f82cb7e8d616d618753f5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.name == other.name and
                    self.kind == other.kind and
                    self.index == other.index
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'kind', 'index'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.name,
                self.kind,
                self.index,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            kind,
            index,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'index', index)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'kind',
                'index',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='947db9c8eb042d8ce9e297cffd8b9422c85de2e0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('mnemonic', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('operands', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('bits', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('mask', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('priority', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False), (('decode_when', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, Fa"
            "lse), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arm64.specs', 'Arm64InstructionSpec'),
    ),
)
def _process_dataclass__947db9c8eb042d8ce9e297cffd8b9422c85de2e0():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__decode_when__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__priority__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.mnemonic == other.mnemonic and
                    self.operands == other.operands and
                    self.bits == other.bits and
                    self.mask == other.mask and
                    self.priority == other.priority and
                    self.decode_when == other.decode_when
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('mnemonic', 'operands', 'bits', 'mask', 'priority', 'decode_when'))

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __paal_dataclass__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__ or name in __paal_dataclass__frozen_field_names__:
                raise __paal_dataclass__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __paal_dataclass__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash((
                self.mnemonic,
                self.operands,
                self.bits,
                self.mask,
                self.priority,
                self.decode_when,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mnemonic,
            operands,
            bits,
            mask,
            priority=__paal_dataclass__init__default__priority__,
            decode_when=__paal_dataclass__init__default__decode_when__,
        ):
            __paal_dataclass__object_setattr__(self, 'mnemonic', mnemonic)
            __paal_dataclass__object_setattr__(self, 'operands', operands)
            __paal_dataclass__object_setattr__(self, 'bits', bits)
            __paal_dataclass__object_setattr__(self, 'mask', mask)
            __paal_dataclass__object_setattr__(self, 'priority', priority)
            __paal_dataclass__object_setattr__(self, 'decode_when', decode_when)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mnemonic',
                'operands',
                'bits',
                'mask',
                'priority',
                'decode_when',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"mnemonic={self.mnemonic!r}, "
                f"operands={self.operands!r}, "
                f"bits={self.bits!r}, "
                f"mask={self.mask!r}, "
                f"priority={self.priority!r}, "
                f"decode_when={self.decode_when!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
