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


IMPLEMENTATION_KEY = '5363e76b6d2b4a063620d51576d343c0c23bacdff0a92af006598bf2a00bfc22'


@_register(
    installer_sha1='15ef1612c67f38f26cef8bd6bb23083e6aaacb1a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, False, False, False,"
            " False, False), ((('dct', True, True, None, True, True, None, False, None), 'instance', 'factory', False),"
            " (('version', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('token', Tr"
            "ue, True, None, True, True, None, False, None), 'instance', 'factory', False), (('has_identity_keys', True"
            ", True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',"
            "), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.api.configs', 'ConfigRegistry._Snapshot'),
    ),
)
def _process_dataclass__15ef1612c67f38f26cef8bd6bb23083e6aaacb1a():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__has_identity_keys__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__version__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__dct__ = __paal_dataclass__spec__.fields[0].default_factory
        __paal_dataclass__init__factory__token__ = __paal_dataclass__spec__.fields[2].default_factory
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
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
                    self.dct == other.dct and
                    self.version == other.version and
                    self.token == other.token and
                    self.has_identity_keys == other.has_identity_keys
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('dct', 'version', 'token', 'has_identity_keys'))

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
                self.dct,
                self.version,
                self.token,
                self.has_identity_keys,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            dct=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            version=__paal_dataclass__init__default__version__,
            token=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            has_identity_keys=__paal_dataclass__init__default__has_identity_keys__,
        ):
            __paal_dataclass__object_setattr__(self, 'dct', __paal_dataclass__init__factory__dct__() if dct is __paal_dataclass__HAS_DEFAULT_FACTORY__ else dct)
            __paal_dataclass__object_setattr__(self, 'version', version)
            __paal_dataclass__object_setattr__(self, 'token', __paal_dataclass__init__factory__token__() if token is __paal_dataclass__HAS_DEFAULT_FACTORY__ else token)
            __paal_dataclass__object_setattr__(self, 'has_identity_keys', has_identity_keys)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dct',
                'version',
                'token',
                'has_identity_keys',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dct={self.dct!r}, "
                f"version={self.version!r}, "
                f"token={self.token!r}, "
                f"has_identity_keys={self.has_identity_keys!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e90860f3eadb41e12664b9952543d037136851e2',
    spec_keys=(
        (
            "(((True, True, False, False, False, True, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('fn', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.api.configs', 'LazyInit'),
    ),
)
def _process_dataclass__e90860f3eadb41e12664b9952543d037136851e2():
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

        __paal_dataclass__frozen_field_names__ = frozenset(('fn',))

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

        def __init__(
            self,
            fn,
        ):
            __paal_dataclass__object_setattr__(self, 'fn', fn)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'fn',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fn={self.fn!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d73db036d86ee666bbd6009c43d81c87e86356a5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, False, False, False,"
            " False, False), ((('runtime', True, True, None, True, True, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.api.contexts', 'BaseContext'),
        ('paal.utils.marshal.api.contexts', 'BaseFactoryContext'),
        ('paal.utils.marshal.api.contexts', 'MarshalFactoryContext'),
        ('paal.utils.marshal.api.contexts', 'UnmarshalFactoryContext'),
    ),
)
def _process_dataclass__d73db036d86ee666bbd6009c43d81c87e86356a5():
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
                    self.runtime == other.runtime
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('runtime',))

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
                self.runtime,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            runtime,
        ):
            __paal_dataclass__object_setattr__(self, 'runtime', runtime)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'runtime',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"runtime={self.runtime!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='01d824df641187fd3e029b334de38ce471775743',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, False, False, False,"
            " False, False), ((('runtime', True, True, None, True, True, None, False, None), 'instance', 'missing', Fal"
            "se), (('options', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.api.contexts', 'BaseOpContext'),
        ('paal.utils.marshal.api.contexts', 'MarshalContext'),
        ('paal.utils.marshal.api.contexts', 'UnmarshalContext'),
    ),
)
def _process_dataclass__01d824df641187fd3e029b334de38ce471775743():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__options__ = __paal_dataclass__spec__.fields[1].default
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
                    self.runtime == other.runtime and
                    self.options == other.options
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('runtime', 'options'))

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
                self.runtime,
                self.options,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            runtime,
            options=__paal_dataclass__init__default__options__,
        ):
            __paal_dataclass__object_setattr__(self, 'runtime', runtime)
            __paal_dataclass__object_setattr__(self, 'options', options)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'runtime',
                'options',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"runtime={self.runtime!r}, "
                f"options={self.options!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ee344399318e728d35887819dbd2e0e419eb9b3f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('fn', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.api.funcs', 'FuncMarshaler'),
        ('paal.utils.marshal.api.funcs', 'FuncMarshalerFactory'),
        ('paal.utils.marshal.api.funcs', 'FuncUnmarshaler'),
        ('paal.utils.marshal.api.funcs', 'FuncUnmarshalerFactory'),
    ),
)
def _process_dataclass__ee344399318e728d35887819dbd2e0e419eb9b3f():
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
                    self.fn == other.fn
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('fn',))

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
                self.fn,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fn,
        ):
            __paal_dataclass__object_setattr__(self, 'fn', fn)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'fn',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fn={self.fn!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7184e6ea5a6fc9c6f9eb1f952a58bfe067794518',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('casing', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.api.naming', 'CasingNaming'),
    ),
)
def _process_dataclass__7184e6ea5a6fc9c6f9eb1f952a58bfe067794518():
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
                    self.casing == other.casing
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('casing',))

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
                self.casing,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            casing,
        ):
            __paal_dataclass__object_setattr__(self, 'casing', casing)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'casing',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"casing={self.casing!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='30b8920f661961214319a358c53fb95c6f46c8f4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, False, False, False,"
            " False, False), ((('raw_bytes', True, True, None, True, True, None, False, None), 'instance', 'value', Fal"
            "se), (('iterable_ctor', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('"
            "sequence_ctor', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('mutable_"
            "sequence_ctor', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('set_ctor"
            "', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('mutable_set_ctor', Tr"
            "ue, True, None, True, True, None, False, None), 'instance', 'value', False), (('mapping_ctor', True, True,"
            " None, True, True, None, False, None), 'instance', 'value', False), (('mutable_mapping_ctor', True, True, "
            "None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.api.options', 'MarshalOptions'),
    ),
)
def _process_dataclass__30b8920f661961214319a358c53fb95c6f46c8f4():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__iterable_ctor__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__mapping_ctor__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__mutable_mapping_ctor__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__mutable_sequence_ctor__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__mutable_set_ctor__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__raw_bytes__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__sequence_ctor__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__set_ctor__ = __paal_dataclass__spec__.fields[4].default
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
                    self.raw_bytes == other.raw_bytes and
                    self.iterable_ctor == other.iterable_ctor and
                    self.sequence_ctor == other.sequence_ctor and
                    self.mutable_sequence_ctor == other.mutable_sequence_ctor and
                    self.set_ctor == other.set_ctor and
                    self.mutable_set_ctor == other.mutable_set_ctor and
                    self.mapping_ctor == other.mapping_ctor and
                    self.mutable_mapping_ctor == other.mutable_mapping_ctor
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('raw_bytes', 'iterable_ctor', 'sequence_ctor', 'mutable_sequence_ctor', 'set_ctor', 'mutable_set_ctor', 'mapping_ctor', 'mutable_mapping_ctor'))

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
                self.raw_bytes,
                self.iterable_ctor,
                self.sequence_ctor,
                self.mutable_sequence_ctor,
                self.set_ctor,
                self.mutable_set_ctor,
                self.mapping_ctor,
                self.mutable_mapping_ctor,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            raw_bytes=__paal_dataclass__init__default__raw_bytes__,
            iterable_ctor=__paal_dataclass__init__default__iterable_ctor__,
            sequence_ctor=__paal_dataclass__init__default__sequence_ctor__,
            mutable_sequence_ctor=__paal_dataclass__init__default__mutable_sequence_ctor__,
            set_ctor=__paal_dataclass__init__default__set_ctor__,
            mutable_set_ctor=__paal_dataclass__init__default__mutable_set_ctor__,
            mapping_ctor=__paal_dataclass__init__default__mapping_ctor__,
            mutable_mapping_ctor=__paal_dataclass__init__default__mutable_mapping_ctor__,
        ):
            __paal_dataclass__object_setattr__(self, 'raw_bytes', raw_bytes)
            __paal_dataclass__object_setattr__(self, 'iterable_ctor', iterable_ctor)
            __paal_dataclass__object_setattr__(self, 'sequence_ctor', sequence_ctor)
            __paal_dataclass__object_setattr__(self, 'mutable_sequence_ctor', mutable_sequence_ctor)
            __paal_dataclass__object_setattr__(self, 'set_ctor', set_ctor)
            __paal_dataclass__object_setattr__(self, 'mutable_set_ctor', mutable_set_ctor)
            __paal_dataclass__object_setattr__(self, 'mapping_ctor', mapping_ctor)
            __paal_dataclass__object_setattr__(self, 'mutable_mapping_ctor', mutable_mapping_ctor)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'raw_bytes',
                'iterable_ctor',
                'sequence_ctor',
                'mutable_sequence_ctor',
                'set_ctor',
                'mutable_set_ctor',
                'mapping_ctor',
                'mutable_mapping_ctor',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"raw_bytes={self.raw_bytes!r}, "
                f"iterable_ctor={self.iterable_ctor!r}, "
                f"sequence_ctor={self.sequence_ctor!r}, "
                f"mutable_sequence_ctor={self.mutable_sequence_ctor!r}, "
                f"set_ctor={self.set_ctor!r}, "
                f"mutable_set_ctor={self.mutable_set_ctor!r}, "
                f"mapping_ctor={self.mapping_ctor!r}, "
                f"mutable_mapping_ctor={self.mutable_mapping_ctor!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='df11b4cc6d69f5d4c3c654b4611e367bb8c6e6ed',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('obj', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.api.reflect', 'ReflectOverride'),
    ),
)
def _process_dataclass__df11b4cc6d69f5d4c3c654b4611e367bb8c6e6ed():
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
                    self.obj == other.obj
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('obj',))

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
                self.obj,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            obj,
        ):
            __paal_dataclass__object_setattr__(self, 'obj', obj)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'obj',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"obj={self.obj!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4f1c1245f1dc61ebda1f1818bc1ab7a65619431b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('o', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            "), False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.api.vias', 'MarshalVia'),
        ('paal.utils.marshal.api.vias', 'UnmarshalVia'),
    ),
)
def _process_dataclass__4f1c1245f1dc61ebda1f1818bc1ab7a65619431b():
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
                    self.o == other.o
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('o',))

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
                self.o,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            o,
        ):
            __paal_dataclass__object_setattr__(self, 'o', o)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'o',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"o={self.o!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='73ec4dd77419eaa48e4b94a7c92fa9f43d443957',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('via', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.api.vias', 'MarshalViaMetadata'),
        ('paal.utils.marshal.api.vias', 'UnmarshalViaMetadata'),
    ),
)
def _process_dataclass__73ec4dd77419eaa48e4b94a7c92fa9f43d443957():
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
                    self.via == other.via
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('via',))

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
                self.via,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            via,
        ):
            __paal_dataclass__object_setattr__(self, 'via', via)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'via',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"via={self.via!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='935d1510ad6eb89eca91b1344978907e66a1bce0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('e', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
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
def _process_dataclass__935d1510ad6eb89eca91b1344978907e66a1bce0():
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
                    self.e == other.e
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('e',))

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
                self.e,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            e,
        ):
            __paal_dataclass__object_setattr__(self, 'e', e)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"e={self.e!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d9e2f8431ed4bd55444b6b1c1a8834cbd85f2fce',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('e', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ctor', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add'"
            ",), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.iterables', 'IterableUnmarshaler'),
    ),
)
def _process_dataclass__d9e2f8431ed4bd55444b6b1c1a8834cbd85f2fce():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__ctor__ = __paal_dataclass__spec__.fields[2].default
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
                    self.cls == other.cls and
                    self.e == other.e and
                    self.ctor == other.ctor
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'e', 'ctor'))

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
                self.cls,
                self.e,
                self.ctor,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            e,
            ctor=__paal_dataclass__init__default__ctor__,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'e', e)
            __paal_dataclass__object_setattr__(self, 'ctor', ctor)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"e={self.e!r}, "
                f"ctor={self.ctor!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3fae5c0a7b3788eed3c10eeb8ce294d7b3598926',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('e', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('vs', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fals"
            "e,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.literals', 'LiteralMarshaler'),
        ('paal.utils.marshal.composite.literals', 'LiteralUnmarshaler'),
    ),
)
def _process_dataclass__3fae5c0a7b3788eed3c10eeb8ce294d7b3598926():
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
                    self.e == other.e and
                    self.vs == other.vs
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('e', 'vs'))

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
                self.e,
                self.vs,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            e,
            vs,
        ):
            __paal_dataclass__object_setattr__(self, 'e', e)
            __paal_dataclass__object_setattr__(self, 'vs', vs)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"e={self.e!r}, "
                f"vs={self.vs!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='722989fd6e4b1569f4fd874f773b3f9e43b9fa72',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('ke', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('ve', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.mappings', 'MappingMarshaler'),
    ),
)
def _process_dataclass__722989fd6e4b1569f4fd874f773b3f9e43b9fa72():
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
                    self.ke == other.ke and
                    self.ve == other.ve
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('ke', 've'))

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
                self.ke,
                self.ve,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ke,
            ve,
        ):
            __paal_dataclass__object_setattr__(self, 'ke', ke)
            __paal_dataclass__object_setattr__(self, 've', ve)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ke={self.ke!r}, "
                f"ve={self.ve!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='253d9df719cb00ea5dda12af717d31a140f4ca8c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('ke', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ve', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('ctor', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, Fal"
            "se), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.mappings', 'MappingUnmarshaler'),
    ),
)
def _process_dataclass__253d9df719cb00ea5dda12af717d31a140f4ca8c():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__ctor__ = __paal_dataclass__spec__.fields[3].default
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
                    self.cls == other.cls and
                    self.ke == other.ke and
                    self.ve == other.ve and
                    self.ctor == other.ctor
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'ke', 've', 'ctor'))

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
                self.cls,
                self.ke,
                self.ve,
                self.ctor,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            ke,
            ve,
            ctor=__paal_dataclass__init__default__ctor__,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'ke', ke)
            __paal_dataclass__object_setattr__(self, 've', ve)
            __paal_dataclass__object_setattr__(self, 'ctor', ctor)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"ke={self.ke!r}, "
                f"ve={self.ve!r}, "
                f"ctor={self.ctor!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c397803593539e78f9d68b174ca0bbb6b38a5c48',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('es', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.tuples', 'FixedTupleMarshaler'),
        ('paal.utils.marshal.composite.tuples', 'FixedTupleUnmarshaler'),
    ),
)
def _process_dataclass__c397803593539e78f9d68b174ca0bbb6b38a5c48():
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
                    self.es == other.es
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('es',))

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
                self.es,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            es,
        ):
            __paal_dataclass__object_setattr__(self, 'es', es)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"es={self.es!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c59a2fb69788358051c5496da0658c3c5f9c77e7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('v_ty', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('l', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('x', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add'"
            ",), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.unions.literals', 'LiteralUnionMarshaler'),
        ('paal.utils.marshal.composite.unions.literals', 'LiteralUnionUnmarshaler'),
    ),
)
def _process_dataclass__c59a2fb69788358051c5496da0658c3c5f9c77e7():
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
                    self.v_ty == other.v_ty and
                    self.l == other.l and
                    self.x == other.x
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('v_ty', 'l', 'x'))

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
                self.v_ty,
                self.l,
                self.x,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            v_ty,
            l,
            x,
        ):
            __paal_dataclass__object_setattr__(self, 'v_ty', v_ty)
            __paal_dataclass__object_setattr__(self, 'l', l)
            __paal_dataclass__object_setattr__(self, 'x', x)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"v_ty={self.v_ty!r}, "
                f"l={self.l!r}, "
                f"x={self.x!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3730fa918db5f87b95f1ba3bc0547642fcd1e6fc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('tys', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('x', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False"
            ",), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.unions.primitives', 'PrimitiveUnionMarshaler'),
        ('paal.utils.marshal.composite.unions.primitives', 'PrimitiveUnionUnmarshaler'),
    ),
)
def _process_dataclass__3730fa918db5f87b95f1ba3bc0547642fcd1e6fc():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__x__ = __paal_dataclass__spec__.fields[1].default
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
                    self.tys == other.tys and
                    self.x == other.x
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('tys', 'x'))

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
                self.tys,
                self.x,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            tys,
            x=__paal_dataclass__init__default__x__,
        ):
            __paal_dataclass__object_setattr__(self, 'tys', tys)
            __paal_dataclass__object_setattr__(self, 'x', x)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"tys={self.tys!r}, "
                f"x={self.x!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3e310e252284ca283107676772bd9ca9cf4579ba',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('tys', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.composite.unions.primitives', 'PrimitiveUnionMarshalerFactory'),
        ('paal.utils.marshal.composite.unions.primitives', 'PrimitiveUnionUnmarshalerFactory'),
    ),
)
def _process_dataclass__3e310e252284ca283107676772bd9ca9cf4579ba():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__tys__ = __paal_dataclass__spec__.fields[0].default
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
                    self.tys == other.tys
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('tys',))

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
                self.tys,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            tys=__paal_dataclass__init__default__tys__,
        ):
            __paal_dataclass__object_setattr__(self, 'tys', tys)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"tys={self.tys!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='68b9eb18fdd091a42cebee4e6747e233323b1327',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('pred', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('factory', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False)"
            ", ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.factories.filtered', 'FilteredMarshalerFactory'),
        ('paal.utils.marshal.factories.filtered', 'FilteredUnmarshalerFactory'),
    ),
)
def _process_dataclass__68b9eb18fdd091a42cebee4e6747e233323b1327():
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
                    self.pred == other.pred and
                    self.factory == other.factory
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('pred', 'factory'))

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
                self.pred,
                self.factory,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            pred,
            factory,
        ):
            __paal_dataclass__object_setattr__(self, 'pred', pred)
            __paal_dataclass__object_setattr__(self, 'factory', factory)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"pred={self.pred!r}, "
                f"factory={self.factory!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3aa14c38e5b60e6eb8b22b3b2036cabd97cd86b7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('fs', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.factories.multi', 'MultiMarshalerFactory'),
        ('paal.utils.marshal.factories.multi', 'MultiUnmarshalerFactory'),
    ),
)
def _process_dataclass__3aa14c38e5b60e6eb8b22b3b2036cabd97cd86b7():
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
                    self.fs == other.fs
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('fs',))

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
                self.fs,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fs,
        ):
            __paal_dataclass__object_setattr__(self, 'fs', fs)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fs={self.fs!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='05e4f7aa938681fdcda535cf6fb130adf1a08afa',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('m', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.factories.typemap', 'TypeMapDuplexFactory'),
        ('paal.utils.marshal.factories.typemap', 'TypeMapMarshalerFactory'),
        ('paal.utils.marshal.factories.typemap', 'TypeMapUnmarshalerFactory'),
    ),
)
def _process_dataclass__05e4f7aa938681fdcda535cf6fb130adf1a08afa():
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
                    self.m == other.m
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('m',))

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
                self.m,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            m,
        ):
            __paal_dataclass__object_setattr__(self, 'm', m)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"m={self.m!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a6b5c96c33bb2b92d127ec5161720f7e1863bc92',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, False, False, False,"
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
            "lse), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.api', 'FieldOptions'),
    ),
)
def _process_dataclass__a6b5c96c33bb2b92d127ec5161720f7e1863bc92():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__alts__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__default__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__embed__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__generic_replace__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__marshal_via__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default__name__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__no_marshal__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__no_unmarshal__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__omit_if__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__unmarshal_via__ = __paal_dataclass__spec__.fields[9].default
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

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'alts', 'omit_if', 'default', 'embed', 'generic_replace', 'no_marshal', 'no_unmarshal', 'marshal_via', 'unmarshal_via', '_default_key'))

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

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            name=__paal_dataclass__init__default__name__,
            alts=__paal_dataclass__init__default__alts__,
            omit_if=__paal_dataclass__init__default__omit_if__,
            default=__paal_dataclass__init__default__default__,
            embed=__paal_dataclass__init__default__embed__,
            generic_replace=__paal_dataclass__init__default__generic_replace__,
            no_marshal=__paal_dataclass__init__default__no_marshal__,
            no_unmarshal=__paal_dataclass__init__default__no_unmarshal__,
            marshal_via=__paal_dataclass__init__default__marshal_via__,
            unmarshal_via=__paal_dataclass__init__default__unmarshal_via__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'alts', alts)
            __paal_dataclass__object_setattr__(self, 'omit_if', omit_if)
            __paal_dataclass__object_setattr__(self, 'default', default)
            __paal_dataclass__object_setattr__(self, 'embed', embed)
            __paal_dataclass__object_setattr__(self, 'generic_replace', generic_replace)
            __paal_dataclass__object_setattr__(self, 'no_marshal', no_marshal)
            __paal_dataclass__object_setattr__(self, 'no_unmarshal', no_unmarshal)
            __paal_dataclass__object_setattr__(self, 'marshal_via', marshal_via)
            __paal_dataclass__object_setattr__(self, 'unmarshal_via', unmarshal_via)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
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

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d7812b1f3f5150c6c8d92f9d3baf401cd44dc64b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, False, False, False,"
            " False, False), ((('field_naming', True, True, None, True, True, None, False, None), 'instance', 'value', "
            "False), (('ignore_unknown', True, True, None, True, True, None, False, None), 'instance', 'value', False),"
            " (('unwrap_if_single_field', True, True, None, True, True, None, False, None), 'instance', 'value', False)"
            ", (('unknown_field', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('sou"
            "rce_field', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('field_defaul"
            "ts', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('fields', True, True"
            ", None, True, True, None, False, None), 'instance', 'value', False), (('_specials', False, False, None, Fa"
            "lse, True, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Tr"
            "ue), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.api', 'ObjectOptions'),
    ),
)
def _process_dataclass__d7812b1f3f5150c6c8d92f9d3baf401cd44dc64b():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__field_defaults__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__field_naming__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__fields__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__ignore_unknown__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__source_field__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__unknown_field__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__unwrap_if_single_field__ = __paal_dataclass__spec__.fields[2].default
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
                    self.field_naming == other.field_naming and
                    self.ignore_unknown == other.ignore_unknown and
                    self.unwrap_if_single_field == other.unwrap_if_single_field and
                    self.unknown_field == other.unknown_field and
                    self.source_field == other.source_field and
                    self.field_defaults == other.field_defaults and
                    self.fields == other.fields
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('field_naming', 'ignore_unknown', 'unwrap_if_single_field', 'unknown_field', 'source_field', 'field_defaults', 'fields', '_specials'))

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
                self.field_naming,
                self.ignore_unknown,
                self.unwrap_if_single_field,
                self.unknown_field,
                self.source_field,
                self.field_defaults,
                self.fields,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            field_naming=__paal_dataclass__init__default__field_naming__,
            ignore_unknown=__paal_dataclass__init__default__ignore_unknown__,
            unwrap_if_single_field=__paal_dataclass__init__default__unwrap_if_single_field__,
            unknown_field=__paal_dataclass__init__default__unknown_field__,
            source_field=__paal_dataclass__init__default__source_field__,
            field_defaults=__paal_dataclass__init__default__field_defaults__,
            fields=__paal_dataclass__init__default__fields__,
        ):
            __paal_dataclass__object_setattr__(self, 'field_naming', field_naming)
            __paal_dataclass__object_setattr__(self, 'ignore_unknown', ignore_unknown)
            __paal_dataclass__object_setattr__(self, 'unwrap_if_single_field', unwrap_if_single_field)
            __paal_dataclass__object_setattr__(self, 'unknown_field', unknown_field)
            __paal_dataclass__object_setattr__(self, 'source_field', source_field)
            __paal_dataclass__object_setattr__(self, 'field_defaults', field_defaults)
            __paal_dataclass__object_setattr__(self, 'fields', fields)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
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

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='86407148123a2a753546fba94d35bb3535f73341',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('opts', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.api', 'ObjectOptionsMetadata'),
    ),
)
def _process_dataclass__86407148123a2a753546fba94d35bb3535f73341():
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
                    self.opts == other.opts
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('opts',))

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
                self.opts,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            opts,
        ):
            __paal_dataclass__object_setattr__(self, 'opts', opts)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"opts={self.opts!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8862b3f6876856096a686bea064b20ae352337f5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, False, False, False,"
            " False, False), ((('unknown', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            "), (('source', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('_set', Fa"
            "lse, False, None, False, True, None, False, None), 'instance', 'missing', False)), False), ((False,), (), "
            "('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.api', 'ObjectSpecials'),
    ),
)
def _process_dataclass__8862b3f6876856096a686bea064b20ae352337f5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__source__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__unknown__ = __paal_dataclass__spec__.fields[0].default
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
                    self.unknown == other.unknown and
                    self.source == other.source
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('unknown', 'source', '_set'))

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
                self.unknown,
                self.source,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            unknown=__paal_dataclass__init__default__unknown__,
            source=__paal_dataclass__init__default__source__,
        ):
            __paal_dataclass__object_setattr__(self, 'unknown', unknown)
            __paal_dataclass__object_setattr__(self, 'source', source)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"unknown={self.unknown!r}, "
                f"source={self.source!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8f9b173d9fd51717cfed0177c4acd3c0fefaf3f8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, False, False, False,"
            " False, False), ((('name', True, True, None, True, True, None, False, None), 'instance', 'missing', False)"
            ", (('type', True, True, None, False, True, None, False, None), 'instance', 'missing', False), (('marshal_n"
            "ame', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('unmarshal_names'"
            ", True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('options', True, True"
            ", None, True, True, None, False, None), 'instance', 'value', False), (('_type_key', False, False, None, Tr"
            "ue, True, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Tru"
            "e), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.infos', 'FieldInfo'),
    ),
)
def _process_dataclass__8f9b173d9fd51717cfed0177c4acd3c0fefaf3f8():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__options__ = __paal_dataclass__spec__.fields[4].default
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
                    self.name == other.name and
                    self.marshal_name == other.marshal_name and
                    self.unmarshal_names == other.unmarshal_names and
                    self.options == other.options and
                    self._type_key == other._type_key
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'type', 'marshal_name', 'unmarshal_names', 'options', '_type_key'))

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
                self.marshal_name,
                self.unmarshal_names,
                self.options,
                self._type_key,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            name,
            type,
            marshal_name,
            unmarshal_names,
            options=__paal_dataclass__init__default__options__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'type', type)
            __paal_dataclass__object_setattr__(self, 'marshal_name', marshal_name)
            __paal_dataclass__object_setattr__(self, 'unmarshal_names', unmarshal_names)
            __paal_dataclass__object_setattr__(self, 'options', options)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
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

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='92e77163c0b0ed8b1a2821675d5e77f49fbd6831',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('lst', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('_by_name', False, False, None, False, False, None, False, None), 'instance', 'missing', False), (('_"
            "by_marshal_name', False, False, None, False, False, None, False, None), 'instance', 'missing', False), (('"
            "_by_unmarshal_name', False, False, None, False, False, None, False, None), 'instance', 'missing', False)),"
            " False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.infos', 'FieldInfos'),
    ),
)
def _process_dataclass__92e77163c0b0ed8b1a2821675d5e77f49fbd6831():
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
                    self.lst == other.lst
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('lst', '_by_name', '_by_marshal_name', '_by_unmarshal_name'))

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
                self.lst,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            lst,
        ):
            __paal_dataclass__object_setattr__(self, 'lst', lst)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"lst={self.lst!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f6ad04e7fa41248d42644e5074b670991b73b198',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('fields', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('specials', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('attr"
            "_getter', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('unwrap_if_sing"
            "le_field', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False"
            ",), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.marshal', 'ObjectMarshaler'),
    ),
)
def _process_dataclass__f6ad04e7fa41248d42644e5074b670991b73b198():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__attr_getter__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__specials__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__unwrap_if_single_field__ = __paal_dataclass__spec__.fields[3].default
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
                    self.fields == other.fields and
                    self.specials == other.specials and
                    self.attr_getter == other.attr_getter and
                    self.unwrap_if_single_field == other.unwrap_if_single_field
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('fields', 'specials', 'attr_getter', 'unwrap_if_single_field'))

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
                self.fields,
                self.specials,
                self.attr_getter,
                self.unwrap_if_single_field,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fields,
            *,
            specials=__paal_dataclass__init__default__specials__,
            attr_getter=__paal_dataclass__init__default__attr_getter__,
            unwrap_if_single_field=__paal_dataclass__init__default__unwrap_if_single_field__,
        ):
            __paal_dataclass__object_setattr__(self, 'fields', fields)
            __paal_dataclass__object_setattr__(self, 'specials', specials)
            __paal_dataclass__object_setattr__(self, 'attr_getter', attr_getter)
            __paal_dataclass__object_setattr__(self, 'unwrap_if_single_field', unwrap_if_single_field)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fields={self.fields!r}, "
                f"specials={self.specials!r}, "
                f"attr_getter={self.attr_getter!r}, "
                f"unwrap_if_single_field={self.unwrap_if_single_field!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='833d61b000a3f447c6f65a8427e69bfd46e47737',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('dct', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('specials', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ("
            "(False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.marshal', 'SimpleObjectMarshalerFactory'),
        ('paal.utils.marshal.objects.unmarshal', 'SimpleObjectUnmarshalerFactory'),
    ),
)
def _process_dataclass__833d61b000a3f447c6f65a8427e69bfd46e47737():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__specials__ = __paal_dataclass__spec__.fields[1].default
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
                    self.dct == other.dct and
                    self.specials == other.specials
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('dct', 'specials'))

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
                self.dct,
                self.specials,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dct,
            *,
            specials=__paal_dataclass__init__default__specials__,
        ):
            __paal_dataclass__object_setattr__(self, 'dct', dct)
            __paal_dataclass__object_setattr__(self, 'specials', specials)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dct={self.dct!r}, "
                f"specials={self.specials!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9dc225deb94d4946eaebf38db8d8f3f63ee065d4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, True, False, False, "
            "False, False), ((('ty', True, True, None, True, True, None, False, None), 'instance', 'missing', False), ("
            "('fields', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('specials', "
            "True, True, None, True, True, None, False, None), 'instance', 'value', False), (('ignore_unknown', True, T"
            "rue, None, True, True, None, False, None), 'instance', 'value', False), (('unwrap_if_single_field', True, "
            "True, None, True, True, None, False, None), 'instance', 'value', False), (('embeds', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', False)), False), ((False,), (), ('add',), (False, True"
            "), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.specs', 'ObjectSpec'),
    ),
)
def _process_dataclass__9dc225deb94d4946eaebf38db8d8f3f63ee065d4():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__ignore_unknown__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__specials__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__unwrap_if_single_field__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__factory__embeds__ = __paal_dataclass__spec__.fields[5].default_factory
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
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
                    self.ty == other.ty and
                    self.fields == other.fields and
                    self.specials == other.specials and
                    self.ignore_unknown == other.ignore_unknown and
                    self.unwrap_if_single_field == other.unwrap_if_single_field and
                    self.embeds == other.embeds
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('ty', 'fields', 'specials', 'ignore_unknown', 'unwrap_if_single_field', 'embeds'))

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
            try:
                return self.__paal_dataclass__cached_hash__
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
            __paal_dataclass__object_setattr__(self, '__paal_dataclass__cached_hash__', h)
            return h

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            ty,
            fields,
            specials=__paal_dataclass__init__default__specials__,
            ignore_unknown=__paal_dataclass__init__default__ignore_unknown__,
            unwrap_if_single_field=__paal_dataclass__init__default__unwrap_if_single_field__,
            embeds=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            __paal_dataclass__object_setattr__(self, 'ty', ty)
            __paal_dataclass__object_setattr__(self, 'fields', fields)
            __paal_dataclass__object_setattr__(self, 'specials', specials)
            __paal_dataclass__object_setattr__(self, 'ignore_unknown', ignore_unknown)
            __paal_dataclass__object_setattr__(self, 'unwrap_if_single_field', unwrap_if_single_field)
            __paal_dataclass__object_setattr__(self, 'embeds', __paal_dataclass__init__factory__embeds__() if embeds is __paal_dataclass__HAS_DEFAULT_FACTORY__ else embeds)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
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

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9a6b5a828f5ad1707044b665ed8b2d410bf9a2c5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('factory', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('fields_by_unmarshal_name', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', False), (('specials', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('defaults', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('embeds', T"
            "rue, True, None, True, True, None, False, None), 'instance', 'value', False), (('embeds_by_unmarshal_name'"
            ", True, True, None, True, True, None, False, None), 'instance', 'value', False), (('ignore_unknown', True,"
            " True, None, True, True, None, False, None), 'instance', 'value', False), (('unwrap_if_single_field', True"
            ", True, None, True, True, None, False, None), 'instance', 'value', False), (('is_single_field', True, True"
            ", None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (Fa"
            "lse, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.objects.unmarshal', 'ObjectUnmarshaler'),
    ),
)
def _process_dataclass__9a6b5a828f5ad1707044b665ed8b2d410bf9a2c5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__defaults__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__embeds__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__embeds_by_unmarshal_name__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__ignore_unknown__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__is_single_field__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default__specials__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__unwrap_if_single_field__ = __paal_dataclass__spec__.fields[7].default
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

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('factory', 'fields_by_unmarshal_name', 'specials', 'defaults', 'embeds', 'embeds_by_unmarshal_name', 'ignore_unknown', 'unwrap_if_single_field', 'is_single_field'))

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

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            factory,
            fields_by_unmarshal_name,
            *,
            specials=__paal_dataclass__init__default__specials__,
            defaults=__paal_dataclass__init__default__defaults__,
            embeds=__paal_dataclass__init__default__embeds__,
            embeds_by_unmarshal_name=__paal_dataclass__init__default__embeds_by_unmarshal_name__,
            ignore_unknown=__paal_dataclass__init__default__ignore_unknown__,
            unwrap_if_single_field=__paal_dataclass__init__default__unwrap_if_single_field__,
            is_single_field=__paal_dataclass__init__default__is_single_field__,
        ):
            __paal_dataclass__object_setattr__(self, 'factory', factory)
            __paal_dataclass__object_setattr__(self, 'fields_by_unmarshal_name', fields_by_unmarshal_name)
            __paal_dataclass__object_setattr__(self, 'specials', specials)
            __paal_dataclass__object_setattr__(self, 'defaults', defaults)
            __paal_dataclass__object_setattr__(self, 'embeds', embeds)
            __paal_dataclass__object_setattr__(self, 'embeds_by_unmarshal_name', embeds_by_unmarshal_name)
            __paal_dataclass__object_setattr__(self, 'ignore_unknown', ignore_unknown)
            __paal_dataclass__object_setattr__(self, 'unwrap_if_single_field', unwrap_if_single_field)
            __paal_dataclass__object_setattr__(self, 'is_single_field', is_single_field)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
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

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9c547060574e01ead4d3228ba01e64a1a8095ff2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), (), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,)"
            ", (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'ConfigsSubtypeSource'),
        ('paal.utils.marshal.polymorphism.api', 'SubclassesSubtypeSource'),
        ('paal.utils.marshal.polymorphism.api', 'TypeTagging'),
        ('paal.utils.marshal.polymorphism.api', 'WrapperTypeTagging'),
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
    installer_sha1='76b6a01cf5fc20388357d9b62c4c4fa8bdc2497e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('polymorphisms', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', False),), False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'DisjointPolymorphism'),
    ),
)
def _process_dataclass__76b6a01cf5fc20388357d9b62c4c4fa8bdc2497e():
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
                    self.polymorphisms == other.polymorphisms
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('polymorphisms',))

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
                self.polymorphisms,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            polymorphisms,
        ):
            __paal_dataclass__object_setattr__(self, 'polymorphisms', polymorphisms)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"polymorphisms={self.polymorphisms!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cbf3214f5643a0f0eaee97787fd7c1e929e6022c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('subtypes', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,),"
            " (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'ExplicitSubtypeSource'),
    ),
)
def _process_dataclass__cbf3214f5643a0f0eaee97787fd7c1e929e6022c():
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
                    self.subtypes == other.subtypes
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('subtypes',))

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
                self.subtypes,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            subtypes,
        ):
            __paal_dataclass__object_setattr__(self, 'subtypes', subtypes)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"subtypes={self.subtypes!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1dabc66f09ab8cf092125a253807cc754a7203d5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('field', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'FieldTypeTagging'),
    ),
)
def _process_dataclass__1dabc66f09ab8cf092125a253807cc754a7203d5():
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
                    self.field == other.field
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('field',))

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
                self.field,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            field,
        ):
            __paal_dataclass__object_setattr__(self, 'field', field)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"field={self.field!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d163a1efeb26c03b16695f1fd621724aea8aae05',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('root', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('subtypes', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False"
            "), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'Polymorphism'),
    ),
)
def _process_dataclass__d163a1efeb26c03b16695f1fd621724aea8aae05():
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
                    self.root == other.root and
                    self.subtypes == other.subtypes
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('root', 'subtypes'))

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
                self.root,
                self.subtypes,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            root,
            subtypes,
        ):
            __paal_dataclass__object_setattr__(self, 'root', root)
            __paal_dataclass__object_setattr__(self, 'subtypes', subtypes)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"root={self.root!r}, "
                f"subtypes={self.subtypes!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f8ce5f5e7477de2ad0315ef479ee6d8efdb34327',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, False, False, False,"
            " False, False), ((('sources', True, True, None, True, True, None, False, None), 'instance', 'missing', Fal"
            "se), (('type_tagging', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('n"
            "aming', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('suffix_stripping"
            "', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'PolymorphismMetadata'),
    ),
)
def _process_dataclass__f8ce5f5e7477de2ad0315ef479ee6d8efdb34327():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__naming__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__suffix_stripping__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__type_tagging__ = __paal_dataclass__spec__.fields[1].default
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
                    self.sources == other.sources and
                    self.type_tagging == other.type_tagging and
                    self.naming == other.naming and
                    self.suffix_stripping == other.suffix_stripping
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('sources', 'type_tagging', 'naming', 'suffix_stripping'))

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
                self.sources,
                self.type_tagging,
                self.naming,
                self.suffix_stripping,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            sources,
            type_tagging=__paal_dataclass__init__default__type_tagging__,
            naming=__paal_dataclass__init__default__naming__,
            suffix_stripping=__paal_dataclass__init__default__suffix_stripping__,
        ):
            __paal_dataclass__object_setattr__(self, 'sources', sources)
            __paal_dataclass__object_setattr__(self, 'type_tagging', type_tagging)
            __paal_dataclass__object_setattr__(self, 'naming', naming)
            __paal_dataclass__object_setattr__(self, 'suffix_stripping', suffix_stripping)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"sources={self.sources!r}, "
                f"type_tagging={self.type_tagging!r}, "
                f"naming={self.naming!r}, "
                f"suffix_stripping={self.suffix_stripping!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4df81f30ed4cf587b8a2d24b6dd5ba087638b695',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('tag', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('alts', True, "
            "True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',),"
            " (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'SubtypeConfig'),
    ),
)
def _process_dataclass__4df81f30ed4cf587b8a2d24b6dd5ba087638b695():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__alts__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__tag__ = __paal_dataclass__spec__.fields[1].default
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
                    self.ty == other.ty and
                    self.tag == other.tag and
                    self.alts == other.alts
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('ty', 'tag', 'alts'))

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
                self.ty,
                self.tag,
                self.alts,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ty,
            *,
            tag=__paal_dataclass__init__default__tag__,
            alts=__paal_dataclass__init__default__alts__,
        ):
            __paal_dataclass__object_setattr__(self, 'ty', ty)
            __paal_dataclass__object_setattr__(self, 'tag', tag)
            __paal_dataclass__object_setattr__(self, 'alts', alts)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}, "
                f"tag={self.tag!r}, "
                f"alts={self.alts!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='896dcc8694c3660d2b39f86face669caf21615e1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('tag', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('alts', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add"
            "',), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'SubtypeInfo'),
    ),
)
def _process_dataclass__896dcc8694c3660d2b39f86face669caf21615e1():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__alts__ = __paal_dataclass__spec__.fields[2].default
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
                    self.ty == other.ty and
                    self.tag == other.tag and
                    self.alts == other.alts
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('ty', 'tag', 'alts'))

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
                self.ty,
                self.tag,
                self.alts,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ty,
            tag,
            alts=__paal_dataclass__init__default__alts__,
        ):
            __paal_dataclass__object_setattr__(self, 'ty', ty)
            __paal_dataclass__object_setattr__(self, 'tag', tag)
            __paal_dataclass__object_setattr__(self, 'alts', alts)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}, "
                f"tag={self.tag!r}, "
                f"alts={self.alts!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='328c47c2208520254173b2cd906124edb3fb9c06',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('lst', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('_by_ty', False, False, None, False, False, None, False, None), 'instance', 'missing', False), (('_by"
            "_tag', False, False, None, False, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'SubtypeInfos'),
    ),
)
def _process_dataclass__328c47c2208520254173b2cd906124edb3fb9c06():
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
                    self.lst == other.lst
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('lst', '_by_ty', '_by_tag'))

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
                self.lst,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            lst,
        ):
            __paal_dataclass__object_setattr__(self, 'lst', lst)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"lst={self.lst!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6438f713fb4a9945071c14ee4732c2a1cbe33fc5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('suffix', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('mode', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.api', 'SuffixStripping'),
    ),
)
def _process_dataclass__6438f713fb4a9945071c14ee4732c2a1cbe33fc5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__mode__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__suffix__ = __paal_dataclass__spec__.fields[0].default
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
                    self.suffix == other.suffix and
                    self.mode == other.mode
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('suffix', 'mode'))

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
                self.suffix,
                self.mode,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            suffix=__paal_dataclass__init__default__suffix__,
            *,
            mode=__paal_dataclass__init__default__mode__,
        ):
            __paal_dataclass__object_setattr__(self, 'suffix', suffix)
            __paal_dataclass__object_setattr__(self, 'mode', mode)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"suffix={self.suffix!r}, "
                f"mode={self.mode!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e41e03a12bdd41569847c750e3555f9acea40b95',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('p', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('tt', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,"
            "), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.marshal', 'PolymorphismMarshalerFactory'),
        ('paal.utils.marshal.polymorphism.unmarshal', 'PolymorphismUnmarshalerFactory'),
    ),
)
def _process_dataclass__e41e03a12bdd41569847c750e3555f9acea40b95():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__tt__ = __paal_dataclass__spec__.fields[1].default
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
                    self.p == other.p and
                    self.tt == other.tt
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('p', 'tt'))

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
                self.p,
                self.tt,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            p,
            tt=__paal_dataclass__init__default__tt__,
        ):
            __paal_dataclass__object_setattr__(self, 'p', p)
            __paal_dataclass__object_setattr__(self, 'tt', tt)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"p={self.p!r}, "
                f"tt={self.tt!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dfc2cd5164dc42188a5221a01eb4cb6991f4e1f2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, True, False, False,"
            " False, False), ((('specs', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.specs', 'DisjointPolymorphismSpec'),
    ),
)
def _process_dataclass__dfc2cd5164dc42188a5221a01eb4cb6991f4e1f2():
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
                    self.specs == other.specs
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('specs',))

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
            try:
                return self.__paal_dataclass__cached_hash__
            except AttributeError:
                pass
            h = hash((
                self.specs,
            ))
            __paal_dataclass__object_setattr__(self, '__paal_dataclass__cached_hash__', h)
            return h

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            specs,
        ):
            __paal_dataclass__object_setattr__(self, 'specs', specs)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"specs={self.specs!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='87cbb76019cd07edb67065389e10a48b0f3e5175',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, False, None, True, False, False, "
            "False, False), ((('root', True, True, None, True, True, None, False, None), 'instance', 'missing', False),"
            " (('sources', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('tagging'"
            ", True, True, None, True, True, None, False, None), 'instance', 'value', False), (('naming', True, True, N"
            "one, True, True, None, False, None), 'instance', 'value', False), (('suffix_stripping', True, True, None, "
            "True, True, None, False, None), 'instance', 'value', False), (('only', True, True, None, True, True, None,"
            " False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, True), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.polymorphism.specs', 'PolymorphismSpec'),
    ),
)
def _process_dataclass__87cbb76019cd07edb67065389e10a48b0f3e5175():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__naming__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__only__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__suffix_stripping__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__tagging__ = __paal_dataclass__spec__.fields[2].default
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
                    self.root == other.root and
                    self.sources == other.sources and
                    self.tagging == other.tagging and
                    self.naming == other.naming and
                    self.suffix_stripping == other.suffix_stripping and
                    self.only == other.only
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('root', 'sources', 'tagging', 'naming', 'suffix_stripping', 'only'))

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
            try:
                return self.__paal_dataclass__cached_hash__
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
            __paal_dataclass__object_setattr__(self, '__paal_dataclass__cached_hash__', h)
            return h

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            root,
            sources,
            tagging=__paal_dataclass__init__default__tagging__,
            naming=__paal_dataclass__init__default__naming__,
            suffix_stripping=__paal_dataclass__init__default__suffix_stripping__,
            only=__paal_dataclass__init__default__only__,
        ):
            __paal_dataclass__object_setattr__(self, 'root', root)
            __paal_dataclass__object_setattr__(self, 'sources', sources)
            __paal_dataclass__object_setattr__(self, 'tagging', tagging)
            __paal_dataclass__object_setattr__(self, 'naming', naming)
            __paal_dataclass__object_setattr__(self, 'suffix_stripping', suffix_stripping)
            __paal_dataclass__object_setattr__(self, 'only', only)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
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

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ea39555db9fe1fdc783e46a7bde2cdfa392ad8a8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",)))"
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
def _process_dataclass__ea39555db9fe1fdc783e46a7bde2cdfa392ad8a8():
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
                    self.ty == other.ty
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('ty',))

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
                self.ty,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ty,
        ):
            __paal_dataclass__object_setattr__(self, 'ty', ty)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='490287a66651e6c55a173b842f6d59e8a31b20a5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('mode', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.singular.enums', 'EnumMarshalerFactory'),
        ('paal.utils.marshal.singular.enums', 'EnumUnmarshalerFactory'),
    ),
)
def _process_dataclass__490287a66651e6c55a173b842f6d59e8a31b20a5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__mode__ = __paal_dataclass__spec__.fields[0].default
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
            mode=__paal_dataclass__init__default__mode__,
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
    installer_sha1='0c9dfe9008d6ddcb57786a1a1fc0fbafb75b66a7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('lst', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, True), ((), (), False, False), (), (False,), (False,), (None"
            ",)))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.standard.api', 'StandardMarshalerFactories'),
        ('paal.utils.marshal.standard.api', 'StandardUnmarshalerFactories'),
    ),
)
def _process_dataclass__0c9dfe9008d6ddcb57786a1a1fc0fbafb75b66a7():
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
                    self.lst == other.lst
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('lst',))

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
                self.lst,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            lst,
        ):
            __paal_dataclass__object_setattr__(self, 'lst', lst)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"lst={self.lst!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='17578cc2139267d86c1b0407a876edd136cdce80',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('v', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.utils.marshal.trivial.const', 'ConstMarshalerUnmarshaler'),
    ),
)
def _process_dataclass__17578cc2139267d86c1b0407a876edd136cdce80():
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
                    self.v == other.v
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('v',))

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
                self.v,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            v,
        ):
            __paal_dataclass__object_setattr__(self, 'v', v)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"v={self.v!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
