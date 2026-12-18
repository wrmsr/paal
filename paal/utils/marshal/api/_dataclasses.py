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
