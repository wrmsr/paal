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
    installer_sha1='797fb0d4684e12ea3ee9bc1fb106ae897e1d50d2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('data', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'DataBytes'),
    ),
)
def _process_dataclass__797fb0d4684e12ea3ee9bc1fb106ae897e1d50d2():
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
                    self.data == other.data
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('data',))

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
                self.data,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            data,
        ):
            __dc_gen__object_setattr__(self, 'data', data)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'data',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"data={self.data!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2f8dd17fcce0f1c3267a287c6f1704e1be6db7ac',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('size', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('value', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'DataFloat'),
        ('paal.tools.c.ir.module', 'DataInt'),
    ),
)
def _process_dataclass__2f8dd17fcce0f1c3267a287c6f1704e1be6db7ac():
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
                    self.size == other.size and
                    self.value == other.value
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('size', 'value'))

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
                self.size,
                self.value,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            size,
            value,
        ):
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'value', value)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'size',
                'value',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}, "
                f"value={self.value!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d800d82aa881eea8e4bc505fec6518cfe005b18b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('symbol', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('offset', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False),"
            " ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'DataSymRef'),
    ),
)
def _process_dataclass__d800d82aa881eea8e4bc505fec6518cfe005b18b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__offset__ = __dc_gen__spec__.fields[1].default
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
                    self.symbol == other.symbol and
                    self.offset == other.offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('symbol', 'offset'))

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
                self.symbol,
                self.offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            symbol,
            offset=__dc_gen__init__default__offset__,
        ):
            __dc_gen__object_setattr__(self, 'symbol', symbol)
            __dc_gen__object_setattr__(self, 'offset', offset)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'symbol',
                'offset',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"symbol={self.symbol!r}, "
                f"offset={self.offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='903ffba5fcaf10228fff602cc451fdedfb7cce42',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('size', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'DataZero'),
    ),
)
def _process_dataclass__903ffba5fcaf10228fff602cc451fdedfb7cce42():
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
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('size',))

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
                self.size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            size,
        ):
            __dc_gen__object_setattr__(self, 'size', size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dea533471af575316382148341ee354bd03d35a2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('label', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('insts', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('term'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ()"
            ", ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'IrBlock'),
    ),
)
def _process_dataclass__dea533471af575316382148341ee354bd03d35a2():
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
                    self.label == other.label and
                    self.insts == other.insts and
                    self.term == other.term
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('label', 'insts', 'term'))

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
                self.label,
                self.insts,
                self.term,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            label,
            insts,
            term,
        ):
            __dc_gen__object_setattr__(self, 'label', label)
            __dc_gen__object_setattr__(self, 'insts', insts)
            __dc_gen__object_setattr__(self, 'term', term)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'label',
                'insts',
                'term',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"label={self.label!r}, "
                f"insts={self.insts!r}, "
                f"term={self.term!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='715d85870544409ae55313245711f86d91df70f3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('ret_ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('param"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('blocks', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('linkage', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'value', False), (('visibility', True, True, None, True, False"
            ", None, False, None), 'instance', 'value', False), (('vararg', True, True, None, True, False, None, False,"
            " None), 'instance', 'value', False), (('is_inline', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', False), (('is_always_inline', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'value', False), (('is_noinline', True, True, None, True, False, None, False, None), 'instance', 'val"
            "ue', False), (('is_noreturn', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('is_cold', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('is_con"
            "structor', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('constructor_"
            "priority', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('is_destructo"
            "r', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('destructor_priority"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('section', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (F"
            "alse, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'IrFunction'),
    ),
)
def _process_dataclass__715d85870544409ae55313245711f86d91df70f3():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__constructor_priority__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__destructor_priority__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__is_always_inline__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__is_cold__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__is_constructor__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__is_destructor__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__is_inline__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__is_noinline__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__is_noreturn__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__linkage__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__section__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__vararg__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__visibility__ = __dc_gen__spec__.fields[5].default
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
                    self.ret_ty == other.ret_ty and
                    self.params == other.params and
                    self.blocks == other.blocks and
                    self.linkage == other.linkage and
                    self.visibility == other.visibility and
                    self.vararg == other.vararg and
                    self.is_inline == other.is_inline and
                    self.is_always_inline == other.is_always_inline and
                    self.is_noinline == other.is_noinline and
                    self.is_noreturn == other.is_noreturn and
                    self.is_cold == other.is_cold and
                    self.is_constructor == other.is_constructor and
                    self.constructor_priority == other.constructor_priority and
                    self.is_destructor == other.is_destructor and
                    self.destructor_priority == other.destructor_priority and
                    self.section == other.section
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'ret_ty', 'params', 'blocks', 'linkage', 'visibility', 'vararg', 'is_inline', 'is_always_inline', 'is_noinline', 'is_noreturn', 'is_cold', 'is_constructor', 'constructor_priority', 'is_destructor', 'destructor_priority', 'section'))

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
                self.ret_ty,
                self.params,
                self.blocks,
                self.linkage,
                self.visibility,
                self.vararg,
                self.is_inline,
                self.is_always_inline,
                self.is_noinline,
                self.is_noreturn,
                self.is_cold,
                self.is_constructor,
                self.constructor_priority,
                self.is_destructor,
                self.destructor_priority,
                self.section,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            ret_ty,
            params,
            blocks,
            linkage=__dc_gen__init__default__linkage__,
            visibility=__dc_gen__init__default__visibility__,
            vararg=__dc_gen__init__default__vararg__,
            is_inline=__dc_gen__init__default__is_inline__,
            is_always_inline=__dc_gen__init__default__is_always_inline__,
            is_noinline=__dc_gen__init__default__is_noinline__,
            is_noreturn=__dc_gen__init__default__is_noreturn__,
            is_cold=__dc_gen__init__default__is_cold__,
            is_constructor=__dc_gen__init__default__is_constructor__,
            constructor_priority=__dc_gen__init__default__constructor_priority__,
            is_destructor=__dc_gen__init__default__is_destructor__,
            destructor_priority=__dc_gen__init__default__destructor_priority__,
            section=__dc_gen__init__default__section__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'ret_ty', ret_ty)
            __dc_gen__object_setattr__(self, 'params', params)
            __dc_gen__object_setattr__(self, 'blocks', blocks)
            __dc_gen__object_setattr__(self, 'linkage', linkage)
            __dc_gen__object_setattr__(self, 'visibility', visibility)
            __dc_gen__object_setattr__(self, 'vararg', vararg)
            __dc_gen__object_setattr__(self, 'is_inline', is_inline)
            __dc_gen__object_setattr__(self, 'is_always_inline', is_always_inline)
            __dc_gen__object_setattr__(self, 'is_noinline', is_noinline)
            __dc_gen__object_setattr__(self, 'is_noreturn', is_noreturn)
            __dc_gen__object_setattr__(self, 'is_cold', is_cold)
            __dc_gen__object_setattr__(self, 'is_constructor', is_constructor)
            __dc_gen__object_setattr__(self, 'constructor_priority', constructor_priority)
            __dc_gen__object_setattr__(self, 'is_destructor', is_destructor)
            __dc_gen__object_setattr__(self, 'destructor_priority', destructor_priority)
            __dc_gen__object_setattr__(self, 'section', section)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'ret_ty',
                'params',
                'blocks',
                'linkage',
                'visibility',
                'vararg',
                'is_inline',
                'is_always_inline',
                'is_noinline',
                'is_noreturn',
                'is_cold',
                'is_constructor',
                'constructor_priority',
                'is_destructor',
                'destructor_priority',
                'section',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"ret_ty={self.ret_ty!r}, "
                f"params={self.params!r}, "
                f"blocks={self.blocks!r}, "
                f"linkage={self.linkage!r}, "
                f"visibility={self.visibility!r}, "
                f"vararg={self.vararg!r}, "
                f"is_inline={self.is_inline!r}, "
                f"is_always_inline={self.is_always_inline!r}, "
                f"is_noinline={self.is_noinline!r}, "
                f"is_noreturn={self.is_noreturn!r}, "
                f"is_cold={self.is_cold!r}, "
                f"is_constructor={self.is_constructor!r}, "
                f"constructor_priority={self.constructor_priority!r}, "
                f"is_destructor={self.is_destructor!r}, "
                f"destructor_priority={self.destructor_priority!r}, "
                f"section={self.section!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7537f4384e7ab69aee857aecb1e6f7206abdbfbe',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('align', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('linkag"
            "e', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('visibility', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', False), (('readonly', True, True, None, "
            "True, False, None, False, None), 'instance', 'value', False), (('thread_local', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'value', False), (('section', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'value', False), (('items', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (F"
            "alse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'IrGlobal'),
    ),
)
def _process_dataclass__7537f4384e7ab69aee857aecb1e6f7206abdbfbe():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__items__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__linkage__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__readonly__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__section__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__thread_local__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__visibility__ = __dc_gen__spec__.fields[3].default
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
                    self.align == other.align and
                    self.linkage == other.linkage and
                    self.visibility == other.visibility and
                    self.readonly == other.readonly and
                    self.thread_local == other.thread_local and
                    self.section == other.section and
                    self.items == other.items
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'align', 'linkage', 'visibility', 'readonly', 'thread_local', 'section', 'items'))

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
                self.align,
                self.linkage,
                self.visibility,
                self.readonly,
                self.thread_local,
                self.section,
                self.items,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            align,
            linkage=__dc_gen__init__default__linkage__,
            visibility=__dc_gen__init__default__visibility__,
            readonly=__dc_gen__init__default__readonly__,
            thread_local=__dc_gen__init__default__thread_local__,
            section=__dc_gen__init__default__section__,
            items=__dc_gen__init__default__items__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'align', align)
            __dc_gen__object_setattr__(self, 'linkage', linkage)
            __dc_gen__object_setattr__(self, 'visibility', visibility)
            __dc_gen__object_setattr__(self, 'readonly', readonly)
            __dc_gen__object_setattr__(self, 'thread_local', thread_local)
            __dc_gen__object_setattr__(self, 'section', section)
            __dc_gen__object_setattr__(self, 'items', items)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'align',
                'linkage',
                'visibility',
                'readonly',
                'thread_local',
                'section',
                'items',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"align={self.align!r}, "
                f"linkage={self.linkage!r}, "
                f"visibility={self.visibility!r}, "
                f"readonly={self.readonly!r}, "
                f"thread_local={self.thread_local!r}, "
                f"section={self.section!r}, "
                f"items={self.items!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3b6cd1a87959d2327981adf109e6618d6f6ccf72',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('target', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('typed"
            "efs', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('globals_', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', False), (('functions', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', False), (('extern_symbols', True, True, None, True,"
            " False, None, False, None), 'instance', 'value', False), (('weak_extern_symbols', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), "
            "((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'IrModule'),
    ),
)
def _process_dataclass__3b6cd1a87959d2327981adf109e6618d6f6ccf72():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__extern_symbols__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__functions__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__globals___ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__typedefs__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__weak_extern_symbols__ = __dc_gen__spec__.fields[6].default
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
                    self.target == other.target and
                    self.typedefs == other.typedefs and
                    self.globals_ == other.globals_ and
                    self.functions == other.functions and
                    self.extern_symbols == other.extern_symbols and
                    self.weak_extern_symbols == other.weak_extern_symbols
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'target', 'typedefs', 'globals_', 'functions', 'extern_symbols', 'weak_extern_symbols'))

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
                self.target,
                self.typedefs,
                self.globals_,
                self.functions,
                self.extern_symbols,
                self.weak_extern_symbols,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            target,
            typedefs=__dc_gen__init__default__typedefs__,
            globals_=__dc_gen__init__default__globals___,
            functions=__dc_gen__init__default__functions__,
            extern_symbols=__dc_gen__init__default__extern_symbols__,
            weak_extern_symbols=__dc_gen__init__default__weak_extern_symbols__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'target', target)
            __dc_gen__object_setattr__(self, 'typedefs', typedefs)
            __dc_gen__object_setattr__(self, 'globals_', globals_)
            __dc_gen__object_setattr__(self, 'functions', functions)
            __dc_gen__object_setattr__(self, 'extern_symbols', extern_symbols)
            __dc_gen__object_setattr__(self, 'weak_extern_symbols', weak_extern_symbols)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'target',
                'typedefs',
                'globals_',
                'functions',
                'extern_symbols',
                'weak_extern_symbols',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"target={self.target!r}, "
                f"typedefs={self.typedefs!r}, "
                f"globals_={self.globals_!r}, "
                f"functions={self.functions!r}, "
                f"extern_symbols={self.extern_symbols!r}, "
                f"weak_extern_symbols={self.weak_extern_symbols!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='87d9d2b3bbd58cdf5febab649e6692c313168c53',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'IrParam'),
        ('paal.tools.c.ir.ops', 'Reg'),
    ),
)
def _process_dataclass__87d9d2b3bbd58cdf5febab649e6692c313168c53():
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
                    self.ty == other.ty
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'ty'))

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
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            ty,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'ty', ty)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'ty',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"ty={self.ty!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4f7f14e4157d171c1578309a96aab5075719df28',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('align', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fields', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False), (('variants', True, True, None, True,"
            " False, None, False, None), 'instance', 'value', False), (('is_union', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), Fa"
            "lse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'IrTypeDef'),
    ),
)
def _process_dataclass__4f7f14e4157d171c1578309a96aab5075719df28():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__fields__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__is_union__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__variants__ = __dc_gen__spec__.fields[4].default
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
                    self.align == other.align and
                    self.size == other.size and
                    self.fields == other.fields and
                    self.variants == other.variants and
                    self.is_union == other.is_union
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'align', 'size', 'fields', 'variants', 'is_union'))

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
                self.align,
                self.size,
                self.fields,
                self.variants,
                self.is_union,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            align,
            size,
            fields=__dc_gen__init__default__fields__,
            variants=__dc_gen__init__default__variants__,
            is_union=__dc_gen__init__default__is_union__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'align', align)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'fields', fields)
            __dc_gen__object_setattr__(self, 'variants', variants)
            __dc_gen__object_setattr__(self, 'is_union', is_union)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'align',
                'size',
                'fields',
                'variants',
                'is_union',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"align={self.align!r}, "
                f"size={self.size!r}, "
                f"fields={self.fields!r}, "
                f"variants={self.variants!r}, "
                f"is_union={self.is_union!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1ba469d91a8dd2c8706c4780709e85a4ffeecc10',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('count', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.module', 'IrTypeField'),
    ),
)
def _process_dataclass__1ba469d91a8dd2c8706c4780709e85a4ffeecc10():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__count__ = __dc_gen__spec__.fields[1].default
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
                    self.count == other.count
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ty', 'count'))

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
                self.count,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ty,
            count=__dc_gen__init__default__count__,
        ):
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'count', count)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ty',
                'count',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}, "
                f"count={self.count!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1010a70d9e9aab7444e1d614d4e18a210c13454e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('align"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Alloca'),
        ('paal.tools.c.ir.ops', 'DynAlloca'),
    ),
)
def _process_dataclass__1010a70d9e9aab7444e1d614d4e18a210c13454e():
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
                    self.result == other.result and
                    self.size == other.size and
                    self.align == other.align
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'size', 'align'))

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
                self.result,
                self.size,
                self.align,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            size,
            align,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'align', align)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'size',
                'align',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"size={self.size!r}, "
                f"align={self.align!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4111be1c1aea063a1a81b927d384219b6eb9d9e3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('addr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('expec"
            "ted_ptr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('desired', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('val_ty', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('weak', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False), (('succ_order', True, True, None, True, False, None, "
            "False, None), 'instance', 'value', False), (('fail_order', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False),"
            " (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'AtomicCas'),
    ),
)
def _process_dataclass__4111be1c1aea063a1a81b927d384219b6eb9d9e3():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__fail_order__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__succ_order__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__weak__ = __dc_gen__spec__.fields[5].default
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
                    self.result == other.result and
                    self.addr == other.addr and
                    self.expected_ptr == other.expected_ptr and
                    self.desired == other.desired and
                    self.val_ty == other.val_ty and
                    self.weak == other.weak and
                    self.succ_order == other.succ_order and
                    self.fail_order == other.fail_order
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'addr', 'expected_ptr', 'desired', 'val_ty', 'weak', 'succ_order', 'fail_order'))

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
                self.result,
                self.addr,
                self.expected_ptr,
                self.desired,
                self.val_ty,
                self.weak,
                self.succ_order,
                self.fail_order,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            addr,
            expected_ptr,
            desired,
            val_ty,
            weak=__dc_gen__init__default__weak__,
            succ_order=__dc_gen__init__default__succ_order__,
            fail_order=__dc_gen__init__default__fail_order__,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'expected_ptr', expected_ptr)
            __dc_gen__object_setattr__(self, 'desired', desired)
            __dc_gen__object_setattr__(self, 'val_ty', val_ty)
            __dc_gen__object_setattr__(self, 'weak', weak)
            __dc_gen__object_setattr__(self, 'succ_order', succ_order)
            __dc_gen__object_setattr__(self, 'fail_order', fail_order)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'addr',
                'expected_ptr',
                'desired',
                'val_ty',
                'weak',
                'succ_order',
                'fail_order',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"addr={self.addr!r}, "
                f"expected_ptr={self.expected_ptr!r}, "
                f"desired={self.desired!r}, "
                f"val_ty={self.val_ty!r}, "
                f"weak={self.weak!r}, "
                f"succ_order={self.succ_order!r}, "
                f"fail_order={self.fail_order!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5c47ae1767ae86147a5a6add0337f395ac590b48',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('order', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'AtomicFence'),
    ),
)
def _process_dataclass__5c47ae1767ae86147a5a6add0337f395ac590b48():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__order__ = __dc_gen__spec__.fields[0].default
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
                    self.order == other.order
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('order',))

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
                self.order,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            order=__dc_gen__init__default__order__,
        ):
            __dc_gen__object_setattr__(self, 'order', order)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'order',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"order={self.order!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c03df45711eda6b588ff2b21e82a2c1c5fe46ff9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('addr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('load_"
            "ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('order', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'value', False), (('volatile', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'AtomicLoad'),
    ),
)
def _process_dataclass__c03df45711eda6b588ff2b21e82a2c1c5fe46ff9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__order__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__volatile__ = __dc_gen__spec__.fields[4].default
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
                    self.result == other.result and
                    self.addr == other.addr and
                    self.load_ty == other.load_ty and
                    self.order == other.order and
                    self.volatile == other.volatile
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'addr', 'load_ty', 'order', 'volatile'))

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
                self.result,
                self.addr,
                self.load_ty,
                self.order,
                self.volatile,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            addr,
            load_ty,
            order=__dc_gen__init__default__order__,
            volatile=__dc_gen__init__default__volatile__,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'load_ty', load_ty)
            __dc_gen__object_setattr__(self, 'order', order)
            __dc_gen__object_setattr__(self, 'volatile', volatile)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'addr',
                'load_ty',
                'order',
                'volatile',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"addr={self.addr!r}, "
                f"load_ty={self.load_ty!r}, "
                f"order={self.order!r}, "
                f"volatile={self.volatile!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e19d904d5d9c9c1b835f5b8e617126ffab70411f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('op', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addr', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('value', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('val_ty', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', False), (('order', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False"
            ", False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'AtomicRmw'),
    ),
)
def _process_dataclass__e19d904d5d9c9c1b835f5b8e617126ffab70411f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__order__ = __dc_gen__spec__.fields[5].default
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
                    self.result == other.result and
                    self.op == other.op and
                    self.addr == other.addr and
                    self.value == other.value and
                    self.val_ty == other.val_ty and
                    self.order == other.order
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'op', 'addr', 'value', 'val_ty', 'order'))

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
                self.result,
                self.op,
                self.addr,
                self.value,
                self.val_ty,
                self.order,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            op,
            addr,
            value,
            val_ty,
            order=__dc_gen__init__default__order__,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'val_ty', val_ty)
            __dc_gen__object_setattr__(self, 'order', order)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'op',
                'addr',
                'value',
                'val_ty',
                'order',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"op={self.op!r}, "
                f"addr={self.addr!r}, "
                f"value={self.value!r}, "
                f"val_ty={self.val_ty!r}, "
                f"order={self.order!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='93026c633c278f156483ec11803b541d6419abfe',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('addr', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('value', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('store_"
            "ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('order', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'value', False), (('volatile', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'AtomicStore'),
    ),
)
def _process_dataclass__93026c633c278f156483ec11803b541d6419abfe():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__order__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__volatile__ = __dc_gen__spec__.fields[4].default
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
                    self.addr == other.addr and
                    self.value == other.value and
                    self.store_ty == other.store_ty and
                    self.order == other.order and
                    self.volatile == other.volatile
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('addr', 'value', 'store_ty', 'order', 'volatile'))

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
                self.addr,
                self.value,
                self.store_ty,
                self.order,
                self.volatile,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            addr,
            value,
            store_ty,
            order=__dc_gen__init__default__order__,
            volatile=__dc_gen__init__default__volatile__,
        ):
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'store_ty', store_ty)
            __dc_gen__object_setattr__(self, 'order', order)
            __dc_gen__object_setattr__(self, 'volatile', volatile)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'addr',
                'value',
                'store_ty',
                'order',
                'volatile',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"addr={self.addr!r}, "
                f"value={self.value!r}, "
                f"store_ty={self.store_ty!r}, "
                f"order={self.order!r}, "
                f"volatile={self.volatile!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='511a0a193f752f0cfd2ba8ac59ba0dc22b4fca6e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('op', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('lhs', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rhs', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False"
            ", False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'BinOp'),
    ),
)
def _process_dataclass__511a0a193f752f0cfd2ba8ac59ba0dc22b4fca6e():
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
                    self.result == other.result and
                    self.op == other.op and
                    self.lhs == other.lhs and
                    self.rhs == other.rhs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'op', 'lhs', 'rhs'))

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
                self.result,
                self.op,
                self.lhs,
                self.rhs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            op,
            lhs,
            rhs,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'lhs', lhs)
            __dc_gen__object_setattr__(self, 'rhs', rhs)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'op',
                'lhs',
                'rhs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"op={self.op!r}, "
                f"lhs={self.lhs!r}, "
                f"rhs={self.rhs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4114329f8d1261ee334f4bf26aa91d271d7e6982',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('src', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('"
            "add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Blit'),
    ),
)
def _process_dataclass__4114329f8d1261ee334f4bf26aa91d271d7e6982():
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
                    self.dst == other.dst and
                    self.src == other.src and
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'src', 'size'))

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
                self.dst,
                self.src,
                self.size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            src,
            size,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'src', src)
            __dc_gen__object_setattr__(self, 'size', size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'src',
                'size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"src={self.src!r}, "
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='05dfae273c9b530d983c2e995cf19cb6a217bb12',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cond', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('if_true', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('if_f"
            "alse', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,"
            "), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Branch'),
    ),
)
def _process_dataclass__05dfae273c9b530d983c2e995cf19cb6a217bb12():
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
                    self.cond == other.cond and
                    self.if_true == other.if_true and
                    self.if_false == other.if_false
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cond', 'if_true', 'if_false'))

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
                self.cond,
                self.if_true,
                self.if_false,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cond,
            if_true,
            if_false,
        ):
            __dc_gen__object_setattr__(self, 'cond', cond)
            __dc_gen__object_setattr__(self, 'if_true', if_true)
            __dc_gen__object_setattr__(self, 'if_false', if_false)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cond',
                'if_true',
                'if_false',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cond={self.cond!r}, "
                f"if_true={self.if_true!r}, "
                f"if_false={self.if_false!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e2627f306acf489a4401bb0d9a89487b8a84d21c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('callee', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('arg"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ret_ty', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('vararg_start', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False"
            ", False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Call'),
    ),
)
def _process_dataclass__e2627f306acf489a4401bb0d9a89487b8a84d21c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__vararg_start__ = __dc_gen__spec__.fields[4].default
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
                    self.result == other.result and
                    self.callee == other.callee and
                    self.args == other.args and
                    self.ret_ty == other.ret_ty and
                    self.vararg_start == other.vararg_start
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'callee', 'args', 'ret_ty', 'vararg_start'))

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
                self.result,
                self.callee,
                self.args,
                self.ret_ty,
                self.vararg_start,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            callee,
            args,
            ret_ty,
            vararg_start=__dc_gen__init__default__vararg_start__,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'callee', callee)
            __dc_gen__object_setattr__(self, 'args', args)
            __dc_gen__object_setattr__(self, 'ret_ty', ret_ty)
            __dc_gen__object_setattr__(self, 'vararg_start', vararg_start)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'callee',
                'args',
                'ret_ty',
                'vararg_start',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"callee={self.callee!r}, "
                f"args={self.args!r}, "
                f"ret_ty={self.ret_ty!r}, "
                f"vararg_start={self.vararg_start!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a8a1b8ceaa111803fc6cf5b31aad75b9a5f55c23',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'CallArg'),
        ('paal.tools.c.ir.ops', 'FloatConst'),
        ('paal.tools.c.ir.ops', 'IntConst'),
    ),
)
def _process_dataclass__a8a1b8ceaa111803fc6cf5b31aad75b9a5f55c23():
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
                    self.value == other.value and
                    self.ty == other.ty
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value', 'ty'))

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
                self.value,
                self.ty,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            ty,
        ):
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'ty', ty)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'ty',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"ty={self.ty!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='29fb8091466afa8094e3f7af4929f7e1ce26d522',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('src', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('dst_ty"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('to_bool', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Cast'),
    ),
)
def _process_dataclass__29fb8091466afa8094e3f7af4929f7e1ce26d522():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__to_bool__ = __dc_gen__spec__.fields[3].default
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
                    self.result == other.result and
                    self.src == other.src and
                    self.dst_ty == other.dst_ty and
                    self.to_bool == other.to_bool
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'src', 'dst_ty', 'to_bool'))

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
                self.result,
                self.src,
                self.dst_ty,
                self.to_bool,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            src,
            dst_ty,
            to_bool=__dc_gen__init__default__to_bool__,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'src', src)
            __dc_gen__object_setattr__(self, 'dst_ty', dst_ty)
            __dc_gen__object_setattr__(self, 'to_bool', to_bool)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'src',
                'dst_ty',
                'to_bool',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"src={self.src!r}, "
                f"dst_ty={self.dst_ty!r}, "
                f"to_bool={self.to_bool!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='238241ec788b4d0524f481636f1bce564c2bfc96',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('pred', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('lhs',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rhs', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (Fal"
            "se, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'CmpOp'),
    ),
)
def _process_dataclass__238241ec788b4d0524f481636f1bce564c2bfc96():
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
                    self.result == other.result and
                    self.pred == other.pred and
                    self.lhs == other.lhs and
                    self.rhs == other.rhs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'pred', 'lhs', 'rhs'))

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
                self.result,
                self.pred,
                self.lhs,
                self.rhs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            pred,
            lhs,
            rhs,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'pred', pred)
            __dc_gen__object_setattr__(self, 'lhs', lhs)
            __dc_gen__object_setattr__(self, 'rhs', rhs)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'pred',
                'lhs',
                'rhs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"pred={self.pred!r}, "
                f"lhs={self.lhs!r}, "
                f"rhs={self.rhs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b23073318c7061c08dc543bdbc5520a81178de61',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('src', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Copy'),
    ),
)
def _process_dataclass__b23073318c7061c08dc543bdbc5520a81178de61():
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
                    self.result == other.result and
                    self.src == other.src
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'src'))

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
                self.result,
                self.src,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            src,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'src', src)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'src',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"src={self.src!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fd8820f221c63335b562ac2c3dbd4bd4c8d8ca21',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('line', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('col', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'DbgLoc'),
    ),
)
def _process_dataclass__fd8820f221c63335b562ac2c3dbd4bd4c8d8ca21():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__col__ = __dc_gen__spec__.fields[1].default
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
                    self.line == other.line and
                    self.col == other.col
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('line', 'col'))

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
                self.line,
                self.col,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            line,
            col=__dc_gen__init__default__col__,
        ):
            __dc_gen__object_setattr__(self, 'line', line)
            __dc_gen__object_setattr__(self, 'col', col)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'line',
                'col',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"line={self.line!r}, "
                f"col={self.col!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5db973d92d8d9807426168df37a4978cbdc9dfee',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('target', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Jump'),
    ),
)
def _process_dataclass__5db973d92d8d9807426168df37a4978cbdc9dfee():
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
                    self.target == other.target
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('target',))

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
                self.target,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            target,
        ):
            __dc_gen__object_setattr__(self, 'target', target)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'target',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"target={self.target!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='16509839309915ea2b475472be641648db68e4cf',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('addr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('load_"
            "ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('volatile', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',"
            "), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Load'),
    ),
)
def _process_dataclass__16509839309915ea2b475472be641648db68e4cf():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__volatile__ = __dc_gen__spec__.fields[3].default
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
                    self.result == other.result and
                    self.addr == other.addr and
                    self.load_ty == other.load_ty and
                    self.volatile == other.volatile
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'addr', 'load_ty', 'volatile'))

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
                self.result,
                self.addr,
                self.load_ty,
                self.volatile,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            addr,
            load_ty,
            volatile=__dc_gen__init__default__volatile__,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'load_ty', load_ty)
            __dc_gen__object_setattr__(self, 'volatile', volatile)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'addr',
                'load_ty',
                'volatile',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"addr={self.addr!r}, "
                f"load_ty={self.load_ty!r}, "
                f"volatile={self.volatile!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b2b8ca2044ff526c891d5d92a828b28b83dfb3fb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('incoming', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Phi'),
    ),
)
def _process_dataclass__b2b8ca2044ff526c891d5d92a828b28b83dfb3fb():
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
                    self.result == other.result and
                    self.incoming == other.incoming
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'incoming'))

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
                self.result,
                self.incoming,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            incoming,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'incoming', incoming)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'incoming',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"incoming={self.incoming!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b9426c2c4eded502a8779ff0ad53c6b7fdb684f3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('base', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offse"
            "t', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), "
            "(), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'PtrAdd'),
    ),
)
def _process_dataclass__b9426c2c4eded502a8779ff0ad53c6b7fdb684f3():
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
                    self.result == other.result and
                    self.base == other.base and
                    self.offset == other.offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'base', 'offset'))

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
                self.result,
                self.base,
                self.offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            base,
            offset,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'base', base)
            __dc_gen__object_setattr__(self, 'offset', offset)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'base',
                'offset',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"base={self.base!r}, "
                f"offset={self.offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a056666037adc1f0ac1959074befd49624a91260',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'ReadTp'),
    ),
)
def _process_dataclass__a056666037adc1f0ac1959074befd49624a91260():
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
                    self.result == other.result
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result',))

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
                self.result,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
        ):
            __dc_gen__object_setattr__(self, 'result', result)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e99994b84f6c5a1ccbf855679e5968d79eb99973',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Return'),
    ),
)
def _process_dataclass__e99994b84f6c5a1ccbf855679e5968d79eb99973():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__value__ = __dc_gen__spec__.fields[0].default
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
                    self.value == other.value
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value',))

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
                self.value,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value=__dc_gen__init__default__value__,
        ):
            __dc_gen__object_setattr__(self, 'value', value)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='12ec3b4c1ff2cf41448c06f6f48cf92c814acd6c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('addr', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('value', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('store_"
            "ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('volatile', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',"
            "), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Store'),
    ),
)
def _process_dataclass__12ec3b4c1ff2cf41448c06f6f48cf92c814acd6c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__volatile__ = __dc_gen__spec__.fields[3].default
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
                    self.addr == other.addr and
                    self.value == other.value and
                    self.store_ty == other.store_ty and
                    self.volatile == other.volatile
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('addr', 'value', 'store_ty', 'volatile'))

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
                self.addr,
                self.value,
                self.store_ty,
                self.volatile,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            addr,
            value,
            store_ty,
            volatile=__dc_gen__init__default__volatile__,
        ):
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'store_ty', store_ty)
            __dc_gen__object_setattr__(self, 'volatile', volatile)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'addr',
                'value',
                'store_ty',
                'volatile',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"addr={self.addr!r}, "
                f"value={self.value!r}, "
                f"store_ty={self.store_ty!r}, "
                f"volatile={self.volatile!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9eb046a2cef4814a4c8d08e37f77f974056752e2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('cases', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('defau"
            "lt', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,),"
            " (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'Switch'),
    ),
)
def _process_dataclass__9eb046a2cef4814a4c8d08e37f77f974056752e2():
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
                    self.value == other.value and
                    self.cases == other.cases and
                    self.default == other.default
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value', 'cases', 'default'))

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
                self.value,
                self.cases,
                self.default,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            cases,
            default,
        ):
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'cases', cases)
            __dc_gen__object_setattr__(self, 'default', default)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'cases',
                'default',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"cases={self.cases!r}, "
                f"default={self.default!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='05a8c79e6f1956190f3b47921ec8af2084cdb99f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('extern', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('thread_"
            "local', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,)"
            ", (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'SymAddr'),
    ),
)
def _process_dataclass__05a8c79e6f1956190f3b47921ec8af2084cdb99f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__extern__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__thread_local__ = __dc_gen__spec__.fields[2].default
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
                    self.extern == other.extern and
                    self.thread_local == other.thread_local
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'extern', 'thread_local'))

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
                self.extern,
                self.thread_local,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            extern=__dc_gen__init__default__extern__,
            thread_local=__dc_gen__init__default__thread_local__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'extern', extern)
            __dc_gen__object_setattr__(self, 'thread_local', thread_local)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'extern',
                'thread_local',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"extern={self.extern!r}, "
                f"thread_local={self.thread_local!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c5c5bf506f0c57a6c780a69afde89c09b92dfe1a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('op', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('operand"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'UnaryOp'),
    ),
)
def _process_dataclass__c5c5bf506f0c57a6c780a69afde89c09b92dfe1a():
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
                    self.result == other.result and
                    self.op == other.op and
                    self.operand == other.operand
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'op', 'operand'))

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
                self.result,
                self.op,
                self.operand,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            op,
            operand,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'operand', operand)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'op',
                'operand',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"op={self.op!r}, "
                f"operand={self.operand!r}"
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
        ('paal.tools.c.ir.ops', 'Unreachable'),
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
    installer_sha1='ead3966693da1b57d81c97ffe9079dc83f677a0a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('result', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('ap', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('arg_ty'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ()"
            ", ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'VaArg'),
    ),
)
def _process_dataclass__ead3966693da1b57d81c97ffe9079dc83f677a0a():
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
                    self.result == other.result and
                    self.ap == other.ap and
                    self.arg_ty == other.arg_ty
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('result', 'ap', 'arg_ty'))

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
                self.result,
                self.ap,
                self.arg_ty,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            result,
            ap,
            arg_ty,
        ):
            __dc_gen__object_setattr__(self, 'result', result)
            __dc_gen__object_setattr__(self, 'ap', ap)
            __dc_gen__object_setattr__(self, 'arg_ty', arg_ty)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'result',
                'ap',
                'arg_ty',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"result={self.result!r}, "
                f"ap={self.ap!r}, "
                f"arg_ty={self.arg_ty!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f415cb5467ee37ff021d0b362407cd43e08b04ee',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('ap', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'VaStart'),
    ),
)
def _process_dataclass__f415cb5467ee37ff021d0b362407cd43e08b04ee():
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
                    self.ap == other.ap
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ap',))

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
                self.ap,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ap,
        ):
            __dc_gen__object_setattr__(self, 'ap', ap)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ap',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ap={self.ap!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2810721aaa92bc736f2af20afbebf14701c6fbdc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.ops', 'ZeroMem'),
    ),
)
def _process_dataclass__2810721aaa92bc736f2af20afbebf14701c6fbdc():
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
                    self.dst == other.dst and
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'size'))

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
                self.dst,
                self.size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            size,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'size', size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7f5bfcc1e024a2f336603f22b8fdd415dc7eb23e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('fn', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('n_insts', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('agg_pa"
            "ram_readonly', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('single"
            "_return_block', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('has_l"
            "oop', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('is_cold_error',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (),"
            " ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.passes.inline', '_Candidate'),
    ),
)
def _process_dataclass__7f5bfcc1e024a2f336603f22b8fdd415dc7eb23e():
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
                    self.fn == other.fn and
                    self.n_insts == other.n_insts and
                    self.agg_param_readonly == other.agg_param_readonly and
                    self.single_return_block == other.single_return_block and
                    self.has_loop == other.has_loop and
                    self.is_cold_error == other.is_cold_error
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('fn', 'n_insts', 'agg_param_readonly', 'single_return_block', 'has_loop', 'is_cold_error'))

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
                self.fn,
                self.n_insts,
                self.agg_param_readonly,
                self.single_return_block,
                self.has_loop,
                self.is_cold_error,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fn,
            n_insts,
            agg_param_readonly,
            single_return_block,
            has_loop,
            is_cold_error,
        ):
            __dc_gen__object_setattr__(self, 'fn', fn)
            __dc_gen__object_setattr__(self, 'n_insts', n_insts)
            __dc_gen__object_setattr__(self, 'agg_param_readonly', agg_param_readonly)
            __dc_gen__object_setattr__(self, 'single_return_block', single_return_block)
            __dc_gen__object_setattr__(self, 'has_loop', has_loop)
            __dc_gen__object_setattr__(self, 'is_cold_error', is_cold_error)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'fn',
                'n_insts',
                'agg_param_readonly',
                'single_return_block',
                'has_loop',
                'is_cold_error',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fn={self.fn!r}, "
                f"n_insts={self.n_insts!r}, "
                f"agg_param_readonly={self.agg_param_readonly!r}, "
                f"single_return_block={self.single_return_block!r}, "
                f"has_loop={self.has_loop!r}, "
                f"is_cold_error={self.is_cold_error!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5468d319f2fb395682479c215e5d6039d6359579',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('preheader', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('header', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "body_blocks', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('exit_lb"
            "l', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('iv_slot', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False), (('iv_ty', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('header_iv_reg', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', False), (('pred', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'missing', False), (('limit', True, True, None, True, False, None, False, None), '"
            "instance', 'missing', False), (('limit_slot', True, True, None, True, False, None, False, None), 'instance"
            "', 'missing', False), (('step', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('step_store_idx', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.passes.unroll', '_CountedLoop'),
    ),
)
def _process_dataclass__5468d319f2fb395682479c215e5d6039d6359579():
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
                    self.preheader == other.preheader and
                    self.header == other.header and
                    self.body_blocks == other.body_blocks and
                    self.exit_lbl == other.exit_lbl and
                    self.iv_slot == other.iv_slot and
                    self.iv_ty == other.iv_ty and
                    self.header_iv_reg == other.header_iv_reg and
                    self.pred == other.pred and
                    self.limit == other.limit and
                    self.limit_slot == other.limit_slot and
                    self.step == other.step and
                    self.step_store_idx == other.step_store_idx
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('preheader', 'header', 'body_blocks', 'exit_lbl', 'iv_slot', 'iv_ty', 'header_iv_reg', 'pred', 'limit', 'limit_slot', 'step', 'step_store_idx'))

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
                self.preheader,
                self.header,
                self.body_blocks,
                self.exit_lbl,
                self.iv_slot,
                self.iv_ty,
                self.header_iv_reg,
                self.pred,
                self.limit,
                self.limit_slot,
                self.step,
                self.step_store_idx,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            preheader,
            header,
            body_blocks,
            exit_lbl,
            iv_slot,
            iv_ty,
            header_iv_reg,
            pred,
            limit,
            limit_slot,
            step,
            step_store_idx,
        ):
            __dc_gen__object_setattr__(self, 'preheader', preheader)
            __dc_gen__object_setattr__(self, 'header', header)
            __dc_gen__object_setattr__(self, 'body_blocks', body_blocks)
            __dc_gen__object_setattr__(self, 'exit_lbl', exit_lbl)
            __dc_gen__object_setattr__(self, 'iv_slot', iv_slot)
            __dc_gen__object_setattr__(self, 'iv_ty', iv_ty)
            __dc_gen__object_setattr__(self, 'header_iv_reg', header_iv_reg)
            __dc_gen__object_setattr__(self, 'pred', pred)
            __dc_gen__object_setattr__(self, 'limit', limit)
            __dc_gen__object_setattr__(self, 'limit_slot', limit_slot)
            __dc_gen__object_setattr__(self, 'step', step)
            __dc_gen__object_setattr__(self, 'step_store_idx', step_store_idx)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'preheader',
                'header',
                'body_blocks',
                'exit_lbl',
                'iv_slot',
                'iv_ty',
                'header_iv_reg',
                'pred',
                'limit',
                'limit_slot',
                'step',
                'step_store_idx',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"preheader={self.preheader!r}, "
                f"header={self.header!r}, "
                f"body_blocks={self.body_blocks!r}, "
                f"exit_lbl={self.exit_lbl!r}, "
                f"iv_slot={self.iv_slot!r}, "
                f"iv_ty={self.iv_ty!r}, "
                f"header_iv_reg={self.header_iv_reg!r}, "
                f"pred={self.pred!r}, "
                f"limit={self.limit!r}, "
                f"limit_slot={self.limit_slot!r}, "
                f"step={self.step!r}, "
                f"step_store_idx={self.step_store_idx!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9ddbdd5827a82cced7f233883708240b7553e44f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('align',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (),"
            " ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.types', 'AggType'),
    ),
)
def _process_dataclass__9ddbdd5827a82cced7f233883708240b7553e44f():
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
                    self.size == other.size and
                    self.align == other.align
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'size', 'align'))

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
                self.size,
                self.align,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            size,
            align,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'align', align)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'size',
                'align',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"size={self.size!r}, "
                f"align={self.align!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0452fdbb12fa5697cec6c658b15767d1cc8c5d01',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.ir.types', 'ScalarType'),
    ),
)
def _process_dataclass__0452fdbb12fa5697cec6c658b15767d1cc8c5d01():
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
                    self.kind == other.kind
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('kind',))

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
                self.kind,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
        ):
            __dc_gen__object_setattr__(self, 'kind', kind)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
