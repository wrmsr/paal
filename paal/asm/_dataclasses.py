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
    installer_sha1='8543cb656348d05ea119d94a67075b0c18c7aa18',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('address', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('data', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('instr"
            "uction', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('text', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('branch_target', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (F"
            "alse, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.disasm.sweeps', 'DecodedInstruction'),
    ),
)
def _process_dataclass__8543cb656348d05ea119d94a67075b0c18c7aa18():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__branch_target__ = __dc_gen__spec__.fields[4].default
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
                    self.address == other.address and
                    self.data == other.data and
                    self.instruction == other.instruction and
                    self.text == other.text and
                    self.branch_target == other.branch_target
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('address', 'data', 'instruction', 'text', 'branch_target'))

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
                self.address,
                self.data,
                self.instruction,
                self.text,
                self.branch_target,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            address,
            data,
            instruction,
            text,
            branch_target=__dc_gen__init__default__branch_target__,
        ):
            __dc_gen__object_setattr__(self, 'address', address)
            __dc_gen__object_setattr__(self, 'data', data)
            __dc_gen__object_setattr__(self, 'instruction', instruction)
            __dc_gen__object_setattr__(self, 'text', text)
            __dc_gen__object_setattr__(self, 'branch_target', branch_target)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='89642db40f4d557db8255bddbc05aba9c73d70fa',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('decode_at', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('format', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'min_step', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('branch_ta"
            "rget', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,"
            "), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.disasm.sweeps', '_ArchDisasm'),
    ),
)
def _process_dataclass__89642db40f4d557db8255bddbc05aba9c73d70fa():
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
                    self.decode_at == other.decode_at and
                    self.format == other.format and
                    self.min_step == other.min_step and
                    self.branch_target == other.branch_target
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('decode_at', 'format', 'min_step', 'branch_target'))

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
                self.decode_at,
                self.format,
                self.min_step,
                self.branch_target,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            decode_at,
            format,
            min_step,
            branch_target,
        ):
            __dc_gen__object_setattr__(self, 'decode_at', decode_at)
            __dc_gen__object_setattr__(self, 'format', format)
            __dc_gen__object_setattr__(self, 'min_step', min_step)
            __dc_gen__object_setattr__(self, 'branch_target', branch_target)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"decode_at={self.decode_at!r}, "
                f"format={self.format!r}, "
                f"min_step={self.min_step!r}, "
                f"branch_target={self.branch_target!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ee585edd39796ed28c9862c0cb1dcc0489aa2f89',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('data', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('relocations', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), "
            "(('label_offsets', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('"
            "alignment', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fal"
            "se,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.fragments', 'Fragment'),
    ),
)
def _process_dataclass__ee585edd39796ed28c9862c0cb1dcc0489aa2f89():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__alignment__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__relocations__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__label_offsets__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__FrozenInstanceError__ = __dc_gen__globals__['__dc_gen__FrozenInstanceError__']
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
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
                    self.relocations == other.relocations and
                    self.label_offsets == other.label_offsets and
                    self.alignment == other.alignment
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('data', 'relocations', 'label_offsets', 'alignment'))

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
                self.relocations,
                self.label_offsets,
                self.alignment,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            data,
            relocations=__dc_gen__init__default__relocations__,
            label_offsets=__dc_gen__HAS_DEFAULT_FACTORY__,
            alignment=__dc_gen__init__default__alignment__,
        ):
            __dc_gen__object_setattr__(self, 'data', data)
            __dc_gen__object_setattr__(self, 'relocations', relocations)
            __dc_gen__object_setattr__(self, 'label_offsets', __dc_gen__init__factory__label_offsets__() if label_offsets is __dc_gen__HAS_DEFAULT_FACTORY__ else label_offsets)
            __dc_gen__object_setattr__(self, 'alignment', alignment)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.data)) is not None:
                parts.append(f"data={s}")
            if (s := __dc_gen__short_repr__(self.relocations)) is not None:
                parts.append(f"relocations={s}")
            if (s := __dc_gen__short_repr__(self.label_offsets)) is not None:
                parts.append(f"label_offsets={s}")
            parts.append(f"alignment={self.alignment!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='696db0647972d1c0692d62d32e2c19652ceabbf7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('data', True, True, None, True, False, None, False, None), 'instance', 'missing', 'shor"
            "t'), (('base', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('symbol"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,)"
            ", (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.linking', 'LinkedImage'),
    ),
)
def _process_dataclass__696db0647972d1c0692d62d32e2c19652ceabbf7():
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
                    self.data == other.data and
                    self.base == other.base and
                    self.symbols == other.symbols
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('data', 'base', 'symbols'))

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
                self.base,
                self.symbols,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            data,
            base,
            symbols,
        ):
            __dc_gen__object_setattr__(self, 'data', data)
            __dc_gen__object_setattr__(self, 'base', base)
            __dc_gen__object_setattr__(self, 'symbols', symbols)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.data)) is not None:
                parts.append(f"data={s}")
            parts.append(f"base={self.base!r}")
            if (s := __dc_gen__short_repr__(self.symbols)) is not None:
                parts.append(f"symbols={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3e081154aea1d0ce357c52deecf311aeeb863db2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('reg', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ("
            "(False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.dwarf.ehframe', 'CfiDefCfa'),
        ('paal.asm.objfmts.dwarf.ehframe', 'CfiOffset'),
    ),
)
def _process_dataclass__3e081154aea1d0ce357c52deecf311aeeb863db2():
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
                    self.reg == other.reg and
                    self.offset == other.offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('reg', 'offset'))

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
                self.reg,
                self.offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            reg,
            offset,
        ):
            __dc_gen__object_setattr__(self, 'reg', reg)
            __dc_gen__object_setattr__(self, 'offset', offset)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'reg',
                'offset',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"reg={self.reg!r}, "
                f"offset={self.offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='30e20bcf983e8d3ff83d6f1d624ba9904e4911b9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (N"
            "one,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.dwarf.ehframe', 'CfiDefCfaOffset'),
    ),
)
def _process_dataclass__30e20bcf983e8d3ff83d6f1d624ba9904e4911b9():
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
                    self.offset == other.offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('offset',))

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
                self.offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
        ):
            __dc_gen__object_setattr__(self, 'offset', offset)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'offset',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"offset={self.offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='57f1bbbc78e05065af26eb56086fa7d4c9419e48',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('reg', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.dwarf.ehframe', 'CfiDefCfaRegister'),
        ('paal.asm.objfmts.dwarf.ehframe', 'CfiRestore'),
    ),
)
def _process_dataclass__57f1bbbc78e05065af26eb56086fa7d4c9419e48():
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
                    self.reg == other.reg
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('reg',))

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
                self.reg,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            reg,
        ):
            __dc_gen__object_setattr__(self, 'reg', reg)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'reg',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"reg={self.reg!r}"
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
        ('paal.asm.objfmts.dwarf.ehframe', 'CfiRememberState'),
        ('paal.asm.objfmts.dwarf.ehframe', 'CfiRestoreState'),
        ('paal.asm.symbols', 'UndefinedSymbolDef'),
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
    installer_sha1='b242090f4ce45f9207878a959e421d137329b714',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('data', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('pc_begin_relocs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('pcrel_sdata4', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False),"
            " ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.dwarf.ehframe', 'EhFrameEncoded'),
    ),
)
def _process_dataclass__b242090f4ce45f9207878a959e421d137329b714():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__pcrel_sdata4__ = __dc_gen__spec__.fields[2].default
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
                    self.data == other.data and
                    self.pc_begin_relocs == other.pc_begin_relocs and
                    self.pcrel_sdata4 == other.pcrel_sdata4
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('data', 'pc_begin_relocs', 'pcrel_sdata4'))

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
                self.pc_begin_relocs,
                self.pcrel_sdata4,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            data,
            pc_begin_relocs,
            pcrel_sdata4=__dc_gen__init__default__pcrel_sdata4__,
        ):
            __dc_gen__object_setattr__(self, 'data', data)
            __dc_gen__object_setattr__(self, 'pc_begin_relocs', pc_begin_relocs)
            __dc_gen__object_setattr__(self, 'pcrel_sdata4', pcrel_sdata4)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'data',
                'pc_begin_relocs',
                'pcrel_sdata4',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"data={self.data!r}, "
                f"pc_begin_relocs={self.pc_begin_relocs!r}, "
                f"pcrel_sdata4={self.pcrel_sdata4!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e5b9067915e86b7c01cf67a5f571925b24d27f6b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('symbol', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('events"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.dwarf.ehframe', 'FdeSpec'),
    ),
)
def _process_dataclass__e5b9067915e86b7c01cf67a5f571925b24d27f6b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__events__ = __dc_gen__spec__.fields[2].default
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
                    self.symbol == other.symbol and
                    self.size == other.size and
                    self.events == other.events
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('symbol', 'size', 'events'))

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
                self.symbol,
                self.size,
                self.events,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            symbol,
            size,
            events=__dc_gen__init__default__events__,
        ):
            __dc_gen__object_setattr__(self, 'symbol', symbol)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'events', events)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'symbol',
                'size',
                'events',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"symbol={self.symbol!r}, "
                f"size={self.size!r}, "
                f"events={self.events!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='45a10d6c03502d7e12a8e1348ca12a99a010ba97',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('abbrev_bytes', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('info_bytes', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('abbrev_off_patch', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('stmt_list_patch', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'cu_low_pc_patch', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('su"
            "bprogram_low_pc_patches', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.dwarf.info', 'DebugInfoEncoded'),
    ),
)
def _process_dataclass__45a10d6c03502d7e12a8e1348ca12a99a010ba97():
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
                    self.abbrev_bytes == other.abbrev_bytes and
                    self.info_bytes == other.info_bytes and
                    self.abbrev_off_patch == other.abbrev_off_patch and
                    self.stmt_list_patch == other.stmt_list_patch and
                    self.cu_low_pc_patch == other.cu_low_pc_patch and
                    self.subprogram_low_pc_patches == other.subprogram_low_pc_patches
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('abbrev_bytes', 'info_bytes', 'abbrev_off_patch', 'stmt_list_patch', 'cu_low_pc_patch', 'subprogram_low_pc_patches'))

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
                self.abbrev_bytes,
                self.info_bytes,
                self.abbrev_off_patch,
                self.stmt_list_patch,
                self.cu_low_pc_patch,
                self.subprogram_low_pc_patches,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            abbrev_bytes,
            info_bytes,
            abbrev_off_patch,
            stmt_list_patch,
            cu_low_pc_patch,
            subprogram_low_pc_patches,
        ):
            __dc_gen__object_setattr__(self, 'abbrev_bytes', abbrev_bytes)
            __dc_gen__object_setattr__(self, 'info_bytes', info_bytes)
            __dc_gen__object_setattr__(self, 'abbrev_off_patch', abbrev_off_patch)
            __dc_gen__object_setattr__(self, 'stmt_list_patch', stmt_list_patch)
            __dc_gen__object_setattr__(self, 'cu_low_pc_patch', cu_low_pc_patch)
            __dc_gen__object_setattr__(self, 'subprogram_low_pc_patches', subprogram_low_pc_patches)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'abbrev_bytes',
                'info_bytes',
                'abbrev_off_patch',
                'stmt_list_patch',
                'cu_low_pc_patch',
                'subprogram_low_pc_patches',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"abbrev_bytes={self.abbrev_bytes!r}, "
                f"info_bytes={self.info_bytes!r}, "
                f"abbrev_off_patch={self.abbrev_off_patch!r}, "
                f"stmt_list_patch={self.stmt_list_patch!r}, "
                f"cu_low_pc_patch={self.cu_low_pc_patch!r}, "
                f"subprogram_low_pc_patches={self.subprogram_low_pc_patches!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d70a35256ad8ec534a33c072dd6c5a9bff29dbc2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('symbol', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('low_pc', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False), (('decl_file', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('decl_line', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', False), (('is_external', True, True, None, True, False, None, False"
            ", None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, Fa"
            "lse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.dwarf.info', 'SubprogramInfo'),
    ),
)
def _process_dataclass__d70a35256ad8ec534a33c072dd6c5a9bff29dbc2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__decl_file__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__decl_line__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__is_external__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__low_pc__ = __dc_gen__spec__.fields[3].default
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
                    self.symbol == other.symbol and
                    self.name == other.name and
                    self.size == other.size and
                    self.low_pc == other.low_pc and
                    self.decl_file == other.decl_file and
                    self.decl_line == other.decl_line and
                    self.is_external == other.is_external
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('symbol', 'name', 'size', 'low_pc', 'decl_file', 'decl_line', 'is_external'))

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
                self.symbol,
                self.name,
                self.size,
                self.low_pc,
                self.decl_file,
                self.decl_line,
                self.is_external,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            symbol,
            name,
            size,
            low_pc=__dc_gen__init__default__low_pc__,
            decl_file=__dc_gen__init__default__decl_file__,
            decl_line=__dc_gen__init__default__decl_line__,
            is_external=__dc_gen__init__default__is_external__,
        ):
            __dc_gen__object_setattr__(self, 'symbol', symbol)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'low_pc', low_pc)
            __dc_gen__object_setattr__(self, 'decl_file', decl_file)
            __dc_gen__object_setattr__(self, 'decl_line', decl_line)
            __dc_gen__object_setattr__(self, 'is_external', is_external)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'symbol',
                'name',
                'size',
                'low_pc',
                'decl_file',
                'decl_line',
                'is_external',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"symbol={self.symbol!r}, "
                f"name={self.name!r}, "
                f"size={self.size!r}, "
                f"low_pc={self.low_pc!r}, "
                f"decl_file={self.decl_file!r}, "
                f"decl_line={self.decl_line!r}, "
                f"is_external={self.is_external!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f6ea5f1b6b4567b74dd76ffb051618a77028e9d7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('file_index', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "line', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('column', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('prologue_end', True, True, N"
            "one, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.dwarf.line', 'LineRow'),
    ),
)
def _process_dataclass__f6ea5f1b6b4567b74dd76ffb051618a77028e9d7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__column__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__prologue_end__ = __dc_gen__spec__.fields[4].default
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
                    self.offset == other.offset and
                    self.file_index == other.file_index and
                    self.line == other.line and
                    self.column == other.column and
                    self.prologue_end == other.prologue_end
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('offset', 'file_index', 'line', 'column', 'prologue_end'))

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
                self.offset,
                self.file_index,
                self.line,
                self.column,
                self.prologue_end,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            file_index,
            line,
            column=__dc_gen__init__default__column__,
            prologue_end=__dc_gen__init__default__prologue_end__,
        ):
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'file_index', file_index)
            __dc_gen__object_setattr__(self, 'line', line)
            __dc_gen__object_setattr__(self, 'column', column)
            __dc_gen__object_setattr__(self, 'prologue_end', prologue_end)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'offset',
                'file_index',
                'line',
                'column',
                'prologue_end',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"offset={self.offset!r}, "
                f"file_index={self.file_index!r}, "
                f"line={self.line!r}, "
                f"column={self.column!r}, "
                f"prologue_end={self.prologue_end!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='09e86ba2d4fdab8d529763e1f353f425b11201db',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('symbol', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('elf_"
            "type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addend', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add"
            "',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.reading', 'ReadRelocation'),
    ),
)
def _process_dataclass__09e86ba2d4fdab8d529763e1f353f425b11201db():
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
                    self.offset == other.offset and
                    self.symbol == other.symbol and
                    self.elf_type == other.elf_type and
                    self.addend == other.addend
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('offset', 'symbol', 'elf_type', 'addend'))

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
                self.offset,
                self.symbol,
                self.elf_type,
                self.addend,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            symbol,
            elf_type,
            addend,
        ):
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'symbol', symbol)
            __dc_gen__object_setattr__(self, 'elf_type', elf_type)
            __dc_gen__object_setattr__(self, 'addend', addend)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"offset={self.offset!r}, "
                f"symbol={self.symbol!r}, "
                f"elf_type={self.elf_type!r}, "
                f"addend={self.addend!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e10ae465ef944b10bc36e85d0b8408738290d30a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('sh_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('flags"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('data', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', 'short'), (('addralign', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, "
            "False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.reading', 'ReadSection'),
    ),
)
def _process_dataclass__e10ae465ef944b10bc36e85d0b8408738290d30a():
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
                    self.sh_type == other.sh_type and
                    self.flags == other.flags and
                    self.data == other.data and
                    self.addralign == other.addralign
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'sh_type', 'flags', 'data', 'addralign'))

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
                self.sh_type,
                self.flags,
                self.data,
                self.addralign,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            sh_type,
            flags,
            data,
            addralign,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'sh_type', sh_type)
            __dc_gen__object_setattr__(self, 'flags', flags)
            __dc_gen__object_setattr__(self, 'data', data)
            __dc_gen__object_setattr__(self, 'addralign', addralign)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"name={self.name!r}")
            parts.append(f"sh_type={self.sh_type!r}")
            parts.append(f"flags={self.flags!r}")
            if (s := __dc_gen__short_repr__(self.data)) is not None:
                parts.append(f"data={s}")
            parts.append(f"addralign={self.addralign!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9de3695ca56e7e02d71f42fb81796914c0380c5b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('binding', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kind'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('section', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('value', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False), (('size', True, True, None, True, False, None,"
            " False, None), 'instance', 'missing', False), (('is_section', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, Fals"
            "e), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.reading', 'ReadSymbol'),
    ),
)
def _process_dataclass__9de3695ca56e7e02d71f42fb81796914c0380c5b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__is_section__ = __dc_gen__spec__.fields[6].default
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
                    self.binding == other.binding and
                    self.kind == other.kind and
                    self.section == other.section and
                    self.value == other.value and
                    self.size == other.size and
                    self.is_section == other.is_section
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'binding', 'kind', 'section', 'value', 'size', 'is_section'))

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
                self.binding,
                self.kind,
                self.section,
                self.value,
                self.size,
                self.is_section,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            binding,
            kind,
            section,
            value,
            size,
            is_section=__dc_gen__init__default__is_section__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'binding', binding)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'section', section)
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'is_section', is_section)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7cc6b06326c3c9170c5083494e310a17200c797b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('d_tag', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('d_val', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.structs', 'Elf64Dyn'),
    ),
)
def _process_dataclass__7cc6b06326c3c9170c5083494e310a17200c797b():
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
                    self.d_tag == other.d_tag and
                    self.d_val == other.d_val
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('d_tag', 'd_val'))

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
                self.d_tag,
                self.d_val,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            d_tag,
            d_val,
        ):
            __dc_gen__object_setattr__(self, 'd_tag', d_tag)
            __dc_gen__object_setattr__(self, 'd_val', d_val)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'd_tag',
                'd_val',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"d_tag={self.d_tag!r}, "
                f"d_val={self.d_val!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='59524c82ed0f2bb1a6c293f6cb7f879e904b6f83',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('e_type', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('e_machine', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('e"
            "_shoff', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('e_shnum', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('e_shstrndx', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('e_entry', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('e_phoff', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', False), (('e_flags', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False), (('e_phentsize', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'value', False), (('e_phnum', True, True, None, True, False, None, False, None), 'instance', 'value"
            "', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.structs', 'Elf64Header'),
    ),
)
def _process_dataclass__59524c82ed0f2bb1a6c293f6cb7f879e904b6f83():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__e_entry__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__e_flags__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__e_phentsize__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__e_phnum__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__e_phoff__ = __dc_gen__spec__.fields[6].default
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
                    self.e_type == other.e_type and
                    self.e_machine == other.e_machine and
                    self.e_shoff == other.e_shoff and
                    self.e_shnum == other.e_shnum and
                    self.e_shstrndx == other.e_shstrndx and
                    self.e_entry == other.e_entry and
                    self.e_phoff == other.e_phoff and
                    self.e_flags == other.e_flags and
                    self.e_phentsize == other.e_phentsize and
                    self.e_phnum == other.e_phnum
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('e_type', 'e_machine', 'e_shoff', 'e_shnum', 'e_shstrndx', 'e_entry', 'e_phoff', 'e_flags', 'e_phentsize', 'e_phnum'))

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
                self.e_type,
                self.e_machine,
                self.e_shoff,
                self.e_shnum,
                self.e_shstrndx,
                self.e_entry,
                self.e_phoff,
                self.e_flags,
                self.e_phentsize,
                self.e_phnum,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            e_type,
            e_machine,
            e_shoff,
            e_shnum,
            e_shstrndx,
            e_entry=__dc_gen__init__default__e_entry__,
            e_phoff=__dc_gen__init__default__e_phoff__,
            e_flags=__dc_gen__init__default__e_flags__,
            e_phentsize=__dc_gen__init__default__e_phentsize__,
            e_phnum=__dc_gen__init__default__e_phnum__,
        ):
            __dc_gen__object_setattr__(self, 'e_type', e_type)
            __dc_gen__object_setattr__(self, 'e_machine', e_machine)
            __dc_gen__object_setattr__(self, 'e_shoff', e_shoff)
            __dc_gen__object_setattr__(self, 'e_shnum', e_shnum)
            __dc_gen__object_setattr__(self, 'e_shstrndx', e_shstrndx)
            __dc_gen__object_setattr__(self, 'e_entry', e_entry)
            __dc_gen__object_setattr__(self, 'e_phoff', e_phoff)
            __dc_gen__object_setattr__(self, 'e_flags', e_flags)
            __dc_gen__object_setattr__(self, 'e_phentsize', e_phentsize)
            __dc_gen__object_setattr__(self, 'e_phnum', e_phnum)

        __dc_gen__set_cls_attr__(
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
                'e_phentsize',
                'e_phnum',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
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
                f"e_flags={self.e_flags!r}, "
                f"e_phentsize={self.e_phentsize!r}, "
                f"e_phnum={self.e_phnum!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0e4b687d3d0087d3a0b18835d5ccaa5f934acaba',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('p_type', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('p_flags', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('p_o"
            "ffset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('p_vaddr', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('p_paddr', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('p_filesz', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False), (('p_memsz', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', False), (('p_align', True, True, None, True, False, None, False, No"
            "ne), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, Fals"
            "e), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.structs', 'Elf64ProgramHeader'),
    ),
)
def _process_dataclass__0e4b687d3d0087d3a0b18835d5ccaa5f934acaba():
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
                    self.p_type == other.p_type and
                    self.p_flags == other.p_flags and
                    self.p_offset == other.p_offset and
                    self.p_vaddr == other.p_vaddr and
                    self.p_paddr == other.p_paddr and
                    self.p_filesz == other.p_filesz and
                    self.p_memsz == other.p_memsz and
                    self.p_align == other.p_align
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('p_type', 'p_flags', 'p_offset', 'p_vaddr', 'p_paddr', 'p_filesz', 'p_memsz', 'p_align'))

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
                self.p_type,
                self.p_flags,
                self.p_offset,
                self.p_vaddr,
                self.p_paddr,
                self.p_filesz,
                self.p_memsz,
                self.p_align,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            p_type,
            p_flags,
            p_offset,
            p_vaddr,
            p_paddr,
            p_filesz,
            p_memsz,
            p_align,
        ):
            __dc_gen__object_setattr__(self, 'p_type', p_type)
            __dc_gen__object_setattr__(self, 'p_flags', p_flags)
            __dc_gen__object_setattr__(self, 'p_offset', p_offset)
            __dc_gen__object_setattr__(self, 'p_vaddr', p_vaddr)
            __dc_gen__object_setattr__(self, 'p_paddr', p_paddr)
            __dc_gen__object_setattr__(self, 'p_filesz', p_filesz)
            __dc_gen__object_setattr__(self, 'p_memsz', p_memsz)
            __dc_gen__object_setattr__(self, 'p_align', p_align)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'p_type',
                'p_flags',
                'p_offset',
                'p_vaddr',
                'p_paddr',
                'p_filesz',
                'p_memsz',
                'p_align',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"p_type={self.p_type!r}, "
                f"p_flags={self.p_flags!r}, "
                f"p_offset={self.p_offset!r}, "
                f"p_vaddr={self.p_vaddr!r}, "
                f"p_paddr={self.p_paddr!r}, "
                f"p_filesz={self.p_filesz!r}, "
                f"p_memsz={self.p_memsz!r}, "
                f"p_align={self.p_align!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='775a894de3a07a0c4fcbb92f140a2a7a9c263098',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('r_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('r_info', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r_"
            "addend', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fals"
            "e,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.structs', 'Elf64Rela'),
    ),
)
def _process_dataclass__775a894de3a07a0c4fcbb92f140a2a7a9c263098():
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
                    self.r_offset == other.r_offset and
                    self.r_info == other.r_info and
                    self.r_addend == other.r_addend
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('r_offset', 'r_info', 'r_addend'))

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
                self.r_offset,
                self.r_info,
                self.r_addend,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            r_offset,
            r_info,
            r_addend,
        ):
            __dc_gen__object_setattr__(self, 'r_offset', r_offset)
            __dc_gen__object_setattr__(self, 'r_info', r_info)
            __dc_gen__object_setattr__(self, 'r_addend', r_addend)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"r_offset={self.r_offset!r}, "
                f"r_info={self.r_info!r}, "
                f"r_addend={self.r_addend!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9e0f24cd6e2e1d7679517bf8f6f2210942db0be5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('sh_name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('sh_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sh"
            "_flags', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('sh_addr', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False), (('sh_offset', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False), (('sh_size', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False), (('sh_link', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'value', False), (('sh_info', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', False), (('sh_addralign', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False), (('sh_entsize', True, True, None, True, False, None, False, None), 'instance', 'value', "
            "False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), "
            "(None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.structs', 'Elf64SectionHeader'),
    ),
)
def _process_dataclass__9e0f24cd6e2e1d7679517bf8f6f2210942db0be5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__sh_addr__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__sh_addralign__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__sh_entsize__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__sh_flags__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__sh_info__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__sh_link__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__sh_offset__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__sh_size__ = __dc_gen__spec__.fields[5].default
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('sh_name', 'sh_type', 'sh_flags', 'sh_addr', 'sh_offset', 'sh_size', 'sh_link', 'sh_info', 'sh_addralign', 'sh_entsize'))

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

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            sh_name,
            sh_type,
            sh_flags=__dc_gen__init__default__sh_flags__,
            sh_addr=__dc_gen__init__default__sh_addr__,
            sh_offset=__dc_gen__init__default__sh_offset__,
            sh_size=__dc_gen__init__default__sh_size__,
            sh_link=__dc_gen__init__default__sh_link__,
            sh_info=__dc_gen__init__default__sh_info__,
            sh_addralign=__dc_gen__init__default__sh_addralign__,
            sh_entsize=__dc_gen__init__default__sh_entsize__,
        ):
            __dc_gen__object_setattr__(self, 'sh_name', sh_name)
            __dc_gen__object_setattr__(self, 'sh_type', sh_type)
            __dc_gen__object_setattr__(self, 'sh_flags', sh_flags)
            __dc_gen__object_setattr__(self, 'sh_addr', sh_addr)
            __dc_gen__object_setattr__(self, 'sh_offset', sh_offset)
            __dc_gen__object_setattr__(self, 'sh_size', sh_size)
            __dc_gen__object_setattr__(self, 'sh_link', sh_link)
            __dc_gen__object_setattr__(self, 'sh_info', sh_info)
            __dc_gen__object_setattr__(self, 'sh_addralign', sh_addralign)
            __dc_gen__object_setattr__(self, 'sh_entsize', sh_entsize)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6bb37e4380f2a152afad8169fb453b40b24b87b7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('st_name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('st_info', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('st"
            "_other', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('st_shndx', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('st_value', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('st_size', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.structs', 'Elf64Symbol'),
    ),
)
def _process_dataclass__6bb37e4380f2a152afad8169fb453b40b24b87b7():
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
                    self.st_name == other.st_name and
                    self.st_info == other.st_info and
                    self.st_other == other.st_other and
                    self.st_shndx == other.st_shndx and
                    self.st_value == other.st_value and
                    self.st_size == other.st_size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('st_name', 'st_info', 'st_other', 'st_shndx', 'st_value', 'st_size'))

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
                self.st_name,
                self.st_info,
                self.st_other,
                self.st_shndx,
                self.st_value,
                self.st_size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            st_name,
            st_info,
            st_other,
            st_shndx,
            st_value,
            st_size,
        ):
            __dc_gen__object_setattr__(self, 'st_name', st_name)
            __dc_gen__object_setattr__(self, 'st_info', st_info)
            __dc_gen__object_setattr__(self, 'st_other', st_other)
            __dc_gen__object_setattr__(self, 'st_shndx', st_shndx)
            __dc_gen__object_setattr__(self, 'st_value', st_value)
            __dc_gen__object_setattr__(self, 'st_size', st_size)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fc08077dc2942f692254d34cb982fba336f83feb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('machine', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('reloc_types', True, True, None, True, False, None, False, None), 'instance', 'missing', False))"
            ", False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)"
            ", (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.targets', 'ElfTarget'),
    ),
)
def _process_dataclass__fc08077dc2942f692254d34cb982fba336f83feb():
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
                    self.machine == other.machine and
                    self.reloc_types == other.reloc_types
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('machine', 'reloc_types'))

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
                self.machine,
                self.reloc_types,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            machine,
            reloc_types,
        ):
            __dc_gen__object_setattr__(self, 'machine', machine)
            __dc_gen__object_setattr__(self, 'reloc_types', reloc_types)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"machine={self.machine!r}, "
                f"reloc_types={self.reloc_types!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='490d297c5d729e8f5f9a57ccb912afb8de3794da',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('sh_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('flag"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('data', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', 'short'), (('addralign', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', False), (('entsize', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False), (('link', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False), (('info', True, True, None, True, False, None, False, None), 'instance"
            "', 'value', False), (('size_override', True, True, None, True, False, None, False, None), 'instance', 'val"
            "ue', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), "
            "(False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.elf.writing', '_Blob'),
    ),
)
def _process_dataclass__490d297c5d729e8f5f9a57ccb912afb8de3794da():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__entsize__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__info__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__link__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__size_override__ = __dc_gen__spec__.fields[8].default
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            sh_type,
            flags,
            data,
            addralign,
            entsize=__dc_gen__init__default__entsize__,
            link=__dc_gen__init__default__link__,
            info=__dc_gen__init__default__info__,
            size_override=__dc_gen__init__default__size_override__,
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

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"name={self.name!r}")
            parts.append(f"sh_type={self.sh_type!r}")
            parts.append(f"flags={self.flags!r}")
            if (s := __dc_gen__short_repr__(self.data)) is not None:
                parts.append(f"data={s}")
            parts.append(f"addralign={self.addralign!r}")
            parts.append(f"entsize={self.entsize!r}")
            parts.append(f"link={self.link!r}")
            parts.append(f"info={self.info!r}")
            parts.append(f"size_override={self.size_override!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c948d635954e173a55086806c8a47ba17d4d44a5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('address', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('symbol', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('mac"
            "ho_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('pcrel', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('length', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('extern', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'missing', False), (('value', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, False), ((), (), False"
            ", False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.reading', 'ReadMachoRelocation'),
    ),
)
def _process_dataclass__c948d635954e173a55086806c8a47ba17d4d44a5():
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
                    self.address == other.address and
                    self.symbol == other.symbol and
                    self.macho_type == other.macho_type and
                    self.pcrel == other.pcrel and
                    self.length == other.length and
                    self.extern == other.extern and
                    self.value == other.value
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('address', 'symbol', 'macho_type', 'pcrel', 'length', 'extern', 'value'))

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
                self.address,
                self.symbol,
                self.macho_type,
                self.pcrel,
                self.length,
                self.extern,
                self.value,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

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
            __dc_gen__object_setattr__(self, 'address', address)
            __dc_gen__object_setattr__(self, 'symbol', symbol)
            __dc_gen__object_setattr__(self, 'macho_type', macho_type)
            __dc_gen__object_setattr__(self, 'pcrel', pcrel)
            __dc_gen__object_setattr__(self, 'length', length)
            __dc_gen__object_setattr__(self, 'extern', extern)
            __dc_gen__object_setattr__(self, 'value', value)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c0239f7c14e75fcac3f67eca7bef99bdd9bc8fd2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('sectname', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('segname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('a"
            "ddr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('flags', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('data', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', 'short'), (('align', True, True, None, True, False, None, False, No"
            "ne), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False)"
            ", (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.reading', 'ReadMachoSection'),
    ),
)
def _process_dataclass__c0239f7c14e75fcac3f67eca7bef99bdd9bc8fd2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__align__ = __dc_gen__spec__.fields[6].default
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
                    self.sectname == other.sectname and
                    self.segname == other.segname and
                    self.addr == other.addr and
                    self.size == other.size and
                    self.flags == other.flags and
                    self.data == other.data and
                    self.align == other.align
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('sectname', 'segname', 'addr', 'size', 'flags', 'data', 'align'))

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
                self.sectname,
                self.segname,
                self.addr,
                self.size,
                self.flags,
                self.data,
                self.align,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            sectname,
            segname,
            addr,
            size,
            flags,
            data,
            align=__dc_gen__init__default__align__,
        ):
            __dc_gen__object_setattr__(self, 'sectname', sectname)
            __dc_gen__object_setattr__(self, 'segname', segname)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'flags', flags)
            __dc_gen__object_setattr__(self, 'data', data)
            __dc_gen__object_setattr__(self, 'align', align)

        __dc_gen__set_cls_attr__(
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
                'align',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"sectname={self.sectname!r}")
            parts.append(f"segname={self.segname!r}")
            parts.append(f"addr={self.addr!r}")
            parts.append(f"size={self.size!r}")
            parts.append(f"flags={self.flags!r}")
            if (s := __dc_gen__short_repr__(self.data)) is not None:
                parts.append(f"data={s}")
            parts.append(f"align={self.align!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ca2de90e25adbc6d3a34cc9a5b019662c97c91f3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('binding', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kind'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('section_index', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('value', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', False), (('defined', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'missing', False), (('common_align', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), "
            "False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.reading', 'ReadMachoSymbol'),
    ),
)
def _process_dataclass__ca2de90e25adbc6d3a34cc9a5b019662c97c91f3():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__common_align__ = __dc_gen__spec__.fields[6].default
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
                    self.binding == other.binding and
                    self.kind == other.kind and
                    self.section_index == other.section_index and
                    self.value == other.value and
                    self.defined == other.defined and
                    self.common_align == other.common_align
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'binding', 'kind', 'section_index', 'value', 'defined', 'common_align'))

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
                self.binding,
                self.kind,
                self.section_index,
                self.value,
                self.defined,
                self.common_align,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            binding,
            kind,
            section_index,
            value,
            defined,
            common_align=__dc_gen__init__default__common_align__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'binding', binding)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'section_index', section_index)
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'defined', defined)
            __dc_gen__object_setattr__(self, 'common_align', common_align)

        __dc_gen__set_cls_attr__(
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
                'common_align',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"binding={self.binding!r}, "
                f"kind={self.kind!r}, "
                f"section_index={self.section_index!r}, "
                f"value={self.value!r}, "
                f"defined={self.defined!r}, "
                f"common_align={self.common_align!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3daa337e5c364328c105d174811660a2a48a687e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('platform', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('minos', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sdk"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'BuildVersionCommand'),
    ),
)
def _process_dataclass__3daa337e5c364328c105d174811660a2a48a687e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__sdk__ = __dc_gen__spec__.fields[2].default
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
                    self.platform == other.platform and
                    self.minos == other.minos and
                    self.sdk == other.sdk
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('platform', 'minos', 'sdk'))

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
                self.platform,
                self.minos,
                self.sdk,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            platform,
            minos,
            sdk=__dc_gen__init__default__sdk__,
        ):
            __dc_gen__object_setattr__(self, 'platform', platform)
            __dc_gen__object_setattr__(self, 'minos', minos)
            __dc_gen__object_setattr__(self, 'sdk', sdk)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"platform={self.platform!r}, "
                f"minos={self.minos!r}, "
                f"sdk={self.sdk!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8d6262cbf53b113373ccde3e17a7c5246ee8a08b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('cmd', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('timestamp',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False), (('current_version', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False), (('compatibility_version', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add"
            "',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'DylibCommand'),
    ),
)
def _process_dataclass__8d6262cbf53b113373ccde3e17a7c5246ee8a08b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cmd__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__compatibility_version__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__current_version__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__timestamp__ = __dc_gen__spec__.fields[2].default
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
                    self.cmd == other.cmd and
                    self.timestamp == other.timestamp and
                    self.current_version == other.current_version and
                    self.compatibility_version == other.compatibility_version
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'cmd', 'timestamp', 'current_version', 'compatibility_version'))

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
                self.cmd,
                self.timestamp,
                self.current_version,
                self.compatibility_version,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            cmd=__dc_gen__init__default__cmd__,
            timestamp=__dc_gen__init__default__timestamp__,
            current_version=__dc_gen__init__default__current_version__,
            compatibility_version=__dc_gen__init__default__compatibility_version__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'cmd', cmd)
            __dc_gen__object_setattr__(self, 'timestamp', timestamp)
            __dc_gen__object_setattr__(self, 'current_version', current_version)
            __dc_gen__object_setattr__(self, 'compatibility_version', compatibility_version)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'cmd',
                'timestamp',
                'current_version',
                'compatibility_version',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"cmd={self.cmd!r}, "
                f"timestamp={self.timestamp!r}, "
                f"current_version={self.current_version!r}, "
                f"compatibility_version={self.compatibility_version!r}"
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
        ('paal.asm.objfmts.macho.structs', 'DylinkerCommand'),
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
    installer_sha1='65342f86f83daeaf6a6ab3d43b8e18122f1d93bb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('ilocalsym', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('nlocalsym', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('iextdefsym', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('nextde"
            "fsym', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('iundefsym', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('nundefsym', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), ("
            "False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'DysymtabCommand'),
    ),
)
def _process_dataclass__65342f86f83daeaf6a6ab3d43b8e18122f1d93bb():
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
                    self.ilocalsym == other.ilocalsym and
                    self.nlocalsym == other.nlocalsym and
                    self.iextdefsym == other.iextdefsym and
                    self.nextdefsym == other.nextdefsym and
                    self.iundefsym == other.iundefsym and
                    self.nundefsym == other.nundefsym
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ilocalsym', 'nlocalsym', 'iextdefsym', 'nextdefsym', 'iundefsym', 'nundefsym'))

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
                self.ilocalsym,
                self.nlocalsym,
                self.iextdefsym,
                self.nextdefsym,
                self.iundefsym,
                self.nundefsym,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ilocalsym,
            nlocalsym,
            iextdefsym,
            nextdefsym,
            iundefsym,
            nundefsym,
        ):
            __dc_gen__object_setattr__(self, 'ilocalsym', ilocalsym)
            __dc_gen__object_setattr__(self, 'nlocalsym', nlocalsym)
            __dc_gen__object_setattr__(self, 'iextdefsym', iextdefsym)
            __dc_gen__object_setattr__(self, 'nextdefsym', nextdefsym)
            __dc_gen__object_setattr__(self, 'iundefsym', iundefsym)
            __dc_gen__object_setattr__(self, 'nundefsym', nundefsym)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6bd0c4ecebf1303ea0412af7a731b4cf5e94e265',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('entryoff', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('stacksize', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'EntryPointCommand'),
    ),
)
def _process_dataclass__6bd0c4ecebf1303ea0412af7a731b4cf5e94e265():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__stacksize__ = __dc_gen__spec__.fields[1].default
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
                    self.entryoff == other.entryoff and
                    self.stacksize == other.stacksize
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('entryoff', 'stacksize'))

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
                self.entryoff,
                self.stacksize,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            entryoff,
            stacksize=__dc_gen__init__default__stacksize__,
        ):
            __dc_gen__object_setattr__(self, 'entryoff', entryoff)
            __dc_gen__object_setattr__(self, 'stacksize', stacksize)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'entryoff',
                'stacksize',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"entryoff={self.entryoff!r}, "
                f"stacksize={self.stacksize!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6e0ea0a2642956d53a323de154e881b577cc409d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cmd', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('dataoff', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('datasi"
            "ze', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,),"
            " (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'LinkeditDataCommand'),
    ),
)
def _process_dataclass__6e0ea0a2642956d53a323de154e881b577cc409d():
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
                    self.cmd == other.cmd and
                    self.dataoff == other.dataoff and
                    self.datasize == other.datasize
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cmd', 'dataoff', 'datasize'))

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
                self.cmd,
                self.dataoff,
                self.datasize,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cmd,
            dataoff,
            datasize,
        ):
            __dc_gen__object_setattr__(self, 'cmd', cmd)
            __dc_gen__object_setattr__(self, 'dataoff', dataoff)
            __dc_gen__object_setattr__(self, 'datasize', datasize)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cmd',
                'dataoff',
                'datasize',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cmd={self.cmd!r}, "
                f"dataoff={self.dataoff!r}, "
                f"datasize={self.datasize!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4a227ee7ff55b04d5d1062677e93534754c9fdd9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cputype', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('cpusubtype', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'filetype', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ncmds', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sizeofcmds', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('flags', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'MachHeader'),
    ),
)
def _process_dataclass__4a227ee7ff55b04d5d1062677e93534754c9fdd9():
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
                    self.cputype == other.cputype and
                    self.cpusubtype == other.cpusubtype and
                    self.filetype == other.filetype and
                    self.ncmds == other.ncmds and
                    self.sizeofcmds == other.sizeofcmds and
                    self.flags == other.flags
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cputype', 'cpusubtype', 'filetype', 'ncmds', 'sizeofcmds', 'flags'))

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
                self.cputype,
                self.cpusubtype,
                self.filetype,
                self.ncmds,
                self.sizeofcmds,
                self.flags,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cputype,
            cpusubtype,
            filetype,
            ncmds,
            sizeofcmds,
            flags,
        ):
            __dc_gen__object_setattr__(self, 'cputype', cputype)
            __dc_gen__object_setattr__(self, 'cpusubtype', cpusubtype)
            __dc_gen__object_setattr__(self, 'filetype', filetype)
            __dc_gen__object_setattr__(self, 'ncmds', ncmds)
            __dc_gen__object_setattr__(self, 'sizeofcmds', sizeofcmds)
            __dc_gen__object_setattr__(self, 'flags', flags)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fc4b89b6215a49e3eced78391f82cb1fb3232407',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('n_strx', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('n_type', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('n_se"
            "ct', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('n_desc', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False), (('n_value', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, "
            "False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'Nlist64'),
    ),
)
def _process_dataclass__fc4b89b6215a49e3eced78391f82cb1fb3232407():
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
                    self.n_strx == other.n_strx and
                    self.n_type == other.n_type and
                    self.n_sect == other.n_sect and
                    self.n_desc == other.n_desc and
                    self.n_value == other.n_value
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('n_strx', 'n_type', 'n_sect', 'n_desc', 'n_value'))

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
                self.n_strx,
                self.n_type,
                self.n_sect,
                self.n_desc,
                self.n_value,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            n_strx,
            n_type,
            n_sect,
            n_desc,
            n_value,
        ):
            __dc_gen__object_setattr__(self, 'n_strx', n_strx)
            __dc_gen__object_setattr__(self, 'n_type', n_type)
            __dc_gen__object_setattr__(self, 'n_sect', n_sect)
            __dc_gen__object_setattr__(self, 'n_desc', n_desc)
            __dc_gen__object_setattr__(self, 'n_value', n_value)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c3dac97642f96a409aaeb76a23d212d7280f8fe8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('r_address', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('r_symbolnum', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('r_pcrel', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r_lengt"
            "h', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r_extern', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('r_type', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, "
            "False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'RelocationInfo'),
    ),
)
def _process_dataclass__c3dac97642f96a409aaeb76a23d212d7280f8fe8():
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
                    self.r_address == other.r_address and
                    self.r_symbolnum == other.r_symbolnum and
                    self.r_pcrel == other.r_pcrel and
                    self.r_length == other.r_length and
                    self.r_extern == other.r_extern and
                    self.r_type == other.r_type
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('r_address', 'r_symbolnum', 'r_pcrel', 'r_length', 'r_extern', 'r_type'))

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
                self.r_address,
                self.r_symbolnum,
                self.r_pcrel,
                self.r_length,
                self.r_extern,
                self.r_type,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            r_address,
            r_symbolnum,
            r_pcrel,
            r_length,
            r_extern,
            r_type,
        ):
            __dc_gen__object_setattr__(self, 'r_address', r_address)
            __dc_gen__object_setattr__(self, 'r_symbolnum', r_symbolnum)
            __dc_gen__object_setattr__(self, 'r_pcrel', r_pcrel)
            __dc_gen__object_setattr__(self, 'r_length', r_length)
            __dc_gen__object_setattr__(self, 'r_extern', r_extern)
            __dc_gen__object_setattr__(self, 'r_type', r_type)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9d3e82b78089c348ad1ff66f26004f3ac00973d0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'RpathCommand'),
    ),
)
def _process_dataclass__9d3e82b78089c348ad1ff66f26004f3ac00973d0():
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
                    self.path == other.path
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('path',))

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
                self.path,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            path,
        ):
            __dc_gen__object_setattr__(self, 'path', path)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'path',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3dccec33aaf9827f9b59ed6bed80504546409728',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('sectname', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('segname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('a"
            "ddr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('align', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', False), (('reloff', True, True, None, True, False, None, False, N"
            "one), 'instance', 'missing', False), (('nreloc', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', False), (('flags', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'Section64'),
    ),
)
def _process_dataclass__3dccec33aaf9827f9b59ed6bed80504546409728():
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('sectname', 'segname', 'addr', 'size', 'offset', 'align', 'reloff', 'nreloc', 'flags'))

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

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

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
            __dc_gen__object_setattr__(self, 'sectname', sectname)
            __dc_gen__object_setattr__(self, 'segname', segname)
            __dc_gen__object_setattr__(self, 'addr', addr)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'align', align)
            __dc_gen__object_setattr__(self, 'reloff', reloff)
            __dc_gen__object_setattr__(self, 'nreloc', nreloc)
            __dc_gen__object_setattr__(self, 'flags', flags)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a5760fa49c46ddf15473d0e2f43935d7f2fb2180',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('nsects', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('vmaddr', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('vmsize"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('fileoff', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False), (('filesize', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('maxprot', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False), (('initprot', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False), (('flags', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False), (('segname', True, True, None, True, False, None, False, None), 'instance', 'value', Fal"
            "se)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'SegmentCommand64'),
    ),
)
def _process_dataclass__a5760fa49c46ddf15473d0e2f43935d7f2fb2180():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__fileoff__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__filesize__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__flags__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__initprot__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__maxprot__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__segname__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__vmaddr__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__vmsize__ = __dc_gen__spec__.fields[2].default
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
                    self.nsects == other.nsects and
                    self.vmaddr == other.vmaddr and
                    self.vmsize == other.vmsize and
                    self.fileoff == other.fileoff and
                    self.filesize == other.filesize and
                    self.maxprot == other.maxprot and
                    self.initprot == other.initprot and
                    self.flags == other.flags and
                    self.segname == other.segname
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('nsects', 'vmaddr', 'vmsize', 'fileoff', 'filesize', 'maxprot', 'initprot', 'flags', 'segname'))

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
                self.nsects,
                self.vmaddr,
                self.vmsize,
                self.fileoff,
                self.filesize,
                self.maxprot,
                self.initprot,
                self.flags,
                self.segname,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            nsects,
            vmaddr=__dc_gen__init__default__vmaddr__,
            vmsize=__dc_gen__init__default__vmsize__,
            fileoff=__dc_gen__init__default__fileoff__,
            filesize=__dc_gen__init__default__filesize__,
            maxprot=__dc_gen__init__default__maxprot__,
            initprot=__dc_gen__init__default__initprot__,
            flags=__dc_gen__init__default__flags__,
            segname=__dc_gen__init__default__segname__,
        ):
            __dc_gen__object_setattr__(self, 'nsects', nsects)
            __dc_gen__object_setattr__(self, 'vmaddr', vmaddr)
            __dc_gen__object_setattr__(self, 'vmsize', vmsize)
            __dc_gen__object_setattr__(self, 'fileoff', fileoff)
            __dc_gen__object_setattr__(self, 'filesize', filesize)
            __dc_gen__object_setattr__(self, 'maxprot', maxprot)
            __dc_gen__object_setattr__(self, 'initprot', initprot)
            __dc_gen__object_setattr__(self, 'flags', flags)
            __dc_gen__object_setattr__(self, 'segname', segname)

        __dc_gen__set_cls_attr__(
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
                'segname',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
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
                f"flags={self.flags!r}, "
                f"segname={self.segname!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8ca6c3e14d0d1f04f6d66a4a9a7d9a8d559742e4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('symoff', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('nsyms', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('strof"
            "f', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('strsize', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',"
            "), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.structs', 'SymtabCommand'),
    ),
)
def _process_dataclass__8ca6c3e14d0d1f04f6d66a4a9a7d9a8d559742e4():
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
                    self.symoff == other.symoff and
                    self.nsyms == other.nsyms and
                    self.stroff == other.stroff and
                    self.strsize == other.strsize
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('symoff', 'nsyms', 'stroff', 'strsize'))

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
                self.symoff,
                self.nsyms,
                self.stroff,
                self.strsize,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            symoff,
            nsyms,
            stroff,
            strsize,
        ):
            __dc_gen__object_setattr__(self, 'symoff', symoff)
            __dc_gen__object_setattr__(self, 'nsyms', nsyms)
            __dc_gen__object_setattr__(self, 'stroff', stroff)
            __dc_gen__object_setattr__(self, 'strsize', strsize)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"symoff={self.symoff!r}, "
                f"nsyms={self.nsyms!r}, "
                f"stroff={self.stroff!r}, "
                f"strsize={self.strsize!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4b61c21a3a6ae4486239dbc263b1d9049fe326c1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('macho_type', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('pcrel', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'length', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.targets', 'MachoReloc'),
    ),
)
def _process_dataclass__4b61c21a3a6ae4486239dbc263b1d9049fe326c1():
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
                    self.macho_type == other.macho_type and
                    self.pcrel == other.pcrel and
                    self.length == other.length
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('macho_type', 'pcrel', 'length'))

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
                self.macho_type,
                self.pcrel,
                self.length,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            macho_type,
            pcrel,
            length,
        ):
            __dc_gen__object_setattr__(self, 'macho_type', macho_type)
            __dc_gen__object_setattr__(self, 'pcrel', pcrel)
            __dc_gen__object_setattr__(self, 'length', length)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"macho_type={self.macho_type!r}, "
                f"pcrel={self.pcrel!r}, "
                f"length={self.length!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='726987274a57c4f54bf417e1a8b0569bf8b916a8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('cputype', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('cpusubtype', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('relocs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addend_in"
            "_place', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fals"
            "e,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.targets', 'MachoTarget'),
    ),
)
def _process_dataclass__726987274a57c4f54bf417e1a8b0569bf8b916a8():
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
                    self.cputype == other.cputype and
                    self.cpusubtype == other.cpusubtype and
                    self.relocs == other.relocs and
                    self.addend_in_place == other.addend_in_place
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cputype', 'cpusubtype', 'relocs', 'addend_in_place'))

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
                self.cputype,
                self.cpusubtype,
                self.relocs,
                self.addend_in_place,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cputype,
            cpusubtype,
            relocs,
            addend_in_place,
        ):
            __dc_gen__object_setattr__(self, 'cputype', cputype)
            __dc_gen__object_setattr__(self, 'cpusubtype', cpusubtype)
            __dc_gen__object_setattr__(self, 'relocs', relocs)
            __dc_gen__object_setattr__(self, 'addend_in_place', addend_in_place)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cputype={self.cputype!r}, "
                f"cpusubtype={self.cpusubtype!r}, "
                f"relocs={self.relocs!r}, "
                f"addend_in_place={self.addend_in_place!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5137c26f72a5f8d4541eb481b39b3ace91c0edc1',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, None, False, False, False, False"
            ", False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('index', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addr',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('size', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('align_log2', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('data', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', 'short'), (('relocs', True, True, None, True, False, None, False, N"
            "one), 'instance', 'factory', 'short'), (('reloff', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), ()"
            ", (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.objfmts.macho.writing', '_Sec'),
    ),
)
def _process_dataclass__5137c26f72a5f8d4541eb481b39b3ace91c0edc1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__reloff__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__factory__relocs__ = __dc_gen__spec__.fields[6].default_factory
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            kind,
            index,
            addr,
            size,
            align_log2,
            data,
            relocs=__dc_gen__HAS_DEFAULT_FACTORY__,
            reloff=__dc_gen__init__default__reloff__,
        ):
            self.kind = kind
            self.index = index
            self.addr = addr
            self.size = size
            self.align_log2 = align_log2
            self.data = data
            self.relocs = __dc_gen__init__factory__relocs__() if relocs is __dc_gen__HAS_DEFAULT_FACTORY__ else relocs
            self.reloff = reloff

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"kind={self.kind!r}")
            parts.append(f"index={self.index!r}")
            parts.append(f"addr={self.addr!r}")
            parts.append(f"size={self.size!r}")
            parts.append(f"align_log2={self.align_log2!r}")
            if (s := __dc_gen__short_repr__(self.data)) is not None:
                parts.append(f"data={s}")
            if (s := __dc_gen__short_repr__(self.relocs)) is not None:
                parts.append(f"relocs={s}")
            parts.append(f"reloff={self.reloff!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ff7e34f8ca90326bc5c0e0d3eb607919cda1133f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('targ"
            "et', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addend', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',),"
            " (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.relocations', 'Relocation'),
    ),
)
def _process_dataclass__ff7e34f8ca90326bc5c0e0d3eb607919cda1133f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__addend__ = __dc_gen__spec__.fields[3].default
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
                    self.offset == other.offset and
                    self.kind == other.kind and
                    self.target == other.target and
                    self.addend == other.addend
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('offset', 'kind', 'target', 'addend'))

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
                self.offset,
                self.kind,
                self.target,
                self.addend,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            kind,
            target,
            addend=__dc_gen__init__default__addend__,
        ):
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'target', target)
            __dc_gen__object_setattr__(self, 'addend', addend)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"offset={self.offset!r}, "
                f"kind={self.kind!r}, "
                f"target={self.target!r}, "
                f"addend={self.addend!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='17efb58210083ba8d670b397832e0e9d98382181',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('modifi"
            "er', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.relocations', 'SymbolRef'),
    ),
)
def _process_dataclass__17efb58210083ba8d670b397832e0e9d98382181():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__addend__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__modifier__ = __dc_gen__spec__.fields[2].default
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
                    self.addend == other.addend and
                    self.modifier == other.modifier
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'addend', 'modifier'))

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
                self.addend,
                self.modifier,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            addend=__dc_gen__init__default__addend__,
            modifier=__dc_gen__init__default__modifier__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'addend', addend)
            __dc_gen__object_setattr__(self, 'modifier', modifier)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"addend={self.addend!r}, "
                f"modifier={self.modifier!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1b20b049380a26369a64faaafaf1a31192911f17',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('size', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('alignment', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.symbols', 'CommonSymbolDef'),
    ),
)
def _process_dataclass__1b20b049380a26369a64faaafaf1a31192911f17():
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
                    self.size == other.size and
                    self.alignment == other.alignment
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('size', 'alignment'))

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
                self.alignment,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            size,
            alignment,
        ):
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'alignment', alignment)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}, "
                f"alignment={self.alignment!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='00b9efccdf706d7a6b356ccb668f0607b708d4b6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('section', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.symbols', 'SectionSymbolDef'),
    ),
)
def _process_dataclass__00b9efccdf706d7a6b356ccb668f0607b708d4b6():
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
                    self.section == other.section and
                    self.offset == other.offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('section', 'offset'))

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
                self.section,
                self.offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            section,
            offset,
        ):
            __dc_gen__object_setattr__(self, 'section', section)
            __dc_gen__object_setattr__(self, 'offset', offset)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"section={self.section!r}, "
                f"offset={self.offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='eee6cfd563aa46256e7086a463f4288e17fd052c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('binding', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kin"
            "d', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('defn', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('size', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False), (('visibility', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), F"
            "alse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.symbols', 'Symbol'),
    ),
)
def _process_dataclass__eee6cfd563aa46256e7086a463f4288e17fd052c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__size__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__visibility__ = __dc_gen__spec__.fields[5].default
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
                    self.binding == other.binding and
                    self.kind == other.kind and
                    self.defn == other.defn and
                    self.size == other.size and
                    self.visibility == other.visibility
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'binding', 'kind', 'defn', 'size', 'visibility'))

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
                self.binding,
                self.kind,
                self.defn,
                self.size,
                self.visibility,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            binding,
            kind,
            defn,
            size=__dc_gen__init__default__size__,
            visibility=__dc_gen__init__default__visibility__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'binding', binding)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'defn', defn)
            __dc_gen__object_setattr__(self, 'size', size)
            __dc_gen__object_setattr__(self, 'visibility', visibility)

        __dc_gen__set_cls_attr__(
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
                'visibility',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"binding={self.binding!r}, "
                f"kind={self.kind!r}, "
                f"defn={self.defn!r}, "
                f"size={self.size!r}, "
                f"visibility={self.visibility!r}"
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
        ('paal.asm.symbols', 'SymbolDef'),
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
    installer_sha1='0d86f2c4507f99a9ee5a1ff660903d833da7c5f9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('operand', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.text.amd64ops', 'Indirect'),
    ),
)
def _process_dataclass__0d86f2c4507f99a9ee5a1ff660903d833da7c5f9():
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
                    self.operand == other.operand
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('operand',))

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
                self.operand,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            operand,
        ):
            __dc_gen__object_setattr__(self, 'operand', operand)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"operand={self.operand!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bc4efafb1de5734e786cf732692c973753d582f5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('text', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('lineno', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False)"
            ", ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.asm.text.lexing', 'Line'),
    ),
)
def _process_dataclass__bc4efafb1de5734e786cf732692c973753d582f5():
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
                    self.text == other.text and
                    self.lineno == other.lineno
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('text', 'lineno'))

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
                self.lineno,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            text,
            lineno,
        ):
            __dc_gen__object_setattr__(self, 'text', text)
            __dc_gen__object_setattr__(self, 'lineno', lineno)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"text={self.text!r}, "
                f"lineno={self.lineno!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f856c50684c0bd911113f6efcdfb36faa16a4b95',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('buffer', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('la"
            "bels', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short')), False), ((Fals"
            "e,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.asm.text.parsing', '_SecState'),
    ),
)
def _process_dataclass__f856c50684c0bd911113f6efcdfb36faa16a4b95():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__factory__labels__ = __dc_gen__spec__.fields[2].default_factory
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
                    self.kind == other.kind and
                    self.buffer == other.buffer and
                    self.labels == other.labels
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            kind,
            buffer,
            labels=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.kind = kind
            self.buffer = buffer
            self.labels = __dc_gen__init__factory__labels__() if labels is __dc_gen__HAS_DEFAULT_FACTORY__ else labels

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"kind={self.kind!r}")
            if (s := __dc_gen__short_repr__(self.buffer)) is not None:
                parts.append(f"buffer={s}")
            if (s := __dc_gen__short_repr__(self.labels)) is not None:
                parts.append(f"labels={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
