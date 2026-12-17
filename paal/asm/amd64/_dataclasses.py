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


IMPLEMENTATION_KEY = '12630520d04c8733a800cf144fb900b26b7d044ab1293c6bbfaada87b8e9f5a8'


@_register(
    installer_sha1='5708c0efe47f51c8a9396b356e7ee3affc509792',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('rm', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('length', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.addressing', 'DecodedRm'),
    ),
)
def _process_dataclass__5708c0efe47f51c8a9396b356e7ee3affc509792():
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
                    self.rm == other.rm and
                    self.length == other.length
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('rm', 'length'))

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
                self.rm,
                self.length,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            rm,
            length,
        ):
            __paal_dataclass__object_setattr__(self, 'rm', rm)
            __paal_dataclass__object_setattr__(self, 'length', length)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rm',
                'length',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rm={self.rm!r}, "
                f"length={self.length!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f8aa99e9a97fe231890c31b5795d9e777ac91cc8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('rex_x', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('rex_b', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('mod'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rm', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('sib', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('disp', True, True, None, True, False, None, False,"
            " None), 'instance', 'missing', False), (('relocation', True, True, None, True, False, None, False, None), "
            "'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False, False"
            "), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.addressing', 'EncodedRm'),
    ),
)
def _process_dataclass__f8aa99e9a97fe231890c31b5795d9e777ac91cc8():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__relocation__ = __paal_dataclass__spec__.fields[6].default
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
                    self.rex_x == other.rex_x and
                    self.rex_b == other.rex_b and
                    self.mod == other.mod and
                    self.rm == other.rm and
                    self.sib == other.sib and
                    self.disp == other.disp and
                    self.relocation == other.relocation
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('rex_x', 'rex_b', 'mod', 'rm', 'sib', 'disp', 'relocation'))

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
                self.rex_x,
                self.rex_b,
                self.mod,
                self.rm,
                self.sib,
                self.disp,
                self.relocation,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            rex_x,
            rex_b,
            mod,
            rm,
            sib,
            disp,
            relocation=__paal_dataclass__init__default__relocation__,
        ):
            __paal_dataclass__object_setattr__(self, 'rex_x', rex_x)
            __paal_dataclass__object_setattr__(self, 'rex_b', rex_b)
            __paal_dataclass__object_setattr__(self, 'mod', mod)
            __paal_dataclass__object_setattr__(self, 'rm', rm)
            __paal_dataclass__object_setattr__(self, 'sib', sib)
            __paal_dataclass__object_setattr__(self, 'disp', disp)
            __paal_dataclass__object_setattr__(self, 'relocation', relocation)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rex_x',
                'rex_b',
                'mod',
                'rm',
                'sib',
                'disp',
                'relocation',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rex_x={self.rex_x!r}, "
                f"rex_b={self.rex_b!r}, "
                f"mod={self.mod!r}, "
                f"rm={self.rm!r}, "
                f"sib={self.sib!r}, "
                f"disp={self.disp!r}, "
                f"relocation={self.relocation!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ccefdcef99a780d08aff546024ce8d8cdd9c3972',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('width', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.forms', 'AccRole'),
    ),
)
def _process_dataclass__ccefdcef99a780d08aff546024ce8d8cdd9c3972():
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
                    self.width == other.width
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('width',))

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
                self.width,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            width,
        ):
            __paal_dataclass__object_setattr__(self, 'width', width)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'width',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"width={self.width!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4761b10a3e826b894afa0d021d31cee610cebfa1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('mnemonic', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('prefixes', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('rex_w', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('opcode', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('roles', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('modrm_ext', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False), (('priority', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False), (('opsize16', True, True, None, True, False, None, False, None"
            "), 'instance', 'value', False), (('suffix', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False), (('forbid_rex_b', True, True, None, True, False, None, False, None), 'instance', 'value'"
            ", False)), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (F"
            "alse,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.forms', 'Amd64Encoding'),
    ),
)
def _process_dataclass__4761b10a3e826b894afa0d021d31cee610cebfa1():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__forbid_rex_b__ = __paal_dataclass__spec__.fields[9].default
        __paal_dataclass__init__default__modrm_ext__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__opsize16__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__priority__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__suffix__ = __paal_dataclass__spec__.fields[8].default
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
                    self.mnemonic == other.mnemonic and
                    self.prefixes == other.prefixes and
                    self.rex_w == other.rex_w and
                    self.opcode == other.opcode and
                    self.roles == other.roles and
                    self.modrm_ext == other.modrm_ext and
                    self.priority == other.priority and
                    self.opsize16 == other.opsize16 and
                    self.suffix == other.suffix and
                    self.forbid_rex_b == other.forbid_rex_b
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('mnemonic', 'prefixes', 'rex_w', 'opcode', 'roles', 'modrm_ext', 'priority', 'opsize16', 'suffix', 'forbid_rex_b'))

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
                self.mnemonic,
                self.prefixes,
                self.rex_w,
                self.opcode,
                self.roles,
                self.modrm_ext,
                self.priority,
                self.opsize16,
                self.suffix,
                self.forbid_rex_b,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mnemonic,
            prefixes,
            rex_w,
            opcode,
            roles,
            modrm_ext=__paal_dataclass__init__default__modrm_ext__,
            priority=__paal_dataclass__init__default__priority__,
            opsize16=__paal_dataclass__init__default__opsize16__,
            suffix=__paal_dataclass__init__default__suffix__,
            forbid_rex_b=__paal_dataclass__init__default__forbid_rex_b__,
        ):
            __paal_dataclass__object_setattr__(self, 'mnemonic', mnemonic)
            __paal_dataclass__object_setattr__(self, 'prefixes', prefixes)
            __paal_dataclass__object_setattr__(self, 'rex_w', rex_w)
            __paal_dataclass__object_setattr__(self, 'opcode', opcode)
            __paal_dataclass__object_setattr__(self, 'roles', roles)
            __paal_dataclass__object_setattr__(self, 'modrm_ext', modrm_ext)
            __paal_dataclass__object_setattr__(self, 'priority', priority)
            __paal_dataclass__object_setattr__(self, 'opsize16', opsize16)
            __paal_dataclass__object_setattr__(self, 'suffix', suffix)
            __paal_dataclass__object_setattr__(self, 'forbid_rex_b', forbid_rex_b)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mnemonic',
                'prefixes',
                'rex_w',
                'opcode',
                'roles',
                'modrm_ext',
                'priority',
                'opsize16',
                'suffix',
                'forbid_rex_b',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"mnemonic={self.mnemonic!r}, "
                f"prefixes={self.prefixes!r}, "
                f"rex_w={self.rex_w!r}, "
                f"opcode={self.opcode!r}, "
                f"roles={self.roles!r}, "
                f"modrm_ext={self.modrm_ext!r}, "
                f"priority={self.priority!r}, "
                f"opsize16={self.opsize16!r}, "
                f"suffix={self.suffix!r}, "
                f"forbid_rex_b={self.forbid_rex_b!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fa1e11b832aab1f3c9ec9b705b453b8b0f0b88c7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('reg_num', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('rm', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('opcode_reg'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False), (('imm', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False), (('rel', True, True, None, True, False, N"
            "one, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.forms', 'DecodeFields'),
    ),
)
def _process_dataclass__fa1e11b832aab1f3c9ec9b705b453b8b0f0b88c7():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__imm__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__opcode_reg__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__reg_num__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__rel__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__rm__ = __paal_dataclass__spec__.fields[1].default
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
                    self.reg_num == other.reg_num and
                    self.rm == other.rm and
                    self.opcode_reg == other.opcode_reg and
                    self.imm == other.imm and
                    self.rel == other.rel
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('reg_num', 'rm', 'opcode_reg', 'imm', 'rel'))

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
                self.reg_num,
                self.rm,
                self.opcode_reg,
                self.imm,
                self.rel,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            reg_num=__paal_dataclass__init__default__reg_num__,
            rm=__paal_dataclass__init__default__rm__,
            opcode_reg=__paal_dataclass__init__default__opcode_reg__,
            imm=__paal_dataclass__init__default__imm__,
            rel=__paal_dataclass__init__default__rel__,
        ):
            __paal_dataclass__object_setattr__(self, 'reg_num', reg_num)
            __paal_dataclass__object_setattr__(self, 'rm', rm)
            __paal_dataclass__object_setattr__(self, 'opcode_reg', opcode_reg)
            __paal_dataclass__object_setattr__(self, 'imm', imm)
            __paal_dataclass__object_setattr__(self, 'rel', rel)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'reg_num',
                'rm',
                'opcode_reg',
                'imm',
                'rel',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"reg_num={self.reg_num!r}, "
                f"rm={self.rm!r}, "
                f"opcode_reg={self.opcode_reg!r}, "
                f"imm={self.imm!r}, "
                f"rel={self.rel!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bd1ace61e8d5b8f6cc1dc2614cdc142032af0e4b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.forms', 'FixedImmRole'),
    ),
)
def _process_dataclass__bd1ace61e8d5b8f6cc1dc2614cdc142032af0e4b():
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
                    self.value == other.value
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('value',))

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
                self.value,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
        ):
            __paal_dataclass__object_setattr__(self, 'value', value)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d08c0bb7b029ecb618d5db1c284055a27ea21f8e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('register', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fal"
            "se,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.forms', 'FixedRegRole'),
    ),
)
def _process_dataclass__d08c0bb7b029ecb618d5db1c284055a27ea21f8e():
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
                    self.register == other.register
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('register',))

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
                self.register,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            register,
        ):
            __paal_dataclass__object_setattr__(self, 'register', register)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'register',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"register={self.register!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f3d31606a8b20066c5341e381590ae4359e86588',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('size', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('signed', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('opsize"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.forms', 'ImmRole'),
    ),
)
def _process_dataclass__f3d31606a8b20066c5341e381590ae4359e86588():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__opsize__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__signed__ = __paal_dataclass__spec__.fields[1].default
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
                    self.size == other.size and
                    self.signed == other.signed and
                    self.opsize == other.opsize
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('size', 'signed', 'opsize'))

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
                self.size,
                self.signed,
                self.opsize,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            size,
            signed=__paal_dataclass__init__default__signed__,
            opsize=__paal_dataclass__init__default__opsize__,
        ):
            __paal_dataclass__object_setattr__(self, 'size', size)
            __paal_dataclass__object_setattr__(self, 'signed', signed)
            __paal_dataclass__object_setattr__(self, 'opsize', opsize)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'size',
                'signed',
                'opsize',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}, "
                f"signed={self.signed!r}, "
                f"opsize={self.opsize!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='96afb68f2397dc7d34d4a379b09bed69c8816993',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('width', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.forms', 'OpRegRole'),
        ('paal.asm.amd64.forms', 'RegRole'),
    ),
)
def _process_dataclass__96afb68f2397dc7d34d4a379b09bed69c8816993():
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
                    self.cls == other.cls and
                    self.width == other.width
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'width'))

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
                self.width,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            width,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'width', width)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'width',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"width={self.width!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b45e2c5291130a8b5affad319f6ca81bf051445a',
    spec_keys=(
        (
            "(((False, False, False, False, False, True, False, False, True, False, True, False, None, False, False, Fa"
            "lse, False, False), (), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), ()"
            ", (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.forms', 'OperandRole'),
    ),
)
def _process_dataclass__b45e2c5291130a8b5affad319f6ca81bf051445a():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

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

    return _process_dataclass


@_register(
    installer_sha1='0560914fec5d2fb37f73912b11cee984dce65ab6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('size', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('allow_symbol', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fa"
            "lse), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.forms', 'RelRole'),
    ),
)
def _process_dataclass__0560914fec5d2fb37f73912b11cee984dce65ab6():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__allow_symbol__ = __paal_dataclass__spec__.fields[1].default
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
                    self.size == other.size and
                    self.allow_symbol == other.allow_symbol
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('size', 'allow_symbol'))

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
                self.size,
                self.allow_symbol,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            size,
            allow_symbol=__paal_dataclass__init__default__allow_symbol__,
        ):
            __paal_dataclass__object_setattr__(self, 'size', size)
            __paal_dataclass__object_setattr__(self, 'allow_symbol', allow_symbol)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'size',
                'allow_symbol',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}, "
                f"allow_symbol={self.allow_symbol!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a4c86248d10d75d59ce83bdd117bc72d157929d7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('width', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('reg_ok"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('mem_ok', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False"
            "), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.forms', 'RmRole'),
    ),
)
def _process_dataclass__a4c86248d10d75d59ce83bdd117bc72d157929d7():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__mem_ok__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__reg_ok__ = __paal_dataclass__spec__.fields[2].default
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
                    self.width == other.width and
                    self.reg_ok == other.reg_ok and
                    self.mem_ok == other.mem_ok
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'width', 'reg_ok', 'mem_ok'))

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
                self.width,
                self.reg_ok,
                self.mem_ok,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            width,
            reg_ok=__paal_dataclass__init__default__reg_ok__,
            mem_ok=__paal_dataclass__init__default__mem_ok__,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'width', width)
            __paal_dataclass__object_setattr__(self, 'reg_ok', reg_ok)
            __paal_dataclass__object_setattr__(self, 'mem_ok', mem_ok)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'width',
                'reg_ok',
                'mem_ok',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"width={self.width!r}, "
                f"reg_ok={self.reg_ok!r}, "
                f"mem_ok={self.mem_ok!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ca83074505e1df3ae24a6819eb5836c95b8286e0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('mnemonic', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('operands', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('"
            "lock', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,),"
            " (), ('add', False), (False, False), ((), (), False, False), (), (False,), (True,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.instructions', 'Amd64Instruction'),
    ),
)
def _process_dataclass__ca83074505e1df3ae24a6819eb5836c95b8286e0():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__lock__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__operands__ = __paal_dataclass__spec__.fields[1].default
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
                    self.mnemonic == other.mnemonic and
                    self.operands == other.operands and
                    self.lock == other.lock
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('mnemonic', 'operands', 'lock'))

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
                self.mnemonic,
                self.operands,
                self.lock,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mnemonic,
            operands=__paal_dataclass__init__default__operands__,
            lock=__paal_dataclass__init__default__lock__,
        ):
            __paal_dataclass__object_setattr__(self, 'mnemonic', mnemonic)
            __paal_dataclass__object_setattr__(self, 'operands', operands)
            __paal_dataclass__object_setattr__(self, 'lock', lock)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mnemonic',
                'operands',
                'lock',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='6cb5d333dfdf6a425d55f705e43de677e29a7e15',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('base', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('index', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('scale', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False), (('disp', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (Fa"
            "lse, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.operands', 'Amd64Memory'),
    ),
)
def _process_dataclass__6cb5d333dfdf6a425d55f705e43de677e29a7e15():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__base__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__disp__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__index__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__scale__ = __paal_dataclass__spec__.fields[2].default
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
                    self.base == other.base and
                    self.index == other.index and
                    self.scale == other.scale and
                    self.disp == other.disp
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('base', 'index', 'scale', 'disp'))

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
                self.base,
                self.index,
                self.scale,
                self.disp,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            base=__paal_dataclass__init__default__base__,
            index=__paal_dataclass__init__default__index__,
            scale=__paal_dataclass__init__default__scale__,
            disp=__paal_dataclass__init__default__disp__,
        ):
            __paal_dataclass__object_setattr__(self, 'base', base)
            __paal_dataclass__object_setattr__(self, 'index', index)
            __paal_dataclass__object_setattr__(self, 'scale', scale)
            __paal_dataclass__object_setattr__(self, 'disp', disp)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'base',
                'index',
                'scale',
                'disp',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"base={self.base!r}, "
                f"index={self.index!r}, "
                f"scale={self.scale!r}, "
                f"disp={self.disp!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='33dd411bbdcbbf8e43755a8a00441a4478b651e3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('width',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('number', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('needs_rex', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False"
            ", False), ((), (), False, False), (), (False,), (True,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.amd64.registers', 'Amd64Register'),
    ),
)
def _process_dataclass__33dd411bbdcbbf8e43755a8a00441a4478b651e3():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__needs_rex__ = __paal_dataclass__spec__.fields[4].default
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
                    self.name == other.name and
                    self.cls == other.cls and
                    self.width == other.width and
                    self.number == other.number and
                    self.needs_rex == other.needs_rex
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'cls', 'width', 'number', 'needs_rex'))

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
                self.cls,
                self.width,
                self.number,
                self.needs_rex,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            cls,
            width,
            number,
            needs_rex=__paal_dataclass__init__default__needs_rex__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'width', width)
            __paal_dataclass__object_setattr__(self, 'number', number)
            __paal_dataclass__object_setattr__(self, 'needs_rex', needs_rex)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'cls',
                'width',
                'number',
                'needs_rex',
            ),
            return_type=None,
        )

    return _process_dataclass
