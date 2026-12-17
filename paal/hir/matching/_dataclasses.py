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
    installer_sha1='146ad85b0a136cc93c2662f95acf9155c781bfa4',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, False, False, False, False, None, False, False, False"
            ", False, False), ((('module_name', True, True, None, True, True, None, False, None), 'instance', 'missing'"
            ", False), (('file_path', True, True, None, True, True, None, False, None), 'instance', 'missing', False), "
            "(('root_dir', True, True, None, True, True, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.aotgen', 'DiscoveredMatcherModule'),
    ),
)
def _process_dataclass__146ad85b0a136cc93c2662f95acf9155c781bfa4():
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
                    self.module_name == other.module_name and
                    self.file_path == other.file_path and
                    self.root_dir == other.root_dir
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('module_name', 'file_path', 'root_dir'))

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
                self.module_name,
                self.file_path,
                self.root_dir,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            module_name,
            file_path,
            root_dir,
        ):
            __paal_dataclass__object_setattr__(self, 'module_name', module_name)
            __paal_dataclass__object_setattr__(self, 'file_path', file_path)
            __paal_dataclass__object_setattr__(self, 'root_dir', root_dir)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'module_name',
                'file_path',
                'root_dir',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"module_name={self.module_name!r}, "
                f"file_path={self.file_path!r}, "
                f"root_dir={self.root_dir!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bdceb8e95aa518b094a913fbb33a324b6e7ed683',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, True, False, False, False, False, None, False, False, False"
            ", False, False), ((('matcher_name', True, True, None, True, True, None, False, None), 'instance', 'missing"
            "', False), (('owner_module', True, True, None, True, True, None, False, None), 'instance', 'missing', Fals"
            "e), (('aot_module', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('ou"
            "t_path', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('status', True"
            ", True, None, True, True, None, False, None), 'instance', 'missing', False), (('num_rules', True, True, No"
            "ne, True, True, None, False, None), 'instance', 'missing', False), (('num_roots', True, True, None, True, "
            "True, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (False, F"
            "alse), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.aotgen', 'MatcherEmitResult'),
    ),
)
def _process_dataclass__bdceb8e95aa518b094a913fbb33a324b6e7ed683():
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
                    self.matcher_name == other.matcher_name and
                    self.owner_module == other.owner_module and
                    self.aot_module == other.aot_module and
                    self.out_path == other.out_path and
                    self.status == other.status and
                    self.num_rules == other.num_rules and
                    self.num_roots == other.num_roots
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('matcher_name', 'owner_module', 'aot_module', 'out_path', 'status', 'num_rules', 'num_roots'))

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
                self.matcher_name,
                self.owner_module,
                self.aot_module,
                self.out_path,
                self.status,
                self.num_rules,
                self.num_roots,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            *,
            matcher_name,
            owner_module,
            aot_module,
            out_path,
            status,
            num_rules,
            num_roots,
        ):
            __paal_dataclass__object_setattr__(self, 'matcher_name', matcher_name)
            __paal_dataclass__object_setattr__(self, 'owner_module', owner_module)
            __paal_dataclass__object_setattr__(self, 'aot_module', aot_module)
            __paal_dataclass__object_setattr__(self, 'out_path', out_path)
            __paal_dataclass__object_setattr__(self, 'status', status)
            __paal_dataclass__object_setattr__(self, 'num_rules', num_rules)
            __paal_dataclass__object_setattr__(self, 'num_roots', num_roots)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'matcher_name',
                'owner_module',
                'aot_module',
                'out_path',
                'status',
                'num_rules',
                'num_roots',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"matcher_name={self.matcher_name!r}, "
                f"owner_module={self.owner_module!r}, "
                f"aot_module={self.aot_module!r}, "
                f"out_path={self.out_path!r}, "
                f"status={self.status!r}, "
                f"num_rules={self.num_rules!r}, "
                f"num_roots={self.num_roots!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0a85b09b7bcde7e71947edb0a002b6efc181f28e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('fingerprint', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "trace', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rule_names', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('root_specs', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('bindings', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('fallback_fn_name', True, True, None, Tr"
            "ue, False, None, False, None), 'instance', 'missing', False), (('fallback_source', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', False), (('module_source', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'missing', False), (('dispatch_by', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.codegen', 'CompiledSource'),
    ),
)
def _process_dataclass__0a85b09b7bcde7e71947edb0a002b6efc181f28e():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__dispatch_by__ = __paal_dataclass__spec__.fields[9].default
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
                    self.fingerprint == other.fingerprint and
                    self.trace == other.trace and
                    self.rule_names == other.rule_names and
                    self.root_specs == other.root_specs and
                    self.bindings == other.bindings and
                    self.fallback_fn_name == other.fallback_fn_name and
                    self.fallback_source == other.fallback_source and
                    self.module_source == other.module_source and
                    self.dispatch_by == other.dispatch_by
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'fingerprint', 'trace', 'rule_names', 'root_specs', 'bindings', 'fallback_fn_name', 'fallback_source', 'module_source', 'dispatch_by'))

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
                self.fingerprint,
                self.trace,
                self.rule_names,
                self.root_specs,
                self.bindings,
                self.fallback_fn_name,
                self.fallback_source,
                self.module_source,
                self.dispatch_by,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            fingerprint,
            trace,
            rule_names,
            root_specs,
            bindings,
            fallback_fn_name,
            fallback_source,
            module_source,
            dispatch_by=__paal_dataclass__init__default__dispatch_by__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'fingerprint', fingerprint)
            __paal_dataclass__object_setattr__(self, 'trace', trace)
            __paal_dataclass__object_setattr__(self, 'rule_names', rule_names)
            __paal_dataclass__object_setattr__(self, 'root_specs', root_specs)
            __paal_dataclass__object_setattr__(self, 'bindings', bindings)
            __paal_dataclass__object_setattr__(self, 'fallback_fn_name', fallback_fn_name)
            __paal_dataclass__object_setattr__(self, 'fallback_source', fallback_source)
            __paal_dataclass__object_setattr__(self, 'module_source', module_source)
            __paal_dataclass__object_setattr__(self, 'dispatch_by', dispatch_by)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'fingerprint',
                'trace',
                'rule_names',
                'root_specs',
                'bindings',
                'fallback_fn_name',
                'fallback_source',
                'module_source',
                'dispatch_by',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"fingerprint={self.fingerprint!r}, "
                f"trace={self.trace!r}, "
                f"rule_names={self.rule_names!r}, "
                f"root_specs={self.root_specs!r}, "
                f"bindings={self.bindings!r}, "
                f"fallback_fn_name={self.fallback_fn_name!r}, "
                f"fallback_source={self.fallback_source!r}, "
                f"module_source={self.module_source!r}, "
                f"dispatch_by={self.dispatch_by!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='aed731b4a8b6e2b0e60ac77e36e6188ed4b82248',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('root_key', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('key_expr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'fn_name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('source', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('direct_sym', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', Fal"
            "se), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.codegen', 'RootFunctionSpec'),
    ),
)
def _process_dataclass__aed731b4a8b6e2b0e60ac77e36e6188ed4b82248():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__direct_sym__ = __paal_dataclass__spec__.fields[4].default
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
                    self.root_key == other.root_key and
                    self.key_expr == other.key_expr and
                    self.fn_name == other.fn_name and
                    self.source == other.source and
                    self.direct_sym == other.direct_sym
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('root_key', 'key_expr', 'fn_name', 'source', 'direct_sym'))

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
                self.root_key,
                self.key_expr,
                self.fn_name,
                self.source,
                self.direct_sym,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            root_key,
            key_expr,
            fn_name,
            source,
            direct_sym=__paal_dataclass__init__default__direct_sym__,
        ):
            __paal_dataclass__object_setattr__(self, 'root_key', root_key)
            __paal_dataclass__object_setattr__(self, 'key_expr', key_expr)
            __paal_dataclass__object_setattr__(self, 'fn_name', fn_name)
            __paal_dataclass__object_setattr__(self, 'source', source)
            __paal_dataclass__object_setattr__(self, 'direct_sym', direct_sym)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'root_key',
                'key_expr',
                'fn_name',
                'source',
                'direct_sym',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"root_key={self.root_key!r}, "
                f"key_expr={self.key_expr!r}, "
                f"fn_name={self.fn_name!r}, "
                f"source={self.source!r}, "
                f"direct_sym={self.direct_sym!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='81e74895c8b6c80623ac2c69ed915ef502084eae',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('rules', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('by_producer', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'name', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,)"
            ", (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.fusions', 'FusionRuleSet'),
    ),
)
def _process_dataclass__81e74895c8b6c80623ac2c69ed915ef502084eae():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__name__ = __paal_dataclass__spec__.fields[2].default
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
                    self.rules == other.rules and
                    self.by_producer == other.by_producer and
                    self.name == other.name
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('rules', 'by_producer', 'name'))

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
                self.rules,
                self.by_producer,
                self.name,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            rules,
            by_producer,
            name=__paal_dataclass__init__default__name__,
        ):
            __paal_dataclass__object_setattr__(self, 'rules', rules)
            __paal_dataclass__object_setattr__(self, 'by_producer', by_producer)
            __paal_dataclass__object_setattr__(self, 'name', name)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rules',
                'by_producer',
                'name',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rules={self.rules!r}, "
                f"by_producer={self.by_producer!r}, "
                f"name={self.name!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0a280d8317cfe1e637159a7bb5227cc007b1ac1b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('consumers', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('kills', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), Fal"
            "se), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.fusions', 'GraphUseScan'),
    ),
)
def _process_dataclass__0a280d8317cfe1e637159a7bb5227cc007b1ac1b():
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
                    self.consumers == other.consumers and
                    self.kills == other.kills
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('consumers', 'kills'))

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
                self.consumers,
                self.kills,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            consumers,
            kills,
        ):
            __paal_dataclass__object_setattr__(self, 'consumers', consumers)
            __paal_dataclass__object_setattr__(self, 'kills', kills)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'consumers',
                'kills',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"consumers={self.consumers!r}, "
                f"kills={self.kills!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8ecf30e5811dc1f44ebc56e34d80cfb7a1d5dd23',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('pats', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('bind', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('add', False), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'AndPat'),
    ),
)
def _process_dataclass__8ecf30e5811dc1f44ebc56e34d80cfb7a1d5dd23():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[1].default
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
                    self.pats == other.pats and
                    self.bind == other.bind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('pats', 'bind'))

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
                self.pats,
                self.bind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            pats,
            bind=__paal_dataclass__init__default__bind__,
        ):
            __paal_dataclass__object_setattr__(self, 'pats', pats)
            __paal_dataclass__object_setattr__(self, 'bind', bind)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'pats',
                'bind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"pats={self.pats!r}, "
                f"bind={self.bind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b25f437107af8e72aebae2797f6dddee46cef3a2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('bind', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ",), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,),"
            " (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'AnyPat'),
        ('paal.hir.matching.patterns', 'NotNonePat'),
    ),
)
def _process_dataclass__b25f437107af8e72aebae2797f6dddee46cef3a2():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[0].default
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
                    self.bind == other.bind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('bind',))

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
                self.bind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            bind=__paal_dataclass__init__default__bind__,
        ):
            __paal_dataclass__object_setattr__(self, 'bind', bind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'bind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"bind={self.bind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fcc9345a3c1f80514fd94efa60bfc772e693cf16',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('value', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'AttrEq'),
        ('paal.hir.matching.patterns', 'AttrIs'),
        ('paal.hir.matching.patterns', 'AttrIsNot'),
        ('paal.hir.matching.patterns', 'AttrNotEq'),
    ),
)
def _process_dataclass__fcc9345a3c1f80514fd94efa60bfc772e693cf16():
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
                    self.attr == other.attr and
                    self.value == other.value
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('attr', 'value'))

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
                self.attr,
                self.value,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            attr,
            value,
        ):
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'value', value)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'attr',
                'value',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"attr={self.attr!r}, "
                f"value={self.value!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5208058d2fd9c077f4144b0d88d0a65c2540c6cf',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('values', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False),"
            " ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'AttrIn'),
        ('paal.hir.matching.patterns', 'AttrNotIn'),
    ),
)
def _process_dataclass__5208058d2fd9c077f4144b0d88d0a65c2540c6cf():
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
                    self.attr == other.attr and
                    self.values == other.values
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('attr', 'values'))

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
                self.attr,
                self.values,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            attr,
            values,
        ):
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'values', values)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'attr',
                'values',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"attr={self.attr!r}, "
                f"values={self.values!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cba5b2f8a0d87cd363b5c8c7da06d570e0d548c0',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('attr', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('inner', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('bind',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ("
            "'add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'AttrPat'),
    ),
)
def _process_dataclass__cba5b2f8a0d87cd363b5c8c7da06d570e0d548c0():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[2].default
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
                    self.attr == other.attr and
                    self.inner == other.inner and
                    self.bind == other.bind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('attr', 'inner', 'bind'))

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
                self.attr,
                self.inner,
                self.bind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            attr,
            inner,
            bind=__paal_dataclass__init__default__bind__,
        ):
            __paal_dataclass__object_setattr__(self, 'attr', attr)
            __paal_dataclass__object_setattr__(self, 'inner', inner)
            __paal_dataclass__object_setattr__(self, 'bind', bind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'attr',
                'inner',
                'bind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"attr={self.attr!r}, "
                f"inner={self.inner!r}, "
                f"bind={self.bind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d3e12e42373141fc9e2db928b725bd63e606f8da',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('types', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add', False), (False, True), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'ConstOf'),
    ),
)
def _process_dataclass__d3e12e42373141fc9e2db928b725bd63e606f8da():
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
                    self.types == other.types
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('types',))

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
                self.types,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            types,
        ):
            __paal_dataclass__object_setattr__(self, 'types', types)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'types',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"types={self.types!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5c4f262def82d37eaa66cc5babb7fbbfc3ce9d86',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('by_identity', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('b"
            "ind', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), "
            "(), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'ConstPat'),
    ),
)
def _process_dataclass__5c4f262def82d37eaa66cc5babb7fbbfc3ce9d86():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__by_identity__ = __paal_dataclass__spec__.fields[1].default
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
                    self.by_identity == other.by_identity and
                    self.bind == other.bind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('value', 'by_identity', 'bind'))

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
                self.by_identity,
                self.bind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            by_identity=__paal_dataclass__init__default__by_identity__,
            bind=__paal_dataclass__init__default__bind__,
        ):
            __paal_dataclass__object_setattr__(self, 'value', value)
            __paal_dataclass__object_setattr__(self, 'by_identity', by_identity)
            __paal_dataclass__object_setattr__(self, 'bind', bind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'by_identity',
                'bind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"by_identity={self.by_identity!r}, "
                f"bind={self.bind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='340792b32d2a75156a05989e2104321df51bad89',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('extractor', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False), (('inner', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('b"
            "ind_raw', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False"
            ",), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'ExtractPat'),
    ),
)
def _process_dataclass__340792b32d2a75156a05989e2104321df51bad89():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind_raw__ = __paal_dataclass__spec__.fields[2].default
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
                    self.extractor == other.extractor and
                    self.inner == other.inner and
                    self.bind_raw == other.bind_raw
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('extractor', 'inner', 'bind_raw'))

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
                self.extractor,
                self.inner,
                self.bind_raw,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            extractor,
            inner,
            bind_raw=__paal_dataclass__init__default__bind_raw__,
        ):
            __paal_dataclass__object_setattr__(self, 'extractor', extractor)
            __paal_dataclass__object_setattr__(self, 'inner', inner)
            __paal_dataclass__object_setattr__(self, 'bind_raw', bind_raw)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'extractor',
                'inner',
                'bind_raw',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"extractor={self.extractor!r}, "
                f"inner={self.inner!r}, "
                f"bind_raw={self.bind_raw!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e00ca6b042310eaa9b2009d9394d4c078e2f9a75',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('fn', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fallible'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False), (('pure', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'value', False), (('identity_unless_type', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'Extractor'),
    ),
)
def _process_dataclass__e00ca6b042310eaa9b2009d9394d4c078e2f9a75():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__fallible__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__identity_unless_type__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__pure__ = __paal_dataclass__spec__.fields[3].default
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
                    self.fn == other.fn and
                    self.fallible == other.fallible and
                    self.pure == other.pure and
                    self.identity_unless_type == other.identity_unless_type
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'fn', 'fallible', 'pure', 'identity_unless_type'))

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
                self.fn,
                self.fallible,
                self.pure,
                self.identity_unless_type,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            fn,
            fallible=__paal_dataclass__init__default__fallible__,
            pure=__paal_dataclass__init__default__pure__,
            identity_unless_type=__paal_dataclass__init__default__identity_unless_type__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'fn', fn)
            __paal_dataclass__object_setattr__(self, 'fallible', fallible)
            __paal_dataclass__object_setattr__(self, 'pure', pure)
            __paal_dataclass__object_setattr__(self, 'identity_unless_type', identity_unless_type)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'fn',
                'fallible',
                'pure',
                'identity_unless_type',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"fn={self.fn!r}, "
                f"fallible={self.fallible!r}, "
                f"pure={self.pure!r}, "
                f"identity_unless_type={self.identity_unless_type!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='861bd18f8030e472f338d500af27cf075929c601',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('trait', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'HasTrait'),
    ),
)
def _process_dataclass__861bd18f8030e472f338d500af27cf075929c601():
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
                    self.trait == other.trait
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('trait',))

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
                self.trait,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            trait,
        ):
            __paal_dataclass__object_setattr__(self, 'trait', trait)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'trait',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"trait={self.trait!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2b8c262d4504913f3def4b5c600a582ff13bd376',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('values', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse), (('bind', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ("
            "(False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'InPat'),
    ),
)
def _process_dataclass__2b8c262d4504913f3def4b5c600a582ff13bd376():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[1].default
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
                    self.values == other.values and
                    self.bind == other.bind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('values', 'bind'))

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
                self.values,
                self.bind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            values,
            bind=__paal_dataclass__init__default__bind__,
        ):
            __paal_dataclass__object_setattr__(self, 'values', values)
            __paal_dataclass__object_setattr__(self, 'bind', bind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'values',
                'bind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"values={self.values!r}, "
                f"bind={self.bind!r}"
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
        ('paal.hir.matching.patterns', 'IsNoneMarker'),
        ('paal.hir.matching.patterns', 'IsNotNoneMarker'),
        ('paal.hir.matching.tree', 'FailNode'),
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
    installer_sha1='ac3c14ce052695eff8cdb0fa0389e6aee08e151a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, False, None, False, False, False,"
            " False, False), ((('_keys', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('_vals', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'Match'),
    ),
)
def _process_dataclass__ac3c14ce052695eff8cdb0fa0389e6aee08e151a():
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
                    self._keys == other._keys and
                    self._vals == other._vals
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('_keys', '_vals'))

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
                self._keys,
                self._vals,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            _keys,
            _vals,
        ):
            __paal_dataclass__object_setattr__(self, '_keys', _keys)
            __paal_dataclass__object_setattr__(self, '_vals', _vals)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                '_keys',
                '_vals',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"_keys={self._keys!r}, "
                f"_vals={self._vals!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='39e6fbab0be59780985eebbf50354f1bafa01b3c',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('inner', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('bind', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), (("
            "False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'NotPat'),
    ),
)
def _process_dataclass__39e6fbab0be59780985eebbf50354f1bafa01b3c():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[1].default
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
                    self.inner == other.inner and
                    self.bind == other.bind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('inner', 'bind'))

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
                self.bind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            inner,
            bind=__paal_dataclass__init__default__bind__,
        ):
            __paal_dataclass__object_setattr__(self, 'inner', inner)
            __paal_dataclass__object_setattr__(self, 'bind', bind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'inner',
                'bind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"inner={self.inner!r}, "
                f"bind={self.bind!r}"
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
        ('paal.hir.matching.patterns', 'ObjIs'),
        ('paal.hir.matching.patterns', 'ValEq'),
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
    installer_sha1='d9071676f9e168fceec3767e62691fe7fa4922cf',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('types', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('args', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('attrs', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False), (('exact_args', True, True, "
            "None, True, False, None, False, None), 'instance', 'value', False), (('commutative', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('exact_type', True, True, None, True, False, "
            "None, False, None), 'instance', 'value', False), (('bind', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'value', False), (('pred', True, True, None, True, False, None, False, None), 'instance', "
            "'value', False)), False), ((False,), (), ('add', False), (False, True), ((), (), False, False), (), (False"
            ",), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'OpPat'),
    ),
)
def _process_dataclass__d9071676f9e168fceec3767e62691fe7fa4922cf():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__args__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__attrs__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__commutative__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__exact_args__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__exact_type__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__pred__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__types__ = __paal_dataclass__spec__.fields[0].default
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
                    self.types == other.types and
                    self.args == other.args and
                    self.attrs == other.attrs and
                    self.exact_args == other.exact_args and
                    self.commutative == other.commutative and
                    self.exact_type == other.exact_type and
                    self.bind == other.bind and
                    self.pred == other.pred
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('types', 'args', 'attrs', 'exact_args', 'commutative', 'exact_type', 'bind', 'pred'))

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
                self.types,
                self.args,
                self.attrs,
                self.exact_args,
                self.commutative,
                self.exact_type,
                self.bind,
                self.pred,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            types=__paal_dataclass__init__default__types__,
            args=__paal_dataclass__init__default__args__,
            attrs=__paal_dataclass__init__default__attrs__,
            exact_args=__paal_dataclass__init__default__exact_args__,
            commutative=__paal_dataclass__init__default__commutative__,
            exact_type=__paal_dataclass__init__default__exact_type__,
            bind=__paal_dataclass__init__default__bind__,
            pred=__paal_dataclass__init__default__pred__,
        ):
            __paal_dataclass__object_setattr__(self, 'types', types)
            __paal_dataclass__object_setattr__(self, 'args', args)
            __paal_dataclass__object_setattr__(self, 'attrs', attrs)
            __paal_dataclass__object_setattr__(self, 'exact_args', exact_args)
            __paal_dataclass__object_setattr__(self, 'commutative', commutative)
            __paal_dataclass__object_setattr__(self, 'exact_type', exact_type)
            __paal_dataclass__object_setattr__(self, 'bind', bind)
            __paal_dataclass__object_setattr__(self, 'pred', pred)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'types',
                'args',
                'attrs',
                'exact_args',
                'commutative',
                'exact_type',
                'bind',
                'pred',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"types={self.types!r}, "
                f"args={self.args!r}, "
                f"attrs={self.attrs!r}, "
                f"exact_args={self.exact_args!r}, "
                f"commutative={self.commutative!r}, "
                f"exact_type={self.exact_type!r}, "
                f"bind={self.bind!r}, "
                f"pred={self.pred!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='26068e8932059148f57be5c113907738527ccee7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('alts', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('bind', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('add', False), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'OrPat'),
    ),
)
def _process_dataclass__26068e8932059148f57be5c113907738527ccee7():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[1].default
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
                    self.alts == other.alts and
                    self.bind == other.bind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('alts', 'bind'))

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
                self.alts,
                self.bind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            alts,
            bind=__paal_dataclass__init__default__bind__,
        ):
            __paal_dataclass__object_setattr__(self, 'alts', alts)
            __paal_dataclass__object_setattr__(self, 'bind', bind)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'alts',
                'bind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"alts={self.alts!r}, "
                f"bind={self.bind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='99d0602388db55987b3eae90bd0f2ee6e5b4e6c1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('fn', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('name', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fal"
            "se,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'Pred'),
    ),
)
def _process_dataclass__99d0602388db55987b3eae90bd0f2ee6e5b4e6c1():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__name__ = __paal_dataclass__spec__.fields[1].default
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
                    self.fn == other.fn and
                    self.name == other.name
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('fn', 'name'))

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
                self.fn,
                self.name,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fn,
            name=__paal_dataclass__init__default__name__,
        ):
            __paal_dataclass__object_setattr__(self, 'fn', fn)
            __paal_dataclass__object_setattr__(self, 'name', name)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'fn',
                'name',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fn={self.fn!r}, "
                f"name={self.name!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='025d48716bfa2a8866288dbade0d0ecf84e0b6dc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('fn', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('inner', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('name', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False), (('bind', True, True, None,"
            " True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (Fa"
            "lse, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'PredPat'),
    ),
)
def _process_dataclass__025d48716bfa2a8866288dbade0d0ecf84e0b6dc():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__name__ = __paal_dataclass__spec__.fields[2].default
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
                    self.fn == other.fn and
                    self.inner == other.inner and
                    self.name == other.name and
                    self.bind == other.bind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('fn', 'inner', 'name', 'bind'))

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
                self.fn,
                self.inner,
                self.name,
                self.bind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            fn,
            inner,
            name=__paal_dataclass__init__default__name__,
            bind=__paal_dataclass__init__default__bind__,
        ):
            __paal_dataclass__object_setattr__(self, 'fn', fn)
            __paal_dataclass__object_setattr__(self, 'inner', inner)
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'bind', bind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'fn',
                'inner',
                'name',
                'bind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"fn={self.fn!r}, "
                f"inner={self.inner!r}, "
                f"name={self.name!r}, "
                f"bind={self.bind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='de4724f608fe9e53929e855e4d7d928466d3a241',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('rep', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,)"
            ", (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'RepIs'),
    ),
)
def _process_dataclass__de4724f608fe9e53929e855e4d7d928466d3a241():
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
                    self.rep == other.rep
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('rep',))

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
                self.rep,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            rep,
        ):
            __paal_dataclass__object_setattr__(self, 'rep', rep)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bfcedd79b736d675c2aecc3acc05c30abd7c5dc6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('trait', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('bind', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), (("
            "False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'TraitPat'),
    ),
)
def _process_dataclass__bfcedd79b736d675c2aecc3acc05c30abd7c5dc6():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[1].default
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
                    self.trait == other.trait and
                    self.bind == other.bind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('trait', 'bind'))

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
                self.trait,
                self.bind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            trait,
            bind=__paal_dataclass__init__default__bind__,
        ):
            __paal_dataclass__object_setattr__(self, 'trait', trait)
            __paal_dataclass__object_setattr__(self, 'bind', bind)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'trait',
                'bind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"trait={self.trait!r}, "
                f"bind={self.bind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a73844272adb60634d664aa3ad41b8ac0fd81501',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('types', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('exact', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('bind', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('"
            "add', False), (False, True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'TypePat'),
    ),
)
def _process_dataclass__a73844272adb60634d664aa3ad41b8ac0fd81501():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bind__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__exact__ = __paal_dataclass__spec__.fields[1].default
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
                    self.types == other.types and
                    self.exact == other.exact and
                    self.bind == other.bind
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('types', 'exact', 'bind'))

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
                self.types,
                self.exact,
                self.bind,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            types,
            exact=__paal_dataclass__init__default__exact__,
            bind=__paal_dataclass__init__default__bind__,
        ):
            __paal_dataclass__object_setattr__(self, 'types', types)
            __paal_dataclass__object_setattr__(self, 'exact', exact)
            __paal_dataclass__object_setattr__(self, 'bind', bind)
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'types',
                'exact',
                'bind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"types={self.types!r}, "
                f"exact={self.exact!r}, "
                f"bind={self.bind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c6d4ab1f3d0de84af72c5d1a6a0c4bd4401ebee5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('values', True, True, None, True, False, None, False, None), 'instance', 'missing', Fa"
            "lse),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'ValIn'),
    ),
)
def _process_dataclass__c6d4ab1f3d0de84af72c5d1a6a0c4bd4401ebee5():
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
                    self.values == other.values
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('values',))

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
                self.values,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            values,
        ):
            __paal_dataclass__object_setattr__(self, 'values', values)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'values',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"values={self.values!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='daac06d9d45addcb8c49cb4f7265d2b7b26022a9',
    spec_keys=(
        (
            "(((True, True, False, False, False, True, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('typ', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (True,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'Var'),
    ),
)
def _process_dataclass__daac06d9d45addcb8c49cb4f7265d2b7b26022a9():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__typ__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__FrozenInstanceError__ = __paal_dataclass__globals__['__paal_dataclass__FrozenInstanceError__']
        __paal_dataclass__object_setattr__ = __paal_dataclass__globals__['__paal_dataclass__object_setattr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'typ'))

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

        def __init__(
            self,
            name,
            typ=__paal_dataclass__init__default__typ__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'typ', typ)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'typ',
            ),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='ef67abbc27030cfe7140fccec54c004f39f8a743',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('pattern', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('hand"
            "ler', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('call_mode', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('param_vars', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', False), (('pass_ctx', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('priority', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', False), (('group', True, True, None, True, False, None, False, None"
            "), 'instance', 'value', False), (('infallible', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), "
            "(False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.rules', 'Rule'),
    ),
)
def _process_dataclass__ef67abbc27030cfe7140fccec54c004f39f8a743():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__group__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__infallible__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default__pass_ctx__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__priority__ = __paal_dataclass__spec__.fields[6].default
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
                    self.pattern == other.pattern and
                    self.handler == other.handler and
                    self.call_mode == other.call_mode and
                    self.param_vars == other.param_vars and
                    self.pass_ctx == other.pass_ctx and
                    self.priority == other.priority and
                    self.group == other.group and
                    self.infallible == other.infallible
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'pattern', 'handler', 'call_mode', 'param_vars', 'pass_ctx', 'priority', 'group', 'infallible'))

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
                self.pattern,
                self.handler,
                self.call_mode,
                self.param_vars,
                self.pass_ctx,
                self.priority,
                self.group,
                self.infallible,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            pattern,
            handler,
            call_mode,
            param_vars,
            pass_ctx=__paal_dataclass__init__default__pass_ctx__,
            priority=__paal_dataclass__init__default__priority__,
            group=__paal_dataclass__init__default__group__,
            infallible=__paal_dataclass__init__default__infallible__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'pattern', pattern)
            __paal_dataclass__object_setattr__(self, 'handler', handler)
            __paal_dataclass__object_setattr__(self, 'call_mode', call_mode)
            __paal_dataclass__object_setattr__(self, 'param_vars', param_vars)
            __paal_dataclass__object_setattr__(self, 'pass_ctx', pass_ctx)
            __paal_dataclass__object_setattr__(self, 'priority', priority)
            __paal_dataclass__object_setattr__(self, 'group', group)
            __paal_dataclass__object_setattr__(self, 'infallible', infallible)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'pattern',
                'handler',
                'call_mode',
                'param_vars',
                'pass_ctx',
                'priority',
                'group',
                'infallible',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"pattern={self.pattern!r}, "
                f"handler={self.handler!r}, "
                f"call_mode={self.call_mode!r}, "
                f"param_vars={self.param_vars!r}, "
                f"pass_ctx={self.pass_ctx!r}, "
                f"priority={self.priority!r}, "
                f"group={self.group!r}, "
                f"infallible={self.infallible!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a5b80ab786b47cef65dca872817c7f9a300befa7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('rules', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('name', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('dispatch_b"
            "y', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ()"
            ", ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.rules', 'RuleSet'),
    ),
)
def _process_dataclass__a5b80ab786b47cef65dca872817c7f9a300befa7():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__dispatch_by__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__name__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__rules__ = __paal_dataclass__spec__.fields[0].default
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
                    self.rules == other.rules and
                    self.name == other.name and
                    self.dispatch_by == other.dispatch_by
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('rules', 'name', 'dispatch_by'))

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
                self.rules,
                self.name,
                self.dispatch_by,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            rules=__paal_dataclass__init__default__rules__,
            name=__paal_dataclass__init__default__name__,
            dispatch_by=__paal_dataclass__init__default__dispatch_by__,
        ):
            __paal_dataclass__object_setattr__(self, 'rules', rules)
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'dispatch_by', dispatch_by)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rules',
                'name',
                'dispatch_by',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rules={self.rules!r}, "
                f"name={self.name!r}, "
                f"dispatch_by={self.dispatch_by!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a95d3cf5e4d08f1d74e485b5b96b486756a742b6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('fingerprint', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "table', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fallback', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('module', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('stats', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False), (('prebuilt', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'value', False), (('dispatch_by', True, True, None, True, False, None, False, None"
            "), 'instance', 'value', False), (('_source', True, True, None, True, False, None, False, None), 'instance'"
            ", 'value', False), (('_ruleset', True, True, None, True, False, None, False, None), 'instance', 'value', F"
            "alse)), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.runtime', 'CompiledMatcher'),
    ),
)
def _process_dataclass__a95d3cf5e4d08f1d74e485b5b96b486756a742b6():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___ruleset__ = __paal_dataclass__spec__.fields[9].default
        __paal_dataclass__init__default___source__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default__dispatch_by__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__prebuilt__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__stats__ = __paal_dataclass__spec__.fields[5].default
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
                    self.fingerprint == other.fingerprint and
                    self.table == other.table and
                    self.fallback == other.fallback and
                    self.module == other.module and
                    self.stats == other.stats and
                    self.prebuilt == other.prebuilt and
                    self.dispatch_by == other.dispatch_by and
                    self._source == other._source and
                    self._ruleset == other._ruleset
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'fingerprint', 'table', 'fallback', 'module', 'stats', 'prebuilt', 'dispatch_by', '_source', '_ruleset'))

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
                self.fingerprint,
                self.table,
                self.fallback,
                self.module,
                self.stats,
                self.prebuilt,
                self.dispatch_by,
                self._source,
                self._ruleset,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            fingerprint,
            table,
            fallback,
            module,
            stats=__paal_dataclass__init__default__stats__,
            prebuilt=__paal_dataclass__init__default__prebuilt__,
            dispatch_by=__paal_dataclass__init__default__dispatch_by__,
            _source=__paal_dataclass__init__default___source__,
            _ruleset=__paal_dataclass__init__default___ruleset__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'fingerprint', fingerprint)
            __paal_dataclass__object_setattr__(self, 'table', table)
            __paal_dataclass__object_setattr__(self, 'fallback', fallback)
            __paal_dataclass__object_setattr__(self, 'module', module)
            __paal_dataclass__object_setattr__(self, 'stats', stats)
            __paal_dataclass__object_setattr__(self, 'prebuilt', prebuilt)
            __paal_dataclass__object_setattr__(self, 'dispatch_by', dispatch_by)
            __paal_dataclass__object_setattr__(self, '_source', _source)
            __paal_dataclass__object_setattr__(self, '_ruleset', _ruleset)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'fingerprint',
                'table',
                'fallback',
                'module',
                'stats',
                'prebuilt',
                'dispatch_by',
                '_source',
                '_ruleset',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"fingerprint={self.fingerprint!r}, "
                f"table={self.table!r}, "
                f"fallback={self.fallback!r}, "
                f"module={self.module!r}, "
                f"stats={self.stats!r}, "
                f"prebuilt={self.prebuilt!r}, "
                f"dispatch_by={self.dispatch_by!r}, "
                f"_source={self._source!r}, "
                f"_ruleset={self._ruleset!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b70e6bd0f762cc8fdf8672b9e53feee2b0759cdf',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('rules_fn', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('owner_module', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('aot_module', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False"
            "), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.runtime', 'MatcherDefinition'),
    ),
)
def _process_dataclass__b70e6bd0f762cc8fdf8672b9e53feee2b0759cdf():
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
                    self.rules_fn == other.rules_fn and
                    self.owner_module == other.owner_module and
                    self.aot_module == other.aot_module
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('rules_fn', 'owner_module', 'aot_module'))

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
                self.rules_fn,
                self.owner_module,
                self.aot_module,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            rules_fn,
            owner_module,
            aot_module,
        ):
            __paal_dataclass__object_setattr__(self, 'rules_fn', rules_fn)
            __paal_dataclass__object_setattr__(self, 'owner_module', owner_module)
            __paal_dataclass__object_setattr__(self, 'aot_module', aot_module)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rules_fn',
                'owner_module',
                'aot_module',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rules_fn={self.rules_fn!r}, "
                f"owner_module={self.owner_module!r}, "
                f"aot_module={self.aot_module!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dbf550c4e281265e05c70a7fa81633ee49b37d39',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('attempts', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('hit"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), "
            "(), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.runtime', 'RuleStat'),
    ),
)
def _process_dataclass__dbf550c4e281265e05c70a7fa81633ee49b37d39():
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
                    self.attempts == other.attempts and
                    self.hits == other.hits
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'attempts', 'hits'))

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
                self.attempts,
                self.hits,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            attempts,
            hits,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'attempts', attempts)
            __paal_dataclass__object_setattr__(self, 'hits', hits)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'attempts',
                'hits',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"attempts={self.attempts!r}, "
                f"hits={self.hits!r}"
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
        ('paal.hir.matching.tree', 'ArgStep'),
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
        ('paal.hir.matching.tree', 'AttrStep'),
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
    installer_sha1='5ae3096404038b43373996c7efa24525c18a0a3a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('rules', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('root_t"
            "rees', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fallback_tree'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('dispatch_by', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',"
            " False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'CompiledRuleTree'),
    ),
)
def _process_dataclass__5ae3096404038b43373996c7efa24525c18a0a3a():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__dispatch_by__ = __paal_dataclass__spec__.fields[4].default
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
                    self.rules == other.rules and
                    self.root_trees == other.root_trees and
                    self.fallback_tree == other.fallback_tree and
                    self.dispatch_by == other.dispatch_by
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'rules', 'root_trees', 'fallback_tree', 'dispatch_by'))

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
                self.rules,
                self.root_trees,
                self.fallback_tree,
                self.dispatch_by,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            rules,
            root_trees,
            fallback_tree,
            dispatch_by=__paal_dataclass__init__default__dispatch_by__,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'rules', rules)
            __paal_dataclass__object_setattr__(self, 'root_trees', root_trees)
            __paal_dataclass__object_setattr__(self, 'fallback_tree', fallback_tree)
            __paal_dataclass__object_setattr__(self, 'dispatch_by', dispatch_by)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'name',
                'rules',
                'root_trees',
                'fallback_tree',
                'dispatch_by',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"rules={self.rules!r}, "
                f"root_trees={self.root_trees!r}, "
                f"fallback_tree={self.fallback_tree!r}, "
                f"dispatch_by={self.dispatch_by!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c2dd5bb4a9d8899c7c0b8ae9742186e9bb128fc8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('extractor', True, True, None, True, False, None, False, None), 'instance', 'missing',"
            " False),), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (F"
            "alse,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'ExtractStep'),
    ),
)
def _process_dataclass__c2dd5bb4a9d8899c7c0b8ae9742186e9bb128fc8():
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
                    self.extractor == other.extractor
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('extractor',))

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
                self.extractor,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            extractor,
        ):
            __paal_dataclass__object_setattr__(self, 'extractor', extractor)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'extractor',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"extractor={self.extractor!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e7c117902676bb019aa88dda4817b908c006422d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('test', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('body', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fallthr"
            "ough', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,"
            "), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'GuardNode'),
    ),
)
def _process_dataclass__e7c117902676bb019aa88dda4817b908c006422d():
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
                    self.test == other.test and
                    self.body == other.body and
                    self.fallthrough == other.fallthrough
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('test', 'body', 'fallthrough'))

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
                self.test,
                self.body,
                self.fallthrough,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            test,
            body,
            fallthrough,
        ):
            __paal_dataclass__object_setattr__(self, 'test', test)
            __paal_dataclass__object_setattr__(self, 'body', body)
            __paal_dataclass__object_setattr__(self, 'fallthrough', fallthrough)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'test',
                'body',
                'fallthrough',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"test={self.test!r}, "
                f"body={self.body!r}, "
                f"fallthrough={self.fallthrough!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8336adab25fedd0c1f98a3425dde7b5b2c3b4a23',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('op', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('length', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), "
            "('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'LenTest'),
    ),
)
def _process_dataclass__8336adab25fedd0c1f98a3425dde7b5b2c3b4a23():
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
                    self.path == other.path and
                    self.op == other.op and
                    self.length == other.length
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('path', 'op', 'length'))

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
                self.op,
                self.length,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            path,
            op,
            length,
        ):
            __paal_dataclass__object_setattr__(self, 'path', path)
            __paal_dataclass__object_setattr__(self, 'op', op)
            __paal_dataclass__object_setattr__(self, 'length', length)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'path',
                'op',
                'length',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}, "
                f"op={self.op!r}, "
                f"length={self.length!r}"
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
        ('paal.hir.matching.tree', 'NotNoneTest'),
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
    installer_sha1='605de032f1b2fdacceda27066dbe19b74185696d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('inner', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'NotTest'),
    ),
)
def _process_dataclass__605de032f1b2fdacceda27066dbe19b74185696d():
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
                    self.path == other.path and
                    self.inner == other.inner
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('path', 'inner'))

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
                self.inner,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            path,
            inner,
        ):
            __paal_dataclass__object_setattr__(self, 'path', path)
            __paal_dataclass__object_setattr__(self, 'inner', inner)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'path',
                'inner',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}, "
                f"inner={self.inner!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bd76b64b277c4bc655db3dd7ca1f52f283a75718',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('fn', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('name', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('"
            "add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'PredTest'),
    ),
)
def _process_dataclass__bd76b64b277c4bc655db3dd7ca1f52f283a75718():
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
                    self.path == other.path and
                    self.fn == other.fn and
                    self.name == other.name
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('path', 'fn', 'name'))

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
                self.fn,
                self.name,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            path,
            fn,
            name,
        ):
            __paal_dataclass__object_setattr__(self, 'path', path)
            __paal_dataclass__object_setattr__(self, 'fn', fn)
            __paal_dataclass__object_setattr__(self, 'name', name)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'path',
                'fn',
                'name',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}, "
                f"fn={self.fn!r}, "
                f"name={self.name!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ceb31a1c533c279ce04d88621d348fcb453a91d3',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('other', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'SameTest'),
    ),
)
def _process_dataclass__ceb31a1c533c279ce04d88621d348fcb453a91d3():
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
                    self.path == other.path and
                    self.other == other.other
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('path', 'other'))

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
                self.other,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            path,
            other,
        ):
            __paal_dataclass__object_setattr__(self, 'path', path)
            __paal_dataclass__object_setattr__(self, 'other', other)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'path',
                'other',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}, "
                f"other={self.other!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8e884b90f659072a2e8c978016e7063058a9c3aa',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('key', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('body', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'SwitchBranch'),
    ),
)
def _process_dataclass__8e884b90f659072a2e8c978016e7063058a9c3aa():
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
                    self.key == other.key and
                    self.body == other.body
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('key', 'body'))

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
                self.key,
                self.body,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            key,
            body,
        ):
            __paal_dataclass__object_setattr__(self, 'key', key)
            __paal_dataclass__object_setattr__(self, 'body', body)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'key',
                'body',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"key={self.key!r}, "
                f"body={self.body!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='39153406157f64c84769068e046e9e3c250c8f20',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('kind', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('branche"
            "s', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fallthrough', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('a"
            "dd', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'SwitchNode'),
    ),
)
def _process_dataclass__39153406157f64c84769068e046e9e3c250c8f20():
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
                    self.path == other.path and
                    self.kind == other.kind and
                    self.branches == other.branches and
                    self.fallthrough == other.fallthrough
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('path', 'kind', 'branches', 'fallthrough'))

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
                self.kind,
                self.branches,
                self.fallthrough,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            path,
            kind,
            branches,
            fallthrough,
        ):
            __paal_dataclass__object_setattr__(self, 'path', path)
            __paal_dataclass__object_setattr__(self, 'kind', kind)
            __paal_dataclass__object_setattr__(self, 'branches', branches)
            __paal_dataclass__object_setattr__(self, 'fallthrough', fallthrough)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'path',
                'kind',
                'branches',
                'fallthrough',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}, "
                f"kind={self.kind!r}, "
                f"branches={self.branches!r}, "
                f"fallthrough={self.fallthrough!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='392773a95bc6d235fb63a6a1a8808f37bb0eeac2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('trait', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'TraitTest'),
    ),
)
def _process_dataclass__392773a95bc6d235fb63a6a1a8808f37bb0eeac2():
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
                    self.path == other.path and
                    self.trait == other.trait
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('path', 'trait'))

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
                self.trait,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            path,
            trait,
        ):
            __paal_dataclass__object_setattr__(self, 'path', path)
            __paal_dataclass__object_setattr__(self, 'trait', trait)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'path',
                'trait',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}, "
                f"trait={self.trait!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cc7d2cd46023971ddfc8d3e8b99bc31512aabf5b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('rule_index', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", False), (('arg_paths', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('infallible', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fall"
            "through', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((Fal"
            "se,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'TryActionNode'),
    ),
)
def _process_dataclass__cc7d2cd46023971ddfc8d3e8b99bc31512aabf5b():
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
                    self.rule_index == other.rule_index and
                    self.arg_paths == other.arg_paths and
                    self.infallible == other.infallible and
                    self.fallthrough == other.fallthrough
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('rule_index', 'arg_paths', 'infallible', 'fallthrough'))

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
                self.rule_index,
                self.arg_paths,
                self.infallible,
                self.fallthrough,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            rule_index,
            arg_paths,
            infallible,
            fallthrough,
        ):
            __paal_dataclass__object_setattr__(self, 'rule_index', rule_index)
            __paal_dataclass__object_setattr__(self, 'arg_paths', arg_paths)
            __paal_dataclass__object_setattr__(self, 'infallible', infallible)
            __paal_dataclass__object_setattr__(self, 'fallthrough', fallthrough)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rule_index',
                'arg_paths',
                'infallible',
                'fallthrough',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rule_index={self.rule_index!r}, "
                f"arg_paths={self.arg_paths!r}, "
                f"infallible={self.infallible!r}, "
                f"fallthrough={self.fallthrough!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='336ff52ca15e0477ad370d83f301908b921f5afa',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('types', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('exact'"
            ", True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), "
            "('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'TypeTest'),
    ),
)
def _process_dataclass__336ff52ca15e0477ad370d83f301908b921f5afa():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__exact__ = __paal_dataclass__spec__.fields[2].default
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
                    self.path == other.path and
                    self.types == other.types and
                    self.exact == other.exact
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('path', 'types', 'exact'))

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
                self.types,
                self.exact,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            path,
            types,
            exact=__paal_dataclass__init__default__exact__,
        ):
            __paal_dataclass__object_setattr__(self, 'path', path)
            __paal_dataclass__object_setattr__(self, 'types', types)
            __paal_dataclass__object_setattr__(self, 'exact', exact)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'path',
                'types',
                'exact',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}, "
                f"types={self.types!r}, "
                f"exact={self.exact!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='64b93ac09cb3d83b5a6b6b7fc8c61da4c19a0e9b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('path', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('op', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('value', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ("
            "'add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'ValTest'),
    ),
)
def _process_dataclass__64b93ac09cb3d83b5a6b6b7fc8c61da4c19a0e9b():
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
                    self.path == other.path and
                    self.op == other.op and
                    self.value == other.value
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('path', 'op', 'value'))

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
                self.op,
                self.value,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            path,
            op,
            value,
        ):
            __paal_dataclass__object_setattr__(self, 'path', path)
            __paal_dataclass__object_setattr__(self, 'op', op)
            __paal_dataclass__object_setattr__(self, 'value', value)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'path',
                'op',
                'value',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"path={self.path!r}, "
                f"op={self.op!r}, "
                f"value={self.value!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7b73430f6b8fdf6635ac1af2941d5c329657fcbc',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('tests', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('arg_paths', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r"
            "ule_index', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('infallibl"
            "e', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('root_types', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', False), (('root_exact', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', Fals"
            "e), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', '_Row'),
    ),
)
def _process_dataclass__7b73430f6b8fdf6635ac1af2941d5c329657fcbc():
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
                    self.tests == other.tests and
                    self.arg_paths == other.arg_paths and
                    self.rule_index == other.rule_index and
                    self.infallible == other.infallible and
                    self.root_types == other.root_types and
                    self.root_exact == other.root_exact
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('tests', 'arg_paths', 'rule_index', 'infallible', 'root_types', 'root_exact'))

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
                self.tests,
                self.arg_paths,
                self.rule_index,
                self.infallible,
                self.root_types,
                self.root_exact,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            tests,
            arg_paths,
            rule_index,
            infallible,
            root_types,
            root_exact,
        ):
            __paal_dataclass__object_setattr__(self, 'tests', tests)
            __paal_dataclass__object_setattr__(self, 'arg_paths', arg_paths)
            __paal_dataclass__object_setattr__(self, 'rule_index', rule_index)
            __paal_dataclass__object_setattr__(self, 'infallible', infallible)
            __paal_dataclass__object_setattr__(self, 'root_types', root_types)
            __paal_dataclass__object_setattr__(self, 'root_exact', root_exact)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'tests',
                'arg_paths',
                'rule_index',
                'infallible',
                'root_types',
                'root_exact',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"tests={self.tests!r}, "
                f"arg_paths={self.arg_paths!r}, "
                f"rule_index={self.rule_index!r}, "
                f"infallible={self.infallible!r}, "
                f"root_types={self.root_types!r}, "
                f"root_exact={self.root_exact!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
