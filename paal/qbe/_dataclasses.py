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


IMPLEMENTATION_KEY = '3c353bb132fd208b512f651cc4977cd6e4e460dc00e4caf6dc1da471b91527d9'


@_register(
    installer_sha1='8830383aab5971911bd20d627e19b0399e1d3792',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('nmem', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('zflag', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('lflag', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('ad"
            "d',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.amd64.types', 'Amd64Op'),
    ),
)
def _process_dataclass__8830383aab5971911bd20d627e19b0399e1d3792():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__lflag__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__nmem__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__zflag__ = __dc_gen__spec__.fields[1].default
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
                    self.nmem == other.nmem and
                    self.zflag == other.zflag and
                    self.lflag == other.lflag
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('nmem', 'zflag', 'lflag'))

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
                self.nmem,
                self.zflag,
                self.lflag,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            nmem=__dc_gen__init__default__nmem__,
            zflag=__dc_gen__init__default__zflag__,
            lflag=__dc_gen__init__default__lflag__,
        ):
            __dc_gen__object_setattr__(self, 'nmem', nmem)
            __dc_gen__object_setattr__(self, 'zflag', zflag)
            __dc_gen__object_setattr__(self, 'lflag', lflag)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'nmem',
                'zflag',
                'lflag',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"nmem={self.nmem!r}, "
                f"zflag={self.zflag!r}, "
                f"lflag={self.lflag!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ec3adecec92a3ff417a108ba49651a0ea23d40e8',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('is_store', True, True, None, True, False, None, False, None), 'instance', 'missing', "
            "False), (('cls', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r1',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('r2', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('base', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('off', True, True, None, True, False, None, False, "
            "None), 'instance', 'missing', False), (('is_slot', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'value', False), (('is_spill', True, True, None, True, False, None, False, None), 'instance', 'val"
            "ue', False)), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.arm64.pair', 'MemPair'),
    ),
)
def _process_dataclass__ec3adecec92a3ff417a108ba49651a0ea23d40e8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__is_slot__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__is_spill__ = __dc_gen__spec__.fields[7].default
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
                    self.is_store == other.is_store and
                    self.cls == other.cls and
                    self.r1 == other.r1 and
                    self.r2 == other.r2 and
                    self.base == other.base and
                    self.off == other.off and
                    self.is_slot == other.is_slot and
                    self.is_spill == other.is_spill
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('is_store', 'cls', 'r1', 'r2', 'base', 'off', 'is_slot', 'is_spill'))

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
                self.is_store,
                self.cls,
                self.r1,
                self.r2,
                self.base,
                self.off,
                self.is_slot,
                self.is_spill,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            is_store,
            cls,
            r1,
            r2,
            base,
            off,
            is_slot=__dc_gen__init__default__is_slot__,
            is_spill=__dc_gen__init__default__is_spill__,
        ):
            __dc_gen__object_setattr__(self, 'is_store', is_store)
            __dc_gen__object_setattr__(self, 'cls', cls)
            __dc_gen__object_setattr__(self, 'r1', r1)
            __dc_gen__object_setattr__(self, 'r2', r2)
            __dc_gen__object_setattr__(self, 'base', base)
            __dc_gen__object_setattr__(self, 'off', off)
            __dc_gen__object_setattr__(self, 'is_slot', is_slot)
            __dc_gen__object_setattr__(self, 'is_spill', is_spill)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'is_store',
                'cls',
                'r1',
                'r2',
                'base',
                'off',
                'is_slot',
                'is_spill',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"is_store={self.is_store!r}, "
                f"cls={self.cls!r}, "
                f"r1={self.r1!r}, "
                f"r2={self.r2!r}, "
                f"base={self.base!r}, "
                f"off={self.off!r}, "
                f"is_slot={self.is_slot!r}, "
                f"is_spill={self.is_spill!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5c6b658f1c9efbe08788ec8191b19aca6c69ec04',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('type', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False"
            "), (('arg', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('s1', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('s2', True, True, None, True"
            ", False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('set_none',), (False,"
            " False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.cfg', '_Jmp'),
    ),
)
def _process_dataclass__5c6b658f1c9efbe08788ec8191b19aca6c69ec04():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__arg__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__s1__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__s2__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[0].default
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
                    self.type == other.type and
                    self.arg == other.arg and
                    self.s1 == other.s1 and
                    self.s2 == other.s2
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            type=__dc_gen__init__default__type__,
            arg=__dc_gen__init__default__arg__,
            s1=__dc_gen__init__default__s1__,
            s2=__dc_gen__init__default__s2__,
        ):
            self.type = type
            self.arg = arg
            self.s1 = s1
            self.s2 = s2

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'arg',
                's1',
                's2',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"type={self.type!r}")
            parts.append(f"arg={self.arg!r}")
            if (s := __dc_gen__short_repr__(self.s1)) is not None:
                parts.append(f"s1={s}")
            if (s := __dc_gen__short_repr__(self.s2)) is not None:
                parts.append(f"s2={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ee0c8201d2ba6e59dbbf712ffc44e035576b720e',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('zext', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('nopw', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('usew', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), "
            "('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.copy', '_Ext'),
    ),
)
def _process_dataclass__ee0c8201d2ba6e59dbbf712ffc44e035576b720e():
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
                    self.zext == other.zext and
                    self.nopw == other.nopw and
                    self.usew == other.usew
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('zext', 'nopw', 'usew'))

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
                self.zext,
                self.nopw,
                self.usew,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            zext,
            nopw,
            usew,
        ):
            __dc_gen__object_setattr__(self, 'zext', zext)
            __dc_gen__object_setattr__(self, 'nopw', nopw)
            __dc_gen__object_setattr__(self, 'usew', usew)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'zext',
                'nopw',
                'usew',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"zext={self.zext!r}, "
                f"nopw={self.nopw!r}, "
                f"usew={self.usew!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='692e525317c71c148d75c150f1e594c3c5f638d4',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('tid', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('is_ret', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('handl"
            "er', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('handler_indirect"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ctx', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', False), (('ctx_indirect', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('uses_fpr', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False),"
            " ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.emit', 'ColdTramp'),
    ),
)
def _process_dataclass__692e525317c71c148d75c150f1e594c3c5f638d4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__uses_fpr__ = __dc_gen__spec__.fields[6].default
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
                    self.tid == other.tid and
                    self.is_ret == other.is_ret and
                    self.handler == other.handler and
                    self.handler_indirect == other.handler_indirect and
                    self.ctx == other.ctx and
                    self.ctx_indirect == other.ctx_indirect and
                    self.uses_fpr == other.uses_fpr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            tid,
            is_ret,
            handler,
            handler_indirect,
            ctx,
            ctx_indirect,
            uses_fpr=__dc_gen__init__default__uses_fpr__,
        ):
            self.tid = tid
            self.is_ret = is_ret
            self.handler = handler
            self.handler_indirect = handler_indirect
            self.ctx = ctx
            self.ctx_indirect = ctx_indirect
            self.uses_fpr = uses_fpr

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'tid',
                'is_ret',
                'handler',
                'handler_indirect',
                'ctx',
                'ctx_indirect',
                'uses_fpr',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"tid={self.tid!r}, "
                f"is_ret={self.is_ret!r}, "
                f"handler={self.handler!r}, "
                f"handler_indirect={self.handler_indirect!r}, "
                f"ctx={self.ctx!r}, "
                f"ctx_indirect={self.ctx_indirect!r}, "
                f"uses_fpr={self.uses_fpr!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='918801433038adc7d5f4e64aa2b8457dc22a6aeb',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('n', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.emit', '_Asmbits'),
    ),
)
def _process_dataclass__918801433038adc7d5f4e64aa2b8457dc22a6aeb():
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
                    self.n == other.n and
                    self.size == other.size
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            n,
            size,
        ):
            self.n = n
            self.size = size

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'n',
                'size',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"n={self.n!r}, "
                f"size={self.size!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='60856acd8f7146f8414bd3681f16465447d3340e',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, 'auto', False, False, Fal"
            "se, False, False), ((('tmp', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('mem', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('col"
            "d_sites', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('retregs',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('argregs', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('use_r', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', 'short'), (('kill_r', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', 'short'), (('gen_r', True, True, None, True, False, None, False, "
            "None), 'instance', 'missing', 'short'), (('in_r', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'missing', 'short'), (('out_r', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', 'short'), (('use_w', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('kill_w', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('g"
            "en_w', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('in_w', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('out_w', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', 'short'), (('zero_blk', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', 'short'), (('has_phi', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', 'short'), (('phidef_r', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'missing', 'short'), (('phidef_w', True, True, None, True, False, None, False, None)"
            ", 'instance', 'missing', 'short'), (('phiarg_r', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', 'short'), (('phiarg_w', True, True, None, True, False, None, False, None), 'instance', 'm"
            "issing', 'short'), (('stamp', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('seen1', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('"
            "seen2', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('f_w', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('over_state', True, True,"
            " None, True, False, None, False, None), 'instance', 'missing', 'short'), (('over_stamp', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', 'short'), (('m2', True, True, None, True, False, "
            "None, False, None), 'instance', 'missing', 'short'), (('nlv', True, True, None, True, False, None, False, "
            "None), 'instance', 'missing', 'short'), (('rglob', True, True, None, True, False, False, False, None), 'in"
            "stance', 'missing', False), (('freg', True, True, None, True, False, False, False, None), 'instance', 'mis"
            "sing', False), (('nblk', True, True, None, True, False, 'i32', False, None), 'instance', 'missing', False)"
            ", (('nw', True, True, None, True, False, 'i32', False, None), 'instance', 'missing', False), (('nrglob', T"
            "rue, True, None, True, False, 'i32', False, None), 'instance', 'missing', False), (('nrsave0', True, True,"
            " None, True, False, 'i32', False, None), 'instance', 'missing', False), (('nrsave1', True, True, None, Tru"
            "e, False, 'i32', False, None), 'instance', 'missing', False), (('has_f', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.live', '_DenseLive'),
    ),
)
def _process_dataclass__60856acd8f7146f8414bd3681f16465447d3340e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__has_f__ = __dc_gen__spec__.fields[36].default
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
                    self.tmp == other.tmp and
                    self.mem == other.mem and
                    self.cold_sites == other.cold_sites and
                    self.retregs == other.retregs and
                    self.argregs == other.argregs and
                    self.use_r == other.use_r and
                    self.kill_r == other.kill_r and
                    self.gen_r == other.gen_r and
                    self.in_r == other.in_r and
                    self.out_r == other.out_r and
                    self.use_w == other.use_w and
                    self.kill_w == other.kill_w and
                    self.gen_w == other.gen_w and
                    self.in_w == other.in_w and
                    self.out_w == other.out_w and
                    self.zero_blk == other.zero_blk and
                    self.has_phi == other.has_phi and
                    self.phidef_r == other.phidef_r and
                    self.phidef_w == other.phidef_w and
                    self.phiarg_r == other.phiarg_r and
                    self.phiarg_w == other.phiarg_w and
                    self.stamp == other.stamp and
                    self.seen1 == other.seen1 and
                    self.seen2 == other.seen2 and
                    self.f_w == other.f_w and
                    self.over_state == other.over_state and
                    self.over_stamp == other.over_stamp and
                    self.m2 == other.m2 and
                    self.nlv == other.nlv and
                    self.rglob == other.rglob and
                    self.freg == other.freg and
                    self.nblk == other.nblk and
                    self.nw == other.nw and
                    self.nrglob == other.nrglob and
                    self.nrsave0 == other.nrsave0 and
                    self.nrsave1 == other.nrsave1 and
                    self.has_f == other.has_f
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            tmp,
            mem,
            cold_sites,
            retregs,
            argregs,
            use_r,
            kill_r,
            gen_r,
            in_r,
            out_r,
            use_w,
            kill_w,
            gen_w,
            in_w,
            out_w,
            zero_blk,
            has_phi,
            phidef_r,
            phidef_w,
            phiarg_r,
            phiarg_w,
            stamp,
            seen1,
            seen2,
            f_w,
            over_state,
            over_stamp,
            m2,
            nlv,
            rglob,
            freg,
            nblk,
            nw,
            nrglob,
            nrsave0,
            nrsave1,
            has_f=__dc_gen__init__default__has_f__,
        ):
            self.tmp = tmp
            self.mem = mem
            self.cold_sites = cold_sites
            self.retregs = retregs
            self.argregs = argregs
            self.use_r = use_r
            self.kill_r = kill_r
            self.gen_r = gen_r
            self.in_r = in_r
            self.out_r = out_r
            self.use_w = use_w
            self.kill_w = kill_w
            self.gen_w = gen_w
            self.in_w = in_w
            self.out_w = out_w
            self.zero_blk = zero_blk
            self.has_phi = has_phi
            self.phidef_r = phidef_r
            self.phidef_w = phidef_w
            self.phiarg_r = phiarg_r
            self.phiarg_w = phiarg_w
            self.stamp = stamp
            self.seen1 = seen1
            self.seen2 = seen2
            self.f_w = f_w
            self.over_state = over_state
            self.over_stamp = over_stamp
            self.m2 = m2
            self.nlv = nlv
            self.rglob = rglob
            self.freg = freg
            self.nblk = nblk
            self.nw = nw
            self.nrglob = nrglob
            self.nrsave0 = nrsave0
            self.nrsave1 = nrsave1
            self.has_f = has_f

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'tmp',
                'mem',
                'cold_sites',
                'retregs',
                'argregs',
                'use_r',
                'kill_r',
                'gen_r',
                'in_r',
                'out_r',
                'use_w',
                'kill_w',
                'gen_w',
                'in_w',
                'out_w',
                'zero_blk',
                'has_phi',
                'phidef_r',
                'phidef_w',
                'phiarg_r',
                'phiarg_w',
                'stamp',
                'seen1',
                'seen2',
                'f_w',
                'over_state',
                'over_stamp',
                'm2',
                'nlv',
                'rglob',
                'freg',
                'nblk',
                'nw',
                'nrglob',
                'nrsave0',
                'nrsave1',
                'has_f',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.tmp)) is not None:
                parts.append(f"tmp={s}")
            if (s := __dc_gen__short_repr__(self.mem)) is not None:
                parts.append(f"mem={s}")
            if (s := __dc_gen__short_repr__(self.cold_sites)) is not None:
                parts.append(f"cold_sites={s}")
            parts.append(f"retregs={self.retregs!r}")
            parts.append(f"argregs={self.argregs!r}")
            if (s := __dc_gen__short_repr__(self.use_r)) is not None:
                parts.append(f"use_r={s}")
            if (s := __dc_gen__short_repr__(self.kill_r)) is not None:
                parts.append(f"kill_r={s}")
            if (s := __dc_gen__short_repr__(self.gen_r)) is not None:
                parts.append(f"gen_r={s}")
            if (s := __dc_gen__short_repr__(self.in_r)) is not None:
                parts.append(f"in_r={s}")
            if (s := __dc_gen__short_repr__(self.out_r)) is not None:
                parts.append(f"out_r={s}")
            if (s := __dc_gen__short_repr__(self.use_w)) is not None:
                parts.append(f"use_w={s}")
            if (s := __dc_gen__short_repr__(self.kill_w)) is not None:
                parts.append(f"kill_w={s}")
            if (s := __dc_gen__short_repr__(self.gen_w)) is not None:
                parts.append(f"gen_w={s}")
            if (s := __dc_gen__short_repr__(self.in_w)) is not None:
                parts.append(f"in_w={s}")
            if (s := __dc_gen__short_repr__(self.out_w)) is not None:
                parts.append(f"out_w={s}")
            if (s := __dc_gen__short_repr__(self.zero_blk)) is not None:
                parts.append(f"zero_blk={s}")
            if (s := __dc_gen__short_repr__(self.has_phi)) is not None:
                parts.append(f"has_phi={s}")
            if (s := __dc_gen__short_repr__(self.phidef_r)) is not None:
                parts.append(f"phidef_r={s}")
            if (s := __dc_gen__short_repr__(self.phidef_w)) is not None:
                parts.append(f"phidef_w={s}")
            if (s := __dc_gen__short_repr__(self.phiarg_r)) is not None:
                parts.append(f"phiarg_r={s}")
            if (s := __dc_gen__short_repr__(self.phiarg_w)) is not None:
                parts.append(f"phiarg_w={s}")
            if (s := __dc_gen__short_repr__(self.stamp)) is not None:
                parts.append(f"stamp={s}")
            if (s := __dc_gen__short_repr__(self.seen1)) is not None:
                parts.append(f"seen1={s}")
            if (s := __dc_gen__short_repr__(self.seen2)) is not None:
                parts.append(f"seen2={s}")
            if (s := __dc_gen__short_repr__(self.f_w)) is not None:
                parts.append(f"f_w={s}")
            if (s := __dc_gen__short_repr__(self.over_state)) is not None:
                parts.append(f"over_state={s}")
            if (s := __dc_gen__short_repr__(self.over_stamp)) is not None:
                parts.append(f"over_stamp={s}")
            if (s := __dc_gen__short_repr__(self.m2)) is not None:
                parts.append(f"m2={s}")
            if (s := __dc_gen__short_repr__(self.nlv)) is not None:
                parts.append(f"nlv={s}")
            parts.append(f"rglob={self.rglob!r}")
            parts.append(f"freg={self.freg!r}")
            parts.append(f"nblk={self.nblk!r}")
            parts.append(f"nw={self.nw!r}")
            parts.append(f"nrglob={self.nrglob!r}")
            parts.append(f"nrsave0={self.nrsave0!r}")
            parts.append(f"nrsave1={self.nrsave1!r}")
            parts.append(f"has_f={self.has_f!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dfbff15bf651e84d5873d49d3fe2987412e6e0b7',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, 'auto', False, False, Fal"
            "se, False, False), ((('tmp', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sh"
            "ort'), (('mem', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('col"
            "d_sites', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('retregs',"
            " True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('argregs', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('use_r', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', 'short'), (('kill_r', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'missing', 'short'), (('gen_r', True, True, None, True, False, None, False, "
            "None), 'instance', 'missing', 'short'), (('in_r', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'missing', 'short'), (('out_r', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', 'short'), (('use_s', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('kill_s', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('g"
            "en_s', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('out_s', True"
            ", True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('has_phi', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', 'short'), (('phidef_r', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', 'short'), (('phidef_s', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', 'short'), (('phiarg_r', True, True, None, True, False, None, "
            "False, None), 'instance', 'missing', 'short'), (('phiarg_s', True, True, None, True, False, None, False, N"
            "one), 'instance', 'missing', 'short'), (('stamp', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'missing', 'short'), (('seen1', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', 'short'), (('seen2', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('f_set', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('ov"
            "er_state', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('over_sta"
            "mp', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('m2', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('nlv', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', 'short'), (('rglob', True, True, None, True, False, Fa"
            "lse, False, None), 'instance', 'missing', False), (('freg', True, True, None, True, False, False, False, N"
            "one), 'instance', 'missing', False), (('nblk', True, True, None, True, False, 'i32', False, None), 'instan"
            "ce', 'missing', False), (('nrglob', True, True, None, True, False, 'i32', False, None), 'instance', 'missi"
            "ng', False), (('nrsave0', True, True, None, True, False, 'i32', False, None), 'instance', 'missing', False"
            "), (('nrsave1', True, True, None, True, False, 'i32', False, None), 'instance', 'missing', False), (('has_"
            "f', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), ()"
            ", ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.live', '_SparseLive'),
    ),
)
def _process_dataclass__dfbff15bf651e84d5873d49d3fe2987412e6e0b7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__has_f__ = __dc_gen__spec__.fields[33].default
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
                    self.tmp == other.tmp and
                    self.mem == other.mem and
                    self.cold_sites == other.cold_sites and
                    self.retregs == other.retregs and
                    self.argregs == other.argregs and
                    self.use_r == other.use_r and
                    self.kill_r == other.kill_r and
                    self.gen_r == other.gen_r and
                    self.in_r == other.in_r and
                    self.out_r == other.out_r and
                    self.use_s == other.use_s and
                    self.kill_s == other.kill_s and
                    self.gen_s == other.gen_s and
                    self.out_s == other.out_s and
                    self.has_phi == other.has_phi and
                    self.phidef_r == other.phidef_r and
                    self.phidef_s == other.phidef_s and
                    self.phiarg_r == other.phiarg_r and
                    self.phiarg_s == other.phiarg_s and
                    self.stamp == other.stamp and
                    self.seen1 == other.seen1 and
                    self.seen2 == other.seen2 and
                    self.f_set == other.f_set and
                    self.over_state == other.over_state and
                    self.over_stamp == other.over_stamp and
                    self.m2 == other.m2 and
                    self.nlv == other.nlv and
                    self.rglob == other.rglob and
                    self.freg == other.freg and
                    self.nblk == other.nblk and
                    self.nrglob == other.nrglob and
                    self.nrsave0 == other.nrsave0 and
                    self.nrsave1 == other.nrsave1 and
                    self.has_f == other.has_f
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            tmp,
            mem,
            cold_sites,
            retregs,
            argregs,
            use_r,
            kill_r,
            gen_r,
            in_r,
            out_r,
            use_s,
            kill_s,
            gen_s,
            out_s,
            has_phi,
            phidef_r,
            phidef_s,
            phiarg_r,
            phiarg_s,
            stamp,
            seen1,
            seen2,
            f_set,
            over_state,
            over_stamp,
            m2,
            nlv,
            rglob,
            freg,
            nblk,
            nrglob,
            nrsave0,
            nrsave1,
            has_f=__dc_gen__init__default__has_f__,
        ):
            self.tmp = tmp
            self.mem = mem
            self.cold_sites = cold_sites
            self.retregs = retregs
            self.argregs = argregs
            self.use_r = use_r
            self.kill_r = kill_r
            self.gen_r = gen_r
            self.in_r = in_r
            self.out_r = out_r
            self.use_s = use_s
            self.kill_s = kill_s
            self.gen_s = gen_s
            self.out_s = out_s
            self.has_phi = has_phi
            self.phidef_r = phidef_r
            self.phidef_s = phidef_s
            self.phiarg_r = phiarg_r
            self.phiarg_s = phiarg_s
            self.stamp = stamp
            self.seen1 = seen1
            self.seen2 = seen2
            self.f_set = f_set
            self.over_state = over_state
            self.over_stamp = over_stamp
            self.m2 = m2
            self.nlv = nlv
            self.rglob = rglob
            self.freg = freg
            self.nblk = nblk
            self.nrglob = nrglob
            self.nrsave0 = nrsave0
            self.nrsave1 = nrsave1
            self.has_f = has_f

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'tmp',
                'mem',
                'cold_sites',
                'retregs',
                'argregs',
                'use_r',
                'kill_r',
                'gen_r',
                'in_r',
                'out_r',
                'use_s',
                'kill_s',
                'gen_s',
                'out_s',
                'has_phi',
                'phidef_r',
                'phidef_s',
                'phiarg_r',
                'phiarg_s',
                'stamp',
                'seen1',
                'seen2',
                'f_set',
                'over_state',
                'over_stamp',
                'm2',
                'nlv',
                'rglob',
                'freg',
                'nblk',
                'nrglob',
                'nrsave0',
                'nrsave1',
                'has_f',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.tmp)) is not None:
                parts.append(f"tmp={s}")
            if (s := __dc_gen__short_repr__(self.mem)) is not None:
                parts.append(f"mem={s}")
            if (s := __dc_gen__short_repr__(self.cold_sites)) is not None:
                parts.append(f"cold_sites={s}")
            parts.append(f"retregs={self.retregs!r}")
            parts.append(f"argregs={self.argregs!r}")
            if (s := __dc_gen__short_repr__(self.use_r)) is not None:
                parts.append(f"use_r={s}")
            if (s := __dc_gen__short_repr__(self.kill_r)) is not None:
                parts.append(f"kill_r={s}")
            if (s := __dc_gen__short_repr__(self.gen_r)) is not None:
                parts.append(f"gen_r={s}")
            if (s := __dc_gen__short_repr__(self.in_r)) is not None:
                parts.append(f"in_r={s}")
            if (s := __dc_gen__short_repr__(self.out_r)) is not None:
                parts.append(f"out_r={s}")
            if (s := __dc_gen__short_repr__(self.use_s)) is not None:
                parts.append(f"use_s={s}")
            if (s := __dc_gen__short_repr__(self.kill_s)) is not None:
                parts.append(f"kill_s={s}")
            if (s := __dc_gen__short_repr__(self.gen_s)) is not None:
                parts.append(f"gen_s={s}")
            if (s := __dc_gen__short_repr__(self.out_s)) is not None:
                parts.append(f"out_s={s}")
            if (s := __dc_gen__short_repr__(self.has_phi)) is not None:
                parts.append(f"has_phi={s}")
            if (s := __dc_gen__short_repr__(self.phidef_r)) is not None:
                parts.append(f"phidef_r={s}")
            if (s := __dc_gen__short_repr__(self.phidef_s)) is not None:
                parts.append(f"phidef_s={s}")
            if (s := __dc_gen__short_repr__(self.phiarg_r)) is not None:
                parts.append(f"phiarg_r={s}")
            if (s := __dc_gen__short_repr__(self.phiarg_s)) is not None:
                parts.append(f"phiarg_s={s}")
            if (s := __dc_gen__short_repr__(self.stamp)) is not None:
                parts.append(f"stamp={s}")
            if (s := __dc_gen__short_repr__(self.seen1)) is not None:
                parts.append(f"seen1={s}")
            if (s := __dc_gen__short_repr__(self.seen2)) is not None:
                parts.append(f"seen2={s}")
            if (s := __dc_gen__short_repr__(self.f_set)) is not None:
                parts.append(f"f_set={s}")
            if (s := __dc_gen__short_repr__(self.over_state)) is not None:
                parts.append(f"over_state={s}")
            if (s := __dc_gen__short_repr__(self.over_stamp)) is not None:
                parts.append(f"over_stamp={s}")
            if (s := __dc_gen__short_repr__(self.m2)) is not None:
                parts.append(f"m2={s}")
            if (s := __dc_gen__short_repr__(self.nlv)) is not None:
                parts.append(f"nlv={s}")
            parts.append(f"rglob={self.rglob!r}")
            parts.append(f"freg={self.freg!r}")
            parts.append(f"nblk={self.nblk!r}")
            parts.append(f"nrglob={self.nrglob!r}")
            parts.append(f"nrsave0={self.nrsave0!r}")
            parts.append(f"nrsave1={self.nrsave1!r}")
            parts.append(f"has_f={self.has_f!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5d1a476ee5216642c2dae1e10d73a6e5306bd480',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('isphi', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('num', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('bid', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False), (('off', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('ins', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'value', 'or_none'), (('phi_m', True, True, None, True, False, None, False, None)"
            ", 'instance', 'value', 'or_none'), (('phi_p', True, True, None, True, False, None, False, None), 'instance"
            "', 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), ("
            "False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.load', '_Insert'),
    ),
)
def _process_dataclass__5d1a476ee5216642c2dae1e10d73a6e5306bd480():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__bid__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__ins__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__isphi__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__num__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__off__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__phi_m__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__phi_p__ = __dc_gen__spec__.fields[6].default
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
                    self.isphi == other.isphi and
                    self.num == other.num and
                    self.bid == other.bid and
                    self.off == other.off and
                    self.ins == other.ins and
                    self.phi_m == other.phi_m and
                    self.phi_p == other.phi_p
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            isphi=__dc_gen__init__default__isphi__,
            num=__dc_gen__init__default__num__,
            bid=__dc_gen__init__default__bid__,
            off=__dc_gen__init__default__off__,
            ins=__dc_gen__init__default__ins__,
            phi_m=__dc_gen__init__default__phi_m__,
            phi_p=__dc_gen__init__default__phi_p__,
        ):
            self.isphi = isphi
            self.num = num
            self.bid = bid
            self.off = off
            self.ins = ins
            self.phi_m = phi_m
            self.phi_p = phi_p

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'isphi',
                'num',
                'bid',
                'off',
                'ins',
                'phi_m',
                'phi_p',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"isphi={self.isphi!r}")
            parts.append(f"num={self.num!r}")
            parts.append(f"bid={self.bid!r}")
            parts.append(f"off={self.off!r}")
            if (v := self.ins) is not None:
                parts.append(f"ins={v!r}")
            if (v := self.phi_m) is not None:
                parts.append(f"phi_m={v!r}")
            if (s := __dc_gen__short_repr__(self.phi_p)) is not None:
                parts.append(f"phi_p={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4057879347bd19de4e01a5ac775b5b71723a91ea',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('type', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('off', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('blk', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('set"
            "_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.load', '_Loc'),
    ),
)
def _process_dataclass__4057879347bd19de4e01a5ac775b5b71723a91ea():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__blk__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__off__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[0].default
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
                    self.type == other.type and
                    self.off == other.off and
                    self.blk == other.blk
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            type=__dc_gen__init__default__type__,
            off=__dc_gen__init__default__off__,
            blk=__dc_gen__init__default__blk__,
        ):
            self.type = type
            self.off = off
            self.blk = blk

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'type',
                'off',
                'blk',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"type={self.type!r}")
            parts.append(f"off={self.off!r}")
            if (s := __dc_gen__short_repr__(self.blk)) is not None:
                parts.append(f"blk={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c98e0df890f7500185ac2ea2ca5f7c844eac3c70',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('ref', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('off', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('sz', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False), (('cls', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',), (False, Fal"
            "se), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.load', '_Slice'),
    ),
)
def _process_dataclass__c98e0df890f7500185ac2ea2ca5f7c844eac3c70():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__off__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__ref__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__sz__ = __dc_gen__spec__.fields[2].default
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
                    self.off == other.off and
                    self.sz == other.sz and
                    self.cls == other.cls
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            ref=__dc_gen__init__default__ref__,
            off=__dc_gen__init__default__off__,
            sz=__dc_gen__init__default__sz__,
            cls=__dc_gen__init__default__cls__,
        ):
            self.ref = ref
            self.off = off
            self.sz = sz
            self.cls = cls

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ref',
                'off',
                'sz',
                'cls',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ref={self.ref!r}, "
                f"off={self.off!r}, "
                f"sz={self.sz!r}, "
                f"cls={self.cls!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='630af94b39865315afde0a9e6956d2c71f36422b',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('a', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), "
            "(('b', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False)), False), ((False,)"
            ", (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.mem', '_Range'),
    ),
)
def _process_dataclass__630af94b39865315afde0a9e6956d2c71f36422b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__a__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__b__ = __dc_gen__spec__.fields[1].default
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
                    self.a == other.a and
                    self.b == other.b
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            a=__dc_gen__init__default__a__,
            b=__dc_gen__init__default__b__,
        ):
            self.a = a
            self.b = b

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'a',
                'b',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"a={self.a!r}, "
                f"b={self.b!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='200926b7bc651a36d6081c398a0f538f4cc06b7b',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('t', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            " (('sz', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('m', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False), (('l', True, True, None, True, False"
            ", None, False, None), 'instance', 'value', False), (('r', True, True, None, True, False, None, False, None"
            "), 'instance', 'factory', False), (('s', True, True, None, True, False, None, False, None), 'instance', 'v"
            "alue', 'short'), (('st', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'"
            ")), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.mem', '_Slot'),
    ),
)
def _process_dataclass__200926b7bc651a36d6081c398a0f538f4cc06b7b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__l__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__m__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__s__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__sz__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__t__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__factory__r__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__st__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            t=__dc_gen__init__default__t__,
            sz=__dc_gen__init__default__sz__,
            m=__dc_gen__init__default__m__,
            l=__dc_gen__init__default__l__,
            r=__dc_gen__HAS_DEFAULT_FACTORY__,
            s=__dc_gen__init__default__s__,
            st=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.t = t
            self.sz = sz
            self.m = m
            self.l = l
            self.r = __dc_gen__init__factory__r__() if r is __dc_gen__HAS_DEFAULT_FACTORY__ else r
            self.s = s
            self.st = __dc_gen__init__factory__st__() if st is __dc_gen__HAS_DEFAULT_FACTORY__ else st

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                't',
                'sz',
                'm',
                'l',
                'r',
                's',
                'st',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"t={self.t!r}")
            parts.append(f"sz={self.sz!r}")
            parts.append(f"m={self.m!r}")
            parts.append(f"l={self.l!r}")
            parts.append(f"r={self.r!r}")
            if (s := __dc_gen__short_repr__(self.s)) is not None:
                parts.append(f"s={s}")
            if (s := __dc_gen__short_repr__(self.st)) is not None:
                parts.append(f"st={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f0551890b71b764818a7f91ae4958db9ea4ffbc4',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('ip', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False),"
            " (('i', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('i1', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', 'or_none')), False), ((False,), (), ('se"
            "t_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.mem', '_Store'),
    ),
)
def _process_dataclass__f0551890b71b764818a7f91ae4958db9ea4ffbc4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__i__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__i1__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__ip__ = __dc_gen__spec__.fields[0].default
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
                    self.ip == other.ip and
                    self.i == other.i and
                    self.i1 == other.i1
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            ip=__dc_gen__init__default__ip__,
            i=__dc_gen__init__default__i__,
            i1=__dc_gen__init__default__i1__,
        ):
            self.ip = ip
            self.i = i
            self.i1 = i1

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'ip',
                'i',
                'i1',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"ip={self.ip!r}")
            if (v := self.i) is not None:
                parts.append(f"i={v!r}")
            if (v := self.i1) is not None:
                parts.append(f"i1={v!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='11087008ca5f56c845b6af574136bad15477b6c4',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('src', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False)"
            ", (('dst', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('cls', True,"
            " True, None, True, False, 'i32', False, None), 'instance', 'value', False)), False), ((False,), (), ('set_"
            "none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.rega', '_Pm'),
    ),
)
def _process_dataclass__11087008ca5f56c845b6af574136bad15477b6c4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__dst__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__src__ = __dc_gen__spec__.fields[0].default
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
                    self.src == other.src and
                    self.dst == other.dst and
                    self.cls == other.cls
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            src=__dc_gen__init__default__src__,
            dst=__dc_gen__init__default__dst__,
            cls=__dc_gen__init__default__cls__,
        ):
            self.src = src
            self.dst = dst
            self.cls = cls

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'src',
                'dst',
                'cls',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"src={self.src!r}, "
                f"dst={self.dst!r}, "
                f"cls={self.cls!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7d04cdb6c766fa88106facf6c93bf10736b307f9',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('reg', True, True, None, True, False, None, False, None), 'instance', 'missing', 'shor"
            "t'), (('ts', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('rt', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('w', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', 'short'), (('n', True, True, None, True, False, "
            "'i32', False, None), 'instance', 'value', False), (('wmask_lo', True, True, None, True, False, 'u32', Fals"
            "e, None), 'instance', 'value', False), (('wmask_hi', True, True, None, True, False, 'u32', False, None), '"
            "instance', 'value', False), (('rmask_lo', True, True, None, True, False, 'u32', False, None), 'instance', "
            "'value', False), (('rmask_hi', True, True, None, True, False, 'u32', False, None), 'instance', 'value', Fa"
            "lse)), False), ((False,), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.rega', '_RMap'),
    ),
)
def _process_dataclass__7d04cdb6c766fa88106facf6c93bf10736b307f9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__n__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__rmask_hi__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__rmask_lo__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__wmask_hi__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__wmask_lo__ = __dc_gen__spec__.fields[5].default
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
                    self.reg == other.reg and
                    self.ts == other.ts and
                    self.rt == other.rt and
                    self.w == other.w and
                    self.n == other.n and
                    self.wmask_lo == other.wmask_lo and
                    self.wmask_hi == other.wmask_hi and
                    self.rmask_lo == other.rmask_lo and
                    self.rmask_hi == other.rmask_hi
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            reg,
            ts,
            rt,
            w,
            n=__dc_gen__init__default__n__,
            wmask_lo=__dc_gen__init__default__wmask_lo__,
            wmask_hi=__dc_gen__init__default__wmask_hi__,
            rmask_lo=__dc_gen__init__default__rmask_lo__,
            rmask_hi=__dc_gen__init__default__rmask_hi__,
        ):
            self.reg = reg
            self.ts = ts
            self.rt = rt
            self.w = w
            self.n = n
            self.wmask_lo = wmask_lo
            self.wmask_hi = wmask_hi
            self.rmask_lo = rmask_lo
            self.rmask_hi = rmask_hi

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'reg',
                'ts',
                'rt',
                'w',
                'n',
                'wmask_lo',
                'wmask_hi',
                'rmask_lo',
                'rmask_hi',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.reg)) is not None:
                parts.append(f"reg={s}")
            if (s := __dc_gen__short_repr__(self.ts)) is not None:
                parts.append(f"ts={s}")
            if (s := __dc_gen__short_repr__(self.rt)) is not None:
                parts.append(f"rt={s}")
            if (s := __dc_gen__short_repr__(self.w)) is not None:
                parts.append(f"w={s}")
            parts.append(f"n={self.n!r}")
            parts.append(f"wmask_lo={self.wmask_lo!r}")
            parts.append(f"wmask_hi={self.wmask_hi!r}")
            parts.append(f"rmask_lo={self.rmask_lo!r}")
            parts.append(f"rmask_hi={self.rmask_hi!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='34b9e8c69a53c85bdc426eaae204db2dc3bad9f6',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('_ctx', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('_tmp', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('_me"
            "m', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('_pm', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('_pm_status', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', 'short'), (('_pm_cyc', True, True, None, True, "
            "False, None, False, None), 'instance', 'missing', 'short'), (('_m0_ts', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'missing', 'short'), (('_m0_rs', True, True, None, True, False, None, False, "
            "None), 'instance', 'missing', 'short'), (('_ra_k', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'missing', 'short'), (('_ra_v', True, True, None, True, False, None, False, None), 'instance', 'mi"
            "ssing', 'short'), (('_prio_keys', True, True, None, True, False, None, False, None), 'instance', 'missing'"
            ", 'short'), (('_rl_buf', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'"
            "), (('_snap_ts', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('_s"
            "nap_rs', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('_rsave_mas"
            "k', True, True, None, True, False, False, False, None), 'instance', 'value', False), (('_gpr_mask', True, "
            "True, None, True, False, False, False, None), 'instance', 'value', False), (('_fpr_mask', True, True, None"
            ", True, False, False, False, None), 'instance', 'value', False), (('_regu_lo', True, True, None, True, Fal"
            "se, 'u32', False, None), 'instance', 'value', False), (('_regu_hi', True, True, None, True, False, 'u32', "
            "False, None), 'instance', 'value', False), (('_npm', True, True, None, True, False, 'i32', False, None), '"
            "instance', 'value', False), (('_pm_k', True, True, None, True, False, 'i32', False, None), 'instance', 'va"
            "lue', False), (('_snap_pos', True, True, None, True, False, 'i32', False, None), 'instance', 'value', Fals"
            "e), (('_loop', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('_stmov'"
            ", True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('_stblk', True, True,"
            " None, True, False, 'i32', False, None), 'instance', 'value', False), (('_gpr0', True, True, None, True, F"
            "alse, 'i32', False, None), 'instance', 'value', False), (('_gpr1', True, True, None, True, False, 'i32', F"
            "alse, None), 'instance', 'value', False), (('_fpr0', True, True, None, True, False, 'i32', False, None), '"
            "instance', 'value', False), (('_fpr1', True, True, None, True, False, 'i32', False, None), 'instance', 'va"
            "lue', False), (('_nreg', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), "
            "(('_gpr_lo', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('_gpr_hi',"
            " True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('_fpr_lo', True, True,"
            " None, True, False, 'u32', False, None), 'instance', 'value', False), (('_fpr_hi', True, True, None, True,"
            " False, 'u32', False, None), 'instance', 'value', False), (('_two_addr', True, True, None, True, False, 'b"
            "ool', False, None), 'instance', 'value', False), (('_fn', True, True, None, True, False, None, False, None"
            "), 'instance', 'value', 'short')), False), ((False,), (), ('set_none',), (False, False), ((), (), False, F"
            "alse), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.rega', '_Rega'),
    ),
)
def _process_dataclass__34b9e8c69a53c85bdc426eaae204db2dc3bad9f6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default___fn__ = __dc_gen__spec__.fields[35].default
        __dc_gen__init__default___fpr0__ = __dc_gen__spec__.fields[27].default
        __dc_gen__init__default___fpr1__ = __dc_gen__spec__.fields[28].default
        __dc_gen__init__default___fpr_hi__ = __dc_gen__spec__.fields[33].default
        __dc_gen__init__default___fpr_lo__ = __dc_gen__spec__.fields[32].default
        __dc_gen__init__default___fpr_mask__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default___gpr0__ = __dc_gen__spec__.fields[25].default
        __dc_gen__init__default___gpr1__ = __dc_gen__spec__.fields[26].default
        __dc_gen__init__default___gpr_hi__ = __dc_gen__spec__.fields[31].default
        __dc_gen__init__default___gpr_lo__ = __dc_gen__spec__.fields[30].default
        __dc_gen__init__default___gpr_mask__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default___loop__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default___npm__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default___nreg__ = __dc_gen__spec__.fields[29].default
        __dc_gen__init__default___pm_k__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default___regu_hi__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default___regu_lo__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default___rsave_mask__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default___snap_pos__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default___stblk__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default___stmov__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default___two_addr__ = __dc_gen__spec__.fields[34].default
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
                    self._ctx == other._ctx and
                    self._tmp == other._tmp and
                    self._mem == other._mem and
                    self._pm == other._pm and
                    self._pm_status == other._pm_status and
                    self._pm_cyc == other._pm_cyc and
                    self._m0_ts == other._m0_ts and
                    self._m0_rs == other._m0_rs and
                    self._ra_k == other._ra_k and
                    self._ra_v == other._ra_v and
                    self._prio_keys == other._prio_keys and
                    self._rl_buf == other._rl_buf and
                    self._snap_ts == other._snap_ts and
                    self._snap_rs == other._snap_rs and
                    self._rsave_mask == other._rsave_mask and
                    self._gpr_mask == other._gpr_mask and
                    self._fpr_mask == other._fpr_mask and
                    self._regu_lo == other._regu_lo and
                    self._regu_hi == other._regu_hi and
                    self._npm == other._npm and
                    self._pm_k == other._pm_k and
                    self._snap_pos == other._snap_pos and
                    self._loop == other._loop and
                    self._stmov == other._stmov and
                    self._stblk == other._stblk and
                    self._gpr0 == other._gpr0 and
                    self._gpr1 == other._gpr1 and
                    self._fpr0 == other._fpr0 and
                    self._fpr1 == other._fpr1 and
                    self._nreg == other._nreg and
                    self._gpr_lo == other._gpr_lo and
                    self._gpr_hi == other._gpr_hi and
                    self._fpr_lo == other._fpr_lo and
                    self._fpr_hi == other._fpr_hi and
                    self._two_addr == other._two_addr and
                    self._fn == other._fn
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            _ctx,
            _tmp,
            _mem,
            _pm,
            _pm_status,
            _pm_cyc,
            _m0_ts,
            _m0_rs,
            _ra_k,
            _ra_v,
            _prio_keys,
            _rl_buf,
            _snap_ts,
            _snap_rs,
            _rsave_mask=__dc_gen__init__default___rsave_mask__,
            _gpr_mask=__dc_gen__init__default___gpr_mask__,
            _fpr_mask=__dc_gen__init__default___fpr_mask__,
            _regu_lo=__dc_gen__init__default___regu_lo__,
            _regu_hi=__dc_gen__init__default___regu_hi__,
            _npm=__dc_gen__init__default___npm__,
            _pm_k=__dc_gen__init__default___pm_k__,
            _snap_pos=__dc_gen__init__default___snap_pos__,
            _loop=__dc_gen__init__default___loop__,
            _stmov=__dc_gen__init__default___stmov__,
            _stblk=__dc_gen__init__default___stblk__,
            _gpr0=__dc_gen__init__default___gpr0__,
            _gpr1=__dc_gen__init__default___gpr1__,
            _fpr0=__dc_gen__init__default___fpr0__,
            _fpr1=__dc_gen__init__default___fpr1__,
            _nreg=__dc_gen__init__default___nreg__,
            _gpr_lo=__dc_gen__init__default___gpr_lo__,
            _gpr_hi=__dc_gen__init__default___gpr_hi__,
            _fpr_lo=__dc_gen__init__default___fpr_lo__,
            _fpr_hi=__dc_gen__init__default___fpr_hi__,
            _two_addr=__dc_gen__init__default___two_addr__,
            _fn=__dc_gen__init__default___fn__,
        ):
            self._ctx = _ctx
            self._tmp = _tmp
            self._mem = _mem
            self._pm = _pm
            self._pm_status = _pm_status
            self._pm_cyc = _pm_cyc
            self._m0_ts = _m0_ts
            self._m0_rs = _m0_rs
            self._ra_k = _ra_k
            self._ra_v = _ra_v
            self._prio_keys = _prio_keys
            self._rl_buf = _rl_buf
            self._snap_ts = _snap_ts
            self._snap_rs = _snap_rs
            self._rsave_mask = _rsave_mask
            self._gpr_mask = _gpr_mask
            self._fpr_mask = _fpr_mask
            self._regu_lo = _regu_lo
            self._regu_hi = _regu_hi
            self._npm = _npm
            self._pm_k = _pm_k
            self._snap_pos = _snap_pos
            self._loop = _loop
            self._stmov = _stmov
            self._stblk = _stblk
            self._gpr0 = _gpr0
            self._gpr1 = _gpr1
            self._fpr0 = _fpr0
            self._fpr1 = _fpr1
            self._nreg = _nreg
            self._gpr_lo = _gpr_lo
            self._gpr_hi = _gpr_hi
            self._fpr_lo = _fpr_lo
            self._fpr_hi = _fpr_hi
            self._two_addr = _two_addr
            self._fn = _fn

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                '_ctx',
                '_tmp',
                '_mem',
                '_pm',
                '_pm_status',
                '_pm_cyc',
                '_m0_ts',
                '_m0_rs',
                '_ra_k',
                '_ra_v',
                '_prio_keys',
                '_rl_buf',
                '_snap_ts',
                '_snap_rs',
                '_rsave_mask',
                '_gpr_mask',
                '_fpr_mask',
                '_regu_lo',
                '_regu_hi',
                '_npm',
                '_pm_k',
                '_snap_pos',
                '_loop',
                '_stmov',
                '_stblk',
                '_gpr0',
                '_gpr1',
                '_fpr0',
                '_fpr1',
                '_nreg',
                '_gpr_lo',
                '_gpr_hi',
                '_fpr_lo',
                '_fpr_hi',
                '_two_addr',
                '_fn',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self._ctx)) is not None:
                parts.append(f"_ctx={s}")
            if (s := __dc_gen__short_repr__(self._tmp)) is not None:
                parts.append(f"_tmp={s}")
            if (s := __dc_gen__short_repr__(self._mem)) is not None:
                parts.append(f"_mem={s}")
            if (s := __dc_gen__short_repr__(self._pm)) is not None:
                parts.append(f"_pm={s}")
            if (s := __dc_gen__short_repr__(self._pm_status)) is not None:
                parts.append(f"_pm_status={s}")
            if (s := __dc_gen__short_repr__(self._pm_cyc)) is not None:
                parts.append(f"_pm_cyc={s}")
            if (s := __dc_gen__short_repr__(self._m0_ts)) is not None:
                parts.append(f"_m0_ts={s}")
            if (s := __dc_gen__short_repr__(self._m0_rs)) is not None:
                parts.append(f"_m0_rs={s}")
            if (s := __dc_gen__short_repr__(self._ra_k)) is not None:
                parts.append(f"_ra_k={s}")
            if (s := __dc_gen__short_repr__(self._ra_v)) is not None:
                parts.append(f"_ra_v={s}")
            if (s := __dc_gen__short_repr__(self._prio_keys)) is not None:
                parts.append(f"_prio_keys={s}")
            if (s := __dc_gen__short_repr__(self._rl_buf)) is not None:
                parts.append(f"_rl_buf={s}")
            if (s := __dc_gen__short_repr__(self._snap_ts)) is not None:
                parts.append(f"_snap_ts={s}")
            if (s := __dc_gen__short_repr__(self._snap_rs)) is not None:
                parts.append(f"_snap_rs={s}")
            parts.append(f"_rsave_mask={self._rsave_mask!r}")
            parts.append(f"_gpr_mask={self._gpr_mask!r}")
            parts.append(f"_fpr_mask={self._fpr_mask!r}")
            parts.append(f"_regu_lo={self._regu_lo!r}")
            parts.append(f"_regu_hi={self._regu_hi!r}")
            parts.append(f"_npm={self._npm!r}")
            parts.append(f"_pm_k={self._pm_k!r}")
            parts.append(f"_snap_pos={self._snap_pos!r}")
            parts.append(f"_loop={self._loop!r}")
            parts.append(f"_stmov={self._stmov!r}")
            parts.append(f"_stblk={self._stblk!r}")
            parts.append(f"_gpr0={self._gpr0!r}")
            parts.append(f"_gpr1={self._gpr1!r}")
            parts.append(f"_fpr0={self._fpr0!r}")
            parts.append(f"_fpr1={self._fpr1!r}")
            parts.append(f"_nreg={self._nreg!r}")
            parts.append(f"_gpr_lo={self._gpr_lo!r}")
            parts.append(f"_gpr_hi={self._gpr_hi!r}")
            parts.append(f"_fpr_lo={self._fpr_lo!r}")
            parts.append(f"_fpr_hi={self._fpr_hi!r}")
            parts.append(f"_two_addr={self._two_addr!r}")
            if (s := __dc_gen__short_repr__(self._fn)) is not None:
                parts.append(f"_fn={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='87ac91823a71e1d8491376404cbb6003276d2445',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('off', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False)"
            ", (('n', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('rmask_lo', Tr"
            "ue, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('rmask_hi', True, True, N"
            "one, True, False, 'u32', False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',),"
            " (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.rega', '_SavedMap'),
    ),
)
def _process_dataclass__87ac91823a71e1d8491376404cbb6003276d2445():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__n__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__off__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__rmask_hi__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__rmask_lo__ = __dc_gen__spec__.fields[2].default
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
                    self.off == other.off and
                    self.n == other.n and
                    self.rmask_lo == other.rmask_lo and
                    self.rmask_hi == other.rmask_hi
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            off=__dc_gen__init__default__off__,
            n=__dc_gen__init__default__n__,
            rmask_lo=__dc_gen__init__default__rmask_lo__,
            rmask_hi=__dc_gen__init__default__rmask_hi__,
        ):
            self.off = off
            self.n = n
            self.rmask_lo = rmask_lo
            self.rmask_hi = rmask_hi

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'off',
                'n',
                'rmask_lo',
                'rmask_hi',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"off={self.off!r}, "
                f"n={self.n!r}, "
                f"rmask_lo={self.rmask_lo!r}, "
                f"rmask_hi={self.rmask_hi!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8325fba554f6ed54391bab0498cd5a9048090a3a',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('imm', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            "), False), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.qbe.rv64.targ', 'Rv64Op'),
    ),
)
def _process_dataclass__8325fba554f6ed54391bab0498cd5a9048090a3a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__imm__ = __dc_gen__spec__.fields[0].default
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
                    self.imm == other.imm
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('imm',))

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
                self.imm,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            imm=__dc_gen__init__default__imm__,
        ):
            __dc_gen__object_setattr__(self, 'imm', imm)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'imm',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"imm={self.imm!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cedb313497b59e088f932d8cc937f7237039298f',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, None, False, False, False"
            ", False, False), ((('r', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('b', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('up', True, "
            "True, None, True, False, None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('set_"
            "none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ssa', '_Name'),
    ),
)
def _process_dataclass__cedb313497b59e088f932d8cc937f7237039298f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__up__ = __dc_gen__spec__.fields[2].default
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
                    self.r == other.r and
                    self.b == other.b and
                    self.up == other.up
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            r,
            b,
            up=__dc_gen__init__default__up__,
        ):
            self.r = r
            self.b = b
            self.up = up

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'r',
                'b',
                'up',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"r={self.r!r}")
            if (s := __dc_gen__short_repr__(self.b)) is not None:
                parts.append(f"b={s}")
            if (s := __dc_gen__short_repr__(self.up)) is not None:
                parts.append(f"up={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bcdd6f2cd65911c1652ce1451089a06c73c40cb3',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('first_slot', True, True, None, True, False, 'i32', False, None), 'instance', 'value',"
            " False), (('fn_slot', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('"
            "nw', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('ew', True, True, "
            "None, True, False, 'i32', False, None), 'instance', 'value', False), (('tail_mask1', True, True, None, Tru"
            "e, False, 'i64', False, None), 'instance', 'value', False), (('tail_mask2', True, True, None, True, False,"
            " 'i64', False, None), 'instance', 'value', False), (('cold_sites', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'factory', 'short'), (('mem', True, True, None, True, False, None, False, None), '"
            "instance', 'factory', 'short'), (('idx_arr', True, True, None, True, False, None, False, None), 'instance'"
            ", 'factory', 'short'), (('widths_arr', True, True, None, True, False, None, False, None), 'instance', 'fac"
            "tory', 'short'), (('used_arr', True, True, None, True, False, None, False, None), 'instance', 'factory', '"
            "short'), (('use_w', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (("
            "'kill_w', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('interf_w'"
            ", True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('live_w', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('slot_wi', True, True, None,"
            " True, False, None, False, None), 'instance', 'factory', 'short'), (('slot_bit', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'factory', 'short'), (('all_ops', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'factory', 'short'), (('blk_jmp', True, True, None, True, False, None, False,"
            " None), 'instance', 'factory', 'short'), (('colored_w', True, True, None, True, False, None, False, None),"
            " 'instance', 'factory', 'short'), (('placed_pos', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'factory', 'short'), (('busy_w', True, True, None, True, False, None, False, None), 'instance', 'fa"
            "ctory', 'short'), (('pos_wi', True, True, None, True, False, None, False, None), 'instance', 'factory', 's"
            "hort'), (('pos_bit1', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), "
            "(('pos_bit2', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short'), (('loc_a"
            "rr', True, True, None, True, False, None, False, None), 'instance', 'factory', 'short')), False), ((False,"
            "), (), ('set_none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.stack', '_WideState'),
    ),
)
def _process_dataclass__bcdd6f2cd65911c1652ce1451089a06c73c40cb3():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ew__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__first_slot__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__fn_slot__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__nw__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__tail_mask1__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__tail_mask2__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__factory__all_ops__ = __dc_gen__spec__.fields[17].default_factory
        __dc_gen__init__factory__blk_jmp__ = __dc_gen__spec__.fields[18].default_factory
        __dc_gen__init__factory__busy_w__ = __dc_gen__spec__.fields[21].default_factory
        __dc_gen__init__factory__cold_sites__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__colored_w__ = __dc_gen__spec__.fields[19].default_factory
        __dc_gen__init__factory__idx_arr__ = __dc_gen__spec__.fields[8].default_factory
        __dc_gen__init__factory__interf_w__ = __dc_gen__spec__.fields[13].default_factory
        __dc_gen__init__factory__kill_w__ = __dc_gen__spec__.fields[12].default_factory
        __dc_gen__init__factory__live_w__ = __dc_gen__spec__.fields[14].default_factory
        __dc_gen__init__factory__loc_arr__ = __dc_gen__spec__.fields[25].default_factory
        __dc_gen__init__factory__mem__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__init__factory__placed_pos__ = __dc_gen__spec__.fields[20].default_factory
        __dc_gen__init__factory__pos_bit1__ = __dc_gen__spec__.fields[23].default_factory
        __dc_gen__init__factory__pos_bit2__ = __dc_gen__spec__.fields[24].default_factory
        __dc_gen__init__factory__pos_wi__ = __dc_gen__spec__.fields[22].default_factory
        __dc_gen__init__factory__slot_bit__ = __dc_gen__spec__.fields[16].default_factory
        __dc_gen__init__factory__slot_wi__ = __dc_gen__spec__.fields[15].default_factory
        __dc_gen__init__factory__use_w__ = __dc_gen__spec__.fields[11].default_factory
        __dc_gen__init__factory__used_arr__ = __dc_gen__spec__.fields[10].default_factory
        __dc_gen__init__factory__widths_arr__ = __dc_gen__spec__.fields[9].default_factory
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
                    self.first_slot == other.first_slot and
                    self.fn_slot == other.fn_slot and
                    self.nw == other.nw and
                    self.ew == other.ew and
                    self.tail_mask1 == other.tail_mask1 and
                    self.tail_mask2 == other.tail_mask2 and
                    self.cold_sites == other.cold_sites and
                    self.mem == other.mem and
                    self.idx_arr == other.idx_arr and
                    self.widths_arr == other.widths_arr and
                    self.used_arr == other.used_arr and
                    self.use_w == other.use_w and
                    self.kill_w == other.kill_w and
                    self.interf_w == other.interf_w and
                    self.live_w == other.live_w and
                    self.slot_wi == other.slot_wi and
                    self.slot_bit == other.slot_bit and
                    self.all_ops == other.all_ops and
                    self.blk_jmp == other.blk_jmp and
                    self.colored_w == other.colored_w and
                    self.placed_pos == other.placed_pos and
                    self.busy_w == other.busy_w and
                    self.pos_wi == other.pos_wi and
                    self.pos_bit1 == other.pos_bit1 and
                    self.pos_bit2 == other.pos_bit2 and
                    self.loc_arr == other.loc_arr
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            first_slot=__dc_gen__init__default__first_slot__,
            fn_slot=__dc_gen__init__default__fn_slot__,
            nw=__dc_gen__init__default__nw__,
            ew=__dc_gen__init__default__ew__,
            tail_mask1=__dc_gen__init__default__tail_mask1__,
            tail_mask2=__dc_gen__init__default__tail_mask2__,
            cold_sites=__dc_gen__HAS_DEFAULT_FACTORY__,
            mem=__dc_gen__HAS_DEFAULT_FACTORY__,
            idx_arr=__dc_gen__HAS_DEFAULT_FACTORY__,
            widths_arr=__dc_gen__HAS_DEFAULT_FACTORY__,
            used_arr=__dc_gen__HAS_DEFAULT_FACTORY__,
            use_w=__dc_gen__HAS_DEFAULT_FACTORY__,
            kill_w=__dc_gen__HAS_DEFAULT_FACTORY__,
            interf_w=__dc_gen__HAS_DEFAULT_FACTORY__,
            live_w=__dc_gen__HAS_DEFAULT_FACTORY__,
            slot_wi=__dc_gen__HAS_DEFAULT_FACTORY__,
            slot_bit=__dc_gen__HAS_DEFAULT_FACTORY__,
            all_ops=__dc_gen__HAS_DEFAULT_FACTORY__,
            blk_jmp=__dc_gen__HAS_DEFAULT_FACTORY__,
            colored_w=__dc_gen__HAS_DEFAULT_FACTORY__,
            placed_pos=__dc_gen__HAS_DEFAULT_FACTORY__,
            busy_w=__dc_gen__HAS_DEFAULT_FACTORY__,
            pos_wi=__dc_gen__HAS_DEFAULT_FACTORY__,
            pos_bit1=__dc_gen__HAS_DEFAULT_FACTORY__,
            pos_bit2=__dc_gen__HAS_DEFAULT_FACTORY__,
            loc_arr=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.first_slot = first_slot
            self.fn_slot = fn_slot
            self.nw = nw
            self.ew = ew
            self.tail_mask1 = tail_mask1
            self.tail_mask2 = tail_mask2
            self.cold_sites = __dc_gen__init__factory__cold_sites__() if cold_sites is __dc_gen__HAS_DEFAULT_FACTORY__ else cold_sites
            self.mem = __dc_gen__init__factory__mem__() if mem is __dc_gen__HAS_DEFAULT_FACTORY__ else mem
            self.idx_arr = __dc_gen__init__factory__idx_arr__() if idx_arr is __dc_gen__HAS_DEFAULT_FACTORY__ else idx_arr
            self.widths_arr = __dc_gen__init__factory__widths_arr__() if widths_arr is __dc_gen__HAS_DEFAULT_FACTORY__ else widths_arr
            self.used_arr = __dc_gen__init__factory__used_arr__() if used_arr is __dc_gen__HAS_DEFAULT_FACTORY__ else used_arr
            self.use_w = __dc_gen__init__factory__use_w__() if use_w is __dc_gen__HAS_DEFAULT_FACTORY__ else use_w
            self.kill_w = __dc_gen__init__factory__kill_w__() if kill_w is __dc_gen__HAS_DEFAULT_FACTORY__ else kill_w
            self.interf_w = __dc_gen__init__factory__interf_w__() if interf_w is __dc_gen__HAS_DEFAULT_FACTORY__ else interf_w
            self.live_w = __dc_gen__init__factory__live_w__() if live_w is __dc_gen__HAS_DEFAULT_FACTORY__ else live_w
            self.slot_wi = __dc_gen__init__factory__slot_wi__() if slot_wi is __dc_gen__HAS_DEFAULT_FACTORY__ else slot_wi
            self.slot_bit = __dc_gen__init__factory__slot_bit__() if slot_bit is __dc_gen__HAS_DEFAULT_FACTORY__ else slot_bit
            self.all_ops = __dc_gen__init__factory__all_ops__() if all_ops is __dc_gen__HAS_DEFAULT_FACTORY__ else all_ops
            self.blk_jmp = __dc_gen__init__factory__blk_jmp__() if blk_jmp is __dc_gen__HAS_DEFAULT_FACTORY__ else blk_jmp
            self.colored_w = __dc_gen__init__factory__colored_w__() if colored_w is __dc_gen__HAS_DEFAULT_FACTORY__ else colored_w
            self.placed_pos = __dc_gen__init__factory__placed_pos__() if placed_pos is __dc_gen__HAS_DEFAULT_FACTORY__ else placed_pos
            self.busy_w = __dc_gen__init__factory__busy_w__() if busy_w is __dc_gen__HAS_DEFAULT_FACTORY__ else busy_w
            self.pos_wi = __dc_gen__init__factory__pos_wi__() if pos_wi is __dc_gen__HAS_DEFAULT_FACTORY__ else pos_wi
            self.pos_bit1 = __dc_gen__init__factory__pos_bit1__() if pos_bit1 is __dc_gen__HAS_DEFAULT_FACTORY__ else pos_bit1
            self.pos_bit2 = __dc_gen__init__factory__pos_bit2__() if pos_bit2 is __dc_gen__HAS_DEFAULT_FACTORY__ else pos_bit2
            self.loc_arr = __dc_gen__init__factory__loc_arr__() if loc_arr is __dc_gen__HAS_DEFAULT_FACTORY__ else loc_arr

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'first_slot',
                'fn_slot',
                'nw',
                'ew',
                'tail_mask1',
                'tail_mask2',
                'cold_sites',
                'mem',
                'idx_arr',
                'widths_arr',
                'used_arr',
                'use_w',
                'kill_w',
                'interf_w',
                'live_w',
                'slot_wi',
                'slot_bit',
                'all_ops',
                'blk_jmp',
                'colored_w',
                'placed_pos',
                'busy_w',
                'pos_wi',
                'pos_bit1',
                'pos_bit2',
                'loc_arr',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"first_slot={self.first_slot!r}")
            parts.append(f"fn_slot={self.fn_slot!r}")
            parts.append(f"nw={self.nw!r}")
            parts.append(f"ew={self.ew!r}")
            parts.append(f"tail_mask1={self.tail_mask1!r}")
            parts.append(f"tail_mask2={self.tail_mask2!r}")
            if (s := __dc_gen__short_repr__(self.cold_sites)) is not None:
                parts.append(f"cold_sites={s}")
            if (s := __dc_gen__short_repr__(self.mem)) is not None:
                parts.append(f"mem={s}")
            if (s := __dc_gen__short_repr__(self.idx_arr)) is not None:
                parts.append(f"idx_arr={s}")
            if (s := __dc_gen__short_repr__(self.widths_arr)) is not None:
                parts.append(f"widths_arr={s}")
            if (s := __dc_gen__short_repr__(self.used_arr)) is not None:
                parts.append(f"used_arr={s}")
            if (s := __dc_gen__short_repr__(self.use_w)) is not None:
                parts.append(f"use_w={s}")
            if (s := __dc_gen__short_repr__(self.kill_w)) is not None:
                parts.append(f"kill_w={s}")
            if (s := __dc_gen__short_repr__(self.interf_w)) is not None:
                parts.append(f"interf_w={s}")
            if (s := __dc_gen__short_repr__(self.live_w)) is not None:
                parts.append(f"live_w={s}")
            if (s := __dc_gen__short_repr__(self.slot_wi)) is not None:
                parts.append(f"slot_wi={s}")
            if (s := __dc_gen__short_repr__(self.slot_bit)) is not None:
                parts.append(f"slot_bit={s}")
            if (s := __dc_gen__short_repr__(self.all_ops)) is not None:
                parts.append(f"all_ops={s}")
            if (s := __dc_gen__short_repr__(self.blk_jmp)) is not None:
                parts.append(f"blk_jmp={s}")
            if (s := __dc_gen__short_repr__(self.colored_w)) is not None:
                parts.append(f"colored_w={s}")
            if (s := __dc_gen__short_repr__(self.placed_pos)) is not None:
                parts.append(f"placed_pos={s}")
            if (s := __dc_gen__short_repr__(self.busy_w)) is not None:
                parts.append(f"busy_w={s}")
            if (s := __dc_gen__short_repr__(self.pos_wi)) is not None:
                parts.append(f"pos_wi={s}")
            if (s := __dc_gen__short_repr__(self.pos_bit1)) is not None:
                parts.append(f"pos_bit1={s}")
            if (s := __dc_gen__short_repr__(self.pos_bit2)) is not None:
                parts.append(f"pos_bit2={s}")
            if (s := __dc_gen__short_repr__(self.loc_arr)) is not None:
                parts.append(f"loc_arr={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
