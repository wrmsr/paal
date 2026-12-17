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
    installer_sha1='64b1ffe3f0d25c53f32c470b7c22788dcb952c5f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('label', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('handler', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fau"
            "lt_depth', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('traceback', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('restored', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False"
            ", False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.rote.lowering', '_PadSpec'),
    ),
)
def _process_dataclass__64b1ffe3f0d25c53f32c470b7c22788dcb952c5f():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__restored__ = __paal_dataclass__spec__.fields[5].default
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
                    self.label == other.label and
                    self.handler == other.handler and
                    self.fault_depth == other.fault_depth and
                    self.offset == other.offset and
                    self.traceback == other.traceback and
                    self.restored == other.restored
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('label', 'handler', 'fault_depth', 'offset', 'traceback', 'restored'))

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
                self.label,
                self.handler,
                self.fault_depth,
                self.offset,
                self.traceback,
                self.restored,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            label,
            handler,
            fault_depth,
            offset,
            traceback,
            restored=__paal_dataclass__init__default__restored__,
        ):
            __paal_dataclass__object_setattr__(self, 'label', label)
            __paal_dataclass__object_setattr__(self, 'handler', handler)
            __paal_dataclass__object_setattr__(self, 'fault_depth', fault_depth)
            __paal_dataclass__object_setattr__(self, 'offset', offset)
            __paal_dataclass__object_setattr__(self, 'traceback', traceback)
            __paal_dataclass__object_setattr__(self, 'restored', restored)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'label',
                'handler',
                'fault_depth',
                'offset',
                'traceback',
                'restored',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"label={self.label!r}, "
                f"handler={self.handler!r}, "
                f"fault_depth={self.fault_depth!r}, "
                f"offset={self.offset!r}, "
                f"traceback={self.traceback!r}, "
                f"restored={self.restored!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
