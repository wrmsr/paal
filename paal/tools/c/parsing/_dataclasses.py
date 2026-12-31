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
    installer_sha1='176e0a1b836371b46fa31862fcd15c10d6ddf571',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('target', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ("
            "(False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'AlignasSpec'),
        ('paal.tools.c.parsing.ast', 'AlignofExpr'),
        ('paal.tools.c.parsing.ast', 'ComputedGotoStmt'),
        ('paal.tools.c.parsing.ast', 'SizeofExpr'),
    ),
)
def _process_dataclass__176e0a1b836371b46fa31862fcd15c10d6ddf571():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.target == other.target and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('target', 'span'))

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
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            target,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'target', target)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'target',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"target={self.target!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4e2927f8481771d8496817a0f7ab3f4155ebaa6b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('inner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('size', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('is_stati"
            "c', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('is_vla_star', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('quals', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False), (('span', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), Fal"
            "se, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'ArrayDeclarator'),
    ),
)
def _process_dataclass__4e2927f8481771d8496817a0f7ab3f4155ebaa6b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__is_static__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__is_vla_star__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__quals__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__size__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[5].default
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
                    self.inner == other.inner and
                    self.size == other.size and
                    self.is_static == other.is_static and
                    self.is_vla_star == other.is_vla_star and
                    self.quals == other.quals and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('inner', 'size', 'is_static', 'is_vla_star', 'quals', 'span'))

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
                self.inner,
                self.size,
                self.is_static,
                self.is_vla_star,
                self.quals,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            inner,
            size=__dc_gen__init__default__size__,
            is_static=__dc_gen__init__default__is_static__,
            is_vla_star=__dc_gen__init__default__is_vla_star__,
            quals=__dc_gen__init__default__quals__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'inner', inner)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'is_static', is_static)
            __dc_gen__object_setattr__(self, 'is_vla_star', is_vla_star)
            __dc_gen__object_setattr__(self, 'quals', quals)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'inner',
                'size',
                'is_static',
                'is_vla_star',
                'quals',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"inner={self.inner!r}, "
                f"size={self.size!r}, "
                f"is_static={self.is_static!r}, "
                f"is_vla_star={self.is_vla_star!r}, "
                f"quals={self.quals!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='590e10ac6dbd70ac4288b02c7b257b7bb761e6f3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('constraint', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('expr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('s"
            "ymbolic_name', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'AsmOperand'),
    ),
)
def _process_dataclass__590e10ac6dbd70ac4288b02c7b257b7bb761e6f3():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__symbolic_name__ = __dc_gen__spec__.fields[2].default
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
                    self.constraint == other.constraint and
                    self.expr == other.expr and
                    self.symbolic_name == other.symbolic_name
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('constraint', 'expr', 'symbolic_name'))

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
                self.constraint,
                self.expr,
                self.symbolic_name,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            constraint,
            expr,
            symbolic_name=__dc_gen__init__default__symbolic_name__,
        ):
            __dc_gen__object_setattr__(self, 'constraint', constraint)
            __dc_gen__object_setattr__(self, 'expr', expr)
            __dc_gen__object_setattr__(self, 'symbolic_name', symbolic_name)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'constraint',
                'expr',
                'symbolic_name',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"constraint={self.constraint!r}, "
                f"expr={self.expr!r}, "
                f"symbolic_name={self.symbolic_name!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ffb085561a6d058ff394f76172f8b503894d982c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('template', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('is_volatile', True, True, None, True, False, None, False, None), 'instance', 'value', False), ("
            "('is_goto', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('outputs', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False), (('inputs', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False), (('clobbers', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False), (('goto_labels', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False), (('span', True, True, None, True, False, None, False, None), '"
            "instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), "
            "(False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'AsmStmt'),
    ),
)
def _process_dataclass__ffb085561a6d058ff394f76172f8b503894d982c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__clobbers__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__goto_labels__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__inputs__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__is_goto__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__is_volatile__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__outputs__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[7].default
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
                    self.template == other.template and
                    self.is_volatile == other.is_volatile and
                    self.is_goto == other.is_goto and
                    self.outputs == other.outputs and
                    self.inputs == other.inputs and
                    self.clobbers == other.clobbers and
                    self.goto_labels == other.goto_labels and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('template', 'is_volatile', 'is_goto', 'outputs', 'inputs', 'clobbers', 'goto_labels', 'span'))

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
                self.template,
                self.is_volatile,
                self.is_goto,
                self.outputs,
                self.inputs,
                self.clobbers,
                self.goto_labels,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            template,
            is_volatile=__dc_gen__init__default__is_volatile__,
            is_goto=__dc_gen__init__default__is_goto__,
            outputs=__dc_gen__init__default__outputs__,
            inputs=__dc_gen__init__default__inputs__,
            clobbers=__dc_gen__init__default__clobbers__,
            goto_labels=__dc_gen__init__default__goto_labels__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'template', template)
            __dc_gen__object_setattr__(self, 'is_volatile', is_volatile)
            __dc_gen__object_setattr__(self, 'is_goto', is_goto)
            __dc_gen__object_setattr__(self, 'outputs', outputs)
            __dc_gen__object_setattr__(self, 'inputs', inputs)
            __dc_gen__object_setattr__(self, 'clobbers', clobbers)
            __dc_gen__object_setattr__(self, 'goto_labels', goto_labels)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'template',
                'is_volatile',
                'is_goto',
                'outputs',
                'inputs',
                'clobbers',
                'goto_labels',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"template={self.template!r}, "
                f"is_volatile={self.is_volatile!r}, "
                f"is_goto={self.is_goto!r}, "
                f"outputs={self.outputs!r}, "
                f"inputs={self.inputs!r}, "
                f"clobbers={self.clobbers!r}, "
                f"goto_labels={self.goto_labels!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3e2e04af61454543308699232541c0ca9f11f707',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('op', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('target', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('value',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('span', True, True, N"
            "one, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'AssignExpr'),
    ),
)
def _process_dataclass__3e2e04af61454543308699232541c0ca9f11f707():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[3].default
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
                    self.op == other.op and
                    self.target == other.target and
                    self.value == other.value and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('op', 'target', 'value', 'span'))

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
                self.op,
                self.target,
                self.value,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            op,
            target,
            value,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'target', target)
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'op',
                'target',
                'value',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"op={self.op!r}, "
                f"target={self.target!r}, "
                f"value={self.value!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='508c222b79c3020443b2805c3da03eb7f22f7c3a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('type_name', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False)"
            ", ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'AtomicTypeSpec'),
    ),
)
def _process_dataclass__508c222b79c3020443b2805c3da03eb7f22f7c3a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.type_name == other.type_name and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('type_name', 'span'))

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
                self.type_name,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            type_name,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'type_name', type_name)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type_name',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type_name={self.type_name!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6500e40837bdffac5d4df073f18ef2223cc01d28',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('op', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('left', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('right', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('span', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False,"
            " False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'BinaryExpr'),
    ),
)
def _process_dataclass__6500e40837bdffac5d4df073f18ef2223cc01d28():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[3].default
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
                    self.op == other.op and
                    self.left == other.left and
                    self.right == other.right and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('op', 'left', 'right', 'span'))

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
                self.op,
                self.left,
                self.right,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            op,
            left,
            right,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'left', left)
            __dc_gen__object_setattr__(self, 'right', right)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'op',
                'left',
                'right',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"op={self.op!r}, "
                f"left={self.left!r}, "
                f"right={self.right!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1e2e002d8360546f332d11b8304a9dc0671ea8d1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'BreakStmt'),
        ('paal.tools.c.parsing.ast', 'ContinueStmt'),
        ('paal.tools.c.parsing.ast', 'EmptyStmt'),
    ),
)
def _process_dataclass__1e2e002d8360546f332d11b8304a9dc0671ea8d1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[0].default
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
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('span',))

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
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c9d89ae3662b577cfca2a44fdd3d163d589930dd',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('type_name', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('path', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sp"
            "an', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'BuiltinOffsetofExpr'),
    ),
)
def _process_dataclass__c9d89ae3662b577cfca2a44fdd3d163d589930dd():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.type_name == other.type_name and
                    self.path == other.path and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('type_name', 'path', 'span'))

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
                self.type_name,
                self.path,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            type_name,
            path,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'type_name', type_name)
            __dc_gen__object_setattr__(self, 'path', path)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type_name',
                'path',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type_name={self.type_name!r}, "
                f"path={self.path!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='843ff7a3e32e7d511a940a95572209c028e3a212',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'BuiltinTypeSpec'),
        ('paal.tools.c.parsing.ast', 'FieldDesignator'),
        ('paal.tools.c.parsing.ast', 'IdentExpr'),
        ('paal.tools.c.parsing.ast', 'TypedefNameSpec'),
    ),
)
def _process_dataclass__843ff7a3e32e7d511a940a95572209c028e3a212():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'span'))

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
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e55f8f995d740118bf03143dfca4ae98c208011a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('type_a', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('type_b', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('spa"
            "n', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ()"
            ", ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'BuiltinTypesCompatExpr'),
    ),
)
def _process_dataclass__e55f8f995d740118bf03143dfca4ae98c208011a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.type_a == other.type_a and
                    self.type_b == other.type_b and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('type_a', 'type_b', 'span'))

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
                self.type_a,
                self.type_b,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            type_a,
            type_b,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'type_a', type_a)
            __dc_gen__object_setattr__(self, 'type_b', type_b)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type_a',
                'type_b',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type_a={self.type_a!r}, "
                f"type_b={self.type_b!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='35e14c7c501d449f02cc09da08af82a7715464ab',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('ap', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('type_name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('span"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'BuiltinVaArgExpr'),
    ),
)
def _process_dataclass__35e14c7c501d449f02cc09da08af82a7715464ab():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.ap == other.ap and
                    self.type_name == other.type_name and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ap', 'type_name', 'span'))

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
                self.ap,
                self.type_name,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ap,
            type_name,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'ap', ap)
            __dc_gen__object_setattr__(self, 'type_name', type_name)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ap',
                'type_name',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ap={self.ap!r}, "
                f"type_name={self.type_name!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='34e48544590d230767bbf7d5f9d59844ae74d934',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('callee', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('args', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('span', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('"
            "add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'CallExpr'),
    ),
)
def _process_dataclass__34e48544590d230767bbf7d5f9d59844ae74d934():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__args__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.callee == other.callee and
                    self.args == other.args and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('callee', 'args', 'span'))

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
                self.callee,
                self.args,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            callee,
            args=__dc_gen__init__default__args__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'callee', callee)
            __dc_gen__object_setattr__(self, 'args', args)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'callee',
                'args',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"callee={self.callee!r}, "
                f"args={self.args!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0bb804e8a88b8edd003e49d5b79cc222ac2ced60',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('stmt', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('end_va"
            "lue', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('span', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (F"
            "alse, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'CaseStmt'),
    ),
)
def _process_dataclass__0bb804e8a88b8edd003e49d5b79cc222ac2ced60():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__end_value__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[3].default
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
                    self.value == other.value and
                    self.stmt == other.stmt and
                    self.end_value == other.end_value and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value', 'stmt', 'end_value', 'span'))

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
                self.stmt,
                self.end_value,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            stmt,
            end_value=__dc_gen__init__default__end_value__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'stmt', stmt)
            __dc_gen__object_setattr__(self, 'end_value', end_value)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'stmt',
                'end_value',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"stmt={self.stmt!r}, "
                f"end_value={self.end_value!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='81663aefdc21b9fc84049964ba8839b8fb7f083d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('type_name', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('expr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sp"
            "an', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'CastExpr'),
        ('paal.tools.c.parsing.ast', 'GenericAssoc'),
    ),
)
def _process_dataclass__81663aefdc21b9fc84049964ba8839b8fb7f083d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.type_name == other.type_name and
                    self.expr == other.expr and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('type_name', 'expr', 'span'))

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
                self.type_name,
                self.expr,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            type_name,
            expr,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'type_name', type_name)
            __dc_gen__object_setattr__(self, 'expr', expr)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type_name',
                'expr',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type_name={self.type_name!r}, "
                f"expr={self.expr!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0118035dc92f561c27e1c7da436ef59f6bf0004f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('raw', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'CharLitExpr'),
        ('paal.tools.c.parsing.ast', 'FloatLitExpr'),
        ('paal.tools.c.parsing.ast', 'IntLitExpr'),
    ),
)
def _process_dataclass__0118035dc92f561c27e1c7da436ef59f6bf0004f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.raw == other.raw and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('raw', 'span'))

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
                self.raw,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            raw,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'raw', raw)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'raw',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"raw={self.raw!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a7990a65eec4b747a375f29af7d8b0ca78a383b7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('exprs', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'CommaExpr'),
    ),
)
def _process_dataclass__a7990a65eec4b747a375f29af7d8b0ca78a383b7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.exprs == other.exprs and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('exprs', 'span'))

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
                self.exprs,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            exprs,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'exprs', exprs)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'exprs',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"exprs={self.exprs!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dabc6d0d1822c9c94269a7d3d1a64def49cf79ee',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('type_name', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('init', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sp"
            "an', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'CompoundLitExpr'),
    ),
)
def _process_dataclass__dabc6d0d1822c9c94269a7d3d1a64def49cf79ee():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.type_name == other.type_name and
                    self.init == other.init and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('type_name', 'init', 'span'))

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
                self.type_name,
                self.init,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            type_name,
            init,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'type_name', type_name)
            __dc_gen__object_setattr__(self, 'init', init)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type_name',
                'init',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type_name={self.type_name!r}, "
                f"init={self.init!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c785db74b50d52d3dc1a46844cfa1134a66a188e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('items', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'CompoundStmt'),
        ('paal.tools.c.parsing.ast', 'InitList'),
    ),
)
def _process_dataclass__c785db74b50d52d3dc1a46844cfa1134a66a188e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__items__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.items == other.items and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('items', 'span'))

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
                self.items,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            items=__dc_gen__init__default__items__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'items', items)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'items',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"items={self.items!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1df11b2e064866a6fdb73e8e8f7370f41767a142',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('specs', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('declarators', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('s"
            "pan', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), "
            "(), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'DeclGroup'),
    ),
)
def _process_dataclass__1df11b2e064866a6fdb73e8e8f7370f41767a142():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__declarators__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.specs == other.specs and
                    self.declarators == other.declarators and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('specs', 'declarators', 'span'))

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
                self.specs,
                self.declarators,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            specs,
            declarators=__dc_gen__init__default__declarators__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'specs', specs)
            __dc_gen__object_setattr__(self, 'declarators', declarators)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'specs',
                'declarators',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"specs={self.specs!r}, "
                f"declarators={self.declarators!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2f61695c3686322fdea3afc6ebe1cf1bee72a95e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('storage', True, True, None, True, False, None, False, None), 'instance', 'value', Fal"
            "se), (('quals', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('func_sp"
            "ecs', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('type_specs', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False), (('alignas', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', False), (('attrs', True, True, None, True, False, N"
            "one, False, None), 'instance', 'value', False), (('span', True, True, None, True, False, None, False, None"
            "), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), "
            "(), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'DeclSpecs'),
    ),
)
def _process_dataclass__2f61695c3686322fdea3afc6ebe1cf1bee72a95e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__alignas__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__attrs__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__func_specs__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__quals__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__storage__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__type_specs__ = __dc_gen__spec__.fields[3].default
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
                    self.storage == other.storage and
                    self.quals == other.quals and
                    self.func_specs == other.func_specs and
                    self.type_specs == other.type_specs and
                    self.alignas == other.alignas and
                    self.attrs == other.attrs and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('storage', 'quals', 'func_specs', 'type_specs', 'alignas', 'attrs', 'span'))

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
                self.storage,
                self.quals,
                self.func_specs,
                self.type_specs,
                self.alignas,
                self.attrs,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            storage=__dc_gen__init__default__storage__,
            quals=__dc_gen__init__default__quals__,
            func_specs=__dc_gen__init__default__func_specs__,
            type_specs=__dc_gen__init__default__type_specs__,
            alignas=__dc_gen__init__default__alignas__,
            attrs=__dc_gen__init__default__attrs__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'storage', storage)
            __dc_gen__object_setattr__(self, 'quals', quals)
            __dc_gen__object_setattr__(self, 'func_specs', func_specs)
            __dc_gen__object_setattr__(self, 'type_specs', type_specs)
            __dc_gen__object_setattr__(self, 'alignas', alignas)
            __dc_gen__object_setattr__(self, 'attrs', attrs)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'storage',
                'quals',
                'func_specs',
                'type_specs',
                'alignas',
                'attrs',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"storage={self.storage!r}, "
                f"quals={self.quals!r}, "
                f"func_specs={self.func_specs!r}, "
                f"type_specs={self.type_specs!r}, "
                f"alignas={self.alignas!r}, "
                f"attrs={self.attrs!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2e13873273b63144f741a8e23e54bfe3c31340d2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('stmt', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'DefaultStmt'),
    ),
)
def _process_dataclass__2e13873273b63144f741a8e23e54bfe3c31340d2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.stmt == other.stmt and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('stmt', 'span'))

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
                self.stmt,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            stmt,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'stmt', stmt)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'stmt',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"stmt={self.stmt!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c730a1699f029ec6db9a8922e2c3a3207f4b17ab',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('body', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('cond', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('span', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('"
            "add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'DoWhileStmt'),
    ),
)
def _process_dataclass__c730a1699f029ec6db9a8922e2c3a3207f4b17ab():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.body == other.body and
                    self.cond == other.cond and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('body', 'cond', 'span'))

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
                self.body,
                self.cond,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            body,
            cond,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'body', body)
            __dc_gen__object_setattr__(self, 'cond', cond)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'body',
                'cond',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"body={self.body!r}, "
                f"cond={self.cond!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cc0fd3b855355beb2b4996d76e7b529f3a52c1ec',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('tag', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            " (('enumerators', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('attrs"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('underlying', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False), (('span', True, True, None, True,"
            " False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False),"
            " ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'EnumSpec'),
    ),
)
def _process_dataclass__cc0fd3b855355beb2b4996d76e7b529f3a52c1ec():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attrs__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__enumerators__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__tag__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__underlying__ = __dc_gen__spec__.fields[3].default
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
                    self.tag == other.tag and
                    self.enumerators == other.enumerators and
                    self.attrs == other.attrs and
                    self.underlying == other.underlying and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('tag', 'enumerators', 'attrs', 'underlying', 'span'))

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
                self.tag,
                self.enumerators,
                self.attrs,
                self.underlying,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            tag=__dc_gen__init__default__tag__,
            enumerators=__dc_gen__init__default__enumerators__,
            attrs=__dc_gen__init__default__attrs__,
            underlying=__dc_gen__init__default__underlying__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'tag', tag)
            __dc_gen__object_setattr__(self, 'enumerators', enumerators)
            __dc_gen__object_setattr__(self, 'attrs', attrs)
            __dc_gen__object_setattr__(self, 'underlying', underlying)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'tag',
                'enumerators',
                'attrs',
                'underlying',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"tag={self.tag!r}, "
                f"enumerators={self.enumerators!r}, "
                f"attrs={self.attrs!r}, "
                f"underlying={self.underlying!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='93b068aed29348bd9aab06fdd9320b2ca25b7908',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('value', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('attrs', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False), (('span', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, "
            "False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'EnumeratorNode'),
    ),
)
def _process_dataclass__93b068aed29348bd9aab06fdd9320b2ca25b7908():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attrs__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__value__ = __dc_gen__spec__.fields[1].default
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
                    self.value == other.value and
                    self.attrs == other.attrs and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'value', 'attrs', 'span'))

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
                self.value,
                self.attrs,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            value=__dc_gen__init__default__value__,
            attrs=__dc_gen__init__default__attrs__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'attrs', attrs)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'value',
                'attrs',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"value={self.value!r}, "
                f"attrs={self.attrs!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6fefab11efb0d8dc8bbc95fa490c83e3f705c187',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('expr', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'ExprStmt'),
    ),
)
def _process_dataclass__6fefab11efb0d8dc8bbc95fa490c83e3f705c187():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.expr == other.expr and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('expr', 'span'))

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
                self.expr,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            expr,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'expr', expr)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'expr',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"expr={self.expr!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6524acd87f4d9df501d9651b02ba38e6d67f7df0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('specs', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('declarator', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('bi"
            "t_width', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('attrs', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('span', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False"
            "), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'FieldDeclNode'),
    ),
)
def _process_dataclass__6524acd87f4d9df501d9651b02ba38e6d67f7df0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attrs__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__bit_width__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__declarator__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[4].default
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
                    self.specs == other.specs and
                    self.declarator == other.declarator and
                    self.bit_width == other.bit_width and
                    self.attrs == other.attrs and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('specs', 'declarator', 'bit_width', 'attrs', 'span'))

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
                self.specs,
                self.declarator,
                self.bit_width,
                self.attrs,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            specs,
            declarator=__dc_gen__init__default__declarator__,
            bit_width=__dc_gen__init__default__bit_width__,
            attrs=__dc_gen__init__default__attrs__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'specs', specs)
            __dc_gen__object_setattr__(self, 'declarator', declarator)
            __dc_gen__object_setattr__(self, 'bit_width', bit_width)
            __dc_gen__object_setattr__(self, 'attrs', attrs)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'specs',
                'declarator',
                'bit_width',
                'attrs',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"specs={self.specs!r}, "
                f"declarator={self.declarator!r}, "
                f"bit_width={self.bit_width!r}, "
                f"attrs={self.attrs!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d313f9a4941a5721e4d198114b522dd7b3922226',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('init', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('cond', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('step', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('body', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('span', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'ForStmt'),
    ),
)
def _process_dataclass__d313f9a4941a5721e4d198114b522dd7b3922226():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[4].default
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
                    self.init == other.init and
                    self.cond == other.cond and
                    self.step == other.step and
                    self.body == other.body and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('init', 'cond', 'step', 'body', 'span'))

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
                self.init,
                self.cond,
                self.step,
                self.body,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            init,
            cond,
            step,
            body,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'init', init)
            __dc_gen__object_setattr__(self, 'cond', cond)
            __dc_gen__object_setattr__(self, 'step', step)
            __dc_gen__object_setattr__(self, 'body', body)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'init',
                'cond',
                'step',
                'body',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"init={self.init!r}, "
                f"cond={self.cond!r}, "
                f"step={self.step!r}, "
                f"body={self.body!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='465d08c1a5c7ebebf108dd1e838db1a2bf5bcee8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('inner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('params', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('vararg"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('unprototyped', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('kr_names', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', False), (('span', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), "
            "False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'FuncDeclarator'),
    ),
)
def _process_dataclass__465d08c1a5c7ebebf108dd1e838db1a2bf5bcee8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__kr_names__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__params__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__unprototyped__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__vararg__ = __dc_gen__spec__.fields[2].default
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
                    self.inner == other.inner and
                    self.params == other.params and
                    self.vararg == other.vararg and
                    self.unprototyped == other.unprototyped and
                    self.kr_names == other.kr_names and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('inner', 'params', 'vararg', 'unprototyped', 'kr_names', 'span'))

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
                self.inner,
                self.params,
                self.vararg,
                self.unprototyped,
                self.kr_names,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            inner,
            params=__dc_gen__init__default__params__,
            vararg=__dc_gen__init__default__vararg__,
            unprototyped=__dc_gen__init__default__unprototyped__,
            kr_names=__dc_gen__init__default__kr_names__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'inner', inner)
            __dc_gen__object_setattr__(self, 'params', params)
            __dc_gen__object_setattr__(self, 'vararg', vararg)
            __dc_gen__object_setattr__(self, 'unprototyped', unprototyped)
            __dc_gen__object_setattr__(self, 'kr_names', kr_names)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'inner',
                'params',
                'vararg',
                'unprototyped',
                'kr_names',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"inner={self.inner!r}, "
                f"params={self.params!r}, "
                f"vararg={self.vararg!r}, "
                f"unprototyped={self.unprototyped!r}, "
                f"kr_names={self.kr_names!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b303526ddd305339629c57e51c02d2d7a13ad06d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('specs', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('declarator', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "body', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kr_decls', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'value', False), (('attrs', True, True, None, "
            "True, False, None, False, None), 'instance', 'value', False), (('span', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), F"
            "alse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'FuncDefNode'),
    ),
)
def _process_dataclass__b303526ddd305339629c57e51c02d2d7a13ad06d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attrs__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__kr_decls__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[5].default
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
                    self.specs == other.specs and
                    self.declarator == other.declarator and
                    self.body == other.body and
                    self.kr_decls == other.kr_decls and
                    self.attrs == other.attrs and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('specs', 'declarator', 'body', 'kr_decls', 'attrs', 'span'))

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
                self.specs,
                self.declarator,
                self.body,
                self.kr_decls,
                self.attrs,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            specs,
            declarator,
            body,
            kr_decls=__dc_gen__init__default__kr_decls__,
            attrs=__dc_gen__init__default__attrs__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'specs', specs)
            __dc_gen__object_setattr__(self, 'declarator', declarator)
            __dc_gen__object_setattr__(self, 'body', body)
            __dc_gen__object_setattr__(self, 'kr_decls', kr_decls)
            __dc_gen__object_setattr__(self, 'attrs', attrs)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'specs',
                'declarator',
                'body',
                'kr_decls',
                'attrs',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"specs={self.specs!r}, "
                f"declarator={self.declarator!r}, "
                f"body={self.body!r}, "
                f"kr_decls={self.kr_decls!r}, "
                f"attrs={self.attrs!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b2a31e9d24d31b992f7f8e1c73037087beca9311',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('control', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('assocs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sp"
            "an', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'GenericExpr'),
    ),
)
def _process_dataclass__b2a31e9d24d31b992f7f8e1c73037087beca9311():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.control == other.control and
                    self.assocs == other.assocs and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('control', 'assocs', 'span'))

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
                self.control,
                self.assocs,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            control,
            assocs,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'control', control)
            __dc_gen__object_setattr__(self, 'assocs', assocs)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'control',
                'assocs',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"control={self.control!r}, "
                f"assocs={self.assocs!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1b35aa16b3316a8337041eda102c4a5b72e36403',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('args', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('span', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('ad"
            "d',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'GnuAttr'),
    ),
)
def _process_dataclass__1b35aa16b3316a8337041eda102c4a5b72e36403():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__args__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.args == other.args and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'args', 'span'))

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
                self.args,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            args=__dc_gen__init__default__args__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'args', args)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'args',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"args={self.args!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ba3ec22e8dcfd9421150751298936db0f1a901c7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('label', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'GotoStmt'),
        ('paal.tools.c.parsing.ast', 'LabelAddrExpr'),
    ),
)
def _process_dataclass__ba3ec22e8dcfd9421150751298936db0f1a901c7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('label', 'span'))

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
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            label,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'label', label)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'label',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"label={self.label!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='68f42d7c786bcd8e3aa32766a84698ba13091a6f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fal"
            "se,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'IdentDeclarator'),
    ),
)
def _process_dataclass__68f42d7c786bcd8e3aa32766a84698ba13091a6f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__name__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'span'))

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
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name=__dc_gen__init__default__name__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='54843d5198b164b927dec22ae42def70b0ff2f0d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cond', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('then_body', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('el"
            "se_body', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('span', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',)"
            ", (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'IfStmt'),
    ),
)
def _process_dataclass__54843d5198b164b927dec22ae42def70b0ff2f0d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__else_body__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[3].default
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
                    self.then_body == other.then_body and
                    self.else_body == other.else_body and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cond', 'then_body', 'else_body', 'span'))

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
                self.then_body,
                self.else_body,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cond,
            then_body,
            else_body=__dc_gen__init__default__else_body__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'cond', cond)
            __dc_gen__object_setattr__(self, 'then_body', then_body)
            __dc_gen__object_setattr__(self, 'else_body', else_body)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cond',
                'then_body',
                'else_body',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cond={self.cond!r}, "
                f"then_body={self.then_body!r}, "
                f"else_body={self.else_body!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6e841d6090c5352ce62c615642bd0794072d1b84',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('index', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('end_index', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('spa"
            "n', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ()"
            ", ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'IndexDesignator'),
    ),
)
def _process_dataclass__6e841d6090c5352ce62c615642bd0794072d1b84():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__end_index__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.end_index == other.end_index and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('index', 'end_index', 'span'))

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
                self.end_index,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            index,
            end_index=__dc_gen__init__default__end_index__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'index', index)
            __dc_gen__object_setattr__(self, 'end_index', end_index)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'index',
                'end_index',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"index={self.index!r}, "
                f"end_index={self.end_index!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='81b77e8327d70842573d328b6ff396ad815dc313',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('base', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('index', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('span',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ("
            "'add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'IndexExpr'),
    ),
)
def _process_dataclass__81b77e8327d70842573d328b6ff396ad815dc313():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.base == other.base and
                    self.index == other.index and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('base', 'index', 'span'))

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
                self.base,
                self.index,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            base,
            index,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'base', base)
            __dc_gen__object_setattr__(self, 'index', index)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'base',
                'index',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"base={self.base!r}, "
                f"index={self.index!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='65439e8ad03c661afd9e5c52d728c1837ba4a2f6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('declarator', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('init', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('asm"
            "_label', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('attrs', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', False), (('span', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False)"
            ", ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'InitDeclarator'),
    ),
)
def _process_dataclass__65439e8ad03c661afd9e5c52d728c1837ba4a2f6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__asm_label__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__attrs__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__init__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[4].default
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
                    self.declarator == other.declarator and
                    self.init == other.init and
                    self.asm_label == other.asm_label and
                    self.attrs == other.attrs and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('declarator', 'init', 'asm_label', 'attrs', 'span'))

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
                self.declarator,
                self.init,
                self.asm_label,
                self.attrs,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            declarator,
            init=__dc_gen__init__default__init__,
            asm_label=__dc_gen__init__default__asm_label__,
            attrs=__dc_gen__init__default__attrs__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'declarator', declarator)
            __dc_gen__object_setattr__(self, 'init', init)
            __dc_gen__object_setattr__(self, 'asm_label', asm_label)
            __dc_gen__object_setattr__(self, 'attrs', attrs)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'declarator',
                'init',
                'asm_label',
                'attrs',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"declarator={self.declarator!r}, "
                f"init={self.init!r}, "
                f"asm_label={self.asm_label!r}, "
                f"attrs={self.attrs!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c873b88bc0535fa762726cb5ce6281c20709f99d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('designators', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('s"
            "pan', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), "
            "(), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'InitItem'),
    ),
)
def _process_dataclass__c873b88bc0535fa762726cb5ce6281c20709f99d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__designators__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.value == other.value and
                    self.designators == other.designators and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value', 'designators', 'span'))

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
                self.designators,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            designators=__dc_gen__init__default__designators__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'designators', designators)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'designators',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"designators={self.designators!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='655df359f86290e4b1b48d9433db49d5ed6cf6ac',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('stmt', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('span', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('"
            "add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'LabelStmt'),
    ),
)
def _process_dataclass__655df359f86290e4b1b48d9433db49d5ed6cf6ac():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.stmt == other.stmt and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'stmt', 'span'))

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
                self.stmt,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            stmt,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'stmt', stmt)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'stmt',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"stmt={self.stmt!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a16ce188d5fb5d779b9fa6a49aac104c3b171e72',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('names', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'LocalLabelDecl'),
    ),
)
def _process_dataclass__a16ce188d5fb5d779b9fa6a49aac104c3b171e72():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.names == other.names and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('names', 'span'))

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
                self.names,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            names,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'names', names)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'names',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"names={self.names!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='236dd51dd8127656066cf475398c1228d527e1a6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('base', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('member', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('via_p"
            "tr', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('span', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (Fa"
            "lse, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'MemberExpr'),
    ),
)
def _process_dataclass__236dd51dd8127656066cf475398c1228d527e1a6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__via_ptr__ = __dc_gen__spec__.fields[2].default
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
                    self.base == other.base and
                    self.member == other.member and
                    self.via_ptr == other.via_ptr and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('base', 'member', 'via_ptr', 'span'))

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
                self.base,
                self.member,
                self.via_ptr,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            base,
            member,
            via_ptr=__dc_gen__init__default__via_ptr__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'base', base)
            __dc_gen__object_setattr__(self, 'member', member)
            __dc_gen__object_setattr__(self, 'via_ptr', via_ptr)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'base',
                'member',
                'via_ptr',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"base={self.base!r}, "
                f"member={self.member!r}, "
                f"via_ptr={self.via_ptr!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dcb82d9319f829f93966b5ac0fb4f038c29b3374',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('specs', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('declarator', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('at"
            "trs', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('span', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (F"
            "alse, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'ParamDeclNode'),
    ),
)
def _process_dataclass__dcb82d9319f829f93966b5ac0fb4f038c29b3374():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attrs__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__declarator__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[3].default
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
                    self.specs == other.specs and
                    self.declarator == other.declarator and
                    self.attrs == other.attrs and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('specs', 'declarator', 'attrs', 'span'))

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
                self.specs,
                self.declarator,
                self.attrs,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            specs,
            declarator=__dc_gen__init__default__declarator__,
            attrs=__dc_gen__init__default__attrs__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'specs', specs)
            __dc_gen__object_setattr__(self, 'declarator', declarator)
            __dc_gen__object_setattr__(self, 'attrs', attrs)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'specs',
                'declarator',
                'attrs',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"specs={self.specs!r}, "
                f"declarator={self.declarator!r}, "
                f"attrs={self.attrs!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8bc62f508e56b1d2f3d1d3fcf7cdbfc50993de1d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('inner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('quals', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('attrs',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False), (('span', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False,"
            " False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'PtrDeclarator'),
    ),
)
def _process_dataclass__8bc62f508e56b1d2f3d1d3fcf7cdbfc50993de1d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attrs__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__quals__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[3].default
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
                    self.inner == other.inner and
                    self.quals == other.quals and
                    self.attrs == other.attrs and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('inner', 'quals', 'attrs', 'span'))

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
                self.inner,
                self.quals,
                self.attrs,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            inner,
            quals=__dc_gen__init__default__quals__,
            attrs=__dc_gen__init__default__attrs__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'inner', inner)
            __dc_gen__object_setattr__(self, 'quals', quals)
            __dc_gen__object_setattr__(self, 'attrs', attrs)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'inner',
                'quals',
                'attrs',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"inner={self.inner!r}, "
                f"quals={self.quals!r}, "
                f"attrs={self.attrs!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='71151a50e4d9a63125686416a304e23a5441e9fa',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('is_union', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('tag', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('member"
            "s', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('attrs', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False), (('pack_align', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('span', True, True, None, True, False, None, "
            "False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'RecordSpec'),
    ),
)
def _process_dataclass__71151a50e4d9a63125686416a304e23a5441e9fa():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attrs__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__members__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__pack_align__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__tag__ = __dc_gen__spec__.fields[1].default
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
                    self.is_union == other.is_union and
                    self.tag == other.tag and
                    self.members == other.members and
                    self.attrs == other.attrs and
                    self.pack_align == other.pack_align and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('is_union', 'tag', 'members', 'attrs', 'pack_align', 'span'))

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
                self.is_union,
                self.tag,
                self.members,
                self.attrs,
                self.pack_align,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            is_union,
            tag=__dc_gen__init__default__tag__,
            members=__dc_gen__init__default__members__,
            attrs=__dc_gen__init__default__attrs__,
            pack_align=__dc_gen__init__default__pack_align__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'is_union', is_union)
            __dc_gen__object_setattr__(self, 'tag', tag)
            __dc_gen__object_setattr__(self, 'members', members)
            __dc_gen__object_setattr__(self, 'attrs', attrs)
            __dc_gen__object_setattr__(self, 'pack_align', pack_align)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'is_union',
                'tag',
                'members',
                'attrs',
                'pack_align',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"is_union={self.is_union!r}, "
                f"tag={self.tag!r}, "
                f"members={self.members!r}, "
                f"attrs={self.attrs!r}, "
                f"pack_align={self.pack_align!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='373c14527e1db2135fda501439328a5acaaeea7d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'ReturnStmt'),
    ),
)
def _process_dataclass__373c14527e1db2135fda501439328a5acaaeea7d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__value__ = __dc_gen__spec__.fields[0].default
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
                    self.value == other.value and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value', 'span'))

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
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value=__dc_gen__init__default__value__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cc24e450d944acd0235f70b2eb16bc98f24530d2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cond', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('message', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('span',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ("
            "'add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'StaticAssertNode'),
    ),
)
def _process_dataclass__cc24e450d944acd0235f70b2eb16bc98f24530d2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__message__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.message == other.message and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cond', 'message', 'span'))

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
                self.message,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cond,
            message=__dc_gen__init__default__message__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'cond', cond)
            __dc_gen__object_setattr__(self, 'message', message)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cond',
                'message',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cond={self.cond!r}, "
                f"message={self.message!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6565907fd40dd74e5561d9f377617c8af3284060',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('body', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'StmtExpr'),
    ),
)
def _process_dataclass__6565907fd40dd74e5561d9f377617c8af3284060():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.body == other.body and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('body', 'span'))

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
                self.body,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            body,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'body', body)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'body',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"body={self.body!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fb7ecddadcb810a9788fb18f79b3a55acc5302c3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('parts', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'StringLitExpr'),
    ),
)
def _process_dataclass__fb7ecddadcb810a9788fb18f79b3a55acc5302c3():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.parts == other.parts and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('parts', 'span'))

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
                self.parts,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            parts,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'parts', parts)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'parts',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"parts={self.parts!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7263336e103dd977abcaa7b8d9dc3f4fe9505eea',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cond', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('body', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('span', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('"
            "add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'SwitchStmt'),
        ('paal.tools.c.parsing.ast', 'WhileStmt'),
    ),
)
def _process_dataclass__7263336e103dd977abcaa7b8d9dc3f4fe9505eea():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.body == other.body and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cond', 'body', 'span'))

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
                self.body,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cond,
            body,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'cond', cond)
            __dc_gen__object_setattr__(self, 'body', body)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cond',
                'body',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cond={self.cond!r}, "
                f"body={self.body!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0944ef482943a36e70defe0db385a525a88f54d4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cond', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('if_true', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('if_f"
            "alse', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('span', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',),"
            " (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'TernaryExpr'),
    ),
)
def _process_dataclass__0944ef482943a36e70defe0db385a525a88f54d4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[3].default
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
                    self.if_false == other.if_false and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cond', 'if_true', 'if_false', 'span'))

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
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cond,
            if_true,
            if_false,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'cond', cond)
            __dc_gen__object_setattr__(self, 'if_true', if_true)
            __dc_gen__object_setattr__(self, 'if_false', if_false)
            __dc_gen__object_setattr__(self, 'span', span)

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
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cond={self.cond!r}, "
                f"if_true={self.if_true!r}, "
                f"if_false={self.if_false!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0c57dd3e390d3189271b4de688f67f58b4e30a12',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('template', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('span', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False),"
            " ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'TopLevelAsmNode'),
    ),
)
def _process_dataclass__0c57dd3e390d3189271b4de688f67f58b4e30a12():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[1].default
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
                    self.template == other.template and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('template', 'span'))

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
                self.template,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            template,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'template', template)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'template',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"template={self.template!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='20f7d32915acf20d4b3375aefbf1494cf041b7b6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('filename', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('decls', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False)"
            ", ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'TranslationUnit'),
    ),
)
def _process_dataclass__20f7d32915acf20d4b3375aefbf1494cf041b7b6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__decls__ = __dc_gen__spec__.fields[1].default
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
                    self.filename == other.filename and
                    self.decls == other.decls
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('filename', 'decls'))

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
                self.filename,
                self.decls,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            filename,
            decls=__dc_gen__init__default__decls__,
        ):
            __dc_gen__object_setattr__(self, 'filename', filename)
            __dc_gen__object_setattr__(self, 'decls', decls)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'filename',
                'decls',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"filename={self.filename!r}, "
                f"decls={self.decls!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='36767f2c9f7c38010b2472703764886ecaa803a4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('specs', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('declarator', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('sp"
            "an', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'TypeNameNode'),
    ),
)
def _process_dataclass__36767f2c9f7c38010b2472703764886ecaa803a4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__declarator__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.specs == other.specs and
                    self.declarator == other.declarator and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('specs', 'declarator', 'span'))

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
                self.specs,
                self.declarator,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            specs,
            declarator=__dc_gen__init__default__declarator__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'specs', specs)
            __dc_gen__object_setattr__(self, 'declarator', declarator)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'specs',
                'declarator',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"specs={self.specs!r}, "
                f"declarator={self.declarator!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9912b1fc8257ef9d60fed38b3b22ea7d80da3eca',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('target', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('unqual', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('span'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'TypeofSpec'),
    ),
)
def _process_dataclass__9912b1fc8257ef9d60fed38b3b22ea7d80da3eca():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__unqual__ = __dc_gen__spec__.fields[1].default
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
                    self.target == other.target and
                    self.unqual == other.unqual and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('target', 'unqual', 'span'))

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
                self.unqual,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            target,
            unqual=__dc_gen__init__default__unqual__,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'target', target)
            __dc_gen__object_setattr__(self, 'unqual', unqual)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'target',
                'unqual',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"target={self.target!r}, "
                f"unqual={self.unqual!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0c3e1033438ecef058e12a87d1145d9db72c7127',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('op', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('operand', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('span',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ("
            "'add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.ast', 'UnaryExpr'),
    ),
)
def _process_dataclass__0c3e1033438ecef058e12a87d1145d9db72c7127():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__span__ = __dc_gen__spec__.fields[2].default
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
                    self.op == other.op and
                    self.operand == other.operand and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('op', 'operand', 'span'))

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
                self.op,
                self.operand,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            op,
            operand,
            span=__dc_gen__init__default__span__,
        ):
            __dc_gen__object_setattr__(self, 'op', op)
            __dc_gen__object_setattr__(self, 'operand', operand)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'op',
                'operand',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"op={self.op!r}, "
                f"operand={self.operand!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='22e0b0cd400fa6e9e3cb3a6875d71e4d7e51961f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('filename', True, True, None, True, False, None, False, None), 'instance', 'value', Fa"
            "lse), (('line', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('column'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False), (('end_line', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False), (('end_column', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.spans', 'SourceSpan'),
    ),
)
def _process_dataclass__22e0b0cd400fa6e9e3cb3a6875d71e4d7e51961f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__column__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__end_column__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__end_line__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__filename__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__line__ = __dc_gen__spec__.fields[1].default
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
                    self.filename == other.filename and
                    self.line == other.line and
                    self.column == other.column and
                    self.end_line == other.end_line and
                    self.end_column == other.end_column
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('filename', 'line', 'column', 'end_line', 'end_column'))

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
                self.filename,
                self.line,
                self.column,
                self.end_line,
                self.end_column,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            filename=__dc_gen__init__default__filename__,
            line=__dc_gen__init__default__line__,
            column=__dc_gen__init__default__column__,
            end_line=__dc_gen__init__default__end_line__,
            end_column=__dc_gen__init__default__end_column__,
        ):
            __dc_gen__object_setattr__(self, 'filename', filename)
            __dc_gen__object_setattr__(self, 'line', line)
            __dc_gen__object_setattr__(self, 'column', column)
            __dc_gen__object_setattr__(self, 'end_line', end_line)
            __dc_gen__object_setattr__(self, 'end_column', end_column)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'filename',
                'line',
                'column',
                'end_line',
                'end_column',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"filename={self.filename!r}, "
                f"line={self.line!r}, "
                f"column={self.column!r}, "
                f"end_line={self.end_line!r}, "
                f"end_column={self.end_column!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fde8159d2b859b0b38488cefb4945cf08b5a17fc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('text', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('span', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.tools.c.parsing.tokens', 'Token'),
    ),
)
def _process_dataclass__fde8159d2b859b0b38488cefb4945cf08b5a17fc():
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
                    self.kind == other.kind and
                    self.text == other.text and
                    self.span == other.span
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('kind', 'text', 'span'))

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
                self.kind,
                self.text,
                self.span,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
            text,
            span,
        ):
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'text', text)
            __dc_gen__object_setattr__(self, 'span', span)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'text',
                'span',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"text={self.text!r}, "
                f"span={self.span!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
