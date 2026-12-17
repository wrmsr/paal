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
    installer_sha1='17bd928993e44f6985db014138cb5d4d4a02d439',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, False, False, False,"
            " False, False), ((('semantic_uop', True, True, None, True, True, None, False, None), 'instance', 'missing'"
            ", False), (('body', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('ds"
            "l_fingerprint', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('control'"
            ", True, True, None, True, True, None, False, None), 'instance', 'value', False), (('branch_flag', True, Tr"
            "ue, None, True, True, None, False, None), 'instance', 'value', False), (('also_uops', True, True, None, Tr"
            "ue, True, None, False, None), 'instance', 'value', False), (('stack', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), ()"
            ", False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.recipes', 'Recipe'),
    ),
)
def _process_dataclass__17bd928993e44f6985db014138cb5d4d4a02d439():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__also_uops__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__branch_flag__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__control__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__dsl_fingerprint__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__stack__ = __paal_dataclass__spec__.fields[6].default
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
                    self.semantic_uop == other.semantic_uop and
                    self.body == other.body and
                    self.dsl_fingerprint == other.dsl_fingerprint and
                    self.control == other.control and
                    self.branch_flag == other.branch_flag and
                    self.also_uops == other.also_uops and
                    self.stack == other.stack
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('semantic_uop', 'body', 'dsl_fingerprint', 'control', 'branch_flag', 'also_uops', 'stack'))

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
                self.semantic_uop,
                self.body,
                self.dsl_fingerprint,
                self.control,
                self.branch_flag,
                self.also_uops,
                self.stack,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            semantic_uop,
            body,
            dsl_fingerprint=__paal_dataclass__init__default__dsl_fingerprint__,
            control=__paal_dataclass__init__default__control__,
            branch_flag=__paal_dataclass__init__default__branch_flag__,
            also_uops=__paal_dataclass__init__default__also_uops__,
            stack=__paal_dataclass__init__default__stack__,
        ):
            __paal_dataclass__object_setattr__(self, 'semantic_uop', semantic_uop)
            __paal_dataclass__object_setattr__(self, 'body', body)
            __paal_dataclass__object_setattr__(self, 'dsl_fingerprint', dsl_fingerprint)
            __paal_dataclass__object_setattr__(self, 'control', control)
            __paal_dataclass__object_setattr__(self, 'branch_flag', branch_flag)
            __paal_dataclass__object_setattr__(self, 'also_uops', also_uops)
            __paal_dataclass__object_setattr__(self, 'stack', stack)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'semantic_uop',
                'body',
                'dsl_fingerprint',
                'control',
                'branch_flag',
                'also_uops',
                'stack',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"semantic_uop={self.semantic_uop!r}, "
                f"body={self.body!r}, "
                f"dsl_fingerprint={self.dsl_fingerprint!r}, "
                f"control={self.control!r}, "
                f"branch_flag={self.branch_flag!r}, "
                f"also_uops={self.also_uops!r}, "
                f"stack={self.stack!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='76951c69e400bf9febb40a68f88dadf2d5ad0efd',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('reason', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('detail', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False),"
            " ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.recognizer', 'Unrecognized'),
    ),
)
def _process_dataclass__76951c69e400bf9febb40a68f88dadf2d5ad0efd():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__detail__ = __paal_dataclass__spec__.fields[1].default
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
                    self.reason == other.reason and
                    self.detail == other.detail
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('reason', 'detail'))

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
                self.reason,
                self.detail,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            reason,
            detail=__paal_dataclass__init__default__detail__,
        ):
            __paal_dataclass__object_setattr__(self, 'reason', reason)
            __paal_dataclass__object_setattr__(self, 'detail', detail)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'reason',
                'detail',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"reason={self.reason!r}, "
                f"detail={self.detail!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ef59759facbea2dfe5c944d70e28f227e920be08',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('stack_inputs', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', False), (('values', True, True, None, True, False, None, False, None), 'instance', 'factory', False),"
            " (('opargs', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('inverts'"
            ", True, True, None, True, False, None, False, None), 'instance', 'factory', False)), False), ((False,), ()"
            ", ('set_none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.recognizer', '_Env'),
    ),
)
def _process_dataclass__ef59759facbea2dfe5c944d70e28f227e920be08():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__factory__inverts__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__init__factory__opargs__ = __paal_dataclass__spec__.fields[2].default_factory
        __paal_dataclass__init__factory__values__ = __paal_dataclass__spec__.fields[1].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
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
                    self.stack_inputs == other.stack_inputs and
                    self.values == other.values and
                    self.opargs == other.opargs and
                    self.inverts == other.inverts
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            stack_inputs,
            values=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            opargs=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            inverts=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            self.stack_inputs = stack_inputs
            self.values = __paal_dataclass__init__factory__values__() if values is __paal_dataclass__HAS_DEFAULT_FACTORY__ else values
            self.opargs = __paal_dataclass__init__factory__opargs__() if opargs is __paal_dataclass__HAS_DEFAULT_FACTORY__ else opargs
            self.inverts = __paal_dataclass__init__factory__inverts__() if inverts is __paal_dataclass__HAS_DEFAULT_FACTORY__ else inverts

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'stack_inputs',
                'values',
                'opargs',
                'inverts',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"stack_inputs={self.stack_inputs!r}, "
                f"values={self.values!r}, "
                f"opargs={self.opargs!r}, "
                f"inverts={self.inverts!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
