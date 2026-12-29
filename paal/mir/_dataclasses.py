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
    installer_sha1='f4535a16e1329ca0111d4b4b0e92944bec0ba539',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, True, None, False, False, False, Fa"
            "lse, False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('lhs', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rhs', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', False), (('op', True, True, None, True, False, N"
            "one, False, None), 'class_var', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Add'),
        ('paal.mir.nodes', 'And'),
        ('paal.mir.nodes', 'Div'),
        ('paal.mir.nodes', 'Mul'),
        ('paal.mir.nodes', 'Or'),
        ('paal.mir.nodes', 'Rem'),
        ('paal.mir.nodes', 'Sar'),
        ('paal.mir.nodes', 'Shl'),
        ('paal.mir.nodes', 'Shr'),
        ('paal.mir.nodes', 'Sub'),
        ('paal.mir.nodes', 'Udiv'),
        ('paal.mir.nodes', 'Urem'),
        ('paal.mir.nodes', 'Xor'),
    ),
)
def _process_dataclass__f4535a16e1329ca0111d4b4b0e92944bec0ba539():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'ty', 'lhs', 'rhs'))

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
    installer_sha1='cef668e3ef53310aed5c0d93f2e092fc9f8698b8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('size', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Alloc'),
    ),
)
def _process_dataclass__cef668e3ef53310aed5c0d93f2e092fc9f8698b8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__size__ = __dc_gen__spec__.fields[1].default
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
                    self.dst == other.dst and
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'size'))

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
                self.dst,
                self.size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            size=__dc_gen__init__default__size__,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'size', size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9b5fda993eb9034c663d2bdaf4534216ff716345',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('val', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Arg'),
    ),
)
def _process_dataclass__9b5fda993eb9034c663d2bdaf4534216ff716345():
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
                    self.ty == other.ty and
                    self.val == other.val
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ty', 'val'))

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
                self.ty,
                self.val,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ty,
            val,
        ):
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'val', val)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ty',
                'val',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}, "
                f"val={self.val!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3a81b4ed9f21092a778496df10a59c47cc380512',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('lhs', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('rhs', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('op', True, True, None, True, False, None,"
            " False, None), 'class_var', 'missing', False)), False), ((False,), (), ('add',), (False, False), ((), (), "
            "False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Bin'),
    ),
)
def _process_dataclass__3a81b4ed9f21092a778496df10a59c47cc380512():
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
                    self.dst == other.dst and
                    self.ty == other.ty and
                    self.lhs == other.lhs and
                    self.rhs == other.rhs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'ty', 'lhs', 'rhs'))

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
                self.dst,
                self.ty,
                self.lhs,
                self.rhs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            ty,
            lhs,
            rhs,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'lhs', lhs)
            __dc_gen__object_setattr__(self, 'rhs', rhs)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'ty',
                'lhs',
                'rhs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"ty={self.ty!r}, "
                f"lhs={self.lhs!r}, "
                f"rhs={self.rhs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d7f3e3f758219185bcbce5016d5d3fa4d3abef2d',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, 'auto', False, False, False, Fal"
            "se, False, False), ((('label', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('insts', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('t"
            "erm', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('cold', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', False), (('loop', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, F"
            "alse), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Block'),
    ),
)
def _process_dataclass__d7f3e3f758219185bcbce5016d5d3fa4d3abef2d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cold__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__loop__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__term__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__factory__insts__ = __dc_gen__spec__.fields[1].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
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
                    self.label == other.label and
                    self.insts == other.insts and
                    self.term == other.term and
                    self.cold == other.cold and
                    self.loop == other.loop
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            label,
            insts=__dc_gen__HAS_DEFAULT_FACTORY__,
            term=__dc_gen__init__default__term__,
            cold=__dc_gen__init__default__cold__,
            loop=__dc_gen__init__default__loop__,
        ):
            self.label = label
            self.insts = __dc_gen__init__factory__insts__() if insts is __dc_gen__HAS_DEFAULT_FACTORY__ else insts
            self.term = term
            self.cold = cold
            self.loop = loop

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'label',
                'insts',
                'term',
                'cold',
                'loop',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"label={self.label!r}")
            if (s := __dc_gen__short_repr__(self.insts)) is not None:
                parts.append(f"insts={s}")
            if (v := self.term) is not None:
                parts.append(f"term={v!r}")
            parts.append(f"cold={self.cold!r}")
            parts.append(f"loop={self.loop!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cf05aa9673cf654ea73a9e017e811809a5671329',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fn', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('args', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('cc', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), Fal"
            "se, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Call'),
    ),
)
def _process_dataclass__cf05aa9673cf654ea73a9e017e811809a5671329():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cc__ = __dc_gen__spec__.fields[4].default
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
                    self.dst == other.dst and
                    self.ty == other.ty and
                    self.fn == other.fn and
                    self.args == other.args and
                    self.cc == other.cc
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'ty', 'fn', 'args', 'cc'))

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
                self.dst,
                self.ty,
                self.fn,
                self.args,
                self.cc,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            ty,
            fn,
            args,
            cc=__dc_gen__init__default__cc__,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'fn', fn)
            __dc_gen__object_setattr__(self, 'args', args)
            __dc_gen__object_setattr__(self, 'cc', cc)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'ty',
                'fn',
                'args',
                'cc',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"ty={self.ty!r}, "
                f"fn={self.fn!r}, "
                f"args={self.args!r}, "
                f"cc={self.cc!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d4189377dd4233e05d3579c1838ef220070841aa',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('addr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('packed', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'CasB'),
    ),
)
def _process_dataclass__d4189377dd4233e05d3579c1838ef220070841aa():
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
                    self.dst == other.dst and
                    self.addr == other.addr and
                    self.packed == other.packed
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'addr', 'packed'))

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
                self.dst,
                self.addr,
                self.packed,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            addr,
            packed,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'packed', packed)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'addr',
                'packed',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"addr={self.addr!r}, "
                f"packed={self.packed!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dbc6e3a5dedad41f6832e6472c68d4c8bc03f8b4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('op', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('lhs', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('rhs', True, True, None, True, False, None,"
            " False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, False), ((), (), F"
            "alse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Cmp'),
    ),
)
def _process_dataclass__dbc6e3a5dedad41f6832e6472c68d4c8bc03f8b4():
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
                    self.dst == other.dst and
                    self.ty == other.ty and
                    self.op == other.op and
                    self.lhs == other.lhs and
                    self.rhs == other.rhs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'ty', 'op', 'lhs', 'rhs'))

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
                self.dst,
                self.ty,
                self.op,
                self.lhs,
                self.rhs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            ty,
            op,
            lhs,
            rhs,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'lhs', lhs)
            __dc_gen__object_setattr__(self, 'rhs', rhs)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'ty',
                'op',
                'lhs',
                'rhs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"ty={self.ty!r}, "
                f"op={self.op!r}, "
                f"lhs={self.lhs!r}, "
                f"rhs={self.rhs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4e6c83e407be6cac9aaf66f3cfbe71061fe82082',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('site_id', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('handle"
            "r', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ctx', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('vals', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', False), (('handler_sym', True, True, None, True, False, N"
            "one, False, None), 'instance', 'value', False), (('handler_off', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'value', False), (('handler_indirect', True, True, None, True, False, None, False, N"
            "one), 'instance', 'value', False), (('ctx_sym', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'value', False), (('ctx_off', True, True, None, True, False, None, False, None), 'instance', 'value',"
            " False), (('ctx_indirect', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            " (('sparse_regs', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False),"
            " ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'ColdCall'),
    ),
)
def _process_dataclass__4e6c83e407be6cac9aaf66f3cfbe71061fe82082():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ctx_indirect__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__ctx_off__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__ctx_sym__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__handler_indirect__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__handler_off__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__handler_sym__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__sparse_regs__ = __dc_gen__spec__.fields[11].default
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
                    self.dst == other.dst and
                    self.site_id == other.site_id and
                    self.handler == other.handler and
                    self.ctx == other.ctx and
                    self.vals == other.vals and
                    self.handler_sym == other.handler_sym and
                    self.handler_off == other.handler_off and
                    self.handler_indirect == other.handler_indirect and
                    self.ctx_sym == other.ctx_sym and
                    self.ctx_off == other.ctx_off and
                    self.ctx_indirect == other.ctx_indirect and
                    self.sparse_regs == other.sparse_regs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'site_id', 'handler', 'ctx', 'vals', 'handler_sym', 'handler_off', 'handler_indirect', 'ctx_sym', 'ctx_off', 'ctx_indirect', 'sparse_regs'))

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
                self.dst,
                self.site_id,
                self.handler,
                self.ctx,
                self.vals,
                self.handler_sym,
                self.handler_off,
                self.handler_indirect,
                self.ctx_sym,
                self.ctx_off,
                self.ctx_indirect,
                self.sparse_regs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            site_id,
            handler,
            ctx,
            vals,
            handler_sym=__dc_gen__init__default__handler_sym__,
            handler_off=__dc_gen__init__default__handler_off__,
            handler_indirect=__dc_gen__init__default__handler_indirect__,
            ctx_sym=__dc_gen__init__default__ctx_sym__,
            ctx_off=__dc_gen__init__default__ctx_off__,
            ctx_indirect=__dc_gen__init__default__ctx_indirect__,
            sparse_regs=__dc_gen__init__default__sparse_regs__,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'site_id', site_id)
            __dc_gen__object_setattr__(self, 'handler', handler)
            __dc_gen__object_setattr__(self, 'ctx', ctx)
            __dc_gen__object_setattr__(self, 'vals', vals)
            __dc_gen__object_setattr__(self, 'handler_sym', handler_sym)
            __dc_gen__object_setattr__(self, 'handler_off', handler_off)
            __dc_gen__object_setattr__(self, 'handler_indirect', handler_indirect)
            __dc_gen__object_setattr__(self, 'ctx_sym', ctx_sym)
            __dc_gen__object_setattr__(self, 'ctx_off', ctx_off)
            __dc_gen__object_setattr__(self, 'ctx_indirect', ctx_indirect)
            __dc_gen__object_setattr__(self, 'sparse_regs', sparse_regs)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'site_id',
                'handler',
                'ctx',
                'vals',
                'handler_sym',
                'handler_off',
                'handler_indirect',
                'ctx_sym',
                'ctx_off',
                'ctx_indirect',
                'sparse_regs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"site_id={self.site_id!r}, "
                f"handler={self.handler!r}, "
                f"ctx={self.ctx!r}, "
                f"vals={self.vals!r}, "
                f"handler_sym={self.handler_sym!r}, "
                f"handler_off={self.handler_off!r}, "
                f"handler_indirect={self.handler_indirect!r}, "
                f"ctx_sym={self.ctx_sym!r}, "
                f"ctx_off={self.ctx_off!r}, "
                f"ctx_indirect={self.ctx_indirect!r}, "
                f"sparse_regs={self.sparse_regs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='68d7a72afff386094dd03459d1c5fe8e86b44c4b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('site_id', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('handler', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ct"
            "x', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('vals', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('handler_sym', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', False), (('handler_off', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'value', False), (('handler_indirect', True, True, None, True, False,"
            " None, False, None), 'instance', 'value', False), (('ctx_sym', True, True, None, True, False, None, False,"
            " None), 'instance', 'value', False), (('ctx_off', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'value', False), (('ctx_indirect', True, True, None, True, False, None, False, None), 'instance', '"
            "value', False), (('sparse_regs', True, True, None, True, False, None, False, None), 'instance', 'value', F"
            "alse)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'ColdExit'),
    ),
)
def _process_dataclass__68d7a72afff386094dd03459d1c5fe8e86b44c4b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ctx_indirect__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__ctx_off__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__ctx_sym__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__handler_indirect__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__handler_off__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__handler_sym__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__sparse_regs__ = __dc_gen__spec__.fields[10].default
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
                    self.site_id == other.site_id and
                    self.handler == other.handler and
                    self.ctx == other.ctx and
                    self.vals == other.vals and
                    self.handler_sym == other.handler_sym and
                    self.handler_off == other.handler_off and
                    self.handler_indirect == other.handler_indirect and
                    self.ctx_sym == other.ctx_sym and
                    self.ctx_off == other.ctx_off and
                    self.ctx_indirect == other.ctx_indirect and
                    self.sparse_regs == other.sparse_regs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('site_id', 'handler', 'ctx', 'vals', 'handler_sym', 'handler_off', 'handler_indirect', 'ctx_sym', 'ctx_off', 'ctx_indirect', 'sparse_regs'))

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
                self.site_id,
                self.handler,
                self.ctx,
                self.vals,
                self.handler_sym,
                self.handler_off,
                self.handler_indirect,
                self.ctx_sym,
                self.ctx_off,
                self.ctx_indirect,
                self.sparse_regs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            site_id,
            handler,
            ctx,
            vals,
            handler_sym=__dc_gen__init__default__handler_sym__,
            handler_off=__dc_gen__init__default__handler_off__,
            handler_indirect=__dc_gen__init__default__handler_indirect__,
            ctx_sym=__dc_gen__init__default__ctx_sym__,
            ctx_off=__dc_gen__init__default__ctx_off__,
            ctx_indirect=__dc_gen__init__default__ctx_indirect__,
            sparse_regs=__dc_gen__init__default__sparse_regs__,
        ):
            __dc_gen__object_setattr__(self, 'site_id', site_id)
            __dc_gen__object_setattr__(self, 'handler', handler)
            __dc_gen__object_setattr__(self, 'ctx', ctx)
            __dc_gen__object_setattr__(self, 'vals', vals)
            __dc_gen__object_setattr__(self, 'handler_sym', handler_sym)
            __dc_gen__object_setattr__(self, 'handler_off', handler_off)
            __dc_gen__object_setattr__(self, 'handler_indirect', handler_indirect)
            __dc_gen__object_setattr__(self, 'ctx_sym', ctx_sym)
            __dc_gen__object_setattr__(self, 'ctx_off', ctx_off)
            __dc_gen__object_setattr__(self, 'ctx_indirect', ctx_indirect)
            __dc_gen__object_setattr__(self, 'sparse_regs', sparse_regs)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'site_id',
                'handler',
                'ctx',
                'vals',
                'handler_sym',
                'handler_off',
                'handler_indirect',
                'ctx_sym',
                'ctx_off',
                'ctx_indirect',
                'sparse_regs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"site_id={self.site_id!r}, "
                f"handler={self.handler!r}, "
                f"ctx={self.ctx!r}, "
                f"vals={self.vals!r}, "
                f"handler_sym={self.handler_sym!r}, "
                f"handler_off={self.handler_off!r}, "
                f"handler_indirect={self.handler_indirect!r}, "
                f"ctx_sym={self.ctx_sym!r}, "
                f"ctx_off={self.ctx_off!r}, "
                f"ctx_indirect={self.ctx_indirect!r}, "
                f"sparse_regs={self.sparse_regs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a3799dc33ca4bb6e2570c9501f2276566b3fabdf',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('dst', True, True, None, True, False, None, False, None), 'class_var', 'value', False"
            "), (('text', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('heading'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Comment'),
    ),
)
def _process_dataclass__a3799dc33ca4bb6e2570c9501f2276566b3fabdf():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__heading__ = __dc_gen__spec__.fields[2].default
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
                    self.text == other.text and
                    self.heading == other.heading
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('text', 'heading'))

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
                self.text,
                self.heading,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            text,
            heading=__dc_gen__init__default__heading__,
        ):
            __dc_gen__object_setattr__(self, 'text', text)
            __dc_gen__object_setattr__(self, 'heading', heading)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'text',
                'heading',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"text={self.text!r}, "
                f"heading={self.heading!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e3cc4f4f78eeee35451486a6e1eee27bf0090045',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, True, False, False, False, "
            "False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Const'),
    ),
)
def _process_dataclass__e3cc4f4f78eeee35451486a6e1eee27bf0090045():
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
                    self.value == other.value
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value',))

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
            try:
                return self.__dc_gen__cached_hash__
            except AttributeError:
                pass
            h = hash((
                self.value,
            ))
            __dc_gen__object_setattr__(self, '__dc_gen__cached_hash__', h)
            return h

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
        ):
            __dc_gen__object_setattr__(self, 'value', value)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='10744048ac698546570e2f38e4ddfc77ad1d9f60',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('op', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('src', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Fal"
            "se), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Conv'),
    ),
)
def _process_dataclass__10744048ac698546570e2f38e4ddfc77ad1d9f60():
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
                    self.dst == other.dst and
                    self.ty == other.ty and
                    self.op == other.op and
                    self.src == other.src
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'ty', 'op', 'src'))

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
                self.dst,
                self.ty,
                self.op,
                self.src,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            ty,
            op,
            src,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'src', src)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'ty',
                'op',
                'src',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"ty={self.ty!r}, "
                f"op={self.op!r}, "
                f"src={self.src!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='082d1b03e1edef3ccf28bace350598a609c6cc67',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('src', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add"
            "',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Copy'),
    ),
)
def _process_dataclass__082d1b03e1edef3ccf28bace350598a609c6cc67():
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
                    self.dst == other.dst and
                    self.ty == other.ty and
                    self.src == other.src
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'ty', 'src'))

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
                self.dst,
                self.ty,
                self.src,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            ty,
            src,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'src', src)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'ty',
                'src',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"ty={self.ty!r}, "
                f"src={self.src!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d4b9aa0b418f3424481ecd636d65b577fcd456f8',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('ret', True, True, None, True, False, None, False, None), 'instance', 'missing', 'or_none'), (('par"
            "ams', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('blocks', True"
            ", True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('meta', True, True, None"
            ", True, False, None, False, None), 'instance', 'factory', 'short')), False), ((False,), (), ('set_none',),"
            " (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Function'),
    ),
)
def _process_dataclass__d4b9aa0b418f3424481ecd636d65b577fcd456f8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__factory__blocks__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__meta__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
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
                    self.ret == other.ret and
                    self.params == other.params and
                    self.blocks == other.blocks and
                    self.meta == other.meta
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            ret,
            params,
            blocks=__dc_gen__HAS_DEFAULT_FACTORY__,
            meta=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.name = name
            self.ret = ret
            self.params = params
            self.blocks = __dc_gen__init__factory__blocks__() if blocks is __dc_gen__HAS_DEFAULT_FACTORY__ else blocks
            self.meta = __dc_gen__init__factory__meta__() if meta is __dc_gen__HAS_DEFAULT_FACTORY__ else meta

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'ret',
                'params',
                'blocks',
                'meta',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"name={self.name!r}")
            if (v := self.ret) is not None:
                parts.append(f"ret={v!r}")
            if (s := __dc_gen__short_repr__(self.params)) is not None:
                parts.append(f"params={s}")
            if (s := __dc_gen__short_repr__(self.blocks)) is not None:
                parts.append(f"blocks={s}")
            if (s := __dc_gen__short_repr__(self.meta)) is not None:
                parts.append(f"meta={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='125756ea0b5b3b9176e36b3e31852bd710ccabae',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, True, False, False, False, "
            "False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'GlobalSym'),
        ('paal.mir.nodes', 'Temp'),
    ),
)
def _process_dataclass__125756ea0b5b3b9176e36b3e31852bd710ccabae():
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
            try:
                return self.__dc_gen__cached_hash__
            except AttributeError:
                pass
            h = hash((
                self.name,
            ))
            __dc_gen__object_setattr__(self, '__dc_gen__cached_hash__', h)
            return h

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
    installer_sha1='1596bc5c2b1cf43f309dde0611ea0c2735100b8b',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, True, None, False, False, False, Fa"
            "lse, False, False), (), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (Fal"
            "se,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Inst'),
        ('paal.mir.nodes', 'Term'),
        ('paal.mir.nodes', 'Value'),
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
    installer_sha1='5db973d92d8d9807426168df37a4978cbdc9dfee',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('target', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (N"
            "one,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Jmp'),
    ),
)
def _process_dataclass__5db973d92d8d9807426168df37a4978cbdc9dfee():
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
                    self.target == other.target
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('target',))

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
                self.target,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            target,
        ):
            __dc_gen__object_setattr__(self, 'target', target)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'target',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"target={self.target!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='05dfae273c9b530d983c2e995cf19cb6a217bb12',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cond', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('if_true', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('if_fa"
            "lse', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,)"
            ", (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Jnz'),
    ),
)
def _process_dataclass__05dfae273c9b530d983c2e995cf19cb6a217bb12():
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
                    self.cond == other.cond and
                    self.if_true == other.if_true and
                    self.if_false == other.if_false
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cond', 'if_true', 'if_false'))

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
                self.cond,
                self.if_true,
                self.if_false,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cond,
            if_true,
            if_false,
        ):
            __dc_gen__object_setattr__(self, 'cond', cond)
            __dc_gen__object_setattr__(self, 'if_true', if_true)
            __dc_gen__object_setattr__(self, 'if_false', if_false)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cond',
                'if_true',
                'if_false',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cond={self.cond!r}, "
                f"if_true={self.if_true!r}, "
                f"if_false={self.if_false!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f62ad5a0d3992479dc4d389191571c307aa85fc7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addr', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('op', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False), (('atomic', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), F"
            "alse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Load'),
    ),
)
def _process_dataclass__f62ad5a0d3992479dc4d389191571c307aa85fc7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__atomic__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__op__ = __dc_gen__spec__.fields[3].default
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
                    self.dst == other.dst and
                    self.ty == other.ty and
                    self.addr == other.addr and
                    self.op == other.op and
                    self.atomic == other.atomic
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'ty', 'addr', 'op', 'atomic'))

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
                self.dst,
                self.ty,
                self.addr,
                self.op,
                self.atomic,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            ty,
            addr,
            op=__dc_gen__init__default__op__,
            atomic=__dc_gen__init__default__atomic__,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'atomic', atomic)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'ty',
                'addr',
                'op',
                'atomic',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"ty={self.ty!r}, "
                f"addr={self.addr!r}, "
                f"op={self.op!r}, "
                f"atomic={self.atomic!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2bd899703ec0d320de611fe59396e842da96cf16',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('args', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('observes_"
            "frame', True, True, None, True, False, None, False, None), 'class_var', 'value', False)), False), ((False,"
            "), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Macro'),
    ),
)
def _process_dataclass__2bd899703ec0d320de611fe59396e842da96cf16():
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
                    self.dst == other.dst and
                    self.args == other.args
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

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

        def __hash__(self):
            return hash((
                self.dst,
                self.args,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            args,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'args', args)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'args',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"args={self.args!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3b15ef9ee4b9e6f04e6af7dc3ea902e09a635b5c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('temp', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Param'),
    ),
)
def _process_dataclass__3b15ef9ee4b9e6f04e6af7dc3ea902e09a635b5c():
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
                    self.ty == other.ty and
                    self.temp == other.temp
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ty', 'temp'))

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
                self.ty,
                self.temp,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ty,
            temp,
        ):
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'temp', temp)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ty',
                'temp',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}, "
                f"temp={self.temp!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='059a3243bea9c3309469c7baf87517217369ed06',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('incoming', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Phi'),
    ),
)
def _process_dataclass__059a3243bea9c3309469c7baf87517217369ed06():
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
                    self.dst == other.dst and
                    self.ty == other.ty and
                    self.incoming == other.incoming
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst', 'ty', 'incoming'))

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
                self.dst,
                self.ty,
                self.incoming,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
            ty,
            incoming,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'incoming', incoming)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
                'ty',
                'incoming',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}, "
                f"ty={self.ty!r}, "
                f"incoming={self.incoming!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a0b07b52413a799c3f513539d2d7c369095b1880',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Ret'),
    ),
)
def _process_dataclass__a0b07b52413a799c3f513539d2d7c369095b1880():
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
                    self.value == other.value
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value',))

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
                self.value,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
        ):
            __dc_gen__object_setattr__(self, 'value', value)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1cf98b5a261e5f0b889b18d8a38ca1e9f8c31272',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'RetAddr'),
    ),
)
def _process_dataclass__1cf98b5a261e5f0b889b18d8a38ca1e9f8c31272():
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
                    self.dst == other.dst
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('dst',))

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
                self.dst,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            dst,
        ):
            __dc_gen__object_setattr__(self, 'dst', dst)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'dst',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"dst={self.dst!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e732ea5afdf21931fae051b7e500901b4b593fdb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('dst', True, True, None, True, False, None, False, None), 'class_var', 'value', False),"
            " (('ty', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('val', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('addr', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('op', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False), (('atomic', True, True, None, True, False, None, False, None),"
            " 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), ()"
            ", (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.nodes', 'Store'),
    ),
)
def _process_dataclass__e732ea5afdf21931fae051b7e500901b4b593fdb():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__atomic__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__op__ = __dc_gen__spec__.fields[4].default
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
                    self.ty == other.ty and
                    self.val == other.val and
                    self.addr == other.addr and
                    self.op == other.op and
                    self.atomic == other.atomic
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ty', 'val', 'addr', 'op', 'atomic'))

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
                self.ty,
                self.val,
                self.addr,
                self.op,
                self.atomic,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ty,
            val,
            addr,
            op=__dc_gen__init__default__op__,
            atomic=__dc_gen__init__default__atomic__,
        ):
            __dc_gen__object_setattr__(self, 'ty', ty)
            __dc_gen__object_setattr__(self, 'val', val)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'atomic', atomic)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ty',
                'val',
                'addr',
                'op',
                'atomic',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ty={self.ty!r}, "
                f"val={self.val!r}, "
                f"addr={self.addr!r}, "
                f"op={self.op!r}, "
                f"atomic={self.atomic!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='da4c473d6fef677e3ae98eab2d4cb9ffde2ccc4c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('data', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('asm', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('stackmap"
            "s', True, True, None, True, False, None, False, None), 'instance', 'value', False)), 'short'), ((False,), "
            "(), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.mir.textstage', 'TextStageResult'),
    ),
)
def _process_dataclass__da4c473d6fef677e3ae98eab2d4cb9ffde2ccc4c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__stackmaps__ = __dc_gen__spec__.fields[2].default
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
                    self.data == other.data and
                    self.asm == other.asm and
                    self.stackmaps == other.stackmaps
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('data', 'asm', 'stackmaps'))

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
                self.data,
                self.asm,
                self.stackmaps,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            data,
            asm,
            stackmaps=__dc_gen__init__default__stackmaps__,
        ):
            __dc_gen__object_setattr__(self, 'data', data)
            __dc_gen__object_setattr__(self, 'asm', asm)
            __dc_gen__object_setattr__(self, 'stackmaps', stackmaps)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'data',
                'asm',
                'stackmaps',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.data)) is not None:
                parts.append(f"data={s}")
            if (s := __dc_gen__short_repr__(self.asm)) is not None:
                parts.append(f"asm={s}")
            if (s := __dc_gen__short_repr__(self.stackmaps)) is not None:
                parts.append(f"stackmaps={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
