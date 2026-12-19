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


IMPLEMENTATION_KEY = '3c353bb132fd208b512f651cc4977cd6e4e460dc00e4caf6dc1da471b91527d9'


@_register(
    installer_sha1='2b90501a7cba2c177506943cb256d26603e3e65c',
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
def _process_dataclass__2b90501a7cba2c177506943cb256d26603e3e65c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__arity__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__mro_tail__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__specs__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__variances__ = __dc_gen__spec__.fields[3].default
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
                    self.type == other.type and
                    self.fullname == other.fullname and
                    self.arity == other.arity and
                    self.variances == other.variances and
                    self.specs == other.specs and
                    self.mro_tail == other.mro_tail
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('type', 'fullname', 'arity', 'variances', 'specs', 'mro_tail'))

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
                self.type,
                self.fullname,
                self.arity,
                self.variances,
                self.specs,
                self.mro_tail,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            type,
            fullname,
            *,
            arity=__dc_gen__init__default__arity__,
            variances=__dc_gen__init__default__variances__,
            specs=__dc_gen__init__default__specs__,
            mro_tail=__dc_gen__init__default__mro_tail__,
        ):
            __dc_gen__object_setattr__(self, 'type', type)
            __dc_gen__object_setattr__(self, 'fullname', fullname)
            __dc_gen__object_setattr__(self, 'arity', arity)
            __dc_gen__object_setattr__(self, 'variances', variances)
            __dc_gen__object_setattr__(self, 'specs', specs)
            __dc_gen__object_setattr__(self, 'mro_tail', mro_tail)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='31fa37b49f02ecc23452dc735ba15e03208d025c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('knowns', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('by_type', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), ("
            "('by_fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('ful"
            "lnames_by_type', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('ty"
            "pes_by_fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.known', '_KnownRegistry'),
    ),
)
def _process_dataclass__31fa37b49f02ecc23452dc735ba15e03208d025c():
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
                    self.knowns == other.knowns and
                    self.by_type == other.by_type and
                    self.by_fullname == other.by_fullname and
                    self.fullnames_by_type == other.fullnames_by_type and
                    self.types_by_fullname == other.types_by_fullname
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('knowns', 'by_type', 'by_fullname', 'fullnames_by_type', 'types_by_fullname'))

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
                self.knowns,
                self.by_type,
                self.by_fullname,
                self.fullnames_by_type,
                self.types_by_fullname,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            knowns,
            by_type,
            by_fullname,
            fullnames_by_type,
            types_by_fullname,
        ):
            __dc_gen__object_setattr__(self, 'knowns', knowns)
            __dc_gen__object_setattr__(self, 'by_type', by_type)
            __dc_gen__object_setattr__(self, 'by_fullname', by_fullname)
            __dc_gen__object_setattr__(self, 'fullnames_by_type', fullnames_by_type)
            __dc_gen__object_setattr__(self, 'types_by_fullname', types_by_fullname)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.knowns)) is not None:
                parts.append(f"knowns={s}")
            if (s := __dc_gen__short_repr__(self.by_type)) is not None:
                parts.append(f"by_type={s}")
            if (s := __dc_gen__short_repr__(self.by_fullname)) is not None:
                parts.append(f"by_fullname={s}")
            if (s := __dc_gen__short_repr__(self.fullnames_by_type)) is not None:
                parts.append(f"fullnames_by_type={s}")
            if (s := __dc_gen__short_repr__(self.types_by_fullname)) is not None:
                parts.append(f"types_by_fullname={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='01d266e7edfd9b0ec856e594ac74bce7bb84f815',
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
def _process_dataclass__01d266e7edfd9b0ec856e594ac74bce7bb84f815():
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
                    self.obj == other.obj and
                    self.name == other.name and
                    self.resolve == other.resolve
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('obj', 'name', 'resolve'))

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
                self.obj,
                self.name,
                self.resolve,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            obj,
            name,
            resolve,
        ):
            __dc_gen__object_setattr__(self, 'obj', obj)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'resolve', resolve)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"obj={self.obj!r}, "
                f"name={self.name!r}, "
                f"resolve={self.resolve!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8d0c1c7039eb935c146ec8b82ac78505eed24a5e',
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
def _process_dataclass__8d0c1c7039eb935c146ec8b82ac78505eed24a5e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'item', 'metadata'))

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

        def __init__(
            self,
            item,
            metadata,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'item', item)
            __dc_gen__object_setattr__(self, 'metadata', metadata)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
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
    installer_sha1='0400c532d1a4ef61c15be8934088e96f06955ea5',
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
def _process_dataclass__0400c532d1a4ef61c15be8934088e96f06955ea5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key',))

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

        def __init__(self):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='f23a77181b4cfba3c918bab07d87c8aa013d3f91',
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
def _process_dataclass__f23a77181b4cfba3c918bab07d87c8aa013d3f91():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__is_ellipsis_args__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__variables__ = __dc_gen__spec__.fields[6].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'arg_types', 'arg_kinds', 'arg_names', 'ret_type', 'fallback', 'variables', 'is_ellipsis_args'))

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

        def __init__(
            self,
            arg_types,
            arg_kinds,
            arg_names,
            ret_type,
            fallback,
            *,
            variables=__dc_gen__init__default__variables__,
            is_ellipsis_args=__dc_gen__init__default__is_ellipsis_args__,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'arg_types', arg_types)
            __dc_gen__object_setattr__(self, 'arg_kinds', arg_kinds)
            __dc_gen__object_setattr__(self, 'arg_names', arg_names)
            __dc_gen__object_setattr__(self, 'ret_type', ret_type)
            __dc_gen__object_setattr__(self, 'fallback', fallback)
            __dc_gen__object_setattr__(self, 'variables', variables)
            __dc_gen__object_setattr__(self, 'is_ellipsis_args', is_ellipsis_args)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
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
    installer_sha1='5d01964ecd7d6efb7bfd6ed903eb8532f3e08a57',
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
def _process_dataclass__5d01964ecd7d6efb7bfd6ed903eb8532f3e08a57():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___mro__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__args__ = __dc_gen__spec__.fields[2].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'type', 'args', '_mro'))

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

        def __init__(
            self,
            type,
            args=__dc_gen__init__default__args__,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'type', type)
            __dc_gen__object_setattr__(self, 'args', args)
            __dc_gen__object_setattr__(self, '_mro', __dc_gen__init__default___mro__)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='7fb95fdb304405c84041899cedd0e2ebf76e868f',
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
def _process_dataclass__7fb95fdb304405c84041899cedd0e2ebf76e868f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'value', 'fallback'))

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

        def __init__(
            self,
            value,
            fallback,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'fallback', fallback)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='32ef5b96002e74a860f0b211de23771e36905107',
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
def _process_dataclass__32ef5b96002e74a860f0b211de23771e36905107():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__runtime_object__ = __dc_gen__spec__.fields[6].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object'))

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

        def __init__(
            self,
            name,
            fullname,
            id,
            upper_bound,
            default,
            *,
            runtime_object=__dc_gen__init__default__runtime_object__,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'fullname', fullname)
            __dc_gen__object_setattr__(self, 'id', id)
            __dc_gen__object_setattr__(self, 'upper_bound', upper_bound)
            __dc_gen__object_setattr__(self, 'default', default)
            __dc_gen__object_setattr__(self, 'runtime_object', runtime_object)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='b0c0c14508811e2cda8504ec98f6c2f3735c582f',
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
def _process_dataclass__b0c0c14508811e2cda8504ec98f6c2f3735c582f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key',))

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

    return _process_dataclass


@_register(
    installer_sha1='47e04ad33a3e17143fe24dd81048f7a7524407ad',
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
def _process_dataclass__47e04ad33a3e17143fe24dd81048f7a7524407ad():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'items', 'partial_fallback'))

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

        def __init__(
            self,
            items,
            partial_fallback,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'items', items)
            __dc_gen__object_setattr__(self, 'partial_fallback', partial_fallback)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='c7a1347659e6c6c9b1c747f7fbc71f6e21d8e541',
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
def _process_dataclass__c7a1347659e6c6c9b1c747f7fbc71f6e21d8e541():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__args__ = __dc_gen__spec__.fields[2].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'alias', 'args'))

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

        def __init__(
            self,
            alias,
            args=__dc_gen__init__default__args__,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'alias', alias)
            __dc_gen__object_setattr__(self, 'args', args)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='1da94badf8fb88e674ac374630b13a590f59ad17',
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
def _process_dataclass__1da94badf8fb88e674ac374630b13a590f59ad17():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'item'))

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

        def __init__(
            self,
            item,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'item', item)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='ca6d14cfa2d62b49fa429961945ae30756a8c126',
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
def _process_dataclass__ca6d14cfa2d62b49fa429961945ae30756a8c126():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__namespace__ = __dc_gen__spec__.fields[1].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('raw_id', 'namespace'))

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
                self.raw_id,
                self.namespace,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            raw_id,
            namespace=__dc_gen__init__default__namespace__,
        ):
            __dc_gen__object_setattr__(self, 'raw_id', raw_id)
            __dc_gen__object_setattr__(self, 'namespace', namespace)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='aa8220577d14807b247cef8593899ae036087f85',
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
def _process_dataclass__aa8220577d14807b247cef8593899ae036087f85():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object'))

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

    return _process_dataclass


@_register(
    installer_sha1='9c9acdfcb9c97eaf958950aa67d09bef0104742f',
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
def _process_dataclass__9c9acdfcb9c97eaf958950aa67d09bef0104742f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__runtime_object__ = __dc_gen__spec__.fields[6].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object', 'tuple_fallback'))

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

        def __init__(
            self,
            name,
            fullname,
            id,
            upper_bound,
            default,
            tuple_fallback,
            *,
            runtime_object=__dc_gen__init__default__runtime_object__,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'fullname', fullname)
            __dc_gen__object_setattr__(self, 'id', id)
            __dc_gen__object_setattr__(self, 'upper_bound', upper_bound)
            __dc_gen__object_setattr__(self, 'default', default)
            __dc_gen__object_setattr__(self, 'runtime_object', runtime_object)
            __dc_gen__object_setattr__(self, 'tuple_fallback', tuple_fallback)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='e13dfd1f59a0b6ba58d4cb62c5585d5e033192cd',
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
def _process_dataclass__e13dfd1f59a0b6ba58d4cb62c5585d5e033192cd():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__runtime_object__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__values__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__variance__ = __dc_gen__spec__.fields[8].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object', 'values', 'variance'))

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

        def __init__(
            self,
            name,
            fullname,
            id,
            upper_bound,
            default,
            values=__dc_gen__init__default__values__,
            variance=__dc_gen__init__default__variance__,
            *,
            runtime_object=__dc_gen__init__default__runtime_object__,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'fullname', fullname)
            __dc_gen__object_setattr__(self, 'id', id)
            __dc_gen__object_setattr__(self, 'upper_bound', upper_bound)
            __dc_gen__object_setattr__(self, 'default', default)
            __dc_gen__object_setattr__(self, 'runtime_object', runtime_object)
            __dc_gen__object_setattr__(self, 'values', values)
            __dc_gen__object_setattr__(self, 'variance', variance)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='e1fbad8f98385fa267024dd1c3db72f57cb3b667',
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
def _process_dataclass__e1fbad8f98385fa267024dd1c3db72f57cb3b667():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__args__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__runtime_object__ = __dc_gen__spec__.fields[3].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'name', 'args', 'runtime_object'))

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

        def __init__(
            self,
            name,
            args=__dc_gen__init__default__args__,
            *,
            runtime_object=__dc_gen__init__default__runtime_object__,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'args', args)
            __dc_gen__object_setattr__(self, 'runtime_object', runtime_object)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='a83b85a5d9085fedf3bf0ce0515413ea66359d31',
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
def _process_dataclass__a83b85a5d9085fedf3bf0ce0515413ea66359d31():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'items'))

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

        def __init__(
            self,
            items,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'items', items)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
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
    installer_sha1='e301dee849786602fd545eb919168f258c65acf5',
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
def _process_dataclass__e301dee849786602fd545eb919168f258c65acf5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', 'type'))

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

        def __init__(
            self,
            type,
        ):
            __dc_gen__object_setattr__(self, '_type_key', __dc_gen__init__default___type_key__)
            __dc_gen__object_setattr__(self, 'type', type)

        __dc_gen__set_cls_attr__(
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
