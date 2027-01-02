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
    installer_sha1='dda27eb7715d6903f4c99508774c3a9ef4a07a88',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('en_sp_s', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "'short'), (('en_sp_d', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'),"
            " (('en_sp_a', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('en_ip"
            "_s', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('en_ip_o', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('en_ip_b', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', 'short'), (('en_ip_a', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('set_none',), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.cpy.framesink', '_SingleFrameFlow'),
    ),
)
def _process_dataclass__dda27eb7715d6903f4c99508774c3a9ef4a07a88():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.en_sp_s == other.en_sp_s and
                    self.en_sp_d == other.en_sp_d and
                    self.en_sp_a == other.en_sp_a and
                    self.en_ip_s == other.en_ip_s and
                    self.en_ip_o == other.en_ip_o and
                    self.en_ip_b == other.en_ip_b and
                    self.en_ip_a == other.en_ip_a
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            en_sp_s,
            en_sp_d,
            en_sp_a,
            en_ip_s,
            en_ip_o,
            en_ip_b,
            en_ip_a,
        ):
            self.en_sp_s = en_sp_s
            self.en_sp_d = en_sp_d
            self.en_sp_a = en_sp_a
            self.en_ip_s = en_ip_s
            self.en_ip_o = en_ip_o
            self.en_ip_b = en_ip_b
            self.en_ip_a = en_ip_a

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'en_sp_s',
                'en_sp_d',
                'en_sp_a',
                'en_ip_s',
                'en_ip_o',
                'en_ip_b',
                'en_ip_a',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.en_sp_s)) is not None:
                parts.append(f"en_sp_s={s}")
            if (s := __dc_gen__short_repr__(self.en_sp_d)) is not None:
                parts.append(f"en_sp_d={s}")
            if (s := __dc_gen__short_repr__(self.en_sp_a)) is not None:
                parts.append(f"en_sp_a={s}")
            if (s := __dc_gen__short_repr__(self.en_ip_s)) is not None:
                parts.append(f"en_ip_s={s}")
            if (s := __dc_gen__short_repr__(self.en_ip_o)) is not None:
                parts.append(f"en_ip_o={s}")
            if (s := __dc_gen__short_repr__(self.en_ip_b)) is not None:
                parts.append(f"en_ip_b={s}")
            if (s := __dc_gen__short_repr__(self.en_ip_a)) is not None:
                parts.append(f"en_ip_a={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='34d1b87da33e253eb78c53c1971bf0a4bf2987e3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('valid', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('ob_size_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('ob_item_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "allocated_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ob"
            "_descr_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ob_ex"
            "ports_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('descr_"
            "typecode_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('des"
            "cr_itemsize_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "sizeof_c_short', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size"
            "of_c_int', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sizeof_c_l"
            "ong', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sizeof_c_long_l"
            "ong', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sizeof_c_float'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('arrayiter_index_off"
            "set', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('arrayiter_ao_of"
            "fset', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,"
            "), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.cpy.layout', 'ArrayLayout'),
    ),
)
def _process_dataclass__34d1b87da33e253eb78c53c1971bf0a4bf2987e3():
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
                    self.valid == other.valid and
                    self.ob_size_offset == other.ob_size_offset and
                    self.ob_item_offset == other.ob_item_offset and
                    self.allocated_offset == other.allocated_offset and
                    self.ob_descr_offset == other.ob_descr_offset and
                    self.ob_exports_offset == other.ob_exports_offset and
                    self.descr_typecode_offset == other.descr_typecode_offset and
                    self.descr_itemsize_offset == other.descr_itemsize_offset and
                    self.sizeof_c_short == other.sizeof_c_short and
                    self.sizeof_c_int == other.sizeof_c_int and
                    self.sizeof_c_long == other.sizeof_c_long and
                    self.sizeof_c_long_long == other.sizeof_c_long_long and
                    self.sizeof_c_float == other.sizeof_c_float and
                    self.arrayiter_index_offset == other.arrayiter_index_offset and
                    self.arrayiter_ao_offset == other.arrayiter_ao_offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('valid', 'ob_size_offset', 'ob_item_offset', 'allocated_offset', 'ob_descr_offset', 'ob_exports_offset', 'descr_typecode_offset', 'descr_itemsize_offset', 'sizeof_c_short', 'sizeof_c_int', 'sizeof_c_long', 'sizeof_c_long_long', 'sizeof_c_float', 'arrayiter_index_offset', 'arrayiter_ao_offset'))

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
                self.valid,
                self.ob_size_offset,
                self.ob_item_offset,
                self.allocated_offset,
                self.ob_descr_offset,
                self.ob_exports_offset,
                self.descr_typecode_offset,
                self.descr_itemsize_offset,
                self.sizeof_c_short,
                self.sizeof_c_int,
                self.sizeof_c_long,
                self.sizeof_c_long_long,
                self.sizeof_c_float,
                self.arrayiter_index_offset,
                self.arrayiter_ao_offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            valid,
            ob_size_offset,
            ob_item_offset,
            allocated_offset,
            ob_descr_offset,
            ob_exports_offset,
            descr_typecode_offset,
            descr_itemsize_offset,
            sizeof_c_short,
            sizeof_c_int,
            sizeof_c_long,
            sizeof_c_long_long,
            sizeof_c_float,
            arrayiter_index_offset,
            arrayiter_ao_offset,
        ):
            __dc_gen__object_setattr__(self, 'valid', valid)
            __dc_gen__object_setattr__(self, 'ob_size_offset', ob_size_offset)
            __dc_gen__object_setattr__(self, 'ob_item_offset', ob_item_offset)
            __dc_gen__object_setattr__(self, 'allocated_offset', allocated_offset)
            __dc_gen__object_setattr__(self, 'ob_descr_offset', ob_descr_offset)
            __dc_gen__object_setattr__(self, 'ob_exports_offset', ob_exports_offset)
            __dc_gen__object_setattr__(self, 'descr_typecode_offset', descr_typecode_offset)
            __dc_gen__object_setattr__(self, 'descr_itemsize_offset', descr_itemsize_offset)
            __dc_gen__object_setattr__(self, 'sizeof_c_short', sizeof_c_short)
            __dc_gen__object_setattr__(self, 'sizeof_c_int', sizeof_c_int)
            __dc_gen__object_setattr__(self, 'sizeof_c_long', sizeof_c_long)
            __dc_gen__object_setattr__(self, 'sizeof_c_long_long', sizeof_c_long_long)
            __dc_gen__object_setattr__(self, 'sizeof_c_float', sizeof_c_float)
            __dc_gen__object_setattr__(self, 'arrayiter_index_offset', arrayiter_index_offset)
            __dc_gen__object_setattr__(self, 'arrayiter_ao_offset', arrayiter_ao_offset)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'valid',
                'ob_size_offset',
                'ob_item_offset',
                'allocated_offset',
                'ob_descr_offset',
                'ob_exports_offset',
                'descr_typecode_offset',
                'descr_itemsize_offset',
                'sizeof_c_short',
                'sizeof_c_int',
                'sizeof_c_long',
                'sizeof_c_long_long',
                'sizeof_c_float',
                'arrayiter_index_offset',
                'arrayiter_ao_offset',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"valid={self.valid!r}, "
                f"ob_size_offset={self.ob_size_offset!r}, "
                f"ob_item_offset={self.ob_item_offset!r}, "
                f"allocated_offset={self.allocated_offset!r}, "
                f"ob_descr_offset={self.ob_descr_offset!r}, "
                f"ob_exports_offset={self.ob_exports_offset!r}, "
                f"descr_typecode_offset={self.descr_typecode_offset!r}, "
                f"descr_itemsize_offset={self.descr_itemsize_offset!r}, "
                f"sizeof_c_short={self.sizeof_c_short!r}, "
                f"sizeof_c_int={self.sizeof_c_int!r}, "
                f"sizeof_c_long={self.sizeof_c_long!r}, "
                f"sizeof_c_long_long={self.sizeof_c_long_long!r}, "
                f"sizeof_c_float={self.sizeof_c_float!r}, "
                f"arrayiter_index_offset={self.arrayiter_index_offset!r}, "
                f"arrayiter_ao_offset={self.arrayiter_ao_offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e6add07d3fa367152b69badb4c2676276948ff49',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('valid', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('ob_size_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('ob_alloc_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'ob_bytes_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ob"
            "_start_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ob_ex"
            "ports_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.cpy.layout', 'ByteArrayLayout'),
    ),
)
def _process_dataclass__e6add07d3fa367152b69badb4c2676276948ff49():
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
                    self.valid == other.valid and
                    self.ob_size_offset == other.ob_size_offset and
                    self.ob_alloc_offset == other.ob_alloc_offset and
                    self.ob_bytes_offset == other.ob_bytes_offset and
                    self.ob_start_offset == other.ob_start_offset and
                    self.ob_exports_offset == other.ob_exports_offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('valid', 'ob_size_offset', 'ob_alloc_offset', 'ob_bytes_offset', 'ob_start_offset', 'ob_exports_offset'))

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
                self.valid,
                self.ob_size_offset,
                self.ob_alloc_offset,
                self.ob_bytes_offset,
                self.ob_start_offset,
                self.ob_exports_offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            valid,
            ob_size_offset,
            ob_alloc_offset,
            ob_bytes_offset,
            ob_start_offset,
            ob_exports_offset,
        ):
            __dc_gen__object_setattr__(self, 'valid', valid)
            __dc_gen__object_setattr__(self, 'ob_size_offset', ob_size_offset)
            __dc_gen__object_setattr__(self, 'ob_alloc_offset', ob_alloc_offset)
            __dc_gen__object_setattr__(self, 'ob_bytes_offset', ob_bytes_offset)
            __dc_gen__object_setattr__(self, 'ob_start_offset', ob_start_offset)
            __dc_gen__object_setattr__(self, 'ob_exports_offset', ob_exports_offset)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'valid',
                'ob_size_offset',
                'ob_alloc_offset',
                'ob_bytes_offset',
                'ob_start_offset',
                'ob_exports_offset',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"valid={self.valid!r}, "
                f"ob_size_offset={self.ob_size_offset!r}, "
                f"ob_alloc_offset={self.ob_alloc_offset!r}, "
                f"ob_bytes_offset={self.ob_bytes_offset!r}, "
                f"ob_start_offset={self.ob_start_offset!r}, "
                f"ob_exports_offset={self.ob_exports_offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='edfb5190b5bf02bc9432beec07fba60a738335d3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('valid', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('wrapper_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('cache_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('hits"
            "_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.cpy.layout', 'LruCacheLayout'),
    ),
)
def _process_dataclass__edfb5190b5bf02bc9432beec07fba60a738335d3():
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
                    self.valid == other.valid and
                    self.wrapper_type == other.wrapper_type and
                    self.cache_offset == other.cache_offset and
                    self.hits_offset == other.hits_offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('valid', 'wrapper_type', 'cache_offset', 'hits_offset'))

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
                self.valid,
                self.wrapper_type,
                self.cache_offset,
                self.hits_offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            valid,
            wrapper_type,
            cache_offset,
            hits_offset,
        ):
            __dc_gen__object_setattr__(self, 'valid', valid)
            __dc_gen__object_setattr__(self, 'wrapper_type', wrapper_type)
            __dc_gen__object_setattr__(self, 'cache_offset', cache_offset)
            __dc_gen__object_setattr__(self, 'hits_offset', hits_offset)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'valid',
                'wrapper_type',
                'cache_offset',
                'hits_offset',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"valid={self.valid!r}, "
                f"wrapper_type={self.wrapper_type!r}, "
                f"cache_offset={self.cache_offset!r}, "
                f"hits_offset={self.hits_offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='307889a77745c12606b1b2cb72774bbbbf538c57',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('ob_tid_offset', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', False), (('ob_ref_local_offset', True, True, None, True, False, None, False, None), 'instance', 'miss"
            "ing', False), (('ob_ref_shared_offset', True, True, None, True, False, None, False, None), 'instance', 'mi"
            "ssing', False), (('ob_gc_bits_offset', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', False), (('ob_type_offset', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('immortal_refcnt_local', True, True, None, True, False, None, False, None), 'instance', 'miss"
            "ing', False), (('gc_bits_deferred', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('stackref_tag_bits', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('stackref_tag_refcnt', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('stackref_null', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('stackref_error', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('stackref_size', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'stackref_int_tag', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('s"
            "tackref_int_scale', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('f"
            "rame_localsplus_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('frame_stackpointer_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('frame_instr_ptr_offset', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('frame_funcobj_offset', True, True, None, True, False, None, False, None), 'instance', 'miss"
            "ing', False), (('cell_ref_offset', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('frame_frame_obj_offset', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', False), (('codeunit_size', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('tstate_eval_breaker_offset', True, True, None, True, False, None, False, None), 'instance', '"
            "missing', False), (('eval_events_mask', True, True, None, True, False, None, False, None), 'instance', 'mi"
            "ssing', False), (('heaptype_cached_keys_offset', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', False), (('dictkeys_version_offset', True, True, None, True, False, None, False, None), '"
            "instance', 'missing', False), (('frame_globals_offset', True, True, None, True, False, None, False, None),"
            " 'instance', 'missing', False), (('frame_builtins_offset', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'missing', False), (('dict_keys_offset', True, True, None, True, False, None, False, None)"
            ", 'instance', 'missing', False), (('dict_type_addr', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'missing', False), (('frozendict_type_addr', True, True, None, True, False, None, False, None), "
            "'instance', 'missing', False), (('lazy_import_type_addr', True, True, None, True, False, None, False, None"
            "), 'instance', 'missing', False), (('sentinel_type_addr', True, True, None, True, False, None, False, None"
            "), 'instance', 'missing', False), (('bytes_type_addr', True, True, None, True, False, None, False, None), "
            "'instance', 'missing', False), (('bytearray_type_addr', True, True, None, True, False, None, False, None),"
            " 'instance', 'missing', False), (('dict_used_offset', True, True, None, True, False, None, False, None), '"
            "instance', 'missing', False), (('set_used_offset', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'missing', False), (('gc_bits_shared', True, True, None, True, False, None, False, None), 'instanc"
            "e', 'missing', False), (('function_type_addr', True, True, None, True, False, None, False, None), 'instanc"
            "e', 'missing', False), (('weakref_type_addr', True, True, None, True, False, None, False, None), 'instance"
            "', 'missing', False), (('builtin_function_type_addr', True, True, None, True, False, None, False, None), '"
            "instance', 'missing', False), (('function_defaults_offset', True, True, None, True, False, None, False, No"
            "ne), 'instance', 'missing', False), (('function_kwdefaults_offset', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'missing', False), (('function_closure_offset', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', False), (('method_type_addr', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', False), (('method_func_offset', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', False), (('method_self_offset', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', False), (('method_descr_type_addr', True, True, None, True, False, "
            "None, False, None), 'instance', 'missing', False), (('cmethod_type_addr', True, True, None, True, False, N"
            "one, False, None), 'instance', 'missing', False), (('cmethod_class_offset', True, True, None, True, False,"
            " None, False, None), 'instance', 'missing', False), (('cfunction_ml_offset', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('cfunction_self_offset', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'missing', False), (('method_descr_method_offset', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('method_descr_type_offset', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', False), (('methoddef_meth_offset', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('methoddef_flags_offset', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('tstate_c_stack_soft_limit_"
            "offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('meth_o', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('meth_noargs', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('meth_fastcall', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('meth_keywords', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('meth_method', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'missing', False), (('function_code_offset', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', False), (('function_globals_offset', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('function_builtins_offset', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('function_version_offset', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('code_monitoring_offset', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('code_instrumentation_versi"
            "on_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('monitorin"
            "g_local_tools_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('monitoring_local_size', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('tstate_interp_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('interp_monitoring_tool_names_offset', True, True, None, True, False, None, False, None), 'instance'"
            ", 'missing', False), (('own_monitors_addr', True, True, None, True, False, None, False, None), 'instance',"
            " 'missing', False), (('type_type_addr', True, True, None, True, False, None, False, None), 'instance', 'mi"
            "ssing', False), (('super_type_addr', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', False), (('module_type_addr', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('module_dict_offset', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('listiter_type_addr', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('tupleiter_type_addr', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('rangeiter_type_addr', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', False), (('seqiter_index_offset', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', False), (('seqiter_seq_offset', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', False), (('tupleiter_index_offset', True, True, None, True, False, None, False, None), 'instance', "
            "'missing', False), (('tupleiter_seq_offset', True, True, None, True, False, None, False, None), 'instance'"
            ", 'missing', False), (('rangeiter_start_offset', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', False), (('rangeiter_step_offset', True, True, None, True, False, None, False, None), 'in"
            "stance', 'missing', False), (('rangeiter_len_offset', True, True, None, True, False, None, False, None), '"
            "instance', 'missing', False), (('var_size_offset', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'missing', False), (('list_items_offset', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'missing', False), (('tuple_items_offset', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'missing', False), (('tuple_type_addr', True, True, None, True, False, None, False, None), 'instanc"
            "e', 'missing', False), (('bool_type_addr', True, True, None, True, False, None, False, None), 'instance', "
            "'missing', False), (('none_type_addr', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', False), (('unicode_type_addr', True, True, None, True, False, None, False, None), 'instance', 'miss"
            "ing', False), (('list_type_addr', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('tp_richcompare_offset', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', False), (('object_richcompare_addr', True, True, None, True, False, None, False, None), 'instance', '"
            "missing', False), (('unicode_length_offset', True, True, None, True, False, None, False, None), 'instance'"
            ", 'missing', False), (('unicode_state_offset', True, True, None, True, False, None, False, None), 'instanc"
            "e', 'missing', False), (('unicode_compact_ascii_mask', True, True, None, True, False, None, False, None), "
            "'instance', 'missing', False), (('unicode_compact_ascii_value', True, True, None, True, False, None, False"
            ", None), 'instance', 'missing', False), (('ascii_object_size', True, True, None, True, False, None, False,"
            " None), 'instance', 'missing', False), (('ascii_strings_addr', True, True, None, True, False, None, False,"
            " None), 'instance', 'missing', False), (('ascii_strings_stride', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'missing', False), (('long_sign_mask', True, True, None, True, False, None, False, N"
            "one), 'instance', 'missing', False), (('long_sign_zero', True, True, None, True, False, None, False, None)"
            ", 'instance', 'missing', False), (('small_int_zero_addr', True, True, None, True, False, None, False, None"
            "), 'instance', 'missing', False), (('small_int_stride', True, True, None, True, False, None, False, None),"
            " 'instance', 'missing', False), (('small_int_neg_count', True, True, None, True, False, None, False, None)"
            ", 'instance', 'missing', False), (('small_int_pos_count', True, True, None, True, False, None, False, None"
            "), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False)"
            ", (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.cpy.layout', 'ObjectLayout'),
    ),
)
def _process_dataclass__307889a77745c12606b1b2cb72774bbbbf538c57():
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
                    self.ob_tid_offset == other.ob_tid_offset and
                    self.ob_ref_local_offset == other.ob_ref_local_offset and
                    self.ob_ref_shared_offset == other.ob_ref_shared_offset and
                    self.ob_gc_bits_offset == other.ob_gc_bits_offset and
                    self.ob_type_offset == other.ob_type_offset and
                    self.immortal_refcnt_local == other.immortal_refcnt_local and
                    self.gc_bits_deferred == other.gc_bits_deferred and
                    self.stackref_tag_bits == other.stackref_tag_bits and
                    self.stackref_tag_refcnt == other.stackref_tag_refcnt and
                    self.stackref_null == other.stackref_null and
                    self.stackref_error == other.stackref_error and
                    self.stackref_size == other.stackref_size and
                    self.stackref_int_tag == other.stackref_int_tag and
                    self.stackref_int_scale == other.stackref_int_scale and
                    self.frame_localsplus_offset == other.frame_localsplus_offset and
                    self.frame_stackpointer_offset == other.frame_stackpointer_offset and
                    self.frame_instr_ptr_offset == other.frame_instr_ptr_offset and
                    self.frame_funcobj_offset == other.frame_funcobj_offset and
                    self.cell_ref_offset == other.cell_ref_offset and
                    self.frame_frame_obj_offset == other.frame_frame_obj_offset and
                    self.codeunit_size == other.codeunit_size and
                    self.tstate_eval_breaker_offset == other.tstate_eval_breaker_offset and
                    self.eval_events_mask == other.eval_events_mask and
                    self.heaptype_cached_keys_offset == other.heaptype_cached_keys_offset and
                    self.dictkeys_version_offset == other.dictkeys_version_offset and
                    self.frame_globals_offset == other.frame_globals_offset and
                    self.frame_builtins_offset == other.frame_builtins_offset and
                    self.dict_keys_offset == other.dict_keys_offset and
                    self.dict_type_addr == other.dict_type_addr and
                    self.frozendict_type_addr == other.frozendict_type_addr and
                    self.lazy_import_type_addr == other.lazy_import_type_addr and
                    self.sentinel_type_addr == other.sentinel_type_addr and
                    self.bytes_type_addr == other.bytes_type_addr and
                    self.bytearray_type_addr == other.bytearray_type_addr and
                    self.dict_used_offset == other.dict_used_offset and
                    self.set_used_offset == other.set_used_offset and
                    self.gc_bits_shared == other.gc_bits_shared and
                    self.function_type_addr == other.function_type_addr and
                    self.weakref_type_addr == other.weakref_type_addr and
                    self.builtin_function_type_addr == other.builtin_function_type_addr and
                    self.function_defaults_offset == other.function_defaults_offset and
                    self.function_kwdefaults_offset == other.function_kwdefaults_offset and
                    self.function_closure_offset == other.function_closure_offset and
                    self.method_type_addr == other.method_type_addr and
                    self.method_func_offset == other.method_func_offset and
                    self.method_self_offset == other.method_self_offset and
                    self.method_descr_type_addr == other.method_descr_type_addr and
                    self.cmethod_type_addr == other.cmethod_type_addr and
                    self.cmethod_class_offset == other.cmethod_class_offset and
                    self.cfunction_ml_offset == other.cfunction_ml_offset and
                    self.cfunction_self_offset == other.cfunction_self_offset and
                    self.method_descr_method_offset == other.method_descr_method_offset and
                    self.method_descr_type_offset == other.method_descr_type_offset and
                    self.methoddef_meth_offset == other.methoddef_meth_offset and
                    self.methoddef_flags_offset == other.methoddef_flags_offset and
                    self.tstate_c_stack_soft_limit_offset == other.tstate_c_stack_soft_limit_offset and
                    self.meth_o == other.meth_o and
                    self.meth_noargs == other.meth_noargs and
                    self.meth_fastcall == other.meth_fastcall and
                    self.meth_keywords == other.meth_keywords and
                    self.meth_method == other.meth_method and
                    self.function_code_offset == other.function_code_offset and
                    self.function_globals_offset == other.function_globals_offset and
                    self.function_builtins_offset == other.function_builtins_offset and
                    self.function_version_offset == other.function_version_offset and
                    self.code_monitoring_offset == other.code_monitoring_offset and
                    self.code_instrumentation_version_offset == other.code_instrumentation_version_offset and
                    self.monitoring_local_tools_offset == other.monitoring_local_tools_offset and
                    self.monitoring_local_size == other.monitoring_local_size and
                    self.tstate_interp_offset == other.tstate_interp_offset and
                    self.interp_monitoring_tool_names_offset == other.interp_monitoring_tool_names_offset and
                    self.own_monitors_addr == other.own_monitors_addr and
                    self.type_type_addr == other.type_type_addr and
                    self.super_type_addr == other.super_type_addr and
                    self.module_type_addr == other.module_type_addr and
                    self.module_dict_offset == other.module_dict_offset and
                    self.listiter_type_addr == other.listiter_type_addr and
                    self.tupleiter_type_addr == other.tupleiter_type_addr and
                    self.rangeiter_type_addr == other.rangeiter_type_addr and
                    self.seqiter_index_offset == other.seqiter_index_offset and
                    self.seqiter_seq_offset == other.seqiter_seq_offset and
                    self.tupleiter_index_offset == other.tupleiter_index_offset and
                    self.tupleiter_seq_offset == other.tupleiter_seq_offset and
                    self.rangeiter_start_offset == other.rangeiter_start_offset and
                    self.rangeiter_step_offset == other.rangeiter_step_offset and
                    self.rangeiter_len_offset == other.rangeiter_len_offset and
                    self.var_size_offset == other.var_size_offset and
                    self.list_items_offset == other.list_items_offset and
                    self.tuple_items_offset == other.tuple_items_offset and
                    self.tuple_type_addr == other.tuple_type_addr and
                    self.bool_type_addr == other.bool_type_addr and
                    self.none_type_addr == other.none_type_addr and
                    self.unicode_type_addr == other.unicode_type_addr and
                    self.list_type_addr == other.list_type_addr and
                    self.tp_richcompare_offset == other.tp_richcompare_offset and
                    self.object_richcompare_addr == other.object_richcompare_addr and
                    self.unicode_length_offset == other.unicode_length_offset and
                    self.unicode_state_offset == other.unicode_state_offset and
                    self.unicode_compact_ascii_mask == other.unicode_compact_ascii_mask and
                    self.unicode_compact_ascii_value == other.unicode_compact_ascii_value and
                    self.ascii_object_size == other.ascii_object_size and
                    self.ascii_strings_addr == other.ascii_strings_addr and
                    self.ascii_strings_stride == other.ascii_strings_stride and
                    self.long_sign_mask == other.long_sign_mask and
                    self.long_sign_zero == other.long_sign_zero and
                    self.small_int_zero_addr == other.small_int_zero_addr and
                    self.small_int_stride == other.small_int_stride and
                    self.small_int_neg_count == other.small_int_neg_count and
                    self.small_int_pos_count == other.small_int_pos_count
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ob_tid_offset', 'ob_ref_local_offset', 'ob_ref_shared_offset', 'ob_gc_bits_offset', 'ob_type_offset', 'immortal_refcnt_local', 'gc_bits_deferred', 'stackref_tag_bits', 'stackref_tag_refcnt', 'stackref_null', 'stackref_error', 'stackref_size', 'stackref_int_tag', 'stackref_int_scale', 'frame_localsplus_offset', 'frame_stackpointer_offset', 'frame_instr_ptr_offset', 'frame_funcobj_offset', 'cell_ref_offset', 'frame_frame_obj_offset', 'codeunit_size', 'tstate_eval_breaker_offset', 'eval_events_mask', 'heaptype_cached_keys_offset', 'dictkeys_version_offset', 'frame_globals_offset', 'frame_builtins_offset', 'dict_keys_offset', 'dict_type_addr', 'frozendict_type_addr', 'lazy_import_type_addr', 'sentinel_type_addr', 'bytes_type_addr', 'bytearray_type_addr', 'dict_used_offset', 'set_used_offset', 'gc_bits_shared', 'function_type_addr', 'weakref_type_addr', 'builtin_function_type_addr', 'function_defaults_offset', 'function_kwdefaults_offset', 'function_closure_offset', 'method_type_addr', 'method_func_offset', 'method_self_offset', 'method_descr_type_addr', 'cmethod_type_addr', 'cmethod_class_offset', 'cfunction_ml_offset', 'cfunction_self_offset', 'method_descr_method_offset', 'method_descr_type_offset', 'methoddef_meth_offset', 'methoddef_flags_offset', 'tstate_c_stack_soft_limit_offset', 'meth_o', 'meth_noargs', 'meth_fastcall', 'meth_keywords', 'meth_method', 'function_code_offset', 'function_globals_offset', 'function_builtins_offset', 'function_version_offset', 'code_monitoring_offset', 'code_instrumentation_version_offset', 'monitoring_local_tools_offset', 'monitoring_local_size', 'tstate_interp_offset', 'interp_monitoring_tool_names_offset', 'own_monitors_addr', 'type_type_addr', 'super_type_addr', 'module_type_addr', 'module_dict_offset', 'listiter_type_addr', 'tupleiter_type_addr', 'rangeiter_type_addr', 'seqiter_index_offset', 'seqiter_seq_offset', 'tupleiter_index_offset', 'tupleiter_seq_offset', 'rangeiter_start_offset', 'rangeiter_step_offset', 'rangeiter_len_offset', 'var_size_offset', 'list_items_offset', 'tuple_items_offset', 'tuple_type_addr', 'bool_type_addr', 'none_type_addr', 'unicode_type_addr', 'list_type_addr', 'tp_richcompare_offset', 'object_richcompare_addr', 'unicode_length_offset', 'unicode_state_offset', 'unicode_compact_ascii_mask', 'unicode_compact_ascii_value', 'ascii_object_size', 'ascii_strings_addr', 'ascii_strings_stride', 'long_sign_mask', 'long_sign_zero', 'small_int_zero_addr', 'small_int_stride', 'small_int_neg_count', 'small_int_pos_count'))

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
                self.ob_tid_offset,
                self.ob_ref_local_offset,
                self.ob_ref_shared_offset,
                self.ob_gc_bits_offset,
                self.ob_type_offset,
                self.immortal_refcnt_local,
                self.gc_bits_deferred,
                self.stackref_tag_bits,
                self.stackref_tag_refcnt,
                self.stackref_null,
                self.stackref_error,
                self.stackref_size,
                self.stackref_int_tag,
                self.stackref_int_scale,
                self.frame_localsplus_offset,
                self.frame_stackpointer_offset,
                self.frame_instr_ptr_offset,
                self.frame_funcobj_offset,
                self.cell_ref_offset,
                self.frame_frame_obj_offset,
                self.codeunit_size,
                self.tstate_eval_breaker_offset,
                self.eval_events_mask,
                self.heaptype_cached_keys_offset,
                self.dictkeys_version_offset,
                self.frame_globals_offset,
                self.frame_builtins_offset,
                self.dict_keys_offset,
                self.dict_type_addr,
                self.frozendict_type_addr,
                self.lazy_import_type_addr,
                self.sentinel_type_addr,
                self.bytes_type_addr,
                self.bytearray_type_addr,
                self.dict_used_offset,
                self.set_used_offset,
                self.gc_bits_shared,
                self.function_type_addr,
                self.weakref_type_addr,
                self.builtin_function_type_addr,
                self.function_defaults_offset,
                self.function_kwdefaults_offset,
                self.function_closure_offset,
                self.method_type_addr,
                self.method_func_offset,
                self.method_self_offset,
                self.method_descr_type_addr,
                self.cmethod_type_addr,
                self.cmethod_class_offset,
                self.cfunction_ml_offset,
                self.cfunction_self_offset,
                self.method_descr_method_offset,
                self.method_descr_type_offset,
                self.methoddef_meth_offset,
                self.methoddef_flags_offset,
                self.tstate_c_stack_soft_limit_offset,
                self.meth_o,
                self.meth_noargs,
                self.meth_fastcall,
                self.meth_keywords,
                self.meth_method,
                self.function_code_offset,
                self.function_globals_offset,
                self.function_builtins_offset,
                self.function_version_offset,
                self.code_monitoring_offset,
                self.code_instrumentation_version_offset,
                self.monitoring_local_tools_offset,
                self.monitoring_local_size,
                self.tstate_interp_offset,
                self.interp_monitoring_tool_names_offset,
                self.own_monitors_addr,
                self.type_type_addr,
                self.super_type_addr,
                self.module_type_addr,
                self.module_dict_offset,
                self.listiter_type_addr,
                self.tupleiter_type_addr,
                self.rangeiter_type_addr,
                self.seqiter_index_offset,
                self.seqiter_seq_offset,
                self.tupleiter_index_offset,
                self.tupleiter_seq_offset,
                self.rangeiter_start_offset,
                self.rangeiter_step_offset,
                self.rangeiter_len_offset,
                self.var_size_offset,
                self.list_items_offset,
                self.tuple_items_offset,
                self.tuple_type_addr,
                self.bool_type_addr,
                self.none_type_addr,
                self.unicode_type_addr,
                self.list_type_addr,
                self.tp_richcompare_offset,
                self.object_richcompare_addr,
                self.unicode_length_offset,
                self.unicode_state_offset,
                self.unicode_compact_ascii_mask,
                self.unicode_compact_ascii_value,
                self.ascii_object_size,
                self.ascii_strings_addr,
                self.ascii_strings_stride,
                self.long_sign_mask,
                self.long_sign_zero,
                self.small_int_zero_addr,
                self.small_int_stride,
                self.small_int_neg_count,
                self.small_int_pos_count,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ob_tid_offset,
            ob_ref_local_offset,
            ob_ref_shared_offset,
            ob_gc_bits_offset,
            ob_type_offset,
            immortal_refcnt_local,
            gc_bits_deferred,
            stackref_tag_bits,
            stackref_tag_refcnt,
            stackref_null,
            stackref_error,
            stackref_size,
            stackref_int_tag,
            stackref_int_scale,
            frame_localsplus_offset,
            frame_stackpointer_offset,
            frame_instr_ptr_offset,
            frame_funcobj_offset,
            cell_ref_offset,
            frame_frame_obj_offset,
            codeunit_size,
            tstate_eval_breaker_offset,
            eval_events_mask,
            heaptype_cached_keys_offset,
            dictkeys_version_offset,
            frame_globals_offset,
            frame_builtins_offset,
            dict_keys_offset,
            dict_type_addr,
            frozendict_type_addr,
            lazy_import_type_addr,
            sentinel_type_addr,
            bytes_type_addr,
            bytearray_type_addr,
            dict_used_offset,
            set_used_offset,
            gc_bits_shared,
            function_type_addr,
            weakref_type_addr,
            builtin_function_type_addr,
            function_defaults_offset,
            function_kwdefaults_offset,
            function_closure_offset,
            method_type_addr,
            method_func_offset,
            method_self_offset,
            method_descr_type_addr,
            cmethod_type_addr,
            cmethod_class_offset,
            cfunction_ml_offset,
            cfunction_self_offset,
            method_descr_method_offset,
            method_descr_type_offset,
            methoddef_meth_offset,
            methoddef_flags_offset,
            tstate_c_stack_soft_limit_offset,
            meth_o,
            meth_noargs,
            meth_fastcall,
            meth_keywords,
            meth_method,
            function_code_offset,
            function_globals_offset,
            function_builtins_offset,
            function_version_offset,
            code_monitoring_offset,
            code_instrumentation_version_offset,
            monitoring_local_tools_offset,
            monitoring_local_size,
            tstate_interp_offset,
            interp_monitoring_tool_names_offset,
            own_monitors_addr,
            type_type_addr,
            super_type_addr,
            module_type_addr,
            module_dict_offset,
            listiter_type_addr,
            tupleiter_type_addr,
            rangeiter_type_addr,
            seqiter_index_offset,
            seqiter_seq_offset,
            tupleiter_index_offset,
            tupleiter_seq_offset,
            rangeiter_start_offset,
            rangeiter_step_offset,
            rangeiter_len_offset,
            var_size_offset,
            list_items_offset,
            tuple_items_offset,
            tuple_type_addr,
            bool_type_addr,
            none_type_addr,
            unicode_type_addr,
            list_type_addr,
            tp_richcompare_offset,
            object_richcompare_addr,
            unicode_length_offset,
            unicode_state_offset,
            unicode_compact_ascii_mask,
            unicode_compact_ascii_value,
            ascii_object_size,
            ascii_strings_addr,
            ascii_strings_stride,
            long_sign_mask,
            long_sign_zero,
            small_int_zero_addr,
            small_int_stride,
            small_int_neg_count,
            small_int_pos_count,
        ):
            __dc_gen__object_setattr__(self, 'ob_tid_offset', ob_tid_offset)
            __dc_gen__object_setattr__(self, 'ob_ref_local_offset', ob_ref_local_offset)
            __dc_gen__object_setattr__(self, 'ob_ref_shared_offset', ob_ref_shared_offset)
            __dc_gen__object_setattr__(self, 'ob_gc_bits_offset', ob_gc_bits_offset)
            __dc_gen__object_setattr__(self, 'ob_type_offset', ob_type_offset)
            __dc_gen__object_setattr__(self, 'immortal_refcnt_local', immortal_refcnt_local)
            __dc_gen__object_setattr__(self, 'gc_bits_deferred', gc_bits_deferred)
            __dc_gen__object_setattr__(self, 'stackref_tag_bits', stackref_tag_bits)
            __dc_gen__object_setattr__(self, 'stackref_tag_refcnt', stackref_tag_refcnt)
            __dc_gen__object_setattr__(self, 'stackref_null', stackref_null)
            __dc_gen__object_setattr__(self, 'stackref_error', stackref_error)
            __dc_gen__object_setattr__(self, 'stackref_size', stackref_size)
            __dc_gen__object_setattr__(self, 'stackref_int_tag', stackref_int_tag)
            __dc_gen__object_setattr__(self, 'stackref_int_scale', stackref_int_scale)
            __dc_gen__object_setattr__(self, 'frame_localsplus_offset', frame_localsplus_offset)
            __dc_gen__object_setattr__(self, 'frame_stackpointer_offset', frame_stackpointer_offset)
            __dc_gen__object_setattr__(self, 'frame_instr_ptr_offset', frame_instr_ptr_offset)
            __dc_gen__object_setattr__(self, 'frame_funcobj_offset', frame_funcobj_offset)
            __dc_gen__object_setattr__(self, 'cell_ref_offset', cell_ref_offset)
            __dc_gen__object_setattr__(self, 'frame_frame_obj_offset', frame_frame_obj_offset)
            __dc_gen__object_setattr__(self, 'codeunit_size', codeunit_size)
            __dc_gen__object_setattr__(self, 'tstate_eval_breaker_offset', tstate_eval_breaker_offset)
            __dc_gen__object_setattr__(self, 'eval_events_mask', eval_events_mask)
            __dc_gen__object_setattr__(self, 'heaptype_cached_keys_offset', heaptype_cached_keys_offset)
            __dc_gen__object_setattr__(self, 'dictkeys_version_offset', dictkeys_version_offset)
            __dc_gen__object_setattr__(self, 'frame_globals_offset', frame_globals_offset)
            __dc_gen__object_setattr__(self, 'frame_builtins_offset', frame_builtins_offset)
            __dc_gen__object_setattr__(self, 'dict_keys_offset', dict_keys_offset)
            __dc_gen__object_setattr__(self, 'dict_type_addr', dict_type_addr)
            __dc_gen__object_setattr__(self, 'frozendict_type_addr', frozendict_type_addr)
            __dc_gen__object_setattr__(self, 'lazy_import_type_addr', lazy_import_type_addr)
            __dc_gen__object_setattr__(self, 'sentinel_type_addr', sentinel_type_addr)
            __dc_gen__object_setattr__(self, 'bytes_type_addr', bytes_type_addr)
            __dc_gen__object_setattr__(self, 'bytearray_type_addr', bytearray_type_addr)
            __dc_gen__object_setattr__(self, 'dict_used_offset', dict_used_offset)
            __dc_gen__object_setattr__(self, 'set_used_offset', set_used_offset)
            __dc_gen__object_setattr__(self, 'gc_bits_shared', gc_bits_shared)
            __dc_gen__object_setattr__(self, 'function_type_addr', function_type_addr)
            __dc_gen__object_setattr__(self, 'weakref_type_addr', weakref_type_addr)
            __dc_gen__object_setattr__(self, 'builtin_function_type_addr', builtin_function_type_addr)
            __dc_gen__object_setattr__(self, 'function_defaults_offset', function_defaults_offset)
            __dc_gen__object_setattr__(self, 'function_kwdefaults_offset', function_kwdefaults_offset)
            __dc_gen__object_setattr__(self, 'function_closure_offset', function_closure_offset)
            __dc_gen__object_setattr__(self, 'method_type_addr', method_type_addr)
            __dc_gen__object_setattr__(self, 'method_func_offset', method_func_offset)
            __dc_gen__object_setattr__(self, 'method_self_offset', method_self_offset)
            __dc_gen__object_setattr__(self, 'method_descr_type_addr', method_descr_type_addr)
            __dc_gen__object_setattr__(self, 'cmethod_type_addr', cmethod_type_addr)
            __dc_gen__object_setattr__(self, 'cmethod_class_offset', cmethod_class_offset)
            __dc_gen__object_setattr__(self, 'cfunction_ml_offset', cfunction_ml_offset)
            __dc_gen__object_setattr__(self, 'cfunction_self_offset', cfunction_self_offset)
            __dc_gen__object_setattr__(self, 'method_descr_method_offset', method_descr_method_offset)
            __dc_gen__object_setattr__(self, 'method_descr_type_offset', method_descr_type_offset)
            __dc_gen__object_setattr__(self, 'methoddef_meth_offset', methoddef_meth_offset)
            __dc_gen__object_setattr__(self, 'methoddef_flags_offset', methoddef_flags_offset)
            __dc_gen__object_setattr__(self, 'tstate_c_stack_soft_limit_offset', tstate_c_stack_soft_limit_offset)
            __dc_gen__object_setattr__(self, 'meth_o', meth_o)
            __dc_gen__object_setattr__(self, 'meth_noargs', meth_noargs)
            __dc_gen__object_setattr__(self, 'meth_fastcall', meth_fastcall)
            __dc_gen__object_setattr__(self, 'meth_keywords', meth_keywords)
            __dc_gen__object_setattr__(self, 'meth_method', meth_method)
            __dc_gen__object_setattr__(self, 'function_code_offset', function_code_offset)
            __dc_gen__object_setattr__(self, 'function_globals_offset', function_globals_offset)
            __dc_gen__object_setattr__(self, 'function_builtins_offset', function_builtins_offset)
            __dc_gen__object_setattr__(self, 'function_version_offset', function_version_offset)
            __dc_gen__object_setattr__(self, 'code_monitoring_offset', code_monitoring_offset)
            __dc_gen__object_setattr__(self, 'code_instrumentation_version_offset', code_instrumentation_version_offset)
            __dc_gen__object_setattr__(self, 'monitoring_local_tools_offset', monitoring_local_tools_offset)
            __dc_gen__object_setattr__(self, 'monitoring_local_size', monitoring_local_size)
            __dc_gen__object_setattr__(self, 'tstate_interp_offset', tstate_interp_offset)
            __dc_gen__object_setattr__(self, 'interp_monitoring_tool_names_offset', interp_monitoring_tool_names_offset)
            __dc_gen__object_setattr__(self, 'own_monitors_addr', own_monitors_addr)
            __dc_gen__object_setattr__(self, 'type_type_addr', type_type_addr)
            __dc_gen__object_setattr__(self, 'super_type_addr', super_type_addr)
            __dc_gen__object_setattr__(self, 'module_type_addr', module_type_addr)
            __dc_gen__object_setattr__(self, 'module_dict_offset', module_dict_offset)
            __dc_gen__object_setattr__(self, 'listiter_type_addr', listiter_type_addr)
            __dc_gen__object_setattr__(self, 'tupleiter_type_addr', tupleiter_type_addr)
            __dc_gen__object_setattr__(self, 'rangeiter_type_addr', rangeiter_type_addr)
            __dc_gen__object_setattr__(self, 'seqiter_index_offset', seqiter_index_offset)
            __dc_gen__object_setattr__(self, 'seqiter_seq_offset', seqiter_seq_offset)
            __dc_gen__object_setattr__(self, 'tupleiter_index_offset', tupleiter_index_offset)
            __dc_gen__object_setattr__(self, 'tupleiter_seq_offset', tupleiter_seq_offset)
            __dc_gen__object_setattr__(self, 'rangeiter_start_offset', rangeiter_start_offset)
            __dc_gen__object_setattr__(self, 'rangeiter_step_offset', rangeiter_step_offset)
            __dc_gen__object_setattr__(self, 'rangeiter_len_offset', rangeiter_len_offset)
            __dc_gen__object_setattr__(self, 'var_size_offset', var_size_offset)
            __dc_gen__object_setattr__(self, 'list_items_offset', list_items_offset)
            __dc_gen__object_setattr__(self, 'tuple_items_offset', tuple_items_offset)
            __dc_gen__object_setattr__(self, 'tuple_type_addr', tuple_type_addr)
            __dc_gen__object_setattr__(self, 'bool_type_addr', bool_type_addr)
            __dc_gen__object_setattr__(self, 'none_type_addr', none_type_addr)
            __dc_gen__object_setattr__(self, 'unicode_type_addr', unicode_type_addr)
            __dc_gen__object_setattr__(self, 'list_type_addr', list_type_addr)
            __dc_gen__object_setattr__(self, 'tp_richcompare_offset', tp_richcompare_offset)
            __dc_gen__object_setattr__(self, 'object_richcompare_addr', object_richcompare_addr)
            __dc_gen__object_setattr__(self, 'unicode_length_offset', unicode_length_offset)
            __dc_gen__object_setattr__(self, 'unicode_state_offset', unicode_state_offset)
            __dc_gen__object_setattr__(self, 'unicode_compact_ascii_mask', unicode_compact_ascii_mask)
            __dc_gen__object_setattr__(self, 'unicode_compact_ascii_value', unicode_compact_ascii_value)
            __dc_gen__object_setattr__(self, 'ascii_object_size', ascii_object_size)
            __dc_gen__object_setattr__(self, 'ascii_strings_addr', ascii_strings_addr)
            __dc_gen__object_setattr__(self, 'ascii_strings_stride', ascii_strings_stride)
            __dc_gen__object_setattr__(self, 'long_sign_mask', long_sign_mask)
            __dc_gen__object_setattr__(self, 'long_sign_zero', long_sign_zero)
            __dc_gen__object_setattr__(self, 'small_int_zero_addr', small_int_zero_addr)
            __dc_gen__object_setattr__(self, 'small_int_stride', small_int_stride)
            __dc_gen__object_setattr__(self, 'small_int_neg_count', small_int_neg_count)
            __dc_gen__object_setattr__(self, 'small_int_pos_count', small_int_pos_count)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ob_tid_offset',
                'ob_ref_local_offset',
                'ob_ref_shared_offset',
                'ob_gc_bits_offset',
                'ob_type_offset',
                'immortal_refcnt_local',
                'gc_bits_deferred',
                'stackref_tag_bits',
                'stackref_tag_refcnt',
                'stackref_null',
                'stackref_error',
                'stackref_size',
                'stackref_int_tag',
                'stackref_int_scale',
                'frame_localsplus_offset',
                'frame_stackpointer_offset',
                'frame_instr_ptr_offset',
                'frame_funcobj_offset',
                'cell_ref_offset',
                'frame_frame_obj_offset',
                'codeunit_size',
                'tstate_eval_breaker_offset',
                'eval_events_mask',
                'heaptype_cached_keys_offset',
                'dictkeys_version_offset',
                'frame_globals_offset',
                'frame_builtins_offset',
                'dict_keys_offset',
                'dict_type_addr',
                'frozendict_type_addr',
                'lazy_import_type_addr',
                'sentinel_type_addr',
                'bytes_type_addr',
                'bytearray_type_addr',
                'dict_used_offset',
                'set_used_offset',
                'gc_bits_shared',
                'function_type_addr',
                'weakref_type_addr',
                'builtin_function_type_addr',
                'function_defaults_offset',
                'function_kwdefaults_offset',
                'function_closure_offset',
                'method_type_addr',
                'method_func_offset',
                'method_self_offset',
                'method_descr_type_addr',
                'cmethod_type_addr',
                'cmethod_class_offset',
                'cfunction_ml_offset',
                'cfunction_self_offset',
                'method_descr_method_offset',
                'method_descr_type_offset',
                'methoddef_meth_offset',
                'methoddef_flags_offset',
                'tstate_c_stack_soft_limit_offset',
                'meth_o',
                'meth_noargs',
                'meth_fastcall',
                'meth_keywords',
                'meth_method',
                'function_code_offset',
                'function_globals_offset',
                'function_builtins_offset',
                'function_version_offset',
                'code_monitoring_offset',
                'code_instrumentation_version_offset',
                'monitoring_local_tools_offset',
                'monitoring_local_size',
                'tstate_interp_offset',
                'interp_monitoring_tool_names_offset',
                'own_monitors_addr',
                'type_type_addr',
                'super_type_addr',
                'module_type_addr',
                'module_dict_offset',
                'listiter_type_addr',
                'tupleiter_type_addr',
                'rangeiter_type_addr',
                'seqiter_index_offset',
                'seqiter_seq_offset',
                'tupleiter_index_offset',
                'tupleiter_seq_offset',
                'rangeiter_start_offset',
                'rangeiter_step_offset',
                'rangeiter_len_offset',
                'var_size_offset',
                'list_items_offset',
                'tuple_items_offset',
                'tuple_type_addr',
                'bool_type_addr',
                'none_type_addr',
                'unicode_type_addr',
                'list_type_addr',
                'tp_richcompare_offset',
                'object_richcompare_addr',
                'unicode_length_offset',
                'unicode_state_offset',
                'unicode_compact_ascii_mask',
                'unicode_compact_ascii_value',
                'ascii_object_size',
                'ascii_strings_addr',
                'ascii_strings_stride',
                'long_sign_mask',
                'long_sign_zero',
                'small_int_zero_addr',
                'small_int_stride',
                'small_int_neg_count',
                'small_int_pos_count',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ob_tid_offset={self.ob_tid_offset!r}, "
                f"ob_ref_local_offset={self.ob_ref_local_offset!r}, "
                f"ob_ref_shared_offset={self.ob_ref_shared_offset!r}, "
                f"ob_gc_bits_offset={self.ob_gc_bits_offset!r}, "
                f"ob_type_offset={self.ob_type_offset!r}, "
                f"immortal_refcnt_local={self.immortal_refcnt_local!r}, "
                f"gc_bits_deferred={self.gc_bits_deferred!r}, "
                f"stackref_tag_bits={self.stackref_tag_bits!r}, "
                f"stackref_tag_refcnt={self.stackref_tag_refcnt!r}, "
                f"stackref_null={self.stackref_null!r}, "
                f"stackref_error={self.stackref_error!r}, "
                f"stackref_size={self.stackref_size!r}, "
                f"stackref_int_tag={self.stackref_int_tag!r}, "
                f"stackref_int_scale={self.stackref_int_scale!r}, "
                f"frame_localsplus_offset={self.frame_localsplus_offset!r}, "
                f"frame_stackpointer_offset={self.frame_stackpointer_offset!r}, "
                f"frame_instr_ptr_offset={self.frame_instr_ptr_offset!r}, "
                f"frame_funcobj_offset={self.frame_funcobj_offset!r}, "
                f"cell_ref_offset={self.cell_ref_offset!r}, "
                f"frame_frame_obj_offset={self.frame_frame_obj_offset!r}, "
                f"codeunit_size={self.codeunit_size!r}, "
                f"tstate_eval_breaker_offset={self.tstate_eval_breaker_offset!r}, "
                f"eval_events_mask={self.eval_events_mask!r}, "
                f"heaptype_cached_keys_offset={self.heaptype_cached_keys_offset!r}, "
                f"dictkeys_version_offset={self.dictkeys_version_offset!r}, "
                f"frame_globals_offset={self.frame_globals_offset!r}, "
                f"frame_builtins_offset={self.frame_builtins_offset!r}, "
                f"dict_keys_offset={self.dict_keys_offset!r}, "
                f"dict_type_addr={self.dict_type_addr!r}, "
                f"frozendict_type_addr={self.frozendict_type_addr!r}, "
                f"lazy_import_type_addr={self.lazy_import_type_addr!r}, "
                f"sentinel_type_addr={self.sentinel_type_addr!r}, "
                f"bytes_type_addr={self.bytes_type_addr!r}, "
                f"bytearray_type_addr={self.bytearray_type_addr!r}, "
                f"dict_used_offset={self.dict_used_offset!r}, "
                f"set_used_offset={self.set_used_offset!r}, "
                f"gc_bits_shared={self.gc_bits_shared!r}, "
                f"function_type_addr={self.function_type_addr!r}, "
                f"weakref_type_addr={self.weakref_type_addr!r}, "
                f"builtin_function_type_addr={self.builtin_function_type_addr!r}, "
                f"function_defaults_offset={self.function_defaults_offset!r}, "
                f"function_kwdefaults_offset={self.function_kwdefaults_offset!r}, "
                f"function_closure_offset={self.function_closure_offset!r}, "
                f"method_type_addr={self.method_type_addr!r}, "
                f"method_func_offset={self.method_func_offset!r}, "
                f"method_self_offset={self.method_self_offset!r}, "
                f"method_descr_type_addr={self.method_descr_type_addr!r}, "
                f"cmethod_type_addr={self.cmethod_type_addr!r}, "
                f"cmethod_class_offset={self.cmethod_class_offset!r}, "
                f"cfunction_ml_offset={self.cfunction_ml_offset!r}, "
                f"cfunction_self_offset={self.cfunction_self_offset!r}, "
                f"method_descr_method_offset={self.method_descr_method_offset!r}, "
                f"method_descr_type_offset={self.method_descr_type_offset!r}, "
                f"methoddef_meth_offset={self.methoddef_meth_offset!r}, "
                f"methoddef_flags_offset={self.methoddef_flags_offset!r}, "
                f"tstate_c_stack_soft_limit_offset={self.tstate_c_stack_soft_limit_offset!r}, "
                f"meth_o={self.meth_o!r}, "
                f"meth_noargs={self.meth_noargs!r}, "
                f"meth_fastcall={self.meth_fastcall!r}, "
                f"meth_keywords={self.meth_keywords!r}, "
                f"meth_method={self.meth_method!r}, "
                f"function_code_offset={self.function_code_offset!r}, "
                f"function_globals_offset={self.function_globals_offset!r}, "
                f"function_builtins_offset={self.function_builtins_offset!r}, "
                f"function_version_offset={self.function_version_offset!r}, "
                f"code_monitoring_offset={self.code_monitoring_offset!r}, "
                f"code_instrumentation_version_offset={self.code_instrumentation_version_offset!r}, "
                f"monitoring_local_tools_offset={self.monitoring_local_tools_offset!r}, "
                f"monitoring_local_size={self.monitoring_local_size!r}, "
                f"tstate_interp_offset={self.tstate_interp_offset!r}, "
                f"interp_monitoring_tool_names_offset={self.interp_monitoring_tool_names_offset!r}, "
                f"own_monitors_addr={self.own_monitors_addr!r}, "
                f"type_type_addr={self.type_type_addr!r}, "
                f"super_type_addr={self.super_type_addr!r}, "
                f"module_type_addr={self.module_type_addr!r}, "
                f"module_dict_offset={self.module_dict_offset!r}, "
                f"listiter_type_addr={self.listiter_type_addr!r}, "
                f"tupleiter_type_addr={self.tupleiter_type_addr!r}, "
                f"rangeiter_type_addr={self.rangeiter_type_addr!r}, "
                f"seqiter_index_offset={self.seqiter_index_offset!r}, "
                f"seqiter_seq_offset={self.seqiter_seq_offset!r}, "
                f"tupleiter_index_offset={self.tupleiter_index_offset!r}, "
                f"tupleiter_seq_offset={self.tupleiter_seq_offset!r}, "
                f"rangeiter_start_offset={self.rangeiter_start_offset!r}, "
                f"rangeiter_step_offset={self.rangeiter_step_offset!r}, "
                f"rangeiter_len_offset={self.rangeiter_len_offset!r}, "
                f"var_size_offset={self.var_size_offset!r}, "
                f"list_items_offset={self.list_items_offset!r}, "
                f"tuple_items_offset={self.tuple_items_offset!r}, "
                f"tuple_type_addr={self.tuple_type_addr!r}, "
                f"bool_type_addr={self.bool_type_addr!r}, "
                f"none_type_addr={self.none_type_addr!r}, "
                f"unicode_type_addr={self.unicode_type_addr!r}, "
                f"list_type_addr={self.list_type_addr!r}, "
                f"tp_richcompare_offset={self.tp_richcompare_offset!r}, "
                f"object_richcompare_addr={self.object_richcompare_addr!r}, "
                f"unicode_length_offset={self.unicode_length_offset!r}, "
                f"unicode_state_offset={self.unicode_state_offset!r}, "
                f"unicode_compact_ascii_mask={self.unicode_compact_ascii_mask!r}, "
                f"unicode_compact_ascii_value={self.unicode_compact_ascii_value!r}, "
                f"ascii_object_size={self.ascii_object_size!r}, "
                f"ascii_strings_addr={self.ascii_strings_addr!r}, "
                f"ascii_strings_stride={self.ascii_strings_stride!r}, "
                f"long_sign_mask={self.long_sign_mask!r}, "
                f"long_sign_zero={self.long_sign_zero!r}, "
                f"small_int_zero_addr={self.small_int_zero_addr!r}, "
                f"small_int_stride={self.small_int_stride!r}, "
                f"small_int_neg_count={self.small_int_neg_count!r}, "
                f"small_int_pos_count={self.small_int_pos_count!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e85733c6014eed7b62ee5f5ac36cbf1d15ddeee6',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, True, None, False, False, False, Fa"
            "lse, False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('args', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('obser"
            "ves_frame', True, True, None, True, False, None, False, None), 'class_var', 'value', False)), False), ((Fa"
            "lse,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.cpy.ops', 'Decref'),
        ('paal.cpy.ops', 'Incref'),
        ('paal.cpy.ops', 'SetInstrPtr'),
        ('paal.cpy.ops', 'SetStackTop'),
        ('paal.cpy.ops', 'SrAsObjBorrow'),
        ('paal.cpy.ops', 'SrAsObjSteal'),
        ('paal.cpy.ops', 'SrBorrow'),
        ('paal.cpy.ops', 'SrClose'),
        ('paal.cpy.ops', 'SrCloseFast'),
        ('paal.cpy.ops', 'SrDup'),
        ('paal.cpy.ops', 'SrIsFalse'),
        ('paal.cpy.ops', 'SrIsNone'),
        ('paal.cpy.ops', 'SrIsNotNone'),
        ('paal.cpy.ops', 'SrIsNull'),
        ('paal.cpy.ops', 'SrIsTrue'),
        ('paal.cpy.ops', 'SrNew'),
        ('paal.cpy.ops', 'SrPredicate'),
        ('paal.cpy.ops', 'SrSteal'),
        ('paal.cpy.ops', 'SrTryNewCompare'),
        ('paal.cpy.ops', 'SrTryNewCompareStrong'),
        ('paal.cpy.ops', 'SrXClose'),
    ),
)
def _process_dataclass__e85733c6014eed7b62ee5f5ac36cbf1d15ddeee6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'args'))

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
