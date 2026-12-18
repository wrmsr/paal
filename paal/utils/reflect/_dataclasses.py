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
    installer_sha1='cb2b9dbd7986ef48beb67a489d409c6ce2fefc3d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('type', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ari"
            "ty', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('variances', True, T"
            "rue, None, True, True, None, False, None), 'instance', 'value', False), (('specs', True, True, None, True,"
            " True, None, False, None), 'instance', 'value', False), (('mro_tail', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.known', '_Known'),
    ),
)
def _process_dataclass__cb2b9dbd7986ef48beb67a489d409c6ce2fefc3d():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__arity__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__mro_tail__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__specs__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__variances__ = __paal_dataclass__spec__.fields[3].default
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
                    self.type == other.type and
                    self.fullname == other.fullname and
                    self.arity == other.arity and
                    self.variances == other.variances and
                    self.specs == other.specs and
                    self.mro_tail == other.mro_tail
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('type', 'fullname', 'arity', 'variances', 'specs', 'mro_tail'))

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
                self.type,
                self.fullname,
                self.arity,
                self.variances,
                self.specs,
                self.mro_tail,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            type,
            fullname,
            *,
            arity=__paal_dataclass__init__default__arity__,
            variances=__paal_dataclass__init__default__variances__,
            specs=__paal_dataclass__init__default__specs__,
            mro_tail=__paal_dataclass__init__default__mro_tail__,
        ):
            __paal_dataclass__object_setattr__(self, 'type', type)
            __paal_dataclass__object_setattr__(self, 'fullname', fullname)
            __paal_dataclass__object_setattr__(self, 'arity', arity)
            __paal_dataclass__object_setattr__(self, 'variances', variances)
            __paal_dataclass__object_setattr__(self, 'specs', specs)
            __paal_dataclass__object_setattr__(self, 'mro_tail', mro_tail)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'fullname',
                'arity',
                'variances',
                'specs',
                'mro_tail',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type={self.type!r}, "
                f"fullname={self.fullname!r}, "
                f"arity={self.arity!r}, "
                f"variances={self.variances!r}, "
                f"specs={self.specs!r}, "
                f"mro_tail={self.mro_tail!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ed08d365737a15f680803a3127c01692f057f2e3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('knowns', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('by_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('by"
            "_fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fullnames"
            "_by_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('types_by_f"
            "ullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.known', '_KnownRegistry'),
    ),
)
def _process_dataclass__ed08d365737a15f680803a3127c01692f057f2e3():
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
                    self.knowns == other.knowns and
                    self.by_type == other.by_type and
                    self.by_fullname == other.by_fullname and
                    self.fullnames_by_type == other.fullnames_by_type and
                    self.types_by_fullname == other.types_by_fullname
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('knowns', 'by_type', 'by_fullname', 'fullnames_by_type', 'types_by_fullname'))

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
                self.knowns,
                self.by_type,
                self.by_fullname,
                self.fullnames_by_type,
                self.types_by_fullname,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            knowns,
            by_type,
            by_fullname,
            fullnames_by_type,
            types_by_fullname,
        ):
            __paal_dataclass__object_setattr__(self, 'knowns', knowns)
            __paal_dataclass__object_setattr__(self, 'by_type', by_type)
            __paal_dataclass__object_setattr__(self, 'by_fullname', by_fullname)
            __paal_dataclass__object_setattr__(self, 'fullnames_by_type', fullnames_by_type)
            __paal_dataclass__object_setattr__(self, 'types_by_fullname', types_by_fullname)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'knowns',
                'by_type',
                'by_fullname',
                'fullnames_by_type',
                'types_by_fullname',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"knowns={self.knowns!r}, "
                f"by_type={self.by_type!r}, "
                f"by_fullname={self.by_fullname!r}, "
                f"fullnames_by_type={self.fullnames_by_type!r}, "
                f"types_by_fullname={self.types_by_fullname!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4e91646b0deec1be3dad21128998f10f761a99cd',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('obj', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('resolve'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ()"
            ", ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.mirror', 'ForwardRefResolution'),
    ),
)
def _process_dataclass__4e91646b0deec1be3dad21128998f10f761a99cd():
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
                    self.obj == other.obj and
                    self.name == other.name and
                    self.resolve == other.resolve
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('obj', 'name', 'resolve'))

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
                self.name,
                self.resolve,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            obj,
            name,
            resolve,
        ):
            __paal_dataclass__object_setattr__(self, 'obj', obj)
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'resolve', resolve)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'obj',
                'name',
                'resolve',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"obj={self.obj!r}, "
                f"name={self.name!r}, "
                f"resolve={self.resolve!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4eb04edc37df6d415c4e3cfc5ca50d48e62a4b23',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('item', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'metadata', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('none',), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'AnnotatedType'),
    ),
)
def _process_dataclass__4eb04edc37df6d415c4e3cfc5ca50d48e62a4b23():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'item', 'metadata'))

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
            item,
            metadata,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'item', item)
            __paal_dataclass__object_setattr__(self, 'metadata', metadata)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'item',
                'metadata',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='1028805b52bb66fe38a1287c642b0e6d65895687',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False),), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (Fal"
            "se,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'AnyType'),
        ('paal.utils.reflect.types', 'NoneType'),
        ('paal.utils.reflect.types', 'UninhabitedType'),
    ),
)
def _process_dataclass__1028805b52bb66fe38a1287c642b0e6d65895687():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key',))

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

        def __init__(self):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='5507f40f0a8ceb90d278bf5a8b2472a544078c55',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('arg_types', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('arg_kinds', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('arg"
            "_names', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ret_type', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fallback', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('variables', True, True, None, Tr"
            "ue, True, None, False, None), 'instance', 'value', False), (('is_ellipsis_args', True, True, None, True, T"
            "rue, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, True), (("
            "), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'CallableType'),
    ),
)
def _process_dataclass__5507f40f0a8ceb90d278bf5a8b2472a544078c55():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__is_ellipsis_args__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__variables__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'arg_types', 'arg_kinds', 'arg_names', 'ret_type', 'fallback', 'variables', 'is_ellipsis_args'))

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
            arg_types,
            arg_kinds,
            arg_names,
            ret_type,
            fallback,
            *,
            variables=__paal_dataclass__init__default__variables__,
            is_ellipsis_args=__paal_dataclass__init__default__is_ellipsis_args__,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'arg_types', arg_types)
            __paal_dataclass__object_setattr__(self, 'arg_kinds', arg_kinds)
            __paal_dataclass__object_setattr__(self, 'arg_names', arg_names)
            __paal_dataclass__object_setattr__(self, 'ret_type', ret_type)
            __paal_dataclass__object_setattr__(self, 'fallback', fallback)
            __paal_dataclass__object_setattr__(self, 'variables', variables)
            __paal_dataclass__object_setattr__(self, 'is_ellipsis_args', is_ellipsis_args)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'arg_types',
                'arg_kinds',
                'arg_names',
                'ret_type',
                'fallback',
                'variables',
                'is_ellipsis_args',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='b8d7b2e4d048ecbbad0b4cdc011780811537b416',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'args', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('_mro', False, F"
            "alse, None, False, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none'"
            ",), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'Instance'),
    ),
)
def _process_dataclass__b8d7b2e4d048ecbbad0b4cdc011780811537b416():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___mro__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__args__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'type', 'args', '_mro'))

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
            type,
            args=__paal_dataclass__init__default__args__,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'type', type)
            __paal_dataclass__object_setattr__(self, 'args', args)
            __paal_dataclass__object_setattr__(self, '_mro', __paal_dataclass__init__default___mro__)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'args',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='6f47a3858ffb03739d328bca8ea18924fb58ab5e',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('value', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('fallback', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'LiteralType'),
    ),
)
def _process_dataclass__6f47a3858ffb03739d328bca8ea18924fb58ab5e():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'value', 'fallback'))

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
            value,
            fallback,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'value', value)
            __paal_dataclass__object_setattr__(self, 'fallback', fallback)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'fallback',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='fd6fbb2868901f37a2b2bfaa65a7a51b2a340046',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('id', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('upper_bound', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('default', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False), (('runtime_object', True, True, None, True, Tr"
            "ue, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'ParamSpecType'),
    ),
)
def _process_dataclass__fd6fbb2868901f37a2b2bfaa65a7a51b2a340046():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__runtime_object__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object'))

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
            name,
            fullname,
            id,
            upper_bound,
            default,
            *,
            runtime_object=__paal_dataclass__init__default__runtime_object__,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'fullname', fullname)
            __paal_dataclass__object_setattr__(self, 'id', id)
            __paal_dataclass__object_setattr__(self, 'upper_bound', upper_bound)
            __paal_dataclass__object_setattr__(self, 'default', default)
            __paal_dataclass__object_setattr__(self, 'runtime_object', runtime_object)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'fullname',
                'id',
                'upper_bound',
                'default',
                'runtime_object',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='ffef0d778459e0a23701c61812d90676121b8423',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, False, False, None, False, False, F"
            "alse, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'va"
            "lue', False),), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (F"
            "alse,), (None,)))"
        ),
        (
            "(((False, False, False, False, False, True, False, False, True, False, False, False, None, False, False, F"
            "alse, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'va"
            "lue', False),), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (T"
            "rue,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'ProperType'),
        ('paal.utils.reflect.types', 'Type'),
    ),
)
def _process_dataclass__ffef0d778459e0a23701c61812d90676121b8423():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key',))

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

    return _process_dataclass


@_register(
    installer_sha1='9bb6ce311f93188ab4028fc67fc872f9894e9ebb',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('items', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('partial_fallback', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fa"
            "lse), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TupleType'),
    ),
)
def _process_dataclass__9bb6ce311f93188ab4028fc67fc872f9894e9ebb():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'items', 'partial_fallback'))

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
            items,
            partial_fallback,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'items', items)
            __paal_dataclass__object_setattr__(self, 'partial_fallback', partial_fallback)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'items',
                'partial_fallback',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='00371a8ac0175b1b5c3213bfc33fb3798f577e51',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('alias', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('args', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,"
            "), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeAliasType'),
    ),
)
def _process_dataclass__00371a8ac0175b1b5c3213bfc33fb3798f577e51():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__args__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'alias', 'args'))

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
            alias,
            args=__paal_dataclass__init__default__args__,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'alias', alias)
            __paal_dataclass__object_setattr__(self, 'args', args)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'alias',
                'args',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='14b8c0bfcd820a7c84302c37c1a0c48ff6e5eea1',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('item', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), F"
            "alse), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeType'),
    ),
)
def _process_dataclass__14b8c0bfcd820a7c84302c37c1a0c48ff6e5eea1():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'item'))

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
            item,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'item', item)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'item',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='b2e35b110024ce2e913cce3842d617d5b6e59f0c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('raw_id', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('namespace', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (True,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeVarId'),
    ),
)
def _process_dataclass__b2e35b110024ce2e913cce3842d617d5b6e59f0c():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__namespace__ = __paal_dataclass__spec__.fields[1].default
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
                    self.raw_id == other.raw_id and
                    self.namespace == other.namespace
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('raw_id', 'namespace'))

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
                self.raw_id,
                self.namespace,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            raw_id,
            namespace=__paal_dataclass__init__default__namespace__,
        ):
            __paal_dataclass__object_setattr__(self, 'raw_id', raw_id)
            __paal_dataclass__object_setattr__(self, 'namespace', namespace)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'raw_id',
                'namespace',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='0d28d7d9070bdef8a4dd0ab3950a12b6e3646cba',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, False, False, None, False, False, F"
            "alse, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'va"
            "lue', False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('id', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('upper_bound', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('default', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('runtime_object', True, True, None, True, "
            "True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), "
            "((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeVarLikeType'),
    ),
)
def _process_dataclass__0d28d7d9070bdef8a4dd0ab3950a12b6e3646cba():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object'))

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

    return _process_dataclass


@_register(
    installer_sha1='9e909bd0f646ca88582d974419123396315f5108',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('id', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('upper_bound', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('default', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False), (('runtime_object', True, True, None, True, Tr"
            "ue, None, False, None), 'instance', 'value', False), (('tuple_fallback', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeVarTupleType'),
    ),
)
def _process_dataclass__9e909bd0f646ca88582d974419123396315f5108():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__runtime_object__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object', 'tuple_fallback'))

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
            name,
            fullname,
            id,
            upper_bound,
            default,
            tuple_fallback,
            *,
            runtime_object=__paal_dataclass__init__default__runtime_object__,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'fullname', fullname)
            __paal_dataclass__object_setattr__(self, 'id', id)
            __paal_dataclass__object_setattr__(self, 'upper_bound', upper_bound)
            __paal_dataclass__object_setattr__(self, 'default', default)
            __paal_dataclass__object_setattr__(self, 'runtime_object', runtime_object)
            __paal_dataclass__object_setattr__(self, 'tuple_fallback', tuple_fallback)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'fullname',
                'id',
                'upper_bound',
                'default',
                'runtime_object',
                'tuple_fallback',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='3a143c4c3a9351f4ed1749ec62daf691b7c562ee',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('id', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('upper_bound', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('default', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False), (('runtime_object', True, True, None, True, Tr"
            "ue, None, False, None), 'instance', 'value', False), (('values', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'value', False), (('variance', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), "
            "(False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeVarType'),
    ),
)
def _process_dataclass__3a143c4c3a9351f4ed1749ec62daf691b7c562ee():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__runtime_object__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__values__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__variance__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object', 'values', 'variance'))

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
            name,
            fullname,
            id,
            upper_bound,
            default,
            values=__paal_dataclass__init__default__values__,
            variance=__paal_dataclass__init__default__variance__,
            *,
            runtime_object=__paal_dataclass__init__default__runtime_object__,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'fullname', fullname)
            __paal_dataclass__object_setattr__(self, 'id', id)
            __paal_dataclass__object_setattr__(self, 'upper_bound', upper_bound)
            __paal_dataclass__object_setattr__(self, 'default', default)
            __paal_dataclass__object_setattr__(self, 'runtime_object', runtime_object)
            __paal_dataclass__object_setattr__(self, 'values', values)
            __paal_dataclass__object_setattr__(self, 'variance', variance)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'fullname',
                'id',
                'upper_bound',
                'default',
                'runtime_object',
                'values',
                'variance',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='fb478ff74df31e712a603fb434ab70fd6cef42b7',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'args', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('runtime_object'"
            ", True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ("
            "'none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'UnboundType'),
    ),
)
def _process_dataclass__fb478ff74df31e712a603fb434ab70fd6cef42b7():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__args__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__runtime_object__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'name', 'args', 'runtime_object'))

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
            name,
            args=__paal_dataclass__init__default__args__,
            *,
            runtime_object=__paal_dataclass__init__default__runtime_object__,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'args', args)
            __paal_dataclass__object_setattr__(self, 'runtime_object', runtime_object)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'args',
                'runtime_object',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='79924f13898d1179ac5bb510b7f2be4abc2867b6',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('items', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), "
            "False), ((False,), (), ('none',), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'UnionType'),
    ),
)
def _process_dataclass__79924f13898d1179ac5bb510b7f2be4abc2867b6():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'items'))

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
            items,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'items', items)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'items',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='be7ddd9f22395a9e8fe0e09bc5b00839d0feec0e',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('type', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), F"
            "alse), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'UnpackType'),
    ),
)
def _process_dataclass__be7ddd9f22395a9e8fe0e09bc5b00839d0feec0e():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___type_key__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('_type_key', 'type'))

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
            type,
        ):
            __paal_dataclass__object_setattr__(self, '_type_key', __paal_dataclass__init__default___type_key__)
            __paal_dataclass__object_setattr__(self, 'type', type)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
            ),
            return_type=None,
        )

    return _process_dataclass
