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
    installer_sha1='575a045514daf993f33e53355416a55b84e67ae7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('machine', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('opcodes', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('s"
            "ites', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('cells', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False)), 'short'), ((False,), (), ('ad"
            "d',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.rote.compiler', 'Generated'),
    ),
)
def _process_dataclass__575a045514daf993f33e53355416a55b84e67ae7():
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
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.machine == other.machine and
                    self.opcodes == other.opcodes and
                    self.sites == other.sites and
                    self.cells == other.cells
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('machine', 'opcodes', 'sites', 'cells'))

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
                self.machine,
                self.opcodes,
                self.sites,
                self.cells,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            machine,
            opcodes,
            sites,
            cells,
        ):
            __dc_gen__object_setattr__(self, 'machine', machine)
            __dc_gen__object_setattr__(self, 'opcodes', opcodes)
            __dc_gen__object_setattr__(self, 'sites', sites)
            __dc_gen__object_setattr__(self, 'cells', cells)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'machine',
                'opcodes',
                'sites',
                'cells',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.machine)) is not None:
                parts.append(f"machine={s}")
            if (s := __dc_gen__short_repr__(self.opcodes)) is not None:
                parts.append(f"opcodes={s}")
            if (s := __dc_gen__short_repr__(self.sites)) is not None:
                parts.append(f"sites={s}")
            if (s := __dc_gen__short_repr__(self.cells)) is not None:
                parts.append(f"cells={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='65bcf93668297e08de7df2ac2a79a8f9f0856eee',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('label', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('handler', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fau"
            "lt_depth', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('traceback', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('restored', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.rote.lowering', '_PadSpec'),
    ),
)
def _process_dataclass__65bcf93668297e08de7df2ac2a79a8f9f0856eee():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__restored__ = __dc_gen__spec__.fields[5].default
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
                    self.handler == other.handler and
                    self.fault_depth == other.fault_depth and
                    self.offset == other.offset and
                    self.traceback == other.traceback and
                    self.restored == other.restored
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('label', 'handler', 'fault_depth', 'offset', 'traceback', 'restored'))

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
                self.handler,
                self.fault_depth,
                self.offset,
                self.traceback,
                self.restored,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            label,
            handler,
            fault_depth,
            offset,
            traceback,
            restored=__dc_gen__init__default__restored__,
        ):
            __dc_gen__object_setattr__(self, 'label', label)
            __dc_gen__object_setattr__(self, 'handler', handler)
            __dc_gen__object_setattr__(self, 'fault_depth', fault_depth)
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'traceback', traceback)
            __dc_gen__object_setattr__(self, 'restored', restored)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
