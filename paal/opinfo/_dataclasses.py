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
    installer_sha1='538b306b2ef74c01eff2db0765be2624f9a2e014',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('ref', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('out', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'AsObjectBorrow'),
        ('paal.opinfo.intrinsics', 'AsObjectSteal'),
        ('paal.opinfo.intrinsics', 'Borrow'),
        ('paal.opinfo.intrinsics', 'Dup'),
        ('paal.opinfo.intrinsics', 'IsFalse'),
        ('paal.opinfo.intrinsics', 'IsNone'),
        ('paal.opinfo.intrinsics', 'IsNotNone'),
        ('paal.opinfo.intrinsics', 'IsNull'),
        ('paal.opinfo.intrinsics', 'IsTrue'),
    ),
)
def _process_dataclass__538b306b2ef74c01eff2db0765be2624f9a2e014():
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
                    self.ref == other.ref and
                    self.out == other.out
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ref', 'out'))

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
                self.ref,
                self.out,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ref,
            out,
        ):
            __dc_gen__object_setattr__(self, 'ref', ref)
            __dc_gen__object_setattr__(self, 'out', out)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ref',
                'out',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ref={self.ref!r}, "
                f"out={self.out!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f3eeb942be38728fd548b14896f9f93bee65cc68',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('flag', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('out', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('invert', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('"
            "add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'BoolFromInt'),
    ),
)
def _process_dataclass__f3eeb942be38728fd548b14896f9f93bee65cc68():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__invert__ = __dc_gen__spec__.fields[2].default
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
                    self.flag == other.flag and
                    self.out == other.out and
                    self.invert == other.invert
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('flag', 'out', 'invert'))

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
                self.flag,
                self.out,
                self.invert,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            flag,
            out,
            invert=__dc_gen__init__default__invert__,
        ):
            __dc_gen__object_setattr__(self, 'flag', flag)
            __dc_gen__object_setattr__(self, 'out', out)
            __dc_gen__object_setattr__(self, 'invert', invert)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'flag',
                'out',
                'invert',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"flag={self.flag!r}, "
                f"out={self.out!r}, "
                f"invert={self.invert!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9e47ac41ec10b5eae36a16921efd77c1f6f63880',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('out', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('shim', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'BuildContainer'),
    ),
)
def _process_dataclass__9e47ac41ec10b5eae36a16921efd77c1f6f63880():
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
                    self.out == other.out and
                    self.shim == other.shim
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('out', 'shim'))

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
                self.out,
                self.shim,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            out,
            shim,
        ):
            __dc_gen__object_setattr__(self, 'out', out)
            __dc_gen__object_setattr__(self, 'shim', shim)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'out',
                'shim',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"out={self.out!r}, "
                f"shim={self.shim!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1c967b5ccd6e25042a54ef142eca929b7e62d6a8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('out', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'CallFunctionEx'),
        ('paal.opinfo.intrinsics', 'CompareOp'),
        ('paal.opinfo.intrinsics', 'DoCall'),
        ('paal.opinfo.intrinsics', 'DoCallKw'),
        ('paal.opinfo.intrinsics', 'ForIter'),
        ('paal.opinfo.intrinsics', 'Null'),
    ),
)
def _process_dataclass__1c967b5ccd6e25042a54ef142eca929b7e62d6a8():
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
                    self.out == other.out
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('out',))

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
                self.out,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            out,
        ):
            __dc_gen__object_setattr__(self, 'out', out)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'out',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"out={self.out!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4923ad4e540fb6fd56ae123559298adb4b4c46ea',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('index', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'CheckLocalBound'),
    ),
)
def _process_dataclass__4923ad4e540fb6fd56ae123559298adb4b4c46ea():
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
                    self.index == other.index
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('index',))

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
                self.index,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            index,
        ):
            __dc_gen__object_setattr__(self, 'index', index)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'index',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"index={self.index!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5f45be0dadd3ab0ce11b392c5a140502124b40d0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), (), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,),"
            " (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'CleanupThrow'),
        ('paal.opinfo.intrinsics', 'EndAsyncFor'),
        ('paal.opinfo.intrinsics', 'EndSend'),
        ('paal.opinfo.intrinsics', 'Frame'),
        ('paal.opinfo.intrinsics', 'GetIter'),
        ('paal.opinfo.intrinsics', 'LoadSpecial'),
        ('paal.opinfo.intrinsics', 'Oparg'),
        ('paal.opinfo.intrinsics', 'OpargHi'),
        ('paal.opinfo.intrinsics', 'OpargLo'),
        ('paal.opinfo.intrinsics', 'PushExcInfo'),
        ('paal.opinfo.intrinsics', 'RaiseVarargs'),
        ('paal.opinfo.intrinsics', 'Reraise'),
        ('paal.opinfo.intrinsics', 'ReturnGenerator'),
        ('paal.opinfo.intrinsics', 'Send'),
        ('paal.opinfo.intrinsics', 'SetFunctionAttribute'),
        ('paal.opinfo.intrinsics', 'SwapOp'),
        ('paal.opinfo.intrinsics', 'Tstate'),
        ('paal.opinfo.intrinsics', 'UnpackSequence'),
        ('paal.opinfo.intrinsics', 'WithExceptStart'),
        ('paal.opinfo.intrinsics', 'YieldValue'),
    ),
)
def _process_dataclass__5f45be0dadd3ab0ce11b392c5a140502124b40d0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return True
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__:
                raise __dc_gen__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __dc_gen__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__:
                raise __dc_gen__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __dc_gen__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

        def __hash__(self):
            return hash(())

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(self):
            pass

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return f"{self.__class__.__qualname__}()"

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='313475b517fd65b8eceaf398e71640aa0a49861f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('ref', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'Close'),
        ('paal.opinfo.intrinsics', 'XClose'),
    ),
)
def _process_dataclass__313475b517fd65b8eceaf398e71640aa0a49861f():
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
                    self.ref == other.ref
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ref',))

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
                self.ref,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ref,
        ):
            __dc_gen__object_setattr__(self, 'ref', ref)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ref',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ref={self.ref!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='556433afade017fe4342f728b04c80fc1363387f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('left', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('right', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('out', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ("
            "'add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'Identity'),
    ),
)
def _process_dataclass__556433afade017fe4342f728b04c80fc1363387f():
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
                    self.left == other.left and
                    self.right == other.right and
                    self.out == other.out
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('left', 'right', 'out'))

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
                self.left,
                self.right,
                self.out,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            left,
            right,
            out,
        ):
            __dc_gen__object_setattr__(self, 'left', left)
            __dc_gen__object_setattr__(self, 'right', right)
            __dc_gen__object_setattr__(self, 'out', out)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'left',
                'right',
                'out',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"left={self.left!r}, "
                f"right={self.right!r}, "
                f"out={self.out!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1596bc5c2b1cf43f309dde0611ea0c2735100b8b',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, True, None, False, False, False, Fa"
            "lse, False, False), (), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (Fal"
            "se,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'Intrinsic'),
        ('paal.opinfo.intrinsics', 'OpargExpr'),
        ('paal.opinfo.intrinsics', 'Operand'),
    ),
)
def _process_dataclass__1596bc5c2b1cf43f309dde0611ea0c2735100b8b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __setattr__(
            self,
            name,
            value,
        ):
            if type(self) is __class__:
                raise __dc_gen__FrozenInstanceError__(f"cannot assign to field {name!r}")
            super(__class__, self).__setattr__(name, value)

        __dc_gen__set_cls_attr__(__class__, '__setattr__', __setattr__, 'raise', set_qualname=True)

        def __delattr__(
            self,
            name,
        ):
            if type(self) is __class__:
                raise __dc_gen__FrozenInstanceError__(f"cannot delete field {name!r}")
            super(__class__, self).__delattr__(name)

        __dc_gen__set_cls_attr__(__class__, '__delattr__', __delattr__, 'raise', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8bbf387213c019056ff37d7878686798a6679512',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('sym', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('args', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('out', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('may_error', True, True, "
            "None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (Fal"
            "se, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'LeafCall'),
        ('paal.opinfo.intrinsics', 'LeafCallInt'),
    ),
)
def _process_dataclass__8bbf387213c019056ff37d7878686798a6679512():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__may_error__ = __dc_gen__spec__.fields[3].default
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
                    self.sym == other.sym and
                    self.args == other.args and
                    self.out == other.out and
                    self.may_error == other.may_error
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('sym', 'args', 'out', 'may_error'))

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
                self.sym,
                self.args,
                self.out,
                self.may_error,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            sym,
            args,
            out,
            may_error=__dc_gen__init__default__may_error__,
        ):
            __dc_gen__object_setattr__(self, 'sym', sym)
            __dc_gen__object_setattr__(self, 'args', args)
            __dc_gen__object_setattr__(self, 'out', out)
            __dc_gen__object_setattr__(self, 'may_error', may_error)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'sym',
                'args',
                'out',
                'may_error',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"sym={self.sym!r}, "
                f"args={self.args!r}, "
                f"out={self.out!r}, "
                f"may_error={self.may_error!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ff232cd8f9a8186b2f13840fec1e453bfe6ea36f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('table', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('index', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('args',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('out', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('may_error', True, True, None, True,"
            " False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False),"
            " ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'LeafCallTable'),
    ),
)
def _process_dataclass__ff232cd8f9a8186b2f13840fec1e453bfe6ea36f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__may_error__ = __dc_gen__spec__.fields[4].default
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
                    self.table == other.table and
                    self.index == other.index and
                    self.args == other.args and
                    self.out == other.out and
                    self.may_error == other.may_error
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('table', 'index', 'args', 'out', 'may_error'))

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
                self.table,
                self.index,
                self.args,
                self.out,
                self.may_error,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            table,
            index,
            args,
            out,
            may_error=__dc_gen__init__default__may_error__,
        ):
            __dc_gen__object_setattr__(self, 'table', table)
            __dc_gen__object_setattr__(self, 'index', index)
            __dc_gen__object_setattr__(self, 'args', args)
            __dc_gen__object_setattr__(self, 'out', out)
            __dc_gen__object_setattr__(self, 'may_error', may_error)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'table',
                'index',
                'args',
                'out',
                'may_error',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"table={self.table!r}, "
                f"index={self.index!r}, "
                f"args={self.args!r}, "
                f"out={self.out!r}, "
                f"may_error={self.may_error!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='06ebb87ccb54ab1e1b73dd27e9c7ce7069ef74f8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('index', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('out', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'LoadLocal'),
    ),
)
def _process_dataclass__06ebb87ccb54ab1e1b73dd27e9c7ce7069ef74f8():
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
                    self.index == other.index and
                    self.out == other.out
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('index', 'out'))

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
                self.index,
                self.out,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            index,
            out,
        ):
            __dc_gen__object_setattr__(self, 'index', index)
            __dc_gen__object_setattr__(self, 'out', out)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'index',
                'out',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"index={self.index!r}, "
                f"out={self.out!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0eca99c79a92c31c7c774062d2253d09f6ef6e83',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('obj', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('out', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'New'),
        ('paal.opinfo.intrinsics', 'Steal'),
    ),
)
def _process_dataclass__0eca99c79a92c31c7c774062d2253d09f6ef6e83():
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
                    self.out == other.out
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('obj', 'out'))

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
                self.out,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            obj,
            out,
        ):
            __dc_gen__object_setattr__(self, 'obj', obj)
            __dc_gen__object_setattr__(self, 'out', out)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'obj',
                'out',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"obj={self.obj!r}, "
                f"out={self.out!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5b821eb5b0ec8224ffaeaeab2f739f09d5718b57',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'Ref'),
    ),
)
def _process_dataclass__5b821eb5b0ec8224ffaeaeab2f739f09d5718b57():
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
                    self.name == other.name
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name',))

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
                self.name,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
        ):
            __dc_gen__object_setattr__(self, 'name', name)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5ba24a72dc007f78defe783b396da41bccb04c23',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('index', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('ref', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.intrinsics', 'StoreLocal'),
    ),
)
def _process_dataclass__5ba24a72dc007f78defe783b396da41bccb04c23():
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
                    self.index == other.index and
                    self.ref == other.ref
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('index', 'ref'))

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
                self.index,
                self.ref,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            index,
            ref,
        ):
            __dc_gen__object_setattr__(self, 'index', index)
            __dc_gen__object_setattr__(self, 'ref', ref)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'index',
                'ref',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"index={self.index!r}, "
                f"ref={self.ref!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6b63ddadb72f6b55b7e9046bbdda3b737c012cc8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, True, 'auto', False, False, False, False"
            ", False, False), ((('name', True, True, None, True, True, None, False, None), 'instance', 'missing', False"
            "), (('inputs', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('outputs"
            "', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('has_oparg', True, T"
            "rue, None, True, True, None, False, None), 'instance', 'missing', False), (('pure', True, True, None, True"
            ", True, None, False, None), 'instance', 'missing', False), (('may_error', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'missing', False), (('control', True, True, None, True, True, None, False, N"
            "one), 'instance', 'missing', False), (('branch_flag', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'missing', False), (('refuse_when_present', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'missing', False), (('semantic_uop', True, True, None, True, True, None, False, None), 'instance"
            "', 'missing', False), (('recipe', True, True, None, True, True, None, False, None), 'instance', 'missing',"
            " 'short')), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.opinfo', 'OpInfo'),
    ),
)
def _process_dataclass__6b63ddadb72f6b55b7e9046bbdda3b737c012cc8():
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
                    self.name == other.name and
                    self.inputs == other.inputs and
                    self.outputs == other.outputs and
                    self.has_oparg == other.has_oparg and
                    self.pure == other.pure and
                    self.may_error == other.may_error and
                    self.control == other.control and
                    self.branch_flag == other.branch_flag and
                    self.refuse_when_present == other.refuse_when_present and
                    self.semantic_uop == other.semantic_uop and
                    self.recipe == other.recipe
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'inputs', 'outputs', 'has_oparg', 'pure', 'may_error', 'control', 'branch_flag', 'refuse_when_present', 'semantic_uop', 'recipe'))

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
                self.name,
                self.inputs,
                self.outputs,
                self.has_oparg,
                self.pure,
                self.may_error,
                self.control,
                self.branch_flag,
                self.refuse_when_present,
                self.semantic_uop,
                self.recipe,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            name,
            inputs,
            outputs,
            has_oparg,
            pure,
            may_error,
            control,
            branch_flag,
            refuse_when_present,
            semantic_uop,
            recipe,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'inputs', inputs)
            __dc_gen__object_setattr__(self, 'outputs', outputs)
            __dc_gen__object_setattr__(self, 'has_oparg', has_oparg)
            __dc_gen__object_setattr__(self, 'pure', pure)
            __dc_gen__object_setattr__(self, 'may_error', may_error)
            __dc_gen__object_setattr__(self, 'control', control)
            __dc_gen__object_setattr__(self, 'branch_flag', branch_flag)
            __dc_gen__object_setattr__(self, 'refuse_when_present', refuse_when_present)
            __dc_gen__object_setattr__(self, 'semantic_uop', semantic_uop)
            __dc_gen__object_setattr__(self, 'recipe', recipe)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'inputs',
                'outputs',
                'has_oparg',
                'pure',
                'may_error',
                'control',
                'branch_flag',
                'refuse_when_present',
                'semantic_uop',
                'recipe',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"name={self.name!r}")
            parts.append(f"inputs={self.inputs!r}")
            parts.append(f"outputs={self.outputs!r}")
            parts.append(f"has_oparg={self.has_oparg!r}")
            parts.append(f"pure={self.pure!r}")
            parts.append(f"may_error={self.may_error!r}")
            parts.append(f"control={self.control!r}")
            parts.append(f"branch_flag={self.branch_flag!r}")
            parts.append(f"refuse_when_present={self.refuse_when_present!r}")
            parts.append(f"semantic_uop={self.semantic_uop!r}")
            if (s := __dc_gen__short_repr__(self.recipe)) is not None:
                parts.append(f"recipe={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c0b3b66b1899f94f9c059c40b8f7e51e25c17db8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.opinfo', 'StackSlot'),
    ),
)
def _process_dataclass__c0b3b66b1899f94f9c059c40b8f7e51e25c17db8():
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
                    self.name == other.name and
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'size'))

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
                self.name,
                self.size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            size,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'size', size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8f3fbd9bcc6b0a06c66418b8f1ae515e7e527b77',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('semantic_uop', True, True, None, True, True, None, False, None), 'instance', 'missing'"
            ", False), (('body', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('ds"
            "l_fingerprint', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('control'"
            ", True, True, None, True, True, None, False, None), 'instance', 'value', False), (('branch_flag', True, Tr"
            "ue, None, True, True, None, False, None), 'instance', 'value', False), (('also_uops', True, True, None, Tr"
            "ue, True, None, False, None), 'instance', 'value', False), (('stack', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.recipes', 'Recipe'),
    ),
)
def _process_dataclass__8f3fbd9bcc6b0a06c66418b8f1ae515e7e527b77():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__also_uops__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__branch_flag__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__control__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__dsl_fingerprint__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__stack__ = __dc_gen__spec__.fields[6].default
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
                    self.semantic_uop == other.semantic_uop and
                    self.body == other.body and
                    self.dsl_fingerprint == other.dsl_fingerprint and
                    self.control == other.control and
                    self.branch_flag == other.branch_flag and
                    self.also_uops == other.also_uops and
                    self.stack == other.stack
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('semantic_uop', 'body', 'dsl_fingerprint', 'control', 'branch_flag', 'also_uops', 'stack'))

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
                self.semantic_uop,
                self.body,
                self.dsl_fingerprint,
                self.control,
                self.branch_flag,
                self.also_uops,
                self.stack,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            semantic_uop,
            body,
            dsl_fingerprint=__dc_gen__init__default__dsl_fingerprint__,
            control=__dc_gen__init__default__control__,
            branch_flag=__dc_gen__init__default__branch_flag__,
            also_uops=__dc_gen__init__default__also_uops__,
            stack=__dc_gen__init__default__stack__,
        ):
            __dc_gen__object_setattr__(self, 'semantic_uop', semantic_uop)
            __dc_gen__object_setattr__(self, 'body', body)
            __dc_gen__object_setattr__(self, 'dsl_fingerprint', dsl_fingerprint)
            __dc_gen__object_setattr__(self, 'control', control)
            __dc_gen__object_setattr__(self, 'branch_flag', branch_flag)
            __dc_gen__object_setattr__(self, 'also_uops', also_uops)
            __dc_gen__object_setattr__(self, 'stack', stack)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='acc8adc98ecac5d8475a6401f3abce30224efa9f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('reason', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('detail', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False),"
            " ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.recognizer', 'Unrecognized'),
    ),
)
def _process_dataclass__acc8adc98ecac5d8475a6401f3abce30224efa9f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__detail__ = __dc_gen__spec__.fields[1].default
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
                    self.reason == other.reason and
                    self.detail == other.detail
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('reason', 'detail'))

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
                self.reason,
                self.detail,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            reason,
            detail=__dc_gen__init__default__detail__,
        ):
            __dc_gen__object_setattr__(self, 'reason', reason)
            __dc_gen__object_setattr__(self, 'detail', detail)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"reason={self.reason!r}, "
                f"detail={self.detail!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d42daa2f66647f8ec35eb20b139f88e474a52b1c',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('stack_inputs', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', False), (('values', True, True, None, True, False, None, False, None), 'instance', 'factory', False),"
            " (('opargs', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('inverts'"
            ", True, True, None, True, False, None, False, None), 'instance', 'factory', False)), False), ((False,), ()"
            ", ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.opinfo.recognizer', '_Env'),
    ),
)
def _process_dataclass__d42daa2f66647f8ec35eb20b139f88e474a52b1c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__factory__inverts__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__opargs__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__values__ = __dc_gen__spec__.fields[1].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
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
                    self.stack_inputs == other.stack_inputs and
                    self.values == other.values and
                    self.opargs == other.opargs and
                    self.inverts == other.inverts
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            stack_inputs,
            values=__dc_gen__HAS_DEFAULT_FACTORY__,
            opargs=__dc_gen__HAS_DEFAULT_FACTORY__,
            inverts=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.stack_inputs = stack_inputs
            self.values = __dc_gen__init__factory__values__() if values is __dc_gen__HAS_DEFAULT_FACTORY__ else values
            self.opargs = __dc_gen__init__factory__opargs__() if opargs is __dc_gen__HAS_DEFAULT_FACTORY__ else opargs
            self.inverts = __dc_gen__init__factory__inverts__() if inverts is __dc_gen__HAS_DEFAULT_FACTORY__ else inverts

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"stack_inputs={self.stack_inputs!r}, "
                f"values={self.values!r}, "
                f"opargs={self.opargs!r}, "
                f"inverts={self.inverts!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
