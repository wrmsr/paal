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
    installer_sha1='c8279d51874a0ef0bf72668475a931dcd1c660a5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('nmem', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('zflag', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('lflag', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('ad"
            "d', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.amd64.types', 'Amd64Op'),
    ),
)
def _process_dataclass__c8279d51874a0ef0bf72668475a931dcd1c660a5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__lflag__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__nmem__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__zflag__ = __paal_dataclass__spec__.fields[1].default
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
                    self.nmem == other.nmem and
                    self.zflag == other.zflag and
                    self.lflag == other.lflag
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('nmem', 'zflag', 'lflag'))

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
                self.nmem,
                self.zflag,
                self.lflag,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            nmem=__paal_dataclass__init__default__nmem__,
            zflag=__paal_dataclass__init__default__zflag__,
            lflag=__paal_dataclass__init__default__lflag__,
        ):
            __paal_dataclass__object_setattr__(self, 'nmem', nmem)
            __paal_dataclass__object_setattr__(self, 'zflag', zflag)
            __paal_dataclass__object_setattr__(self, 'lflag', lflag)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"nmem={self.nmem!r}, "
                f"zflag={self.zflag!r}, "
                f"lflag={self.lflag!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='573cc1aa52e1e416b5e14d346f1692790ecdb52b',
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
            "ue', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,),"
            " (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.arm64.pair', 'MemPair'),
    ),
)
def _process_dataclass__573cc1aa52e1e416b5e14d346f1692790ecdb52b():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__is_slot__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__is_spill__ = __paal_dataclass__spec__.fields[7].default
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

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('is_store', 'cls', 'r1', 'r2', 'base', 'off', 'is_slot', 'is_spill'))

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
                self.is_store,
                self.cls,
                self.r1,
                self.r2,
                self.base,
                self.off,
                self.is_slot,
                self.is_spill,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            is_store,
            cls,
            r1,
            r2,
            base,
            off,
            is_slot=__paal_dataclass__init__default__is_slot__,
            is_spill=__paal_dataclass__init__default__is_spill__,
        ):
            __paal_dataclass__object_setattr__(self, 'is_store', is_store)
            __paal_dataclass__object_setattr__(self, 'cls', cls)
            __paal_dataclass__object_setattr__(self, 'r1', r1)
            __paal_dataclass__object_setattr__(self, 'r2', r2)
            __paal_dataclass__object_setattr__(self, 'base', base)
            __paal_dataclass__object_setattr__(self, 'off', off)
            __paal_dataclass__object_setattr__(self, 'is_slot', is_slot)
            __paal_dataclass__object_setattr__(self, 'is_spill', is_spill)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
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

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='afbe5e9bf3bea0f6617afac9f79b2405badd276a',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, True, False, False, False,"
            " False, False), ((('type', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False)"
            ", (('arg', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('s1', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False), (('s2', True, True, None, True, F"
            "alse, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none', False), (False"
            ", False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.cfg', '_Jmp'),
    ),
)
def _process_dataclass__afbe5e9bf3bea0f6617afac9f79b2405badd276a():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__arg__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__s1__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__s2__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[0].default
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
                    self.type == other.type and
                    self.arg == other.arg and
                    self.s1 == other.s1 and
                    self.s2 == other.s2
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            type=__paal_dataclass__init__default__type__,
            arg=__paal_dataclass__init__default__arg__,
            s1=__paal_dataclass__init__default__s1__,
            s2=__paal_dataclass__init__default__s2__,
        ):
            self.type = type
            self.arg = arg
            self.s1 = s1
            self.s2 = s2

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type={self.type!r}, "
                f"arg={self.arg!r}, "
                f"s1={self.s1!r}, "
                f"s2={self.s2!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f874ab229c1eb4fcbb15936dc97d687f1f34b047',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('zext', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('nopw', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('usew', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), "
            "('add', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.copy', '_Ext'),
    ),
)
def _process_dataclass__f874ab229c1eb4fcbb15936dc97d687f1f34b047():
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
                    self.zext == other.zext and
                    self.nopw == other.nopw and
                    self.usew == other.usew
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('zext', 'nopw', 'usew'))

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
                self.zext,
                self.nopw,
                self.usew,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            zext,
            nopw,
            usew,
        ):
            __paal_dataclass__object_setattr__(self, 'zext', zext)
            __paal_dataclass__object_setattr__(self, 'nopw', nopw)
            __paal_dataclass__object_setattr__(self, 'usew', usew)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"zext={self.zext!r}, "
                f"nopw={self.nopw!r}, "
                f"usew={self.usew!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9d7d0bc5a0057290a2e20548d46f48442d6718ec',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('tid', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('is_ret', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('handl"
            "er', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('handler_indirect"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('ctx', True, True, "
            "None, True, False, None, False, None), 'instance', 'missing', False), (('ctx_indirect', True, True, None, "
            "True, False, None, False, None), 'instance', 'missing', False), (('uses_fpr', True, True, None, True, Fals"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none', False), (False, F"
            "alse), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.emit', 'ColdTramp'),
    ),
)
def _process_dataclass__9d7d0bc5a0057290a2e20548d46f48442d6718ec():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__uses_fpr__ = __paal_dataclass__spec__.fields[6].default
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
                    self.tid == other.tid and
                    self.is_ret == other.is_ret and
                    self.handler == other.handler and
                    self.handler_indirect == other.handler_indirect and
                    self.ctx == other.ctx and
                    self.ctx_indirect == other.ctx_indirect and
                    self.uses_fpr == other.uses_fpr
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            tid,
            is_ret,
            handler,
            handler_indirect,
            ctx,
            ctx_indirect,
            uses_fpr=__paal_dataclass__init__default__uses_fpr__,
        ):
            self.tid = tid
            self.is_ret = is_ret
            self.handler = handler
            self.handler_indirect = handler_indirect
            self.ctx = ctx
            self.ctx_indirect = ctx_indirect
            self.uses_fpr = uses_fpr

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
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

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='52162a6c37fa98948f79217c1f4feb2fb78f9492',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('n', True, True, None, True, False, None, False, None), 'instance', 'missing', False)"
            ", (('size', True, True, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((F"
            "alse,), (), ('set_none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.emit', '_Asmbits'),
    ),
)
def _process_dataclass__52162a6c37fa98948f79217c1f4feb2fb78f9492():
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
                    self.n == other.n and
                    self.size == other.size
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            n,
            size,
        ):
            self.n = n
            self.size = size

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"n={self.n!r}, "
                f"size={self.size!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='58a4be4945e74a89662c7e993650567183b8f794',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, 'auto', False, False, Fal"
            "se, False, False), ((('tmp', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('mem', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('cold_si"
            "tes', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('retregs', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('argregs', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', False), (('use_r', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('kill_r', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'missing', False), (('gen_r', True, True, None, True, False, None, False, None), 'in"
            "stance', 'missing', False), (('in_r', True, True, None, True, False, None, False, None), 'instance', 'miss"
            "ing', False), (('out_r', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('use_w', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kill_w', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('gen_w', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('in_w', True, True, None, True, Fal"
            "se, None, False, None), 'instance', 'missing', False), (('out_w', True, True, None, True, False, None, Fal"
            "se, None), 'instance', 'missing', False), (('zero_blk', True, True, None, True, False, None, False, None),"
            " 'instance', 'missing', False), (('has_phi', True, True, None, True, False, None, False, None), 'instance'"
            ", 'missing', False), (('phidef_r', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('phidef_w', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('phiarg_r', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('phiarg"
            "_w', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('stamp', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False), (('seen1', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('seen2', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'missing', False), (('f_w', True, True, None, True, False, None, False, None)"
            ", 'instance', 'missing', False), (('over_state', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', False), (('over_stamp', True, True, None, True, False, None, False, None), 'instance', 'm"
            "issing', False), (('m2', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('nlv', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rglob', Tru"
            "e, True, None, True, False, False, False, None), 'instance', 'missing', False), (('freg', True, True, None"
            ", True, False, False, False, None), 'instance', 'missing', False), (('nblk', True, True, None, True, False"
            ", 'i32', False, None), 'instance', 'missing', False), (('nw', True, True, None, True, False, 'i32', False,"
            " None), 'instance', 'missing', False), (('nrglob', True, True, None, True, False, 'i32', False, None), 'in"
            "stance', 'missing', False), (('nrsave0', True, True, None, True, False, 'i32', False, None), 'instance', '"
            "missing', False), (('nrsave1', True, True, None, True, False, 'i32', False, None), 'instance', 'missing', "
            "False), (('has_f', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False)"
            ", ((False,), (), ('set_none', False), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.live', '_DenseLive'),
    ),
)
def _process_dataclass__58a4be4945e74a89662c7e993650567183b8f794():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__has_f__ = __paal_dataclass__spec__.fields[36].default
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

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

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
            has_f=__paal_dataclass__init__default__has_f__,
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

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"tmp={self.tmp!r}, "
                f"mem={self.mem!r}, "
                f"cold_sites={self.cold_sites!r}, "
                f"retregs={self.retregs!r}, "
                f"argregs={self.argregs!r}, "
                f"use_r={self.use_r!r}, "
                f"kill_r={self.kill_r!r}, "
                f"gen_r={self.gen_r!r}, "
                f"in_r={self.in_r!r}, "
                f"out_r={self.out_r!r}, "
                f"use_w={self.use_w!r}, "
                f"kill_w={self.kill_w!r}, "
                f"gen_w={self.gen_w!r}, "
                f"in_w={self.in_w!r}, "
                f"out_w={self.out_w!r}, "
                f"zero_blk={self.zero_blk!r}, "
                f"has_phi={self.has_phi!r}, "
                f"phidef_r={self.phidef_r!r}, "
                f"phidef_w={self.phidef_w!r}, "
                f"phiarg_r={self.phiarg_r!r}, "
                f"phiarg_w={self.phiarg_w!r}, "
                f"stamp={self.stamp!r}, "
                f"seen1={self.seen1!r}, "
                f"seen2={self.seen2!r}, "
                f"f_w={self.f_w!r}, "
                f"over_state={self.over_state!r}, "
                f"over_stamp={self.over_stamp!r}, "
                f"m2={self.m2!r}, "
                f"nlv={self.nlv!r}, "
                f"rglob={self.rglob!r}, "
                f"freg={self.freg!r}, "
                f"nblk={self.nblk!r}, "
                f"nw={self.nw!r}, "
                f"nrglob={self.nrglob!r}, "
                f"nrsave0={self.nrsave0!r}, "
                f"nrsave1={self.nrsave1!r}, "
                f"has_f={self.has_f!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='aca0660a4e90f2360da007257611933bf0f2b173',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, 'auto', False, False, Fal"
            "se, False, False), ((('tmp', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('mem', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('cold_si"
            "tes', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('retregs', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('argregs', True, True, None"
            ", True, False, None, False, None), 'instance', 'missing', False), (('use_r', True, True, None, True, False"
            ", None, False, None), 'instance', 'missing', False), (('kill_r', True, True, None, True, False, None, Fals"
            "e, None), 'instance', 'missing', False), (('gen_r', True, True, None, True, False, None, False, None), 'in"
            "stance', 'missing', False), (('in_r', True, True, None, True, False, None, False, None), 'instance', 'miss"
            "ing', False), (('out_r', True, True, None, True, False, None, False, None), 'instance', 'missing', False),"
            " (('use_s', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('kill_s', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('gen_s', True, True, N"
            "one, True, False, None, False, None), 'instance', 'missing', False), (('out_s', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'missing', False), (('has_phi', True, True, None, True, False, None, "
            "False, None), 'instance', 'missing', False), (('phidef_r', True, True, None, True, False, None, False, Non"
            "e), 'instance', 'missing', False), (('phidef_s', True, True, None, True, False, None, False, None), 'insta"
            "nce', 'missing', False), (('phiarg_r', True, True, None, True, False, None, False, None), 'instance', 'mis"
            "sing', False), (('phiarg_s', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('stamp', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('seen1"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('seen2', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('f_set', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', False), (('over_state', True, True, None, True, False, "
            "None, False, None), 'instance', 'missing', False), (('over_stamp', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'missing', False), (('m2', True, True, None, True, False, None, False, None), 'ins"
            "tance', 'missing', False), (('nlv', True, True, None, True, False, None, False, None), 'instance', 'missin"
            "g', False), (('rglob', True, True, None, True, False, False, False, None), 'instance', 'missing', False), "
            "(('freg', True, True, None, True, False, False, False, None), 'instance', 'missing', False), (('nblk', Tru"
            "e, True, None, True, False, 'i32', False, None), 'instance', 'missing', False), (('nrglob', True, True, No"
            "ne, True, False, 'i32', False, None), 'instance', 'missing', False), (('nrsave0', True, True, None, True, "
            "False, 'i32', False, None), 'instance', 'missing', False), (('nrsave1', True, True, None, True, False, 'i3"
            "2', False, None), 'instance', 'missing', False), (('has_f', True, True, None, True, False, None, False, No"
            "ne), 'instance', 'value', False)), False), ((False,), (), ('set_none', False), (False, False), ((), (), Fa"
            "lse, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.live', '_SparseLive'),
    ),
)
def _process_dataclass__aca0660a4e90f2360da007257611933bf0f2b173():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__has_f__ = __paal_dataclass__spec__.fields[33].default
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

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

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
            has_f=__paal_dataclass__init__default__has_f__,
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

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"tmp={self.tmp!r}, "
                f"mem={self.mem!r}, "
                f"cold_sites={self.cold_sites!r}, "
                f"retregs={self.retregs!r}, "
                f"argregs={self.argregs!r}, "
                f"use_r={self.use_r!r}, "
                f"kill_r={self.kill_r!r}, "
                f"gen_r={self.gen_r!r}, "
                f"in_r={self.in_r!r}, "
                f"out_r={self.out_r!r}, "
                f"use_s={self.use_s!r}, "
                f"kill_s={self.kill_s!r}, "
                f"gen_s={self.gen_s!r}, "
                f"out_s={self.out_s!r}, "
                f"has_phi={self.has_phi!r}, "
                f"phidef_r={self.phidef_r!r}, "
                f"phidef_s={self.phidef_s!r}, "
                f"phiarg_r={self.phiarg_r!r}, "
                f"phiarg_s={self.phiarg_s!r}, "
                f"stamp={self.stamp!r}, "
                f"seen1={self.seen1!r}, "
                f"seen2={self.seen2!r}, "
                f"f_set={self.f_set!r}, "
                f"over_state={self.over_state!r}, "
                f"over_stamp={self.over_stamp!r}, "
                f"m2={self.m2!r}, "
                f"nlv={self.nlv!r}, "
                f"rglob={self.rglob!r}, "
                f"freg={self.freg!r}, "
                f"nblk={self.nblk!r}, "
                f"nrglob={self.nrglob!r}, "
                f"nrsave0={self.nrsave0!r}, "
                f"nrsave1={self.nrsave1!r}, "
                f"has_f={self.has_f!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1e4bfa4482ee88bb2ac67ac150b5a2ef4ed85d2b',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('isphi', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e), (('num', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('bid', True"
            ", True, None, True, False, None, False, None), 'instance', 'value', False), (('off', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', False), (('ins', True, True, None, True, False, None, F"
            "alse, None), 'instance', 'value', False), (('phi_m', True, True, None, True, False, None, False, None), 'i"
            "nstance', 'value', False), (('phi_p', True, True, None, True, False, None, False, None), 'instance', 'valu"
            "e', False)), False), ((False,), (), ('set_none', False), (False, False), ((), (), False, False), (), (Fals"
            "e,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.load', '_Insert'),
    ),
)
def _process_dataclass__1e4bfa4482ee88bb2ac67ac150b5a2ef4ed85d2b():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bid__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__ins__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__isphi__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__num__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__off__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__phi_m__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__phi_p__ = __paal_dataclass__spec__.fields[6].default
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
                    self.isphi == other.isphi and
                    self.num == other.num and
                    self.bid == other.bid and
                    self.off == other.off and
                    self.ins == other.ins and
                    self.phi_m == other.phi_m and
                    self.phi_p == other.phi_p
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            isphi=__paal_dataclass__init__default__isphi__,
            num=__paal_dataclass__init__default__num__,
            bid=__paal_dataclass__init__default__bid__,
            off=__paal_dataclass__init__default__off__,
            ins=__paal_dataclass__init__default__ins__,
            phi_m=__paal_dataclass__init__default__phi_m__,
            phi_p=__paal_dataclass__init__default__phi_p__,
        ):
            self.isphi = isphi
            self.num = num
            self.bid = bid
            self.off = off
            self.ins = ins
            self.phi_m = phi_m
            self.phi_p = phi_p

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"isphi={self.isphi!r}, "
                f"num={self.num!r}, "
                f"bid={self.bid!r}, "
                f"off={self.off!r}, "
                f"ins={self.ins!r}, "
                f"phi_m={self.phi_m!r}, "
                f"phi_p={self.phi_p!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='55d5784e88a97b47914afa0d34d5f7b726172771',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('type', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('off', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('blk', True,"
            " True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_n"
            "one', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.load', '_Loc'),
    ),
)
def _process_dataclass__55d5784e88a97b47914afa0d34d5f7b726172771():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__blk__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__off__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[0].default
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
                    self.type == other.type and
                    self.off == other.off and
                    self.blk == other.blk
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            type=__paal_dataclass__init__default__type__,
            off=__paal_dataclass__init__default__off__,
            blk=__paal_dataclass__init__default__blk__,
        ):
            self.type = type
            self.off = off
            self.blk = blk

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"type={self.type!r}, "
                f"off={self.off!r}, "
                f"blk={self.blk!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='54a682786ffe52efb30f4bfa307521b4afda5bc2',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('ref', True, True, None, True, False, None, False, None), 'instance', 'value', False)"
            ", (('off', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('sz', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False), (('cls', True, True, None, True, "
            "False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none', False), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.load', '_Slice'),
    ),
)
def _process_dataclass__54a682786ffe52efb30f4bfa307521b4afda5bc2():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__cls__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__off__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__ref__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__sz__ = __paal_dataclass__spec__.fields[2].default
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
                    self.off == other.off and
                    self.sz == other.sz and
                    self.cls == other.cls
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            ref=__paal_dataclass__init__default__ref__,
            off=__paal_dataclass__init__default__off__,
            sz=__paal_dataclass__init__default__sz__,
            cls=__paal_dataclass__init__default__cls__,
        ):
            self.ref = ref
            self.off = off
            self.sz = sz
            self.cls = cls

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ref={self.ref!r}, "
                f"off={self.off!r}, "
                f"sz={self.sz!r}, "
                f"cls={self.cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fe94808135089165aeb8f48ecd79d6ddc81a7069',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('a', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), "
            "(('b', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False)), False), ((False,)"
            ", (), ('set_none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.mem', '_Range'),
    ),
)
def _process_dataclass__fe94808135089165aeb8f48ecd79d6ddc81a7069():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__a__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__b__ = __paal_dataclass__spec__.fields[1].default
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
                    self.a == other.a and
                    self.b == other.b
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            a=__paal_dataclass__init__default__a__,
            b=__paal_dataclass__init__default__b__,
        ):
            self.a = a
            self.b = b

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"a={self.a!r}, "
                f"b={self.b!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='caf0407d13ef2fd0a59686f3ef2d5ebccd18649b',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, False, True, False, False, False, None, False, False, Fal"
            "se, False, False), ((('t', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            " (('sz', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('m', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False), (('l', True, True, None, True, False"
            ", None, False, None), 'instance', 'value', False), (('r', True, True, None, True, False, None, False, None"
            "), 'instance', 'factory', False), (('s', True, True, None, True, False, None, False, None), 'instance', 'v"
            "alue', False), (('st', True, True, None, True, False, None, False, None), 'instance', 'factory', False)), "
            "False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.mem', '_Slot'),
    ),
)
def _process_dataclass__caf0407d13ef2fd0a59686f3ef2d5ebccd18649b():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__l__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__m__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__s__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__sz__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__t__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__factory__r__ = __paal_dataclass__spec__.fields[4].default_factory
        __paal_dataclass__init__factory__st__ = __paal_dataclass__spec__.fields[6].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            t=__paal_dataclass__init__default__t__,
            sz=__paal_dataclass__init__default__sz__,
            m=__paal_dataclass__init__default__m__,
            l=__paal_dataclass__init__default__l__,
            r=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            s=__paal_dataclass__init__default__s__,
            st=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            self.t = t
            self.sz = sz
            self.m = m
            self.l = l
            self.r = __paal_dataclass__init__factory__r__() if r is __paal_dataclass__HAS_DEFAULT_FACTORY__ else r
            self.s = s
            self.st = __paal_dataclass__init__factory__st__() if st is __paal_dataclass__HAS_DEFAULT_FACTORY__ else st

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"t={self.t!r}, "
                f"sz={self.sz!r}, "
                f"m={self.m!r}, "
                f"l={self.l!r}, "
                f"r={self.r!r}, "
                f"s={self.s!r}, "
                f"st={self.st!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='aa2b9c1cd46cc6a470eb2d56cbaf5dba9d271ce0',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('ip', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False),"
            " (('i', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('i1', True, True"
            ", None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none',"
            " False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.mem', '_Store'),
    ),
)
def _process_dataclass__aa2b9c1cd46cc6a470eb2d56cbaf5dba9d271ce0():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__i__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__i1__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__ip__ = __paal_dataclass__spec__.fields[0].default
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
                    self.ip == other.ip and
                    self.i == other.i and
                    self.i1 == other.i1
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            ip=__paal_dataclass__init__default__ip__,
            i=__paal_dataclass__init__default__i__,
            i1=__paal_dataclass__init__default__i1__,
        ):
            self.ip = ip
            self.i = i
            self.i1 = i1

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"ip={self.ip!r}, "
                f"i={self.i!r}, "
                f"i1={self.i1!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='328279b11b4bbd2b8e274c0d9e00dc8eaa029b8f',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('src', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False)"
            ", (('dst', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('cls', True,"
            " True, None, True, False, 'i32', False, None), 'instance', 'value', False)), False), ((False,), (), ('set_"
            "none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.rega', '_Pm'),
    ),
)
def _process_dataclass__328279b11b4bbd2b8e274c0d9e00dc8eaa029b8f():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__cls__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__dst__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__src__ = __paal_dataclass__spec__.fields[0].default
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
                    self.src == other.src and
                    self.dst == other.dst and
                    self.cls == other.cls
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            src=__paal_dataclass__init__default__src__,
            dst=__paal_dataclass__init__default__dst__,
            cls=__paal_dataclass__init__default__cls__,
        ):
            self.src = src
            self.dst = dst
            self.cls = cls

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"src={self.src!r}, "
                f"dst={self.dst!r}, "
                f"cls={self.cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5a4039a371869ed1eb776ce2cb4ae02629a3a2a3',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('reg', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('ts', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('rt', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', False), (('w', True, True, None, True"
            ", False, None, False, None), 'instance', 'missing', False), (('n', True, True, None, True, False, 'i32', F"
            "alse, None), 'instance', 'value', False), (('wmask_lo', True, True, None, True, False, 'u32', False, None)"
            ", 'instance', 'value', False), (('wmask_hi', True, True, None, True, False, 'u32', False, None), 'instance"
            "', 'value', False), (('rmask_lo', True, True, None, True, False, 'u32', False, None), 'instance', 'value',"
            " False), (('rmask_hi', True, True, None, True, False, 'u32', False, None), 'instance', 'value', False)), F"
            "alse), ((False,), (), ('set_none', False), (False, False), ((), (), False, False), (), (False,), (False,),"
            " (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.rega', '_RMap'),
    ),
)
def _process_dataclass__5a4039a371869ed1eb776ce2cb4ae02629a3a2a3():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__n__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__rmask_hi__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default__rmask_lo__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__wmask_hi__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__wmask_lo__ = __paal_dataclass__spec__.fields[5].default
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

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            reg,
            ts,
            rt,
            w,
            n=__paal_dataclass__init__default__n__,
            wmask_lo=__paal_dataclass__init__default__wmask_lo__,
            wmask_hi=__paal_dataclass__init__default__wmask_hi__,
            rmask_lo=__paal_dataclass__init__default__rmask_lo__,
            rmask_hi=__paal_dataclass__init__default__rmask_hi__,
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

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"reg={self.reg!r}, "
                f"ts={self.ts!r}, "
                f"rt={self.rt!r}, "
                f"w={self.w!r}, "
                f"n={self.n!r}, "
                f"wmask_lo={self.wmask_lo!r}, "
                f"wmask_hi={self.wmask_hi!r}, "
                f"rmask_lo={self.rmask_lo!r}, "
                f"rmask_hi={self.rmask_hi!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b8dc62b1635127ae5f521a768cf3b0af45971656',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('_ctx', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('_tmp', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('_mem', "
            "True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('_pm', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'missing', False), (('_pm_status', True, True, None, True,"
            " False, None, False, None), 'instance', 'missing', False), (('_pm_cyc', True, True, None, True, False, Non"
            "e, False, None), 'instance', 'missing', False), (('_m0_ts', True, True, None, True, False, None, False, No"
            "ne), 'instance', 'missing', False), (('_m0_rs', True, True, None, True, False, None, False, None), 'instan"
            "ce', 'missing', False), (('_ra_k', True, True, None, True, False, None, False, None), 'instance', 'missing"
            "', False), (('_ra_v', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (("
            "'_prio_keys', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('_rl_buf"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('_snap_ts', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'missing', False), (('_snap_rs', True, True, None,"
            " True, False, None, False, None), 'instance', 'missing', False), (('_rsave_mask', True, True, None, True, "
            "False, False, False, None), 'instance', 'value', False), (('_gpr_mask', True, True, None, True, False, Fal"
            "se, False, None), 'instance', 'value', False), (('_fpr_mask', True, True, None, True, False, False, False,"
            " None), 'instance', 'value', False), (('_regu_lo', True, True, None, True, False, 'u32', False, None), 'in"
            "stance', 'value', False), (('_regu_hi', True, True, None, True, False, 'u32', False, None), 'instance', 'v"
            "alue', False), (('_npm', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), "
            "(('_pm_k', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('_snap_pos',"
            " True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('_loop', True, True, N"
            "one, True, False, 'i32', False, None), 'instance', 'value', False), (('_stmov', True, True, None, True, Fa"
            "lse, 'i32', False, None), 'instance', 'value', False), (('_stblk', True, True, None, True, False, 'i32', F"
            "alse, None), 'instance', 'value', False), (('_gpr0', True, True, None, True, False, 'i32', False, None), '"
            "instance', 'value', False), (('_gpr1', True, True, None, True, False, 'i32', False, None), 'instance', 'va"
            "lue', False), (('_fpr0', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), "
            "(('_fpr1', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('_nreg', Tru"
            "e, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('_gpr_lo', True, True, Non"
            "e, True, False, 'u32', False, None), 'instance', 'value', False), (('_gpr_hi', True, True, None, True, Fal"
            "se, 'u32', False, None), 'instance', 'value', False), (('_fpr_lo', True, True, None, True, False, 'u32', F"
            "alse, None), 'instance', 'value', False), (('_fpr_hi', True, True, None, True, False, 'u32', False, None),"
            " 'instance', 'value', False), (('_two_addr', True, True, None, True, False, 'bool', False, None), 'instanc"
            "e', 'value', False), (('_fn', True, True, None, True, False, None, False, None), 'instance', 'value', Fals"
            "e)), False), ((False,), (), ('set_none', False), (False, False), ((), (), False, False), (), (False,), (Fa"
            "lse,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.rega', '_Rega'),
    ),
)
def _process_dataclass__b8dc62b1635127ae5f521a768cf3b0af45971656():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default___fn__ = __paal_dataclass__spec__.fields[35].default
        __paal_dataclass__init__default___fpr0__ = __paal_dataclass__spec__.fields[27].default
        __paal_dataclass__init__default___fpr1__ = __paal_dataclass__spec__.fields[28].default
        __paal_dataclass__init__default___fpr_hi__ = __paal_dataclass__spec__.fields[33].default
        __paal_dataclass__init__default___fpr_lo__ = __paal_dataclass__spec__.fields[32].default
        __paal_dataclass__init__default___fpr_mask__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default___gpr0__ = __paal_dataclass__spec__.fields[25].default
        __paal_dataclass__init__default___gpr1__ = __paal_dataclass__spec__.fields[26].default
        __paal_dataclass__init__default___gpr_hi__ = __paal_dataclass__spec__.fields[31].default
        __paal_dataclass__init__default___gpr_lo__ = __paal_dataclass__spec__.fields[30].default
        __paal_dataclass__init__default___gpr_mask__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default___loop__ = __paal_dataclass__spec__.fields[22].default
        __paal_dataclass__init__default___npm__ = __paal_dataclass__spec__.fields[19].default
        __paal_dataclass__init__default___nreg__ = __paal_dataclass__spec__.fields[29].default
        __paal_dataclass__init__default___pm_k__ = __paal_dataclass__spec__.fields[20].default
        __paal_dataclass__init__default___regu_hi__ = __paal_dataclass__spec__.fields[18].default
        __paal_dataclass__init__default___regu_lo__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default___rsave_mask__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default___snap_pos__ = __paal_dataclass__spec__.fields[21].default
        __paal_dataclass__init__default___stblk__ = __paal_dataclass__spec__.fields[24].default
        __paal_dataclass__init__default___stmov__ = __paal_dataclass__spec__.fields[23].default
        __paal_dataclass__init__default___two_addr__ = __paal_dataclass__spec__.fields[34].default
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

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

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
            _rsave_mask=__paal_dataclass__init__default___rsave_mask__,
            _gpr_mask=__paal_dataclass__init__default___gpr_mask__,
            _fpr_mask=__paal_dataclass__init__default___fpr_mask__,
            _regu_lo=__paal_dataclass__init__default___regu_lo__,
            _regu_hi=__paal_dataclass__init__default___regu_hi__,
            _npm=__paal_dataclass__init__default___npm__,
            _pm_k=__paal_dataclass__init__default___pm_k__,
            _snap_pos=__paal_dataclass__init__default___snap_pos__,
            _loop=__paal_dataclass__init__default___loop__,
            _stmov=__paal_dataclass__init__default___stmov__,
            _stblk=__paal_dataclass__init__default___stblk__,
            _gpr0=__paal_dataclass__init__default___gpr0__,
            _gpr1=__paal_dataclass__init__default___gpr1__,
            _fpr0=__paal_dataclass__init__default___fpr0__,
            _fpr1=__paal_dataclass__init__default___fpr1__,
            _nreg=__paal_dataclass__init__default___nreg__,
            _gpr_lo=__paal_dataclass__init__default___gpr_lo__,
            _gpr_hi=__paal_dataclass__init__default___gpr_hi__,
            _fpr_lo=__paal_dataclass__init__default___fpr_lo__,
            _fpr_hi=__paal_dataclass__init__default___fpr_hi__,
            _two_addr=__paal_dataclass__init__default___two_addr__,
            _fn=__paal_dataclass__init__default___fn__,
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

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"_ctx={self._ctx!r}, "
                f"_tmp={self._tmp!r}, "
                f"_mem={self._mem!r}, "
                f"_pm={self._pm!r}, "
                f"_pm_status={self._pm_status!r}, "
                f"_pm_cyc={self._pm_cyc!r}, "
                f"_m0_ts={self._m0_ts!r}, "
                f"_m0_rs={self._m0_rs!r}, "
                f"_ra_k={self._ra_k!r}, "
                f"_ra_v={self._ra_v!r}, "
                f"_prio_keys={self._prio_keys!r}, "
                f"_rl_buf={self._rl_buf!r}, "
                f"_snap_ts={self._snap_ts!r}, "
                f"_snap_rs={self._snap_rs!r}, "
                f"_rsave_mask={self._rsave_mask!r}, "
                f"_gpr_mask={self._gpr_mask!r}, "
                f"_fpr_mask={self._fpr_mask!r}, "
                f"_regu_lo={self._regu_lo!r}, "
                f"_regu_hi={self._regu_hi!r}, "
                f"_npm={self._npm!r}, "
                f"_pm_k={self._pm_k!r}, "
                f"_snap_pos={self._snap_pos!r}, "
                f"_loop={self._loop!r}, "
                f"_stmov={self._stmov!r}, "
                f"_stblk={self._stblk!r}, "
                f"_gpr0={self._gpr0!r}, "
                f"_gpr1={self._gpr1!r}, "
                f"_fpr0={self._fpr0!r}, "
                f"_fpr1={self._fpr1!r}, "
                f"_nreg={self._nreg!r}, "
                f"_gpr_lo={self._gpr_lo!r}, "
                f"_gpr_hi={self._gpr_hi!r}, "
                f"_fpr_lo={self._fpr_lo!r}, "
                f"_fpr_hi={self._fpr_hi!r}, "
                f"_two_addr={self._two_addr!r}, "
                f"_fn={self._fn!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='eab37c14112b6a08fd1bf06ac396f3cfa966fdfd',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, True, False, False, False,"
            " False, False), ((('off', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False),"
            " (('n', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('rmask_lo', Tru"
            "e, True, None, True, False, 'u32', False, None), 'instance', 'value', False), (('rmask_hi', True, True, No"
            "ne, True, False, 'u32', False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none', Fa"
            "lse), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.rega', '_SavedMap'),
    ),
)
def _process_dataclass__eab37c14112b6a08fd1bf06ac396f3cfa966fdfd():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__n__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__off__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__rmask_hi__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__rmask_lo__ = __paal_dataclass__spec__.fields[2].default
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
                    self.off == other.off and
                    self.n == other.n and
                    self.rmask_lo == other.rmask_lo and
                    self.rmask_hi == other.rmask_hi
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            off=__paal_dataclass__init__default__off__,
            n=__paal_dataclass__init__default__n__,
            rmask_lo=__paal_dataclass__init__default__rmask_lo__,
            rmask_hi=__paal_dataclass__init__default__rmask_hi__,
        ):
            self.off = off
            self.n = n
            self.rmask_lo = rmask_lo
            self.rmask_hi = rmask_hi

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"off={self.off!r}, "
                f"n={self.n!r}, "
                f"rmask_lo={self.rmask_lo!r}, "
                f"rmask_hi={self.rmask_hi!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='664c84edebc109b0c0c5b5e412fab0473b195fd5',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, False, False, None, False, False, False"
            ", False, False), ((('imm', True, True, None, True, False, None, False, None), 'instance', 'value', False),"
            "), False), ((False,), (), ('add', False), (False, False), ((), (), False, False), (), (False,), (False,), "
            "(None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.rv64.targ', 'Rv64Op'),
    ),
)
def _process_dataclass__664c84edebc109b0c0c5b5e412fab0473b195fd5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__imm__ = __paal_dataclass__spec__.fields[0].default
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
                    self.imm == other.imm
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('imm',))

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
                self.imm,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            imm=__paal_dataclass__init__default__imm__,
        ):
            __paal_dataclass__object_setattr__(self, 'imm', imm)

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"imm={self.imm!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='079b46d8c240ff8ae8f86cdc51ca7874a402d367',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, True, None, False, False, False,"
            " False, False), ((('r', True, True, None, True, False, None, False, None), 'instance', 'missing', False), "
            "(('b', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('up', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('set_none'"
            ", False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.ssa', '_Name'),
    ),
)
def _process_dataclass__079b46d8c240ff8ae8f86cdc51ca7874a402d367():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__up__ = __paal_dataclass__spec__.fields[2].default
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
                    self.r == other.r and
                    self.b == other.b and
                    self.up == other.up
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            r,
            b,
            up=__paal_dataclass__init__default__up__,
        ):
            self.r = r
            self.b = b
            self.up = up

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"r={self.r!r}, "
                f"b={self.b!r}, "
                f"up={self.up!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b684b4600b9b7fae4001bda3fb1b296586919e91',
    spec_keys=(
        (
            "(((True, True, True, False, False, False, True, False, True, False, True, False, True, False, False, False"
            ", False, False), ((('first_slot', True, True, None, True, False, 'i32', False, None), 'instance', 'value',"
            " False), (('fn_slot', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('"
            "nw', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('ew', True, True, "
            "None, True, False, 'i32', False, None), 'instance', 'value', False), (('tail_mask1', True, True, None, Tru"
            "e, False, 'i64', False, None), 'instance', 'value', False), (('tail_mask2', True, True, None, True, False,"
            " 'i64', False, None), 'instance', 'value', False), (('cold_sites', True, True, None, True, False, None, Fa"
            "lse, None), 'instance', 'factory', False), (('mem', True, True, None, True, False, None, False, None), 'in"
            "stance', 'factory', False), (('idx_arr', True, True, None, True, False, None, False, None), 'instance', 'f"
            "actory', False), (('widths_arr', True, True, None, True, False, None, False, None), 'instance', 'factory',"
            " False), (('used_arr', True, True, None, True, False, None, False, None), 'instance', 'factory', False), ("
            "('use_w', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('kill_w', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'factory', False), (('interf_w', True, True, "
            "None, True, False, None, False, None), 'instance', 'factory', False), (('live_w', True, True, None, True, "
            "False, None, False, None), 'instance', 'factory', False), (('slot_wi', True, True, None, True, False, None"
            ", False, None), 'instance', 'factory', False), (('slot_bit', True, True, None, True, False, None, False, N"
            "one), 'instance', 'factory', False), (('all_ops', True, True, None, True, False, None, False, None), 'inst"
            "ance', 'factory', False), (('blk_jmp', True, True, None, True, False, None, False, None), 'instance', 'fac"
            "tory', False), (('colored_w', True, True, None, True, False, None, False, None), 'instance', 'factory', Fa"
            "lse), (('placed_pos', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (("
            "'busy_w', True, True, None, True, False, None, False, None), 'instance', 'factory', False), (('pos_wi', Tr"
            "ue, True, None, True, False, None, False, None), 'instance', 'factory', False), (('pos_bit1', True, True, "
            "None, True, False, None, False, None), 'instance', 'factory', False), (('pos_bit2', True, True, None, True"
            ", False, None, False, None), 'instance', 'factory', False), (('loc_arr', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'factory', False)), False), ((False,), (), ('set_none', False), (False, Fals"
            "e), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.qbe.stack', '_WideState'),
    ),
)
def _process_dataclass__b684b4600b9b7fae4001bda3fb1b296586919e91():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__ew__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__first_slot__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__fn_slot__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__nw__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__tail_mask1__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__tail_mask2__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__factory__all_ops__ = __paal_dataclass__spec__.fields[17].default_factory
        __paal_dataclass__init__factory__blk_jmp__ = __paal_dataclass__spec__.fields[18].default_factory
        __paal_dataclass__init__factory__busy_w__ = __paal_dataclass__spec__.fields[21].default_factory
        __paal_dataclass__init__factory__cold_sites__ = __paal_dataclass__spec__.fields[6].default_factory
        __paal_dataclass__init__factory__colored_w__ = __paal_dataclass__spec__.fields[19].default_factory
        __paal_dataclass__init__factory__idx_arr__ = __paal_dataclass__spec__.fields[8].default_factory
        __paal_dataclass__init__factory__interf_w__ = __paal_dataclass__spec__.fields[13].default_factory
        __paal_dataclass__init__factory__kill_w__ = __paal_dataclass__spec__.fields[12].default_factory
        __paal_dataclass__init__factory__live_w__ = __paal_dataclass__spec__.fields[14].default_factory
        __paal_dataclass__init__factory__loc_arr__ = __paal_dataclass__spec__.fields[25].default_factory
        __paal_dataclass__init__factory__mem__ = __paal_dataclass__spec__.fields[7].default_factory
        __paal_dataclass__init__factory__placed_pos__ = __paal_dataclass__spec__.fields[20].default_factory
        __paal_dataclass__init__factory__pos_bit1__ = __paal_dataclass__spec__.fields[23].default_factory
        __paal_dataclass__init__factory__pos_bit2__ = __paal_dataclass__spec__.fields[24].default_factory
        __paal_dataclass__init__factory__pos_wi__ = __paal_dataclass__spec__.fields[22].default_factory
        __paal_dataclass__init__factory__slot_bit__ = __paal_dataclass__spec__.fields[16].default_factory
        __paal_dataclass__init__factory__slot_wi__ = __paal_dataclass__spec__.fields[15].default_factory
        __paal_dataclass__init__factory__use_w__ = __paal_dataclass__spec__.fields[11].default_factory
        __paal_dataclass__init__factory__used_arr__ = __paal_dataclass__spec__.fields[10].default_factory
        __paal_dataclass__init__factory__widths_arr__ = __paal_dataclass__spec__.fields[9].default_factory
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

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', None, 'replace')

        def __init__(
            self,
            first_slot=__paal_dataclass__init__default__first_slot__,
            fn_slot=__paal_dataclass__init__default__fn_slot__,
            nw=__paal_dataclass__init__default__nw__,
            ew=__paal_dataclass__init__default__ew__,
            tail_mask1=__paal_dataclass__init__default__tail_mask1__,
            tail_mask2=__paal_dataclass__init__default__tail_mask2__,
            cold_sites=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            mem=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            idx_arr=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            widths_arr=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            used_arr=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            use_w=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            kill_w=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            interf_w=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            live_w=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            slot_wi=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            slot_bit=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            all_ops=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            blk_jmp=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            colored_w=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            placed_pos=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            busy_w=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            pos_wi=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            pos_bit1=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            pos_bit2=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            loc_arr=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            self.first_slot = first_slot
            self.fn_slot = fn_slot
            self.nw = nw
            self.ew = ew
            self.tail_mask1 = tail_mask1
            self.tail_mask2 = tail_mask2
            self.cold_sites = __paal_dataclass__init__factory__cold_sites__() if cold_sites is __paal_dataclass__HAS_DEFAULT_FACTORY__ else cold_sites
            self.mem = __paal_dataclass__init__factory__mem__() if mem is __paal_dataclass__HAS_DEFAULT_FACTORY__ else mem
            self.idx_arr = __paal_dataclass__init__factory__idx_arr__() if idx_arr is __paal_dataclass__HAS_DEFAULT_FACTORY__ else idx_arr
            self.widths_arr = __paal_dataclass__init__factory__widths_arr__() if widths_arr is __paal_dataclass__HAS_DEFAULT_FACTORY__ else widths_arr
            self.used_arr = __paal_dataclass__init__factory__used_arr__() if used_arr is __paal_dataclass__HAS_DEFAULT_FACTORY__ else used_arr
            self.use_w = __paal_dataclass__init__factory__use_w__() if use_w is __paal_dataclass__HAS_DEFAULT_FACTORY__ else use_w
            self.kill_w = __paal_dataclass__init__factory__kill_w__() if kill_w is __paal_dataclass__HAS_DEFAULT_FACTORY__ else kill_w
            self.interf_w = __paal_dataclass__init__factory__interf_w__() if interf_w is __paal_dataclass__HAS_DEFAULT_FACTORY__ else interf_w
            self.live_w = __paal_dataclass__init__factory__live_w__() if live_w is __paal_dataclass__HAS_DEFAULT_FACTORY__ else live_w
            self.slot_wi = __paal_dataclass__init__factory__slot_wi__() if slot_wi is __paal_dataclass__HAS_DEFAULT_FACTORY__ else slot_wi
            self.slot_bit = __paal_dataclass__init__factory__slot_bit__() if slot_bit is __paal_dataclass__HAS_DEFAULT_FACTORY__ else slot_bit
            self.all_ops = __paal_dataclass__init__factory__all_ops__() if all_ops is __paal_dataclass__HAS_DEFAULT_FACTORY__ else all_ops
            self.blk_jmp = __paal_dataclass__init__factory__blk_jmp__() if blk_jmp is __paal_dataclass__HAS_DEFAULT_FACTORY__ else blk_jmp
            self.colored_w = __paal_dataclass__init__factory__colored_w__() if colored_w is __paal_dataclass__HAS_DEFAULT_FACTORY__ else colored_w
            self.placed_pos = __paal_dataclass__init__factory__placed_pos__() if placed_pos is __paal_dataclass__HAS_DEFAULT_FACTORY__ else placed_pos
            self.busy_w = __paal_dataclass__init__factory__busy_w__() if busy_w is __paal_dataclass__HAS_DEFAULT_FACTORY__ else busy_w
            self.pos_wi = __paal_dataclass__init__factory__pos_wi__() if pos_wi is __paal_dataclass__HAS_DEFAULT_FACTORY__ else pos_wi
            self.pos_bit1 = __paal_dataclass__init__factory__pos_bit1__() if pos_bit1 is __paal_dataclass__HAS_DEFAULT_FACTORY__ else pos_bit1
            self.pos_bit2 = __paal_dataclass__init__factory__pos_bit2__() if pos_bit2 is __paal_dataclass__HAS_DEFAULT_FACTORY__ else pos_bit2
            self.loc_arr = __paal_dataclass__init__factory__loc_arr__() if loc_arr is __paal_dataclass__HAS_DEFAULT_FACTORY__ else loc_arr

        __paal_dataclass__set_cls_attr__(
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

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"first_slot={self.first_slot!r}, "
                f"fn_slot={self.fn_slot!r}, "
                f"nw={self.nw!r}, "
                f"ew={self.ew!r}, "
                f"tail_mask1={self.tail_mask1!r}, "
                f"tail_mask2={self.tail_mask2!r}, "
                f"cold_sites={self.cold_sites!r}, "
                f"mem={self.mem!r}, "
                f"idx_arr={self.idx_arr!r}, "
                f"widths_arr={self.widths_arr!r}, "
                f"used_arr={self.used_arr!r}, "
                f"use_w={self.use_w!r}, "
                f"kill_w={self.kill_w!r}, "
                f"interf_w={self.interf_w!r}, "
                f"live_w={self.live_w!r}, "
                f"slot_wi={self.slot_wi!r}, "
                f"slot_bit={self.slot_bit!r}, "
                f"all_ops={self.all_ops!r}, "
                f"blk_jmp={self.blk_jmp!r}, "
                f"colored_w={self.colored_w!r}, "
                f"placed_pos={self.placed_pos!r}, "
                f"busy_w={self.busy_w!r}, "
                f"pos_wi={self.pos_wi!r}, "
                f"pos_bit1={self.pos_bit1!r}, "
                f"pos_bit2={self.pos_bit2!r}, "
                f"loc_arr={self.loc_arr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
