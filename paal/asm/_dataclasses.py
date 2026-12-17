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
    installer_sha1='9de2ac32d52794c9da9a41513b376160bb0fedb7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('address', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('data', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('instr"
            "uction', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('text', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('branch_target', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', Fals"
            "e), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.disasm.sweeps', 'DecodedInstruction'),
    ),
)
def _process_dataclass__9de2ac32d52794c9da9a41513b376160bb0fedb7():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__branch_target__ = __paal_dataclass__spec__.fields[4].default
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
                    self.address == other.address and
                    self.data == other.data and
                    self.instruction == other.instruction and
                    self.text == other.text and
                    self.branch_target == other.branch_target
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('address', 'data', 'instruction', 'text', 'branch_target'))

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
                self.address,
                self.data,
                self.instruction,
                self.text,
                self.branch_target,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            address,
            data,
            instruction,
            text,
            branch_target=__paal_dataclass__init__default__branch_target__,
        ):
            __paal_dataclass__object_setattr__(self, 'address', address)
            __paal_dataclass__object_setattr__(self, 'data', data)
            __paal_dataclass__object_setattr__(self, 'instruction', instruction)
            __paal_dataclass__object_setattr__(self, 'text', text)
            __paal_dataclass__object_setattr__(self, 'branch_target', branch_target)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'address',
                'data',
                'instruction',
                'text',
                'branch_target',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"address={self.address!r}, "
                f"data={self.data!r}, "
                f"instruction={self.instruction!r}, "
                f"text={self.text!r}, "
                f"branch_target={self.branch_target!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3aba586b6eef6fef8094fb365e0b05ae5d8e83e2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('decode_at', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('format', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'min_step', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('branch_ta"
            "rget', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,"
            "), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.disasm.sweeps', '_ArchDisasm'),
    ),
)
def _process_dataclass__3aba586b6eef6fef8094fb365e0b05ae5d8e83e2():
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
                    self.decode_at == other.decode_at and
                    self.format == other.format and
                    self.min_step == other.min_step and
                    self.branch_target == other.branch_target
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('decode_at', 'format', 'min_step', 'branch_target'))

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
                self.decode_at,
                self.format,
                self.min_step,
                self.branch_target,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            decode_at,
            format,
            min_step,
            branch_target,
        ):
            __paal_dataclass__object_setattr__(self, 'decode_at', decode_at)
            __paal_dataclass__object_setattr__(self, 'format', format)
            __paal_dataclass__object_setattr__(self, 'min_step', min_step)
            __paal_dataclass__object_setattr__(self, 'branch_target', branch_target)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'decode_at',
                'format',
                'min_step',
                'branch_target',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"decode_at={self.decode_at!r}, "
                f"format={self.format!r}, "
                f"min_step={self.min_step!r}, "
                f"branch_target={self.branch_target!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b34bb4579d32e33bed623aee807efa7cfec05b61',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('data', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('relocations', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('l"
            "abel_offsets', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('alignm"
            "ent', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), "
            "(), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.fragments', 'Fragment'),
    ),
)
def _process_dataclass__b34bb4579d32e33bed623aee807efa7cfec05b61():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__alignment__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__relocations__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__label_offsets__ = __paal_dataclass__spec__.fields[2].default_factory
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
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
                    self.data == other.data and
                    self.relocations == other.relocations and
                    self.label_offsets == other.label_offsets and
                    self.alignment == other.alignment
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('data', 'relocations', 'label_offsets', 'alignment'))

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
                self.data,
                self.relocations,
                self.label_offsets,
                self.alignment,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            data,
            relocations=__paal_dataclass__init__default__relocations__,
            label_offsets=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            alignment=__paal_dataclass__init__default__alignment__,
        ):
            __paal_dataclass__object_setattr__(self, 'data', data)
            __paal_dataclass__object_setattr__(self, 'relocations', relocations)
            __paal_dataclass__object_setattr__(self, 'label_offsets', __paal_dataclass__init__factory__label_offsets__() if label_offsets is __paal_dataclass__HAS_DEFAULT_FACTORY__ else label_offsets)
            __paal_dataclass__object_setattr__(self, 'alignment', alignment)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'data',
                'relocations',
                'label_offsets',
                'alignment',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"data={self.data!r}, "
                f"relocations={self.relocations!r}, "
                f"label_offsets={self.label_offsets!r}, "
                f"alignment={self.alignment!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='45f0df496179576fcc4016f83a2120a9cfda38a5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('data', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('base', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('symbols'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ()"
            ", ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.linking', 'LinkedImage'),
    ),
)
def _process_dataclass__45f0df496179576fcc4016f83a2120a9cfda38a5():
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
                    self.data == other.data and
                    self.base == other.base and
                    self.symbols == other.symbols
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('data', 'base', 'symbols'))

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
                self.data,
                self.base,
                self.symbols,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            data,
            base,
            symbols,
        ):
            __paal_dataclass__object_setattr__(self, 'data', data)
            __paal_dataclass__object_setattr__(self, 'base', base)
            __paal_dataclass__object_setattr__(self, 'symbols', symbols)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'data',
                'base',
                'symbols',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"data={self.data!r}, "
                f"base={self.base!r}, "
                f"symbols={self.symbols!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='91321e2669db4e0752d7e2ade1c1794125a4f82a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('symbol', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('elf_"
            "type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addend', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add"
            "', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.reading', 'ReadRelocation'),
    ),
)
def _process_dataclass__91321e2669db4e0752d7e2ade1c1794125a4f82a():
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
                    self.offset == other.offset and
                    self.symbol == other.symbol and
                    self.elf_type == other.elf_type and
                    self.addend == other.addend
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('offset', 'symbol', 'elf_type', 'addend'))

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
                self.offset,
                self.symbol,
                self.elf_type,
                self.addend,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            symbol,
            elf_type,
            addend,
        ):
            __paal_dataclass__object_setattr__(self, 'offset', offset)
            __paal_dataclass__object_setattr__(self, 'symbol', symbol)
            __paal_dataclass__object_setattr__(self, 'elf_type', elf_type)
            __paal_dataclass__object_setattr__(self, 'addend', addend)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'offset',
                'symbol',
                'elf_type',
                'addend',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"offset={self.offset!r}, "
                f"symbol={self.symbol!r}, "
                f"elf_type={self.elf_type!r}, "
                f"addend={self.addend!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='641dc577efdcd026dade5a915bcb2727339561d4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('sh_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('flags"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('data', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('addralign', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (Fal"
            "se, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.reading', 'ReadSection'),
    ),
)
def _process_dataclass__641dc577efdcd026dade5a915bcb2727339561d4():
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
                    self.name == other.name and
                    self.sh_type == other.sh_type and
                    self.flags == other.flags and
                    self.data == other.data and
                    self.addralign == other.addralign
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'sh_type', 'flags', 'data', 'addralign'))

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
                self.sh_type,
                self.flags,
                self.data,
                self.addralign,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            sh_type,
            flags,
            data,
            addralign,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'sh_type', sh_type)
            __paal_dataclass__object_setattr__(self, 'flags', flags)
            __paal_dataclass__object_setattr__(self, 'data', data)
            __paal_dataclass__object_setattr__(self, 'addralign', addralign)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'sh_type',
                'flags',
                'data',
                'addralign',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"sh_type={self.sh_type!r}, "
                f"flags={self.flags!r}, "
                f"data={self.data!r}, "
                f"addralign={self.addralign!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='36bea7fb10b9ebaeeb0daa8273decf591b218d2b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('binding', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kind'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('section', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('value', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False), (('size', True, True, None, True, False, None,"
            " False, None), 'instance', 'missing', False), (('is_section', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False"
            ", False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.reading', 'ReadSymbol'),
    ),
)
def _process_dataclass__36bea7fb10b9ebaeeb0daa8273decf591b218d2b():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__is_section__ = __paal_dataclass__spec__.fields[6].default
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
                    self.name == other.name and
                    self.binding == other.binding and
                    self.kind == other.kind and
                    self.section == other.section and
                    self.value == other.value and
                    self.size == other.size and
                    self.is_section == other.is_section
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'binding', 'kind', 'section', 'value', 'size', 'is_section'))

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
                self.binding,
                self.kind,
                self.section,
                self.value,
                self.size,
                self.is_section,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            binding,
            kind,
            section,
            value,
            size,
            is_section=__paal_dataclass__init__default__is_section__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'binding', binding)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'section', section)
            __paal_dataclass__object_setattr__(self, 'value', value)
            __paal_dataclass__object_setattr__(self, 'size', size)
            __paal_dataclass__object_setattr__(self, 'is_section', is_section)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'binding',
                'kind',
                'section',
                'value',
                'size',
                'is_section',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"binding={self.binding!r}, "
                f"kind={self.kind!r}, "
                f"section={self.section!r}, "
                f"value={self.value!r}, "
                f"size={self.size!r}, "
                f"is_section={self.is_section!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='eae09d33ae2cdb068372eea60cfc77c73f6495e8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('e_type', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('e_machine', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('e"
            "_shoff', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('e_shnum', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('e_shstrndx', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('e_entry', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('e_phoff', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', False), (('e_flags', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False, F"
            "alse), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.structs', 'Elf64Header'),
    ),
)
def _process_dataclass__eae09d33ae2cdb068372eea60cfc77c73f6495e8():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__e_entry__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__e_flags__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__e_phoff__ = __paal_dataclass__spec__.fields[6].default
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
                    self.e_type == other.e_type and
                    self.e_machine == other.e_machine and
                    self.e_shoff == other.e_shoff and
                    self.e_shnum == other.e_shnum and
                    self.e_shstrndx == other.e_shstrndx and
                    self.e_entry == other.e_entry and
                    self.e_phoff == other.e_phoff and
                    self.e_flags == other.e_flags
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('e_type', 'e_machine', 'e_shoff', 'e_shnum', 'e_shstrndx', 'e_entry', 'e_phoff', 'e_flags'))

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
                self.e_type,
                self.e_machine,
                self.e_shoff,
                self.e_shnum,
                self.e_shstrndx,
                self.e_entry,
                self.e_phoff,
                self.e_flags,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            e_type,
            e_machine,
            e_shoff,
            e_shnum,
            e_shstrndx,
            e_entry=__paal_dataclass__init__default__e_entry__,
            e_phoff=__paal_dataclass__init__default__e_phoff__,
            e_flags=__paal_dataclass__init__default__e_flags__,
        ):
            __paal_dataclass__object_setattr__(self, 'e_type', e_type)
            __paal_dataclass__object_setattr__(self, 'e_machine', e_machine)
            __paal_dataclass__object_setattr__(self, 'e_shoff', e_shoff)
            __paal_dataclass__object_setattr__(self, 'e_shnum', e_shnum)
            __paal_dataclass__object_setattr__(self, 'e_shstrndx', e_shstrndx)
            __paal_dataclass__object_setattr__(self, 'e_entry', e_entry)
            __paal_dataclass__object_setattr__(self, 'e_phoff', e_phoff)
            __paal_dataclass__object_setattr__(self, 'e_flags', e_flags)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'e_type',
                'e_machine',
                'e_shoff',
                'e_shnum',
                'e_shstrndx',
                'e_entry',
                'e_phoff',
                'e_flags',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"e_type={self.e_type!r}, "
                f"e_machine={self.e_machine!r}, "
                f"e_shoff={self.e_shoff!r}, "
                f"e_shnum={self.e_shnum!r}, "
                f"e_shstrndx={self.e_shstrndx!r}, "
                f"e_entry={self.e_entry!r}, "
                f"e_phoff={self.e_phoff!r}, "
                f"e_flags={self.e_flags!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e78064ea16383e128dc189c8bad577adb49da5bd',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('r_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('r_info', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r_"
            "addend', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fals"
            "e,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.structs', 'Elf64Rela'),
    ),
)
def _process_dataclass__e78064ea16383e128dc189c8bad577adb49da5bd():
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
                    self.r_offset == other.r_offset and
                    self.r_info == other.r_info and
                    self.r_addend == other.r_addend
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('r_offset', 'r_info', 'r_addend'))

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
                self.r_offset,
                self.r_info,
                self.r_addend,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            r_offset,
            r_info,
            r_addend,
        ):
            __paal_dataclass__object_setattr__(self, 'r_offset', r_offset)
            __paal_dataclass__object_setattr__(self, 'r_info', r_info)
            __paal_dataclass__object_setattr__(self, 'r_addend', r_addend)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'r_offset',
                'r_info',
                'r_addend',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"r_offset={self.r_offset!r}, "
                f"r_info={self.r_info!r}, "
                f"r_addend={self.r_addend!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c1c100420996699f2bf6bcce20bd59250a6ff0fc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('sh_name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('sh_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sh"
            "_flags', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('sh_addr', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False), (('sh_offset', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False), (('sh_size', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False), (('sh_link', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'value', False), (('sh_info', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', False), (('sh_addralign', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False), (('sh_entsize', True, True, None, True, False, None, False, None), 'instance', 'value', "
            "False)), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fal"
            "se,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.structs', 'Elf64SectionHeader'),
    ),
)
def _process_dataclass__c1c100420996699f2bf6bcce20bd59250a6ff0fc():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__sh_addr__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__sh_addralign__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default__sh_entsize__ = __paal_dataclass__spec__.fields[9].default
        __paal_dataclass__init__default__sh_flags__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__sh_info__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__sh_link__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__sh_offset__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__sh_size__ = __paal_dataclass__spec__.fields[5].default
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
                    self.sh_name == other.sh_name and
                    self.sh_type == other.sh_type and
                    self.sh_flags == other.sh_flags and
                    self.sh_addr == other.sh_addr and
                    self.sh_offset == other.sh_offset and
                    self.sh_size == other.sh_size and
                    self.sh_link == other.sh_link and
                    self.sh_info == other.sh_info and
                    self.sh_addralign == other.sh_addralign and
                    self.sh_entsize == other.sh_entsize
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('sh_name', 'sh_type', 'sh_flags', 'sh_addr', 'sh_offset', 'sh_size', 'sh_link', 'sh_info', 'sh_addralign', 'sh_entsize'))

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
                self.sh_name,
                self.sh_type,
                self.sh_flags,
                self.sh_addr,
                self.sh_offset,
                self.sh_size,
                self.sh_link,
                self.sh_info,
                self.sh_addralign,
                self.sh_entsize,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            sh_name,
            sh_type,
            sh_flags=__paal_dataclass__init__default__sh_flags__,
            sh_addr=__paal_dataclass__init__default__sh_addr__,
            sh_offset=__paal_dataclass__init__default__sh_offset__,
            sh_size=__paal_dataclass__init__default__sh_size__,
            sh_link=__paal_dataclass__init__default__sh_link__,
            sh_info=__paal_dataclass__init__default__sh_info__,
            sh_addralign=__paal_dataclass__init__default__sh_addralign__,
            sh_entsize=__paal_dataclass__init__default__sh_entsize__,
        ):
            __paal_dataclass__object_setattr__(self, 'sh_name', sh_name)
            __paal_dataclass__object_setattr__(self, 'sh_type', sh_type)
            __paal_dataclass__object_setattr__(self, 'sh_flags', sh_flags)
            __paal_dataclass__object_setattr__(self, 'sh_addr', sh_addr)
            __paal_dataclass__object_setattr__(self, 'sh_offset', sh_offset)
            __paal_dataclass__object_setattr__(self, 'sh_size', sh_size)
            __paal_dataclass__object_setattr__(self, 'sh_link', sh_link)
            __paal_dataclass__object_setattr__(self, 'sh_info', sh_info)
            __paal_dataclass__object_setattr__(self, 'sh_addralign', sh_addralign)
            __paal_dataclass__object_setattr__(self, 'sh_entsize', sh_entsize)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'sh_name',
                'sh_type',
                'sh_flags',
                'sh_addr',
                'sh_offset',
                'sh_size',
                'sh_link',
                'sh_info',
                'sh_addralign',
                'sh_entsize',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"sh_name={self.sh_name!r}, "
                f"sh_type={self.sh_type!r}, "
                f"sh_flags={self.sh_flags!r}, "
                f"sh_addr={self.sh_addr!r}, "
                f"sh_offset={self.sh_offset!r}, "
                f"sh_size={self.sh_size!r}, "
                f"sh_link={self.sh_link!r}, "
                f"sh_info={self.sh_info!r}, "
                f"sh_addralign={self.sh_addralign!r}, "
                f"sh_entsize={self.sh_entsize!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c13e31387b344327fe6d97f003e894f2f3b62d6b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('st_name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('st_info', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('st"
            "_other', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('st_shndx', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('st_value', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('st_size', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (False"
            ", False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.structs', 'Elf64Symbol'),
    ),
)
def _process_dataclass__c13e31387b344327fe6d97f003e894f2f3b62d6b():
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
                    self.st_name == other.st_name and
                    self.st_info == other.st_info and
                    self.st_other == other.st_other and
                    self.st_shndx == other.st_shndx and
                    self.st_value == other.st_value and
                    self.st_size == other.st_size
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('st_name', 'st_info', 'st_other', 'st_shndx', 'st_value', 'st_size'))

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
                self.st_name,
                self.st_info,
                self.st_other,
                self.st_shndx,
                self.st_value,
                self.st_size,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            st_name,
            st_info,
            st_other,
            st_shndx,
            st_value,
            st_size,
        ):
            __paal_dataclass__object_setattr__(self, 'st_name', st_name)
            __paal_dataclass__object_setattr__(self, 'st_info', st_info)
            __paal_dataclass__object_setattr__(self, 'st_other', st_other)
            __paal_dataclass__object_setattr__(self, 'st_shndx', st_shndx)
            __paal_dataclass__object_setattr__(self, 'st_value', st_value)
            __paal_dataclass__object_setattr__(self, 'st_size', st_size)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'st_name',
                'st_info',
                'st_other',
                'st_shndx',
                'st_value',
                'st_size',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"st_name={self.st_name!r}, "
                f"st_info={self.st_info!r}, "
                f"st_other={self.st_other!r}, "
                f"st_shndx={self.st_shndx!r}, "
                f"st_value={self.st_value!r}, "
                f"st_size={self.st_size!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='321ea13d79012235a75e0ff06a859b6e62ae0394',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('machine', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('reloc_types', True, True, None, True, False, None, False, None), 'instance', 'missing', False))"
            ", False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.targets', 'ElfTarget'),
    ),
)
def _process_dataclass__321ea13d79012235a75e0ff06a859b6e62ae0394():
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
                    self.machine == other.machine and
                    self.reloc_types == other.reloc_types
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('machine', 'reloc_types'))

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
                self.machine,
                self.reloc_types,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            machine,
            reloc_types,
        ):
            __paal_dataclass__object_setattr__(self, 'machine', machine)
            __paal_dataclass__object_setattr__(self, 'reloc_types', reloc_types)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'machine',
                'reloc_types',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"machine={self.machine!r}, "
                f"reloc_types={self.reloc_types!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='aff45221a45a181aa18eb1ff9345902c6ec875dd',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('sh_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('flag"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('data', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('addralign', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'missing', False), (('entsize', True, True, None, True, False,"
            " None, False, None), 'instance', 'value', False), (('link', True, True, None, True, False, None, False, No"
            "ne), 'instance', 'value', False), (('info', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False), (('size_override', True, True, None, True, False, None, False, None), 'instance', 'value"
            "', False)), False), ((False,), (), ('set_none', False), (False, False), ((), (), False, False), (), (False"
            ",), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.writing', '_Blob'),
    ),
)
def _process_dataclass__aff45221a45a181aa18eb1ff9345902c6ec875dd():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__entsize__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__info__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__link__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__size_override__ = __paal_dataclass__spec__.fields[8].default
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
                    self.name == other.name and
                    self.sh_type == other.sh_type and
                    self.flags == other.flags and
                    self.data == other.data and
                    self.addralign == other.addralign and
                    self.entsize == other.entsize and
                    self.link == other.link and
                    self.info == other.info and
                    self.size_override == other.size_override
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            sh_type,
            flags,
            data,
            addralign,
            entsize=__paal_dataclass__init__default__entsize__,
            link=__paal_dataclass__init__default__link__,
            info=__paal_dataclass__init__default__info__,
            size_override=__paal_dataclass__init__default__size_override__,
        ):
            self.name = name
            self.sh_type = sh_type
            self.flags = flags
            self.data = data
            self.addralign = addralign
            self.entsize = entsize
            self.link = link
            self.info = info
            self.size_override = size_override

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'sh_type',
                'flags',
                'data',
                'addralign',
                'entsize',
                'link',
                'info',
                'size_override',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"sh_type={self.sh_type!r}, "
                f"flags={self.flags!r}, "
                f"data={self.data!r}, "
                f"addralign={self.addralign!r}, "
                f"entsize={self.entsize!r}, "
                f"link={self.link!r}, "
                f"info={self.info!r}, "
                f"size_override={self.size_override!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='74d2a2364241a85e29a708a4e269c56209cd0c9f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('address', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('symbol', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('mac"
            "ho_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('pcrel', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('length', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('extern', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'missing', False), (('value', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (False, False), ((), (),"
            " False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.reading', 'ReadMachoRelocation'),
    ),
)
def _process_dataclass__74d2a2364241a85e29a708a4e269c56209cd0c9f():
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
                    self.address == other.address and
                    self.symbol == other.symbol and
                    self.macho_type == other.macho_type and
                    self.pcrel == other.pcrel and
                    self.length == other.length and
                    self.extern == other.extern and
                    self.value == other.value
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('address', 'symbol', 'macho_type', 'pcrel', 'length', 'extern', 'value'))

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
                self.address,
                self.symbol,
                self.macho_type,
                self.pcrel,
                self.length,
                self.extern,
                self.value,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            address,
            symbol,
            macho_type,
            pcrel,
            length,
            extern,
            value,
        ):
            __paal_dataclass__object_setattr__(self, 'address', address)
            __paal_dataclass__object_setattr__(self, 'symbol', symbol)
            __paal_dataclass__object_setattr__(self, 'macho_type', macho_type)
            __paal_dataclass__object_setattr__(self, 'pcrel', pcrel)
            __paal_dataclass__object_setattr__(self, 'length', length)
            __paal_dataclass__object_setattr__(self, 'extern', extern)
            __paal_dataclass__object_setattr__(self, 'value', value)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'address',
                'symbol',
                'macho_type',
                'pcrel',
                'length',
                'extern',
                'value',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"address={self.address!r}, "
                f"symbol={self.symbol!r}, "
                f"macho_type={self.macho_type!r}, "
                f"pcrel={self.pcrel!r}, "
                f"length={self.length!r}, "
                f"extern={self.extern!r}, "
                f"value={self.value!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8837b96e809121eadac26e9a91e4d09d500e7b8f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('sectname', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('segname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('a"
            "ddr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('flags', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('data', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.reading', 'ReadMachoSection'),
    ),
)
def _process_dataclass__8837b96e809121eadac26e9a91e4d09d500e7b8f():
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
                    self.sectname == other.sectname and
                    self.segname == other.segname and
                    self.addr == other.addr and
                    self.size == other.size and
                    self.flags == other.flags and
                    self.data == other.data
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('sectname', 'segname', 'addr', 'size', 'flags', 'data'))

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
                self.sectname,
                self.segname,
                self.addr,
                self.size,
                self.flags,
                self.data,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            sectname,
            segname,
            addr,
            size,
            flags,
            data,
        ):
            __paal_dataclass__object_setattr__(self, 'sectname', sectname)
            __paal_dataclass__object_setattr__(self, 'segname', segname)
            __paal_dataclass__object_setattr__(self, 'addr', addr)
            __paal_dataclass__object_setattr__(self, 'size', size)
            __paal_dataclass__object_setattr__(self, 'flags', flags)
            __paal_dataclass__object_setattr__(self, 'data', data)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'sectname',
                'segname',
                'addr',
                'size',
                'flags',
                'data',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"sectname={self.sectname!r}, "
                f"segname={self.segname!r}, "
                f"addr={self.addr!r}, "
                f"size={self.size!r}, "
                f"flags={self.flags!r}, "
                f"data={self.data!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5eb073714df21121f4158375c75fa07ca2a5f3ca',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('binding', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kind'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('section_index', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('value', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', False), (('defined', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (False, Fal"
            "se), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.reading', 'ReadMachoSymbol'),
    ),
)
def _process_dataclass__5eb073714df21121f4158375c75fa07ca2a5f3ca():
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
                    self.name == other.name and
                    self.binding == other.binding and
                    self.kind == other.kind and
                    self.section_index == other.section_index and
                    self.value == other.value and
                    self.defined == other.defined
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'binding', 'kind', 'section_index', 'value', 'defined'))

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
                self.binding,
                self.kind,
                self.section_index,
                self.value,
                self.defined,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            binding,
            kind,
            section_index,
            value,
            defined,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'binding', binding)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'section_index', section_index)
            __paal_dataclass__object_setattr__(self, 'value', value)
            __paal_dataclass__object_setattr__(self, 'defined', defined)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'binding',
                'kind',
                'section_index',
                'value',
                'defined',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"binding={self.binding!r}, "
                f"kind={self.kind!r}, "
                f"section_index={self.section_index!r}, "
                f"value={self.value!r}, "
                f"defined={self.defined!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1bb6dbcecbf86fd71d5e69fd78e8c19469a87ec3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('platform', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('minos', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sdk"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'BuildVersionCommand'),
    ),
)
def _process_dataclass__1bb6dbcecbf86fd71d5e69fd78e8c19469a87ec3():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__sdk__ = __paal_dataclass__spec__.fields[2].default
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
                    self.platform == other.platform and
                    self.minos == other.minos and
                    self.sdk == other.sdk
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('platform', 'minos', 'sdk'))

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
                self.platform,
                self.minos,
                self.sdk,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            platform,
            minos,
            sdk=__paal_dataclass__init__default__sdk__,
        ):
            __paal_dataclass__object_setattr__(self, 'platform', platform)
            __paal_dataclass__object_setattr__(self, 'minos', minos)
            __paal_dataclass__object_setattr__(self, 'sdk', sdk)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'platform',
                'minos',
                'sdk',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"platform={self.platform!r}, "
                f"minos={self.minos!r}, "
                f"sdk={self.sdk!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0d9d5007c78b80e55cc203838efcfdfb74fa1e3b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('ilocalsym', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('nlocalsym', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('iextdefsym', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('nextde"
            "fsym', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('iundefsym', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('nundefsym', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', Fal"
            "se), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'DysymtabCommand'),
    ),
)
def _process_dataclass__0d9d5007c78b80e55cc203838efcfdfb74fa1e3b():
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
                    self.ilocalsym == other.ilocalsym and
                    self.nlocalsym == other.nlocalsym and
                    self.iextdefsym == other.iextdefsym and
                    self.nextdefsym == other.nextdefsym and
                    self.iundefsym == other.iundefsym and
                    self.nundefsym == other.nundefsym
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('ilocalsym', 'nlocalsym', 'iextdefsym', 'nextdefsym', 'iundefsym', 'nundefsym'))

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
                self.ilocalsym,
                self.nlocalsym,
                self.iextdefsym,
                self.nextdefsym,
                self.iundefsym,
                self.nundefsym,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ilocalsym,
            nlocalsym,
            iextdefsym,
            nextdefsym,
            iundefsym,
            nundefsym,
        ):
            __paal_dataclass__object_setattr__(self, 'ilocalsym', ilocalsym)
            __paal_dataclass__object_setattr__(self, 'nlocalsym', nlocalsym)
            __paal_dataclass__object_setattr__(self, 'iextdefsym', iextdefsym)
            __paal_dataclass__object_setattr__(self, 'nextdefsym', nextdefsym)
            __paal_dataclass__object_setattr__(self, 'iundefsym', iundefsym)
            __paal_dataclass__object_setattr__(self, 'nundefsym', nundefsym)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ilocalsym',
                'nlocalsym',
                'iextdefsym',
                'nextdefsym',
                'iundefsym',
                'nundefsym',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ilocalsym={self.ilocalsym!r}, "
                f"nlocalsym={self.nlocalsym!r}, "
                f"iextdefsym={self.iextdefsym!r}, "
                f"nextdefsym={self.nextdefsym!r}, "
                f"iundefsym={self.iundefsym!r}, "
                f"nundefsym={self.nundefsym!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c2d0834e9b4188844e3b549c33e1dbec5946d13d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('cputype', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('cpusubtype', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'filetype', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ncmds', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sizeofcmds', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('flags', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (False"
            ", False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'MachHeader'),
    ),
)
def _process_dataclass__c2d0834e9b4188844e3b549c33e1dbec5946d13d():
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
                    self.cputype == other.cputype and
                    self.cpusubtype == other.cpusubtype and
                    self.filetype == other.filetype and
                    self.ncmds == other.ncmds and
                    self.sizeofcmds == other.sizeofcmds and
                    self.flags == other.flags
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cputype', 'cpusubtype', 'filetype', 'ncmds', 'sizeofcmds', 'flags'))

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
                self.cputype,
                self.cpusubtype,
                self.filetype,
                self.ncmds,
                self.sizeofcmds,
                self.flags,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cputype,
            cpusubtype,
            filetype,
            ncmds,
            sizeofcmds,
            flags,
        ):
            __paal_dataclass__object_setattr__(self, 'cputype', cputype)
            __paal_dataclass__object_setattr__(self, 'cpusubtype', cpusubtype)
            __paal_dataclass__object_setattr__(self, 'filetype', filetype)
            __paal_dataclass__object_setattr__(self, 'ncmds', ncmds)
            __paal_dataclass__object_setattr__(self, 'sizeofcmds', sizeofcmds)
            __paal_dataclass__object_setattr__(self, 'flags', flags)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cputype',
                'cpusubtype',
                'filetype',
                'ncmds',
                'sizeofcmds',
                'flags',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cputype={self.cputype!r}, "
                f"cpusubtype={self.cpusubtype!r}, "
                f"filetype={self.filetype!r}, "
                f"ncmds={self.ncmds!r}, "
                f"sizeofcmds={self.sizeofcmds!r}, "
                f"flags={self.flags!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c9ac73121df671f78f5877fb3a27894a8c1c0fb3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('n_strx', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('n_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('n_se"
            "ct', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('n_desc', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False), (('n_value', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (F"
            "alse, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'Nlist64'),
    ),
)
def _process_dataclass__c9ac73121df671f78f5877fb3a27894a8c1c0fb3():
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
                    self.n_strx == other.n_strx and
                    self.n_type == other.n_type and
                    self.n_sect == other.n_sect and
                    self.n_desc == other.n_desc and
                    self.n_value == other.n_value
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('n_strx', 'n_type', 'n_sect', 'n_desc', 'n_value'))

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
                self.n_strx,
                self.n_type,
                self.n_sect,
                self.n_desc,
                self.n_value,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            n_strx,
            n_type,
            n_sect,
            n_desc,
            n_value,
        ):
            __paal_dataclass__object_setattr__(self, 'n_strx', n_strx)
            __paal_dataclass__object_setattr__(self, 'n_type', n_type)
            __paal_dataclass__object_setattr__(self, 'n_sect', n_sect)
            __paal_dataclass__object_setattr__(self, 'n_desc', n_desc)
            __paal_dataclass__object_setattr__(self, 'n_value', n_value)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'n_strx',
                'n_type',
                'n_sect',
                'n_desc',
                'n_value',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"n_strx={self.n_strx!r}, "
                f"n_type={self.n_type!r}, "
                f"n_sect={self.n_sect!r}, "
                f"n_desc={self.n_desc!r}, "
                f"n_value={self.n_value!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7234ac3953304323772c4e0c3e848ec3d7829167',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('r_address', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('r_symbolnum', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('r_pcrel', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r_lengt"
            "h', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r_extern', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('r_type', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (F"
            "alse, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'RelocationInfo'),
    ),
)
def _process_dataclass__7234ac3953304323772c4e0c3e848ec3d7829167():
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
                    self.r_address == other.r_address and
                    self.r_symbolnum == other.r_symbolnum and
                    self.r_pcrel == other.r_pcrel and
                    self.r_length == other.r_length and
                    self.r_extern == other.r_extern and
                    self.r_type == other.r_type
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('r_address', 'r_symbolnum', 'r_pcrel', 'r_length', 'r_extern', 'r_type'))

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
                self.r_address,
                self.r_symbolnum,
                self.r_pcrel,
                self.r_length,
                self.r_extern,
                self.r_type,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            r_address,
            r_symbolnum,
            r_pcrel,
            r_length,
            r_extern,
            r_type,
        ):
            __paal_dataclass__object_setattr__(self, 'r_address', r_address)
            __paal_dataclass__object_setattr__(self, 'r_symbolnum', r_symbolnum)
            __paal_dataclass__object_setattr__(self, 'r_pcrel', r_pcrel)
            __paal_dataclass__object_setattr__(self, 'r_length', r_length)
            __paal_dataclass__object_setattr__(self, 'r_extern', r_extern)
            __paal_dataclass__object_setattr__(self, 'r_type', r_type)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'r_address',
                'r_symbolnum',
                'r_pcrel',
                'r_length',
                'r_extern',
                'r_type',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"r_address={self.r_address!r}, "
                f"r_symbolnum={self.r_symbolnum!r}, "
                f"r_pcrel={self.r_pcrel!r}, "
                f"r_length={self.r_length!r}, "
                f"r_extern={self.r_extern!r}, "
                f"r_type={self.r_type!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c4b06fb4ba3389e17b46bcf75cb0b839308677e1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('sectname', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('segname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('a"
            "ddr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('align', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', False), (('reloff', True, True, None, True, False, None, False, N"
            "one), 'instance', 'missing', False), (('nreloc', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', False), (('flags', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), "
            "(False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'Section64'),
    ),
)
def _process_dataclass__c4b06fb4ba3389e17b46bcf75cb0b839308677e1():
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
                    self.sectname == other.sectname and
                    self.segname == other.segname and
                    self.addr == other.addr and
                    self.size == other.size and
                    self.offset == other.offset and
                    self.align == other.align and
                    self.reloff == other.reloff and
                    self.nreloc == other.nreloc and
                    self.flags == other.flags
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('sectname', 'segname', 'addr', 'size', 'offset', 'align', 'reloff', 'nreloc', 'flags'))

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
                self.sectname,
                self.segname,
                self.addr,
                self.size,
                self.offset,
                self.align,
                self.reloff,
                self.nreloc,
                self.flags,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            sectname,
            segname,
            addr,
            size,
            offset,
            align,
            reloff,
            nreloc,
            flags,
        ):
            __paal_dataclass__object_setattr__(self, 'sectname', sectname)
            __paal_dataclass__object_setattr__(self, 'segname', segname)
            __paal_dataclass__object_setattr__(self, 'addr', addr)
            __paal_dataclass__object_setattr__(self, 'size', size)
            __paal_dataclass__object_setattr__(self, 'offset', offset)
            __paal_dataclass__object_setattr__(self, 'align', align)
            __paal_dataclass__object_setattr__(self, 'reloff', reloff)
            __paal_dataclass__object_setattr__(self, 'nreloc', nreloc)
            __paal_dataclass__object_setattr__(self, 'flags', flags)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'sectname',
                'segname',
                'addr',
                'size',
                'offset',
                'align',
                'reloff',
                'nreloc',
                'flags',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"sectname={self.sectname!r}, "
                f"segname={self.segname!r}, "
                f"addr={self.addr!r}, "
                f"size={self.size!r}, "
                f"offset={self.offset!r}, "
                f"align={self.align!r}, "
                f"reloff={self.reloff!r}, "
                f"nreloc={self.nreloc!r}, "
                f"flags={self.flags!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='41c36aabae5b7abbd992b8f339377f9147388477',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('nsects', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('vmaddr', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('vmsize"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('fileoff', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False), (('filesize', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('maxprot', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False), (('initprot', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False), (('flags', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (Fal"
            "se,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'SegmentCommand64'),
    ),
)
def _process_dataclass__41c36aabae5b7abbd992b8f339377f9147388477():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__fileoff__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__filesize__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__flags__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__initprot__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__maxprot__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__vmaddr__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__vmsize__ = __paal_dataclass__spec__.fields[2].default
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
                    self.nsects == other.nsects and
                    self.vmaddr == other.vmaddr and
                    self.vmsize == other.vmsize and
                    self.fileoff == other.fileoff and
                    self.filesize == other.filesize and
                    self.maxprot == other.maxprot and
                    self.initprot == other.initprot and
                    self.flags == other.flags
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('nsects', 'vmaddr', 'vmsize', 'fileoff', 'filesize', 'maxprot', 'initprot', 'flags'))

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
                self.nsects,
                self.vmaddr,
                self.vmsize,
                self.fileoff,
                self.filesize,
                self.maxprot,
                self.initprot,
                self.flags,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            nsects,
            vmaddr=__paal_dataclass__init__default__vmaddr__,
            vmsize=__paal_dataclass__init__default__vmsize__,
            fileoff=__paal_dataclass__init__default__fileoff__,
            filesize=__paal_dataclass__init__default__filesize__,
            maxprot=__paal_dataclass__init__default__maxprot__,
            initprot=__paal_dataclass__init__default__initprot__,
            flags=__paal_dataclass__init__default__flags__,
        ):
            __paal_dataclass__object_setattr__(self, 'nsects', nsects)
            __paal_dataclass__object_setattr__(self, 'vmaddr', vmaddr)
            __paal_dataclass__object_setattr__(self, 'vmsize', vmsize)
            __paal_dataclass__object_setattr__(self, 'fileoff', fileoff)
            __paal_dataclass__object_setattr__(self, 'filesize', filesize)
            __paal_dataclass__object_setattr__(self, 'maxprot', maxprot)
            __paal_dataclass__object_setattr__(self, 'initprot', initprot)
            __paal_dataclass__object_setattr__(self, 'flags', flags)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'nsects',
                'vmaddr',
                'vmsize',
                'fileoff',
                'filesize',
                'maxprot',
                'initprot',
                'flags',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"nsects={self.nsects!r}, "
                f"vmaddr={self.vmaddr!r}, "
                f"vmsize={self.vmsize!r}, "
                f"fileoff={self.fileoff!r}, "
                f"filesize={self.filesize!r}, "
                f"maxprot={self.maxprot!r}, "
                f"initprot={self.initprot!r}, "
                f"flags={self.flags!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7b9172a4e39efe9761615aec3bcd418793c89855',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('symoff', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('nsyms', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('strof"
            "f', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('strsize', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',"
            " False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'SymtabCommand'),
    ),
)
def _process_dataclass__7b9172a4e39efe9761615aec3bcd418793c89855():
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
                    self.symoff == other.symoff and
                    self.nsyms == other.nsyms and
                    self.stroff == other.stroff and
                    self.strsize == other.strsize
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('symoff', 'nsyms', 'stroff', 'strsize'))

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
                self.symoff,
                self.nsyms,
                self.stroff,
                self.strsize,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            symoff,
            nsyms,
            stroff,
            strsize,
        ):
            __paal_dataclass__object_setattr__(self, 'symoff', symoff)
            __paal_dataclass__object_setattr__(self, 'nsyms', nsyms)
            __paal_dataclass__object_setattr__(self, 'stroff', stroff)
            __paal_dataclass__object_setattr__(self, 'strsize', strsize)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'symoff',
                'nsyms',
                'stroff',
                'strsize',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"symoff={self.symoff!r}, "
                f"nsyms={self.nsyms!r}, "
                f"stroff={self.stroff!r}, "
                f"strsize={self.strsize!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='468b87bd082c935173ac725de0e4b1cb1f96af12',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('macho_type', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('pcrel', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'length', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.targets', 'MachoReloc'),
    ),
)
def _process_dataclass__468b87bd082c935173ac725de0e4b1cb1f96af12():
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
                    self.macho_type == other.macho_type and
                    self.pcrel == other.pcrel and
                    self.length == other.length
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('macho_type', 'pcrel', 'length'))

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
                self.macho_type,
                self.pcrel,
                self.length,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            macho_type,
            pcrel,
            length,
        ):
            __paal_dataclass__object_setattr__(self, 'macho_type', macho_type)
            __paal_dataclass__object_setattr__(self, 'pcrel', pcrel)
            __paal_dataclass__object_setattr__(self, 'length', length)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'macho_type',
                'pcrel',
                'length',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"macho_type={self.macho_type!r}, "
                f"pcrel={self.pcrel!r}, "
                f"length={self.length!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='27496bc20e5df2c04d354ca742a402d9f56c37ce',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('cputype', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('cpusubtype', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('relocs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addend_in"
            "_place', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fals"
            "e,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.targets', 'MachoTarget'),
    ),
)
def _process_dataclass__27496bc20e5df2c04d354ca742a402d9f56c37ce():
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
                    self.cputype == other.cputype and
                    self.cpusubtype == other.cpusubtype and
                    self.relocs == other.relocs and
                    self.addend_in_place == other.addend_in_place
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cputype', 'cpusubtype', 'relocs', 'addend_in_place'))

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
                self.cputype,
                self.cpusubtype,
                self.relocs,
                self.addend_in_place,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cputype,
            cpusubtype,
            relocs,
            addend_in_place,
        ):
            __paal_dataclass__object_setattr__(self, 'cputype', cputype)
            __paal_dataclass__object_setattr__(self, 'cpusubtype', cpusubtype)
            __paal_dataclass__object_setattr__(self, 'relocs', relocs)
            __paal_dataclass__object_setattr__(self, 'addend_in_place', addend_in_place)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cputype',
                'cpusubtype',
                'relocs',
                'addend_in_place',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cputype={self.cputype!r}, "
                f"cpusubtype={self.cpusubtype!r}, "
                f"relocs={self.relocs!r}, "
                f"addend_in_place={self.addend_in_place!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='74d5d5be8887bcfad1a38f28c5cc86e335d4b019',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, None, False, False, False"
            ", False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('index', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addr',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('align_log2', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('data', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', False), (('relocs', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'factory', False), (('reloff', True, True, None, True, False, None, False, None), 'instanc"
            "e', 'value', False)), False), ((False,), (), ('set_none', False), (False, False), ((), (), False, False), "
            "(), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.writing', '_Sec'),
    ),
)
def _process_dataclass__74d5d5be8887bcfad1a38f28c5cc86e335d4b019():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__reloff__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__factory__relocs__ = __paal_dataclass__spec__.fields[6].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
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
                    self.kind == other.kind and
                    self.index == other.index and
                    self.addr == other.addr and
                    self.size == other.size and
                    self.align_log2 == other.align_log2 and
                    self.data == other.data and
                    self.relocs == other.relocs and
                    self.reloff == other.reloff
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            kind,
            index,
            addr,
            size,
            align_log2,
            data,
            relocs=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            reloff=__paal_dataclass__init__default__reloff__,
        ):
            self.kind = kind
            self.index = index
            self.addr = addr
            self.size = size
            self.align_log2 = align_log2
            self.data = data
            self.relocs = __paal_dataclass__init__factory__relocs__() if relocs is __paal_dataclass__HAS_DEFAULT_FACTORY__ else relocs
            self.reloff = reloff

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'index',
                'addr',
                'size',
                'align_log2',
                'data',
                'relocs',
                'reloff',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"index={self.index!r}, "
                f"addr={self.addr!r}, "
                f"size={self.size!r}, "
                f"align_log2={self.align_log2!r}, "
                f"data={self.data!r}, "
                f"relocs={self.relocs!r}, "
                f"reloff={self.reloff!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5ba9a981e95169d4fbb18ec2d34969d61d309204',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('targ"
            "et', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addend', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', F"
            "alse), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.relocations', 'Relocation'),
    ),
)
def _process_dataclass__5ba9a981e95169d4fbb18ec2d34969d61d309204():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__addend__ = __paal_dataclass__spec__.fields[3].default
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
                    self.offset == other.offset and
                    self.kind == other.kind and
                    self.target == other.target and
                    self.addend == other.addend
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('offset', 'kind', 'target', 'addend'))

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
                self.offset,
                self.kind,
                self.target,
                self.addend,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            kind,
            target,
            addend=__paal_dataclass__init__default__addend__,
        ):
            __paal_dataclass__object_setattr__(self, 'offset', offset)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'target', target)
            __paal_dataclass__object_setattr__(self, 'addend', addend)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'offset',
                'kind',
                'target',
                'addend',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"offset={self.offset!r}, "
                f"kind={self.kind!r}, "
                f"target={self.target!r}, "
                f"addend={self.addend!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6f3f3c956d298020172736f54b973e194f87e64e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('modifi"
            "er', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ("
            "), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.relocations', 'SymbolRef'),
    ),
)
def _process_dataclass__6f3f3c956d298020172736f54b973e194f87e64e():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__addend__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__modifier__ = __paal_dataclass__spec__.fields[2].default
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
                    self.name == other.name and
                    self.addend == other.addend and
                    self.modifier == other.modifier
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'addend', 'modifier'))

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
                self.addend,
                self.modifier,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            addend=__paal_dataclass__init__default__addend__,
            modifier=__paal_dataclass__init__default__modifier__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'addend', addend)
            __paal_dataclass__object_setattr__(self, 'modifier', modifier)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'addend',
                'modifier',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"addend={self.addend!r}, "
                f"modifier={self.modifier!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9310912c30e881a7f61d101506bfc0d590b4a075',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('size', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('alignment', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fal"
            "se), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.asm.symbols', 'CommonSymbolDef'),
    ),
)
def _process_dataclass__9310912c30e881a7f61d101506bfc0d590b4a075():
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
                    self.size == other.size and
                    self.alignment == other.alignment
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('size', 'alignment'))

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
                self.alignment,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            size,
            alignment,
        ):
            __paal_dataclass__object_setattr__(self, 'size', size)
            __paal_dataclass__object_setattr__(self, 'alignment', alignment)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'size',
                'alignment',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}, "
                f"alignment={self.alignment!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0ee6dba6b69bd77c54098ce47c6088f53bfaa0be',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('section', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fal"
            "se), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.asm.symbols', 'SectionSymbolDef'),
    ),
)
def _process_dataclass__0ee6dba6b69bd77c54098ce47c6088f53bfaa0be():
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
                    self.section == other.section and
                    self.offset == other.offset
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('section', 'offset'))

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
                self.section,
                self.offset,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            section,
            offset,
        ):
            __paal_dataclass__object_setattr__(self, 'section', section)
            __paal_dataclass__object_setattr__(self, 'offset', offset)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'section',
                'offset',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"section={self.section!r}, "
                f"offset={self.offset!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ba7b721f0a2c8eda16b2ef5a698f3a8aa58e15b3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('binding', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kin"
            "d', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('defn', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('size', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, Fa"
            "lse), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.symbols', 'Symbol'),
    ),
)
def _process_dataclass__ba7b721f0a2c8eda16b2ef5a698f3a8aa58e15b3():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__size__ = __paal_dataclass__spec__.fields[4].default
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
                    self.name == other.name and
                    self.binding == other.binding and
                    self.kind == other.kind and
                    self.defn == other.defn and
                    self.size == other.size
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'binding', 'kind', 'defn', 'size'))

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
                self.binding,
                self.kind,
                self.defn,
                self.size,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            binding,
            kind,
            defn,
            size=__paal_dataclass__init__default__size__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'binding', binding)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'defn', defn)
            __paal_dataclass__object_setattr__(self, 'size', size)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'binding',
                'kind',
                'defn',
                'size',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"binding={self.binding!r}, "
                f"kind={self.kind!r}, "
                f"defn={self.defn!r}, "
                f"size={self.size!r}"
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
        ('paal.asm.symbols', 'SymbolDef'),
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
    installer_sha1='9c547060574e01ead4d3228ba01e64a1a8095ff2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), (), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (Fa"
            "lse,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.symbols', 'UndefinedSymbolDef'),
    ),
)
def _process_dataclass__9c547060574e01ead4d3228ba01e64a1a8095ff2():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return True
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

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

        def __hash__(self):
            return hash(())

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(self):
            pass

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return f"{self.__class__.__qualname__}()"

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a49b9363ac65cef21cc0d78d26a663415afa2e1b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('operand', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.text.amd64ops', 'Indirect'),
    ),
)
def _process_dataclass__a49b9363ac65cef21cc0d78d26a663415afa2e1b():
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
                    self.operand == other.operand
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('operand',))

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
                self.operand,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            operand,
        ):
            __paal_dataclass__object_setattr__(self, 'operand', operand)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'operand',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"operand={self.operand!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e915dc51ecb2893cd7288bcc3f46c251c3e10e45',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, 'auto', False, False, Fals"
            "e, False, False), ((('text', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('lineno', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False)"
            ", ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.text.lexing', 'Line'),
    ),
)
def _process_dataclass__e915dc51ecb2893cd7288bcc3f46c251c3e10e45():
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
                    self.text == other.text and
                    self.lineno == other.lineno
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('text', 'lineno'))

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
                self.text,
                self.lineno,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            text,
            lineno,
        ):
            __paal_dataclass__object_setattr__(self, 'text', text)
            __paal_dataclass__object_setattr__(self, 'lineno', lineno)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'text',
                'lineno',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"text={self.text!r}, "
                f"lineno={self.lineno!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='81662606418222f70a4923580b01665e5c27dafb',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('buffer', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('labe"
            "ls', True, True, None, True, False, None, False, None), 'instance', 'factory', False)), False), ((False,),"
            " (), ('set_none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.text.parsing', '_SecState'),
    ),
)
def _process_dataclass__81662606418222f70a4923580b01665e5c27dafb():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__factory__labels__ = __paal_dataclass__spec__.fields[2].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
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
                    self.kind == other.kind and
                    self.buffer == other.buffer and
                    self.labels == other.labels
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            kind,
            buffer,
            labels=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            self.kind = kind
            self.buffer = buffer
            self.labels = __paal_dataclass__init__factory__labels__() if labels is __paal_dataclass__HAS_DEFAULT_FACTORY__ else labels

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'buffer',
                'labels',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"buffer={self.buffer!r}, "
                f"labels={self.labels!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
