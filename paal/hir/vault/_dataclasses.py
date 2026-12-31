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
    installer_sha1='a6d6bbebf8b320dc94f2be7b4faca3438238fac2',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('code', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('sym', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('helpe"
            "rs', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('addr_map', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('validations', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('seen_validations', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('records', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', 'short'), (('record_by_op', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', 'short'), (('op_version_slots', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', 'short'), (('op_extra_imms', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', 'short'), (('pin_refs', True, True, None, True, False, N"
            "one, False, None), 'instance', 'missing', 'short'), (('seen_pin_refs', True, True, None, True, False, None"
            ", False, None), 'instance', 'missing', 'short'), (('obj_by_id', True, True, None, True, False, None, False"
            ", None), 'instance', 'missing', 'short'), (('cls_by_ref', True, True, None, True, False, None, False, None"
            "), 'instance', 'missing', 'short'), (('pins_by_id', True, True, None, True, False, None, False, None), 'in"
            "stance', 'missing', 'short'), (('pins_types', True, True, None, True, False, None, False, None), 'instance"
            "', 'missing', 'short'), (('type_by_version', True, True, None, True, False, None, False, None), 'instance'"
            ", 'missing', 'short'), (('graph_candidate_names', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'missing', 'short'), (('vset_specs', True, True, None, True, False, None, False, None), 'instance',"
            " 'missing', 'short'), (('vset_slot_specs', True, True, None, True, False, None, False, None), 'instance', "
            "'missing', 'short'), (('guarded_types', True, True, None, True, False, None, False, None), 'instance', 'fa"
            "ctory', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (Fals"
            "e,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.analyzecommon', 'AnalyzeCtx'),
    ),
)
def _process_dataclass__a6d6bbebf8b320dc94f2be7b4faca3438238fac2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__factory__guarded_types__ = __dc_gen__spec__.fields[20].default_factory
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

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
            guarded_types=__dc_gen__HAS_DEFAULT_FACTORY__,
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
            self.guarded_types = __dc_gen__init__factory__guarded_types__() if guarded_types is __dc_gen__HAS_DEFAULT_FACTORY__ else guarded_types

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"code={self.code!r}")
            if (s := __dc_gen__short_repr__(self.sym)) is not None:
                parts.append(f"sym={s}")
            if (s := __dc_gen__short_repr__(self.helpers)) is not None:
                parts.append(f"helpers={s}")
            if (s := __dc_gen__short_repr__(self.addr_map)) is not None:
                parts.append(f"addr_map={s}")
            if (s := __dc_gen__short_repr__(self.validations)) is not None:
                parts.append(f"validations={s}")
            if (s := __dc_gen__short_repr__(self.seen_validations)) is not None:
                parts.append(f"seen_validations={s}")
            if (s := __dc_gen__short_repr__(self.records)) is not None:
                parts.append(f"records={s}")
            if (s := __dc_gen__short_repr__(self.record_by_op)) is not None:
                parts.append(f"record_by_op={s}")
            if (s := __dc_gen__short_repr__(self.op_version_slots)) is not None:
                parts.append(f"op_version_slots={s}")
            if (s := __dc_gen__short_repr__(self.op_extra_imms)) is not None:
                parts.append(f"op_extra_imms={s}")
            if (s := __dc_gen__short_repr__(self.pin_refs)) is not None:
                parts.append(f"pin_refs={s}")
            if (s := __dc_gen__short_repr__(self.seen_pin_refs)) is not None:
                parts.append(f"seen_pin_refs={s}")
            if (s := __dc_gen__short_repr__(self.obj_by_id)) is not None:
                parts.append(f"obj_by_id={s}")
            if (s := __dc_gen__short_repr__(self.cls_by_ref)) is not None:
                parts.append(f"cls_by_ref={s}")
            if (s := __dc_gen__short_repr__(self.pins_by_id)) is not None:
                parts.append(f"pins_by_id={s}")
            if (s := __dc_gen__short_repr__(self.pins_types)) is not None:
                parts.append(f"pins_types={s}")
            if (s := __dc_gen__short_repr__(self.type_by_version)) is not None:
                parts.append(f"type_by_version={s}")
            if (s := __dc_gen__short_repr__(self.graph_candidate_names)) is not None:
                parts.append(f"graph_candidate_names={s}")
            if (s := __dc_gen__short_repr__(self.vset_specs)) is not None:
                parts.append(f"vset_specs={s}")
            if (s := __dc_gen__short_repr__(self.vset_slot_specs)) is not None:
                parts.append(f"vset_slot_specs={s}")
            if (s := __dc_gen__short_repr__(self.guarded_types)) is not None:
                parts.append(f"guarded_types={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ba517b1c319b6e362f1d5ba24eb2f455dcfd580e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('addend"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'Arm64RelocSpec'),
    ),
)
def _process_dataclass__ba517b1c319b6e362f1d5ba24eb2f455dcfd580e():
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
                    self.kind == other.kind and
                    self.addend == other.addend
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('offset', 'kind', 'addend'))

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
                self.addend,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            kind,
            addend,
        ):
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'kind', kind)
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
                f"addend={self.addend!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='84c46fa00960972d7ac36de54a5d233220d26f97',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cell_index', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fals"
            "e), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'BodyCellSlot'),
    ),
)
def _process_dataclass__84c46fa00960972d7ac36de54a5d233220d26f97():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__addend__ = __dc_gen__spec__.fields[1].default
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
                    self.cell_index == other.cell_index and
                    self.addend == other.addend
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cell_index', 'addend'))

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
                self.cell_index,
                self.addend,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cell_index,
            addend=__dc_gen__init__default__addend__,
        ):
            __dc_gen__object_setattr__(self, 'cell_index', cell_index)
            __dc_gen__object_setattr__(self, 'addend', addend)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cell_index={self.cell_index!r}, "
                f"addend={self.addend!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='468e4c645a2e4e93a84a89e5d46385971d87f31d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('globals_ref', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('builtins_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('is_guar"
            "d', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('expected_ref', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('ad"
            "d',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'BodyCellSpec'),
    ),
)
def _process_dataclass__468e4c645a2e4e93a84a89e5d46385971d87f31d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__expected_ref__ = __dc_gen__spec__.fields[4].default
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
                    self.globals_ref == other.globals_ref and
                    self.builtins_ref == other.builtins_ref and
                    self.name == other.name and
                    self.is_guard == other.is_guard and
                    self.expected_ref == other.expected_ref
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('globals_ref', 'builtins_ref', 'name', 'is_guard', 'expected_ref'))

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
                self.globals_ref,
                self.builtins_ref,
                self.name,
                self.is_guard,
                self.expected_ref,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            globals_ref,
            builtins_ref,
            name,
            is_guard,
            expected_ref=__dc_gen__init__default__expected_ref__,
        ):
            __dc_gen__object_setattr__(self, 'globals_ref', globals_ref)
            __dc_gen__object_setattr__(self, 'builtins_ref', builtins_ref)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'is_guard', is_guard)
            __dc_gen__object_setattr__(self, 'expected_ref', expected_ref)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0f4d49b898dfa8acbe4e37dd38642216241bff4e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('text', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'CStrSlot'),
    ),
)
def _process_dataclass__0f4d49b898dfa8acbe4e37dd38642216241bff4e():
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
                    self.text == other.text
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('text',))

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
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            text,
        ):
            __dc_gen__object_setattr__(self, 'text', text)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"text={self.text!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='be64a32f5646c25787b6fa364013a8c1b29f5fca',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('callable_ref', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('is_method', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('field', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'CTargetSlot'),
    ),
)
def _process_dataclass__be64a32f5646c25787b6fa364013a8c1b29f5fca():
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
                    self.callable_ref == other.callable_ref and
                    self.is_method == other.is_method and
                    self.field == other.field
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('callable_ref', 'is_method', 'field'))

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
                self.callable_ref,
                self.is_method,
                self.field,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            callable_ref,
            is_method,
            field,
        ):
            __dc_gen__object_setattr__(self, 'callable_ref', callable_ref)
            __dc_gen__object_setattr__(self, 'is_method', is_method)
            __dc_gen__object_setattr__(self, 'field', field)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"callable_ref={self.callable_ref!r}, "
                f"is_method={self.is_method!r}, "
                f"field={self.field!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='36b1b758c82e5a009162f456d7f5e0ef5f07cc3d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('epoch', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('code_digest', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), ("
            "('variant', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('text_byte"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('pt_offset', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('patch_slots', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('arm64_relocs', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', 'short'), (('validations', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('site_words', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('body_cells', True, True, None, True, False, None, "
            "False, None), 'instance', 'missing', False), (('dep_globals', True, True, None, True, False, None, False, "
            "None), 'instance', 'missing', False), (('dep_types', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'missing', False), (('dep_funcs', True, True, None, True, False, None, False, None), 'instance',"
            " 'missing', False), (('records', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('pin_refs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('hir_meta', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('watch_di"
            "cts_refs', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('frameles"
            "s', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('subtype_tables'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False), (('unboxed', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('unboxed_sig', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False), (('deopt_table', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'value', 'or_none')), False), ((False,), (), ('add',), (False, False"
            "), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'CachedArtifact'),
    ),
)
def _process_dataclass__36b1b758c82e5a009162f456d7f5e0ef5f07cc3d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__deopt_table__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__frameless__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__subtype_tables__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__unboxed__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__unboxed_sig__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__watch_dicts_refs__ = __dc_gen__spec__.fields[16].default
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('epoch', 'code_digest', 'variant', 'text_bytes', 'pt_offset', 'patch_slots', 'arm64_relocs', 'validations', 'site_words', 'body_cells', 'dep_globals', 'dep_types', 'dep_funcs', 'records', 'pin_refs', 'hir_meta', 'watch_dicts_refs', 'frameless', 'subtype_tables', 'unboxed', 'unboxed_sig', 'deopt_table'))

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

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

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
            watch_dicts_refs=__dc_gen__init__default__watch_dicts_refs__,
            frameless=__dc_gen__init__default__frameless__,
            subtype_tables=__dc_gen__init__default__subtype_tables__,
            unboxed=__dc_gen__init__default__unboxed__,
            unboxed_sig=__dc_gen__init__default__unboxed_sig__,
            deopt_table=__dc_gen__init__default__deopt_table__,
        ):
            __dc_gen__object_setattr__(self, 'epoch', epoch)
            __dc_gen__object_setattr__(self, 'code_digest', code_digest)
            __dc_gen__object_setattr__(self, 'variant', variant)
            __dc_gen__object_setattr__(self, 'text_bytes', text_bytes)
            __dc_gen__object_setattr__(self, 'pt_offset', pt_offset)
            __dc_gen__object_setattr__(self, 'patch_slots', patch_slots)
            __dc_gen__object_setattr__(self, 'arm64_relocs', arm64_relocs)
            __dc_gen__object_setattr__(self, 'validations', validations)
            __dc_gen__object_setattr__(self, 'site_words', site_words)
            __dc_gen__object_setattr__(self, 'body_cells', body_cells)
            __dc_gen__object_setattr__(self, 'dep_globals', dep_globals)
            __dc_gen__object_setattr__(self, 'dep_types', dep_types)
            __dc_gen__object_setattr__(self, 'dep_funcs', dep_funcs)
            __dc_gen__object_setattr__(self, 'records', records)
            __dc_gen__object_setattr__(self, 'pin_refs', pin_refs)
            __dc_gen__object_setattr__(self, 'hir_meta', hir_meta)
            __dc_gen__object_setattr__(self, 'watch_dicts_refs', watch_dicts_refs)
            __dc_gen__object_setattr__(self, 'frameless', frameless)
            __dc_gen__object_setattr__(self, 'subtype_tables', subtype_tables)
            __dc_gen__object_setattr__(self, 'unboxed', unboxed)
            __dc_gen__object_setattr__(self, 'unboxed_sig', unboxed_sig)
            __dc_gen__object_setattr__(self, 'deopt_table', deopt_table)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"epoch={self.epoch!r}")
            if (s := __dc_gen__short_repr__(self.code_digest)) is not None:
                parts.append(f"code_digest={s}")
            parts.append(f"variant={self.variant!r}")
            if (s := __dc_gen__short_repr__(self.text_bytes)) is not None:
                parts.append(f"text_bytes={s}")
            parts.append(f"pt_offset={self.pt_offset!r}")
            parts.append(f"patch_slots={self.patch_slots!r}")
            if (s := __dc_gen__short_repr__(self.arm64_relocs)) is not None:
                parts.append(f"arm64_relocs={s}")
            parts.append(f"validations={self.validations!r}")
            parts.append(f"site_words={self.site_words!r}")
            parts.append(f"body_cells={self.body_cells!r}")
            parts.append(f"dep_globals={self.dep_globals!r}")
            parts.append(f"dep_types={self.dep_types!r}")
            parts.append(f"dep_funcs={self.dep_funcs!r}")
            parts.append(f"records={self.records!r}")
            parts.append(f"pin_refs={self.pin_refs!r}")
            parts.append(f"hir_meta={self.hir_meta!r}")
            if (v := self.watch_dicts_refs) is not None:
                parts.append(f"watch_dicts_refs={v!r}")
            if (v := self.frameless) is not None:
                parts.append(f"frameless={v!r}")
            parts.append(f"subtype_tables={self.subtype_tables!r}")
            if (v := self.unboxed) is not None:
                parts.append(f"unboxed={v!r}")
            parts.append(f"unboxed_sig={self.unboxed_sig!r}")
            if (v := self.deopt_table) is not None:
                parts.append(f"deopt_table={v!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='22eefb8ed2068f07a09000be67d32f139da5a590',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('code_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), "
            "(None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'CodeStateSlot'),
    ),
)
def _process_dataclass__22eefb8ed2068f07a09000be67d32f139da5a590():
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
                    self.code_ref == other.code_ref
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('code_ref',))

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
                self.code_ref,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            code_ref,
        ):
            __dc_gen__object_setattr__(self, 'code_ref', code_ref)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"code_ref={self.code_ref!r}"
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
        ('paal.hir.vault.artifact', 'DeoptTableSlot'),
        ('paal.hir.vault.artifact', 'PatchSlot'),
        ('paal.hir.vault.refs', 'CodeSelfRef'),
        ('paal.hir.vault.refs', 'ObjRef'),
        ('paal.hir.vault.refs', 'OwnBuiltinsDictRef'),
        ('paal.hir.vault.refs', 'OwnGlobalsDictRef'),
        ('paal.hir.vault.validation', 'ValidationRecord'),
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
    installer_sha1='bf932091965238a4b84a5c07937422c149abadce',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('const_slots', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('n_sites', True, True, None, True, False, None, False, None), 'instance', 'missing', False), ("
            "('n_locs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('sites_byte"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('locs_bytes', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('code_bytes', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('add'"
            ",), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DeoptTableSpec'),
    ),
)
def _process_dataclass__bf932091965238a4b84a5c07937422c149abadce():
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
                    self.const_slots == other.const_slots and
                    self.n_sites == other.n_sites and
                    self.n_locs == other.n_locs and
                    self.sites_bytes == other.sites_bytes and
                    self.locs_bytes == other.locs_bytes and
                    self.code_bytes == other.code_bytes
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('const_slots', 'n_sites', 'n_locs', 'sites_bytes', 'locs_bytes', 'code_bytes'))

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
                self.const_slots,
                self.n_sites,
                self.n_locs,
                self.sites_bytes,
                self.locs_bytes,
                self.code_bytes,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            const_slots,
            n_sites,
            n_locs,
            sites_bytes,
            locs_bytes,
            code_bytes,
        ):
            __dc_gen__object_setattr__(self, 'const_slots', const_slots)
            __dc_gen__object_setattr__(self, 'n_sites', n_sites)
            __dc_gen__object_setattr__(self, 'n_locs', n_locs)
            __dc_gen__object_setattr__(self, 'sites_bytes', sites_bytes)
            __dc_gen__object_setattr__(self, 'locs_bytes', locs_bytes)
            __dc_gen__object_setattr__(self, 'code_bytes', code_bytes)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"const_slots={self.const_slots!r}")
            parts.append(f"n_sites={self.n_sites!r}")
            parts.append(f"n_locs={self.n_locs!r}")
            if (s := __dc_gen__short_repr__(self.sites_bytes)) is not None:
                parts.append(f"sites_bytes={s}")
            if (s := __dc_gen__short_repr__(self.locs_bytes)) is not None:
                parts.append(f"locs_bytes={s}")
            if (s := __dc_gen__short_repr__(self.code_bytes)) is not None:
                parts.append(f"code_bytes={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='13b33cff50393526f63d9e2b430dda7a0d32e76d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('func_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('own', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False),"
            " ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DepFuncSpec'),
    ),
)
def _process_dataclass__13b33cff50393526f63d9e2b430dda7a0d32e76d():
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
                    self.func_ref == other.func_ref and
                    self.own == other.own
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('func_ref', 'own'))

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
                self.func_ref,
                self.own,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func_ref,
            own,
        ):
            __dc_gen__object_setattr__(self, 'func_ref', func_ref)
            __dc_gen__object_setattr__(self, 'own', own)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func_ref={self.func_ref!r}, "
                f"own={self.own!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e05c292255dd765b32a51b48eb301fe7831d134b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('globals_ref', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('builtins_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('expecte"
            "d_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False"
            ",), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DepGlobalSpec'),
    ),
)
def _process_dataclass__e05c292255dd765b32a51b48eb301fe7831d134b():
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
                    self.globals_ref == other.globals_ref and
                    self.builtins_ref == other.builtins_ref and
                    self.name == other.name and
                    self.expected_ref == other.expected_ref
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('globals_ref', 'builtins_ref', 'name', 'expected_ref'))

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
                self.globals_ref,
                self.builtins_ref,
                self.name,
                self.expected_ref,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            globals_ref,
            builtins_ref,
            name,
            expected_ref,
        ):
            __dc_gen__object_setattr__(self, 'globals_ref', globals_ref)
            __dc_gen__object_setattr__(self, 'builtins_ref', builtins_ref)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'expected_ref', expected_ref)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"globals_ref={self.globals_ref!r}, "
                f"builtins_ref={self.builtins_ref!r}, "
                f"name={self.name!r}, "
                f"expected_ref={self.expected_ref!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d53a81d0f176984e159fb69d3c5172c3655df2a2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DepSetSlot'),
    ),
)
def _process_dataclass__d53a81d0f176984e159fb69d3c5172c3655df2a2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__addend__ = __dc_gen__spec__.fields[0].default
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
                    self.addend == other.addend
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('addend',))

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
                self.addend,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            addend=__dc_gen__init__default__addend__,
        ):
            __dc_gen__object_setattr__(self, 'addend', addend)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"addend={self.addend!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ca90b07d538de3429ef646f325109fc74a0ceeb8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'DepTypeSpec'),
        ('paal.hir.vault.artifact', 'TypeVersionSlot'),
    ),
)
def _process_dataclass__ca90b07d538de3429ef646f325109fc74a0ceeb8():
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
                    self.cls_ref == other.cls_ref
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls_ref',))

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
                self.cls_ref,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls_ref,
        ):
            __dc_gen__object_setattr__(self, 'cls_ref', cls_ref)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls_ref={self.cls_ref!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='995dd8d81dd15b373d1bf1d2a1e18a5979d8e400',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('bits', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'FloatBitsSlot'),
    ),
)
def _process_dataclass__995dd8d81dd15b373d1bf1d2a1e18a5979d8e400():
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
                    self.bits == other.bits
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('bits',))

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
                self.bits,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            bits,
        ):
            __dc_gen__object_setattr__(self, 'bits', bits)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"bits={self.bits!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f2373aa58fc8b166e55fa82a5d13bdafae45eb67',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('text_bytes', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " 'short'), (('pt_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('patch_slots', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ar"
            "m64_relocs', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('site_w"
            "ords', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('body_cells', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('dep_globals', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('dep_types', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', False), (('dep_funcs', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'missing', False), (('subtype_tables', True, True, None, True, False,"
            " None, False, None), 'instance', 'value', False), (('deopt_table', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'value', 'or_none')), False), ((False,), (), ('add',), (False, False), ((), (), Fa"
            "lse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'FramelessPart'),
    ),
)
def _process_dataclass__f2373aa58fc8b166e55fa82a5d13bdafae45eb67():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__deopt_table__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__subtype_tables__ = __dc_gen__spec__.fields[9].default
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('text_bytes', 'pt_offset', 'patch_slots', 'arm64_relocs', 'site_words', 'body_cells', 'dep_globals', 'dep_types', 'dep_funcs', 'subtype_tables', 'deopt_table'))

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

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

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
            subtype_tables=__dc_gen__init__default__subtype_tables__,
            deopt_table=__dc_gen__init__default__deopt_table__,
        ):
            __dc_gen__object_setattr__(self, 'text_bytes', text_bytes)
            __dc_gen__object_setattr__(self, 'pt_offset', pt_offset)
            __dc_gen__object_setattr__(self, 'patch_slots', patch_slots)
            __dc_gen__object_setattr__(self, 'arm64_relocs', arm64_relocs)
            __dc_gen__object_setattr__(self, 'site_words', site_words)
            __dc_gen__object_setattr__(self, 'body_cells', body_cells)
            __dc_gen__object_setattr__(self, 'dep_globals', dep_globals)
            __dc_gen__object_setattr__(self, 'dep_types', dep_types)
            __dc_gen__object_setattr__(self, 'dep_funcs', dep_funcs)
            __dc_gen__object_setattr__(self, 'subtype_tables', subtype_tables)
            __dc_gen__object_setattr__(self, 'deopt_table', deopt_table)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.text_bytes)) is not None:
                parts.append(f"text_bytes={s}")
            parts.append(f"pt_offset={self.pt_offset!r}")
            parts.append(f"patch_slots={self.patch_slots!r}")
            if (s := __dc_gen__short_repr__(self.arm64_relocs)) is not None:
                parts.append(f"arm64_relocs={s}")
            parts.append(f"site_words={self.site_words!r}")
            parts.append(f"body_cells={self.body_cells!r}")
            parts.append(f"dep_globals={self.dep_globals!r}")
            parts.append(f"dep_types={self.dep_types!r}")
            parts.append(f"dep_funcs={self.dep_funcs!r}")
            parts.append(f"subtype_tables={self.subtype_tables!r}")
            if (v := self.deopt_table) is not None:
                parts.append(f"deopt_table={v!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='caa371d0413874429697c7c15e2872b8d1576a0f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('func_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), "
            "(None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'FuncVersionSlot'),
    ),
)
def _process_dataclass__caa371d0413874429697c7c15e2872b8d1576a0f():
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
                    self.func_ref == other.func_ref
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('func_ref',))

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
                self.func_ref,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func_ref,
        ):
            __dc_gen__object_setattr__(self, 'func_ref', func_ref)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func_ref={self.func_ref!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='65919b5b67e7febdb560c78b0d3d934536487472',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('field"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'GetSetSlot'),
    ),
)
def _process_dataclass__65919b5b67e7febdb560c78b0d3d934536487472():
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
                    self.cls_ref == other.cls_ref and
                    self.attr == other.attr and
                    self.field == other.field
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls_ref', 'attr', 'field'))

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
                self.cls_ref,
                self.attr,
                self.field,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls_ref,
            attr,
            field,
        ):
            __dc_gen__object_setattr__(self, 'cls_ref', cls_ref)
            __dc_gen__object_setattr__(self, 'attr', attr)
            __dc_gen__object_setattr__(self, 'field', field)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls_ref={self.cls_ref!r}, "
                f"attr={self.attr!r}, "
                f"field={self.field!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='65b2464e5d5c6e5bb87a3c2e87a23b802fa5c24b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'HelperSlot'),
    ),
)
def _process_dataclass__65b2464e5d5c6e5bb87a3c2e87a23b802fa5c24b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__addend__ = __dc_gen__spec__.fields[1].default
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
                    self.addend == other.addend
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'addend'))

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
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            addend=__dc_gen__init__default__addend__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'addend', addend)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"addend={self.addend!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1917d032be7e762799ba2a0e0dc0e9ddac10296a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('tier', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('qualname"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('typed', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('generic', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('leaves', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', False), (('sides', True, True, None, True, False, None, False, No"
            "ne), 'instance', 'missing', False), (('has_loop', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'missing', False), (('observed', True, True, None, True, False, None, False, None), 'instance', 'mi"
            "ssing', False), (('held_back', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('settled', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('u"
            "se_deps', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('direct_entr"
            "y_eligible', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('frame_gu"
            "ards', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('site_leaves', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('int_binary_sites', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('inline_attr_sites', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('despecialized', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('spliced_sites', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('quiet_sites', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('big_int_sites', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', False), (('managed_dict_sites', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', False), (('reprofilable_sites', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'missing', False), (('bitop_int_sites', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'HirMetadataSpec'),
    ),
)
def _process_dataclass__1917d032be7e762799ba2a0e0dc0e9ddac10296a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__bitop_int_sites__ = __dc_gen__spec__.fields[23].default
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('kind', 'tier', 'qualname', 'typed', 'generic', 'leaves', 'sides', 'has_loop', 'observed', 'held_back', 'settled', 'use_deps', 'direct_entry_eligible', 'frame_guards', 'site_leaves', 'int_binary_sites', 'inline_attr_sites', 'despecialized', 'spliced_sites', 'quiet_sites', 'big_int_sites', 'managed_dict_sites', 'reprofilable_sites', 'bitop_int_sites'))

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

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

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
            bitop_int_sites=__dc_gen__init__default__bitop_int_sites__,
        ):
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'tier', tier)
            __dc_gen__object_setattr__(self, 'qualname', qualname)
            __dc_gen__object_setattr__(self, 'typed', typed)
            __dc_gen__object_setattr__(self, 'generic', generic)
            __dc_gen__object_setattr__(self, 'leaves', leaves)
            __dc_gen__object_setattr__(self, 'sides', sides)
            __dc_gen__object_setattr__(self, 'has_loop', has_loop)
            __dc_gen__object_setattr__(self, 'observed', observed)
            __dc_gen__object_setattr__(self, 'held_back', held_back)
            __dc_gen__object_setattr__(self, 'settled', settled)
            __dc_gen__object_setattr__(self, 'use_deps', use_deps)
            __dc_gen__object_setattr__(self, 'direct_entry_eligible', direct_entry_eligible)
            __dc_gen__object_setattr__(self, 'frame_guards', frame_guards)
            __dc_gen__object_setattr__(self, 'site_leaves', site_leaves)
            __dc_gen__object_setattr__(self, 'int_binary_sites', int_binary_sites)
            __dc_gen__object_setattr__(self, 'inline_attr_sites', inline_attr_sites)
            __dc_gen__object_setattr__(self, 'despecialized', despecialized)
            __dc_gen__object_setattr__(self, 'spliced_sites', spliced_sites)
            __dc_gen__object_setattr__(self, 'quiet_sites', quiet_sites)
            __dc_gen__object_setattr__(self, 'big_int_sites', big_int_sites)
            __dc_gen__object_setattr__(self, 'managed_dict_sites', managed_dict_sites)
            __dc_gen__object_setattr__(self, 'reprofilable_sites', reprofilable_sites)
            __dc_gen__object_setattr__(self, 'bitop_int_sites', bitop_int_sites)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0a55bea5b49e5687bf1c9f527f01b03ff8f985ea',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('callable_ref', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'ImmutableVectorcallSlot'),
        ('paal.hir.vault.validation', 'ImmutableVectorcallCheck'),
    ),
)
def _process_dataclass__0a55bea5b49e5687bf1c9f527f01b03ff8f985ea():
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
                    self.callable_ref == other.callable_ref
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('callable_ref',))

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
                self.callable_ref,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            callable_ref,
        ):
            __dc_gen__object_setattr__(self, 'callable_ref', callable_ref)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"callable_ref={self.callable_ref!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6923c4b4aa01a1a1b05fae49a51be0c09ec76795',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False),"
            " ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'KeysVersionSlot'),
    ),
)
def _process_dataclass__6923c4b4aa01a1a1b05fae49a51be0c09ec76795():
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
                    self.cls_ref == other.cls_ref and
                    self.attr == other.attr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls_ref', 'attr'))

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
                self.cls_ref,
                self.attr,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls_ref,
            attr,
        ):
            __dc_gen__object_setattr__(self, 'cls_ref', cls_ref)
            __dc_gen__object_setattr__(self, 'attr', attr)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls_ref={self.cls_ref!r}, "
                f"attr={self.attr!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7ac93355efa47fbcaab5ed413c3f4e72668363c7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('ref', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('tag_or', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('"
            "add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'ObjAddrSlot'),
    ),
)
def _process_dataclass__7ac93355efa47fbcaab5ed413c3f4e72668363c7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__addend__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__tag_or__ = __dc_gen__spec__.fields[2].default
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
                    self.addend == other.addend and
                    self.tag_or == other.tag_or
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ref', 'addend', 'tag_or'))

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
                self.addend,
                self.tag_or,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            ref,
            addend=__dc_gen__init__default__addend__,
            tag_or=__dc_gen__init__default__tag_or__,
        ):
            __dc_gen__object_setattr__(self, 'ref', ref)
            __dc_gen__object_setattr__(self, 'addend', addend)
            __dc_gen__object_setattr__(self, 'tag_or', tag_or)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ref={self.ref!r}, "
                f"addend={self.addend!r}, "
                f"tag_or={self.tag_or!r}"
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
        ('paal.hir.vault.artifact', 'RawU64Slot'),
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
    installer_sha1='1dc8a44d7de1ab571be7378d91796064b0700560',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('record_index', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('field', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), F"
            "alse), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), ("
            "None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'RecordFieldSlot'),
    ),
)
def _process_dataclass__1dc8a44d7de1ab571be7378d91796064b0700560():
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
                    self.record_index == other.record_index and
                    self.field == other.field
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('record_index', 'field'))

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
                self.record_index,
                self.field,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            record_index,
            field,
        ):
            __dc_gen__object_setattr__(self, 'record_index', record_index)
            __dc_gen__object_setattr__(self, 'field', field)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"record_index={self.record_index!r}, "
                f"field={self.field!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8214240e1940bd73fdb8301d83a6206d102024de',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('nfiel"
            "ds', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,),"
            " (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'RecordSpec'),
    ),
)
def _process_dataclass__8214240e1940bd73fdb8301d83a6206d102024de():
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
                    self.cls_ref == other.cls_ref and
                    self.kind == other.kind and
                    self.nfields == other.nfields
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls_ref', 'kind', 'nfields'))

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
                self.cls_ref,
                self.kind,
                self.nfields,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls_ref,
            kind,
            nfields,
        ):
            __dc_gen__object_setattr__(self, 'cls_ref', cls_ref)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'nfields', nfields)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls_ref={self.cls_ref!r}, "
                f"kind={self.kind!r}, "
                f"nfields={self.nfields!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6aa273dc66e9c8d04cf354e4edeae24edecd686c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('arg', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('tag_or', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('ad"
            "d',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'RuntimeAddrSlot'),
    ),
)
def _process_dataclass__6aa273dc66e9c8d04cf354e4edeae24edecd686c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__arg__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__tag_or__ = __dc_gen__spec__.fields[2].default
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
                    self.arg == other.arg and
                    self.tag_or == other.tag_or
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('kind', 'arg', 'tag_or'))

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
                self.arg,
                self.tag_or,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
            arg=__dc_gen__init__default__arg__,
            tag_or=__dc_gen__init__default__tag_or__,
        ):
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'arg', arg)
            __dc_gen__object_setattr__(self, 'tag_or', tag_or)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"arg={self.arg!r}, "
                f"tag_or={self.tag_or!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='66c07c90e901b9599e05b55dc74576d403786414',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('alloc_index', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('addend', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'SiteWordsSlot'),
    ),
)
def _process_dataclass__66c07c90e901b9599e05b55dc74576d403786414():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__addend__ = __dc_gen__spec__.fields[1].default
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
                    self.alloc_index == other.alloc_index and
                    self.addend == other.addend
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('alloc_index', 'addend'))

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
                self.alloc_index,
                self.addend,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            alloc_index,
            addend=__dc_gen__init__default__addend__,
        ):
            __dc_gen__object_setattr__(self, 'alloc_index', alloc_index)
            __dc_gen__object_setattr__(self, 'addend', addend)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"alloc_index={self.alloc_index!r}, "
                f"addend={self.addend!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3fc544014c81ab3b4e5e289df7c99f81118e443e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('count', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('initial', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('valu"
            "es', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ("
            "), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'SiteWordsSpec'),
    ),
)
def _process_dataclass__3fc544014c81ab3b4e5e289df7c99f81118e443e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__values__ = __dc_gen__spec__.fields[2].default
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
                    self.count == other.count and
                    self.initial == other.initial and
                    self.values == other.values
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('count', 'initial', 'values'))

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
                self.count,
                self.initial,
                self.values,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            count,
            initial,
            values=__dc_gen__init__default__values__,
        ):
            __dc_gen__object_setattr__(self, 'count', count)
            __dc_gen__object_setattr__(self, 'initial', initial)
            __dc_gen__object_setattr__(self, 'values', values)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'count',
                'initial',
                'values',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"count={self.count!r}, "
                f"initial={self.initial!r}, "
                f"values={self.values!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='18bce4e6a5ef726af33d35ba3fa813406ec588b3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('table_index', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'SubtypeTableSlot'),
    ),
)
def _process_dataclass__18bce4e6a5ef726af33d35ba3fa813406ec588b3():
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
                    self.table_index == other.table_index
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('table_index',))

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
                self.table_index,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            table_index,
        ):
            __dc_gen__object_setattr__(self, 'table_index', table_index)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"table_index={self.table_index!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='88bfadcc06c02e8aa302812124ad124a57f8b674',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('base_ref', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kind"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('member_kind', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', False), (('method_ref', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False), (('mask', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'missing', False), (('extra_checks', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, Fals"
            "e), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.artifact', 'SubtypeTableSpec'),
    ),
)
def _process_dataclass__88bfadcc06c02e8aa302812124ad124a57f8b674():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__extra_checks__ = __dc_gen__spec__.fields[7].default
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('base_ref', 'attr', 'kind', 'offset', 'member_kind', 'method_ref', 'mask', 'extra_checks'))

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
                self.base_ref,
                self.attr,
                self.kind,
                self.offset,
                self.member_kind,
                self.method_ref,
                self.mask,
                self.extra_checks,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            base_ref,
            attr,
            kind,
            offset,
            member_kind,
            method_ref,
            mask,
            extra_checks=__dc_gen__init__default__extra_checks__,
        ):
            __dc_gen__object_setattr__(self, 'base_ref', base_ref)
            __dc_gen__object_setattr__(self, 'attr', attr)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'member_kind', member_kind)
            __dc_gen__object_setattr__(self, 'method_ref', method_ref)
            __dc_gen__object_setattr__(self, 'mask', mask)
            __dc_gen__object_setattr__(self, 'extra_checks', extra_checks)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dc7f434b31d73b0d82136f5dc146a5af917fd9df',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('target_share', True, True, None, True, True, None, False, None), 'instance', 'value', "
            "False), (('target_call_share', True, True, None, True, True, None, False, None), 'instance', 'value', Fals"
            "e), (('max_functions', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('m"
            "ax_code_bytes', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('max_byte"
            "code', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('entry_modes', Tru"
            "e, True, None, True, True, None, False, None), 'instance', 'value', False), (('memory_model', True, True, "
            "None, True, True, None, False, None), 'instance', 'value', False), (('direct_entries', True, True, None, T"
            "rue, True, None, False, None), 'instance', 'value', False), (('include_vault', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'value', False), (('max_vault_functions', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', False), (('cpu_caps', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', False), (('revision', True, True, None, True, True, None, False, None), 'inst"
            "ance', 'value', False), (('epoch', True, True, None, True, True, None, False, None), 'instance', 'value', "
            "False), (('corpus_modules', True, True, None, True, True, None, False, None), 'instance', 'value', False),"
            " (('corpus_max_functions', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('corpus_max_bytecode', True, True, None, True, True, None, False, None), 'instance', 'value', False), (("
            "'compiler_packages', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('com"
            "pile_workers', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('workers',"
            " True, True, None, True, True, None, False, None), 'instance', 'value', False), (('compress', True, True, "
            "None, True, True, None, False, None), 'instance', 'value', False), (('write_manifest', True, True, None, T"
            "rue, True, None, False, None), 'instance', 'value', False), (('pack_id', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), F"
            "alse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.bundle.config', 'BundleConfig'),
    ),
)
def _process_dataclass__dc7f434b31d73b0d82136f5dc146a5af917fd9df():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__compile_workers__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__compiler_packages__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__compress__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__corpus_max_bytecode__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__corpus_max_functions__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__corpus_modules__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__cpu_caps__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__direct_entries__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__entry_modes__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__epoch__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__include_vault__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__max_bytecode__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__max_code_bytes__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__max_functions__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__max_vault_functions__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__memory_model__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__pack_id__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__revision__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__target_call_share__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__target_share__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__workers__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__write_manifest__ = __dc_gen__spec__.fields[20].default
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
                    self.target_share == other.target_share and
                    self.target_call_share == other.target_call_share and
                    self.max_functions == other.max_functions and
                    self.max_code_bytes == other.max_code_bytes and
                    self.max_bytecode == other.max_bytecode and
                    self.entry_modes == other.entry_modes and
                    self.memory_model == other.memory_model and
                    self.direct_entries == other.direct_entries and
                    self.include_vault == other.include_vault and
                    self.max_vault_functions == other.max_vault_functions and
                    self.cpu_caps == other.cpu_caps and
                    self.revision == other.revision and
                    self.epoch == other.epoch and
                    self.corpus_modules == other.corpus_modules and
                    self.corpus_max_functions == other.corpus_max_functions and
                    self.corpus_max_bytecode == other.corpus_max_bytecode and
                    self.compiler_packages == other.compiler_packages and
                    self.compile_workers == other.compile_workers and
                    self.workers == other.workers and
                    self.compress == other.compress and
                    self.write_manifest == other.write_manifest and
                    self.pack_id == other.pack_id
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('target_share', 'target_call_share', 'max_functions', 'max_code_bytes', 'max_bytecode', 'entry_modes', 'memory_model', 'direct_entries', 'include_vault', 'max_vault_functions', 'cpu_caps', 'revision', 'epoch', 'corpus_modules', 'corpus_max_functions', 'corpus_max_bytecode', 'compiler_packages', 'compile_workers', 'workers', 'compress', 'write_manifest', 'pack_id'))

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
                self.target_share,
                self.target_call_share,
                self.max_functions,
                self.max_code_bytes,
                self.max_bytecode,
                self.entry_modes,
                self.memory_model,
                self.direct_entries,
                self.include_vault,
                self.max_vault_functions,
                self.cpu_caps,
                self.revision,
                self.epoch,
                self.corpus_modules,
                self.corpus_max_functions,
                self.corpus_max_bytecode,
                self.compiler_packages,
                self.compile_workers,
                self.workers,
                self.compress,
                self.write_manifest,
                self.pack_id,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            target_share=__dc_gen__init__default__target_share__,
            target_call_share=__dc_gen__init__default__target_call_share__,
            max_functions=__dc_gen__init__default__max_functions__,
            max_code_bytes=__dc_gen__init__default__max_code_bytes__,
            max_bytecode=__dc_gen__init__default__max_bytecode__,
            entry_modes=__dc_gen__init__default__entry_modes__,
            memory_model=__dc_gen__init__default__memory_model__,
            direct_entries=__dc_gen__init__default__direct_entries__,
            include_vault=__dc_gen__init__default__include_vault__,
            max_vault_functions=__dc_gen__init__default__max_vault_functions__,
            cpu_caps=__dc_gen__init__default__cpu_caps__,
            revision=__dc_gen__init__default__revision__,
            epoch=__dc_gen__init__default__epoch__,
            corpus_modules=__dc_gen__init__default__corpus_modules__,
            corpus_max_functions=__dc_gen__init__default__corpus_max_functions__,
            corpus_max_bytecode=__dc_gen__init__default__corpus_max_bytecode__,
            compiler_packages=__dc_gen__init__default__compiler_packages__,
            compile_workers=__dc_gen__init__default__compile_workers__,
            workers=__dc_gen__init__default__workers__,
            compress=__dc_gen__init__default__compress__,
            write_manifest=__dc_gen__init__default__write_manifest__,
            pack_id=__dc_gen__init__default__pack_id__,
        ):
            __dc_gen__object_setattr__(self, 'target_share', target_share)
            __dc_gen__object_setattr__(self, 'target_call_share', target_call_share)
            __dc_gen__object_setattr__(self, 'max_functions', max_functions)
            __dc_gen__object_setattr__(self, 'max_code_bytes', max_code_bytes)
            __dc_gen__object_setattr__(self, 'max_bytecode', max_bytecode)
            __dc_gen__object_setattr__(self, 'entry_modes', entry_modes)
            __dc_gen__object_setattr__(self, 'memory_model', memory_model)
            __dc_gen__object_setattr__(self, 'direct_entries', direct_entries)
            __dc_gen__object_setattr__(self, 'include_vault', include_vault)
            __dc_gen__object_setattr__(self, 'max_vault_functions', max_vault_functions)
            __dc_gen__object_setattr__(self, 'cpu_caps', cpu_caps)
            __dc_gen__object_setattr__(self, 'revision', revision)
            __dc_gen__object_setattr__(self, 'epoch', epoch)
            __dc_gen__object_setattr__(self, 'corpus_modules', corpus_modules)
            __dc_gen__object_setattr__(self, 'corpus_max_functions', corpus_max_functions)
            __dc_gen__object_setattr__(self, 'corpus_max_bytecode', corpus_max_bytecode)
            __dc_gen__object_setattr__(self, 'compiler_packages', compiler_packages)
            __dc_gen__object_setattr__(self, 'compile_workers', compile_workers)
            __dc_gen__object_setattr__(self, 'workers', workers)
            __dc_gen__object_setattr__(self, 'compress', compress)
            __dc_gen__object_setattr__(self, 'write_manifest', write_manifest)
            __dc_gen__object_setattr__(self, 'pack_id', pack_id)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'target_share',
                'target_call_share',
                'max_functions',
                'max_code_bytes',
                'max_bytecode',
                'entry_modes',
                'memory_model',
                'direct_entries',
                'include_vault',
                'max_vault_functions',
                'cpu_caps',
                'revision',
                'epoch',
                'corpus_modules',
                'corpus_max_functions',
                'corpus_max_bytecode',
                'compiler_packages',
                'compile_workers',
                'workers',
                'compress',
                'write_manifest',
                'pack_id',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"target_share={self.target_share!r}, "
                f"target_call_share={self.target_call_share!r}, "
                f"max_functions={self.max_functions!r}, "
                f"max_code_bytes={self.max_code_bytes!r}, "
                f"max_bytecode={self.max_bytecode!r}, "
                f"entry_modes={self.entry_modes!r}, "
                f"memory_model={self.memory_model!r}, "
                f"direct_entries={self.direct_entries!r}, "
                f"include_vault={self.include_vault!r}, "
                f"max_vault_functions={self.max_vault_functions!r}, "
                f"cpu_caps={self.cpu_caps!r}, "
                f"revision={self.revision!r}, "
                f"epoch={self.epoch!r}, "
                f"corpus_modules={self.corpus_modules!r}, "
                f"corpus_max_functions={self.corpus_max_functions!r}, "
                f"corpus_max_bytecode={self.corpus_max_bytecode!r}, "
                f"compiler_packages={self.compiler_packages!r}, "
                f"compile_workers={self.compile_workers!r}, "
                f"workers={self.workers!r}, "
                f"compress={self.compress!r}, "
                f"write_manifest={self.write_manifest!r}, "
                f"pack_id={self.pack_id!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='73e4bbb86b6b5fc7b05070cb0ea30e424e8e6422',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('pack_path', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('manifest_path', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('arch', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('platfor"
            "m', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('cpu_caps', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('cpu_caps_name', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('epoch', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False), (('revision', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'missing', False), (('entry_modes', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'missing', False), (('discovered_compiler', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'missing', False), (('discovered_vault', True, True, None, True, False, None, False"
            ", None), 'instance', 'missing', False), (('bundled_artifacts', True, True, None, True, False, None, False,"
            " None), 'instance', 'missing', False), (('bundled_entry_stubs', True, True, None, True, False, None, False"
            ", None), 'instance', 'missing', False), (('bundled_ll_stubs', True, True, None, True, False, None, False, "
            "None), 'instance', 'missing', False), (('captured_share', True, True, None, True, False, None, False, None"
            "), 'instance', 'missing', False), (('total_text_bytes', True, True, None, True, False, None, False, None),"
            " 'instance', 'missing', False), (('pack_bytes', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'missing', False), (('build_seconds', True, True, None, True, False, None, False, None), 'instance', "
            "'missing', False), (('bundled_share', True, True, None, True, False, None, False, None), 'instance', 'valu"
            "e', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.bundle.config', 'BundleResult'),
    ),
)
def _process_dataclass__73e4bbb86b6b5fc7b05070cb0ea30e424e8e6422():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__bundled_share__ = __dc_gen__spec__.fields[18].default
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
                    self.pack_path == other.pack_path and
                    self.manifest_path == other.manifest_path and
                    self.arch == other.arch and
                    self.platform == other.platform and
                    self.cpu_caps == other.cpu_caps and
                    self.cpu_caps_name == other.cpu_caps_name and
                    self.epoch == other.epoch and
                    self.revision == other.revision and
                    self.entry_modes == other.entry_modes and
                    self.discovered_compiler == other.discovered_compiler and
                    self.discovered_vault == other.discovered_vault and
                    self.bundled_artifacts == other.bundled_artifacts and
                    self.bundled_entry_stubs == other.bundled_entry_stubs and
                    self.bundled_ll_stubs == other.bundled_ll_stubs and
                    self.captured_share == other.captured_share and
                    self.total_text_bytes == other.total_text_bytes and
                    self.pack_bytes == other.pack_bytes and
                    self.build_seconds == other.build_seconds and
                    self.bundled_share == other.bundled_share
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('pack_path', 'manifest_path', 'arch', 'platform', 'cpu_caps', 'cpu_caps_name', 'epoch', 'revision', 'entry_modes', 'discovered_compiler', 'discovered_vault', 'bundled_artifacts', 'bundled_entry_stubs', 'bundled_ll_stubs', 'captured_share', 'total_text_bytes', 'pack_bytes', 'build_seconds', 'bundled_share'))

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
                self.pack_path,
                self.manifest_path,
                self.arch,
                self.platform,
                self.cpu_caps,
                self.cpu_caps_name,
                self.epoch,
                self.revision,
                self.entry_modes,
                self.discovered_compiler,
                self.discovered_vault,
                self.bundled_artifacts,
                self.bundled_entry_stubs,
                self.bundled_ll_stubs,
                self.captured_share,
                self.total_text_bytes,
                self.pack_bytes,
                self.build_seconds,
                self.bundled_share,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            pack_path,
            manifest_path,
            arch,
            platform,
            cpu_caps,
            cpu_caps_name,
            epoch,
            revision,
            entry_modes,
            discovered_compiler,
            discovered_vault,
            bundled_artifacts,
            bundled_entry_stubs,
            bundled_ll_stubs,
            captured_share,
            total_text_bytes,
            pack_bytes,
            build_seconds,
            bundled_share=__dc_gen__init__default__bundled_share__,
        ):
            __dc_gen__object_setattr__(self, 'pack_path', pack_path)
            __dc_gen__object_setattr__(self, 'manifest_path', manifest_path)
            __dc_gen__object_setattr__(self, 'arch', arch)
            __dc_gen__object_setattr__(self, 'platform', platform)
            __dc_gen__object_setattr__(self, 'cpu_caps', cpu_caps)
            __dc_gen__object_setattr__(self, 'cpu_caps_name', cpu_caps_name)
            __dc_gen__object_setattr__(self, 'epoch', epoch)
            __dc_gen__object_setattr__(self, 'revision', revision)
            __dc_gen__object_setattr__(self, 'entry_modes', entry_modes)
            __dc_gen__object_setattr__(self, 'discovered_compiler', discovered_compiler)
            __dc_gen__object_setattr__(self, 'discovered_vault', discovered_vault)
            __dc_gen__object_setattr__(self, 'bundled_artifacts', bundled_artifacts)
            __dc_gen__object_setattr__(self, 'bundled_entry_stubs', bundled_entry_stubs)
            __dc_gen__object_setattr__(self, 'bundled_ll_stubs', bundled_ll_stubs)
            __dc_gen__object_setattr__(self, 'captured_share', captured_share)
            __dc_gen__object_setattr__(self, 'total_text_bytes', total_text_bytes)
            __dc_gen__object_setattr__(self, 'pack_bytes', pack_bytes)
            __dc_gen__object_setattr__(self, 'build_seconds', build_seconds)
            __dc_gen__object_setattr__(self, 'bundled_share', bundled_share)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'pack_path',
                'manifest_path',
                'arch',
                'platform',
                'cpu_caps',
                'cpu_caps_name',
                'epoch',
                'revision',
                'entry_modes',
                'discovered_compiler',
                'discovered_vault',
                'bundled_artifacts',
                'bundled_entry_stubs',
                'bundled_ll_stubs',
                'captured_share',
                'total_text_bytes',
                'pack_bytes',
                'build_seconds',
                'bundled_share',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"pack_path={self.pack_path!r}, "
                f"manifest_path={self.manifest_path!r}, "
                f"arch={self.arch!r}, "
                f"platform={self.platform!r}, "
                f"cpu_caps={self.cpu_caps!r}, "
                f"cpu_caps_name={self.cpu_caps_name!r}, "
                f"epoch={self.epoch!r}, "
                f"revision={self.revision!r}, "
                f"entry_modes={self.entry_modes!r}, "
                f"discovered_compiler={self.discovered_compiler!r}, "
                f"discovered_vault={self.discovered_vault!r}, "
                f"bundled_artifacts={self.bundled_artifacts!r}, "
                f"bundled_entry_stubs={self.bundled_entry_stubs!r}, "
                f"bundled_ll_stubs={self.bundled_ll_stubs!r}, "
                f"captured_share={self.captured_share!r}, "
                f"total_text_bytes={self.total_text_bytes!r}, "
                f"pack_bytes={self.pack_bytes!r}, "
                f"build_seconds={self.build_seconds!r}, "
                f"bundled_share={self.bundled_share!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dde9e1c1d4e1cbafab720ad25fe98d0c24db689b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('compiler_entries', True, True, None, True, False, None, False, None), 'instance', 'mi"
            "ssing', False), (('vault_entries', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('total_compiler_self_seconds', True, True, None, True, False, None, False, None), 'instance',"
            " 'missing', False), (('captured_compiler_self_seconds', True, True, None, True, False, None, False, None),"
            " 'instance', 'missing', False), (('captured_share', True, True, None, True, False, None, False, None), 'in"
            "stance', 'missing', False), (('corpus_compiled', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', False), (('profile_seconds', True, True, None, True, False, None, False, None), 'instance"
            "', 'missing', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False"
            ",), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.bundle.config', 'DiscoveryResult'),
    ),
)
def _process_dataclass__dde9e1c1d4e1cbafab720ad25fe98d0c24db689b():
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
                    self.compiler_entries == other.compiler_entries and
                    self.vault_entries == other.vault_entries and
                    self.total_compiler_self_seconds == other.total_compiler_self_seconds and
                    self.captured_compiler_self_seconds == other.captured_compiler_self_seconds and
                    self.captured_share == other.captured_share and
                    self.corpus_compiled == other.corpus_compiled and
                    self.profile_seconds == other.profile_seconds
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('compiler_entries', 'vault_entries', 'total_compiler_self_seconds', 'captured_compiler_self_seconds', 'captured_share', 'corpus_compiled', 'profile_seconds'))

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
                self.compiler_entries,
                self.vault_entries,
                self.total_compiler_self_seconds,
                self.captured_compiler_self_seconds,
                self.captured_share,
                self.corpus_compiled,
                self.profile_seconds,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            compiler_entries,
            vault_entries,
            total_compiler_self_seconds,
            captured_compiler_self_seconds,
            captured_share,
            corpus_compiled,
            profile_seconds,
        ):
            __dc_gen__object_setattr__(self, 'compiler_entries', compiler_entries)
            __dc_gen__object_setattr__(self, 'vault_entries', vault_entries)
            __dc_gen__object_setattr__(self, 'total_compiler_self_seconds', total_compiler_self_seconds)
            __dc_gen__object_setattr__(self, 'captured_compiler_self_seconds', captured_compiler_self_seconds)
            __dc_gen__object_setattr__(self, 'captured_share', captured_share)
            __dc_gen__object_setattr__(self, 'corpus_compiled', corpus_compiled)
            __dc_gen__object_setattr__(self, 'profile_seconds', profile_seconds)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'compiler_entries',
                'vault_entries',
                'total_compiler_self_seconds',
                'captured_compiler_self_seconds',
                'captured_share',
                'corpus_compiled',
                'profile_seconds',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"compiler_entries={self.compiler_entries!r}, "
                f"vault_entries={self.vault_entries!r}, "
                f"total_compiler_self_seconds={self.total_compiler_self_seconds!r}, "
                f"captured_compiler_self_seconds={self.captured_compiler_self_seconds!r}, "
                f"captured_share={self.captured_share!r}, "
                f"corpus_compiled={self.corpus_compiled!r}, "
                f"profile_seconds={self.profile_seconds!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='63662fafd81f1d9d16ced4c15be4d6aee4ac87ce',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('module', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('qualname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('d"
            "igest_hex', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('self_seco"
            "nds', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('cum_seconds', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('calls', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('bytecode_bytes', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('role', True, True, None, True, False, N"
            "one, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (),"
            " False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.bundle.config', 'HotFuncEntry'),
    ),
)
def _process_dataclass__63662fafd81f1d9d16ced4c15be4d6aee4ac87ce():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__role__ = __dc_gen__spec__.fields[7].default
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
                    self.module == other.module and
                    self.qualname == other.qualname and
                    self.digest_hex == other.digest_hex and
                    self.self_seconds == other.self_seconds and
                    self.cum_seconds == other.cum_seconds and
                    self.calls == other.calls and
                    self.bytecode_bytes == other.bytecode_bytes and
                    self.role == other.role
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('module', 'qualname', 'digest_hex', 'self_seconds', 'cum_seconds', 'calls', 'bytecode_bytes', 'role'))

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
                self.module,
                self.qualname,
                self.digest_hex,
                self.self_seconds,
                self.cum_seconds,
                self.calls,
                self.bytecode_bytes,
                self.role,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            module,
            qualname,
            digest_hex,
            self_seconds,
            cum_seconds,
            calls,
            bytecode_bytes,
            role=__dc_gen__init__default__role__,
        ):
            __dc_gen__object_setattr__(self, 'module', module)
            __dc_gen__object_setattr__(self, 'qualname', qualname)
            __dc_gen__object_setattr__(self, 'digest_hex', digest_hex)
            __dc_gen__object_setattr__(self, 'self_seconds', self_seconds)
            __dc_gen__object_setattr__(self, 'cum_seconds', cum_seconds)
            __dc_gen__object_setattr__(self, 'calls', calls)
            __dc_gen__object_setattr__(self, 'bytecode_bytes', bytecode_bytes)
            __dc_gen__object_setattr__(self, 'role', role)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'module',
                'qualname',
                'digest_hex',
                'self_seconds',
                'cum_seconds',
                'calls',
                'bytecode_bytes',
                'role',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"module={self.module!r}, "
                f"qualname={self.qualname!r}, "
                f"digest_hex={self.digest_hex!r}, "
                f"self_seconds={self.self_seconds!r}, "
                f"cum_seconds={self.cum_seconds!r}, "
                f"calls={self.calls!r}, "
                f"bytecode_bytes={self.bytecode_bytes!r}, "
                f"role={self.role!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e428faa3d5a875e52780527024919b054444a59d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('packs_before', True, True, None, True, False, None, False, None), 'instance', 'value',"
            " False), (('packs_after', True, True, None, True, False, None, False, None), 'instance', 'value', False), "
            "(('entries_kept', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('entri"
            "es_deduped', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('entries_gc"
            "_dropped', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('entries_evic"
            "ted', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('stale_packs_remov"
            "ed', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('stale_bytes_remove"
            "d', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('bytes_before', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False), (('bytes_after', True, True, N"
            "one, True, False, None, False, None), 'instance', 'value', False), (('skipped_locked', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, Fal"
            "se), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.compact', 'CompactResult'),
    ),
)
def _process_dataclass__e428faa3d5a875e52780527024919b054444a59d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__bytes_after__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__bytes_before__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__entries_deduped__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__entries_evicted__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__entries_gc_dropped__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__entries_kept__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__packs_after__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__packs_before__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__skipped_locked__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__stale_bytes_removed__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__stale_packs_removed__ = __dc_gen__spec__.fields[6].default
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
                    self.packs_before == other.packs_before and
                    self.packs_after == other.packs_after and
                    self.entries_kept == other.entries_kept and
                    self.entries_deduped == other.entries_deduped and
                    self.entries_gc_dropped == other.entries_gc_dropped and
                    self.entries_evicted == other.entries_evicted and
                    self.stale_packs_removed == other.stale_packs_removed and
                    self.stale_bytes_removed == other.stale_bytes_removed and
                    self.bytes_before == other.bytes_before and
                    self.bytes_after == other.bytes_after and
                    self.skipped_locked == other.skipped_locked
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('packs_before', 'packs_after', 'entries_kept', 'entries_deduped', 'entries_gc_dropped', 'entries_evicted', 'stale_packs_removed', 'stale_bytes_removed', 'bytes_before', 'bytes_after', 'skipped_locked'))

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
                self.packs_before,
                self.packs_after,
                self.entries_kept,
                self.entries_deduped,
                self.entries_gc_dropped,
                self.entries_evicted,
                self.stale_packs_removed,
                self.stale_bytes_removed,
                self.bytes_before,
                self.bytes_after,
                self.skipped_locked,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            packs_before=__dc_gen__init__default__packs_before__,
            packs_after=__dc_gen__init__default__packs_after__,
            entries_kept=__dc_gen__init__default__entries_kept__,
            entries_deduped=__dc_gen__init__default__entries_deduped__,
            entries_gc_dropped=__dc_gen__init__default__entries_gc_dropped__,
            entries_evicted=__dc_gen__init__default__entries_evicted__,
            stale_packs_removed=__dc_gen__init__default__stale_packs_removed__,
            stale_bytes_removed=__dc_gen__init__default__stale_bytes_removed__,
            bytes_before=__dc_gen__init__default__bytes_before__,
            bytes_after=__dc_gen__init__default__bytes_after__,
            skipped_locked=__dc_gen__init__default__skipped_locked__,
        ):
            __dc_gen__object_setattr__(self, 'packs_before', packs_before)
            __dc_gen__object_setattr__(self, 'packs_after', packs_after)
            __dc_gen__object_setattr__(self, 'entries_kept', entries_kept)
            __dc_gen__object_setattr__(self, 'entries_deduped', entries_deduped)
            __dc_gen__object_setattr__(self, 'entries_gc_dropped', entries_gc_dropped)
            __dc_gen__object_setattr__(self, 'entries_evicted', entries_evicted)
            __dc_gen__object_setattr__(self, 'stale_packs_removed', stale_packs_removed)
            __dc_gen__object_setattr__(self, 'stale_bytes_removed', stale_bytes_removed)
            __dc_gen__object_setattr__(self, 'bytes_before', bytes_before)
            __dc_gen__object_setattr__(self, 'bytes_after', bytes_after)
            __dc_gen__object_setattr__(self, 'skipped_locked', skipped_locked)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'packs_before',
                'packs_after',
                'entries_kept',
                'entries_deduped',
                'entries_gc_dropped',
                'entries_evicted',
                'stale_packs_removed',
                'stale_bytes_removed',
                'bytes_before',
                'bytes_after',
                'skipped_locked',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"packs_before={self.packs_before!r}, "
                f"packs_after={self.packs_after!r}, "
                f"entries_kept={self.entries_kept!r}, "
                f"entries_deduped={self.entries_deduped!r}, "
                f"entries_gc_dropped={self.entries_gc_dropped!r}, "
                f"entries_evicted={self.entries_evicted!r}, "
                f"stale_packs_removed={self.stale_packs_removed!r}, "
                f"stale_bytes_removed={self.stale_bytes_removed!r}, "
                f"bytes_before={self.bytes_before!r}, "
                f"bytes_after={self.bytes_after!r}, "
                f"skipped_locked={self.skipped_locked!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a6420c4b99efcf0110684bcfd8e907a15fbed708',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('reader_idx', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('created_ns', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('pack_id', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('meta', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('source_mtime_ns', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('source_size', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.compact', '_Candidate'),
    ),
)
def _process_dataclass__a6420c4b99efcf0110684bcfd8e907a15fbed708():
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
                    self.reader_idx == other.reader_idx and
                    self.created_ns == other.created_ns and
                    self.pack_id == other.pack_id and
                    self.meta == other.meta and
                    self.source_mtime_ns == other.source_mtime_ns and
                    self.source_size == other.source_size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('reader_idx', 'created_ns', 'pack_id', 'meta', 'source_mtime_ns', 'source_size'))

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
                self.reader_idx,
                self.created_ns,
                self.pack_id,
                self.meta,
                self.source_mtime_ns,
                self.source_size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            reader_idx,
            created_ns,
            pack_id,
            meta,
            source_mtime_ns,
            source_size,
        ):
            __dc_gen__object_setattr__(self, 'reader_idx', reader_idx)
            __dc_gen__object_setattr__(self, 'created_ns', created_ns)
            __dc_gen__object_setattr__(self, 'pack_id', pack_id)
            __dc_gen__object_setattr__(self, 'meta', meta)
            __dc_gen__object_setattr__(self, 'source_mtime_ns', source_mtime_ns)
            __dc_gen__object_setattr__(self, 'source_size', source_size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'reader_idx',
                'created_ns',
                'pack_id',
                'meta',
                'source_mtime_ns',
                'source_size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"reader_idx={self.reader_idx!r}, "
                f"created_ns={self.created_ns!r}, "
                f"pack_id={self.pack_id!r}, "
                f"meta={self.meta!r}, "
                f"source_mtime_ns={self.source_mtime_ns!r}, "
                f"source_size={self.source_size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6646a7245f507a17331db75e0f5b3fe96687de2e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('cache_dir', True, True, None, True, False, None, False, None), 'instance', 'value', F"
            "alse), (('fallback_dir', True, True, None, True, False, None, False, None), 'instance', 'value', False), ("
            "('shared_cache_dir', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('sh"
            "ared_cache_read_only', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('"
            "use_bundled', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('bundled_d"
            "ir', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('target_cpu_caps', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False), (('read_only', True, True,"
            " None, True, False, None, False, None), 'instance', 'value', False), (('write_only', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('compress', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', False), (('single_pass', True, True, None, True, False, None, False"
            ", None), 'instance', 'value', False), (('use_profiles', True, True, None, True, False, None, False, None),"
            " 'instance', 'value', False), (('include_modules', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'value', False), (('exclude_modules', True, True, None, True, False, None, False, None), 'instance"
            "', 'value', False), (('min_compile_seconds', True, True, None, True, False, None, False, None), 'instance'"
            ", 'value', False), (('flush_entries', True, True, None, True, False, None, False, None), 'instance', 'valu"
            "e', False), (('flush_bytes', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('compact_threshold', True, True, None, True, False, None, False, None), 'instance', 'value', False), "
            "(('auto_compact', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('max_p"
            "ackage_bytes', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('max_vari"
            "ants', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('epoch', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'value', False), (('epoch_mode', True, True, None, "
            "True, False, None, False, None), 'instance', 'value', False), (('use_reloc_worker', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('worker_preload_cache', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('preload_self', True, True, None, True, False,"
            " None, False, None), 'instance', 'value', False), (('preload_modules', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False), (('preload_workers', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'value', False), (('lazy_compiler', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False),"
            " (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.config', 'CacheConfig'),
    ),
)
def _process_dataclass__6646a7245f507a17331db75e0f5b3fe96687de2e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__auto_compact__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__bundled_dir__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__cache_dir__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__compact_threshold__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__compress__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__epoch__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__epoch_mode__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__exclude_modules__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__fallback_dir__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__flush_bytes__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__flush_entries__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__include_modules__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__lazy_compiler__ = __dc_gen__spec__.fields[28].default
        __dc_gen__init__default__max_package_bytes__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__max_variants__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__min_compile_seconds__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__preload_modules__ = __dc_gen__spec__.fields[26].default
        __dc_gen__init__default__preload_self__ = __dc_gen__spec__.fields[25].default
        __dc_gen__init__default__preload_workers__ = __dc_gen__spec__.fields[27].default
        __dc_gen__init__default__read_only__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__shared_cache_dir__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__shared_cache_read_only__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__single_pass__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__target_cpu_caps__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__use_bundled__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__use_profiles__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__use_reloc_worker__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__worker_preload_cache__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default__write_only__ = __dc_gen__spec__.fields[8].default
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
                    self.cache_dir == other.cache_dir and
                    self.fallback_dir == other.fallback_dir and
                    self.shared_cache_dir == other.shared_cache_dir and
                    self.shared_cache_read_only == other.shared_cache_read_only and
                    self.use_bundled == other.use_bundled and
                    self.bundled_dir == other.bundled_dir and
                    self.target_cpu_caps == other.target_cpu_caps and
                    self.read_only == other.read_only and
                    self.write_only == other.write_only and
                    self.compress == other.compress and
                    self.single_pass == other.single_pass and
                    self.use_profiles == other.use_profiles and
                    self.include_modules == other.include_modules and
                    self.exclude_modules == other.exclude_modules and
                    self.min_compile_seconds == other.min_compile_seconds and
                    self.flush_entries == other.flush_entries and
                    self.flush_bytes == other.flush_bytes and
                    self.compact_threshold == other.compact_threshold and
                    self.auto_compact == other.auto_compact and
                    self.max_package_bytes == other.max_package_bytes and
                    self.max_variants == other.max_variants and
                    self.epoch == other.epoch and
                    self.epoch_mode == other.epoch_mode and
                    self.use_reloc_worker == other.use_reloc_worker and
                    self.worker_preload_cache == other.worker_preload_cache and
                    self.preload_self == other.preload_self and
                    self.preload_modules == other.preload_modules and
                    self.preload_workers == other.preload_workers and
                    self.lazy_compiler == other.lazy_compiler
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cache_dir', 'fallback_dir', 'shared_cache_dir', 'shared_cache_read_only', 'use_bundled', 'bundled_dir', 'target_cpu_caps', 'read_only', 'write_only', 'compress', 'single_pass', 'use_profiles', 'include_modules', 'exclude_modules', 'min_compile_seconds', 'flush_entries', 'flush_bytes', 'compact_threshold', 'auto_compact', 'max_package_bytes', 'max_variants', 'epoch', 'epoch_mode', 'use_reloc_worker', 'worker_preload_cache', 'preload_self', 'preload_modules', 'preload_workers', 'lazy_compiler'))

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
                self.cache_dir,
                self.fallback_dir,
                self.shared_cache_dir,
                self.shared_cache_read_only,
                self.use_bundled,
                self.bundled_dir,
                self.target_cpu_caps,
                self.read_only,
                self.write_only,
                self.compress,
                self.single_pass,
                self.use_profiles,
                self.include_modules,
                self.exclude_modules,
                self.min_compile_seconds,
                self.flush_entries,
                self.flush_bytes,
                self.compact_threshold,
                self.auto_compact,
                self.max_package_bytes,
                self.max_variants,
                self.epoch,
                self.epoch_mode,
                self.use_reloc_worker,
                self.worker_preload_cache,
                self.preload_self,
                self.preload_modules,
                self.preload_workers,
                self.lazy_compiler,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cache_dir=__dc_gen__init__default__cache_dir__,
            fallback_dir=__dc_gen__init__default__fallback_dir__,
            shared_cache_dir=__dc_gen__init__default__shared_cache_dir__,
            shared_cache_read_only=__dc_gen__init__default__shared_cache_read_only__,
            use_bundled=__dc_gen__init__default__use_bundled__,
            bundled_dir=__dc_gen__init__default__bundled_dir__,
            target_cpu_caps=__dc_gen__init__default__target_cpu_caps__,
            read_only=__dc_gen__init__default__read_only__,
            write_only=__dc_gen__init__default__write_only__,
            compress=__dc_gen__init__default__compress__,
            single_pass=__dc_gen__init__default__single_pass__,
            use_profiles=__dc_gen__init__default__use_profiles__,
            include_modules=__dc_gen__init__default__include_modules__,
            exclude_modules=__dc_gen__init__default__exclude_modules__,
            min_compile_seconds=__dc_gen__init__default__min_compile_seconds__,
            flush_entries=__dc_gen__init__default__flush_entries__,
            flush_bytes=__dc_gen__init__default__flush_bytes__,
            compact_threshold=__dc_gen__init__default__compact_threshold__,
            auto_compact=__dc_gen__init__default__auto_compact__,
            max_package_bytes=__dc_gen__init__default__max_package_bytes__,
            max_variants=__dc_gen__init__default__max_variants__,
            epoch=__dc_gen__init__default__epoch__,
            epoch_mode=__dc_gen__init__default__epoch_mode__,
            use_reloc_worker=__dc_gen__init__default__use_reloc_worker__,
            worker_preload_cache=__dc_gen__init__default__worker_preload_cache__,
            preload_self=__dc_gen__init__default__preload_self__,
            preload_modules=__dc_gen__init__default__preload_modules__,
            preload_workers=__dc_gen__init__default__preload_workers__,
            lazy_compiler=__dc_gen__init__default__lazy_compiler__,
        ):
            __dc_gen__object_setattr__(self, 'cache_dir', cache_dir)
            __dc_gen__object_setattr__(self, 'fallback_dir', fallback_dir)
            __dc_gen__object_setattr__(self, 'shared_cache_dir', shared_cache_dir)
            __dc_gen__object_setattr__(self, 'shared_cache_read_only', shared_cache_read_only)
            __dc_gen__object_setattr__(self, 'use_bundled', use_bundled)
            __dc_gen__object_setattr__(self, 'bundled_dir', bundled_dir)
            __dc_gen__object_setattr__(self, 'target_cpu_caps', target_cpu_caps)
            __dc_gen__object_setattr__(self, 'read_only', read_only)
            __dc_gen__object_setattr__(self, 'write_only', write_only)
            __dc_gen__object_setattr__(self, 'compress', compress)
            __dc_gen__object_setattr__(self, 'single_pass', single_pass)
            __dc_gen__object_setattr__(self, 'use_profiles', use_profiles)
            __dc_gen__object_setattr__(self, 'include_modules', include_modules)
            __dc_gen__object_setattr__(self, 'exclude_modules', exclude_modules)
            __dc_gen__object_setattr__(self, 'min_compile_seconds', min_compile_seconds)
            __dc_gen__object_setattr__(self, 'flush_entries', flush_entries)
            __dc_gen__object_setattr__(self, 'flush_bytes', flush_bytes)
            __dc_gen__object_setattr__(self, 'compact_threshold', compact_threshold)
            __dc_gen__object_setattr__(self, 'auto_compact', auto_compact)
            __dc_gen__object_setattr__(self, 'max_package_bytes', max_package_bytes)
            __dc_gen__object_setattr__(self, 'max_variants', max_variants)
            __dc_gen__object_setattr__(self, 'epoch', epoch)
            __dc_gen__object_setattr__(self, 'epoch_mode', epoch_mode)
            __dc_gen__object_setattr__(self, 'use_reloc_worker', use_reloc_worker)
            __dc_gen__object_setattr__(self, 'worker_preload_cache', worker_preload_cache)
            __dc_gen__object_setattr__(self, 'preload_self', preload_self)
            __dc_gen__object_setattr__(self, 'preload_modules', preload_modules)
            __dc_gen__object_setattr__(self, 'preload_workers', preload_workers)
            __dc_gen__object_setattr__(self, 'lazy_compiler', lazy_compiler)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cache_dir',
                'fallback_dir',
                'shared_cache_dir',
                'shared_cache_read_only',
                'use_bundled',
                'bundled_dir',
                'target_cpu_caps',
                'read_only',
                'write_only',
                'compress',
                'single_pass',
                'use_profiles',
                'include_modules',
                'exclude_modules',
                'min_compile_seconds',
                'flush_entries',
                'flush_bytes',
                'compact_threshold',
                'auto_compact',
                'max_package_bytes',
                'max_variants',
                'epoch',
                'epoch_mode',
                'use_reloc_worker',
                'worker_preload_cache',
                'preload_self',
                'preload_modules',
                'preload_workers',
                'lazy_compiler',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cache_dir={self.cache_dir!r}, "
                f"fallback_dir={self.fallback_dir!r}, "
                f"shared_cache_dir={self.shared_cache_dir!r}, "
                f"shared_cache_read_only={self.shared_cache_read_only!r}, "
                f"use_bundled={self.use_bundled!r}, "
                f"bundled_dir={self.bundled_dir!r}, "
                f"target_cpu_caps={self.target_cpu_caps!r}, "
                f"read_only={self.read_only!r}, "
                f"write_only={self.write_only!r}, "
                f"compress={self.compress!r}, "
                f"single_pass={self.single_pass!r}, "
                f"use_profiles={self.use_profiles!r}, "
                f"include_modules={self.include_modules!r}, "
                f"exclude_modules={self.exclude_modules!r}, "
                f"min_compile_seconds={self.min_compile_seconds!r}, "
                f"flush_entries={self.flush_entries!r}, "
                f"flush_bytes={self.flush_bytes!r}, "
                f"compact_threshold={self.compact_threshold!r}, "
                f"auto_compact={self.auto_compact!r}, "
                f"max_package_bytes={self.max_package_bytes!r}, "
                f"max_variants={self.max_variants!r}, "
                f"epoch={self.epoch!r}, "
                f"epoch_mode={self.epoch_mode!r}, "
                f"use_reloc_worker={self.use_reloc_worker!r}, "
                f"worker_preload_cache={self.worker_preload_cache!r}, "
                f"preload_self={self.preload_self!r}, "
                f"preload_modules={self.preload_modules!r}, "
                f"preload_workers={self.preload_workers!r}, "
                f"lazy_compiler={self.lazy_compiler!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='311f20d7395d6de0c8e723d92e38c75a9f47e696',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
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
            " 'factory', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (Fa"
            "lse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.config', 'CacheStats'),
    ),
)
def _process_dataclass__311f20d7395d6de0c8e723d92e38c75a9f47e696():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__hits__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__load_failures__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__load_seconds__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__misses__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__preload_skipped__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__preloaded__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__profile_hits__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__profile_saved__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__save_seconds__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__saved__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__uncacheable__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__factory__load_failure_reasons__ = __dc_gen__spec__.fields[12].default_factory
        __dc_gen__init__factory__uncacheable_reasons__ = __dc_gen__spec__.fields[11].default_factory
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            hits=__dc_gen__init__default__hits__,
            misses=__dc_gen__init__default__misses__,
            load_failures=__dc_gen__init__default__load_failures__,
            saved=__dc_gen__init__default__saved__,
            uncacheable=__dc_gen__init__default__uncacheable__,
            profile_hits=__dc_gen__init__default__profile_hits__,
            profile_saved=__dc_gen__init__default__profile_saved__,
            preloaded=__dc_gen__init__default__preloaded__,
            preload_skipped=__dc_gen__init__default__preload_skipped__,
            load_seconds=__dc_gen__init__default__load_seconds__,
            save_seconds=__dc_gen__init__default__save_seconds__,
            uncacheable_reasons=__dc_gen__HAS_DEFAULT_FACTORY__,
            load_failure_reasons=__dc_gen__HAS_DEFAULT_FACTORY__,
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
            self.uncacheable_reasons = __dc_gen__init__factory__uncacheable_reasons__() if uncacheable_reasons is __dc_gen__HAS_DEFAULT_FACTORY__ else uncacheable_reasons
            self.load_failure_reasons = __dc_gen__init__factory__load_failure_reasons__() if load_failure_reasons is __dc_gen__HAS_DEFAULT_FACTORY__ else load_failure_reasons

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='71abd06f8610ac786d69230ccef7b2b372e8a7fb',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('cur', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('pins_by_id', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), "
            "(('type_by_version', True, True, None, True, False, None, False, None), 'instance', 'value', 'short')), Fa"
            "lse), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.flowtypes', 'FlowTypeCtx'),
    ),
)
def _process_dataclass__71abd06f8610ac786d69230ccef7b2b372e8a7fb():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__type_by_version__ = __dc_gen__spec__.fields[2].default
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
                    self.cur == other.cur and
                    self.pins_by_id == other.pins_by_id and
                    self.type_by_version == other.type_by_version
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            cur,
            pins_by_id,
            type_by_version=__dc_gen__init__default__type_by_version__,
        ):
            self.cur = cur
            self.pins_by_id = pins_by_id
            self.type_by_version = type_by_version

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.cur)) is not None:
                parts.append(f"cur={s}")
            if (s := __dc_gen__short_repr__(self.pins_by_id)) is not None:
                parts.append(f"pins_by_id={s}")
            if (s := __dc_gen__short_repr__(self.type_by_version)) is not None:
                parts.append(f"type_by_version={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='00f6b3bbfd2bb4a5f0dd30ff97e61cedf54780ba',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('arch', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('entry_mo"
            "de', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('direct_entries',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('observed', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('watched_dicts', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('memory_model', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'value', False), (('cpu_caps', True, True, None, True, False, N"
            "one, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (),"
            " False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.keys', 'VariantSpec'),
    ),
)
def _process_dataclass__00f6b3bbfd2bb4a5f0dd30ff97e61cedf54780ba():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cpu_caps__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__memory_model__ = __dc_gen__spec__.fields[6].default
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
                    self.arch == other.arch and
                    self.kind == other.kind and
                    self.entry_mode == other.entry_mode and
                    self.direct_entries == other.direct_entries and
                    self.observed == other.observed and
                    self.watched_dicts == other.watched_dicts and
                    self.memory_model == other.memory_model and
                    self.cpu_caps == other.cpu_caps
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('arch', 'kind', 'entry_mode', 'direct_entries', 'observed', 'watched_dicts', 'memory_model', 'cpu_caps'))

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
                self.arch,
                self.kind,
                self.entry_mode,
                self.direct_entries,
                self.observed,
                self.watched_dicts,
                self.memory_model,
                self.cpu_caps,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            arch,
            kind,
            entry_mode,
            direct_entries,
            observed,
            watched_dicts,
            memory_model=__dc_gen__init__default__memory_model__,
            cpu_caps=__dc_gen__init__default__cpu_caps__,
        ):
            __dc_gen__object_setattr__(self, 'arch', arch)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'entry_mode', entry_mode)
            __dc_gen__object_setattr__(self, 'direct_entries', direct_entries)
            __dc_gen__object_setattr__(self, 'observed', observed)
            __dc_gen__object_setattr__(self, 'watched_dicts', watched_dicts)
            __dc_gen__object_setattr__(self, 'memory_model', memory_model)
            __dc_gen__object_setattr__(self, 'cpu_caps', cpu_caps)

        __dc_gen__set_cls_attr__(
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
                'memory_model',
                'cpu_caps',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"arch={self.arch!r}, "
                f"kind={self.kind!r}, "
                f"entry_mode={self.entry_mode!r}, "
                f"direct_entries={self.direct_entries!r}, "
                f"observed={self.observed!r}, "
                f"watched_dicts={self.watched_dicts!r}, "
                f"memory_model={self.memory_model!r}, "
                f"cpu_caps={self.cpu_caps!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8300ad663a79c9ab978a1ace56f0aba2ce843e41',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('mem', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('metadata', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('a"
            "rtifact', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((F"
            "alse,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.loader', 'LoadedCode'),
    ),
)
def _process_dataclass__8300ad663a79c9ab978a1ace56f0aba2ce843e41():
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
                    self.mem == other.mem and
                    self.metadata == other.metadata and
                    self.artifact == other.artifact
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            mem,
            metadata,
            artifact,
        ):
            self.mem = mem
            self.metadata = metadata
            self.artifact = artifact

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"mem={self.mem!r}")
            if (s := __dc_gen__short_repr__(self.metadata)) is not None:
                parts.append(f"metadata={s}")
            if (s := __dc_gen__short_repr__(self.artifact)) is not None:
                parts.append(f"artifact={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='67e5b9b012abbb20ed43c5187a588e03a269147a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('site_words', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", 'short'), (('body_cells', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('deps', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('deo"
            "pt_rw', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('pt_buf', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('offset', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', False), (('end_offset', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('keepalive', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('add',), (False, False), ("
            "(), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.loader', '_MaterializedPart'),
    ),
)
def _process_dataclass__67e5b9b012abbb20ed43c5187a588e03a269147a():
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
                    self.site_words == other.site_words and
                    self.body_cells == other.body_cells and
                    self.deps == other.deps and
                    self.deopt_rw == other.deopt_rw and
                    self.pt_buf == other.pt_buf and
                    self.offset == other.offset and
                    self.end_offset == other.end_offset and
                    self.keepalive == other.keepalive
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('site_words', 'body_cells', 'deps', 'deopt_rw', 'pt_buf', 'offset', 'end_offset', 'keepalive'))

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
                self.site_words,
                self.body_cells,
                self.deps,
                self.deopt_rw,
                self.pt_buf,
                self.offset,
                self.end_offset,
                self.keepalive,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            site_words,
            body_cells,
            deps,
            deopt_rw,
            pt_buf,
            offset,
            end_offset,
            keepalive,
        ):
            __dc_gen__object_setattr__(self, 'site_words', site_words)
            __dc_gen__object_setattr__(self, 'body_cells', body_cells)
            __dc_gen__object_setattr__(self, 'deps', deps)
            __dc_gen__object_setattr__(self, 'deopt_rw', deopt_rw)
            __dc_gen__object_setattr__(self, 'pt_buf', pt_buf)
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'end_offset', end_offset)
            __dc_gen__object_setattr__(self, 'keepalive', keepalive)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'site_words',
                'body_cells',
                'deps',
                'deopt_rw',
                'pt_buf',
                'offset',
                'end_offset',
                'keepalive',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.site_words)) is not None:
                parts.append(f"site_words={s}")
            if (s := __dc_gen__short_repr__(self.body_cells)) is not None:
                parts.append(f"body_cells={s}")
            if (s := __dc_gen__short_repr__(self.deps)) is not None:
                parts.append(f"deps={s}")
            if (s := __dc_gen__short_repr__(self.deopt_rw)) is not None:
                parts.append(f"deopt_rw={s}")
            if (s := __dc_gen__short_repr__(self.pt_buf)) is not None:
                parts.append(f"pt_buf={s}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"end_offset={self.end_offset!r}")
            if (s := __dc_gen__short_repr__(self.keepalive)) is not None:
                parts.append(f"keepalive={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3e45e1e90b005b3569699a0d7bc96285a4f1c762',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('slot', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('is_u32"
            "', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.mirrewrite', 'RelocConst'),
    ),
)
def _process_dataclass__3e45e1e90b005b3569699a0d7bc96285a4f1c762():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__is_u32__ = __dc_gen__spec__.fields[2].default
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
                    self.slot == other.slot and
                    self.is_u32 == other.is_u32
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value', 'slot', 'is_u32'))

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
                self.slot,
                self.is_u32,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            slot,
            is_u32=__dc_gen__init__default__is_u32__,
        ):
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'slot', slot)
            __dc_gen__object_setattr__(self, 'is_u32', is_u32)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"slot={self.slot!r}, "
                f"is_u32={self.is_u32!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5d18026c93f7b57df31e8675a3463ca17d8132c1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('key', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('subkey'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('flags', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('codec', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False), (('source_relpath', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'missing', False), (('source_mtime_ns', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('source_size', True, True, None, True, False, None,"
            " False, None), 'instance', 'missing', False), (('qualname', True, True, None, True, False, None, False, No"
            "ne), 'instance', 'missing', False), (('payload_off', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'missing', False), (('payload_len', True, True, None, True, False, None, False, None), 'instance"
            "', 'missing', False), (('raw_len', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('payload_crc', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('cpu_caps', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False),"
            " ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.pack', 'PackEntryMeta'),
    ),
)
def _process_dataclass__5d18026c93f7b57df31e8675a3463ca17d8132c1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cpu_caps__ = __dc_gen__spec__.fields[13].default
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
                    self.kind == other.kind and
                    self.key == other.key and
                    self.subkey == other.subkey and
                    self.flags == other.flags and
                    self.codec == other.codec and
                    self.source_relpath == other.source_relpath and
                    self.source_mtime_ns == other.source_mtime_ns and
                    self.source_size == other.source_size and
                    self.qualname == other.qualname and
                    self.payload_off == other.payload_off and
                    self.payload_len == other.payload_len and
                    self.raw_len == other.raw_len and
                    self.payload_crc == other.payload_crc and
                    self.cpu_caps == other.cpu_caps
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('kind', 'key', 'subkey', 'flags', 'codec', 'source_relpath', 'source_mtime_ns', 'source_size', 'qualname', 'payload_off', 'payload_len', 'raw_len', 'payload_crc', 'cpu_caps'))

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
                self.key,
                self.subkey,
                self.flags,
                self.codec,
                self.source_relpath,
                self.source_mtime_ns,
                self.source_size,
                self.qualname,
                self.payload_off,
                self.payload_len,
                self.raw_len,
                self.payload_crc,
                self.cpu_caps,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
            key,
            subkey,
            flags,
            codec,
            source_relpath,
            source_mtime_ns,
            source_size,
            qualname,
            payload_off,
            payload_len,
            raw_len,
            payload_crc,
            cpu_caps=__dc_gen__init__default__cpu_caps__,
        ):
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'key', key)
            __dc_gen__object_setattr__(self, 'subkey', subkey)
            __dc_gen__object_setattr__(self, 'flags', flags)
            __dc_gen__object_setattr__(self, 'codec', codec)
            __dc_gen__object_setattr__(self, 'source_relpath', source_relpath)
            __dc_gen__object_setattr__(self, 'source_mtime_ns', source_mtime_ns)
            __dc_gen__object_setattr__(self, 'source_size', source_size)
            __dc_gen__object_setattr__(self, 'qualname', qualname)
            __dc_gen__object_setattr__(self, 'payload_off', payload_off)
            __dc_gen__object_setattr__(self, 'payload_len', payload_len)
            __dc_gen__object_setattr__(self, 'raw_len', raw_len)
            __dc_gen__object_setattr__(self, 'payload_crc', payload_crc)
            __dc_gen__object_setattr__(self, 'cpu_caps', cpu_caps)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'key',
                'subkey',
                'flags',
                'codec',
                'source_relpath',
                'source_mtime_ns',
                'source_size',
                'qualname',
                'payload_off',
                'payload_len',
                'raw_len',
                'payload_crc',
                'cpu_caps',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"kind={self.kind!r}")
            if (s := __dc_gen__short_repr__(self.key)) is not None:
                parts.append(f"key={s}")
            if (s := __dc_gen__short_repr__(self.subkey)) is not None:
                parts.append(f"subkey={s}")
            parts.append(f"flags={self.flags!r}")
            parts.append(f"codec={self.codec!r}")
            parts.append(f"source_relpath={self.source_relpath!r}")
            parts.append(f"source_mtime_ns={self.source_mtime_ns!r}")
            parts.append(f"source_size={self.source_size!r}")
            parts.append(f"qualname={self.qualname!r}")
            parts.append(f"payload_off={self.payload_off!r}")
            parts.append(f"payload_len={self.payload_len!r}")
            parts.append(f"raw_len={self.raw_len!r}")
            parts.append(f"payload_crc={self.payload_crc!r}")
            parts.append(f"cpu_caps={self.cpu_caps!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='44531cb33a645d4d8d05411fd375e6c157f7a8ba',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('format_ver', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('pack_flags', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('arch', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('epoch', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('created_ns', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('entry_count', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', False), (('file_size', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'missing', False), (('cpu_caps', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), Fal"
            "se, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.pack', 'PackHeader'),
    ),
)
def _process_dataclass__44531cb33a645d4d8d05411fd375e6c157f7a8ba():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cpu_caps__ = __dc_gen__spec__.fields[7].default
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
                    self.format_ver == other.format_ver and
                    self.pack_flags == other.pack_flags and
                    self.arch == other.arch and
                    self.epoch == other.epoch and
                    self.created_ns == other.created_ns and
                    self.entry_count == other.entry_count and
                    self.file_size == other.file_size and
                    self.cpu_caps == other.cpu_caps
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('format_ver', 'pack_flags', 'arch', 'epoch', 'created_ns', 'entry_count', 'file_size', 'cpu_caps'))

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
                self.format_ver,
                self.pack_flags,
                self.arch,
                self.epoch,
                self.created_ns,
                self.entry_count,
                self.file_size,
                self.cpu_caps,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            format_ver,
            pack_flags,
            arch,
            epoch,
            created_ns,
            entry_count,
            file_size,
            cpu_caps=__dc_gen__init__default__cpu_caps__,
        ):
            __dc_gen__object_setattr__(self, 'format_ver', format_ver)
            __dc_gen__object_setattr__(self, 'pack_flags', pack_flags)
            __dc_gen__object_setattr__(self, 'arch', arch)
            __dc_gen__object_setattr__(self, 'epoch', epoch)
            __dc_gen__object_setattr__(self, 'created_ns', created_ns)
            __dc_gen__object_setattr__(self, 'entry_count', entry_count)
            __dc_gen__object_setattr__(self, 'file_size', file_size)
            __dc_gen__object_setattr__(self, 'cpu_caps', cpu_caps)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'format_ver',
                'pack_flags',
                'arch',
                'epoch',
                'created_ns',
                'entry_count',
                'file_size',
                'cpu_caps',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"format_ver={self.format_ver!r}, "
                f"pack_flags={self.pack_flags!r}, "
                f"arch={self.arch!r}, "
                f"epoch={self.epoch!r}, "
                f"created_ns={self.created_ns!r}, "
                f"entry_count={self.entry_count!r}, "
                f"file_size={self.file_size!r}, "
                f"cpu_caps={self.cpu_caps!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e6a177a3dd189d4827cc5c1d7659ccfe9277af54',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('key', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('subkey'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('raw_bytes', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('flags', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False), (('source_relpath', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('source_mtime_ns', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False), (('source_size', True, True, None, True, False, None,"
            " False, None), 'instance', 'value', False), (('qualname', True, True, None, True, False, None, False, None"
            "), 'instance', 'value', False), (('cpu_caps', True, True, None, True, False, None, False, None), 'instance"
            "', 'value', False), (('precompressed_bytes', True, True, None, True, False, None, False, None), 'instance'"
            ", 'value', 'short'), (('precompressed_codec', True, True, None, True, False, None, False, None), 'instance"
            "', 'value', False), (('precompressed_crc', True, True, None, True, False, None, False, None), 'instance', "
            "'value', False), (('precompressed_raw_len', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), "
            "(False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.pack', 'PackWriteItem'),
    ),
)
def _process_dataclass__e6a177a3dd189d4827cc5c1d7659ccfe9277af54():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cpu_caps__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__flags__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__precompressed_bytes__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__precompressed_codec__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__precompressed_crc__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__precompressed_raw_len__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__qualname__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__source_mtime_ns__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__source_relpath__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__source_size__ = __dc_gen__spec__.fields[7].default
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
                    self.kind == other.kind and
                    self.key == other.key and
                    self.subkey == other.subkey and
                    self.raw_bytes == other.raw_bytes and
                    self.flags == other.flags and
                    self.source_relpath == other.source_relpath and
                    self.source_mtime_ns == other.source_mtime_ns and
                    self.source_size == other.source_size and
                    self.qualname == other.qualname and
                    self.cpu_caps == other.cpu_caps and
                    self.precompressed_bytes == other.precompressed_bytes and
                    self.precompressed_codec == other.precompressed_codec and
                    self.precompressed_crc == other.precompressed_crc and
                    self.precompressed_raw_len == other.precompressed_raw_len
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('kind', 'key', 'subkey', 'raw_bytes', 'flags', 'source_relpath', 'source_mtime_ns', 'source_size', 'qualname', 'cpu_caps', 'precompressed_bytes', 'precompressed_codec', 'precompressed_crc', 'precompressed_raw_len'))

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
                self.key,
                self.subkey,
                self.raw_bytes,
                self.flags,
                self.source_relpath,
                self.source_mtime_ns,
                self.source_size,
                self.qualname,
                self.cpu_caps,
                self.precompressed_bytes,
                self.precompressed_codec,
                self.precompressed_crc,
                self.precompressed_raw_len,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
            key,
            subkey,
            raw_bytes,
            flags=__dc_gen__init__default__flags__,
            source_relpath=__dc_gen__init__default__source_relpath__,
            source_mtime_ns=__dc_gen__init__default__source_mtime_ns__,
            source_size=__dc_gen__init__default__source_size__,
            qualname=__dc_gen__init__default__qualname__,
            cpu_caps=__dc_gen__init__default__cpu_caps__,
            precompressed_bytes=__dc_gen__init__default__precompressed_bytes__,
            precompressed_codec=__dc_gen__init__default__precompressed_codec__,
            precompressed_crc=__dc_gen__init__default__precompressed_crc__,
            precompressed_raw_len=__dc_gen__init__default__precompressed_raw_len__,
        ):
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'key', key)
            __dc_gen__object_setattr__(self, 'subkey', subkey)
            __dc_gen__object_setattr__(self, 'raw_bytes', raw_bytes)
            __dc_gen__object_setattr__(self, 'flags', flags)
            __dc_gen__object_setattr__(self, 'source_relpath', source_relpath)
            __dc_gen__object_setattr__(self, 'source_mtime_ns', source_mtime_ns)
            __dc_gen__object_setattr__(self, 'source_size', source_size)
            __dc_gen__object_setattr__(self, 'qualname', qualname)
            __dc_gen__object_setattr__(self, 'cpu_caps', cpu_caps)
            __dc_gen__object_setattr__(self, 'precompressed_bytes', precompressed_bytes)
            __dc_gen__object_setattr__(self, 'precompressed_codec', precompressed_codec)
            __dc_gen__object_setattr__(self, 'precompressed_crc', precompressed_crc)
            __dc_gen__object_setattr__(self, 'precompressed_raw_len', precompressed_raw_len)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'key',
                'subkey',
                'raw_bytes',
                'flags',
                'source_relpath',
                'source_mtime_ns',
                'source_size',
                'qualname',
                'cpu_caps',
                'precompressed_bytes',
                'precompressed_codec',
                'precompressed_crc',
                'precompressed_raw_len',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"kind={self.kind!r}")
            if (s := __dc_gen__short_repr__(self.key)) is not None:
                parts.append(f"key={s}")
            if (s := __dc_gen__short_repr__(self.subkey)) is not None:
                parts.append(f"subkey={s}")
            if (s := __dc_gen__short_repr__(self.raw_bytes)) is not None:
                parts.append(f"raw_bytes={s}")
            parts.append(f"flags={self.flags!r}")
            parts.append(f"source_relpath={self.source_relpath!r}")
            parts.append(f"source_mtime_ns={self.source_mtime_ns!r}")
            parts.append(f"source_size={self.source_size!r}")
            parts.append(f"qualname={self.qualname!r}")
            parts.append(f"cpu_caps={self.cpu_caps!r}")
            if (s := __dc_gen__short_repr__(self.precompressed_bytes)) is not None:
                parts.append(f"precompressed_bytes={s}")
            parts.append(f"precompressed_codec={self.precompressed_codec!r}")
            parts.append(f"precompressed_crc={self.precompressed_crc!r}")
            parts.append(f"precompressed_raw_len={self.precompressed_raw_len!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='71d30905b029b5e3a62102d1ca626a0fe18d6237',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('filename', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('arch', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('epoc"
            "h', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('level', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('pack_id', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Fa"
            "lse), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.pack', 'ParsedPackName'),
    ),
)
def _process_dataclass__71d30905b029b5e3a62102d1ca626a0fe18d6237():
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
                    self.filename == other.filename and
                    self.arch == other.arch and
                    self.epoch == other.epoch and
                    self.level == other.level and
                    self.pack_id == other.pack_id
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('filename', 'arch', 'epoch', 'level', 'pack_id'))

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
                self.arch,
                self.epoch,
                self.level,
                self.pack_id,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            filename,
            arch,
            epoch,
            level,
            pack_id,
        ):
            __dc_gen__object_setattr__(self, 'filename', filename)
            __dc_gen__object_setattr__(self, 'arch', arch)
            __dc_gen__object_setattr__(self, 'epoch', epoch)
            __dc_gen__object_setattr__(self, 'level', level)
            __dc_gen__object_setattr__(self, 'pack_id', pack_id)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'filename',
                'arch',
                'epoch',
                'level',
                'pack_id',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"filename={self.filename!r}, "
                f"arch={self.arch!r}, "
                f"epoch={self.epoch!r}, "
                f"level={self.level!r}, "
                f"pack_id={self.pack_id!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='128f45ea7458d39b631d608c27ac74776e7e07dd',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('mem', True, True, None, True, False, None, False, None), 'instance', 'missing', 'shor"
            "t'), (('md', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('site_p"
            "lans', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('callees', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('callee_big_ints', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('callee_despecialized',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('callee_managed_dic"
            "t', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('callee_splice_r"
            "ev', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('waited_for', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('elapsed', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('saved_ok', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('save_dt', True, True, None, True, False, "
            "None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.persisting', 'CleanRelocData'),
    ),
)
def _process_dataclass__128f45ea7458d39b631d608c27ac74776e7e07dd():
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
                    self.mem == other.mem and
                    self.md == other.md and
                    self.site_plans == other.site_plans and
                    self.callees == other.callees and
                    self.callee_big_ints == other.callee_big_ints and
                    self.callee_despecialized == other.callee_despecialized and
                    self.callee_managed_dict == other.callee_managed_dict and
                    self.callee_splice_rev == other.callee_splice_rev and
                    self.waited_for == other.waited_for and
                    self.elapsed == other.elapsed and
                    self.saved_ok == other.saved_ok and
                    self.save_dt == other.save_dt
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('mem', 'md', 'site_plans', 'callees', 'callee_big_ints', 'callee_despecialized', 'callee_managed_dict', 'callee_splice_rev', 'waited_for', 'elapsed', 'saved_ok', 'save_dt'))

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
                self.mem,
                self.md,
                self.site_plans,
                self.callees,
                self.callee_big_ints,
                self.callee_despecialized,
                self.callee_managed_dict,
                self.callee_splice_rev,
                self.waited_for,
                self.elapsed,
                self.saved_ok,
                self.save_dt,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            mem,
            md,
            site_plans,
            callees,
            callee_big_ints,
            callee_despecialized,
            callee_managed_dict,
            callee_splice_rev,
            waited_for,
            elapsed,
            saved_ok,
            save_dt,
        ):
            __dc_gen__object_setattr__(self, 'mem', mem)
            __dc_gen__object_setattr__(self, 'md', md)
            __dc_gen__object_setattr__(self, 'site_plans', site_plans)
            __dc_gen__object_setattr__(self, 'callees', callees)
            __dc_gen__object_setattr__(self, 'callee_big_ints', callee_big_ints)
            __dc_gen__object_setattr__(self, 'callee_despecialized', callee_despecialized)
            __dc_gen__object_setattr__(self, 'callee_managed_dict', callee_managed_dict)
            __dc_gen__object_setattr__(self, 'callee_splice_rev', callee_splice_rev)
            __dc_gen__object_setattr__(self, 'waited_for', waited_for)
            __dc_gen__object_setattr__(self, 'elapsed', elapsed)
            __dc_gen__object_setattr__(self, 'saved_ok', saved_ok)
            __dc_gen__object_setattr__(self, 'save_dt', save_dt)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'mem',
                'md',
                'site_plans',
                'callees',
                'callee_big_ints',
                'callee_despecialized',
                'callee_managed_dict',
                'callee_splice_rev',
                'waited_for',
                'elapsed',
                'saved_ok',
                'save_dt',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.mem)) is not None:
                parts.append(f"mem={s}")
            if (s := __dc_gen__short_repr__(self.md)) is not None:
                parts.append(f"md={s}")
            if (s := __dc_gen__short_repr__(self.site_plans)) is not None:
                parts.append(f"site_plans={s}")
            if (s := __dc_gen__short_repr__(self.callees)) is not None:
                parts.append(f"callees={s}")
            if (s := __dc_gen__short_repr__(self.callee_big_ints)) is not None:
                parts.append(f"callee_big_ints={s}")
            if (s := __dc_gen__short_repr__(self.callee_despecialized)) is not None:
                parts.append(f"callee_despecialized={s}")
            if (s := __dc_gen__short_repr__(self.callee_managed_dict)) is not None:
                parts.append(f"callee_managed_dict={s}")
            if (s := __dc_gen__short_repr__(self.callee_splice_rev)) is not None:
                parts.append(f"callee_splice_rev={s}")
            if (s := __dc_gen__short_repr__(self.waited_for)) is not None:
                parts.append(f"waited_for={s}")
            parts.append(f"elapsed={self.elapsed!r}")
            parts.append(f"saved_ok={self.saved_ok!r}")
            parts.append(f"save_dt={self.save_dt!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4088d90830fb39075f08a5a165d7570daa7620b3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('target', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('direct_entries', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('memory_model', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'self_enqueue', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('inlin"
            "ing_config', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('profitab"
            "ility', True, True, None, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False"
            ",), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.persisting', 'RelocCompileOptions'),
    ),
)
def _process_dataclass__4088d90830fb39075f08a5a165d7570daa7620b3():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__inlining_config__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__profitability__ = __dc_gen__spec__.fields[5].default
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
                    self.target == other.target and
                    self.direct_entries == other.direct_entries and
                    self.memory_model == other.memory_model and
                    self.self_enqueue == other.self_enqueue and
                    self.inlining_config == other.inlining_config and
                    self.profitability == other.profitability
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('target', 'direct_entries', 'memory_model', 'self_enqueue', 'inlining_config', 'profitability'))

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
                self.direct_entries,
                self.memory_model,
                self.self_enqueue,
                self.inlining_config,
                self.profitability,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            target,
            direct_entries,
            memory_model,
            self_enqueue,
            inlining_config=__dc_gen__init__default__inlining_config__,
            profitability=__dc_gen__init__default__profitability__,
        ):
            __dc_gen__object_setattr__(self, 'target', target)
            __dc_gen__object_setattr__(self, 'direct_entries', direct_entries)
            __dc_gen__object_setattr__(self, 'memory_model', memory_model)
            __dc_gen__object_setattr__(self, 'self_enqueue', self_enqueue)
            __dc_gen__object_setattr__(self, 'inlining_config', inlining_config)
            __dc_gen__object_setattr__(self, 'profitability', profitability)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'target',
                'direct_entries',
                'memory_model',
                'self_enqueue',
                'inlining_config',
                'profitability',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.target)) is not None:
                parts.append(f"target={s}")
            parts.append(f"direct_entries={self.direct_entries!r}")
            parts.append(f"memory_model={self.memory_model!r}")
            parts.append(f"self_enqueue={self.self_enqueue!r}")
            if (s := __dc_gen__short_repr__(self.inlining_config)) is not None:
                parts.append(f"inlining_config={s}")
            if (s := __dc_gen__short_repr__(self.profitability)) is not None:
                parts.append(f"profitability={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='44f298bfc744806d9e198050f1e187406a338e81',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('artifact', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('site_plans', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('callees', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('callee_b"
            "ig_ints', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('callee_desp"
            "ecialized', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('callee_ma"
            "naged_dict', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('callee_s"
            "plice_rev', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('waited_fo"
            "r', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), 'short'), ((False,)"
            ", (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.persisting', '_ScratchRelocData'),
    ),
)
def _process_dataclass__44f298bfc744806d9e198050f1e187406a338e81():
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
                    self.artifact == other.artifact and
                    self.site_plans == other.site_plans and
                    self.callees == other.callees and
                    self.callee_big_ints == other.callee_big_ints and
                    self.callee_despecialized == other.callee_despecialized and
                    self.callee_managed_dict == other.callee_managed_dict and
                    self.callee_splice_rev == other.callee_splice_rev and
                    self.waited_for == other.waited_for
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('artifact', 'site_plans', 'callees', 'callee_big_ints', 'callee_despecialized', 'callee_managed_dict', 'callee_splice_rev', 'waited_for'))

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
                self.artifact,
                self.site_plans,
                self.callees,
                self.callee_big_ints,
                self.callee_despecialized,
                self.callee_managed_dict,
                self.callee_splice_rev,
                self.waited_for,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            artifact,
            site_plans,
            callees,
            callee_big_ints,
            callee_despecialized,
            callee_managed_dict,
            callee_splice_rev,
            waited_for,
        ):
            __dc_gen__object_setattr__(self, 'artifact', artifact)
            __dc_gen__object_setattr__(self, 'site_plans', site_plans)
            __dc_gen__object_setattr__(self, 'callees', callees)
            __dc_gen__object_setattr__(self, 'callee_big_ints', callee_big_ints)
            __dc_gen__object_setattr__(self, 'callee_despecialized', callee_despecialized)
            __dc_gen__object_setattr__(self, 'callee_managed_dict', callee_managed_dict)
            __dc_gen__object_setattr__(self, 'callee_splice_rev', callee_splice_rev)
            __dc_gen__object_setattr__(self, 'waited_for', waited_for)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'artifact',
                'site_plans',
                'callees',
                'callee_big_ints',
                'callee_despecialized',
                'callee_managed_dict',
                'callee_splice_rev',
                'waited_for',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.artifact)) is not None:
                parts.append(f"artifact={s}")
            if (s := __dc_gen__short_repr__(self.site_plans)) is not None:
                parts.append(f"site_plans={s}")
            if (s := __dc_gen__short_repr__(self.callees)) is not None:
                parts.append(f"callees={s}")
            if (s := __dc_gen__short_repr__(self.callee_big_ints)) is not None:
                parts.append(f"callee_big_ints={s}")
            if (s := __dc_gen__short_repr__(self.callee_despecialized)) is not None:
                parts.append(f"callee_despecialized={s}")
            if (s := __dc_gen__short_repr__(self.callee_managed_dict)) is not None:
                parts.append(f"callee_managed_dict={s}")
            if (s := __dc_gen__short_repr__(self.callee_splice_rev)) is not None:
                parts.append(f"callee_splice_rev={s}")
            if (s := __dc_gen__short_repr__(self.waited_for)) is not None:
                parts.append(f"waited_for={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e8488e4ca62fc0db3ab17666dbd630588794b487',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cell', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'CellContentsRef'),
    ),
)
def _process_dataclass__e8488e4ca62fc0db3ab17666dbd630588794b487():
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
                    self.cell == other.cell
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cell',))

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
                self.cell,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cell,
        ):
            __dc_gen__object_setattr__(self, 'cell', cell)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cell={self.cell!r}"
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
        ('paal.hir.vault.refs', 'CodeConstRef'),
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
        ('paal.hir.vault.refs', 'CodeNameRef'),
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
    installer_sha1='8a3f7a26dd7e5843348e26c6a3b04e71f6a909ab',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('owner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('key', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'DictItemRef'),
    ),
)
def _process_dataclass__8a3f7a26dd7e5843348e26c6a3b04e71f6a909ab():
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
                    self.owner == other.owner and
                    self.key == other.key
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('owner', 'key'))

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
                self.owner,
                self.key,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            owner,
            key,
        ):
            __dc_gen__object_setattr__(self, 'owner', owner)
            __dc_gen__object_setattr__(self, 'key', key)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"owner={self.owner!r}, "
                f"key={self.key!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bd0c51b43a65bb571ce2fe4863b65848edc32689',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('func', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('index', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ("
            "(False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'FuncClosureCellRef'),
    ),
)
def _process_dataclass__bd0c51b43a65bb571ce2fe4863b65848edc32689():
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
                    self.func == other.func and
                    self.index == other.index
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('func', 'index'))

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
                self.func,
                self.index,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func,
            index,
        ):
            __dc_gen__object_setattr__(self, 'func', func)
            __dc_gen__object_setattr__(self, 'index', index)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func={self.func!r}, "
                f"index={self.index!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='032b4af06e0762232e4e638192f1b478147d46b8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('func', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('expected_digest', True, True, None, True, False, None, False, None), 'instance', 'value', False)), F"
            "alse), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), ("
            "None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'FuncCodeRef'),
    ),
)
def _process_dataclass__032b4af06e0762232e4e638192f1b478147d46b8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__expected_digest__ = __dc_gen__spec__.fields[1].default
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
                    self.func == other.func and
                    self.expected_digest == other.expected_digest
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('func', 'expected_digest'))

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
                self.func,
                self.expected_digest,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func,
            expected_digest=__dc_gen__init__default__expected_digest__,
        ):
            __dc_gen__object_setattr__(self, 'func', func)
            __dc_gen__object_setattr__(self, 'expected_digest', expected_digest)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func={self.func!r}, "
                f"expected_digest={self.expected_digest!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e7701510b51ea5947968c908a063ff3d37884a9b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('func', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'FuncDefaultsRef'),
        ('paal.hir.vault.refs', 'FuncKwDefaultsRef'),
    ),
)
def _process_dataclass__e7701510b51ea5947968c908a063ff3d37884a9b():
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
                    self.func == other.func
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('func',))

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
                self.func,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func,
        ):
            __dc_gen__object_setattr__(self, 'func', func)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func={self.func!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='70ed0a00ed00e61c76f1c81f31338ca372176d68',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('owner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ("
            "(False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'InstanceSlotAttrRef'),
    ),
)
def _process_dataclass__70ed0a00ed00e61c76f1c81f31338ca372176d68():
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
                    self.owner == other.owner and
                    self.attr == other.attr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('owner', 'attr'))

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
                self.owner,
                self.attr,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            owner,
            attr,
        ):
            __dc_gen__object_setattr__(self, 'owner', owner)
            __dc_gen__object_setattr__(self, 'attr', attr)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"owner={self.owner!r}, "
                f"attr={self.attr!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8fbd1586c60ebe0f9d81db7c31f281b1d9dc8eb1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('module', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'ModuleAttrRef'),
    ),
)
def _process_dataclass__8fbd1586c60ebe0f9d81db7c31f281b1d9dc8eb1():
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
                    self.module == other.module and
                    self.name == other.name
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('module', 'name'))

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
                self.module,
                self.name,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            module,
            name,
        ):
            __dc_gen__object_setattr__(self, 'module', module)
            __dc_gen__object_setattr__(self, 'name', name)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"module={self.module!r}, "
                f"name={self.name!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='827150bbadfd1d8ee98b6ec0402df4d44f90e352',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('module', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (N"
            "one,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'ModuleDictRef'),
        ('paal.hir.vault.refs', 'ModuleRef'),
    ),
)
def _process_dataclass__827150bbadfd1d8ee98b6ec0402df4d44f90e352():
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
                    self.module == other.module
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('module',))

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
                self.module,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            module,
        ):
            __dc_gen__object_setattr__(self, 'module', module)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"module={self.module!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='acd4b7d379737f07a45a11332394fe1c403470f9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('inner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (No"
            "ne,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'ObjTypeRef'),
    ),
)
def _process_dataclass__acd4b7d379737f07a45a11332394fe1c403470f9():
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
                    self.inner == other.inner
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('inner',))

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
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            inner,
        ):
            __dc_gen__object_setattr__(self, 'inner', inner)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"inner={self.inner!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='89c2379cc2390a190501ec58d18b7079bbe7c115',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('from_builtins', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fal"
            "se), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'OwnGlobalAttrRef'),
    ),
)
def _process_dataclass__89c2379cc2390a190501ec58d18b7079bbe7c115():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__from_builtins__ = __dc_gen__spec__.fields[1].default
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
                    self.from_builtins == other.from_builtins
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'from_builtins'))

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
                self.from_builtins,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            from_builtins=__dc_gen__init__default__from_builtins__,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'from_builtins', from_builtins)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"from_builtins={self.from_builtins!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7180737b64d4342d21a5454d02fe097e460339f4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('data', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'PrimitiveRef'),
    ),
)
def _process_dataclass__7180737b64d4342d21a5454d02fe097e460339f4():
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
                    self.data == other.data
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('kind', 'data'))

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
                self.data,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
            data,
        ):
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'data', data)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"data={self.data!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d60643cfec4888173533662335091ed424a82686',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('module', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('qualname', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('un"
            "wrap', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,),"
            " (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'QualnameRef'),
    ),
)
def _process_dataclass__d60643cfec4888173533662335091ed424a82686():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__unwrap__ = __dc_gen__spec__.fields[2].default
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
                    self.module == other.module and
                    self.qualname == other.qualname and
                    self.unwrap == other.unwrap
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('module', 'qualname', 'unwrap'))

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
                self.module,
                self.qualname,
                self.unwrap,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            module,
            qualname,
            unwrap=__dc_gen__init__default__unwrap__,
        ):
            __dc_gen__object_setattr__(self, 'module', module)
            __dc_gen__object_setattr__(self, 'qualname', qualname)
            __dc_gen__object_setattr__(self, 'unwrap', unwrap)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"module={self.module!r}, "
                f"qualname={self.qualname!r}, "
                f"unwrap={self.unwrap!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3be7e65c4dd52d02f04b1c4e98fea4f1a189b7b9',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('code', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('own_globals', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (("
            "'own_builtins', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('cache"
            "', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short')), False), ((False,),"
            " (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'ResolveContext'),
    ),
)
def _process_dataclass__3be7e65c4dd52d02f04b1c4e98fea4f1a189b7b9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__own_builtins__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__own_globals__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__cache__ = __dc_gen__spec__.fields[3].default_factory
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
                    self.code == other.code and
                    self.own_globals == other.own_globals and
                    self.own_builtins == other.own_builtins and
                    self.cache == other.cache
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            code,
            own_globals=__dc_gen__init__default__own_globals__,
            own_builtins=__dc_gen__init__default__own_builtins__,
            cache=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.code = code
            self.own_globals = own_globals
            self.own_builtins = own_builtins
            self.cache = __dc_gen__init__factory__cache__() if cache is __dc_gen__HAS_DEFAULT_FACTORY__ else cache

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"code={self.code!r}")
            if (s := __dc_gen__short_repr__(self.own_globals)) is not None:
                parts.append(f"own_globals={s}")
            if (s := __dc_gen__short_repr__(self.own_builtins)) is not None:
                parts.append(f"own_builtins={s}")
            if (s := __dc_gen__short_repr__(self.cache)) is not None:
                parts.append(f"cache={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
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
        ('paal.hir.vault.refs', 'SingletonRef'),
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
    installer_sha1='c8f58ffde8d8d3b12c70132ab49a0aa5136b0ad6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('owner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('index', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'TupleItemRef'),
    ),
)
def _process_dataclass__c8f58ffde8d8d3b12c70132ab49a0aa5136b0ad6():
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
                    self.owner == other.owner and
                    self.index == other.index
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('owner', 'index'))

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
                self.owner,
                self.index,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            owner,
            index,
        ):
            __dc_gen__object_setattr__(self, 'owner', owner)
            __dc_gen__object_setattr__(self, 'index', index)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"owner={self.owner!r}, "
                f"index={self.index!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='aa0bcbbfe7fcbbc46f036527e41d70240c49589d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('owner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('unwrap'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.refs', 'TypeAttrRef'),
    ),
)
def _process_dataclass__aa0bcbbfe7fcbbc46f036527e41d70240c49589d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__unwrap__ = __dc_gen__spec__.fields[2].default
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
                    self.owner == other.owner and
                    self.attr == other.attr and
                    self.unwrap == other.unwrap
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('owner', 'attr', 'unwrap'))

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
                self.owner,
                self.attr,
                self.unwrap,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            owner,
            attr,
            unwrap=__dc_gen__init__default__unwrap__,
        ):
            __dc_gen__object_setattr__(self, 'owner', owner)
            __dc_gen__object_setattr__(self, 'attr', attr)
            __dc_gen__object_setattr__(self, 'unwrap', unwrap)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"owner={self.owner!r}, "
                f"attr={self.attr!r}, "
                f"unwrap={self.unwrap!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ef8cfab93040a29d9e63e741423d1104a36e34bd',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('sym', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('addr_map', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (("
            "'validations', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('reco"
            "rds', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('record_by_op'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('op_version_slots'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('op_extra_imms', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('pin_refs', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('watch_dicts_refs', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', 'or_none'), (('obj_by_id', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('set_none',"
            "), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.reloccommon', '_Analysis'),
    ),
)
def _process_dataclass__ef8cfab93040a29d9e63e741423d1104a36e34bd():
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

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

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.sym)) is not None:
                parts.append(f"sym={s}")
            if (s := __dc_gen__short_repr__(self.addr_map)) is not None:
                parts.append(f"addr_map={s}")
            if (s := __dc_gen__short_repr__(self.validations)) is not None:
                parts.append(f"validations={s}")
            if (s := __dc_gen__short_repr__(self.records)) is not None:
                parts.append(f"records={s}")
            if (s := __dc_gen__short_repr__(self.record_by_op)) is not None:
                parts.append(f"record_by_op={s}")
            if (s := __dc_gen__short_repr__(self.op_version_slots)) is not None:
                parts.append(f"op_version_slots={s}")
            if (s := __dc_gen__short_repr__(self.op_extra_imms)) is not None:
                parts.append(f"op_extra_imms={s}")
            if (s := __dc_gen__short_repr__(self.pin_refs)) is not None:
                parts.append(f"pin_refs={s}")
            if (v := self.watch_dicts_refs) is not None:
                parts.append(f"watch_dicts_refs={v!r}")
            if (s := __dc_gen__short_repr__(self.obj_by_id)) is not None:
                parts.append(f"obj_by_id={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2a9fd9f5db54ce28c3f1c4ad7b46ec7258f51815',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('relpath', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('mtime_ns', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('size'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.routing', 'SourceProvenance'),
    ),
)
def _process_dataclass__2a9fd9f5db54ce28c3f1c4ad7b46ec7258f51815():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__mtime_ns__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__relpath__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__size__ = __dc_gen__spec__.fields[2].default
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
                    self.relpath == other.relpath and
                    self.mtime_ns == other.mtime_ns and
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('relpath', 'mtime_ns', 'size'))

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
                self.relpath,
                self.mtime_ns,
                self.size,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            relpath=__dc_gen__init__default__relpath__,
            mtime_ns=__dc_gen__init__default__mtime_ns__,
            size=__dc_gen__init__default__size__,
        ):
            __dc_gen__object_setattr__(self, 'relpath', relpath)
            __dc_gen__object_setattr__(self, 'mtime_ns', mtime_ns)
            __dc_gen__object_setattr__(self, 'size', size)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'relpath',
                'mtime_ns',
                'size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"relpath={self.relpath!r}, "
                f"mtime_ns={self.mtime_ns!r}, "
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='de3ef864826425175f648a296e347c8a0e846b6b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('cache_dir', True, True, None, True, True, None, False, None), 'instance', 'value', Fal"
            "se), (('fallback_dir', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('s"
            "hared_cache_dir', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('shared"
            "_cache_read_only', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('use_b"
            "undled', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('bundled_dir', T"
            "rue, True, None, True, True, None, False, None), 'instance', 'value', False), (('store', True, True, None,"
            " True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, Fa"
            "lse), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.routing', 'VaultRouterConfig'),
    ),
)
def _process_dataclass__de3ef864826425175f648a296e347c8a0e846b6b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__bundled_dir__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__cache_dir__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__fallback_dir__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__shared_cache_dir__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__shared_cache_read_only__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__store__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__use_bundled__ = __dc_gen__spec__.fields[4].default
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
                    self.cache_dir == other.cache_dir and
                    self.fallback_dir == other.fallback_dir and
                    self.shared_cache_dir == other.shared_cache_dir and
                    self.shared_cache_read_only == other.shared_cache_read_only and
                    self.use_bundled == other.use_bundled and
                    self.bundled_dir == other.bundled_dir and
                    self.store == other.store
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cache_dir', 'fallback_dir', 'shared_cache_dir', 'shared_cache_read_only', 'use_bundled', 'bundled_dir', 'store'))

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
                self.cache_dir,
                self.fallback_dir,
                self.shared_cache_dir,
                self.shared_cache_read_only,
                self.use_bundled,
                self.bundled_dir,
                self.store,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            cache_dir=__dc_gen__init__default__cache_dir__,
            fallback_dir=__dc_gen__init__default__fallback_dir__,
            shared_cache_dir=__dc_gen__init__default__shared_cache_dir__,
            shared_cache_read_only=__dc_gen__init__default__shared_cache_read_only__,
            use_bundled=__dc_gen__init__default__use_bundled__,
            bundled_dir=__dc_gen__init__default__bundled_dir__,
            store=__dc_gen__init__default__store__,
        ):
            __dc_gen__object_setattr__(self, 'cache_dir', cache_dir)
            __dc_gen__object_setattr__(self, 'fallback_dir', fallback_dir)
            __dc_gen__object_setattr__(self, 'shared_cache_dir', shared_cache_dir)
            __dc_gen__object_setattr__(self, 'shared_cache_read_only', shared_cache_read_only)
            __dc_gen__object_setattr__(self, 'use_bundled', use_bundled)
            __dc_gen__object_setattr__(self, 'bundled_dir', bundled_dir)
            __dc_gen__object_setattr__(self, 'store', store)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cache_dir',
                'fallback_dir',
                'shared_cache_dir',
                'shared_cache_read_only',
                'use_bundled',
                'bundled_dir',
                'store',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cache_dir={self.cache_dir!r}, "
                f"fallback_dir={self.fallback_dir!r}, "
                f"shared_cache_dir={self.shared_cache_dir!r}, "
                f"shared_cache_read_only={self.shared_cache_read_only!r}, "
                f"use_bundled={self.use_bundled!r}, "
                f"bundled_dir={self.bundled_dir!r}, "
                f"store={self.store!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0d58d689b3a459f5ee81096767595e19968b877a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('ctx', True, True, None, True, False, None, False, None), 'instance', 'missing', 'shor"
            "t'), (('helpers', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('s"
            "ite_word_addrs', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('su"
            "btype_table_addrs', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (("
            "'body_cells', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('deps'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('live_records', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('extra_pins', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('deopt_table_addr', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.slotrules', 'SlotResolveCtx'),
    ),
)
def _process_dataclass__0d58d689b3a459f5ee81096767595e19968b877a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__deopt_table_addr__ = __dc_gen__spec__.fields[8].default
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('ctx', 'helpers', 'site_word_addrs', 'subtype_table_addrs', 'body_cells', 'deps', 'live_records', 'extra_pins', 'deopt_table_addr'))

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

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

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
            deopt_table_addr=__dc_gen__init__default__deopt_table_addr__,
        ):
            __dc_gen__object_setattr__(self, 'ctx', ctx)
            __dc_gen__object_setattr__(self, 'helpers', helpers)
            __dc_gen__object_setattr__(self, 'site_word_addrs', site_word_addrs)
            __dc_gen__object_setattr__(self, 'subtype_table_addrs', subtype_table_addrs)
            __dc_gen__object_setattr__(self, 'body_cells', body_cells)
            __dc_gen__object_setattr__(self, 'deps', deps)
            __dc_gen__object_setattr__(self, 'live_records', live_records)
            __dc_gen__object_setattr__(self, 'extra_pins', extra_pins)
            __dc_gen__object_setattr__(self, 'deopt_table_addr', deopt_table_addr)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.ctx)) is not None:
                parts.append(f"ctx={s}")
            if (s := __dc_gen__short_repr__(self.helpers)) is not None:
                parts.append(f"helpers={s}")
            if (s := __dc_gen__short_repr__(self.site_word_addrs)) is not None:
                parts.append(f"site_word_addrs={s}")
            if (s := __dc_gen__short_repr__(self.subtype_table_addrs)) is not None:
                parts.append(f"subtype_table_addrs={s}")
            if (s := __dc_gen__short_repr__(self.body_cells)) is not None:
                parts.append(f"body_cells={s}")
            if (s := __dc_gen__short_repr__(self.deps)) is not None:
                parts.append(f"deps={s}")
            if (s := __dc_gen__short_repr__(self.live_records)) is not None:
                parts.append(f"live_records={s}")
            if (s := __dc_gen__short_repr__(self.extra_pins)) is not None:
                parts.append(f"extra_pins={s}")
            parts.append(f"deopt_table_addr={self.deopt_table_addr!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9a1872750111618e88088028d49672876dc4e6ff',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('flush_entries', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False), (('flush_bytes', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('fsync', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,"
            "), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.store', 'PackBatchConfig'),
    ),
)
def _process_dataclass__9a1872750111618e88088028d49672876dc4e6ff():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__flush_bytes__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__flush_entries__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__fsync__ = __dc_gen__spec__.fields[2].default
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
                    self.flush_entries == other.flush_entries and
                    self.flush_bytes == other.flush_bytes and
                    self.fsync == other.fsync
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('flush_entries', 'flush_bytes', 'fsync'))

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
                self.flush_entries,
                self.flush_bytes,
                self.fsync,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            flush_entries=__dc_gen__init__default__flush_entries__,
            flush_bytes=__dc_gen__init__default__flush_bytes__,
            fsync=__dc_gen__init__default__fsync__,
        ):
            __dc_gen__object_setattr__(self, 'flush_entries', flush_entries)
            __dc_gen__object_setattr__(self, 'flush_bytes', flush_bytes)
            __dc_gen__object_setattr__(self, 'fsync', fsync)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'flush_entries',
                'flush_bytes',
                'fsync',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"flush_entries={self.flush_entries!r}, "
                f"flush_bytes={self.flush_bytes!r}, "
                f"fsync={self.fsync!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c440810ac3634b5551b00813a3f63a87883d0867',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('compact_threshold', True, True, None, True, True, None, False, None), 'instance', 'val"
            "ue', False), (('auto_compact', True, True, None, True, True, None, False, None), 'instance', 'value', Fals"
            "e), (('max_bytes', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('max_v"
            "ariants', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,"
            "), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.store', 'PackCompactionConfig'),
    ),
)
def _process_dataclass__c440810ac3634b5551b00813a3f63a87883d0867():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__auto_compact__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__compact_threshold__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__max_bytes__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__max_variants__ = __dc_gen__spec__.fields[3].default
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
                    self.compact_threshold == other.compact_threshold and
                    self.auto_compact == other.auto_compact and
                    self.max_bytes == other.max_bytes and
                    self.max_variants == other.max_variants
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('compact_threshold', 'auto_compact', 'max_bytes', 'max_variants'))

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
                self.compact_threshold,
                self.auto_compact,
                self.max_bytes,
                self.max_variants,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            compact_threshold=__dc_gen__init__default__compact_threshold__,
            auto_compact=__dc_gen__init__default__auto_compact__,
            max_bytes=__dc_gen__init__default__max_bytes__,
            max_variants=__dc_gen__init__default__max_variants__,
        ):
            __dc_gen__object_setattr__(self, 'compact_threshold', compact_threshold)
            __dc_gen__object_setattr__(self, 'auto_compact', auto_compact)
            __dc_gen__object_setattr__(self, 'max_bytes', max_bytes)
            __dc_gen__object_setattr__(self, 'max_variants', max_variants)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'compact_threshold',
                'auto_compact',
                'max_bytes',
                'max_variants',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"compact_threshold={self.compact_threshold!r}, "
                f"auto_compact={self.auto_compact!r}, "
                f"max_bytes={self.max_bytes!r}, "
                f"max_variants={self.max_variants!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b5328fd85accde279f2a64ae6e9001b01ff43767',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('identity', True, True, None, True, True, None, False, None), 'instance', 'value', Fals"
            "e), (('batch', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('compactio"
            "n', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('read_only', True, Tr"
            "ue, None, True, True, None, False, None), 'instance', 'value', False), (('compress', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False)"
            ", ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.store', 'PackStoreConfig'),
    ),
)
def _process_dataclass__b5328fd85accde279f2a64ae6e9001b01ff43767():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__batch__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__compaction__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__compress__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__identity__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__read_only__ = __dc_gen__spec__.fields[3].default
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
                    self.identity == other.identity and
                    self.batch == other.batch and
                    self.compaction == other.compaction and
                    self.read_only == other.read_only and
                    self.compress == other.compress
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('identity', 'batch', 'compaction', 'read_only', 'compress'))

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
                self.identity,
                self.batch,
                self.compaction,
                self.read_only,
                self.compress,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            identity=__dc_gen__init__default__identity__,
            batch=__dc_gen__init__default__batch__,
            compaction=__dc_gen__init__default__compaction__,
            read_only=__dc_gen__init__default__read_only__,
            compress=__dc_gen__init__default__compress__,
        ):
            __dc_gen__object_setattr__(self, 'identity', identity)
            __dc_gen__object_setattr__(self, 'batch', batch)
            __dc_gen__object_setattr__(self, 'compaction', compaction)
            __dc_gen__object_setattr__(self, 'read_only', read_only)
            __dc_gen__object_setattr__(self, 'compress', compress)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'identity',
                'batch',
                'compaction',
                'read_only',
                'compress',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"identity={self.identity!r}, "
                f"batch={self.batch!r}, "
                f"compaction={self.compaction!r}, "
                f"read_only={self.read_only!r}, "
                f"compress={self.compress!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d0758d79eb8859372f262b5f70850b27e35db3be',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, True, False, False, None, False, False, False, False,"
            " False, False), ((('arch', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('cpu_caps', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('epoch', Tr"
            "ue, True, None, True, True, None, False, None), 'instance', 'value', False), (('epoch_mode', True, True, N"
            "one, True, True, None, False, None), 'instance', 'value', False), (('pkg_root_dir', True, True, None, True"
            ", True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False),"
            " ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.store', 'PackStoreIdentity'),
    ),
)
def _process_dataclass__d0758d79eb8859372f262b5f70850b27e35db3be():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__arch__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__cpu_caps__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__epoch__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__epoch_mode__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__pkg_root_dir__ = __dc_gen__spec__.fields[4].default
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
                    self.arch == other.arch and
                    self.cpu_caps == other.cpu_caps and
                    self.epoch == other.epoch and
                    self.epoch_mode == other.epoch_mode and
                    self.pkg_root_dir == other.pkg_root_dir
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('arch', 'cpu_caps', 'epoch', 'epoch_mode', 'pkg_root_dir'))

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
                self.arch,
                self.cpu_caps,
                self.epoch,
                self.epoch_mode,
                self.pkg_root_dir,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            arch=__dc_gen__init__default__arch__,
            cpu_caps=__dc_gen__init__default__cpu_caps__,
            epoch=__dc_gen__init__default__epoch__,
            epoch_mode=__dc_gen__init__default__epoch_mode__,
            pkg_root_dir=__dc_gen__init__default__pkg_root_dir__,
        ):
            __dc_gen__object_setattr__(self, 'arch', arch)
            __dc_gen__object_setattr__(self, 'cpu_caps', cpu_caps)
            __dc_gen__object_setattr__(self, 'epoch', epoch)
            __dc_gen__object_setattr__(self, 'epoch_mode', epoch_mode)
            __dc_gen__object_setattr__(self, 'pkg_root_dir', pkg_root_dir)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'arch',
                'cpu_caps',
                'epoch',
                'epoch_mode',
                'pkg_root_dir',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"arch={self.arch!r}, "
                f"cpu_caps={self.cpu_caps!r}, "
                f"epoch={self.epoch!r}, "
                f"epoch_mode={self.epoch_mode!r}, "
                f"pkg_root_dir={self.pkg_root_dir!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b0652ccb714710f0a274a7a64eecfa6a8a75c7f0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('epoch', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('arch', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('code_e"
            "xtra_index', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('parts', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('cpu_caps', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.stubs_cache', 'CachedStubBundle'),
    ),
)
def _process_dataclass__b0652ccb714710f0a274a7a64eecfa6a8a75c7f0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cpu_caps__ = __dc_gen__spec__.fields[4].default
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
                    self.epoch == other.epoch and
                    self.arch == other.arch and
                    self.code_extra_index == other.code_extra_index and
                    self.parts == other.parts and
                    self.cpu_caps == other.cpu_caps
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('epoch', 'arch', 'code_extra_index', 'parts', 'cpu_caps'))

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
                self.epoch,
                self.arch,
                self.code_extra_index,
                self.parts,
                self.cpu_caps,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            epoch,
            arch,
            code_extra_index,
            parts,
            cpu_caps=__dc_gen__init__default__cpu_caps__,
        ):
            __dc_gen__object_setattr__(self, 'epoch', epoch)
            __dc_gen__object_setattr__(self, 'arch', arch)
            __dc_gen__object_setattr__(self, 'code_extra_index', code_extra_index)
            __dc_gen__object_setattr__(self, 'parts', parts)
            __dc_gen__object_setattr__(self, 'cpu_caps', cpu_caps)

        __dc_gen__set_cls_attr__(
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
                'cpu_caps',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"epoch={self.epoch!r}")
            parts.append(f"arch={self.arch!r}")
            parts.append(f"code_extra_index={self.code_extra_index!r}")
            if (s := __dc_gen__short_repr__(self.parts)) is not None:
                parts.append(f"parts={s}")
            parts.append(f"cpu_caps={self.cpu_caps!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='083f55522d4e3a0af18a0471e20c98611d15105f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('text', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('pt_of"
            "fset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('patch_slots', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('arm64_relocs', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('"
            "add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.stubs_cache', 'CachedStubPart'),
    ),
)
def _process_dataclass__083f55522d4e3a0af18a0471e20c98611d15105f():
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
                    self.text == other.text and
                    self.pt_offset == other.pt_offset and
                    self.patch_slots == other.patch_slots and
                    self.arm64_relocs == other.arm64_relocs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('name', 'text', 'pt_offset', 'patch_slots', 'arm64_relocs'))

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
                self.text,
                self.pt_offset,
                self.patch_slots,
                self.arm64_relocs,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            text,
            pt_offset,
            patch_slots,
            arm64_relocs,
        ):
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'text', text)
            __dc_gen__object_setattr__(self, 'pt_offset', pt_offset)
            __dc_gen__object_setattr__(self, 'patch_slots', patch_slots)
            __dc_gen__object_setattr__(self, 'arm64_relocs', arm64_relocs)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"name={self.name!r}")
            if (s := __dc_gen__short_repr__(self.text)) is not None:
                parts.append(f"text={s}")
            parts.append(f"pt_offset={self.pt_offset!r}")
            if (s := __dc_gen__short_repr__(self.patch_slots)) is not None:
                parts.append(f"patch_slots={s}")
            if (s := __dc_gen__short_repr__(self.arm64_relocs)) is not None:
                parts.append(f"arm64_relocs={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='895a4b8cec795cbfd563514076b133b9618d0092',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('callable_ref', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('flags', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'is_method', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('has_cls'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ()"
            ", ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'CTargetCheck'),
    ),
)
def _process_dataclass__895a4b8cec795cbfd563514076b133b9618d0092():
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
                    self.callable_ref == other.callable_ref and
                    self.flags == other.flags and
                    self.is_method == other.is_method and
                    self.has_cls == other.has_cls
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('callable_ref', 'flags', 'is_method', 'has_cls'))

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
                self.callable_ref,
                self.flags,
                self.is_method,
                self.has_cls,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            callable_ref,
            flags,
            is_method,
            has_cls,
        ):
            __dc_gen__object_setattr__(self, 'callable_ref', callable_ref)
            __dc_gen__object_setattr__(self, 'flags', flags)
            __dc_gen__object_setattr__(self, 'is_method', is_method)
            __dc_gen__object_setattr__(self, 'has_cls', has_cls)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"callable_ref={self.callable_ref!r}, "
                f"flags={self.flags!r}, "
                f"is_method={self.is_method!r}, "
                f"has_cls={self.has_cls!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c1f309e9005b4cd6767150e2028c1cff709f1593',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cell', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('expected', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False)"
            ", ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'CellValueCheck'),
    ),
)
def _process_dataclass__c1f309e9005b4cd6767150e2028c1cff709f1593():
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
                    self.cell == other.cell and
                    self.expected == other.expected
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cell', 'expected'))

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
                self.cell,
                self.expected,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cell,
            expected,
        ):
            __dc_gen__object_setattr__(self, 'cell', cell)
            __dc_gen__object_setattr__(self, 'expected', expected)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cell={self.cell!r}, "
                f"expected={self.expected!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='48339b5a2f5fb191d1b4ca0fc75cdb462016718b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('attr', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('expected', True, True, "
            "None, True, False, None, False, None), 'instance', 'value', False), (('by_value', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False), (('flag', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'value', False), (('extra_ref', True, True, None, True, False, None, False, None), "
            "'instance', 'value', False), (('extra_str', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False), (('expected_code_digest', True, True, None, True, False, None, False, None), 'instance',"
            " 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), "
            "(False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'ClassAttrCheck'),
    ),
)
def _process_dataclass__48339b5a2f5fb191d1b4ca0fc75cdb462016718b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__by_value__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__expected__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__expected_code_digest__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__extra_ref__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__extra_str__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__flag__ = __dc_gen__spec__.fields[5].default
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
                    self.cls == other.cls and
                    self.attr == other.attr and
                    self.expected == other.expected and
                    self.by_value == other.by_value and
                    self.flag == other.flag and
                    self.extra_ref == other.extra_ref and
                    self.extra_str == other.extra_str and
                    self.expected_code_digest == other.expected_code_digest
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('kind', 'cls', 'attr', 'expected', 'by_value', 'flag', 'extra_ref', 'extra_str', 'expected_code_digest'))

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
                self.cls,
                self.attr,
                self.expected,
                self.by_value,
                self.flag,
                self.extra_ref,
                self.extra_str,
                self.expected_code_digest,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
            cls,
            attr,
            expected=__dc_gen__init__default__expected__,
            by_value=__dc_gen__init__default__by_value__,
            flag=__dc_gen__init__default__flag__,
            extra_ref=__dc_gen__init__default__extra_ref__,
            extra_str=__dc_gen__init__default__extra_str__,
            expected_code_digest=__dc_gen__init__default__expected_code_digest__,
        ):
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'attr', attr)
            __dc_gen__object_setattr__(self, 'expected', expected)
            __dc_gen__object_setattr__(self, 'by_value', by_value)
            __dc_gen__object_setattr__(self, 'flag', flag)
            __dc_gen__object_setattr__(self, 'extra_ref', extra_ref)
            __dc_gen__object_setattr__(self, 'extra_str', extra_str)
            __dc_gen__object_setattr__(self, 'expected_code_digest', expected_code_digest)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'kind',
                'cls',
                'attr',
                'expected',
                'by_value',
                'flag',
                'extra_ref',
                'extra_str',
                'expected_code_digest',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}, "
                f"cls={self.cls!r}, "
                f"attr={self.attr!r}, "
                f"expected={self.expected!r}, "
                f"by_value={self.by_value!r}, "
                f"flag={self.flag!r}, "
                f"extra_ref={self.extra_ref!r}, "
                f"extra_str={self.extra_str!r}, "
                f"expected_code_digest={self.expected_code_digest!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='56d1c70bf2a9b5159e8de4ed89c1ca8b8a9de351',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('via_objec"
            "t_delattr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('valid_offset', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add'"
            ",), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'DeletePlanCheck'),
    ),
)
def _process_dataclass__56d1c70bf2a9b5159e8de4ed89c1ca8b8a9de351():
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
                    self.attr == other.attr and
                    self.via_object_delattr == other.via_object_delattr and
                    self.offset == other.offset and
                    self.valid_offset == other.valid_offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'attr', 'via_object_delattr', 'offset', 'valid_offset'))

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
                self.attr,
                self.via_object_delattr,
                self.offset,
                self.valid_offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
            via_object_delattr,
            offset,
            valid_offset,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'attr', attr)
            __dc_gen__object_setattr__(self, 'via_object_delattr', via_object_delattr)
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'valid_offset', valid_offset)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='354335100d98867aaf87e9b47a215635099013e1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('plan_kind"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('valid_offset', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('tuple_index', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('has_default', True, True, None, True, False, "
            "None, False, None), 'instance', 'value', False), (('default', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False), (('member_kind', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'value', False), (('require_generic_getattr', True, True, None, True, False, None, False, None),"
            " 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), ()"
            ", (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'FieldPlanCheck'),
    ),
)
def _process_dataclass__354335100d98867aaf87e9b47a215635099013e1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__default__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__has_default__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__member_kind__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__require_generic_getattr__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__tuple_index__ = __dc_gen__spec__.fields[5].default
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
                    self.attr == other.attr and
                    self.plan_kind == other.plan_kind and
                    self.offset == other.offset and
                    self.valid_offset == other.valid_offset and
                    self.tuple_index == other.tuple_index and
                    self.has_default == other.has_default and
                    self.default == other.default and
                    self.member_kind == other.member_kind and
                    self.require_generic_getattr == other.require_generic_getattr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'attr', 'plan_kind', 'offset', 'valid_offset', 'tuple_index', 'has_default', 'default', 'member_kind', 'require_generic_getattr'))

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
                self.attr,
                self.plan_kind,
                self.offset,
                self.valid_offset,
                self.tuple_index,
                self.has_default,
                self.default,
                self.member_kind,
                self.require_generic_getattr,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
            plan_kind,
            offset,
            valid_offset,
            tuple_index=__dc_gen__init__default__tuple_index__,
            has_default=__dc_gen__init__default__has_default__,
            default=__dc_gen__init__default__default__,
            member_kind=__dc_gen__init__default__member_kind__,
            require_generic_getattr=__dc_gen__init__default__require_generic_getattr__,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'attr', attr)
            __dc_gen__object_setattr__(self, 'plan_kind', plan_kind)
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'valid_offset', valid_offset)
            __dc_gen__object_setattr__(self, 'tuple_index', tuple_index)
            __dc_gen__object_setattr__(self, 'has_default', has_default)
            __dc_gen__object_setattr__(self, 'default', default)
            __dc_gen__object_setattr__(self, 'member_kind', member_kind)
            __dc_gen__object_setattr__(self, 'require_generic_getattr', require_generic_getattr)

        __dc_gen__set_cls_attr__(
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
                'require_generic_getattr',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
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
                f"member_kind={self.member_kind!r}, "
                f"require_generic_getattr={self.require_generic_getattr!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='87e4df27e666e72fb57a6dbdd7a810ca92d2b58d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('func', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('expected_digest', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('has_defaults', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('def"
            "aults', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('has_kwdefault"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kwdefaults', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('own', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'missing', False), (('require_version', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'FuncCheck'),
    ),
)
def _process_dataclass__87e4df27e666e72fb57a6dbdd7a810ca92d2b58d():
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('func', 'expected_digest', 'has_defaults', 'defaults', 'has_kwdefaults', 'kwdefaults', 'own', 'require_version'))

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
                self.func,
                self.expected_digest,
                self.has_defaults,
                self.defaults,
                self.has_kwdefaults,
                self.kwdefaults,
                self.own,
                self.require_version,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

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
            __dc_gen__object_setattr__(self, 'func', func)
            __dc_gen__object_setattr__(self, 'expected_digest', expected_digest)
            __dc_gen__object_setattr__(self, 'has_defaults', has_defaults)
            __dc_gen__object_setattr__(self, 'defaults', defaults)
            __dc_gen__object_setattr__(self, 'has_kwdefaults', has_kwdefaults)
            __dc_gen__object_setattr__(self, 'kwdefaults', kwdefaults)
            __dc_gen__object_setattr__(self, 'own', own)
            __dc_gen__object_setattr__(self, 'require_version', require_version)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fe73960956e71afc5edddc544e8adafaa1347e81',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'GetSetCheck'),
    ),
)
def _process_dataclass__fe73960956e71afc5edddc544e8adafaa1347e81():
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
                    self.attr == other.attr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'attr'))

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
                self.attr,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'attr', attr)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"attr={self.attr!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b528924faf71f2813e170f433c4f8386efec226d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('globals_dict', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('builtins_dict', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('expec"
            "ted', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,)"
            ", (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'GlobalValueCheck'),
    ),
)
def _process_dataclass__b528924faf71f2813e170f433c4f8386efec226d():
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
                    self.globals_dict == other.globals_dict and
                    self.builtins_dict == other.builtins_dict and
                    self.name == other.name and
                    self.expected == other.expected
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('globals_dict', 'builtins_dict', 'name', 'expected'))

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
                self.globals_dict,
                self.builtins_dict,
                self.name,
                self.expected,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            globals_dict,
            builtins_dict,
            name,
            expected,
        ):
            __dc_gen__object_setattr__(self, 'globals_dict', globals_dict)
            __dc_gen__object_setattr__(self, 'builtins_dict', builtins_dict)
            __dc_gen__object_setattr__(self, 'name', name)
            __dc_gen__object_setattr__(self, 'expected', expected)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"globals_dict={self.globals_dict!r}, "
                f"builtins_dict={self.builtins_dict!r}, "
                f"name={self.name!r}, "
                f"expected={self.expected!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='64db9d8f378e7ac97a9346fdc0ab19cae8997dc3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('obj', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ",), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'ImmortalCheck'),
    ),
)
def _process_dataclass__64db9d8f378e7ac97a9346fdc0ab19cae8997dc3():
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
                    self.obj == other.obj
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('obj',))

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
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            obj,
        ):
            __dc_gen__object_setattr__(self, 'obj', obj)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"obj={self.obj!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2e39a88a4996c830a76c39c975a8044e76652492',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('keys', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'InlineKeysPreseed'),
    ),
)
def _process_dataclass__2e39a88a4996c830a76c39c975a8044e76652492():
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
                    self.keys == other.keys
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'keys'))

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
                self.keys,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            keys,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'keys', keys)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"keys={self.keys!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='043b2852def2a3e08ca3ae5e7c0b247b76599dd2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('wrapper_ref', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'LruCacheCheck'),
    ),
)
def _process_dataclass__043b2852def2a3e08ca3ae5e7c0b247b76599dd2():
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
                    self.wrapper_ref == other.wrapper_ref
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('wrapper_ref',))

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
                self.wrapper_ref,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            wrapper_ref,
        ):
            __dc_gen__object_setattr__(self, 'wrapper_ref', wrapper_ref)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"wrapper_ref={self.wrapper_ref!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e22790bc29be150c0d5bc1588c229b509911eaae',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('dict_offs"
            "et', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,),"
            " (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'NoDictCheck'),
    ),
)
def _process_dataclass__e22790bc29be150c0d5bc1588c229b509911eaae():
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
                    self.attr == other.attr and
                    self.dict_offset == other.dict_offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'attr', 'dict_offset'))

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
                self.attr,
                self.dict_offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
            dict_offset,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'attr', attr)
            __dc_gen__object_setattr__(self, 'dict_offset', dict_offset)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"attr={self.attr!r}, "
                f"dict_offset={self.dict_offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f04b3bcc96aaf5a10b0c790cbac3f1a215f817a9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('nfields',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('has_meta', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('has_cell', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'missing', False), (('cell_is_setattr', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'RecordCtorCheck'),
    ),
)
def _process_dataclass__f04b3bcc96aaf5a10b0c790cbac3f1a215f817a9():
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
                    self.kind == other.kind and
                    self.nfields == other.nfields and
                    self.has_meta == other.has_meta and
                    self.has_cell == other.has_cell and
                    self.cell_is_setattr == other.cell_is_setattr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'kind', 'nfields', 'has_meta', 'has_cell', 'cell_is_setattr'))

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
                self.kind,
                self.nfields,
                self.has_meta,
                self.has_cell,
                self.cell_is_setattr,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            kind,
            nfields,
            has_meta,
            has_cell,
            cell_is_setattr,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'nfields', nfields)
            __dc_gen__object_setattr__(self, 'has_meta', has_meta)
            __dc_gen__object_setattr__(self, 'has_cell', has_cell)
            __dc_gen__object_setattr__(self, 'cell_is_setattr', cell_is_setattr)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0452fdbb12fa5697cec6c658b15767d1cc8c5d01',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'RuntimeSetupCheck'),
    ),
)
def _process_dataclass__0452fdbb12fa5697cec6c658b15767d1cc8c5d01():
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
                    self.kind == other.kind
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('kind',))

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
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            kind,
        ):
            __dc_gen__object_setattr__(self, 'kind', kind)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"kind={self.kind!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d4feae6fa28226b70485fbe520be56d55ded9253',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('via_objec"
            "t_setattr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('slot', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('offset', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('member_kind', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), (False, False"
            "), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'StorePlanCheck'),
    ),
)
def _process_dataclass__d4feae6fa28226b70485fbe520be56d55ded9253():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__member_kind__ = __dc_gen__spec__.fields[5].default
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
                    self.attr == other.attr and
                    self.via_object_setattr == other.via_object_setattr and
                    self.slot == other.slot and
                    self.offset == other.offset and
                    self.member_kind == other.member_kind
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'attr', 'via_object_setattr', 'slot', 'offset', 'member_kind'))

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
                self.attr,
                self.via_object_setattr,
                self.slot,
                self.offset,
                self.member_kind,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
            via_object_setattr,
            slot,
            offset,
            member_kind=__dc_gen__init__default__member_kind__,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'attr', attr)
            __dc_gen__object_setattr__(self, 'via_object_setattr', via_object_setattr)
            __dc_gen__object_setattr__(self, 'slot', slot)
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'member_kind', member_kind)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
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

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4795864154b2a4ea399cb7217d1bfcd04d16cdf6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('require_immutable', True, True, None, True, False, None, False, None), 'instance', 'value', False), ("
            "('require_ctor_alloc', True, True, None, True, False, None, False, None), 'instance', 'value', False)), Fa"
            "lse), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'TypeCheck'),
    ),
)
def _process_dataclass__4795864154b2a4ea399cb7217d1bfcd04d16cdf6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__require_ctor_alloc__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__require_immutable__ = __dc_gen__spec__.fields[1].default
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
                    self.require_immutable == other.require_immutable and
                    self.require_ctor_alloc == other.require_ctor_alloc
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'require_immutable', 'require_ctor_alloc'))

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
                self.require_immutable,
                self.require_ctor_alloc,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            require_immutable=__dc_gen__init__default__require_immutable__,
            require_ctor_alloc=__dc_gen__init__default__require_ctor_alloc__,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'require_immutable', require_immutable)
            __dc_gen__object_setattr__(self, 'require_ctor_alloc', require_ctor_alloc)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cls',
                'require_immutable',
                'require_ctor_alloc',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"require_immutable={self.require_immutable!r}, "
                f"require_ctor_alloc={self.require_ctor_alloc!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2ccbe8724f30f12ef6d7d742ff8078a95148948c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('valid_off"
            "set', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,)"
            ", (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'UnshadowedCheck'),
    ),
)
def _process_dataclass__2ccbe8724f30f12ef6d7d742ff8078a95148948c():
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
                    self.attr == other.attr and
                    self.valid_offset == other.valid_offset
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('cls', 'attr', 'valid_offset'))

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
                self.attr,
                self.valid_offset,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            cls,
            attr,
            valid_offset,
        ):
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'attr', attr)
            __dc_gen__object_setattr__(self, 'valid_offset', valid_offset)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cls={self.cls!r}, "
                f"attr={self.attr!r}, "
                f"valid_offset={self.valid_offset!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ea9c8be12bd454afb1ecd6ee8e224aba55f9696c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('target', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('expected', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fals"
            "e), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.vault.validation', 'ValueEqualCheck'),
    ),
)
def _process_dataclass__ea9c8be12bd454afb1ecd6ee8e224aba55f9696c():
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
                    self.target == other.target and
                    self.expected == other.expected
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('target', 'expected'))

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
                self.expected,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            target,
            expected,
        ):
            __dc_gen__object_setattr__(self, 'target', target)
            __dc_gen__object_setattr__(self, 'expected', expected)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"target={self.target!r}, "
                f"expected={self.expected!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
