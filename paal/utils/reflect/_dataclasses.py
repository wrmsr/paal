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
    installer_sha1='b2e35b110024ce2e913cce3842d617d5b6e59f0c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('raw_id', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('namespace', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fals"
            "e), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (True,), (None,)))"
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
