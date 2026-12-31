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
    installer_sha1='48ae7e06cab04d106bad73caa78a45555c0f4e31',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('rm', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('length', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.addressing', 'DecodedRm'),
    ),
)
def _process_dataclass__48ae7e06cab04d106bad73caa78a45555c0f4e31():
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
                    self.rm == other.rm and
                    self.length == other.length
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('rm', 'length'))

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
                self.rm,
                self.length,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            rm,
            length,
        ):
            __dc_gen__object_setattr__(self, 'rm', rm)
            __dc_gen__object_setattr__(self, 'length', length)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rm={self.rm!r}, "
                f"length={self.length!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='700002c38d1af44dd1bc48a8767288c3e12b134b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('rex_x', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('rex_b', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('mod'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rm', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('sib', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('disp', True, True, None, True, False, None, False,"
            " None), 'instance', 'missing', False), (('relocation', True, True, None, True, False, None, False, None), "
            "'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (),"
            " (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.addressing', 'EncodedRm'),
    ),
)
def _process_dataclass__700002c38d1af44dd1bc48a8767288c3e12b134b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__relocation__ = __dc_gen__spec__.fields[6].default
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
                    self.rex_x == other.rex_x and
                    self.rex_b == other.rex_b and
                    self.mod == other.mod and
                    self.rm == other.rm and
                    self.sib == other.sib and
                    self.disp == other.disp and
                    self.relocation == other.relocation
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('rex_x', 'rex_b', 'mod', 'rm', 'sib', 'disp', 'relocation'))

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
                self.rex_x,
                self.rex_b,
                self.mod,
                self.rm,
                self.sib,
                self.disp,
                self.relocation,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            rex_x,
            rex_b,
            mod,
            rm,
            sib,
            disp,
            relocation=__dc_gen__init__default__relocation__,
        ):
            __dc_gen__object_setattr__(self, 'rex_x', rex_x)
            __dc_gen__object_setattr__(self, 'rex_b', rex_b)
            __dc_gen__object_setattr__(self, 'mod', mod)
            __dc_gen__object_setattr__(self, 'rm', rm)
            __dc_gen__object_setattr__(self, 'sib', sib)
            __dc_gen__object_setattr__(self, 'disp', disp)
            __dc_gen__object_setattr__(self, 'relocation', relocation)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1721ee63691b3809e5ddac426f490eaa567262c8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('width', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.forms', 'AccRole'),
    ),
)
def _process_dataclass__1721ee63691b3809e5ddac426f490eaa567262c8():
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
                    self.width == other.width
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('width',))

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
                self.width,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            width,
        ):
            __dc_gen__object_setattr__(self, 'width', width)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"width={self.width!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e31d719f045987acfceed9140fd0c7c9d7c6b569',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('mnemonic', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('prefixes', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('rex_w', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('opcode', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('roles', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('modrm_ext', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False), (('priority', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False), (('opsize16', True, True, None, True, False, None, False, None"
            "), 'instance', 'value', False), (('suffix', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False), (('forbid_rex_b', True, True, None, True, False, None, False, None), 'instance', 'value'"
            ", False), (('require_mod_reg', True, True, None, True, False, None, False, None), 'instance', 'value', Fal"
            "se), (('require_mod_mem', True, True, None, True, False, None, False, None), 'instance', 'value', False), "
            "(('vex_map', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('vex_pp', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False), (('vex_l', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False), (('vex_w', True, True, None, True, False, "
            "None, False, None), 'instance', 'value', False), (('vex_wig', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False), (('vex_alt_op', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', False), (('vex_alt_pp', True, True, None, True, False, None, False, None), 'instance', '"
            "value', False), (('vex_commute', True, True, None, True, False, None, False, None), 'instance', 'value', F"
            "alse)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.forms', 'Amd64Encoding'),
    ),
)
def _process_dataclass__e31d719f045987acfceed9140fd0c7c9d7c6b569():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__forbid_rex_b__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__modrm_ext__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__opsize16__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__priority__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__require_mod_mem__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__require_mod_reg__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__suffix__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__vex_alt_op__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__vex_alt_pp__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__vex_commute__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__vex_l__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__vex_map__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__vex_pp__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__vex_w__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__vex_wig__ = __dc_gen__spec__.fields[16].default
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
                    self.mnemonic == other.mnemonic and
                    self.prefixes == other.prefixes and
                    self.rex_w == other.rex_w and
                    self.opcode == other.opcode and
                    self.roles == other.roles and
                    self.modrm_ext == other.modrm_ext and
                    self.priority == other.priority and
                    self.opsize16 == other.opsize16 and
                    self.suffix == other.suffix and
                    self.forbid_rex_b == other.forbid_rex_b and
                    self.require_mod_reg == other.require_mod_reg and
                    self.require_mod_mem == other.require_mod_mem and
                    self.vex_map == other.vex_map and
                    self.vex_pp == other.vex_pp and
                    self.vex_l == other.vex_l and
                    self.vex_w == other.vex_w and
                    self.vex_wig == other.vex_wig and
                    self.vex_alt_op == other.vex_alt_op and
                    self.vex_alt_pp == other.vex_alt_pp and
                    self.vex_commute == other.vex_commute
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('mnemonic', 'prefixes', 'rex_w', 'opcode', 'roles', 'modrm_ext', 'priority', 'opsize16', 'suffix', 'forbid_rex_b', 'require_mod_reg', 'require_mod_mem', 'vex_map', 'vex_pp', 'vex_l', 'vex_w', 'vex_wig', 'vex_alt_op', 'vex_alt_pp', 'vex_commute'))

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
                self.require_mod_reg,
                self.require_mod_mem,
                self.vex_map,
                self.vex_pp,
                self.vex_l,
                self.vex_w,
                self.vex_wig,
                self.vex_alt_op,
                self.vex_alt_pp,
                self.vex_commute,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mnemonic,
            prefixes,
            rex_w,
            opcode,
            roles,
            modrm_ext=__dc_gen__init__default__modrm_ext__,
            priority=__dc_gen__init__default__priority__,
            opsize16=__dc_gen__init__default__opsize16__,
            suffix=__dc_gen__init__default__suffix__,
            forbid_rex_b=__dc_gen__init__default__forbid_rex_b__,
            require_mod_reg=__dc_gen__init__default__require_mod_reg__,
            require_mod_mem=__dc_gen__init__default__require_mod_mem__,
            vex_map=__dc_gen__init__default__vex_map__,
            vex_pp=__dc_gen__init__default__vex_pp__,
            vex_l=__dc_gen__init__default__vex_l__,
            vex_w=__dc_gen__init__default__vex_w__,
            vex_wig=__dc_gen__init__default__vex_wig__,
            vex_alt_op=__dc_gen__init__default__vex_alt_op__,
            vex_alt_pp=__dc_gen__init__default__vex_alt_pp__,
            vex_commute=__dc_gen__init__default__vex_commute__,
        ):
            __dc_gen__object_setattr__(self, 'mnemonic', mnemonic)
            __dc_gen__object_setattr__(self, 'prefixes', prefixes)
            __dc_gen__object_setattr__(self, 'rex_w', rex_w)
            __dc_gen__object_setattr__(self, 'opcode', opcode)
            __dc_gen__object_setattr__(self, 'roles', roles)
            __dc_gen__object_setattr__(self, 'modrm_ext', modrm_ext)
            __dc_gen__object_setattr__(self, 'priority', priority)
            __dc_gen__object_setattr__(self, 'opsize16', opsize16)
            __dc_gen__object_setattr__(self, 'suffix', suffix)
            __dc_gen__object_setattr__(self, 'forbid_rex_b', forbid_rex_b)
            __dc_gen__object_setattr__(self, 'require_mod_reg', require_mod_reg)
            __dc_gen__object_setattr__(self, 'require_mod_mem', require_mod_mem)
            __dc_gen__object_setattr__(self, 'vex_map', vex_map)
            __dc_gen__object_setattr__(self, 'vex_pp', vex_pp)
            __dc_gen__object_setattr__(self, 'vex_l', vex_l)
            __dc_gen__object_setattr__(self, 'vex_w', vex_w)
            __dc_gen__object_setattr__(self, 'vex_wig', vex_wig)
            __dc_gen__object_setattr__(self, 'vex_alt_op', vex_alt_op)
            __dc_gen__object_setattr__(self, 'vex_alt_pp', vex_alt_pp)
            __dc_gen__object_setattr__(self, 'vex_commute', vex_commute)

        __dc_gen__set_cls_attr__(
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
                'require_mod_reg',
                'require_mod_mem',
                'vex_map',
                'vex_pp',
                'vex_l',
                'vex_w',
                'vex_wig',
                'vex_alt_op',
                'vex_alt_pp',
                'vex_commute',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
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
                f"forbid_rex_b={self.forbid_rex_b!r}, "
                f"require_mod_reg={self.require_mod_reg!r}, "
                f"require_mod_mem={self.require_mod_mem!r}, "
                f"vex_map={self.vex_map!r}, "
                f"vex_pp={self.vex_pp!r}, "
                f"vex_l={self.vex_l!r}, "
                f"vex_w={self.vex_w!r}, "
                f"vex_wig={self.vex_wig!r}, "
                f"vex_alt_op={self.vex_alt_op!r}, "
                f"vex_alt_pp={self.vex_alt_pp!r}, "
                f"vex_commute={self.vex_commute!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f3b8c8167edd2f200169985319674441e6d0a5cb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('reg_num', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('rm', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('opcode_reg'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False), (('vex_num', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False), (('imm', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False), (('rel', True, True, None, True, False, None, False, N"
            "one), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False"
            "), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.forms', 'DecodeFields'),
    ),
)
def _process_dataclass__f3b8c8167edd2f200169985319674441e6d0a5cb():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__imm__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__opcode_reg__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__reg_num__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__rel__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__rm__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__vex_num__ = __dc_gen__spec__.fields[3].default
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
                    self.reg_num == other.reg_num and
                    self.rm == other.rm and
                    self.opcode_reg == other.opcode_reg and
                    self.vex_num == other.vex_num and
                    self.imm == other.imm and
                    self.rel == other.rel
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('reg_num', 'rm', 'opcode_reg', 'vex_num', 'imm', 'rel'))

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
                self.reg_num,
                self.rm,
                self.opcode_reg,
                self.vex_num,
                self.imm,
                self.rel,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            reg_num=__dc_gen__init__default__reg_num__,
            rm=__dc_gen__init__default__rm__,
            opcode_reg=__dc_gen__init__default__opcode_reg__,
            vex_num=__dc_gen__init__default__vex_num__,
            imm=__dc_gen__init__default__imm__,
            rel=__dc_gen__init__default__rel__,
        ):
            __dc_gen__object_setattr__(self, 'reg_num', reg_num)
            __dc_gen__object_setattr__(self, 'rm', rm)
            __dc_gen__object_setattr__(self, 'opcode_reg', opcode_reg)
            __dc_gen__object_setattr__(self, 'vex_num', vex_num)
            __dc_gen__object_setattr__(self, 'imm', imm)
            __dc_gen__object_setattr__(self, 'rel', rel)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'reg_num',
                'rm',
                'opcode_reg',
                'vex_num',
                'imm',
                'rel',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"reg_num={self.reg_num!r}, "
                f"rm={self.rm!r}, "
                f"opcode_reg={self.opcode_reg!r}, "
                f"vex_num={self.vex_num!r}, "
                f"imm={self.imm!r}, "
                f"rel={self.rel!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a0b07b52413a799c3f513539d2d7c369095b1880',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.forms', 'FixedImmRole'),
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
    installer_sha1='ee768b5e1ae21899bd36174ee51cf84946890ecb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('register', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), "
            "(None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.forms', 'FixedRegRole'),
    ),
)
def _process_dataclass__ee768b5e1ae21899bd36174ee51cf84946890ecb():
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
                    self.register == other.register
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('register',))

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
                self.register,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            register,
        ):
            __dc_gen__object_setattr__(self, 'register', register)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"register={self.register!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4ba7e90c63d60ce99a6dcaab89ee70c100bbf179',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('size', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('signed', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('opsize"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.forms', 'ImmRole'),
    ),
)
def _process_dataclass__4ba7e90c63d60ce99a6dcaab89ee70c100bbf179():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__opsize__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__signed__ = __dc_gen__spec__.fields[1].default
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
                    self.size == other.size and
                    self.signed == other.signed and
                    self.opsize == other.opsize
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('size', 'signed', 'opsize'))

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
                self.size,
                self.signed,
                self.opsize,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            size,
            signed=__dc_gen__init__default__signed__,
            opsize=__dc_gen__init__default__opsize__,
        ):
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'signed', signed)
            __dc_gen__object_setattr__(self, 'opsize', opsize)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}, "
                f"signed={self.signed!r}, "
                f"opsize={self.opsize!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='12f3222e660b8790174ee39dede5e3ba0fc7ab81',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('width', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.forms', 'OpRegRole'),
        ('paal.asm.arch.amd64.forms', 'RegRole'),
        ('paal.asm.arch.amd64.forms', 'VexRole'),
    ),
)
def _process_dataclass__12f3222e660b8790174ee39dede5e3ba0fc7ab81():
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
                    self.cls == other.cls and
                    self.width == other.width
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'width'))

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
                self.cls,
                self.width,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            width,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'width', width)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"width={self.width!r}"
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
        ('paal.asm.arch.amd64.forms', 'OperandRole'),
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
    installer_sha1='c3a351e399d82f41115b72f9210ebcd20f85ae24',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('size', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('allow_symbol', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fa"
            "lse), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.forms', 'RelRole'),
    ),
)
def _process_dataclass__c3a351e399d82f41115b72f9210ebcd20f85ae24():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__allow_symbol__ = __dc_gen__spec__.fields[1].default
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
                    self.size == other.size and
                    self.allow_symbol == other.allow_symbol
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('size', 'allow_symbol'))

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
                self.size,
                self.allow_symbol,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            size,
            allow_symbol=__dc_gen__init__default__allow_symbol__,
        ):
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'allow_symbol', allow_symbol)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}, "
                f"allow_symbol={self.allow_symbol!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='919d62b5c33c5f61864bb0f78f03fcaa4b73157d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('width', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('reg_ok"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('mem_ok', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (Fa"
            "lse, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.forms', 'RmRole'),
    ),
)
def _process_dataclass__919d62b5c33c5f61864bb0f78f03fcaa4b73157d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__mem_ok__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__reg_ok__ = __dc_gen__spec__.fields[2].default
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
                    self.cls == other.cls and
                    self.width == other.width and
                    self.reg_ok == other.reg_ok and
                    self.mem_ok == other.mem_ok
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'width', 'reg_ok', 'mem_ok'))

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
                self.cls,
                self.width,
                self.reg_ok,
                self.mem_ok,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            width,
            reg_ok=__dc_gen__init__default__reg_ok__,
            mem_ok=__dc_gen__init__default__mem_ok__,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'width', width)
            __dc_gen__object_setattr__(self, 'reg_ok', reg_ok)
            __dc_gen__object_setattr__(self, 'mem_ok', mem_ok)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"width={self.width!r}, "
                f"reg_ok={self.reg_ok!r}, "
                f"mem_ok={self.mem_ok!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5a6ebca6249a646af781ba0104304949e4753d8a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('mnemonic', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('operands', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('"
            "lock', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,),"
            " (), ('add',), (False, False), ((), (), False, False), (), (False,), (True,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.instructions', 'Amd64Instruction'),
    ),
)
def _process_dataclass__5a6ebca6249a646af781ba0104304949e4753d8a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__lock__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__operands__ = __dc_gen__spec__.fields[1].default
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
                    self.mnemonic == other.mnemonic and
                    self.operands == other.operands and
                    self.lock == other.lock
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('mnemonic', 'operands', 'lock'))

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
                self.mnemonic,
                self.operands,
                self.lock,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mnemonic,
            operands=__dc_gen__init__default__operands__,
            lock=__dc_gen__init__default__lock__,
        ):
            __dc_gen__object_setattr__(self, 'mnemonic', mnemonic)
            __dc_gen__object_setattr__(self, 'operands', operands)
            __dc_gen__object_setattr__(self, 'lock', lock)

        __dc_gen__set_cls_attr__(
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
    installer_sha1='6fcc77edb427eadea3b597e1afc4329598a82067',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('base', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('index', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('scale', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False), (('disp', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', False), (('segment', True, True, None, True, False,"
            " None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, True), ((), ()"
            ", False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.operands', 'Amd64Memory'),
    ),
)
def _process_dataclass__6fcc77edb427eadea3b597e1afc4329598a82067():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__base__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__disp__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__index__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__scale__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__segment__ = __dc_gen__spec__.fields[4].default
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
                    self.scale == other.scale and
                    self.disp == other.disp and
                    self.segment == other.segment
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('base', 'index', 'scale', 'disp', 'segment'))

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
                self.scale,
                self.disp,
                self.segment,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            base=__dc_gen__init__default__base__,
            index=__dc_gen__init__default__index__,
            scale=__dc_gen__init__default__scale__,
            disp=__dc_gen__init__default__disp__,
            segment=__dc_gen__init__default__segment__,
        ):
            __dc_gen__object_setattr__(self, 'base', base)
            __dc_gen__object_setattr__(self, 'index', index)
            __dc_gen__object_setattr__(self, 'scale', scale)
            __dc_gen__object_setattr__(self, 'disp', disp)
            __dc_gen__object_setattr__(self, 'segment', segment)
            self.__post_init__()

        __dc_gen__set_cls_attr__(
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
                'segment',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"base={self.base!r}, "
                f"index={self.index!r}, "
                f"scale={self.scale!r}, "
                f"disp={self.disp!r}, "
                f"segment={self.segment!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='58a6db60894308894d6d16585d7545c4c75e8a1c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('width',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('number', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('needs_rex', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (True,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.arch.amd64.registers', 'Amd64Register'),
    ),
)
def _process_dataclass__58a6db60894308894d6d16585d7545c4c75e8a1c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__needs_rex__ = __dc_gen__spec__.fields[4].default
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
                    self.name == other.name and
                    self.cls == other.cls and
                    self.width == other.width and
                    self.number == other.number and
                    self.needs_rex == other.needs_rex
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'cls', 'width', 'number', 'needs_rex'))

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
                self.cls,
                self.width,
                self.number,
                self.needs_rex,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            cls,
            width,
            number,
            needs_rex=__dc_gen__init__default__needs_rex__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'width', width)
            __dc_gen__object_setattr__(self, 'number', number)
            __dc_gen__object_setattr__(self, 'needs_rex', needs_rex)

        __dc_gen__set_cls_attr__(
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
