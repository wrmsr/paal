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
    installer_sha1='24e197d39c1c33ea91f3735da1dd11b4d8ebe6e0',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('instructions', True, True, None, True, False, None, False, None), 'instance', 'missi"
            "ng', 'short'), (('uops', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'"
            "), (('families', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('ps"
            "eudos', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('labels', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('opmap', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', 'short'), (('have_arg', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('min_instrumented', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('set_none',), (False, "
            "False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'Analysis'),
    ),
)
def _process_dataclass__24e197d39c1c33ea91f3735da1dd11b4d8ebe6e0():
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
                    self.instructions == other.instructions and
                    self.uops == other.uops and
                    self.families == other.families and
                    self.pseudos == other.pseudos and
                    self.labels == other.labels and
                    self.opmap == other.opmap and
                    self.have_arg == other.have_arg and
                    self.min_instrumented == other.min_instrumented
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            instructions,
            uops,
            families,
            pseudos,
            labels,
            opmap,
            have_arg,
            min_instrumented,
        ):
            self.instructions = instructions
            self.uops = uops
            self.families = families
            self.pseudos = pseudos
            self.labels = labels
            self.opmap = opmap
            self.have_arg = have_arg
            self.min_instrumented = min_instrumented

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'instructions',
                'uops',
                'families',
                'pseudos',
                'labels',
                'opmap',
                'have_arg',
                'min_instrumented',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.instructions)) is not None:
                parts.append(f"instructions={s}")
            if (s := __dc_gen__short_repr__(self.uops)) is not None:
                parts.append(f"uops={s}")
            if (s := __dc_gen__short_repr__(self.families)) is not None:
                parts.append(f"families={s}")
            if (s := __dc_gen__short_repr__(self.pseudos)) is not None:
                parts.append(f"pseudos={s}")
            if (s := __dc_gen__short_repr__(self.labels)) is not None:
                parts.append(f"labels={s}")
            if (s := __dc_gen__short_repr__(self.opmap)) is not None:
                parts.append(f"opmap={s}")
            parts.append(f"have_arg={self.have_arg!r}")
            parts.append(f"min_instrumented={self.min_instrumented!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a3a3041d376ff94d8411a3ba37fdf9525ec4b4c9',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'CacheEntry'),
    ),
)
def _process_dataclass__a3a3041d376ff94d8411a3ba37fdf9525ec4b4c9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            size,
        ):
            self.name = name
            self.size = size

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
    installer_sha1='4a32bf8d1d01748a1b7199711439b1468b859609',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('stmt', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('call', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kills'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ()"
            ", ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'EscapingCall'),
    ),
)
def _process_dataclass__4a32bf8d1d01748a1b7199711439b1468b859609():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.call == other.call and
                    self.kills == other.kills
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            stmt,
            call,
            kills,
        ):
            self.stmt = stmt
            self.call = call
            self.kills = kills

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'stmt',
                'call',
                'kills',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"stmt={self.stmt!r}, "
                f"call={self.call!r}, "
                f"kills={self.kills!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e02d04e24c8215f5a0fc6199b419f15a0e2d9d57',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('member"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False), ((False,)"
            ", (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'Family'),
    ),
)
def _process_dataclass__e02d04e24c8215f5a0fc6199b419f15a0e2d9d57():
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
                    self.name == other.name and
                    self.size == other.size and
                    self.members == other.members
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            size,
            members,
        ):
            self.name = name
            self.size = size
            self.members = members

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'size',
                'members',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"name={self.name!r}")
            parts.append(f"size={self.size!r}")
            if (s := __dc_gen__short_repr__(self.members)) is not None:
                parts.append(f"members={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='13c0b1053af2139dfb9323063fdc766094887fc0',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('where', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('parts"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('_properties', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('is_target', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'value', False), (('family', True, True, None, True,"
            " False, None, False, None), 'instance', 'value', 'short'), (('opcode', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'Instruction'),
    ),
)
def _process_dataclass__13c0b1053af2139dfb9323063fdc766094887fc0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__family__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__is_target__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__opcode__ = __dc_gen__spec__.fields[6].default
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
                    self.where == other.where and
                    self.name == other.name and
                    self.parts == other.parts and
                    self._properties == other._properties and
                    self.is_target == other.is_target and
                    self.family == other.family and
                    self.opcode == other.opcode
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            where,
            name,
            parts,
            _properties,
            is_target=__dc_gen__init__default__is_target__,
            family=__dc_gen__init__default__family__,
            opcode=__dc_gen__init__default__opcode__,
        ):
            self.where = where
            self.name = name
            self.parts = parts
            self._properties = _properties
            self.is_target = is_target
            self.family = family
            self.opcode = opcode

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'where',
                'name',
                'parts',
                '_properties',
                'is_target',
                'family',
                'opcode',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"where={self.where!r}")
            parts.append(f"name={self.name!r}")
            if (s := __dc_gen__short_repr__(self.parts)) is not None:
                parts.append(f"parts={s}")
            if (s := __dc_gen__short_repr__(self._properties)) is not None:
                parts.append(f"_properties={s}")
            parts.append(f"is_target={self.is_target!r}")
            if (s := __dc_gen__short_repr__(self.family)) is not None:
                parts.append(f"family={s}")
            parts.append(f"opcode={self.opcode!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8cf69e04fce27f2d5e44234967c11b377725b33b',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('escaping_calls', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', 'short'), (('escapes', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('error_with_pop', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('error_without_pop', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('deopts', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('deopts_p"
            "eriodic', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('oparg', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('jumps', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', False), (('eval_breaker', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False), (('needs_this', True, True, None, True, False,"
            " None, False, None), 'instance', 'missing', False), (('always_exits', True, True, None, True, False, None,"
            " False, None), 'instance', 'missing', False), (('sync_sp', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'missing', False), (('uses_co_consts', True, True, None, True, False, None, False, None), "
            "'instance', 'missing', False), (('uses_co_names', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'missing', False), (('uses_locals', True, True, None, True, False, None, False, None), 'instance', "
            "'missing', False), (('has_free', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('side_exit', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('side_exit_at_end', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'pure', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('uses_opcode',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('needs_guard_ip', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('unpredictable_jump', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('records_value', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('tier', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', False), (('const_oparg', True, True, None, True, False, "
            "None, False, None), 'instance', 'value', False), (('needs_prev', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'value', False), (('no_save_ip', True, True, None, True, False, None, False, None), "
            "'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False)"
            ", (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'Properties'),
    ),
)
def _process_dataclass__8cf69e04fce27f2d5e44234967c11b377725b33b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__const_oparg__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default__needs_prev__ = __dc_gen__spec__.fields[25].default
        __dc_gen__init__default__no_save_ip__ = __dc_gen__spec__.fields[26].default
        __dc_gen__init__default__tier__ = __dc_gen__spec__.fields[23].default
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
                    self.escaping_calls == other.escaping_calls and
                    self.escapes == other.escapes and
                    self.error_with_pop == other.error_with_pop and
                    self.error_without_pop == other.error_without_pop and
                    self.deopts == other.deopts and
                    self.deopts_periodic == other.deopts_periodic and
                    self.oparg == other.oparg and
                    self.jumps == other.jumps and
                    self.eval_breaker == other.eval_breaker and
                    self.needs_this == other.needs_this and
                    self.always_exits == other.always_exits and
                    self.sync_sp == other.sync_sp and
                    self.uses_co_consts == other.uses_co_consts and
                    self.uses_co_names == other.uses_co_names and
                    self.uses_locals == other.uses_locals and
                    self.has_free == other.has_free and
                    self.side_exit == other.side_exit and
                    self.side_exit_at_end == other.side_exit_at_end and
                    self.pure == other.pure and
                    self.uses_opcode == other.uses_opcode and
                    self.needs_guard_ip == other.needs_guard_ip and
                    self.unpredictable_jump == other.unpredictable_jump and
                    self.records_value == other.records_value and
                    self.tier == other.tier and
                    self.const_oparg == other.const_oparg and
                    self.needs_prev == other.needs_prev and
                    self.no_save_ip == other.no_save_ip
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            escaping_calls,
            escapes,
            error_with_pop,
            error_without_pop,
            deopts,
            deopts_periodic,
            oparg,
            jumps,
            eval_breaker,
            needs_this,
            always_exits,
            sync_sp,
            uses_co_consts,
            uses_co_names,
            uses_locals,
            has_free,
            side_exit,
            side_exit_at_end,
            pure,
            uses_opcode,
            needs_guard_ip,
            unpredictable_jump,
            records_value,
            tier=__dc_gen__init__default__tier__,
            const_oparg=__dc_gen__init__default__const_oparg__,
            needs_prev=__dc_gen__init__default__needs_prev__,
            no_save_ip=__dc_gen__init__default__no_save_ip__,
        ):
            self.escaping_calls = escaping_calls
            self.escapes = escapes
            self.error_with_pop = error_with_pop
            self.error_without_pop = error_without_pop
            self.deopts = deopts
            self.deopts_periodic = deopts_periodic
            self.oparg = oparg
            self.jumps = jumps
            self.eval_breaker = eval_breaker
            self.needs_this = needs_this
            self.always_exits = always_exits
            self.sync_sp = sync_sp
            self.uses_co_consts = uses_co_consts
            self.uses_co_names = uses_co_names
            self.uses_locals = uses_locals
            self.has_free = has_free
            self.side_exit = side_exit
            self.side_exit_at_end = side_exit_at_end
            self.pure = pure
            self.uses_opcode = uses_opcode
            self.needs_guard_ip = needs_guard_ip
            self.unpredictable_jump = unpredictable_jump
            self.records_value = records_value
            self.tier = tier
            self.const_oparg = const_oparg
            self.needs_prev = needs_prev
            self.no_save_ip = no_save_ip

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'escaping_calls',
                'escapes',
                'error_with_pop',
                'error_without_pop',
                'deopts',
                'deopts_periodic',
                'oparg',
                'jumps',
                'eval_breaker',
                'needs_this',
                'always_exits',
                'sync_sp',
                'uses_co_consts',
                'uses_co_names',
                'uses_locals',
                'has_free',
                'side_exit',
                'side_exit_at_end',
                'pure',
                'uses_opcode',
                'needs_guard_ip',
                'unpredictable_jump',
                'records_value',
                'tier',
                'const_oparg',
                'needs_prev',
                'no_save_ip',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.escaping_calls)) is not None:
                parts.append(f"escaping_calls={s}")
            parts.append(f"escapes={self.escapes!r}")
            parts.append(f"error_with_pop={self.error_with_pop!r}")
            parts.append(f"error_without_pop={self.error_without_pop!r}")
            parts.append(f"deopts={self.deopts!r}")
            parts.append(f"deopts_periodic={self.deopts_periodic!r}")
            parts.append(f"oparg={self.oparg!r}")
            parts.append(f"jumps={self.jumps!r}")
            parts.append(f"eval_breaker={self.eval_breaker!r}")
            parts.append(f"needs_this={self.needs_this!r}")
            parts.append(f"always_exits={self.always_exits!r}")
            parts.append(f"sync_sp={self.sync_sp!r}")
            parts.append(f"uses_co_consts={self.uses_co_consts!r}")
            parts.append(f"uses_co_names={self.uses_co_names!r}")
            parts.append(f"uses_locals={self.uses_locals!r}")
            parts.append(f"has_free={self.has_free!r}")
            parts.append(f"side_exit={self.side_exit!r}")
            parts.append(f"side_exit_at_end={self.side_exit_at_end!r}")
            parts.append(f"pure={self.pure!r}")
            parts.append(f"uses_opcode={self.uses_opcode!r}")
            parts.append(f"needs_guard_ip={self.needs_guard_ip!r}")
            parts.append(f"unpredictable_jump={self.unpredictable_jump!r}")
            parts.append(f"records_value={self.records_value!r}")
            parts.append(f"tier={self.tier!r}")
            parts.append(f"const_oparg={self.const_oparg!r}")
            parts.append(f"needs_prev={self.needs_prev!r}")
            parts.append(f"no_save_ip={self.no_save_ip!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b2690d8a4092b28b08e62b51b13878194678ebd9',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('stack', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('targe"
            "ts', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('as_sequence', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('flags', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('opcode', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'PseudoInstruction'),
    ),
)
def _process_dataclass__b2690d8a4092b28b08e62b51b13878194678ebd9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__opcode__ = __dc_gen__spec__.fields[5].default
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
                    self.stack == other.stack and
                    self.targets == other.targets and
                    self.as_sequence == other.as_sequence and
                    self.flags == other.flags and
                    self.opcode == other.opcode
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            stack,
            targets,
            as_sequence,
            flags,
            opcode=__dc_gen__init__default__opcode__,
        ):
            self.name = name
            self.stack = stack
            self.targets = targets
            self.as_sequence = as_sequence
            self.flags = flags
            self.opcode = opcode

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'stack',
                'targets',
                'as_sequence',
                'flags',
                'opcode',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"name={self.name!r}")
            parts.append(f"stack={self.stack!r}")
            if (s := __dc_gen__short_repr__(self.targets)) is not None:
                parts.append(f"targets={s}")
            parts.append(f"as_sequence={self.as_sequence!r}")
            parts.append(f"flags={self.flags!r}")
            parts.append(f"opcode={self.opcode!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9d547d5decc5d9085839f177440a2fce3b34fda2',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('size', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'Skip'),
    ),
)
def _process_dataclass__9d547d5decc5d9085839f177440a2fce3b34fda2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            size,
        ):
            self.size = size

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e0fafb3e15f3c96887d518349ef4f2ca374ba0cc',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('inputs', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('outputs', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fal"
            "se), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)"
            ", (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'StackEffect'),
    ),
)
def _process_dataclass__e0fafb3e15f3c96887d518349ef4f2ca374ba0cc():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.inputs == other.inputs and
                    self.outputs == other.outputs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            inputs,
            outputs,
        ):
            self.inputs = inputs
            self.outputs = outputs

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'inputs',
                'outputs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"inputs={self.inputs!r}, "
                f"outputs={self.outputs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6b87c2e3c1816c53ccbfb9e27188b028fa2285e5',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('peek',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False), (('used', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (F"
            "alse, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'StackItem'),
    ),
)
def _process_dataclass__6b87c2e3c1816c53ccbfb9e27188b028fa2285e5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__peek__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__used__ = __dc_gen__spec__.fields[3].default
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
                    self.size == other.size and
                    self.peek == other.peek and
                    self.used == other.used
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            size,
            peek=__dc_gen__init__default__peek__,
            used=__dc_gen__init__default__used__,
        ):
            self.name = name
            self.size = size
            self.peek = peek
            self.used = used

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'size',
                'peek',
                'used',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"size={self.size!r}, "
                f"peek={self.peek!r}, "
                f"used={self.used!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d9ce61bf8b26549e96434046335868302a3cf5ba',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('context', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ann"
            "otations', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('stack', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('caches', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('local_stores', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', 'short'), (('body', True, True, None, True, False, N"
            "one, False, None), 'instance', 'missing', 'short'), (('properties', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'missing', 'short'), (('_size', True, True, None, True, False, None, False, None)"
            ", 'instance', 'value', False), (('implicitly_created', True, True, None, True, False, None, False, None), "
            "'instance', 'value', False), (('replicated', True, True, None, True, False, None, False, None), 'instance'"
            ", 'factory', False), (('replicates', True, True, None, True, False, None, False, None), 'instance', 'value"
            "', 'short'), (('instruction_size', True, True, None, True, False, None, False, None), 'instance', 'value',"
            " False)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (Fal"
            "se,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.analyzer', 'Uop'),
    ),
)
def _process_dataclass__d9ce61bf8b26549e96434046335868302a3cf5ba():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___size__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__implicitly_created__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__instruction_size__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__replicates__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__factory__replicated__ = __dc_gen__spec__.fields[10].default_factory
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
                    self.context == other.context and
                    self.annotations == other.annotations and
                    self.stack == other.stack and
                    self.caches == other.caches and
                    self.local_stores == other.local_stores and
                    self.body == other.body and
                    self.properties == other.properties and
                    self._size == other._size and
                    self.implicitly_created == other.implicitly_created and
                    self.replicated == other.replicated and
                    self.replicates == other.replicates and
                    self.instruction_size == other.instruction_size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            context,
            annotations,
            stack,
            caches,
            local_stores,
            body,
            properties,
            _size=__dc_gen__init__default___size__,
            implicitly_created=__dc_gen__init__default__implicitly_created__,
            replicated=__dc_gen__HAS_DEFAULT_FACTORY__,
            replicates=__dc_gen__init__default__replicates__,
            instruction_size=__dc_gen__init__default__instruction_size__,
        ):
            self.name = name
            self.context = context
            self.annotations = annotations
            self.stack = stack
            self.caches = caches
            self.local_stores = local_stores
            self.body = body
            self.properties = properties
            self._size = _size
            self.implicitly_created = implicitly_created
            self.replicated = __dc_gen__init__factory__replicated__() if replicated is __dc_gen__HAS_DEFAULT_FACTORY__ else replicated
            self.replicates = replicates
            self.instruction_size = instruction_size

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'context',
                'annotations',
                'stack',
                'caches',
                'local_stores',
                'body',
                'properties',
                '_size',
                'implicitly_created',
                'replicated',
                'replicates',
                'instruction_size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"name={self.name!r}")
            parts.append(f"context={self.context!r}")
            parts.append(f"annotations={self.annotations!r}")
            parts.append(f"stack={self.stack!r}")
            parts.append(f"caches={self.caches!r}")
            if (s := __dc_gen__short_repr__(self.local_stores)) is not None:
                parts.append(f"local_stores={s}")
            if (s := __dc_gen__short_repr__(self.body)) is not None:
                parts.append(f"body={s}")
            if (s := __dc_gen__short_repr__(self.properties)) is not None:
                parts.append(f"properties={s}")
            parts.append(f"_size={self._size!r}")
            parts.append(f"implicitly_created={self.implicitly_created!r}")
            parts.append(f"replicated={self.replicated!r}")
            if (s := __dc_gen__short_repr__(self.replicates)) is not None:
                parts.append(f"replicates={s}")
            parts.append(f"instruction_size={self.instruction_size!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='70f2295cf8382d93712767448d066232a23a0ae9',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, None, False, False, False, False"
            ", False, False), ((('filename', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('tex"
            "t', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('begin', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', False), (('end', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',), (False, False)"
            ", ((), (), False, False), (), (False,), (True,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.lexer', 'Token'),
    ),
)
def _process_dataclass__70f2295cf8382d93712767448d066232a23a0ae9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.filename == other.filename and
                    self.kind == other.kind and
                    self.text == other.text and
                    self.begin == other.begin and
                    self.end == other.end
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('filename', 'kind', 'text', 'begin', 'end'))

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
                self.kind,
                self.text,
                self.begin,
                self.end,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            filename,
            kind,
            text,
            begin,
            end,
        ):
            __dc_gen__object_setattr__(self, 'filename', filename)
            __dc_gen__object_setattr__(self, 'kind', kind)
            __dc_gen__object_setattr__(self, 'text', text)
            __dc_gen__object_setattr__(self, 'begin', begin)
            __dc_gen__object_setattr__(self, 'end', end)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'filename',
                'kind',
                'text',
                'begin',
                'end',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='50960f605f02fecf286d0ab7125811a68f5e9a7f',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('open', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('body', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('close'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ()"
            ", ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'BlockStmt'),
    ),
)
def _process_dataclass__50960f605f02fecf286d0ab7125811a68f5e9a7f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.open == other.open and
                    self.body == other.body and
                    self.close == other.close
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            open,
            body,
            close,
        ):
            self.open = open
            self.body = body
            self.close = close

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'open',
                'body',
                'close',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"open={self.open!r}, "
                f"body={self.body!r}, "
                f"close={self.close!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='be157bf1435898c4fe9e7b09d407a94a20b4e0f1',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('siz"
            "e', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), "
            "(), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'CacheEffect'),
    ),
)
def _process_dataclass__be157bf1435898c4fe9e7b09d407a94a20b4e0f1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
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

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            size,
        ):
            self.context = __dc_gen__init__default__context__
            self.name = name
            self.size = size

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
                f"context={self.context!r}, "
                f"name={self.name!r}, "
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4a6c0023036e306ed99827dacf59f60d388978f5',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False), (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False"
            "), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), "
            "(None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'Expression'),
    ),
)
def _process_dataclass__4a6c0023036e306ed99827dacf59f60d388978f5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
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
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            size,
        ):
            self.context = __dc_gen__init__default__context__
            self.size = size

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"context={self.context!r}, "
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0d1e9b49a4d61437084e7f7527f2c26eca33b532',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('siz"
            "e', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('members', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('set_n"
            "one',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'Family'),
    ),
)
def _process_dataclass__0d1e9b49a4d61437084e7f7527f2c26eca33b532():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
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
                    self.size == other.size and
                    self.members == other.members
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            size,
            members,
        ):
            self.context = __dc_gen__init__default__context__
            self.name = name
            self.size = size
            self.members = members

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'size',
                'members',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"context={self.context!r}, "
                f"name={self.name!r}, "
                f"size={self.size!r}, "
                f"members={self.members!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='612da017384bf45a00c98cb56e480d5f3fd5fd57',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('for_', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('header', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('body"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ("
            "), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'ForStmt'),
    ),
)
def _process_dataclass__612da017384bf45a00c98cb56e480d5f3fd5fd57():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.for_ == other.for_ and
                    self.header == other.header and
                    self.body == other.body
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            for_,
            header,
            body,
        ):
            self.for_ = for_
            self.header = header
            self.body = body

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'for_',
                'header',
                'body',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"for_={self.for_!r}, "
                f"header={self.header!r}, "
                f"body={self.body!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0da543700cec521d5bfb868bf8bdbf46f31d8479',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('if_', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('condition', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('bo"
            "dy', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('else_', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('else_body', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('set_none',), (F"
            "alse, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'IfStmt'),
    ),
)
def _process_dataclass__0da543700cec521d5bfb868bf8bdbf46f31d8479():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.if_ == other.if_ and
                    self.condition == other.condition and
                    self.body == other.body and
                    self.else_ == other.else_ and
                    self.else_body == other.else_body
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            if_,
            condition,
            body,
            else_,
            else_body,
        ):
            self.if_ = if_
            self.condition = condition
            self.body = body
            self.else_ = else_
            self.else_body = else_body

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'if_',
                'condition',
                'body',
                'else_',
                'else_body',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"if_={self.if_!r}, "
                f"condition={self.condition!r}, "
                f"body={self.body!r}, "
                f"else_={self.else_!r}, "
                f"else_body={self.else_body!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3d36628875bd77bd97644af0b8c65e25ea9eda3b',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False), (('annotations', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('name', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('inputs', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('outputs', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'missing', False), (('block', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'missing', False)), False), ((False,), (), ('set_none',), (False, False), ((), (),"
            " False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'InstDef'),
    ),
)
def _process_dataclass__3d36628875bd77bd97644af0b8c65e25ea9eda3b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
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
                    self.annotations == other.annotations and
                    self.kind == other.kind and
                    self.name == other.name and
                    self.inputs == other.inputs and
                    self.outputs == other.outputs and
                    self.block == other.block
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            annotations,
            kind,
            name,
            inputs,
            outputs,
            block,
        ):
            self.context = __dc_gen__init__default__context__
            self.annotations = annotations
            self.kind = kind
            self.name = name
            self.inputs = inputs
            self.outputs = outputs
            self.block = block

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'annotations',
                'kind',
                'name',
                'inputs',
                'outputs',
                'block',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"context={self.context!r}, "
                f"annotations={self.annotations!r}, "
                f"kind={self.kind!r}, "
                f"name={self.name!r}, "
                f"inputs={self.inputs!r}, "
                f"outputs={self.outputs!r}, "
                f"block={self.block!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='89e20d8bcc349f448769319f01dd87a43aa75d90',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False), (('annotations', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('name', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('inputs', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('outputs', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('set_none',), (False, Fal"
            "se), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'InstHeader'),
    ),
)
def _process_dataclass__89e20d8bcc349f448769319f01dd87a43aa75d90():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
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
                    self.annotations == other.annotations and
                    self.kind == other.kind and
                    self.name == other.name and
                    self.inputs == other.inputs and
                    self.outputs == other.outputs
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            annotations,
            kind,
            name,
            inputs,
            outputs,
        ):
            self.context = __dc_gen__init__default__context__
            self.annotations = annotations
            self.kind = kind
            self.name = name
            self.inputs = inputs
            self.outputs = outputs

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'annotations',
                'kind',
                'name',
                'inputs',
                'outputs',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"context={self.context!r}, "
                f"annotations={self.annotations!r}, "
                f"kind={self.kind!r}, "
                f"name={self.name!r}, "
                f"inputs={self.inputs!r}, "
                f"outputs={self.outputs!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='07932f17c28a0a8366661458f355abd26ae40cfb',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('spi"
            "lled', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('block', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('set_"
            "none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'LabelDef'),
    ),
)
def _process_dataclass__07932f17c28a0a8366661458f355abd26ae40cfb():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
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
                    self.spilled == other.spilled and
                    self.block == other.block
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            spilled,
            block,
        ):
            self.context = __dc_gen__init__default__context__
            self.name = name
            self.spilled = spilled
            self.block = block

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'spilled',
                'block',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"context={self.context!r}, "
                f"name={self.name!r}, "
                f"spilled={self.spilled!r}, "
                f"block={self.block!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0e60f2509530239d3e2b39c7246397f0f782f070',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('uop"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), "
            "(), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'Macro'),
    ),
)
def _process_dataclass__0e60f2509530239d3e2b39c7246397f0f782f070():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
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
                    self.uops == other.uops
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            uops,
        ):
            self.context = __dc_gen__init__default__context__
            self.name = name
            self.uops = uops

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'uops',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"context={self.context!r}, "
                f"name={self.name!r}, "
                f"uops={self.uops!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1f98aa684c36390c5fc0f74dd457e61156cde31a',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('condition', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('body', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('e"
            "lse_', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('else_body', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('endif', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('set_none',), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'MacroIfStmt'),
    ),
)
def _process_dataclass__1f98aa684c36390c5fc0f74dd457e61156cde31a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.condition == other.condition and
                    self.body == other.body and
                    self.else_ == other.else_ and
                    self.else_body == other.else_body and
                    self.endif == other.endif
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            condition,
            body,
            else_,
            else_body,
            endif,
        ):
            self.condition = condition
            self.body = body
            self.else_ = else_
            self.else_body = else_body
            self.endif = endif

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'condition',
                'body',
                'else_',
                'else_body',
                'endif',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"condition={self.condition!r}, "
                f"body={self.body!r}, "
                f"else_={self.else_!r}, "
                f"else_body={self.else_body!r}, "
                f"endif={self.endif!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8afd1d6d72542067204330e0f08e6a397159c700',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False),), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (Fal"
            "se,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'Node'),
    ),
)
def _process_dataclass__8afd1d6d72542067204330e0f08e6a397159c700():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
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

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(self):
            self.context = __dc_gen__init__default__context__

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
            return (
                f"{self.__class__.__qualname__}("
                f"context={self.context!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cf312009a2053649764919e3160ec2d90f57da80',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False"
            "), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), "
            "(None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'OpName'),
    ),
)
def _process_dataclass__cf312009a2053649764919e3160ec2d90f57da80():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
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

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
        ):
            self.context = __dc_gen__init__default__context__
            self.name = name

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
                f"context={self.context!r}, "
                f"name={self.name!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='40a84f421c9fadab4c52e0ee6c27a441084cc116',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False), (('name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('inp"
            "uts', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('outputs', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('flags', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('targets', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('as_sequence', True, True, None, True, False, None,"
            " False, None), 'instance', 'missing', False)), False), ((False,), (), ('set_none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'Pseudo'),
    ),
)
def _process_dataclass__40a84f421c9fadab4c52e0ee6c27a441084cc116():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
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
                    self.inputs == other.inputs and
                    self.outputs == other.outputs and
                    self.flags == other.flags and
                    self.targets == other.targets and
                    self.as_sequence == other.as_sequence
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            inputs,
            outputs,
            flags,
            targets,
            as_sequence,
        ):
            self.context = __dc_gen__init__default__context__
            self.name = name
            self.inputs = inputs
            self.outputs = outputs
            self.flags = flags
            self.targets = targets
            self.as_sequence = as_sequence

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
                'flags',
                'targets',
                'as_sequence',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"context={self.context!r}, "
                f"name={self.name!r}, "
                f"inputs={self.inputs!r}, "
                f"outputs={self.outputs!r}, "
                f"flags={self.flags!r}, "
                f"targets={self.targets!r}, "
                f"as_sequence={self.as_sequence!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='98e773f6cd04f3451f69dabf50dded4bd79d9464',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('contents', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False),), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'SimpleStmt'),
    ),
)
def _process_dataclass__98e773f6cd04f3451f69dabf50dded4bd79d9464():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.contents == other.contents
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        def __init__(
            self,
            contents,
        ):
            self.contents = contents

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'contents',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"contents={self.contents!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='67a691e7489366ef4e54665fab43c9ea54532dc9',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('context', False, True, None, False, False, None, False, None), 'instance', 'value', "
            "False), (('name', True, True, None, False, False, None, False, None), 'instance', 'missing', False), (('si"
            "ze', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ("
            "), ('set_none',), (False, False), ((), (), False, False), (), (False,), (True,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'StackEffect'),
    ),
)
def _process_dataclass__67a691e7489366ef4e54665fab43c9ea54532dc9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__context__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__size__ = __dc_gen__spec__.fields[2].default
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            name,
            size=__dc_gen__init__default__size__,
        ):
            self.context = __dc_gen__init__default__context__
            self.name = name
            self.size = size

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

    return _process_dataclass


@_register(
    installer_sha1='649b88b33ab705ca0195e63a8f09e6908927fba9',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('while_', True, True, None, True, False, None, False, None), 'instance', 'missing', F"
            "alse), (('condition', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'body', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False"
            ",), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.parsing', 'WhileStmt'),
    ),
)
def _process_dataclass__649b88b33ab705ca0195e63a8f09e6908927fba9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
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
                    self.while_ == other.while_ and
                    self.condition == other.condition and
                    self.body == other.body
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            while_,
            condition,
            body,
        ):
            self.while_ = while_
            self.condition = condition
            self.body = body

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'while_',
                'condition',
                'body',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"while_={self.while_!r}, "
                f"condition={self.condition!r}, "
                f"body={self.body!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f7c0152bbc504a63843e9f5f1e3dcb168d72cb49',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('item', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('memory_offset', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('in_local', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ("
            "(True,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (True,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.stack', 'Local'),
    ),
)
def _process_dataclass__f7c0152bbc504a63843e9f5f1e3dcb168d72cb49():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __init__(
            self,
            item,
            memory_offset,
            in_local,
        ):
            self.item = item
            self.memory_offset = memory_offset
            self.in_local = in_local

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'item',
                'memory_offset',
                'in_local',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='f52215163c69e0b14a4f46414be3fdd7695ec9d5',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('numeric', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('positive', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'negative', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (True,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.pyops.stack', 'PointerOffset'),
    ),
)
def _process_dataclass__f52215163c69e0b14a4f46414be3fdd7695ec9d5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __eq__(
            self,
            other,
        ):
            if self is other:
                return True
            if other.__class__ is self.__class__:
                return (
                    self.numeric == other.numeric and
                    self.positive == other.positive and
                    self.negative == other.negative
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            numeric,
            positive,
            negative,
        ):
            self.numeric = numeric
            self.positive = positive
            self.negative = negative

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'numeric',
                'positive',
                'negative',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='f81447dc587aeb7ab3dbb05801c070684dcf7efb',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('stack', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('inputs', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('out"
            "puts', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('peeks', True, "
            "True, None, True, False, None, False, None), 'instance', 'missing', False), (('check_liveness', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('spilled', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, "
            "False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.pyops.stack', 'Storage'),
    ),
)
def _process_dataclass__f81447dc587aeb7ab3dbb05801c070684dcf7efb():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__spilled__ = __dc_gen__spec__.fields[5].default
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
                    self.stack == other.stack and
                    self.inputs == other.inputs and
                    self.outputs == other.outputs and
                    self.peeks == other.peeks and
                    self.check_liveness == other.check_liveness and
                    self.spilled == other.spilled
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            stack,
            inputs,
            outputs,
            peeks,
            check_liveness,
            spilled=__dc_gen__init__default__spilled__,
        ):
            self.stack = stack
            self.inputs = inputs
            self.outputs = outputs
            self.peeks = peeks
            self.check_liveness = check_liveness
            self.spilled = spilled

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'stack',
                'inputs',
                'outputs',
                'peeks',
                'check_liveness',
                'spilled',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"stack={self.stack!r}, "
                f"inputs={self.inputs!r}, "
                f"outputs={self.outputs!r}, "
                f"peeks={self.peeks!r}, "
                f"check_liveness={self.check_liveness!r}, "
                f"spilled={self.spilled!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
