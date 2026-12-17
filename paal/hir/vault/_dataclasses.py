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
    installer_sha1='92560e3eb4d5fa52dc435687f317fc3b02541029',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('code', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('sym', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('helpers"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addr_map', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False), (('validations', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('seen_validations', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', False), (('records', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'missing', False), (('record_by_op', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', False), (('op_version_slots', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', False), (('op_extra_imms', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'missing', False), (('pin_refs', True, True, None, True, False, None, False, None),"
            " 'instance', 'missing', False), (('seen_pin_refs', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'missing', False), (('obj_by_id', True, True, None, True, False, None, False, None), 'instance', '"
            "missing', False), (('cls_by_ref', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('pins_by_id', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('pins_types', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('typ"
            "e_by_version', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('graph_"
            "candidate_names', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('vse"
            "t_specs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('vset_slot_s"
            "pecs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('guarded_types'"
            ", True, True, None, True, False, None, False, None), 'instance', 'factory', False)), False), ((False,), ()"
            ", ('set_none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.analyzerules', 'AnalyzeCtx'),
    ),
)
def _process_dataclass__92560e3eb4d5fa52dc435687f317fc3b02541029():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__factory__guarded_types__ = __paal_dataclass__spec__.fields[20].default_factory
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
                    self.code == other.code and
                    self.sym == other.sym and
                    self.helpers == other.helpers and
                    self.addr_map == other.addr_map and
                    self.validations == other.validations and
                    self.seen_validations == other.seen_validations and
                    self.records == other.records and
                    self.record_by_op == other.record_by_op and
                    self.op_version_slots == other.op_version_slots and
                    self.op_extra_imms == other.op_extra_imms and
                    self.pin_refs == other.pin_refs and
                    self.seen_pin_refs == other.seen_pin_refs and
                    self.obj_by_id == other.obj_by_id and
                    self.cls_by_ref == other.cls_by_ref and
                    self.pins_by_id == other.pins_by_id and
                    self.pins_types == other.pins_types and
                    self.type_by_version == other.type_by_version and
                    self.graph_candidate_names == other.graph_candidate_names and
                    self.vset_specs == other.vset_specs and
                    self.vset_slot_specs == other.vset_slot_specs and
                    self.guarded_types == other.guarded_types
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            code,
            sym,
            helpers,
            addr_map,
            validations,
            seen_validations,
            records,
            record_by_op,
            op_version_slots,
            op_extra_imms,
            pin_refs,
            seen_pin_refs,
            obj_by_id,
            cls_by_ref,
            pins_by_id,
            pins_types,
            type_by_version,
            graph_candidate_names,
            vset_specs,
            vset_slot_specs,
            guarded_types=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            self.code = code
            self.sym = sym
            self.helpers = helpers
            self.addr_map = addr_map
            self.validations = validations
            self.seen_validations = seen_validations
            self.records = records
            self.record_by_op = record_by_op
            self.op_version_slots = op_version_slots
            self.op_extra_imms = op_extra_imms
            self.pin_refs = pin_refs
            self.seen_pin_refs = seen_pin_refs
            self.obj_by_id = obj_by_id
            self.cls_by_ref = cls_by_ref
            self.pins_by_id = pins_by_id
            self.pins_types = pins_types
            self.type_by_version = type_by_version
            self.graph_candidate_names = graph_candidate_names
            self.vset_specs = vset_specs
            self.vset_slot_specs = vset_slot_specs
            self.guarded_types = __paal_dataclass__init__factory__guarded_types__() if guarded_types is __paal_dataclass__HAS_DEFAULT_FACTORY__ else guarded_types

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'code',
                'sym',
                'helpers',
                'addr_map',
                'validations',
                'seen_validations',
                'records',
                'record_by_op',
                'op_version_slots',
                'op_extra_imms',
                'pin_refs',
                'seen_pin_refs',
                'obj_by_id',
                'cls_by_ref',
                'pins_by_id',
                'pins_types',
                'type_by_version',
                'graph_candidate_names',
                'vset_specs',
                'vset_slot_specs',
                'guarded_types',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"code={self.code!r}, "
                f"sym={self.sym!r}, "
                f"helpers={self.helpers!r}, "
                f"addr_map={self.addr_map!r}, "
                f"validations={self.validations!r}, "
                f"seen_validations={self.seen_validations!r}, "
                f"records={self.records!r}, "
                f"record_by_op={self.record_by_op!r}, "
                f"op_version_slots={self.op_version_slots!r}, "
                f"op_extra_imms={self.op_extra_imms!r}, "
                f"pin_refs={self.pin_refs!r}, "
                f"seen_pin_refs={self.seen_pin_refs!r}, "
                f"obj_by_id={self.obj_by_id!r}, "
                f"cls_by_ref={self.cls_by_ref!r}, "
                f"pins_by_id={self.pins_by_id!r}, "
                f"pins_types={self.pins_types!r}, "
                f"type_by_version={self.type_by_version!r}, "
                f"graph_candidate_names={self.graph_candidate_names!r}, "
                f"vset_specs={self.vset_specs!r}, "
                f"vset_slot_specs={self.vset_slot_specs!r}, "
                f"guarded_types={self.guarded_types!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d1bea310504e36bc1ce3d9f0f8845549470f71c5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('adden"
            "d', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), "
            "(), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'Arm64RelocSpec'),
    ),
)
def _process_dataclass__d1bea310504e36bc1ce3d9f0f8845549470f71c5():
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
                    self.kind == other.kind and
                    self.addend == other.addend
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('offset', 'kind', 'addend'))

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
                self.addend,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            kind,
            addend,
        ):
            __paal_dataclass__object_setattr__(self, 'offset', offset)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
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
                f"addend={self.addend!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6561ae35d734629d79e3d6aa737d6b3fd93c60ce',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cell_index', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fal"
            "se), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'BodyCellSlot'),
    ),
)
def _process_dataclass__6561ae35d734629d79e3d6aa737d6b3fd93c60ce():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__addend__ = __paal_dataclass__spec__.fields[1].default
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
                    self.cell_index == other.cell_index and
                    self.addend == other.addend
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cell_index', 'addend'))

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
                self.cell_index,
                self.addend,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cell_index,
            addend=__paal_dataclass__init__default__addend__,
        ):
            __paal_dataclass__object_setattr__(self, 'cell_index', cell_index)
            __paal_dataclass__object_setattr__(self, 'addend', addend)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cell_index',
                'addend',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cell_index={self.cell_index!r}, "
                f"addend={self.addend!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='07177816656265c8725fc2a11e9105e9508b6c38',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('globals_ref', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('builtins_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('is_gua"
            "rd', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('expected_ref', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('a"
            "dd', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'BodyCellSpec'),
    ),
)
def _process_dataclass__07177816656265c8725fc2a11e9105e9508b6c38():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__expected_ref__ = __paal_dataclass__spec__.fields[4].default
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
                    self.globals_ref == other.globals_ref and
                    self.builtins_ref == other.builtins_ref and
                    self.name == other.name and
                    self.is_guard == other.is_guard and
                    self.expected_ref == other.expected_ref
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('globals_ref', 'builtins_ref', 'name', 'is_guard', 'expected_ref'))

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
                self.globals_ref,
                self.builtins_ref,
                self.name,
                self.is_guard,
                self.expected_ref,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            globals_ref,
            builtins_ref,
            name,
            is_guard,
            expected_ref=__paal_dataclass__init__default__expected_ref__,
        ):
            __paal_dataclass__object_setattr__(self, 'globals_ref', globals_ref)
            __paal_dataclass__object_setattr__(self, 'builtins_ref', builtins_ref)
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'is_guard', is_guard)
            __paal_dataclass__object_setattr__(self, 'expected_ref', expected_ref)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'globals_ref',
                'builtins_ref',
                'name',
                'is_guard',
                'expected_ref',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"globals_ref={self.globals_ref!r}, "
                f"builtins_ref={self.builtins_ref!r}, "
                f"name={self.name!r}, "
                f"is_guard={self.is_guard!r}, "
                f"expected_ref={self.expected_ref!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='63120eef795366ee8872df284c44584ce82916c8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('text', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'CStrSlot'),
    ),
)
def _process_dataclass__63120eef795366ee8872df284c44584ce82916c8():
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
                    self.text == other.text
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('text',))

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
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            text,
        ):
            __paal_dataclass__object_setattr__(self, 'text', text)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'text',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"text={self.text!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4225c8a580259e8345793ca4734d18ab7c0d7815',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('callable_ref', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('is_method', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('field', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ("
            "(False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'CTargetSlot'),
    ),
)
def _process_dataclass__4225c8a580259e8345793ca4734d18ab7c0d7815():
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
                    self.callable_ref == other.callable_ref and
                    self.is_method == other.is_method and
                    self.field == other.field
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('callable_ref', 'is_method', 'field'))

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
                self.callable_ref,
                self.is_method,
                self.field,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            callable_ref,
            is_method,
            field,
        ):
            __paal_dataclass__object_setattr__(self, 'callable_ref', callable_ref)
            __paal_dataclass__object_setattr__(self, 'is_method', is_method)
            __paal_dataclass__object_setattr__(self, 'field', field)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'callable_ref',
                'is_method',
                'field',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"callable_ref={self.callable_ref!r}, "
                f"is_method={self.is_method!r}, "
                f"field={self.field!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dae15d2f3dd2a93289d5d4732b906f6a550ca8ab',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('epoch', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('code_digest', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'variant', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('text_bytes"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('pt_offset', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('patch_slots', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('arm64_relocs', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'missing', False), (('validations', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'missing', False), (('site_words', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'missing', False), (('body_cells', True, True, None, True, False, None, False"
            ", None), 'instance', 'missing', False), (('dep_globals', True, True, None, True, False, None, False, None)"
            ", 'instance', 'missing', False), (('dep_types', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'missing', False), (('dep_funcs', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', False), (('records', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('pin_refs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('hir"
            "_meta', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('watch_dicts_r"
            "efs', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('frameless', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False), (('subtype_tables', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False), (('unboxed', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False), (('unboxed_sig', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', False), (('deopt_table', True, True, None, True, False, None, False"
            ", None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), Fal"
            "se, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'CachedArtifact'),
    ),
)
def _process_dataclass__dae15d2f3dd2a93289d5d4732b906f6a550ca8ab():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__deopt_table__ = __paal_dataclass__spec__.fields[21].default
        __paal_dataclass__init__default__frameless__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__subtype_tables__ = __paal_dataclass__spec__.fields[18].default
        __paal_dataclass__init__default__unboxed__ = __paal_dataclass__spec__.fields[19].default
        __paal_dataclass__init__default__unboxed_sig__ = __paal_dataclass__spec__.fields[20].default
        __paal_dataclass__init__default__watch_dicts_refs__ = __paal_dataclass__spec__.fields[16].default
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
                    self.epoch == other.epoch and
                    self.code_digest == other.code_digest and
                    self.variant == other.variant and
                    self.text_bytes == other.text_bytes and
                    self.pt_offset == other.pt_offset and
                    self.patch_slots == other.patch_slots and
                    self.arm64_relocs == other.arm64_relocs and
                    self.validations == other.validations and
                    self.site_words == other.site_words and
                    self.body_cells == other.body_cells and
                    self.dep_globals == other.dep_globals and
                    self.dep_types == other.dep_types and
                    self.dep_funcs == other.dep_funcs and
                    self.records == other.records and
                    self.pin_refs == other.pin_refs and
                    self.hir_meta == other.hir_meta and
                    self.watch_dicts_refs == other.watch_dicts_refs and
                    self.frameless == other.frameless and
                    self.subtype_tables == other.subtype_tables and
                    self.unboxed == other.unboxed and
                    self.unboxed_sig == other.unboxed_sig and
                    self.deopt_table == other.deopt_table
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('epoch', 'code_digest', 'variant', 'text_bytes', 'pt_offset', 'patch_slots', 'arm64_relocs', 'validations', 'site_words', 'body_cells', 'dep_globals', 'dep_types', 'dep_funcs', 'records', 'pin_refs', 'hir_meta', 'watch_dicts_refs', 'frameless', 'subtype_tables', 'unboxed', 'unboxed_sig', 'deopt_table'))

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
                self.epoch,
                self.code_digest,
                self.variant,
                self.text_bytes,
                self.pt_offset,
                self.patch_slots,
                self.arm64_relocs,
                self.validations,
                self.site_words,
                self.body_cells,
                self.dep_globals,
                self.dep_types,
                self.dep_funcs,
                self.records,
                self.pin_refs,
                self.hir_meta,
                self.watch_dicts_refs,
                self.frameless,
                self.subtype_tables,
                self.unboxed,
                self.unboxed_sig,
                self.deopt_table,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            epoch,
            code_digest,
            variant,
            text_bytes,
            pt_offset,
            patch_slots,
            arm64_relocs,
            validations,
            site_words,
            body_cells,
            dep_globals,
            dep_types,
            dep_funcs,
            records,
            pin_refs,
            hir_meta,
            watch_dicts_refs=__paal_dataclass__init__default__watch_dicts_refs__,
            frameless=__paal_dataclass__init__default__frameless__,
            subtype_tables=__paal_dataclass__init__default__subtype_tables__,
            unboxed=__paal_dataclass__init__default__unboxed__,
            unboxed_sig=__paal_dataclass__init__default__unboxed_sig__,
            deopt_table=__paal_dataclass__init__default__deopt_table__,
        ):
            __paal_dataclass__object_setattr__(self, 'epoch', epoch)
            __paal_dataclass__object_setattr__(self, 'code_digest', code_digest)
            __paal_dataclass__object_setattr__(self, 'variant', variant)
            __paal_dataclass__object_setattr__(self, 'text_bytes', text_bytes)
            __paal_dataclass__object_setattr__(self, 'pt_offset', pt_offset)
            __paal_dataclass__object_setattr__(self, 'patch_slots', patch_slots)
            __paal_dataclass__object_setattr__(self, 'arm64_relocs', arm64_relocs)
            __paal_dataclass__object_setattr__(self, 'validations', validations)
            __paal_dataclass__object_setattr__(self, 'site_words', site_words)
            __paal_dataclass__object_setattr__(self, 'body_cells', body_cells)
            __paal_dataclass__object_setattr__(self, 'dep_globals', dep_globals)
            __paal_dataclass__object_setattr__(self, 'dep_types', dep_types)
            __paal_dataclass__object_setattr__(self, 'dep_funcs', dep_funcs)
            __paal_dataclass__object_setattr__(self, 'records', records)
            __paal_dataclass__object_setattr__(self, 'pin_refs', pin_refs)
            __paal_dataclass__object_setattr__(self, 'hir_meta', hir_meta)
            __paal_dataclass__object_setattr__(self, 'watch_dicts_refs', watch_dicts_refs)
            __paal_dataclass__object_setattr__(self, 'frameless', frameless)
            __paal_dataclass__object_setattr__(self, 'subtype_tables', subtype_tables)
            __paal_dataclass__object_setattr__(self, 'unboxed', unboxed)
            __paal_dataclass__object_setattr__(self, 'unboxed_sig', unboxed_sig)
            __paal_dataclass__object_setattr__(self, 'deopt_table', deopt_table)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'epoch',
                'code_digest',
                'variant',
                'text_bytes',
                'pt_offset',
                'patch_slots',
                'arm64_relocs',
                'validations',
                'site_words',
                'body_cells',
                'dep_globals',
                'dep_types',
                'dep_funcs',
                'records',
                'pin_refs',
                'hir_meta',
                'watch_dicts_refs',
                'frameless',
                'subtype_tables',
                'unboxed',
                'unboxed_sig',
                'deopt_table',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"epoch={self.epoch!r}, "
                f"code_digest={self.code_digest!r}, "
                f"variant={self.variant!r}, "
                f"text_bytes={self.text_bytes!r}, "
                f"pt_offset={self.pt_offset!r}, "
                f"patch_slots={self.patch_slots!r}, "
                f"arm64_relocs={self.arm64_relocs!r}, "
                f"validations={self.validations!r}, "
                f"site_words={self.site_words!r}, "
                f"body_cells={self.body_cells!r}, "
                f"dep_globals={self.dep_globals!r}, "
                f"dep_types={self.dep_types!r}, "
                f"dep_funcs={self.dep_funcs!r}, "
                f"records={self.records!r}, "
                f"pin_refs={self.pin_refs!r}, "
                f"hir_meta={self.hir_meta!r}, "
                f"watch_dicts_refs={self.watch_dicts_refs!r}, "
                f"frameless={self.frameless!r}, "
                f"subtype_tables={self.subtype_tables!r}, "
                f"unboxed={self.unboxed!r}, "
                f"unboxed_sig={self.unboxed_sig!r}, "
                f"deopt_table={self.deopt_table!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='032e16d1f1773eed86508c050a9193eb4bd0a32c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('code_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fa"
            "lse,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'CodeStateSlot'),
    ),
)
def _process_dataclass__032e16d1f1773eed86508c050a9193eb4bd0a32c():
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
                    self.code_ref == other.code_ref
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('code_ref',))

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
                self.code_ref,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            code_ref,
        ):
            __paal_dataclass__object_setattr__(self, 'code_ref', code_ref)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'code_ref',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"code_ref={self.code_ref!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9c547060574e01ead4d3228ba01e64a1a8095ff2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), (), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (F"
            "alse,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DeoptTableSlot'),
        ('paal.hir.vault.artifact', 'PatchSlot'),
        ('paal.hir.vault.refs', 'CodeSelfRef'),
        ('paal.hir.vault.refs', 'ObjRef'),
        ('paal.hir.vault.refs', 'OwnBuiltinsDictRef'),
        ('paal.hir.vault.refs', 'OwnGlobalsDictRef'),
        ('paal.hir.vault.validation', 'ValidationRecord'),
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
    installer_sha1='79ef579717f4dee55aff81d26e02e512b2032c15',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('const_slots', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('n_sites', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('n_locs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sites_byt"
            "es', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('locs_bytes', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('code_bytes', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', Fal"
            "se), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DeoptTableSpec'),
    ),
)
def _process_dataclass__79ef579717f4dee55aff81d26e02e512b2032c15():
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
                    self.const_slots == other.const_slots and
                    self.n_sites == other.n_sites and
                    self.n_locs == other.n_locs and
                    self.sites_bytes == other.sites_bytes and
                    self.locs_bytes == other.locs_bytes and
                    self.code_bytes == other.code_bytes
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('const_slots', 'n_sites', 'n_locs', 'sites_bytes', 'locs_bytes', 'code_bytes'))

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
                self.const_slots,
                self.n_sites,
                self.n_locs,
                self.sites_bytes,
                self.locs_bytes,
                self.code_bytes,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            const_slots,
            n_sites,
            n_locs,
            sites_bytes,
            locs_bytes,
            code_bytes,
        ):
            __paal_dataclass__object_setattr__(self, 'const_slots', const_slots)
            __paal_dataclass__object_setattr__(self, 'n_sites', n_sites)
            __paal_dataclass__object_setattr__(self, 'n_locs', n_locs)
            __paal_dataclass__object_setattr__(self, 'sites_bytes', sites_bytes)
            __paal_dataclass__object_setattr__(self, 'locs_bytes', locs_bytes)
            __paal_dataclass__object_setattr__(self, 'code_bytes', code_bytes)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'const_slots',
                'n_sites',
                'n_locs',
                'sites_bytes',
                'locs_bytes',
                'code_bytes',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"const_slots={self.const_slots!r}, "
                f"n_sites={self.n_sites!r}, "
                f"n_locs={self.n_locs!r}, "
                f"sites_bytes={self.sites_bytes!r}, "
                f"locs_bytes={self.locs_bytes!r}, "
                f"code_bytes={self.code_bytes!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6b7f4444fd3ada441ce97925f78102d0ea1208c1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('func_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('own', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False)"
            ", ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DepFuncSpec'),
    ),
)
def _process_dataclass__6b7f4444fd3ada441ce97925f78102d0ea1208c1():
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
                    self.func_ref == other.func_ref and
                    self.own == other.own
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('func_ref', 'own'))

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
                self.func_ref,
                self.own,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func_ref,
            own,
        ):
            __paal_dataclass__object_setattr__(self, 'func_ref', func_ref)
            __paal_dataclass__object_setattr__(self, 'own', own)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'func_ref',
                'own',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func_ref={self.func_ref!r}, "
                f"own={self.own!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ee44d5fe0bec0b1cfdcc41750613862a066e082b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('globals_ref', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('builtins_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('expect"
            "ed_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fals"
            "e,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DepGlobalSpec'),
    ),
)
def _process_dataclass__ee44d5fe0bec0b1cfdcc41750613862a066e082b():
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
                    self.globals_ref == other.globals_ref and
                    self.builtins_ref == other.builtins_ref and
                    self.name == other.name and
                    self.expected_ref == other.expected_ref
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('globals_ref', 'builtins_ref', 'name', 'expected_ref'))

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
                self.globals_ref,
                self.builtins_ref,
                self.name,
                self.expected_ref,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            globals_ref,
            builtins_ref,
            name,
            expected_ref,
        ):
            __paal_dataclass__object_setattr__(self, 'globals_ref', globals_ref)
            __paal_dataclass__object_setattr__(self, 'builtins_ref', builtins_ref)
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'expected_ref', expected_ref)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'globals_ref',
                'builtins_ref',
                'name',
                'expected_ref',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"globals_ref={self.globals_ref!r}, "
                f"builtins_ref={self.builtins_ref!r}, "
                f"name={self.name!r}, "
                f"expected_ref={self.expected_ref!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6bb91522188fa48d127dd2bf33f5d15ce4044494',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('addend', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DepSetSlot'),
    ),
)
def _process_dataclass__6bb91522188fa48d127dd2bf33f5d15ce4044494():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__addend__ = __paal_dataclass__spec__.fields[0].default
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
                    self.addend == other.addend
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('addend',))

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
                self.addend,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            addend=__paal_dataclass__init__default__addend__,
        ):
            __paal_dataclass__object_setattr__(self, 'addend', addend)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'addend',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"addend={self.addend!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2f8c7095493711c814a802457b3b2a3163bce019',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fal"
            "se,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DepTypeSpec'),
        ('paal.hir.vault.artifact', 'TypeVersionSlot'),
    ),
)
def _process_dataclass__2f8c7095493711c814a802457b3b2a3163bce019():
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
                    self.cls_ref == other.cls_ref
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls_ref',))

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
                self.cls_ref,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls_ref,
        ):
            __paal_dataclass__object_setattr__(self, 'cls_ref', cls_ref)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls_ref',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls_ref={self.cls_ref!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e5c4d09bab48594a9fa0bf54091882b37f6c27f6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('bits', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'FloatBitsSlot'),
    ),
)
def _process_dataclass__e5c4d09bab48594a9fa0bf54091882b37f6c27f6():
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
                    self.bits == other.bits
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('bits',))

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
                self.bits,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            bits,
        ):
            __paal_dataclass__object_setattr__(self, 'bits', bits)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'bits',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"bits={self.bits!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='78382b807e7f04ab819da97f8b607b2aaa64c8c2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('text_bytes', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('pt_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('patch_slots', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('arm"
            "64_relocs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('site_word"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('body_cells', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('dep_globals', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('dep_types', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('dep_funcs', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('subtype_tables', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', False), (('deopt_table', True, True, None, True, False, None, False"
            ", None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), Fal"
            "se, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'FramelessPart'),
    ),
)
def _process_dataclass__78382b807e7f04ab819da97f8b607b2aaa64c8c2():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__deopt_table__ = __paal_dataclass__spec__.fields[10].default
        __paal_dataclass__init__default__subtype_tables__ = __paal_dataclass__spec__.fields[9].default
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
                    self.text_bytes == other.text_bytes and
                    self.pt_offset == other.pt_offset and
                    self.patch_slots == other.patch_slots and
                    self.arm64_relocs == other.arm64_relocs and
                    self.site_words == other.site_words and
                    self.body_cells == other.body_cells and
                    self.dep_globals == other.dep_globals and
                    self.dep_types == other.dep_types and
                    self.dep_funcs == other.dep_funcs and
                    self.subtype_tables == other.subtype_tables and
                    self.deopt_table == other.deopt_table
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('text_bytes', 'pt_offset', 'patch_slots', 'arm64_relocs', 'site_words', 'body_cells', 'dep_globals', 'dep_types', 'dep_funcs', 'subtype_tables', 'deopt_table'))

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
                self.text_bytes,
                self.pt_offset,
                self.patch_slots,
                self.arm64_relocs,
                self.site_words,
                self.body_cells,
                self.dep_globals,
                self.dep_types,
                self.dep_funcs,
                self.subtype_tables,
                self.deopt_table,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            text_bytes,
            pt_offset,
            patch_slots,
            arm64_relocs,
            site_words,
            body_cells,
            dep_globals,
            dep_types,
            dep_funcs,
            subtype_tables=__paal_dataclass__init__default__subtype_tables__,
            deopt_table=__paal_dataclass__init__default__deopt_table__,
        ):
            __paal_dataclass__object_setattr__(self, 'text_bytes', text_bytes)
            __paal_dataclass__object_setattr__(self, 'pt_offset', pt_offset)
            __paal_dataclass__object_setattr__(self, 'patch_slots', patch_slots)
            __paal_dataclass__object_setattr__(self, 'arm64_relocs', arm64_relocs)
            __paal_dataclass__object_setattr__(self, 'site_words', site_words)
            __paal_dataclass__object_setattr__(self, 'body_cells', body_cells)
            __paal_dataclass__object_setattr__(self, 'dep_globals', dep_globals)
            __paal_dataclass__object_setattr__(self, 'dep_types', dep_types)
            __paal_dataclass__object_setattr__(self, 'dep_funcs', dep_funcs)
            __paal_dataclass__object_setattr__(self, 'subtype_tables', subtype_tables)
            __paal_dataclass__object_setattr__(self, 'deopt_table', deopt_table)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'text_bytes',
                'pt_offset',
                'patch_slots',
                'arm64_relocs',
                'site_words',
                'body_cells',
                'dep_globals',
                'dep_types',
                'dep_funcs',
                'subtype_tables',
                'deopt_table',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"text_bytes={self.text_bytes!r}, "
                f"pt_offset={self.pt_offset!r}, "
                f"patch_slots={self.patch_slots!r}, "
                f"arm64_relocs={self.arm64_relocs!r}, "
                f"site_words={self.site_words!r}, "
                f"body_cells={self.body_cells!r}, "
                f"dep_globals={self.dep_globals!r}, "
                f"dep_types={self.dep_types!r}, "
                f"dep_funcs={self.dep_funcs!r}, "
                f"subtype_tables={self.subtype_tables!r}, "
                f"deopt_table={self.deopt_table!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8f0335ea8734cbf2f416773c6367e84f630f03be',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('func_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fa"
            "lse,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'FuncVersionSlot'),
    ),
)
def _process_dataclass__8f0335ea8734cbf2f416773c6367e84f630f03be():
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
                    self.func_ref == other.func_ref
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('func_ref',))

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
                self.func_ref,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func_ref,
        ):
            __paal_dataclass__object_setattr__(self, 'func_ref', func_ref)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'func_ref',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func_ref={self.func_ref!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0bd2349aa3fc4b813480e19ab3f0aa0be686f9c4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fiel"
            "d', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), "
            "(), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'GetSetSlot'),
    ),
)
def _process_dataclass__0bd2349aa3fc4b813480e19ab3f0aa0be686f9c4():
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
                    self.cls_ref == other.cls_ref and
                    self.attr == other.attr and
                    self.field == other.field
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls_ref', 'attr', 'field'))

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
                self.cls_ref,
                self.attr,
                self.field,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls_ref,
            attr,
            field,
        ):
            __paal_dataclass__object_setattr__(self, 'cls_ref', cls_ref)
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'field', field)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls_ref',
                'attr',
                'field',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls_ref={self.cls_ref!r}, "
                f"attr={self.attr!r}, "
                f"field={self.field!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a97d22977312703153268fb9540b9fe5282548ce',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ("
            "(False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'HelperSlot'),
    ),
)
def _process_dataclass__a97d22977312703153268fb9540b9fe5282548ce():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__addend__ = __paal_dataclass__spec__.fields[1].default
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
                    self.addend == other.addend
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'addend'))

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
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            addend=__paal_dataclass__init__default__addend__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'addend', addend)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'addend',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"addend={self.addend!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5ea803a2fa9134c6a1e7acfadaa5b8e4834fd515',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('tier', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('qualnam"
            "e', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('typed', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('generic', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('leaves', True, True, None, True, False, N"
            "one, False, None), 'instance', 'missing', False), (('sides', True, True, None, True, False, None, False, N"
            "one), 'instance', 'missing', False), (('has_loop', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'missing', False), (('observed', True, True, None, True, False, None, False, None), 'instance', 'm"
            "issing', False), (('held_back', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('settled', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "use_deps', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('direct_ent"
            "ry_eligible', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('frame_g"
            "uards', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('site_leaves',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('int_binary_sites', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('inline_attr_sites', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('despecialized', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False), (('spliced_sites', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', False), (('quiet_sites', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'missing', False), (('big_int_sites', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False), (('managed_dict_sites', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False), (('reprofilable_sites', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False), (('bitop_int_sites', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False"
            "), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'HirMetadataSpec'),
    ),
)
def _process_dataclass__5ea803a2fa9134c6a1e7acfadaa5b8e4834fd515():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bitop_int_sites__ = __paal_dataclass__spec__.fields[23].default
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
                    self.kind == other.kind and
                    self.tier == other.tier and
                    self.qualname == other.qualname and
                    self.typed == other.typed and
                    self.generic == other.generic and
                    self.leaves == other.leaves and
                    self.sides == other.sides and
                    self.has_loop == other.has_loop and
                    self.observed == other.observed and
                    self.held_back == other.held_back and
                    self.settled == other.settled and
                    self.use_deps == other.use_deps and
                    self.direct_entry_eligible == other.direct_entry_eligible and
                    self.frame_guards == other.frame_guards and
                    self.site_leaves == other.site_leaves and
                    self.int_binary_sites == other.int_binary_sites and
                    self.inline_attr_sites == other.inline_attr_sites and
                    self.despecialized == other.despecialized and
                    self.spliced_sites == other.spliced_sites and
                    self.quiet_sites == other.quiet_sites and
                    self.big_int_sites == other.big_int_sites and
                    self.managed_dict_sites == other.managed_dict_sites and
                    self.reprofilable_sites == other.reprofilable_sites and
                    self.bitop_int_sites == other.bitop_int_sites
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('kind', 'tier', 'qualname', 'typed', 'generic', 'leaves', 'sides', 'has_loop', 'observed', 'held_back', 'settled', 'use_deps', 'direct_entry_eligible', 'frame_guards', 'site_leaves', 'int_binary_sites', 'inline_attr_sites', 'despecialized', 'spliced_sites', 'quiet_sites', 'big_int_sites', 'managed_dict_sites', 'reprofilable_sites', 'bitop_int_sites'))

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
                self.kind,
                self.tier,
                self.qualname,
                self.typed,
                self.generic,
                self.leaves,
                self.sides,
                self.has_loop,
                self.observed,
                self.held_back,
                self.settled,
                self.use_deps,
                self.direct_entry_eligible,
                self.frame_guards,
                self.site_leaves,
                self.int_binary_sites,
                self.inline_attr_sites,
                self.despecialized,
                self.spliced_sites,
                self.quiet_sites,
                self.big_int_sites,
                self.managed_dict_sites,
                self.reprofilable_sites,
                self.bitop_int_sites,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
            tier,
            qualname,
            typed,
            generic,
            leaves,
            sides,
            has_loop,
            observed,
            held_back,
            settled,
            use_deps,
            direct_entry_eligible,
            frame_guards,
            site_leaves,
            int_binary_sites,
            inline_attr_sites,
            despecialized,
            spliced_sites,
            quiet_sites,
            big_int_sites,
            managed_dict_sites,
            reprofilable_sites,
            bitop_int_sites=__paal_dataclass__init__default__bitop_int_sites__,
        ):
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'tier', tier)
            __paal_dataclass__object_setattr__(self, 'qualname', qualname)
            __paal_dataclass__object_setattr__(self, 'typed', typed)
            __paal_dataclass__object_setattr__(self, 'generic', generic)
            __paal_dataclass__object_setattr__(self, 'leaves', leaves)
            __paal_dataclass__object_setattr__(self, 'sides', sides)
            __paal_dataclass__object_setattr__(self, 'has_loop', has_loop)
            __paal_dataclass__object_setattr__(self, 'observed', observed)
            __paal_dataclass__object_setattr__(self, 'held_back', held_back)
            __paal_dataclass__object_setattr__(self, 'settled', settled)
            __paal_dataclass__object_setattr__(self, 'use_deps', use_deps)
            __paal_dataclass__object_setattr__(self, 'direct_entry_eligible', direct_entry_eligible)
            __paal_dataclass__object_setattr__(self, 'frame_guards', frame_guards)
            __paal_dataclass__object_setattr__(self, 'site_leaves', site_leaves)
            __paal_dataclass__object_setattr__(self, 'int_binary_sites', int_binary_sites)
            __paal_dataclass__object_setattr__(self, 'inline_attr_sites', inline_attr_sites)
            __paal_dataclass__object_setattr__(self, 'despecialized', despecialized)
            __paal_dataclass__object_setattr__(self, 'spliced_sites', spliced_sites)
            __paal_dataclass__object_setattr__(self, 'quiet_sites', quiet_sites)
            __paal_dataclass__object_setattr__(self, 'big_int_sites', big_int_sites)
            __paal_dataclass__object_setattr__(self, 'managed_dict_sites', managed_dict_sites)
            __paal_dataclass__object_setattr__(self, 'reprofilable_sites', reprofilable_sites)
            __paal_dataclass__object_setattr__(self, 'bitop_int_sites', bitop_int_sites)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'tier',
                'qualname',
                'typed',
                'generic',
                'leaves',
                'sides',
                'has_loop',
                'observed',
                'held_back',
                'settled',
                'use_deps',
                'direct_entry_eligible',
                'frame_guards',
                'site_leaves',
                'int_binary_sites',
                'inline_attr_sites',
                'despecialized',
                'spliced_sites',
                'quiet_sites',
                'big_int_sites',
                'managed_dict_sites',
                'reprofilable_sites',
                'bitop_int_sites',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"tier={self.tier!r}, "
                f"qualname={self.qualname!r}, "
                f"typed={self.typed!r}, "
                f"generic={self.generic!r}, "
                f"leaves={self.leaves!r}, "
                f"sides={self.sides!r}, "
                f"has_loop={self.has_loop!r}, "
                f"observed={self.observed!r}, "
                f"held_back={self.held_back!r}, "
                f"settled={self.settled!r}, "
                f"use_deps={self.use_deps!r}, "
                f"direct_entry_eligible={self.direct_entry_eligible!r}, "
                f"frame_guards={self.frame_guards!r}, "
                f"site_leaves={self.site_leaves!r}, "
                f"int_binary_sites={self.int_binary_sites!r}, "
                f"inline_attr_sites={self.inline_attr_sites!r}, "
                f"despecialized={self.despecialized!r}, "
                f"spliced_sites={self.spliced_sites!r}, "
                f"quiet_sites={self.quiet_sites!r}, "
                f"big_int_sites={self.big_int_sites!r}, "
                f"managed_dict_sites={self.managed_dict_sites!r}, "
                f"reprofilable_sites={self.reprofilable_sites!r}, "
                f"bitop_int_sites={self.bitop_int_sites!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9c6decb5c78cb3267d4d386bb8ecb042677318cb',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('callable_ref', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,),"
            " (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'ImmutableVectorcallSlot'),
        ('paal.hir.vault.validation', 'ImmutableVectorcallCheck'),
    ),
)
def _process_dataclass__9c6decb5c78cb3267d4d386bb8ecb042677318cb():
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
                    self.callable_ref == other.callable_ref
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('callable_ref',))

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
                self.callable_ref,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            callable_ref,
        ):
            __paal_dataclass__object_setattr__(self, 'callable_ref', callable_ref)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'callable_ref',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"callable_ref={self.callable_ref!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='78b3fb5bf2107c6ec7be67adb958619be8e09b4f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False)"
            ", ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'KeysVersionSlot'),
    ),
)
def _process_dataclass__78b3fb5bf2107c6ec7be67adb958619be8e09b4f():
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
                    self.cls_ref == other.cls_ref and
                    self.attr == other.attr
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls_ref', 'attr'))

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
                self.cls_ref,
                self.attr,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls_ref,
            attr,
        ):
            __paal_dataclass__object_setattr__(self, 'cls_ref', cls_ref)
            __paal_dataclass__object_setattr__(self, 'attr', attr)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls_ref',
                'attr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls_ref={self.cls_ref!r}, "
                f"attr={self.attr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c8005be886df4b5eaccc7775b1c04fd1ba235aaf',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('ref', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('tag_or',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ("
            "'add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'ObjAddrSlot'),
    ),
)
def _process_dataclass__c8005be886df4b5eaccc7775b1c04fd1ba235aaf():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__addend__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__tag_or__ = __paal_dataclass__spec__.fields[2].default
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
                    self.ref == other.ref and
                    self.addend == other.addend and
                    self.tag_or == other.tag_or
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('ref', 'addend', 'tag_or'))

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
                self.ref,
                self.addend,
                self.tag_or,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ref,
            addend=__paal_dataclass__init__default__addend__,
            tag_or=__paal_dataclass__init__default__tag_or__,
        ):
            __paal_dataclass__object_setattr__(self, 'ref', ref)
            __paal_dataclass__object_setattr__(self, 'addend', addend)
            __paal_dataclass__object_setattr__(self, 'tag_or', tag_or)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ref',
                'addend',
                'tag_or',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ref={self.ref!r}, "
                f"addend={self.addend!r}, "
                f"tag_or={self.tag_or!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bd1ace61e8d5b8f6cc1dc2614cdc142032af0e4b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'RawU64Slot'),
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
    installer_sha1='3a67c193b3db566faa0fb6a2cc5192da17c895c5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('record_index', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('field', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), "
            "False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'RecordFieldSlot'),
    ),
)
def _process_dataclass__3a67c193b3db566faa0fb6a2cc5192da17c895c5():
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
                    self.record_index == other.record_index and
                    self.field == other.field
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('record_index', 'field'))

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
                self.record_index,
                self.field,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            record_index,
            field,
        ):
            __paal_dataclass__object_setattr__(self, 'record_index', record_index)
            __paal_dataclass__object_setattr__(self, 'field', field)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'record_index',
                'field',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"record_index={self.record_index!r}, "
                f"field={self.field!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b228c352a316da154b6fedd6e7350e7c76cd3243',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('nfie"
            "lds', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,)"
            ", (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'RecordSpec'),
    ),
)
def _process_dataclass__b228c352a316da154b6fedd6e7350e7c76cd3243():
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
                    self.cls_ref == other.cls_ref and
                    self.kind == other.kind and
                    self.nfields == other.nfields
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls_ref', 'kind', 'nfields'))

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
                self.cls_ref,
                self.kind,
                self.nfields,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls_ref,
            kind,
            nfields,
        ):
            __paal_dataclass__object_setattr__(self, 'cls_ref', cls_ref)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'nfields', nfields)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls_ref',
                'kind',
                'nfields',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls_ref={self.cls_ref!r}, "
                f"kind={self.kind!r}, "
                f"nfields={self.nfields!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='20233881257672154256b1cd0b4c72d980697288',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('arg', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('tag_or', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('a"
            "dd', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'RuntimeAddrSlot'),
    ),
)
def _process_dataclass__20233881257672154256b1cd0b4c72d980697288():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__arg__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__tag_or__ = __paal_dataclass__spec__.fields[2].default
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
                    self.kind == other.kind and
                    self.arg == other.arg and
                    self.tag_or == other.tag_or
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('kind', 'arg', 'tag_or'))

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
                self.kind,
                self.arg,
                self.tag_or,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
            arg=__paal_dataclass__init__default__arg__,
            tag_or=__paal_dataclass__init__default__tag_or__,
        ):
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'arg', arg)
            __paal_dataclass__object_setattr__(self, 'tag_or', tag_or)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'arg',
                'tag_or',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"arg={self.arg!r}, "
                f"tag_or={self.tag_or!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b92f91f3d39a3913a851946ae3f41046a8389a04',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('alloc_index', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fa"
            "lse), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'SiteWordsSlot'),
    ),
)
def _process_dataclass__b92f91f3d39a3913a851946ae3f41046a8389a04():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__addend__ = __paal_dataclass__spec__.fields[1].default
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
                    self.alloc_index == other.alloc_index and
                    self.addend == other.addend
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('alloc_index', 'addend'))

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
                self.alloc_index,
                self.addend,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            alloc_index,
            addend=__paal_dataclass__init__default__addend__,
        ):
            __paal_dataclass__object_setattr__(self, 'alloc_index', alloc_index)
            __paal_dataclass__object_setattr__(self, 'addend', addend)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'alloc_index',
                'addend',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"alloc_index={self.alloc_index!r}, "
                f"addend={self.addend!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fceeea4a49312877259b7625568f7731d8e57074',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('count', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('initial', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False"
            "), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'SiteWordsSpec'),
    ),
)
def _process_dataclass__fceeea4a49312877259b7625568f7731d8e57074():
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
                    self.count == other.count and
                    self.initial == other.initial
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('count', 'initial'))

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
                self.count,
                self.initial,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            count,
            initial,
        ):
            __paal_dataclass__object_setattr__(self, 'count', count)
            __paal_dataclass__object_setattr__(self, 'initial', initial)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'count',
                'initial',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"count={self.count!r}, "
                f"initial={self.initial!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='40f425c8cd0a92abbfe7a2ac118474efb7d1e775',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('table_index', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), "
            "(False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'SubtypeTableSlot'),
    ),
)
def _process_dataclass__40f425c8cd0a92abbfe7a2ac118474efb7d1e775():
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
                    self.table_index == other.table_index
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('table_index',))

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
                self.table_index,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            table_index,
        ):
            __paal_dataclass__object_setattr__(self, 'table_index', table_index)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'table_index',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"table_index={self.table_index!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='68a630b23cc971e8cbb4eddb107608b30404701f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('base_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kin"
            "d', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('member_kind', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('method_ref', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', False), (('mask', True, True, None, True, False, None, "
            "False, None), 'instance', 'missing', False), (('extra_checks', True, True, None, True, False, None, False,"
            " None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'SubtypeTableSpec'),
    ),
)
def _process_dataclass__68a630b23cc971e8cbb4eddb107608b30404701f():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__extra_checks__ = __paal_dataclass__spec__.fields[7].default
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
                    self.base_ref == other.base_ref and
                    self.attr == other.attr and
                    self.kind == other.kind and
                    self.offset == other.offset and
                    self.member_kind == other.member_kind and
                    self.method_ref == other.method_ref and
                    self.mask == other.mask and
                    self.extra_checks == other.extra_checks
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('base_ref', 'attr', 'kind', 'offset', 'member_kind', 'method_ref', 'mask', 'extra_checks'))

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
                self.base_ref,
                self.attr,
                self.kind,
                self.offset,
                self.member_kind,
                self.method_ref,
                self.mask,
                self.extra_checks,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            base_ref,
            attr,
            kind,
            offset,
            member_kind,
            method_ref,
            mask,
            extra_checks=__paal_dataclass__init__default__extra_checks__,
        ):
            __paal_dataclass__object_setattr__(self, 'base_ref', base_ref)
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'offset', offset)
            __paal_dataclass__object_setattr__(self, 'member_kind', member_kind)
            __paal_dataclass__object_setattr__(self, 'method_ref', method_ref)
            __paal_dataclass__object_setattr__(self, 'mask', mask)
            __paal_dataclass__object_setattr__(self, 'extra_checks', extra_checks)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'base_ref',
                'attr',
                'kind',
                'offset',
                'member_kind',
                'method_ref',
                'mask',
                'extra_checks',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"base_ref={self.base_ref!r}, "
                f"attr={self.attr!r}, "
                f"kind={self.kind!r}, "
                f"offset={self.offset!r}, "
                f"member_kind={self.member_kind!r}, "
                f"method_ref={self.method_ref!r}, "
                f"mask={self.mask!r}, "
                f"extra_checks={self.extra_checks!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5137ce76432e7f3a2c3f27c3b5dede4914055f82',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cache_dir', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('read_only', True, True, None, True, False, None, False, None), 'instance', 'value', False), (("
            "'write_only', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('compress'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False), (('single_pass', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False), (('use_profiles', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False), (('include_modules', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False), (('exclude_modules', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'value', False), (('min_compile_seconds', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'value', False), (('epoch', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'value', False), (('use_reloc_worker', True, True, None, True, False, None, False, N"
            "one), 'instance', 'value', False), (('worker_preload_cache', True, True, None, True, False, None, False, N"
            "one), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False,"
            " False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.engine', 'CacheConfig'),
    ),
)
def _process_dataclass__5137ce76432e7f3a2c3f27c3b5dede4914055f82():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__compress__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__epoch__ = __paal_dataclass__spec__.fields[9].default
        __paal_dataclass__init__default__exclude_modules__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__include_modules__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__min_compile_seconds__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default__read_only__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__single_pass__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__use_profiles__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__use_reloc_worker__ = __paal_dataclass__spec__.fields[10].default
        __paal_dataclass__init__default__worker_preload_cache__ = __paal_dataclass__spec__.fields[11].default
        __paal_dataclass__init__default__write_only__ = __paal_dataclass__spec__.fields[2].default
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
                    self.cache_dir == other.cache_dir and
                    self.read_only == other.read_only and
                    self.write_only == other.write_only and
                    self.compress == other.compress and
                    self.single_pass == other.single_pass and
                    self.use_profiles == other.use_profiles and
                    self.include_modules == other.include_modules and
                    self.exclude_modules == other.exclude_modules and
                    self.min_compile_seconds == other.min_compile_seconds and
                    self.epoch == other.epoch and
                    self.use_reloc_worker == other.use_reloc_worker and
                    self.worker_preload_cache == other.worker_preload_cache
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cache_dir', 'read_only', 'write_only', 'compress', 'single_pass', 'use_profiles', 'include_modules', 'exclude_modules', 'min_compile_seconds', 'epoch', 'use_reloc_worker', 'worker_preload_cache'))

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
                self.cache_dir,
                self.read_only,
                self.write_only,
                self.compress,
                self.single_pass,
                self.use_profiles,
                self.include_modules,
                self.exclude_modules,
                self.min_compile_seconds,
                self.epoch,
                self.use_reloc_worker,
                self.worker_preload_cache,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cache_dir,
            read_only=__paal_dataclass__init__default__read_only__,
            write_only=__paal_dataclass__init__default__write_only__,
            compress=__paal_dataclass__init__default__compress__,
            single_pass=__paal_dataclass__init__default__single_pass__,
            use_profiles=__paal_dataclass__init__default__use_profiles__,
            include_modules=__paal_dataclass__init__default__include_modules__,
            exclude_modules=__paal_dataclass__init__default__exclude_modules__,
            min_compile_seconds=__paal_dataclass__init__default__min_compile_seconds__,
            epoch=__paal_dataclass__init__default__epoch__,
            use_reloc_worker=__paal_dataclass__init__default__use_reloc_worker__,
            worker_preload_cache=__paal_dataclass__init__default__worker_preload_cache__,
        ):
            __paal_dataclass__object_setattr__(self, 'cache_dir', cache_dir)
            __paal_dataclass__object_setattr__(self, 'read_only', read_only)
            __paal_dataclass__object_setattr__(self, 'write_only', write_only)
            __paal_dataclass__object_setattr__(self, 'compress', compress)
            __paal_dataclass__object_setattr__(self, 'single_pass', single_pass)
            __paal_dataclass__object_setattr__(self, 'use_profiles', use_profiles)
            __paal_dataclass__object_setattr__(self, 'include_modules', include_modules)
            __paal_dataclass__object_setattr__(self, 'exclude_modules', exclude_modules)
            __paal_dataclass__object_setattr__(self, 'min_compile_seconds', min_compile_seconds)
            __paal_dataclass__object_setattr__(self, 'epoch', epoch)
            __paal_dataclass__object_setattr__(self, 'use_reloc_worker', use_reloc_worker)
            __paal_dataclass__object_setattr__(self, 'worker_preload_cache', worker_preload_cache)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cache_dir',
                'read_only',
                'write_only',
                'compress',
                'single_pass',
                'use_profiles',
                'include_modules',
                'exclude_modules',
                'min_compile_seconds',
                'epoch',
                'use_reloc_worker',
                'worker_preload_cache',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cache_dir={self.cache_dir!r}, "
                f"read_only={self.read_only!r}, "
                f"write_only={self.write_only!r}, "
                f"compress={self.compress!r}, "
                f"single_pass={self.single_pass!r}, "
                f"use_profiles={self.use_profiles!r}, "
                f"include_modules={self.include_modules!r}, "
                f"exclude_modules={self.exclude_modules!r}, "
                f"min_compile_seconds={self.min_compile_seconds!r}, "
                f"epoch={self.epoch!r}, "
                f"use_reloc_worker={self.use_reloc_worker!r}, "
                f"worker_preload_cache={self.worker_preload_cache!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='163236e1421e6a7a855d2012c9bd855a9ae693e4',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('hits', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('misses', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('load_fai"
            "lures', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('saved', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False), (('uncacheable', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False), (('profile_hits', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False), (('profile_saved', True, True, None, True, False, "
            "None, False, None), 'instance', 'value', False), (('preloaded', True, True, None, True, False, None, False"
            ", None), 'instance', 'value', False), (('preload_skipped', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False), (('load_seconds', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'value', False), (('save_seconds', True, True, None, True, False, None, False, None), 'instance', "
            "'value', False), (('uncacheable_reasons', True, True, None, True, False, None, False, None), 'instance', '"
            "factory', False), (('load_failure_reasons', True, True, None, True, False, None, False, None), 'instance',"
            " 'factory', False)), False), ((False,), (), ('set_none', False), (False, False), ((), (), False, False), ("
            "), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.engine', 'CacheStats'),
    ),
)
def _process_dataclass__163236e1421e6a7a855d2012c9bd855a9ae693e4():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__hits__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__load_failures__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__load_seconds__ = __paal_dataclass__spec__.fields[9].default
        __paal_dataclass__init__default__misses__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__preload_skipped__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default__preloaded__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__profile_hits__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__profile_saved__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__save_seconds__ = __paal_dataclass__spec__.fields[10].default
        __paal_dataclass__init__default__saved__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__uncacheable__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__factory__load_failure_reasons__ = __paal_dataclass__spec__.fields[12].default_factory
        __paal_dataclass__init__factory__uncacheable_reasons__ = __paal_dataclass__spec__.fields[11].default_factory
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
                    self.hits == other.hits and
                    self.misses == other.misses and
                    self.load_failures == other.load_failures and
                    self.saved == other.saved and
                    self.uncacheable == other.uncacheable and
                    self.profile_hits == other.profile_hits and
                    self.profile_saved == other.profile_saved and
                    self.preloaded == other.preloaded and
                    self.preload_skipped == other.preload_skipped and
                    self.load_seconds == other.load_seconds and
                    self.save_seconds == other.save_seconds and
                    self.uncacheable_reasons == other.uncacheable_reasons and
                    self.load_failure_reasons == other.load_failure_reasons
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            hits=__paal_dataclass__init__default__hits__,
            misses=__paal_dataclass__init__default__misses__,
            load_failures=__paal_dataclass__init__default__load_failures__,
            saved=__paal_dataclass__init__default__saved__,
            uncacheable=__paal_dataclass__init__default__uncacheable__,
            profile_hits=__paal_dataclass__init__default__profile_hits__,
            profile_saved=__paal_dataclass__init__default__profile_saved__,
            preloaded=__paal_dataclass__init__default__preloaded__,
            preload_skipped=__paal_dataclass__init__default__preload_skipped__,
            load_seconds=__paal_dataclass__init__default__load_seconds__,
            save_seconds=__paal_dataclass__init__default__save_seconds__,
            uncacheable_reasons=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            load_failure_reasons=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            self.hits = hits
            self.misses = misses
            self.load_failures = load_failures
            self.saved = saved
            self.uncacheable = uncacheable
            self.profile_hits = profile_hits
            self.profile_saved = profile_saved
            self.preloaded = preloaded
            self.preload_skipped = preload_skipped
            self.load_seconds = load_seconds
            self.save_seconds = save_seconds
            self.uncacheable_reasons = __paal_dataclass__init__factory__uncacheable_reasons__() if uncacheable_reasons is __paal_dataclass__HAS_DEFAULT_FACTORY__ else uncacheable_reasons
            self.load_failure_reasons = __paal_dataclass__init__factory__load_failure_reasons__() if load_failure_reasons is __paal_dataclass__HAS_DEFAULT_FACTORY__ else load_failure_reasons

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'hits',
                'misses',
                'load_failures',
                'saved',
                'uncacheable',
                'profile_hits',
                'profile_saved',
                'preloaded',
                'preload_skipped',
                'load_seconds',
                'save_seconds',
                'uncacheable_reasons',
                'load_failure_reasons',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"hits={self.hits!r}, "
                f"misses={self.misses!r}, "
                f"load_failures={self.load_failures!r}, "
                f"saved={self.saved!r}, "
                f"uncacheable={self.uncacheable!r}, "
                f"profile_hits={self.profile_hits!r}, "
                f"profile_saved={self.profile_saved!r}, "
                f"preloaded={self.preloaded!r}, "
                f"preload_skipped={self.preload_skipped!r}, "
                f"load_seconds={self.load_seconds!r}, "
                f"save_seconds={self.save_seconds!r}, "
                f"uncacheable_reasons={self.uncacheable_reasons!r}, "
                f"load_failure_reasons={self.load_failure_reasons!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e13cd52884fb82b8aa4656c824f495dd12b138c6',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('cur', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('pins_by_id', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('t"
            "ype_by_version', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), "
            "((False,), (), ('set_none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.flowtypes', 'FlowTypeCtx'),
    ),
)
def _process_dataclass__e13cd52884fb82b8aa4656c824f495dd12b138c6():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__type_by_version__ = __paal_dataclass__spec__.fields[2].default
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
                    self.cur == other.cur and
                    self.pins_by_id == other.pins_by_id and
                    self.type_by_version == other.type_by_version
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            cur,
            pins_by_id,
            type_by_version=__paal_dataclass__init__default__type_by_version__,
        ):
            self.cur = cur
            self.pins_by_id = pins_by_id
            self.type_by_version = type_by_version

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cur',
                'pins_by_id',
                'type_by_version',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cur={self.cur!r}, "
                f"pins_by_id={self.pins_by_id!r}, "
                f"type_by_version={self.type_by_version!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0bb7c06352859affd5a20fef178fc09e05ab848d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('arch', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('entry_m"
            "ode', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('direct_entries'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('observed', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('watched_dicts', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False"
            "), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.keys', 'VariantSpec'),
    ),
)
def _process_dataclass__0bb7c06352859affd5a20fef178fc09e05ab848d():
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
                    self.arch == other.arch and
                    self.kind == other.kind and
                    self.entry_mode == other.entry_mode and
                    self.direct_entries == other.direct_entries and
                    self.observed == other.observed and
                    self.watched_dicts == other.watched_dicts
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('arch', 'kind', 'entry_mode', 'direct_entries', 'observed', 'watched_dicts'))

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
                self.arch,
                self.kind,
                self.entry_mode,
                self.direct_entries,
                self.observed,
                self.watched_dicts,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            arch,
            kind,
            entry_mode,
            direct_entries,
            observed,
            watched_dicts,
        ):
            __paal_dataclass__object_setattr__(self, 'arch', arch)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'entry_mode', entry_mode)
            __paal_dataclass__object_setattr__(self, 'direct_entries', direct_entries)
            __paal_dataclass__object_setattr__(self, 'observed', observed)
            __paal_dataclass__object_setattr__(self, 'watched_dicts', watched_dicts)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'arch',
                'kind',
                'entry_mode',
                'direct_entries',
                'observed',
                'watched_dicts',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"arch={self.arch!r}, "
                f"kind={self.kind!r}, "
                f"entry_mode={self.entry_mode!r}, "
                f"direct_entries={self.direct_entries!r}, "
                f"observed={self.observed!r}, "
                f"watched_dicts={self.watched_dicts!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='556db78d6c1e1dabb304dbefedf276d9e258ebfc',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('mem', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('metadata', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('art"
            "ifact', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False"
            ",), (), ('set_none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.loader', 'LoadedCode'),
    ),
)
def _process_dataclass__556db78d6c1e1dabb304dbefedf276d9e258ebfc():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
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
                    self.mem == other.mem and
                    self.metadata == other.metadata and
                    self.artifact == other.artifact
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            mem,
            metadata,
            artifact,
        ):
            self.mem = mem
            self.metadata = metadata
            self.artifact = artifact

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mem',
                'metadata',
                'artifact',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"mem={self.mem!r}, "
                f"metadata={self.metadata!r}, "
                f"artifact={self.artifact!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ac8238c385333930f20287b32dd40443dac84828',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('slot', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('is_u32"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.mirrewrite', 'RelocConst'),
    ),
)
def _process_dataclass__ac8238c385333930f20287b32dd40443dac84828():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__is_u32__ = __paal_dataclass__spec__.fields[2].default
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
                    self.value == other.value and
                    self.slot == other.slot and
                    self.is_u32 == other.is_u32
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('value', 'slot', 'is_u32'))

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
                self.slot,
                self.is_u32,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            slot,
            is_u32=__paal_dataclass__init__default__is_u32__,
        ):
            __paal_dataclass__object_setattr__(self, 'value', value)
            __paal_dataclass__object_setattr__(self, 'slot', slot)
            __paal_dataclass__object_setattr__(self, 'is_u32', is_u32)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'slot',
                'is_u32',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"slot={self.slot!r}, "
                f"is_u32={self.is_u32!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8ebe017908c374d53e31b01f4f026051467d92f7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ",), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,),"
            " (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.mirrewrite', '_PatchSym'),
    ),
)
def _process_dataclass__8ebe017908c374d53e31b01f4f026051467d92f7():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__name__ = __paal_dataclass__spec__.fields[0].default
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
                    self.name == other.name
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name',))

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
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name=__paal_dataclass__init__default__name__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f75c56bfa89e53667693d00712922a72eabd5284',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cell', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'CellContentsRef'),
    ),
)
def _process_dataclass__f75c56bfa89e53667693d00712922a72eabd5284():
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
                    self.cell == other.cell
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cell',))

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
                self.cell,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cell,
        ):
            __paal_dataclass__object_setattr__(self, 'cell', cell)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cell',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cell={self.cell!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='88580f2def7b345e1abacbde278e73bb7c84e7de',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'CodeConstRef'),
    ),
)
def _process_dataclass__88580f2def7b345e1abacbde278e73bb7c84e7de():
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
                    self.path == other.path
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('path',))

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
                self.path,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            path,
        ):
            __paal_dataclass__object_setattr__(self, 'path', path)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cde654f9126d614be7572b76205fecff521b6f78',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('index', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'CodeNameRef'),
    ),
)
def _process_dataclass__cde654f9126d614be7572b76205fecff521b6f78():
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
                    self.index == other.index
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('index',))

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
                self.index,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            index,
        ):
            __paal_dataclass__object_setattr__(self, 'index', index)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"index={self.index!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='34006e166ae7a2f0301f5c9245a42f4ba2cb1015',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('owner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('key', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ("
            "(False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'DictItemRef'),
    ),
)
def _process_dataclass__34006e166ae7a2f0301f5c9245a42f4ba2cb1015():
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
                    self.owner == other.owner and
                    self.key == other.key
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('owner', 'key'))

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
                self.owner,
                self.key,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            owner,
            key,
        ):
            __paal_dataclass__object_setattr__(self, 'owner', owner)
            __paal_dataclass__object_setattr__(self, 'key', key)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'owner',
                'key',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"owner={self.owner!r}, "
                f"key={self.key!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2e8ac9c75a6294f033bbf4c65925832f185f56e0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('func', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('index', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'FuncClosureCellRef'),
    ),
)
def _process_dataclass__2e8ac9c75a6294f033bbf4c65925832f185f56e0():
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
                    self.func == other.func and
                    self.index == other.index
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('func', 'index'))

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
                self.func,
                self.index,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func,
            index,
        ):
            __paal_dataclass__object_setattr__(self, 'func', func)
            __paal_dataclass__object_setattr__(self, 'index', index)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'func',
                'index',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func={self.func!r}, "
                f"index={self.index!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='727474a12af1ebae2f2341eebc7f64936f1360fa',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('func', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('expected_digest', True, True, None, True, False, None, False, None), 'instance', 'value', False)), "
            "False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'FuncCodeRef'),
    ),
)
def _process_dataclass__727474a12af1ebae2f2341eebc7f64936f1360fa():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__expected_digest__ = __paal_dataclass__spec__.fields[1].default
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
                    self.func == other.func and
                    self.expected_digest == other.expected_digest
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('func', 'expected_digest'))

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
                self.func,
                self.expected_digest,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func,
            expected_digest=__paal_dataclass__init__default__expected_digest__,
        ):
            __paal_dataclass__object_setattr__(self, 'func', func)
            __paal_dataclass__object_setattr__(self, 'expected_digest', expected_digest)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'func',
                'expected_digest',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func={self.func!r}, "
                f"expected_digest={self.expected_digest!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='db187a05ba8dc3c0e2de1e729f39e545718a0529',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('func', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'FuncDefaultsRef'),
        ('paal.hir.vault.refs', 'FuncKwDefaultsRef'),
    ),
)
def _process_dataclass__db187a05ba8dc3c0e2de1e729f39e545718a0529():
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
                    self.func == other.func
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('func',))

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
                self.func,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func,
        ):
            __paal_dataclass__object_setattr__(self, 'func', func)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'func',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func={self.func!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='110b22fe9e6aa8885dff2fdcbec2d3fcb923dd2e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('owner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'InstanceSlotAttrRef'),
    ),
)
def _process_dataclass__110b22fe9e6aa8885dff2fdcbec2d3fcb923dd2e():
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
                    self.owner == other.owner and
                    self.attr == other.attr
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('owner', 'attr'))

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
                self.owner,
                self.attr,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            owner,
            attr,
        ):
            __paal_dataclass__object_setattr__(self, 'owner', owner)
            __paal_dataclass__object_setattr__(self, 'attr', attr)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'owner',
                'attr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"owner={self.owner!r}, "
                f"attr={self.attr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1c90e33205f649deab1ac9b6942a04695d277314',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('module', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False),"
            " ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'ModuleAttrRef'),
    ),
)
def _process_dataclass__1c90e33205f649deab1ac9b6942a04695d277314():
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
                    self.module == other.module and
                    self.name == other.name
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('module', 'name'))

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
                self.module,
                self.name,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            module,
            name,
        ):
            __paal_dataclass__object_setattr__(self, 'module', module)
            __paal_dataclass__object_setattr__(self, 'name', name)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'module',
                'name',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"module={self.module!r}, "
                f"name={self.name!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0f810d37c49c9e1eb87cc6ee0e181f42b2e339e7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('module', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'ModuleDictRef'),
        ('paal.hir.vault.refs', 'ModuleRef'),
    ),
)
def _process_dataclass__0f810d37c49c9e1eb87cc6ee0e181f42b2e339e7():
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
                    self.module == other.module
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('module',))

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
                self.module,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            module,
        ):
            __paal_dataclass__object_setattr__(self, 'module', module)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'module',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"module={self.module!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1fa00eac25eb25df3545b6cdbb0d1d98598aadcd',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('inner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'ObjTypeRef'),
    ),
)
def _process_dataclass__1fa00eac25eb25df3545b6cdbb0d1d98598aadcd():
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
                    self.inner == other.inner
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('inner',))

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
                self.inner,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            inner,
        ):
            __paal_dataclass__object_setattr__(self, 'inner', inner)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'inner',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"inner={self.inner!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='99404bc88d6b0dbf34da2010283c297975334c15',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('from_builtins', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fa"
            "lse), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'OwnGlobalAttrRef'),
    ),
)
def _process_dataclass__99404bc88d6b0dbf34da2010283c297975334c15():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__from_builtins__ = __paal_dataclass__spec__.fields[1].default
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
                    self.from_builtins == other.from_builtins
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'from_builtins'))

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
                self.from_builtins,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            from_builtins=__paal_dataclass__init__default__from_builtins__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'from_builtins', from_builtins)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'from_builtins',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"from_builtins={self.from_builtins!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='466e2778ce17eaf611236a1b9e155bb232d3ca8a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('data', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ("
            "(False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'PrimitiveRef'),
    ),
)
def _process_dataclass__466e2778ce17eaf611236a1b9e155bb232d3ca8a():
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
                    self.kind == other.kind and
                    self.data == other.data
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('kind', 'data'))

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
                self.kind,
                self.data,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
            data,
        ):
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'data', data)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'data',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"data={self.data!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='080bccf61025d9328bce3e4c301592270d6cd233',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('module', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('qualname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('u"
            "nwrap', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,)"
            ", (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'QualnameRef'),
    ),
)
def _process_dataclass__080bccf61025d9328bce3e4c301592270d6cd233():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__unwrap__ = __paal_dataclass__spec__.fields[2].default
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
                    self.module == other.module and
                    self.qualname == other.qualname and
                    self.unwrap == other.unwrap
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('module', 'qualname', 'unwrap'))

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
                self.module,
                self.qualname,
                self.unwrap,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            module,
            qualname,
            unwrap=__paal_dataclass__init__default__unwrap__,
        ):
            __paal_dataclass__object_setattr__(self, 'module', module)
            __paal_dataclass__object_setattr__(self, 'qualname', qualname)
            __paal_dataclass__object_setattr__(self, 'unwrap', unwrap)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'module',
                'qualname',
                'unwrap',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"module={self.module!r}, "
                f"qualname={self.qualname!r}, "
                f"unwrap={self.unwrap!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9925f22985ae48d7f0314af292c9f1a7243a6342',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('code', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('own_globals', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('o"
            "wn_builtins', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('cache', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'factory', False)), False), ((False,), (), ("
            "'set_none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'ResolveContext'),
    ),
)
def _process_dataclass__9925f22985ae48d7f0314af292c9f1a7243a6342():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__own_builtins__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__own_globals__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__cache__ = __paal_dataclass__spec__.fields[3].default_factory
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
                    self.code == other.code and
                    self.own_globals == other.own_globals and
                    self.own_builtins == other.own_builtins and
                    self.cache == other.cache
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            code,
            own_globals=__paal_dataclass__init__default__own_globals__,
            own_builtins=__paal_dataclass__init__default__own_builtins__,
            cache=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            self.code = code
            self.own_globals = own_globals
            self.own_builtins = own_builtins
            self.cache = __paal_dataclass__init__factory__cache__() if cache is __paal_dataclass__HAS_DEFAULT_FACTORY__ else cache

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'code',
                'own_globals',
                'own_builtins',
                'cache',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"code={self.code!r}, "
                f"own_globals={self.own_globals!r}, "
                f"own_builtins={self.own_builtins!r}, "
                f"cache={self.cache!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dcd9346ff63701771925f29295907fd07b7cd6fe',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'SingletonRef'),
    ),
)
def _process_dataclass__dcd9346ff63701771925f29295907fd07b7cd6fe():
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
                    self.name == other.name
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name',))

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
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='643bf97629efb60bb282435110eb771ff351fc56',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('owner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('index', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False),"
            " ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'TupleItemRef'),
    ),
)
def _process_dataclass__643bf97629efb60bb282435110eb771ff351fc56():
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
                    self.owner == other.owner and
                    self.index == other.index
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('owner', 'index'))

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
                self.owner,
                self.index,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            owner,
            index,
        ):
            __paal_dataclass__object_setattr__(self, 'owner', owner)
            __paal_dataclass__object_setattr__(self, 'index', index)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'owner',
                'index',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"owner={self.owner!r}, "
                f"index={self.index!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='77541ed1590b937822f4b63ef92b92da9cf6e165',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('owner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('unwrap"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'TypeAttrRef'),
    ),
)
def _process_dataclass__77541ed1590b937822f4b63ef92b92da9cf6e165():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__unwrap__ = __paal_dataclass__spec__.fields[2].default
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
                    self.owner == other.owner and
                    self.attr == other.attr and
                    self.unwrap == other.unwrap
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('owner', 'attr', 'unwrap'))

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
                self.owner,
                self.attr,
                self.unwrap,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            owner,
            attr,
            unwrap=__paal_dataclass__init__default__unwrap__,
        ):
            __paal_dataclass__object_setattr__(self, 'owner', owner)
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'unwrap', unwrap)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'owner',
                'attr',
                'unwrap',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"owner={self.owner!r}, "
                f"attr={self.attr!r}, "
                f"unwrap={self.unwrap!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a79216bf16d37b0af4545433e67d4a58e923489e',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('sym', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('addr_map', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('val"
            "idations', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('records', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('record_by_op', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('op_version_slots', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('op_extra_imms', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('pin_refs', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', False), (('watch_dicts_refs', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', False), (('obj_by_id', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'missing', False)), False), ((False,), (), ('set_none', False), (False, False"
            "), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.reloccommon', '_Analysis'),
    ),
)
def _process_dataclass__a79216bf16d37b0af4545433e67d4a58e923489e():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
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
                    self.sym == other.sym and
                    self.addr_map == other.addr_map and
                    self.validations == other.validations and
                    self.records == other.records and
                    self.record_by_op == other.record_by_op and
                    self.op_version_slots == other.op_version_slots and
                    self.op_extra_imms == other.op_extra_imms and
                    self.pin_refs == other.pin_refs and
                    self.watch_dicts_refs == other.watch_dicts_refs and
                    self.obj_by_id == other.obj_by_id
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            sym,
            addr_map,
            validations,
            records,
            record_by_op,
            op_version_slots,
            op_extra_imms,
            pin_refs,
            watch_dicts_refs,
            obj_by_id,
        ):
            self.sym = sym
            self.addr_map = addr_map
            self.validations = validations
            self.records = records
            self.record_by_op = record_by_op
            self.op_version_slots = op_version_slots
            self.op_extra_imms = op_extra_imms
            self.pin_refs = pin_refs
            self.watch_dicts_refs = watch_dicts_refs
            self.obj_by_id = obj_by_id

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'sym',
                'addr_map',
                'validations',
                'records',
                'record_by_op',
                'op_version_slots',
                'op_extra_imms',
                'pin_refs',
                'watch_dicts_refs',
                'obj_by_id',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"sym={self.sym!r}, "
                f"addr_map={self.addr_map!r}, "
                f"validations={self.validations!r}, "
                f"records={self.records!r}, "
                f"record_by_op={self.record_by_op!r}, "
                f"op_version_slots={self.op_version_slots!r}, "
                f"op_extra_imms={self.op_extra_imms!r}, "
                f"pin_refs={self.pin_refs!r}, "
                f"watch_dicts_refs={self.watch_dicts_refs!r}, "
                f"obj_by_id={self.obj_by_id!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4b96eed619d8adc3cceb451920de8149e19557b5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('ctx', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('helpers', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('site_"
            "word_addrs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('subtype_"
            "table_addrs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('body_ce"
            "lls', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('deps', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('live_records', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('extra_pins', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False), (('deopt_table_addr', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, Fa"
            "lse), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.slotrules', 'SlotResolveCtx'),
    ),
)
def _process_dataclass__4b96eed619d8adc3cceb451920de8149e19557b5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__deopt_table_addr__ = __paal_dataclass__spec__.fields[8].default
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
                    self.ctx == other.ctx and
                    self.helpers == other.helpers and
                    self.site_word_addrs == other.site_word_addrs and
                    self.subtype_table_addrs == other.subtype_table_addrs and
                    self.body_cells == other.body_cells and
                    self.deps == other.deps and
                    self.live_records == other.live_records and
                    self.extra_pins == other.extra_pins and
                    self.deopt_table_addr == other.deopt_table_addr
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('ctx', 'helpers', 'site_word_addrs', 'subtype_table_addrs', 'body_cells', 'deps', 'live_records', 'extra_pins', 'deopt_table_addr'))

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
                self.ctx,
                self.helpers,
                self.site_word_addrs,
                self.subtype_table_addrs,
                self.body_cells,
                self.deps,
                self.live_records,
                self.extra_pins,
                self.deopt_table_addr,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ctx,
            helpers,
            site_word_addrs,
            subtype_table_addrs,
            body_cells,
            deps,
            live_records,
            extra_pins,
            deopt_table_addr=__paal_dataclass__init__default__deopt_table_addr__,
        ):
            __paal_dataclass__object_setattr__(self, 'ctx', ctx)
            __paal_dataclass__object_setattr__(self, 'helpers', helpers)
            __paal_dataclass__object_setattr__(self, 'site_word_addrs', site_word_addrs)
            __paal_dataclass__object_setattr__(self, 'subtype_table_addrs', subtype_table_addrs)
            __paal_dataclass__object_setattr__(self, 'body_cells', body_cells)
            __paal_dataclass__object_setattr__(self, 'deps', deps)
            __paal_dataclass__object_setattr__(self, 'live_records', live_records)
            __paal_dataclass__object_setattr__(self, 'extra_pins', extra_pins)
            __paal_dataclass__object_setattr__(self, 'deopt_table_addr', deopt_table_addr)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ctx',
                'helpers',
                'site_word_addrs',
                'subtype_table_addrs',
                'body_cells',
                'deps',
                'live_records',
                'extra_pins',
                'deopt_table_addr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ctx={self.ctx!r}, "
                f"helpers={self.helpers!r}, "
                f"site_word_addrs={self.site_word_addrs!r}, "
                f"subtype_table_addrs={self.subtype_table_addrs!r}, "
                f"body_cells={self.body_cells!r}, "
                f"deps={self.deps!r}, "
                f"live_records={self.live_records!r}, "
                f"extra_pins={self.extra_pins!r}, "
                f"deopt_table_addr={self.deopt_table_addr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f0cdd9fbfcd2e77d4ef8abc61b909c3c02800a2e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('epoch', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('arch', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('code_e"
            "xtra_index', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('parts', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), "
            "('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.stubs_cache', 'CachedStubBundle'),
    ),
)
def _process_dataclass__f0cdd9fbfcd2e77d4ef8abc61b909c3c02800a2e():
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
                    self.epoch == other.epoch and
                    self.arch == other.arch and
                    self.code_extra_index == other.code_extra_index and
                    self.parts == other.parts
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('epoch', 'arch', 'code_extra_index', 'parts'))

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
                self.epoch,
                self.arch,
                self.code_extra_index,
                self.parts,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            epoch,
            arch,
            code_extra_index,
            parts,
        ):
            __paal_dataclass__object_setattr__(self, 'epoch', epoch)
            __paal_dataclass__object_setattr__(self, 'arch', arch)
            __paal_dataclass__object_setattr__(self, 'code_extra_index', code_extra_index)
            __paal_dataclass__object_setattr__(self, 'parts', parts)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'epoch',
                'arch',
                'code_extra_index',
                'parts',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"epoch={self.epoch!r}, "
                f"arch={self.arch!r}, "
                f"code_extra_index={self.code_extra_index!r}, "
                f"parts={self.parts!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7d6437f230b878fa68388d4b83e785a35e1d3f7f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('text', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('pt_offs"
            "et', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('patch_slots', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('arm64_relocs', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', "
            "False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.stubs_cache', 'CachedStubPart'),
    ),
)
def _process_dataclass__7d6437f230b878fa68388d4b83e785a35e1d3f7f():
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
                    self.text == other.text and
                    self.pt_offset == other.pt_offset and
                    self.patch_slots == other.patch_slots and
                    self.arm64_relocs == other.arm64_relocs
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'text', 'pt_offset', 'patch_slots', 'arm64_relocs'))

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
                self.text,
                self.pt_offset,
                self.patch_slots,
                self.arm64_relocs,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            text,
            pt_offset,
            patch_slots,
            arm64_relocs,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'text', text)
            __paal_dataclass__object_setattr__(self, 'pt_offset', pt_offset)
            __paal_dataclass__object_setattr__(self, 'patch_slots', patch_slots)
            __paal_dataclass__object_setattr__(self, 'arm64_relocs', arm64_relocs)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'text',
                'pt_offset',
                'patch_slots',
                'arm64_relocs',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"text={self.text!r}, "
                f"pt_offset={self.pt_offset!r}, "
                f"patch_slots={self.patch_slots!r}, "
                f"arm64_relocs={self.arm64_relocs!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8cf121f9761dc0b2285062eca4e479101f19ef25',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('callable_ref', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('flags', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('is_method', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('has_cls"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ("
            "), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'CTargetCheck'),
    ),
)
def _process_dataclass__8cf121f9761dc0b2285062eca4e479101f19ef25():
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
                    self.callable_ref == other.callable_ref and
                    self.flags == other.flags and
                    self.is_method == other.is_method and
                    self.has_cls == other.has_cls
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('callable_ref', 'flags', 'is_method', 'has_cls'))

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
                self.callable_ref,
                self.flags,
                self.is_method,
                self.has_cls,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            callable_ref,
            flags,
            is_method,
            has_cls,
        ):
            __paal_dataclass__object_setattr__(self, 'callable_ref', callable_ref)
            __paal_dataclass__object_setattr__(self, 'flags', flags)
            __paal_dataclass__object_setattr__(self, 'is_method', is_method)
            __paal_dataclass__object_setattr__(self, 'has_cls', has_cls)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'callable_ref',
                'flags',
                'is_method',
                'has_cls',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"callable_ref={self.callable_ref!r}, "
                f"flags={self.flags!r}, "
                f"is_method={self.is_method!r}, "
                f"has_cls={self.has_cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9171a6e5dbf01badf471e1d629a14cc144356ce0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cell', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('expected', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False"
            "), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'CellValueCheck'),
    ),
)
def _process_dataclass__9171a6e5dbf01badf471e1d629a14cc144356ce0():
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
                    self.cell == other.cell and
                    self.expected == other.expected
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cell', 'expected'))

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
                self.cell,
                self.expected,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cell,
            expected,
        ):
            __paal_dataclass__object_setattr__(self, 'cell', cell)
            __paal_dataclass__object_setattr__(self, 'expected', expected)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cell',
                'expected',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cell={self.cell!r}, "
                f"expected={self.expected!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0955792e52500711ac5295778b83a26fe6ce95f3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('via_obje"
            "ct_delattr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('valid_offset', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add"
            "', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'DeletePlanCheck'),
    ),
)
def _process_dataclass__0955792e52500711ac5295778b83a26fe6ce95f3():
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
                    self.attr == other.attr and
                    self.via_object_delattr == other.via_object_delattr and
                    self.offset == other.offset and
                    self.valid_offset == other.valid_offset
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'attr', 'via_object_delattr', 'offset', 'valid_offset'))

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
                self.attr,
                self.via_object_delattr,
                self.offset,
                self.valid_offset,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
            via_object_delattr,
            offset,
            valid_offset,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'via_object_delattr', via_object_delattr)
            __paal_dataclass__object_setattr__(self, 'offset', offset)
            __paal_dataclass__object_setattr__(self, 'valid_offset', valid_offset)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'attr',
                'via_object_delattr',
                'offset',
                'valid_offset',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"attr={self.attr!r}, "
                f"via_object_delattr={self.via_object_delattr!r}, "
                f"offset={self.offset!r}, "
                f"valid_offset={self.valid_offset!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1eada673601e08736d2e304c19eeaa04698672bc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('plan_kin"
            "d', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('valid_offset', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('tuple_index', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('has_default', True, True, None, True, False,"
            " None, False, None), 'instance', 'value', False), (('default', True, True, None, True, False, None, False,"
            " None), 'instance', 'value', False), (('member_kind', True, True, None, True, False, None, False, None), '"
            "instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False, False)"
            ", (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'FieldPlanCheck'),
    ),
)
def _process_dataclass__1eada673601e08736d2e304c19eeaa04698672bc():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__default__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__has_default__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__member_kind__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default__tuple_index__ = __paal_dataclass__spec__.fields[5].default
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
                    self.attr == other.attr and
                    self.plan_kind == other.plan_kind and
                    self.offset == other.offset and
                    self.valid_offset == other.valid_offset and
                    self.tuple_index == other.tuple_index and
                    self.has_default == other.has_default and
                    self.default == other.default and
                    self.member_kind == other.member_kind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'attr', 'plan_kind', 'offset', 'valid_offset', 'tuple_index', 'has_default', 'default', 'member_kind'))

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
                self.attr,
                self.plan_kind,
                self.offset,
                self.valid_offset,
                self.tuple_index,
                self.has_default,
                self.default,
                self.member_kind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
            plan_kind,
            offset,
            valid_offset,
            tuple_index=__paal_dataclass__init__default__tuple_index__,
            has_default=__paal_dataclass__init__default__has_default__,
            default=__paal_dataclass__init__default__default__,
            member_kind=__paal_dataclass__init__default__member_kind__,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'plan_kind', plan_kind)
            __paal_dataclass__object_setattr__(self, 'offset', offset)
            __paal_dataclass__object_setattr__(self, 'valid_offset', valid_offset)
            __paal_dataclass__object_setattr__(self, 'tuple_index', tuple_index)
            __paal_dataclass__object_setattr__(self, 'has_default', has_default)
            __paal_dataclass__object_setattr__(self, 'default', default)
            __paal_dataclass__object_setattr__(self, 'member_kind', member_kind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'attr',
                'plan_kind',
                'offset',
                'valid_offset',
                'tuple_index',
                'has_default',
                'default',
                'member_kind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"attr={self.attr!r}, "
                f"plan_kind={self.plan_kind!r}, "
                f"offset={self.offset!r}, "
                f"valid_offset={self.valid_offset!r}, "
                f"tuple_index={self.tuple_index!r}, "
                f"has_default={self.has_default!r}, "
                f"default={self.default!r}, "
                f"member_kind={self.member_kind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='864abe5ade293ff1239e02ff5b4349e1d5a34741',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('func', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('expected_digest', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('has_defaults', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('de"
            "faults', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('has_kwdefaul"
            "ts', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kwdefaults', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('own', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('require_version', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'FuncCheck'),
    ),
)
def _process_dataclass__864abe5ade293ff1239e02ff5b4349e1d5a34741():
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
                    self.func == other.func and
                    self.expected_digest == other.expected_digest and
                    self.has_defaults == other.has_defaults and
                    self.defaults == other.defaults and
                    self.has_kwdefaults == other.has_kwdefaults and
                    self.kwdefaults == other.kwdefaults and
                    self.own == other.own and
                    self.require_version == other.require_version
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('func', 'expected_digest', 'has_defaults', 'defaults', 'has_kwdefaults', 'kwdefaults', 'own', 'require_version'))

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
                self.func,
                self.expected_digest,
                self.has_defaults,
                self.defaults,
                self.has_kwdefaults,
                self.kwdefaults,
                self.own,
                self.require_version,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func,
            expected_digest,
            has_defaults,
            defaults,
            has_kwdefaults,
            kwdefaults,
            own,
            require_version,
        ):
            __paal_dataclass__object_setattr__(self, 'func', func)
            __paal_dataclass__object_setattr__(self, 'expected_digest', expected_digest)
            __paal_dataclass__object_setattr__(self, 'has_defaults', has_defaults)
            __paal_dataclass__object_setattr__(self, 'defaults', defaults)
            __paal_dataclass__object_setattr__(self, 'has_kwdefaults', has_kwdefaults)
            __paal_dataclass__object_setattr__(self, 'kwdefaults', kwdefaults)
            __paal_dataclass__object_setattr__(self, 'own', own)
            __paal_dataclass__object_setattr__(self, 'require_version', require_version)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'func',
                'expected_digest',
                'has_defaults',
                'defaults',
                'has_kwdefaults',
                'kwdefaults',
                'own',
                'require_version',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func={self.func!r}, "
                f"expected_digest={self.expected_digest!r}, "
                f"has_defaults={self.has_defaults!r}, "
                f"defaults={self.defaults!r}, "
                f"has_kwdefaults={self.has_kwdefaults!r}, "
                f"kwdefaults={self.kwdefaults!r}, "
                f"own={self.own!r}, "
                f"require_version={self.require_version!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='eab7fe42b40e57ffab5dfea2f27852e1e74bc9cc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'GetSetCheck'),
    ),
)
def _process_dataclass__eab7fe42b40e57ffab5dfea2f27852e1e74bc9cc():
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
                    self.attr == other.attr
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'attr'))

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
                self.attr,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'attr', attr)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'attr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"attr={self.attr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a0a0b104d618a03b76ef3556843cd421ed70f576',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('globals_dict', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('builtins_dict', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('expe"
            "cted', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,"
            "), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'GlobalValueCheck'),
    ),
)
def _process_dataclass__a0a0b104d618a03b76ef3556843cd421ed70f576():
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
                    self.globals_dict == other.globals_dict and
                    self.builtins_dict == other.builtins_dict and
                    self.name == other.name and
                    self.expected == other.expected
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('globals_dict', 'builtins_dict', 'name', 'expected'))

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
                self.globals_dict,
                self.builtins_dict,
                self.name,
                self.expected,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            globals_dict,
            builtins_dict,
            name,
            expected,
        ):
            __paal_dataclass__object_setattr__(self, 'globals_dict', globals_dict)
            __paal_dataclass__object_setattr__(self, 'builtins_dict', builtins_dict)
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'expected', expected)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'globals_dict',
                'builtins_dict',
                'name',
                'expected',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"globals_dict={self.globals_dict!r}, "
                f"builtins_dict={self.builtins_dict!r}, "
                f"name={self.name!r}, "
                f"expected={self.expected!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='df11b4cc6d69f5d4c3c654b4611e367bb8c6e6ed',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('obj', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,)"
            ", (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'ImmortalCheck'),
    ),
)
def _process_dataclass__df11b4cc6d69f5d4c3c654b4611e367bb8c6e6ed():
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
                    self.obj == other.obj
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('obj',))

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
                self.obj,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            obj,
        ):
            __paal_dataclass__object_setattr__(self, 'obj', obj)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'obj',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"obj={self.obj!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='da303c6911cb8ff87de909fbd2a382f374fad0bc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('keys', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'InlineKeysPreseed'),
    ),
)
def _process_dataclass__da303c6911cb8ff87de909fbd2a382f374fad0bc():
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
                    self.keys == other.keys
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'keys'))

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
                self.keys,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            keys,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'keys', keys)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'keys',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"keys={self.keys!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6b1565f691ec8fdc97bfc5c22e89178cbac4aead',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('wrapper_ref', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), "
            "(False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'LruCacheCheck'),
    ),
)
def _process_dataclass__6b1565f691ec8fdc97bfc5c22e89178cbac4aead():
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
                    self.wrapper_ref == other.wrapper_ref
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('wrapper_ref',))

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
                self.wrapper_ref,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            wrapper_ref,
        ):
            __paal_dataclass__object_setattr__(self, 'wrapper_ref', wrapper_ref)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'wrapper_ref',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"wrapper_ref={self.wrapper_ref!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1a00cdfa452da525957ebcc8a6d5a0312d751b6f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('dict_off"
            "set', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,)"
            ", (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'NoDictCheck'),
    ),
)
def _process_dataclass__1a00cdfa452da525957ebcc8a6d5a0312d751b6f():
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
                    self.attr == other.attr and
                    self.dict_offset == other.dict_offset
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'attr', 'dict_offset'))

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
                self.attr,
                self.dict_offset,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
            dict_offset,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'dict_offset', dict_offset)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'attr',
                'dict_offset',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"attr={self.attr!r}, "
                f"dict_offset={self.dict_offset!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c37e77f971bb7a4553bdae61658d89c407bb894d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('nfields'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('has_meta', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('has_cell', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('cell_is_setattr', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'RecordCtorCheck'),
    ),
)
def _process_dataclass__c37e77f971bb7a4553bdae61658d89c407bb894d():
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
                    self.kind == other.kind and
                    self.nfields == other.nfields and
                    self.has_meta == other.has_meta and
                    self.has_cell == other.has_cell and
                    self.cell_is_setattr == other.cell_is_setattr
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'kind', 'nfields', 'has_meta', 'has_cell', 'cell_is_setattr'))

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
                self.kind,
                self.nfields,
                self.has_meta,
                self.has_cell,
                self.cell_is_setattr,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            kind,
            nfields,
            has_meta,
            has_cell,
            cell_is_setattr,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'nfields', nfields)
            __paal_dataclass__object_setattr__(self, 'has_meta', has_meta)
            __paal_dataclass__object_setattr__(self, 'has_cell', has_cell)
            __paal_dataclass__object_setattr__(self, 'cell_is_setattr', cell_is_setattr)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'kind',
                'nfields',
                'has_meta',
                'has_cell',
                'cell_is_setattr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"kind={self.kind!r}, "
                f"nfields={self.nfields!r}, "
                f"has_meta={self.has_meta!r}, "
                f"has_cell={self.has_cell!r}, "
                f"cell_is_setattr={self.cell_is_setattr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0d7b2f09fbd90e4071af17f7239b67ade6a49097',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'RuntimeSetupCheck'),
    ),
)
def _process_dataclass__0d7b2f09fbd90e4071af17f7239b67ade6a49097():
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
                    self.kind == other.kind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('kind',))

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
                self.kind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
        ):
            __paal_dataclass__object_setattr__(self, 'kind', kind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8409e991bf061ccf48f22ff83522937199b3fe56',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('via_obje"
            "ct_setattr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('slot', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('member_kind', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False"
            ", False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'StorePlanCheck'),
    ),
)
def _process_dataclass__8409e991bf061ccf48f22ff83522937199b3fe56():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__member_kind__ = __paal_dataclass__spec__.fields[5].default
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
                    self.attr == other.attr and
                    self.via_object_setattr == other.via_object_setattr and
                    self.slot == other.slot and
                    self.offset == other.offset and
                    self.member_kind == other.member_kind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'attr', 'via_object_setattr', 'slot', 'offset', 'member_kind'))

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
                self.attr,
                self.via_object_setattr,
                self.slot,
                self.offset,
                self.member_kind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
            via_object_setattr,
            slot,
            offset,
            member_kind=__paal_dataclass__init__default__member_kind__,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'via_object_setattr', via_object_setattr)
            __paal_dataclass__object_setattr__(self, 'slot', slot)
            __paal_dataclass__object_setattr__(self, 'offset', offset)
            __paal_dataclass__object_setattr__(self, 'member_kind', member_kind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'attr',
                'via_object_setattr',
                'slot',
                'offset',
                'member_kind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"attr={self.attr!r}, "
                f"via_object_setattr={self.via_object_setattr!r}, "
                f"slot={self.slot!r}, "
                f"offset={self.offset!r}, "
                f"member_kind={self.member_kind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a88a4293996df5066fd975b87bfe664de6c7ffe3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('require_immutable', True, True, None, True, False, None, False, None), 'instance', 'value', False), "
            "(('require_ctor_alloc', True, True, None, True, False, None, False, None), 'instance', 'value', False), (("
            "'require_arena_basicsize', True, True, None, True, False, None, False, None), 'instance', 'value', False))"
            ", False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'TypeCheck'),
    ),
)
def _process_dataclass__a88a4293996df5066fd975b87bfe664de6c7ffe3():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__require_arena_basicsize__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__require_ctor_alloc__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__require_immutable__ = __paal_dataclass__spec__.fields[1].default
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
                    self.require_immutable == other.require_immutable and
                    self.require_ctor_alloc == other.require_ctor_alloc and
                    self.require_arena_basicsize == other.require_arena_basicsize
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'require_immutable', 'require_ctor_alloc', 'require_arena_basicsize'))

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
                self.require_immutable,
                self.require_ctor_alloc,
                self.require_arena_basicsize,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            require_immutable=__paal_dataclass__init__default__require_immutable__,
            require_ctor_alloc=__paal_dataclass__init__default__require_ctor_alloc__,
            require_arena_basicsize=__paal_dataclass__init__default__require_arena_basicsize__,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'require_immutable', require_immutable)
            __paal_dataclass__object_setattr__(self, 'require_ctor_alloc', require_ctor_alloc)
            __paal_dataclass__object_setattr__(self, 'require_arena_basicsize', require_arena_basicsize)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'require_immutable',
                'require_ctor_alloc',
                'require_arena_basicsize',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"require_immutable={self.require_immutable!r}, "
                f"require_ctor_alloc={self.require_ctor_alloc!r}, "
                f"require_arena_basicsize={self.require_arena_basicsize!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='40e09a592379122accfab6975dbc7a7f7d70ae6e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('valid_of"
            "fset', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,"
            "), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'UnshadowedCheck'),
    ),
)
def _process_dataclass__40e09a592379122accfab6975dbc7a7f7d70ae6e():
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
                    self.attr == other.attr and
                    self.valid_offset == other.valid_offset
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('cls', 'attr', 'valid_offset'))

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
                self.attr,
                self.valid_offset,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
            valid_offset,
        ):
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'valid_offset', valid_offset)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'attr',
                'valid_offset',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"attr={self.attr!r}, "
                f"valid_offset={self.valid_offset!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a6f8a9774aa71ac379819e4d7f6a8d95c198fe2e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('target', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('expected', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fal"
            "se), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'ValueEqualCheck'),
    ),
)
def _process_dataclass__a6f8a9774aa71ac379819e4d7f6a8d95c198fe2e():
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
                    self.target == other.target and
                    self.expected == other.expected
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('target', 'expected'))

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
                self.target,
                self.expected,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            target,
            expected,
        ):
            __paal_dataclass__object_setattr__(self, 'target', target)
            __paal_dataclass__object_setattr__(self, 'expected', expected)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'target',
                'expected',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"target={self.target!r}, "
                f"expected={self.expected!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
