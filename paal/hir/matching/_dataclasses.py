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
    installer_sha1='3b35891148490eaf41aaf4e196ba4e670f456d93',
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
def _process_dataclass__3b35891148490eaf41aaf4e196ba4e670f456d93():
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
            annotation_fields=('module_name', 'file_path', 'root_dir'),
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
    installer_sha1='a86a54c47c877b2e9e30b31761ee28097830f7ee',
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
def _process_dataclass__a86a54c47c877b2e9e30b31761ee28097830f7ee():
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
            annotation_fields=('matcher_name', 'owner_module', 'aot_module', 'out_path', 'status', 'num_rules', 'num_roots'),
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
    installer_sha1='3f720ea4d7486f838f4a5edf7f44df57964f3fec',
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
            "e, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add', False), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.codegen', 'CompiledSource'),
    ),
)
def _process_dataclass__3f720ea4d7486f838f4a5edf7f44df57964f3fec():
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
                    self.fingerprint == other.fingerprint and
                    self.trace == other.trace and
                    self.rule_names == other.rule_names and
                    self.root_specs == other.root_specs and
                    self.bindings == other.bindings and
                    self.fallback_fn_name == other.fallback_fn_name and
                    self.fallback_source == other.fallback_source and
                    self.module_source == other.module_source
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'fingerprint', 'trace', 'rule_names', 'root_specs', 'bindings', 'fallback_fn_name', 'fallback_source', 'module_source'))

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

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=('name', 'fingerprint', 'trace', 'rule_names', 'root_specs', 'bindings', 'fallback_fn_name', 'fallback_source', 'module_source'),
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
                f"module_source={self.module_source!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2e0ed3d44fb698ff6cad9d8d734030755114de8b',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('root_cls', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('fn_name', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "source', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('direct_sym',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ("
            "'add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.codegen', 'RootFunctionSpec'),
    ),
)
def _process_dataclass__2e0ed3d44fb698ff6cad9d8d734030755114de8b():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__direct_sym__ = __paal_dataclass__spec__.fields[3].default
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
                    self.root_cls == other.root_cls and
                    self.fn_name == other.fn_name and
                    self.source == other.source and
                    self.direct_sym == other.direct_sym
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('root_cls', 'fn_name', 'source', 'direct_sym'))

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
                self.root_cls,
                self.fn_name,
                self.source,
                self.direct_sym,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            root_cls,
            fn_name,
            source,
            direct_sym=__paal_dataclass__init__default__direct_sym__,
        ):
            __paal_dataclass__object_setattr__(self, 'root_cls', root_cls)
            __paal_dataclass__object_setattr__(self, 'fn_name', fn_name)
            __paal_dataclass__object_setattr__(self, 'source', source)
            __paal_dataclass__object_setattr__(self, 'direct_sym', direct_sym)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=('root_cls', 'fn_name', 'source', 'direct_sym'),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"root_cls={self.root_cls!r}, "
                f"fn_name={self.fn_name!r}, "
                f"source={self.source!r}, "
                f"direct_sym={self.direct_sym!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='01e8f86bceba20e9dc5c71edfd67e7ec17728474',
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
def _process_dataclass__01e8f86bceba20e9dc5c71edfd67e7ec17728474():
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
            annotation_fields=('rules', 'by_producer', 'name'),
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
    installer_sha1='4aaf15967e1868cb80265e1fe8896f94b995ba3c',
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
def _process_dataclass__4aaf15967e1868cb80265e1fe8896f94b995ba3c():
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
            annotation_fields=('consumers', 'kills'),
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
    installer_sha1='f5ef0b3e322aab5001628b449d9afbf336e83112',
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
    ),
)
def _process_dataclass__f5ef0b3e322aab5001628b449d9afbf336e83112():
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
            annotation_fields=('bind',),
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
    installer_sha1='67cda7f70b38f3c5f2a85b400e88531bed15b332',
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
    ),
)
def _process_dataclass__67cda7f70b38f3c5f2a85b400e88531bed15b332():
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
            annotation_fields=('attr', 'value'),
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
    installer_sha1='fadc0365d4838814e215badb4e5b3f47fc2da280',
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
    ),
)
def _process_dataclass__fadc0365d4838814e215badb4e5b3f47fc2da280():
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
            annotation_fields=('attr', 'values'),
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
    installer_sha1='aed68d4317112a22353ef4a935b327eb429e6cb0',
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
def _process_dataclass__aed68d4317112a22353ef4a935b327eb429e6cb0():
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
            annotation_fields=('types',),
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
    installer_sha1='1ca4a1a7a50a358c042039c1b7782c9e8af488bc',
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
def _process_dataclass__1ca4a1a7a50a358c042039c1b7782c9e8af488bc():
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
            annotation_fields=('value', 'by_identity', 'bind'),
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
    installer_sha1='b9470f9544653528a2f9874572000436234d5fd7',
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
def _process_dataclass__b9470f9544653528a2f9874572000436234d5fd7():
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
            annotation_fields=('extractor', 'inner', 'bind_raw'),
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
    installer_sha1='16ea459a8158203c98b0a9a15877c3bafe56b9ca',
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
def _process_dataclass__16ea459a8158203c98b0a9a15877c3bafe56b9ca():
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
            annotation_fields=('name', 'fn', 'fallible', 'pure', 'identity_unless_type'),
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
    installer_sha1='8c0061a7afe481542f0645ebcbb8e3a45c1830ac',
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
def _process_dataclass__8c0061a7afe481542f0645ebcbb8e3a45c1830ac():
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
            annotation_fields=('values', 'bind'),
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
    installer_sha1='db02023058bcd94a8e087b325e31aa9360899e98',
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
def _process_dataclass__db02023058bcd94a8e087b325e31aa9360899e98():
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
            annotation_fields=('_keys', '_vals'),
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
    installer_sha1='f47db368223adb8a0e9b1b03ebf4d223eafb0792',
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
def _process_dataclass__f47db368223adb8a0e9b1b03ebf4d223eafb0792():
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
            annotation_fields=('value',),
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
    installer_sha1='c6913cdc678d4a8e6ab3198a79a20d6f38492550',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('types', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('args', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('attrs', "
            "True, True, None, True, False, None, False, None), 'instance', 'value', False), (('exact_args', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False), (('commutative', True, True, None, T"
            "rue, False, None, False, None), 'instance', 'value', False), (('exact_type', True, True, None, True, False"
            ", None, False, None), 'instance', 'value', False), (('bind', True, True, None, True, False, None, False, N"
            "one), 'instance', 'value', False), (('pred', True, True, None, True, False, None, False, None), 'instance'"
            ", 'value', False)), False), ((False,), (), ('add', False), (False, True), ((), (), False, False), (), (Fal"
            "se,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.patterns', 'OpPat'),
    ),
)
def _process_dataclass__c6913cdc678d4a8e6ab3198a79a20d6f38492550():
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
            types,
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
            annotation_fields=('types', 'args', 'attrs', 'exact_args', 'commutative', 'exact_type', 'bind', 'pred'),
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
    installer_sha1='cfd466199f144b58dca495857a19a08ce7e97a1c',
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
def _process_dataclass__cfd466199f144b58dca495857a19a08ce7e97a1c():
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
            annotation_fields=('alts', 'bind'),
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
    installer_sha1='f497a628c14fcd87941bada9144e47daf5b70f48',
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
def _process_dataclass__f497a628c14fcd87941bada9144e47daf5b70f48():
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
            annotation_fields=('fn', 'name'),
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
    installer_sha1='de23c03a2befc015fb70dedb4dded713e697afa5',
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
def _process_dataclass__de23c03a2befc015fb70dedb4dded713e697afa5():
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
            annotation_fields=('fn', 'inner', 'name', 'bind'),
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
    installer_sha1='8335aaf392e258fd96089703aaf64c8e10e0c4ea',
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
def _process_dataclass__8335aaf392e258fd96089703aaf64c8e10e0c4ea():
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
            annotation_fields=('rep',),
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
    installer_sha1='9677614b94e7d3d1c6f9615745d2c2f745cc39da',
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
def _process_dataclass__9677614b94e7d3d1c6f9615745d2c2f745cc39da():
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
            annotation_fields=('types', 'exact', 'bind'),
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
    installer_sha1='d3d8943254350a5e660e61d2f1854bfa998750ac',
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
def _process_dataclass__d3d8943254350a5e660e61d2f1854bfa998750ac():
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
            annotation_fields=('values',),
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
    installer_sha1='0958d6ee96cde27e47b8d21d51fe8cb9ba3fd1e6',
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
def _process_dataclass__0958d6ee96cde27e47b8d21d51fe8cb9ba3fd1e6():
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
            annotation_fields=('name', 'typ'),
            return_type=None,
        )

    return _process_dataclass


@_register(
    installer_sha1='2e08ae8aae7c6be0197250f7495d6669defd8a9d',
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
def _process_dataclass__2e08ae8aae7c6be0197250f7495d6669defd8a9d():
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
            annotation_fields=('name', 'pattern', 'handler', 'call_mode', 'param_vars', 'pass_ctx', 'priority', 'group', 'infallible'),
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
    installer_sha1='f02fba85ba2225c7550ee034053854544047ed46',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('rules', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('name', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.rules', 'RuleSet'),
    ),
)
def _process_dataclass__f02fba85ba2225c7550ee034053854544047ed46():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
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
                    self.name == other.name
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('rules', 'name'))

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
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            rules=__paal_dataclass__init__default__rules__,
            name=__paal_dataclass__init__default__name__,
        ):
            __paal_dataclass__object_setattr__(self, 'rules', rules)
            __paal_dataclass__object_setattr__(self, 'name', name)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=('rules', 'name'),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rules={self.rules!r}, "
                f"name={self.name!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4d08a04586b3fa9b5ad60a0e8f2055fe7afc812f',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('fingerprint', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "table', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fallback', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'missing', False), (('module', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', False), (('stats', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'value', False), (('prebuilt', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'value', False), (('_source', True, True, None, True, False, None, False, None), '"
            "instance', 'value', False), (('_ruleset', True, True, None, True, False, None, False, None), 'instance', '"
            "value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False"
            ",), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.runtime', 'CompiledMatcher'),
    ),
)
def _process_dataclass__4d08a04586b3fa9b5ad60a0e8f2055fe7afc812f():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___ruleset__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default___source__ = __paal_dataclass__spec__.fields[7].default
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
                    self._source == other._source and
                    self._ruleset == other._ruleset
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'fingerprint', 'table', 'fallback', 'module', 'stats', 'prebuilt', '_source', '_ruleset'))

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
            __paal_dataclass__object_setattr__(self, '_source', _source)
            __paal_dataclass__object_setattr__(self, '_ruleset', _ruleset)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=('name', 'fingerprint', 'table', 'fallback', 'module', 'stats', 'prebuilt', '_source', '_ruleset'),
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
                f"_source={self._source!r}, "
                f"_ruleset={self._ruleset!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9ef7d060b7615145ce508db22619836c5473c3e7',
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
def _process_dataclass__9ef7d060b7615145ce508db22619836c5473c3e7():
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
            annotation_fields=('rules_fn', 'owner_module', 'aot_module'),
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
    installer_sha1='52b207bf279691ea809103d11b677e5b75bb37b6',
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
def _process_dataclass__52b207bf279691ea809103d11b677e5b75bb37b6():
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
            annotation_fields=('name', 'attempts', 'hits'),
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
    installer_sha1='8e99a0c65012341456eebb2890ca198ee4b29f46',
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
def _process_dataclass__8e99a0c65012341456eebb2890ca198ee4b29f46():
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
            annotation_fields=('index',),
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
    installer_sha1='d4fabae4f0b3f8bab35c1ec5e452640eb4e5684e',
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
def _process_dataclass__d4fabae4f0b3f8bab35c1ec5e452640eb4e5684e():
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
            annotation_fields=('name',),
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
    installer_sha1='ee72c5b187abab434f8b39f36d812a18138f7028',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('name', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('rules', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('root_t"
            "rees', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('fallback_tree'"
            ", True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), ()"
            ", ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.matching.tree', 'CompiledRuleTree'),
    ),
)
def _process_dataclass__ee72c5b187abab434f8b39f36d812a18138f7028():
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
                    self.rules == other.rules and
                    self.root_trees == other.root_trees and
                    self.fallback_tree == other.fallback_tree
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('name', 'rules', 'root_trees', 'fallback_tree'))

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
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            name,
            rules,
            root_trees,
            fallback_tree,
        ):
            __paal_dataclass__object_setattr__(self, 'name', name)
            __paal_dataclass__object_setattr__(self, 'rules', rules)
            __paal_dataclass__object_setattr__(self, 'root_trees', root_trees)
            __paal_dataclass__object_setattr__(self, 'fallback_tree', fallback_tree)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=('name', 'rules', 'root_trees', 'fallback_tree'),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"name={self.name!r}, "
                f"rules={self.rules!r}, "
                f"root_trees={self.root_trees!r}, "
                f"fallback_tree={self.fallback_tree!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='058f8d8c2bef2e51cd8aec56ac1b8a7ffa89aa07',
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
def _process_dataclass__058f8d8c2bef2e51cd8aec56ac1b8a7ffa89aa07():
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
            annotation_fields=('extractor',),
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
    installer_sha1='9c547060574e01ead4d3228ba01e64a1a8095ff2',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), (), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (F"
            "alse,), (False,), (None,)))"
        ),
    ),
    cls_names=(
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
    installer_sha1='f1348b2de392a6be9e57a9d7eb6b20344a510f81',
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
def _process_dataclass__f1348b2de392a6be9e57a9d7eb6b20344a510f81():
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
            annotation_fields=('test', 'body', 'fallthrough'),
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
    installer_sha1='d5a6c668dbd95b5ab6ab5c4704dc6978e5048494',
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
def _process_dataclass__d5a6c668dbd95b5ab6ab5c4704dc6978e5048494():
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
            annotation_fields=('path', 'op', 'length'),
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
    installer_sha1='37acbc01496302029ece0691fe0ed377b7acbb41',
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
def _process_dataclass__37acbc01496302029ece0691fe0ed377b7acbb41():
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
            annotation_fields=('path',),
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
    installer_sha1='a4f4f29e1dd6702affbb6102d8a6f720fea80784',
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
def _process_dataclass__a4f4f29e1dd6702affbb6102d8a6f720fea80784():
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
            annotation_fields=('path', 'fn', 'name'),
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
    installer_sha1='a89a08a629bc903af22a26d01f1eba1c16fadfd2',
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
def _process_dataclass__a89a08a629bc903af22a26d01f1eba1c16fadfd2():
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
            annotation_fields=('path', 'other'),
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
    installer_sha1='430ef6549299e11ab09bb3b618b90af0daf57fbe',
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
def _process_dataclass__430ef6549299e11ab09bb3b618b90af0daf57fbe():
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
            annotation_fields=('key', 'body'),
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
    installer_sha1='2dd0efbf25d1cde18e26236a6fb39c3698efdc0f',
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
def _process_dataclass__2dd0efbf25d1cde18e26236a6fb39c3698efdc0f():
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
            annotation_fields=('path', 'kind', 'branches', 'fallthrough'),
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
    installer_sha1='1000a3b77682d784dc023ac2a6554331fbd3aea7',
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
def _process_dataclass__1000a3b77682d784dc023ac2a6554331fbd3aea7():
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
            annotation_fields=('rule_index', 'arg_paths', 'infallible', 'fallthrough'),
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
    installer_sha1='5744e48d0a76da975c6ad3b08383a5028562fe04',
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
def _process_dataclass__5744e48d0a76da975c6ad3b08383a5028562fe04():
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
            annotation_fields=('path', 'types', 'exact'),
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
    installer_sha1='55623927e2332ccb3e1acca0f32241613b93f614',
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
def _process_dataclass__55623927e2332ccb3e1acca0f32241613b93f614():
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
            annotation_fields=('path', 'op', 'value'),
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
    installer_sha1='28eb27bfe5400a21ef1c860ab1d415c51e5c094c',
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
def _process_dataclass__28eb27bfe5400a21ef1c860ab1d415c51e5c094c():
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
            annotation_fields=('tests', 'arg_paths', 'rule_index', 'infallible', 'root_types', 'root_exact'),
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
