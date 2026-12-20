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
    installer_sha1='e7398132f4e522a3a84482787b42d88b6763560e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('alpha', True, True, None, True, True, None, False, None), 'instance', 'value', False),"
            " (('structural', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('exclude"
            "_annotated_metadata', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('di"
            "scard_alias_identity', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('d"
            "iscard_newtype_identity', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('discard_forward_ref_identity', True, True, None, True, True, None, False, None), 'instance', 'value', Fa"
            "lse)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (N"
            "one,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.keys', 'TypeKeyPolicy'),
    ),
)
def _process_dataclass__e7398132f4e522a3a84482787b42d88b6763560e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__alpha__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__discard_alias_identity__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__discard_forward_ref_identity__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__discard_newtype_identity__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__exclude_annotated_metadata__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__structural__ = __dc_gen__spec__.fields[1].default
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
                    self.alpha == other.alpha and
                    self.structural == other.structural and
                    self.exclude_annotated_metadata == other.exclude_annotated_metadata and
                    self.discard_alias_identity == other.discard_alias_identity and
                    self.discard_newtype_identity == other.discard_newtype_identity and
                    self.discard_forward_ref_identity == other.discard_forward_ref_identity
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('alpha', 'structural', 'exclude_annotated_metadata', 'discard_alias_identity', 'discard_newtype_identity', 'discard_forward_ref_identity'))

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
                self.alpha,
                self.structural,
                self.exclude_annotated_metadata,
                self.discard_alias_identity,
                self.discard_newtype_identity,
                self.discard_forward_ref_identity,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            alpha=__dc_gen__init__default__alpha__,
            structural=__dc_gen__init__default__structural__,
            exclude_annotated_metadata=__dc_gen__init__default__exclude_annotated_metadata__,
            discard_alias_identity=__dc_gen__init__default__discard_alias_identity__,
            discard_newtype_identity=__dc_gen__init__default__discard_newtype_identity__,
            discard_forward_ref_identity=__dc_gen__init__default__discard_forward_ref_identity__,
        ):
            __dc_gen__object_setattr__(self, 'alpha', alpha)
            __dc_gen__object_setattr__(self, 'structural', structural)
            __dc_gen__object_setattr__(self, 'exclude_annotated_metadata', exclude_annotated_metadata)
            __dc_gen__object_setattr__(self, 'discard_alias_identity', discard_alias_identity)
            __dc_gen__object_setattr__(self, 'discard_newtype_identity', discard_newtype_identity)
            __dc_gen__object_setattr__(self, 'discard_forward_ref_identity', discard_forward_ref_identity)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'alpha',
                'structural',
                'exclude_annotated_metadata',
                'discard_alias_identity',
                'discard_newtype_identity',
                'discard_forward_ref_identity',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"alpha={self.alpha!r}, "
                f"structural={self.structural!r}, "
                f"exclude_annotated_metadata={self.exclude_annotated_metadata!r}, "
                f"discard_alias_identity={self.discard_alias_identity!r}, "
                f"discard_newtype_identity={self.discard_newtype_identity!r}, "
                f"discard_forward_ref_identity={self.discard_forward_ref_identity!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2b90501a7cba2c177506943cb256d26603e3e65c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('type', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ari"
            "ty', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('variances', True, T"
            "rue, None, True, True, None, False, None), 'instance', 'value', False), (('specs', True, True, None, True,"
            " True, None, False, None), 'instance', 'value', False), (('mro_tail', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,), (None,)))"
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
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('knowns', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('by_type', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), ("
            "('by_fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('ful"
            "lnames_by_type', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('ty"
            "pes_by_fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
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
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('obj', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('resolve'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ()"
            ", ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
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
    installer_sha1='d65cd05144a1af8bc0ea0c10283dab3f226911dc',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('item', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('m"
            "etadata', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('none',), (False, True), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'AnnotatedType'),
    ),
)
def _process_dataclass__d65cd05144a1af8bc0ea0c10283dab3f226911dc():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'item', 'metadata'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='07a54ab2dc1b9827409b54406fd83bceb7a7f033',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'AnyType'),
        ('paal.utils.reflect.types', 'NoneType'),
        ('paal.utils.reflect.types', 'UninhabitedType'),
    ),
)
def _process_dataclass__07a54ab2dc1b9827409b54406fd83bceb7a7f033():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)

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
    installer_sha1='ce12eb16ad4bf5f920ae98f4eecd844b9de1b325',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('arg_types', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('arg_kinds', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('arg_n"
            "ames', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ret_type', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fallback', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('variables', True, True, None, True"
            ", True, None, False, None), 'instance', 'value', False), (('is_ellipsis_args', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, True), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'CallableType'),
    ),
)
def _process_dataclass__ce12eb16ad4bf5f920ae98f4eecd844b9de1b325():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__is_ellipsis_args__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__variables__ = __dc_gen__spec__.fields[7].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'arg_types', 'arg_kinds', 'arg_names', 'ret_type', 'fallback', 'variables', 'is_ellipsis_args'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='6ecbcff1883407db9d934f96d4c96f8a282f2920',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('a"
            "rgs', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('_mro', False, Fal"
            "se, None, False, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',)"
            ", (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'Instance'),
    ),
)
def _process_dataclass__6ecbcff1883407db9d934f96d4c96f8a282f2920():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___mro__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__args__ = __dc_gen__spec__.fields[3].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'type', 'args', '_mro'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='305039703b96dda117121a4d507ad5a0a78cd28c',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('value', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "fallback', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fa"
            "lse,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'LiteralType'),
    ),
)
def _process_dataclass__305039703b96dda117121a4d507ad5a0a78cd28c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'value', 'fallback'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='6a1b11b8be77faee960765b2adf8c33950e28598',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('f"
            "ullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('id', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('upper_bound', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('default', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False), (('runtime_object', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'ParamSpecType'),
    ),
)
def _process_dataclass__6a1b11b8be77faee960765b2adf8c33950e28598():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__runtime_object__ = __dc_gen__spec__.fields[7].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='a22b53767bb3ecb6001a1fee2f8c19e947c2484a',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, False, None, False, False, False, F"
            "alse, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'va"
            "lue', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,), (None,)))"
        ),
        (
            "(((False, False, False, False, False, True, False, False, True, False, False, None, False, False, False, F"
            "alse, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'va"
            "lue', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (True"
            ",), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'ProperType'),
        ('paal.utils.reflect.types', 'Type'),
    ),
)
def _process_dataclass__a22b53767bb3ecb6001a1fee2f8c19e947c2484a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache'))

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
    installer_sha1='07a4a1c33426effee833a8c7d961ff388cecc0f8',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('items', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "partial_fallback', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fals"
            "e), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TupleType'),
    ),
)
def _process_dataclass__07a4a1c33426effee833a8c7d961ff388cecc0f8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'items', 'partial_fallback'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='bdec47881ec493f661f4064287c2528b3e9230e3',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('alias', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "args', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,),"
            " (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeAliasType'),
    ),
)
def _process_dataclass__bdec47881ec493f661f4064287c2528b3e9230e3():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__args__ = __dc_gen__spec__.fields[3].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'alias', 'args'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='4438a12a5c013adf5ad74232b36be1619d391053',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('item', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fal"
            "se), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeType'),
    ),
)
def _process_dataclass__4438a12a5c013adf5ad74232b36be1619d391053():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'item'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('raw_id', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('namespace', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (True,), (None,), (Non"
            "e,)))"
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
    installer_sha1='8ac874c0f98e09ecb370c293e969b0ab5e298ed4',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, False, None, False, False, False, F"
            "alse, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'va"
            "lue', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'fullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('id', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('upper_bound', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('default', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False), (('runtime_object', True, True, None, True, Tr"
            "ue, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeVarLikeType'),
    ),
)
def _process_dataclass__8ac874c0f98e09ecb370c293e969b0ab5e298ed4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object'))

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
    installer_sha1='7293fad664806e21b15420ae9cbecc6966813f81',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('f"
            "ullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('id', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('upper_bound', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('default', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False), (('runtime_object', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', False), (('tuple_fallback', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), (),"
            " False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeVarTupleType'),
    ),
)
def _process_dataclass__7293fad664806e21b15420ae9cbecc6966813f81():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__runtime_object__ = __dc_gen__spec__.fields[7].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object', 'tuple_fallback'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='8ed904a06915edec8acd0311f0697a8f2e619060',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('f"
            "ullname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('id', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('upper_bound', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('default', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False), (('runtime_object', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', False), (('values', True, True, None, True, False, None, False,"
            " None), 'instance', 'value', False), (('variance', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (F"
            "alse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'TypeVarType'),
    ),
)
def _process_dataclass__8ed904a06915edec8acd0311f0697a8f2e619060():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__runtime_object__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__values__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__variance__ = __dc_gen__spec__.fields[9].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'name', 'fullname', 'id', 'upper_bound', 'default', 'runtime_object', 'values', 'variance'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='aaba5b71fab438e928cf61b662e58c2613df1a12',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('a"
            "rgs', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('runtime_object', "
            "True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('n"
            "one',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'UnboundType'),
    ),
)
def _process_dataclass__aaba5b71fab438e928cf61b662e58c2613df1a12():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__args__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__runtime_object__ = __dc_gen__spec__.fields[4].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'name', 'args', 'runtime_object'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='53fc2692f55d804b953721b85504259703edf672',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('items', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fa"
            "lse), ((False,), (), ('none',), (False, True), ((), (), False, False), (), (False,), (False,), (None,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'UnionType'),
    ),
)
def _process_dataclass__53fc2692f55d804b953721b85504259703edf672():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'items'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
    installer_sha1='29762ef2299bc4bbd18144f3a992eb020b762496',
    spec_keys=(
        (
            "(((True, False, False, False, False, True, True, False, True, False, False, None, False, False, False, Fal"
            "se, False, False), ((('_type_key', False, False, None, False, False, None, False, None), 'instance', 'valu"
            "e', False), (('_type_key_cache', False, False, None, False, False, None, False, None), 'instance', 'value'"
            ", False), (('type', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fal"
            "se), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.utils.reflect.types', 'UnpackType'),
    ),
)
def _process_dataclass__29762ef2299bc4bbd18144f3a992eb020b762496():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___type_key__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default___type_key_cache__ = __dc_gen__spec__.fields[1].default
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__object_setattr__ = __dc_gen__globals__['__dc_gen__object_setattr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('_type_key', '_type_key_cache', 'type'))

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
            __dc_gen__object_setattr__(self, '_type_key_cache', __dc_gen__init__default___type_key_cache__)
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
