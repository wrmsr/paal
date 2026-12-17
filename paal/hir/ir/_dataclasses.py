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
    installer_sha1='c6ddc565290b3e62d4ac709c0f2f4abe7650033a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, 'auto', False, False, Fals"
            "e, False, False), ((('number', True, True, None, True, True, 'i32', False, None), 'instance', 'missing', F"
            "alse), (('note', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('phis', "
            "True, True, None, True, True, None, False, None), 'instance', 'factory', False), (('ops', True, True, None"
            ", True, True, None, False, None), 'instance', 'factory', False), (('term', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', False), (('preds', True, True, None, True, True, None, False, None"
            "), 'instance', 'factory', False), (('loop', True, True, None, True, True, None, False, None), 'instance', "
            "'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (Fal"
            "se,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Block'),
    ),
)
def _process_dataclass__c6ddc565290b3e62d4ac709c0f2f4abe7650033a():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__loop__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__init__default__note__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__term__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__factory__ops__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__init__factory__phis__ = __paal_dataclass__spec__.fields[2].default_factory
        __paal_dataclass__init__factory__preds__ = __paal_dataclass__spec__.fields[5].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            number,
            note=__paal_dataclass__init__default__note__,
            phis=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            ops=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            term=__paal_dataclass__init__default__term__,
            preds=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            loop=__paal_dataclass__init__default__loop__,
        ):
            self.number = number
            self.note = note
            self.phis = __paal_dataclass__init__factory__phis__() if phis is __paal_dataclass__HAS_DEFAULT_FACTORY__ else phis
            self.ops = __paal_dataclass__init__factory__ops__() if ops is __paal_dataclass__HAS_DEFAULT_FACTORY__ else ops
            self.term = term
            self.preds = __paal_dataclass__init__factory__preds__() if preds is __paal_dataclass__HAS_DEFAULT_FACTORY__ else preds
            self.loop = loop

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'number',
                'note',
                'phis',
                'ops',
                'term',
                'preds',
                'loop',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"number={self.number!r}, "
                f"note={self.note!r}, "
                f"phis={self.phis!r}, "
                f"ops={self.ops!r}, "
                f"term={self.term!r}, "
                f"preds={self.preds!r}, "
                f"loop={self.loop!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f01873ae4f561ea0bd77d11ce0e398b3082d706c',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('cond', True, True, None, True, True, None, False, None), 'instance', 'missing', False)"
            ", (('then', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('orelse', T"
            "rue, True, None, True, True, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('"
            "none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Branch'),
    ),
)
def _process_dataclass__f01873ae4f561ea0bd77d11ce0e398b3082d706c():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            cond,
            then,
            orelse,
        ):
            self.cond = cond
            self.then = then
            self.orelse = orelse

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'cond',
                'then',
                'orelse',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"cond={self.cond!r}, "
                f"then={self.then!r}, "
                f"orelse={self.orelse!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e5a2a9ef24506ff42306b597da0e84bd6b2c7930',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, True, False, False, False,"
            " False, False), ((('start', True, True, None, True, True, None, False, None), 'instance', 'missing', False"
            "), (('start_offset', True, True, None, True, True, 'i32', False, None), 'instance', 'missing', False), (('"
            "resumes', True, True, None, True, True, None, False, None), 'instance', 'factory', False), (('handlers', T"
            "rue, True, None, True, True, None, False, None), 'instance', 'factory', False), (('landings', True, True, "
            "None, True, True, None, False, None), 'instance', 'factory', False)), False), ((False,), (), ('none', Fals"
            "e), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Dispatch'),
    ),
)
def _process_dataclass__e5a2a9ef24506ff42306b597da0e84bd6b2c7930():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__factory__handlers__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__init__factory__landings__ = __paal_dataclass__spec__.fields[4].default_factory
        __paal_dataclass__init__factory__resumes__ = __paal_dataclass__spec__.fields[2].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            start,
            start_offset,
            resumes=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            handlers=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            landings=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            self.start = start
            self.start_offset = start_offset
            self.resumes = __paal_dataclass__init__factory__resumes__() if resumes is __paal_dataclass__HAS_DEFAULT_FACTORY__ else resumes
            self.handlers = __paal_dataclass__init__factory__handlers__() if handlers is __paal_dataclass__HAS_DEFAULT_FACTORY__ else handlers
            self.landings = __paal_dataclass__init__factory__landings__() if landings is __paal_dataclass__HAS_DEFAULT_FACTORY__ else landings

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'start',
                'start_offset',
                'resumes',
                'handlers',
                'landings',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"start={self.start!r}, "
                f"start_offset={self.start_offset!r}, "
                f"resumes={self.resumes!r}, "
                f"handlers={self.handlers!r}, "
                f"landings={self.landings!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='36fbd91b19e56c872af1a937e19bc802e5d37cbb',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('instr', True, True, None, True, True, None, False, None), 'instance', 'missing', False"
            "), (('state', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('exhauste"
            "d', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('body', True, True,"
            " None, True, True, None, False, None), 'instance', 'missing', False), (('exhausted_at', True, True, None, "
            "True, True, None, False, None), 'instance', 'missing', False), (('body_at', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', False), (('kind', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False,"
            " False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'ForIter'),
    ),
)
def _process_dataclass__36fbd91b19e56c872af1a937e19bc802e5d37cbb():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__kind__ = __paal_dataclass__spec__.fields[6].default
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            instr,
            state,
            exhausted,
            body,
            exhausted_at,
            body_at,
            kind=__paal_dataclass__init__default__kind__,
        ):
            self.instr = instr
            self.state = state
            self.exhausted = exhausted
            self.body = body
            self.exhausted_at = exhausted_at
            self.body_at = body_at
            self.kind = kind

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'instr',
                'state',
                'exhausted',
                'body',
                'exhausted_at',
                'body_at',
                'kind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"instr={self.instr!r}, "
                f"state={self.state!r}, "
                f"exhausted={self.exhausted!r}, "
                f"body={self.body!r}, "
                f"exhausted_at={self.exhausted_at!r}, "
                f"body_at={self.body_at!r}, "
                f"kind={self.kind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='94c08ec140ae0b985447152e57d1cff6cfd8335c',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, False, False, None, False, False, Fals"
            "e, False, False), ((('decoded', True, True, None, True, True, None, False, None), 'instance', 'missing', F"
            "alse), (('nlocalsplus', True, True, None, True, True, None, False, None), 'instance', 'missing', False), ("
            "('entry', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('argcount', T"
            "rue, True, None, True, True, None, False, None), 'instance', 'value', False), (('blocks', True, True, None"
            ", True, True, None, False, None), 'instance', 'factory', False), (('next_value', True, True, None, True, T"
            "rue, None, False, None), 'instance', 'value', False), (('pins', True, True, None, True, True, None, False,"
            " None), 'instance', 'factory', False), (('synth_tuples', True, True, None, True, True, None, False, None),"
            " 'instance', 'factory', False), (('observed', True, True, None, True, True, None, False, None), 'instance'"
            ", 'value', False), (('despecialized', True, True, None, True, True, None, False, None), 'instance', 'value"
            "', False), (('never_called', True, True, None, True, True, None, False, None), 'instance', 'value', False)"
            ", (('held_back', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('spliced"
            "', True, True, None, True, True, None, False, None), 'instance', 'factory', False), (('_all_blocks', True,"
            " False, None, False, True, None, False, None), 'instance', 'factory', False), (('_all_phis', True, False, "
            "None, False, True, None, False, None), 'instance', 'factory', False), (('arena', True, False, None, False,"
            " True, None, False, None), 'instance', 'factory', False)), False), ((False,), (), ('none', False), (False,"
            " True), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Graph'),
    ),
)
def _process_dataclass__94c08ec140ae0b985447152e57d1cff6cfd8335c():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__argcount__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__despecialized__ = __paal_dataclass__spec__.fields[9].default
        __paal_dataclass__init__default__held_back__ = __paal_dataclass__spec__.fields[11].default
        __paal_dataclass__init__default__never_called__ = __paal_dataclass__spec__.fields[10].default
        __paal_dataclass__init__default__next_value__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__factory___all_blocks__ = __paal_dataclass__spec__.fields[13].default_factory
        __paal_dataclass__init__factory___all_phis__ = __paal_dataclass__spec__.fields[14].default_factory
        __paal_dataclass__init__factory__arena__ = __paal_dataclass__spec__.fields[15].default_factory
        __paal_dataclass__init__factory__blocks__ = __paal_dataclass__spec__.fields[4].default_factory
        __paal_dataclass__init__factory__pins__ = __paal_dataclass__spec__.fields[6].default_factory
        __paal_dataclass__init__factory__spliced__ = __paal_dataclass__spec__.fields[12].default_factory
        __paal_dataclass__init__factory__synth_tuples__ = __paal_dataclass__spec__.fields[7].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            decoded,
            nlocalsplus,
            entry,
            argcount=__paal_dataclass__init__default__argcount__,
            blocks=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            next_value=__paal_dataclass__init__default__next_value__,
            pins=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            synth_tuples=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            observed=__paal_dataclass__init__default__observed__,
            despecialized=__paal_dataclass__init__default__despecialized__,
            never_called=__paal_dataclass__init__default__never_called__,
            held_back=__paal_dataclass__init__default__held_back__,
            spliced=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            _all_blocks=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            _all_phis=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            arena=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            self.decoded = decoded
            self.nlocalsplus = nlocalsplus
            self.entry = entry
            self.argcount = argcount
            self.blocks = __paal_dataclass__init__factory__blocks__() if blocks is __paal_dataclass__HAS_DEFAULT_FACTORY__ else blocks
            self.next_value = next_value
            self.pins = __paal_dataclass__init__factory__pins__() if pins is __paal_dataclass__HAS_DEFAULT_FACTORY__ else pins
            self.synth_tuples = __paal_dataclass__init__factory__synth_tuples__() if synth_tuples is __paal_dataclass__HAS_DEFAULT_FACTORY__ else synth_tuples
            self.observed = observed
            self.despecialized = despecialized
            self.never_called = never_called
            self.held_back = held_back
            self.spliced = __paal_dataclass__init__factory__spliced__() if spliced is __paal_dataclass__HAS_DEFAULT_FACTORY__ else spliced
            self._all_blocks = __paal_dataclass__init__factory___all_blocks__() if _all_blocks is __paal_dataclass__HAS_DEFAULT_FACTORY__ else _all_blocks
            self._all_phis = __paal_dataclass__init__factory___all_phis__() if _all_phis is __paal_dataclass__HAS_DEFAULT_FACTORY__ else _all_phis
            self.arena = __paal_dataclass__init__factory__arena__() if arena is __paal_dataclass__HAS_DEFAULT_FACTORY__ else arena
            self.__post_init__()

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'decoded',
                'nlocalsplus',
                'entry',
                'argcount',
                'blocks',
                'next_value',
                'pins',
                'synth_tuples',
                'observed',
                'despecialized',
                'never_called',
                'held_back',
                'spliced',
                '_all_blocks',
                '_all_phis',
                'arena',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"decoded={self.decoded!r}, "
                f"nlocalsplus={self.nlocalsplus!r}, "
                f"entry={self.entry!r}, "
                f"argcount={self.argcount!r}, "
                f"blocks={self.blocks!r}, "
                f"next_value={self.next_value!r}, "
                f"pins={self.pins!r}, "
                f"synth_tuples={self.synth_tuples!r}, "
                f"observed={self.observed!r}, "
                f"despecialized={self.despecialized!r}, "
                f"never_called={self.never_called!r}, "
                f"held_back={self.held_back!r}, "
                f"spliced={self.spliced!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e1b01ab8ea76dde61ca034d523ff67c7e91ed032',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('target', True, True, None, True, True, None, False, None), 'instance', 'missing', Fals"
            "e),), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Jump'),
    ),
)
def _process_dataclass__e1b01ab8ea76dde61ca034d523ff67c7e91ed032():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            target,
        ):
            self.target = target

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'target',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"target={self.target!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3fecf0ad348f8de1db6d931d40eb5bf31ed61b10',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('state', True, True, None, True, True, None, False, None), 'instance', 'missing', False"
            "),), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Leave'),
    ),
)
def _process_dataclass__3fecf0ad348f8de1db6d931d40eb5bf31ed61b10():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            state,
        ):
            self.state = state

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'state',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"state={self.state!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f15ed0f6151ceadd9354194c2176d720c499e7c7',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('instr', True, True, None, True, True, None, False, None), 'instance', 'missing', False"
            "), (('state', True, True, None, True, True, None, False, None), 'instance', 'missing', False)), False), (("
            "False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Raise'),
        ('paal.hir.ir.graphs', 'Yield'),
    ),
)
def _process_dataclass__f15ed0f6151ceadd9354194c2176d720c499e7c7():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            instr,
            state,
        ):
            self.instr = instr
            self.state = state

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'instr',
                'state',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"instr={self.instr!r}, "
                f"state={self.state!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='65cdf4bf7f1f30c8b12d53a85129ebbe80217e87',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, 'auto', False, False, Fals"
            "e, False, False), ((('value', True, True, None, True, True, None, False, None), 'instance', 'missing', Fal"
            "se), (('owned', True, True, None, True, True, None, False, None), 'instance', 'missing', False)), False), "
            "((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Return'),
    ),
)
def _process_dataclass__65cdf4bf7f1f30c8b12d53a85129ebbe80217e87():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            value,
            owned,
        ):
            self.value = value
            self.owned = owned

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'owned',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"owned={self.owned!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2a6a661fc03502a0b28e9e521877cbcb92f6dcad',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('instr', True, True, None, True, True, None, False, None), 'instance', 'missing', False"
            "), (('state', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('finished"
            "', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('yielded', True, Tru"
            "e, None, True, True, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', F"
            "alse), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Send'),
    ),
)
def _process_dataclass__2a6a661fc03502a0b28e9e521877cbcb92f6dcad():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            instr,
            state,
            finished,
            yielded,
        ):
            self.instr = instr
            self.state = state
            self.finished = finished
            self.yielded = yielded

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'instr',
                'state',
                'finished',
                'yielded',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"instr={self.instr!r}, "
                f"state={self.state!r}, "
                f"finished={self.finished!r}, "
                f"yielded={self.yielded!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ea946bdfda02e5d5073083af9e8cf37ce0d91609',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, False, None, False, False, False"
            ", False, False), (), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), ("
            "False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Term'),
    ),
)
def _process_dataclass__ea946bdfda02e5d5073083af9e8cf37ce0d91609():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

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
    installer_sha1='19bf14e054aa05a135316972d644b11645134d9a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('addr', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'AbcToken'),
    ),
)
def _process_dataclass__19bf14e054aa05a135316972d644b11645134d9a():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            addr,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.addr = addr

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'addr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"addr={self.addr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cfd952e30b28e241276bf6c75be37ecf28e983a1',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('cls', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'missing', False), (('instr', True, True, None, True, True, None, False, None), '"
            "instance', 'missing', False), (('version', True, True, None, True, True, None, False, None), 'instance', '"
            "value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (Fals"
            "e,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'AllocInstance'),
    ),
)
def _process_dataclass__cfd952e30b28e241276bf6c75be37ecf28e983a1():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__version__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            cls,
            instr,
            version=__paal_dataclass__init__default__version__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cls = cls
            self.instr = instr
            self.version = version

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'cls',
                'instr',
                'version',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"cls={self.cls!r}, "
                f"instr={self.instr!r}, "
                f"version={self.version!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0e7f9994c0bc18302e277797a40edb3d4fd24fd7',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('val_fits', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayAppendInt'),
    ),
)
def _process_dataclass__0e7f9994c0bc18302e277797a40edb3d4fd24fd7():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__val_fits__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            val_fits=__paal_dataclass__init__default__val_fits__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.val_fits = val_fits

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'val_fits',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"val_fits={self.val_fits!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fda2a16c6640ef1dfb382a9406283713281818db',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('typecode', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'missing', False), (('fmt', True, True, None, True, True, None, False, None)"
            ", 'instance', 'value', False), (('lock_slot', True, True, None, True, True, None, False, None), 'instance'"
            ", 'value', False), (('check_type', True, True, None, True, True, None, False, None), 'instance', 'value', "
            "False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (Fa"
            "lse,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayBuf'),
    ),
)
def _process_dataclass__fda2a16c6640ef1dfb382a9406283713281818db():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__check_type__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__fmt__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__lock_slot__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            typecode,
            fmt=__paal_dataclass__init__default__fmt__,
            lock_slot=__paal_dataclass__init__default__lock_slot__,
            check_type=__paal_dataclass__init__default__check_type__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.typecode = typecode
            self.fmt = fmt
            self.lock_slot = lock_slot
            self.check_type = check_type

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'typecode',
                'fmt',
                'lock_slot',
                'check_type',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"typecode={self.typecode!r}, "
                f"fmt={self.fmt!r}, "
                f"lock_slot={self.lock_slot!r}, "
                f"check_type={self.check_type!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='860705ee9460cc6a2c77169669b69cdcc6ddcb06',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('owner_classes', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'missing', False), (('specs', True, True, None, True, True, None, False"
            ", None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((), (), "
            "False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayCacheLoad'),
    ),
)
def _process_dataclass__860705ee9460cc6a2c77169669b69cdcc6ddcb06():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            owner_classes,
            specs,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.owner_classes = owner_classes
            self.specs = specs

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'owner_classes',
                'specs',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"owner_classes={self.owner_classes!r}, "
                f"specs={self.specs!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4b92666ba8efb4549c0ed1546b491768eb4f0a8c',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('lo', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'missing', False), (('count', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, Fals"
            "e), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayCacheSuspend'),
    ),
)
def _process_dataclass__4b92666ba8efb4549c0ed1546b491768eb4f0a8c():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            lo,
            count,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.lo = lo
            self.count = count

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'lo',
                'count',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"lo={self.lo!r}, "
                f"count={self.count!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='513795dc174f85b6be4bc96519125814f5d4c776',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('check_type', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False), (('cache_slot', True, True, None, True, True, None, False"
            ", None), 'instance', 'value', False), (('field_off', True, True, None, True, True, None, False, None), 'in"
            "stance', 'value', False), (('owner_cls', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,"
            "), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayDoubleItem'),
        ('paal.hir.ir.ops', 'StoreArrayDouble'),
    ),
)
def _process_dataclass__513795dc174f85b6be4bc96519125814f5d4c776():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__cache_slot__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__check_type__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__field_off__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__owner_cls__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            check_type=__paal_dataclass__init__default__check_type__,
            cache_slot=__paal_dataclass__init__default__cache_slot__,
            field_off=__paal_dataclass__init__default__field_off__,
            owner_cls=__paal_dataclass__init__default__owner_cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.check_type = check_type
            self.cache_slot = cache_slot
            self.field_off = field_off
            self.owner_cls = owner_cls

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'check_type',
                'cache_slot',
                'field_off',
                'owner_cls',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"check_type={self.check_type!r}, "
                f"cache_slot={self.cache_slot!r}, "
                f"field_off={self.field_off!r}, "
                f"owner_cls={self.owner_cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5c42f7c557d00a17ecf435026ead95c3da70ed51',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('fmt', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'value', False), (('check_type', True, True, None, True, True, None, False, None)"
            ", 'instance', 'value', False), (('cache_slot', True, True, None, True, True, None, False, None), 'instance"
            "', 'value', False), (('field_off', True, True, None, True, True, None, False, None), 'instance', 'value', "
            "False), (('owner_cls', True, True, None, True, True, None, False, None), 'instance', 'value', False)), Fal"
            "se), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayIntItem'),
    ),
)
def _process_dataclass__5c42f7c557d00a17ecf435026ead95c3da70ed51():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__cache_slot__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__check_type__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__field_off__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__fmt__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__owner_cls__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            fmt=__paal_dataclass__init__default__fmt__,
            check_type=__paal_dataclass__init__default__check_type__,
            cache_slot=__paal_dataclass__init__default__cache_slot__,
            field_off=__paal_dataclass__init__default__field_off__,
            owner_cls=__paal_dataclass__init__default__owner_cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.fmt = fmt
            self.check_type = check_type
            self.cache_slot = cache_slot
            self.field_off = field_off
            self.owner_cls = owner_cls

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'fmt',
                'check_type',
                'cache_slot',
                'field_off',
                'owner_cls',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"fmt={self.fmt!r}, "
                f"check_type={self.check_type!r}, "
                f"cache_slot={self.cache_slot!r}, "
                f"field_off={self.field_off!r}, "
                f"owner_cls={self.owner_cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ee9c0708a9529c18968b7afadad5967d37114e88',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, False, None, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None,"
            " False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None"
            "), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var"
            "', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fa"
            "lse), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCR"
            "ATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, T"
            "rue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tr"
            "ue, False, None, False, None), 'class_var', 'value', False)), False), ((False,), (), ('none', False), (Fal"
            "se, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False)), False), ((False,), (), ('none', False), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayLen'),
        ('paal.hir.ir.ops', 'ArrayPopInt'),
        ('paal.hir.ir.ops', 'BoolNot'),
        ('paal.hir.ir.ops', 'BoolOf'),
        ('paal.hir.ir.ops', 'BoolToInt'),
        ('paal.hir.ir.ops', 'BoxBool'),
        ('paal.hir.ir.ops', 'BoxFloat'),
        ('paal.hir.ir.ops', 'BoxInt'),
        ('paal.hir.ir.ops', 'BuildEmptyDict'),
        ('paal.hir.ir.ops', 'BuildEmptySet'),
        ('paal.hir.ir.ops', 'ByteArrayExtend'),
        ('paal.hir.ir.ops', 'ByteArrayItem'),
        ('paal.hir.ir.ops', 'BytesConcat'),
        ('paal.hir.ir.ops', 'BytesItem'),
        ('paal.hir.ir.ops', 'Chr'),
        ('paal.hir.ir.ops', 'Close'),
        ('paal.hir.ir.ops', 'DictIterVal'),
        ('paal.hir.ir.ops', 'Dup'),
        ('paal.hir.ir.ops', 'EnumIdx'),
        ('paal.hir.ir.ops', 'FloatAbs'),
        ('paal.hir.ir.ops', 'FloatNeg'),
        ('paal.hir.ir.ops', 'FloatSqrt'),
        ('paal.hir.ir.ops', 'FloatToInt'),
        ('paal.hir.ir.ops', 'GuardEmptyDict'),
        ('paal.hir.ir.ops', 'GuardListOrTuple'),
        ('paal.hir.ir.ops', 'GuardNoFrameObject'),
        ('paal.hir.ir.ops', 'GuardNonNull'),
        ('paal.hir.ir.ops', 'IntToStr'),
        ('paal.hir.ir.ops', 'IsNone'),
        ('paal.hir.ir.ops', 'IsSame'),
        ('paal.hir.ir.ops', 'IsSubclassKnown'),
        ('paal.hir.ir.ops', 'IsTrue'),
        ('paal.hir.ir.ops', 'IterItem'),
        ('paal.hir.ir.ops', 'ListExtend'),
        ('paal.hir.ir.ops', 'ListRepeat'),
        ('paal.hir.ir.ops', 'ListReversePrefix'),
        ('paal.hir.ir.ops', 'ListToTuple'),
        ('paal.hir.ir.ops', 'LoadClass'),
        ('paal.hir.ir.ops', 'Null'),
        ('paal.hir.ir.ops', 'Op'),
        ('paal.hir.ir.ops', 'RangeIdx'),
        ('paal.hir.ir.ops', 'ResolveMethod'),
        ('paal.hir.ir.ops', 'SetAndLen'),
        ('paal.hir.ir.ops', 'SetIorSub'),
        ('paal.hir.ir.ops', 'SetIsDisjoint'),
        ('paal.hir.ir.ops', 'StoreByteArrayItem'),
        ('paal.hir.ir.ops', 'StrConcat'),
        ('paal.hir.ir.ops', 'StrOrdItem'),
        ('paal.hir.ir.ops', 'StrRepeat'),
        ('paal.hir.ir.ops', 'StrSlice'),
        ('paal.hir.ir.ops', 'TupleConcat'),
        ('paal.hir.ir.ops', 'TypeOf'),
        ('paal.hir.ir.ops', 'UnboxNumber'),
        ('paal.hir.ir.ops', 'VirtualEmptyDict'),
        ('paal.hir.ir.ops', 'VirtualRangeIter'),
        ('paal.hir.ir.ops', 'VirtualTuple'),
        ('paal.hir.ir.ops', 'WeakrefGet'),
    ),
)
def _process_dataclass__ee9c0708a9529c18968b7afadad5967d37114e88():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='001128d26daf70c11d43d544eed910c1199dcd0e',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('slot', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayUnlock'),
    ),
)
def _process_dataclass__001128d26daf70c11d43d544eed910c1199dcd0e():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            slot,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.slot = slot

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'slot',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"slot={self.slot!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='07d18bad6216d7da629450b70a8c264f3753803e',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('deopt_on_pending', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (),"
            " False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BackEdge'),
    ),
)
def _process_dataclass__07d18bad6216d7da629450b70a8c264f3753803e():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__deopt_on_pending__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            deopt_on_pending=__paal_dataclass__init__default__deopt_on_pending__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.deopt_on_pending = deopt_on_pending

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'deopt_on_pending',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"deopt_on_pending={self.deopt_on_pending!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f222b5c6b1fb03b787cd9dd717da8d66db2894a9',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('right', True, True, None, True, True, None,"
            " False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BisectInt'),
    ),
)
def _process_dataclass__f222b5c6b1fb03b787cd9dd717da8d66db2894a9():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__right__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            right=__paal_dataclass__init__default__right__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.right = right

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'right',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"right={self.right!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c7545db97775b6ed7fdcd4272cb368dfe8dc5313',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('op', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BoolBitop'),
        ('paal.hir.ir.ops', 'FloatBinary'),
        ('paal.hir.ir.ops', 'FloatTrig'),
        ('paal.hir.ir.ops', 'IntArithObj'),
        ('paal.hir.ir.ops', 'IntBitop'),
        ('paal.hir.ir.ops', 'IntUnary'),
        ('paal.hir.ir.ops', 'SetBinop'),
    ),
)
def _process_dataclass__c7545db97775b6ed7fdcd4272cb368dfe8dc5313():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            op,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.op = op

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'op',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"op={self.op!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7e089001b03663122f75b2a9b67c51a8a4800e80',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('owned', True, True, None, True, True, None,"
            " False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BuildDict'),
        ('paal.hir.ir.ops', 'BuildList'),
        ('paal.hir.ir.ops', 'BuildTuple'),
        ('paal.hir.ir.ops', 'ListAppend'),
        ('paal.hir.ir.ops', 'StoreListInt'),
    ),
)
def _process_dataclass__7e089001b03663122f75b2a9b67c51a8a4800e80():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__owned__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            owned=__paal_dataclass__init__default__owned__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.owned = owned

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'owned',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"owned={self.owned!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='47f1a24cf144f1c8ab0fd08b3c6cf2609a986033',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('none_mask', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ("
            "(), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ByteArraySlice'),
        ('paal.hir.ir.ops', 'BytesSlice'),
        ('paal.hir.ir.ops', 'ListSlice'),
        ('paal.hir.ir.ops', 'ListSliceStep'),
        ('paal.hir.ir.ops', 'StoreListSlice'),
        ('paal.hir.ir.ops', 'TupleSlice'),
    ),
)
def _process_dataclass__47f1a24cf144f1c8ab0fd08b3c6cf2609a986033():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__none_mask__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            none_mask=__paal_dataclass__init__default__none_mask__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.none_mask = none_mask

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'none_mask',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"none_mask={self.none_mask!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e62e8f77602b06612df23d6f655994eb54a0b746',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('negate', True, True, None, True, True, None"
            ", False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BytesEqual'),
        ('paal.hir.ir.ops', 'ContainsListInt'),
        ('paal.hir.ir.ops', 'StrEqual'),
        ('paal.hir.ir.ops', 'Tuple2Eq'),
        ('paal.hir.ir.ops', 'TupleEqual'),
    ),
)
def _process_dataclass__e62e8f77602b06612df23d6f655994eb54a0b746():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__negate__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            negate=__paal_dataclass__init__default__negate__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.negate = negate

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'negate',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"negate={self.negate!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d88485085d4720130b10550761d571e320e3885b',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('big_endian', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False), (('none_mask', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), Fal"
            "se, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BytesSliceToInt'),
    ),
)
def _process_dataclass__d88485085d4720130b10550761d571e320e3885b():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__big_endian__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__none_mask__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            big_endian=__paal_dataclass__init__default__big_endian__,
            none_mask=__paal_dataclass__init__default__none_mask__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.big_endian = big_endian
            self.none_mask = none_mask

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'big_endian',
                'none_mask',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"big_endian={self.big_endian!r}, "
                f"none_mask={self.none_mask!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3322dd238f2b0b90603a9dddd6508eca7818810b',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('big_endian', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), "
            "((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BytesToInt'),
    ),
)
def _process_dataclass__3322dd238f2b0b90603a9dddd6508eca7818810b():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__big_endian__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            big_endian=__paal_dataclass__init__default__big_endian__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.big_endian = big_endian

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'big_endian',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"big_endian={self.big_endian!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c30aa117306004ff577b61ad1331251a0a509c58',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            ")), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,)"
            ", (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Call'),
    ),
)
def _process_dataclass__c30aa117306004ff577b61ad1331251a0a509c58():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__kw__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__vectorcall__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            observed=__paal_dataclass__init__default__observed__,
            kw=__paal_dataclass__init__default__kw__,
            vectorcall=__paal_dataclass__init__default__vectorcall__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'observed',
                'kw',
                'vectorcall',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"observed={self.observed!r}, "
                f"kw={self.kw!r}, "
                f"vectorcall={self.vectorcall!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9b5feac6eccc9823a4556357cfe13c6bb80d20ae',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            "), (('window_size', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('st"
            "ate_addr', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('ctor', True"
            ", True, None, True, True, None, False, None), 'instance', 'value', False), (('unboxed_sig', True, True, No"
            "ne, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallBound'),
    ),
)
def _process_dataclass__9b5feac6eccc9823a4556357cfe13c6bb80d20ae():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__ctor__ = __paal_dataclass__spec__.fields[18].default
        __paal_dataclass__init__default__kw__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__unboxed_sig__ = __paal_dataclass__spec__.fields[19].default
        __paal_dataclass__init__default__vectorcall__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            observed=__paal_dataclass__init__default__observed__,
            kw=__paal_dataclass__init__default__kw__,
            vectorcall=__paal_dataclass__init__default__vectorcall__,
            window_size,
            state_addr,
            ctor=__paal_dataclass__init__default__ctor__,
            unboxed_sig=__paal_dataclass__init__default__unboxed_sig__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.window_size = window_size
            self.state_addr = state_addr
            self.ctor = ctor
            self.unboxed_sig = unboxed_sig

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'observed',
                'kw',
                'vectorcall',
                'window_size',
                'state_addr',
                'ctor',
                'unboxed_sig',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"observed={self.observed!r}, "
                f"kw={self.kw!r}, "
                f"vectorcall={self.vectorcall!r}, "
                f"window_size={self.window_size!r}, "
                f"state_addr={self.state_addr!r}, "
                f"ctor={self.ctor!r}, "
                f"unboxed_sig={self.unboxed_sig!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8fbead3dd2f857ba064e5e557569c05a140da585',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            "), (('kind', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('func_addr"
            "', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('sure', True, True, "
            "None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False)"
            ", (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallBuiltin'),
    ),
)
def _process_dataclass__8fbead3dd2f857ba064e5e557569c05a140da585():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__kw__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__sure__ = __paal_dataclass__spec__.fields[18].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__vectorcall__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            observed=__paal_dataclass__init__default__observed__,
            kw=__paal_dataclass__init__default__kw__,
            vectorcall=__paal_dataclass__init__default__vectorcall__,
            kind,
            func_addr,
            sure=__paal_dataclass__init__default__sure__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.kind = kind
            self.func_addr = func_addr
            self.sure = sure

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'observed',
                'kw',
                'vectorcall',
                'kind',
                'func_addr',
                'sure',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"observed={self.observed!r}, "
                f"kw={self.kw!r}, "
                f"vectorcall={self.vectorcall!r}, "
                f"kind={self.kind!r}, "
                f"func_addr={self.func_addr!r}, "
                f"sure={self.sure!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1ca6cc39ae1f7b087b468bb9a03f4a8fa5b2d7b0',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            "), (('method', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('target'"
            ", True, True, None, True, True, None, False, None), 'instance', 'value', False), (('pure', True, True, Non"
            "e, True, True, None, False, None), 'instance', 'value', False), (('mutates', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', False), (('ll_helper', True, True, None, True, True, None, False"
            ", None), 'instance', 'value', False), (('arg_guards', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'value', False), (('bound_descr', True, True, None, True, True, None, False, None), 'instance', "
            "'value', False), (('bound_ml', True, True, None, True, True, None, False, None), 'instance', 'value', Fals"
            "e)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallC'),
    ),
)
def _process_dataclass__1ca6cc39ae1f7b087b468bb9a03f4a8fa5b2d7b0():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__arg_guards__ = __paal_dataclass__spec__.fields[21].default
        __paal_dataclass__init__default__bound_descr__ = __paal_dataclass__spec__.fields[22].default
        __paal_dataclass__init__default__bound_ml__ = __paal_dataclass__spec__.fields[23].default
        __paal_dataclass__init__default__kw__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__ll_helper__ = __paal_dataclass__spec__.fields[20].default
        __paal_dataclass__init__default__mutates__ = __paal_dataclass__spec__.fields[19].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__pure__ = __paal_dataclass__spec__.fields[18].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__target__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__vectorcall__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            observed=__paal_dataclass__init__default__observed__,
            kw=__paal_dataclass__init__default__kw__,
            vectorcall=__paal_dataclass__init__default__vectorcall__,
            method,
            target=__paal_dataclass__init__default__target__,
            pure=__paal_dataclass__init__default__pure__,
            mutates=__paal_dataclass__init__default__mutates__,
            ll_helper=__paal_dataclass__init__default__ll_helper__,
            arg_guards=__paal_dataclass__init__default__arg_guards__,
            bound_descr=__paal_dataclass__init__default__bound_descr__,
            bound_ml=__paal_dataclass__init__default__bound_ml__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.method = method
            self.target = target
            self.pure = pure
            self.mutates = mutates
            self.ll_helper = ll_helper
            self.arg_guards = arg_guards
            self.bound_descr = bound_descr
            self.bound_ml = bound_ml

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'observed',
                'kw',
                'vectorcall',
                'method',
                'target',
                'pure',
                'mutates',
                'll_helper',
                'arg_guards',
                'bound_descr',
                'bound_ml',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"observed={self.observed!r}, "
                f"kw={self.kw!r}, "
                f"vectorcall={self.vectorcall!r}, "
                f"method={self.method!r}, "
                f"target={self.target!r}, "
                f"pure={self.pure!r}, "
                f"mutates={self.mutates!r}, "
                f"ll_helper={self.ll_helper!r}, "
                f"arg_guards={self.arg_guards!r}, "
                f"bound_descr={self.bound_descr!r}, "
                f"bound_ml={self.bound_ml!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='67d904ce13633142d23146c376e6b353be9c8ea7',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            "), (('virtual', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('bound', "
            "True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('n"
            "one', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallEx'),
    ),
)
def _process_dataclass__67d904ce13633142d23146c376e6b353be9c8ea7():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__bound__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__kw__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__vectorcall__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__virtual__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            observed=__paal_dataclass__init__default__observed__,
            kw=__paal_dataclass__init__default__kw__,
            vectorcall=__paal_dataclass__init__default__vectorcall__,
            virtual=__paal_dataclass__init__default__virtual__,
            bound=__paal_dataclass__init__default__bound__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.virtual = virtual
            self.bound = bound

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'observed',
                'kw',
                'vectorcall',
                'virtual',
                'bound',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"observed={self.observed!r}, "
                f"kw={self.kw!r}, "
                f"vectorcall={self.vectorcall!r}, "
                f"virtual={self.virtual!r}, "
                f"bound={self.bound!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='07e66e27671ceb3dbfe3b80ee79cd8f38ccd1ccf',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('func_addr', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'missing', False), (('state_addr', True, True, None, True, True, None, False, None), 'ins"
            "tance', 'missing', False), (('observed', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,"
            "), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallGetter'),
    ),
)
def _process_dataclass__07e66e27671ceb3dbfe3b80ee79cd8f38ccd1ccf():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            func_addr,
            state_addr,
            observed=__paal_dataclass__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.func_addr = func_addr
            self.state_addr = state_addr
            self.observed = observed

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'func_addr',
                'state_addr',
                'observed',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"func_addr={self.func_addr!r}, "
                f"state_addr={self.state_addr!r}, "
                f"observed={self.observed!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='205386124bcb2dfeb773b5c0e65eb66b70c41077',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            "), (('code_addr', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('stat"
            "e_addr', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('exact', True,"
            " True, None, True, True, None, False, None), 'instance', 'missing', False), (('has_self', True, True, None"
            ", True, True, None, False, None), 'instance', 'value', False), (('is_function', True, True, None, True, Tr"
            "ue, None, False, None), 'instance', 'value', False), (('self_known', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'value', False), (('is_generator', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('await_coro', True, True, None, True, True, None, False, None), 'instan"
            "ce', 'value', False), (('unboxed_sig', True, True, None, True, True, None, False, None), 'instance', 'valu"
            "e', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,),"
            " (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallKnown'),
    ),
)
def _process_dataclass__205386124bcb2dfeb773b5c0e65eb66b70c41077():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__await_coro__ = __paal_dataclass__spec__.fields[23].default
        __paal_dataclass__init__default__has_self__ = __paal_dataclass__spec__.fields[19].default
        __paal_dataclass__init__default__is_function__ = __paal_dataclass__spec__.fields[20].default
        __paal_dataclass__init__default__is_generator__ = __paal_dataclass__spec__.fields[22].default
        __paal_dataclass__init__default__kw__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__self_known__ = __paal_dataclass__spec__.fields[21].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__unboxed_sig__ = __paal_dataclass__spec__.fields[24].default
        __paal_dataclass__init__default__vectorcall__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            observed=__paal_dataclass__init__default__observed__,
            kw=__paal_dataclass__init__default__kw__,
            vectorcall=__paal_dataclass__init__default__vectorcall__,
            code_addr,
            state_addr,
            exact,
            has_self=__paal_dataclass__init__default__has_self__,
            is_function=__paal_dataclass__init__default__is_function__,
            self_known=__paal_dataclass__init__default__self_known__,
            is_generator=__paal_dataclass__init__default__is_generator__,
            await_coro=__paal_dataclass__init__default__await_coro__,
            unboxed_sig=__paal_dataclass__init__default__unboxed_sig__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.code_addr = code_addr
            self.state_addr = state_addr
            self.exact = exact
            self.has_self = has_self
            self.is_function = is_function
            self.self_known = self_known
            self.is_generator = is_generator
            self.await_coro = await_coro
            self.unboxed_sig = unboxed_sig

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'observed',
                'kw',
                'vectorcall',
                'code_addr',
                'state_addr',
                'exact',
                'has_self',
                'is_function',
                'self_known',
                'is_generator',
                'await_coro',
                'unboxed_sig',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"observed={self.observed!r}, "
                f"kw={self.kw!r}, "
                f"vectorcall={self.vectorcall!r}, "
                f"code_addr={self.code_addr!r}, "
                f"state_addr={self.state_addr!r}, "
                f"exact={self.exact!r}, "
                f"has_self={self.has_self!r}, "
                f"is_function={self.is_function!r}, "
                f"self_known={self.self_known!r}, "
                f"is_generator={self.is_generator!r}, "
                f"await_coro={self.await_coro!r}, "
                f"unboxed_sig={self.unboxed_sig!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5d23be9d4b4cf0890071e09600879ece40b09a2f',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            "), (('wrapper', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('key_cl"
            "s', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (),"
            " ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallLruCache'),
    ),
)
def _process_dataclass__5d23be9d4b4cf0890071e09600879ece40b09a2f():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__key_cls__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__kw__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__vectorcall__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            observed=__paal_dataclass__init__default__observed__,
            kw=__paal_dataclass__init__default__kw__,
            vectorcall=__paal_dataclass__init__default__vectorcall__,
            wrapper,
            key_cls=__paal_dataclass__init__default__key_cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.wrapper = wrapper
            self.key_cls = key_cls

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'observed',
                'kw',
                'vectorcall',
                'wrapper',
                'key_cls',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"observed={self.observed!r}, "
                f"kw={self.kw!r}, "
                f"vectorcall={self.vectorcall!r}, "
                f"wrapper={self.wrapper!r}, "
                f"key_cls={self.key_cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='829acb72205e71db4516c625ec09787884fc3438',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('owned', True, True, None, True, True, None, False, None),"
            " 'instance', 'missing', False), (('window_size', True, True, None, True, True, None, False, None), 'instan"
            "ce', 'value', False), (('observed', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (F"
            "alse,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallMapCtor'),
    ),
)
def _process_dataclass__829acb72205e71db4516c625ec09787884fc3438():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__window_size__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            owned,
            window_size=__paal_dataclass__init__default__window_size__,
            observed=__paal_dataclass__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.owned = owned
            self.window_size = window_size
            self.observed = observed

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'owned',
                'window_size',
                'observed',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"owned={self.owned!r}, "
                f"window_size={self.window_size!r}, "
                f"observed={self.observed!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b197d9574734cb6175c10e0b60c6db8d8e1d672d',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value', False"
            "), (('ctor', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('cell', Tr"
            "ue, True, None, True, True, None, False, None), 'instance', 'missing', False), (('pure', True, True, None,"
            " True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (Fa"
            "lse, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallRecord'),
    ),
)
def _process_dataclass__b197d9574734cb6175c10e0b60c6db8d8e1d672d():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__kw__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__pure__ = __paal_dataclass__spec__.fields[18].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__vectorcall__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            observed=__paal_dataclass__init__default__observed__,
            kw=__paal_dataclass__init__default__kw__,
            vectorcall=__paal_dataclass__init__default__vectorcall__,
            ctor,
            cell,
            pure=__paal_dataclass__init__default__pure__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.ctor = ctor
            self.cell = cell
            self.pure = pure

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'observed',
                'kw',
                'vectorcall',
                'ctor',
                'cell',
                'pure',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"observed={self.observed!r}, "
                f"kw={self.kw!r}, "
                f"vectorcall={self.vectorcall!r}, "
                f"ctor={self.ctor!r}, "
                f"cell={self.cell!r}, "
                f"pure={self.pure!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5e48a04ae2d740aa938e70b4702e65c2c5bb982a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CheckBreaker'),
        ('paal.hir.ir.ops', 'Generic'),
        ('paal.hir.ir.ops', 'IsSubclass'),
        ('paal.hir.ir.ops', 'WeakrefNew'),
    ),
)
def _process_dataclass__5e48a04ae2d740aa938e70b4702e65c2c5bb982a():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='913bf56e927b960a6f80e8b2e186bdd7b3500da3',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('op', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'missing', False), (('as_bool', True, True, None, True, True, None, False, None), 'instance', 'v"
            "alue', False), (('gives_up', True, True, None, True, True, None, False, None), 'instance', 'value', False)"
            ", (('observed', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('identity"
            "_side', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,),"
            " (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Compare'),
    ),
)
def _process_dataclass__913bf56e927b960a6f80e8b2e186bdd7b3500da3():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__as_bool__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__gives_up__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__identity_side__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            op,
            as_bool=__paal_dataclass__init__default__as_bool__,
            gives_up=__paal_dataclass__init__default__gives_up__,
            observed=__paal_dataclass__init__default__observed__,
            identity_side=__paal_dataclass__init__default__identity_side__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.op = op
            self.as_bool = as_bool
            self.gives_up = gives_up
            self.observed = observed
            self.identity_side = identity_side

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'op',
                'as_bool',
                'gives_up',
                'observed',
                'identity_side',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"op={self.op!r}, "
                f"as_bool={self.as_bool!r}, "
                f"gives_up={self.gives_up!r}, "
                f"observed={self.observed!r}, "
                f"identity_side={self.identity_side!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ba0ad6a539084d756022c93611000898f2e29f83',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('obj', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Const'),
        ('paal.hir.ir.ops', 'ConstFloat'),
        ('paal.hir.ir.ops', 'GuardIs'),
    ),
)
def _process_dataclass__ba0ad6a539084d756022c93611000898f2e29f83():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            obj,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.obj = obj

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'obj',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"obj={self.obj!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e86ee8603caa03b6d179791563ac85b3b8c7a362',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('value', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ConstBool'),
        ('paal.hir.ir.ops', 'ConstInt'),
    ),
)
def _process_dataclass__e86ee8603caa03b6d179791563ac85b3b8c7a362():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            value,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.value = value

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'value',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"value={self.value!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ab3dcefadff0737cf73b3be53fa48d0e3b9a0715',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('negate', True, True, None, True, True, None, False, None), '"
            "instance', 'value', False), (('key_type', True, True, None, True, True, None, False, None), 'instance', 'v"
            "alue', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False"
            ",), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Contains'),
    ),
)
def _process_dataclass__ab3dcefadff0737cf73b3be53fa48d0e3b9a0715():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__key_type__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__kind__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__negate__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            kind=__paal_dataclass__init__default__kind__,
            negate=__paal_dataclass__init__default__negate__,
            key_type=__paal_dataclass__init__default__key_type__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind
            self.negate = negate
            self.key_type = key_type

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'kind',
                'negate',
                'key_type',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"kind={self.kind!r}, "
                f"negate={self.negate!r}, "
                f"key_type={self.key_type!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='08fac5e770e9347e13a208ebe8100a0e091a15a5',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('negate', True, True, None, True, True, None"
            ", False, None), 'instance', 'value', False), (('frozen', True, True, None, True, True, None, False, None),"
            " 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, Fal"
            "se), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ContainsDictInt'),
        ('paal.hir.ir.ops', 'ContainsSetInt'),
    ),
)
def _process_dataclass__08fac5e770e9347e13a208ebe8100a0e091a15a5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__frozen__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__negate__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            negate=__paal_dataclass__init__default__negate__,
            frozen=__paal_dataclass__init__default__frozen__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.negate = negate
            self.frozen = frozen

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'negate',
                'frozen',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"negate={self.negate!r}, "
                f"frozen={self.frozen!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f3ed0f8fa385f578c31fde6605f7a3750552005e',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('count', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('base', True, True, None, True, True, None, False, None), "
            "'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, Fa"
            "lse), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CopyFreeVars'),
    ),
)
def _process_dataclass__f3ed0f8fa385f578c31fde6605f7a3750552005e():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            count,
            base,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.count = count
            self.base = base

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'count',
                'base',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"count={self.count!r}, "
                f"base={self.base!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='259728dd775ac80dc91d17d029e8d435ab50bd55',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), "
            "'instance', 'missing', False), (('offset', True, True, None, True, True, None, False, None), 'instance', '"
            "missing', False), (('valid_offset', True, True, None, True, True, None, False, None), 'instance', 'missing"
            "', False), (('landing', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('"
            "consumed', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('via_object_de"
            "lattr', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,),"
            " (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'DeleteField'),
    ),
)
def _process_dataclass__259728dd775ac80dc91d17d029e8d435ab50bd55():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__consumed__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__landing__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__via_object_delattr__ = __paal_dataclass__spec__.fields[18].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            attr,
            offset,
            valid_offset,
            landing=__paal_dataclass__init__default__landing__,
            consumed=__paal_dataclass__init__default__consumed__,
            via_object_delattr=__paal_dataclass__init__default__via_object_delattr__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.attr = attr
            self.offset = offset
            self.valid_offset = valid_offset
            self.landing = landing
            self.consumed = consumed
            self.via_object_delattr = via_object_delattr

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'attr',
                'offset',
                'valid_offset',
                'landing',
                'consumed',
                'via_object_delattr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"attr={self.attr!r}, "
                f"offset={self.offset!r}, "
                f"valid_offset={self.valid_offset!r}, "
                f"landing={self.landing!r}, "
                f"consumed={self.consumed!r}, "
                f"via_object_delattr={self.via_object_delattr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='32807e8cbc9655421aa5bfbdb5ab900d4d138162',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('key_type', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', False), (('frozen', True, True, None, True, True, None, False, None"
            "), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, F"
            "alse), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'DictGet'),
    ),
)
def _process_dataclass__32807e8cbc9655421aa5bfbdb5ab900d4d138162():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__frozen__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__key_type__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            key_type=__paal_dataclass__init__default__key_type__,
            frozen=__paal_dataclass__init__default__frozen__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.key_type = key_type
            self.frozen = frozen

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'key_type',
                'frozen',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"key_type={self.key_type!r}, "
                f"frozen={self.frozen!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4e268616e6f40a9276ed54c77bcdfa99d6e205a3',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('landing', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', False), (('key_type', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('frozen', True, True, None, True, True, None, False, None), 'instance',"
            " 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (Fa"
            "lse,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'DictItem'),
    ),
)
def _process_dataclass__4e268616e6f40a9276ed54c77bcdfa99d6e205a3():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__frozen__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__key_type__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__landing__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            landing=__paal_dataclass__init__default__landing__,
            key_type=__paal_dataclass__init__default__key_type__,
            frozen=__paal_dataclass__init__default__frozen__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.landing = landing
            self.key_type = key_type
            self.frozen = frozen

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'landing',
                'key_type',
                'frozen',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"landing={self.landing!r}, "
                f"key_type={self.key_type!r}, "
                f"frozen={self.frozen!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bee48502d48900d8fbdae94924188dc7cfa5866c',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('mode', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('frozen', True, True, None, True, True, None, False, None),"
            " 'instance', 'value', False), (('negate', True, True, None, True, True, None, False, None), 'instance', 'v"
            "alue', False), (('k0_cls', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('k1_cls', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((Fals"
            "e,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'DictLookupTuple2'),
    ),
)
def _process_dataclass__bee48502d48900d8fbdae94924188dc7cfa5866c():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__frozen__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__k0_cls__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__k1_cls__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__negate__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            mode,
            frozen=__paal_dataclass__init__default__frozen__,
            negate=__paal_dataclass__init__default__negate__,
            k0_cls=__paal_dataclass__init__default__k0_cls__,
            k1_cls=__paal_dataclass__init__default__k1_cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.mode = mode
            self.frozen = frozen
            self.negate = negate
            self.k0_cls = k0_cls
            self.k1_cls = k1_cls

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'mode',
                'frozen',
                'negate',
                'k0_cls',
                'k1_cls',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"mode={self.mode!r}, "
                f"frozen={self.frozen!r}, "
                f"negate={self.negate!r}, "
                f"k0_cls={self.k0_cls!r}, "
                f"k1_cls={self.k1_cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='73eb93261d58e32255e8fc5e526e9c1ef0d7a697',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('has_default', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', False), (('key_type', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), Fal"
            "se, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'DictPop'),
    ),
)
def _process_dataclass__73eb93261d58e32255e8fc5e526e9c1ef0d7a697():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__has_default__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__key_type__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            has_default=__paal_dataclass__init__default__has_default__,
            key_type=__paal_dataclass__init__default__key_type__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.has_default = has_default
            self.key_type = key_type

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'has_default',
                'key_type',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"has_default={self.has_default!r}, "
                f"key_type={self.key_type!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='03d313988e6406ff7ec463ef858183cfa658a650',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('cond', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'FloatCompare'),
        ('paal.hir.ir.ops', 'IntCompare'),
    ),
)
def _process_dataclass__03d313988e6406ff7ec463ef858183cfa658a650():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            cond,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cond = cond

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'cond',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"cond={self.cond!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f809288fb934b3517c00ffd4b244e378668520c3',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GetIter'),
    ),
)
def _process_dataclass__f809288fb934b3517c00ffd4b244e378668520c3():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            kind,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'kind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"kind={self.kind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='55411d7f5d2dc6432f7afec46491a7a392083a9c',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('func', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardCFunction'),
    ),
)
def _process_dataclass__55411d7f5d2dc6432f7afec46491a7a392083a9c():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__func__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            func=__paal_dataclass__init__default__func__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.func = func

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'func',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"func={self.func!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0e8b6a09bfe639837753b7ae547e3bb2fdfd656d',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('cell', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('obj', True, True, None, True, True, None, False, None), 'ins"
            "tance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), "
            "(), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardCell'),
    ),
)
def _process_dataclass__0e8b6a09bfe639837753b7ae547e3bb2fdfd656d():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__cell__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__obj__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            cell=__paal_dataclass__init__default__cell__,
            obj=__paal_dataclass__init__default__obj__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cell = cell
            self.obj = obj

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'cell',
                'obj',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"cell={self.cell!r}, "
                f"obj={self.obj!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='924e2e73b361fa219ce0e7a65dcdec5547631ba1',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('version', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ("
            "(), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardClassVersion'),
    ),
)
def _process_dataclass__924e2e73b361fa219ce0e7a65dcdec5547631ba1():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            version,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.version = version

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'version',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"version={self.version!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c7b1638623540cc734957eaf511a6a4472cfea7e',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True, None"
            ", False, None), 'instance', 'missing', False), (('valid_offset', True, True, None, True, True, None, False"
            ", None), 'instance', 'missing', False), (('obj', True, True, None, True, True, None, False, None), 'instan"
            "ce', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (),"
            " (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardFieldIs'),
    ),
)
def _process_dataclass__c7b1638623540cc734957eaf511a6a4472cfea7e():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__obj__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            offset,
            valid_offset,
            obj=__paal_dataclass__init__default__obj__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset
            self.valid_offset = valid_offset
            self.obj = obj

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'offset',
                'valid_offset',
                'obj',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"offset={self.offset!r}, "
                f"valid_offset={self.valid_offset!r}, "
                f"obj={self.obj!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c54a00552aa05906a7f92ff1a7f87a418c6c4910',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('func', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('version', True, True, None, True, True, None, False, None)"
            ", 'instance', 'missing', False), (('code', True, True, None, True, True, None, False, None), 'instance', '"
            "missing', False), (('defaults', True, True, None, True, True, None, False, None), 'instance', 'missing', F"
            "alse), (('kwdefaults', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('o"
            "wn', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), ()"
            ", ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardFunction'),
    ),
)
def _process_dataclass__c54a00552aa05906a7f92ff1a7f87a418c6c4910():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__kwdefaults__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__own__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            func,
            version,
            code,
            defaults,
            kwdefaults=__paal_dataclass__init__default__kwdefaults__,
            own=__paal_dataclass__init__default__own__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.func = func
            self.version = version
            self.code = code
            self.defaults = defaults
            self.kwdefaults = kwdefaults
            self.own = own

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'func',
                'version',
                'code',
                'defaults',
                'kwdefaults',
                'own',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"func={self.func!r}, "
                f"version={self.version!r}, "
                f"code={self.code!r}, "
                f"defaults={self.defaults!r}, "
                f"kwdefaults={self.kwdefaults!r}, "
                f"own={self.own!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1f03d0cef787afc555b8218905ac3863c1d13dca',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('global_name', True, True, None, True, True,"
            " None, False, None), 'instance', 'missing', False), (('obj', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'missing', False), (('globals', True, True, None, True, True, None, False, None), 'instan"
            "ce', 'missing', False), (('builtins', True, True, None, True, True, None, False, None), 'instance', 'missi"
            "ng', False), (('own', True, True, None, True, True, None, False, None), 'instance', 'value', False)), Fals"
            "e), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            ")))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardGlobal'),
    ),
)
def _process_dataclass__1f03d0cef787afc555b8218905ac3863c1d13dca():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__own__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            global_name,
            obj,
            globals,
            builtins,
            own=__paal_dataclass__init__default__own__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.global_name = global_name
            self.obj = obj
            self.globals = globals
            self.builtins = builtins
            self.own = own

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'global_name',
                'obj',
                'globals',
                'builtins',
                'own',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"global_name={self.global_name!r}, "
                f"obj={self.obj!r}, "
                f"globals={self.globals!r}, "
                f"builtins={self.builtins!r}, "
                f"own={self.own!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='93e878bc06cdbf0d6c50ced09bc744ec4b2576ed',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True, None"
            ", False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardNoDict'),
    ),
)
def _process_dataclass__93e878bc06cdbf0d6c50ced09bc744ec4b2576ed():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__offset__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            offset=__paal_dataclass__init__default__offset__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'offset',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"offset={self.offset!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b447b88df68759b0c737fc1a7af2638c78809f4d',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('size', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardTupleLen'),
        ('paal.hir.ir.ops', 'UnpackList'),
    ),
)
def _process_dataclass__b447b88df68759b0c737fc1a7af2638c78809f4d():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            size,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.size = size

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'size',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"size={self.size!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6082a339926d11fae04c65577bd9a240b995ed23',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('cls', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'missing', False), (('version', True, True, None, True, True, None, False, None),"
            " 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, F"
            "alse), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardType'),
        ('paal.hir.ir.ops', 'IsTypeVersion'),
    ),
)
def _process_dataclass__6082a339926d11fae04c65577bd9a240b995ed23():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            cls,
            version,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cls = cls
            self.version = version

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'cls',
                'version',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"cls={self.cls!r}, "
                f"version={self.version!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1ee2ae8ab0fbea964bfa6497484fbfa7feb319a2',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('cls', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'missing', False), (('keys_version', True, True, None, True, True, None, False, N"
            "one), 'instance', 'missing', False), (('valid_offset', True, True, None, True, True, None, False, None), '"
            "instance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), 'instance', 'val"
            "ue', False), (('managed_dict', True, True, None, True, True, None, False, None), 'instance', 'value', Fals"
            "e)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardUnshadowed'),
    ),
)
def _process_dataclass__1ee2ae8ab0fbea964bfa6497484fbfa7feb319a2():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__attr__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__managed_dict__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            cls,
            keys_version,
            valid_offset,
            attr=__paal_dataclass__init__default__attr__,
            managed_dict=__paal_dataclass__init__default__managed_dict__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cls = cls
            self.keys_version = keys_version
            self.valid_offset = valid_offset
            self.attr = attr
            self.managed_dict = managed_dict

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'cls',
                'keys_version',
                'valid_offset',
                'attr',
                'managed_dict',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"cls={self.cls!r}, "
                f"keys_version={self.keys_version!r}, "
                f"valid_offset={self.valid_offset!r}, "
                f"attr={self.attr!r}, "
                f"managed_dict={self.managed_dict!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='344844d078388d6af0a63d8f1d5ccb7f487e63ee',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('base', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), '"
            "instance', 'missing', False), (('kind', True, True, None, True, True, None, False, None), 'instance', 'mis"
            "sing', False), (('offset', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('member_kind', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('method_"
            "func', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('versions', True, "
            "True, None, True, True, None, False, None), 'instance', 'value', False), (('mask', True, True, None, True,"
            " True, None, False, None), 'instance', 'value', False), (('extra_checks', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardVersionSet'),
    ),
)
def _process_dataclass__344844d078388d6af0a63d8f1d5ccb7f487e63ee():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__extra_checks__ = __paal_dataclass__spec__.fields[20].default
        __paal_dataclass__init__default__mask__ = __paal_dataclass__spec__.fields[19].default
        __paal_dataclass__init__default__member_kind__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__method_func__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__offset__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__versions__ = __paal_dataclass__spec__.fields[18].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            base,
            attr,
            kind,
            offset=__paal_dataclass__init__default__offset__,
            member_kind=__paal_dataclass__init__default__member_kind__,
            method_func=__paal_dataclass__init__default__method_func__,
            versions=__paal_dataclass__init__default__versions__,
            mask=__paal_dataclass__init__default__mask__,
            extra_checks=__paal_dataclass__init__default__extra_checks__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.base = base
            self.attr = attr
            self.kind = kind
            self.offset = offset
            self.member_kind = member_kind
            self.method_func = method_func
            self.versions = versions
            self.mask = mask
            self.extra_checks = extra_checks

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'base',
                'attr',
                'kind',
                'offset',
                'member_kind',
                'method_func',
                'versions',
                'mask',
                'extra_checks',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"base={self.base!r}, "
                f"attr={self.attr!r}, "
                f"kind={self.kind!r}, "
                f"offset={self.offset!r}, "
                f"member_kind={self.member_kind!r}, "
                f"method_func={self.method_func!r}, "
                f"versions={self.versions!r}, "
                f"mask={self.mask!r}, "
                f"extra_checks={self.extra_checks!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dd114c22bb11a3883b7432f954a7164a4b4ea851',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('checked', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntAbs'),
    ),
)
def _process_dataclass__dd114c22bb11a3883b7432f954a7164a4b4ea851():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__checked__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            checked=__paal_dataclass__init__default__checked__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.checked = checked

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'checked',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"checked={self.checked!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cacda4d18b72c3722af1d9026fc0fa760fc9b5c6',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('op', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'missing', False), (('checked', True, True, None, True, True, None, False, None), "
            "'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, Fals"
            "e), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntBinary'),
    ),
)
def _process_dataclass__cacda4d18b72c3722af1d9026fc0fa760fc9b5c6():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__checked__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            op,
            checked=__paal_dataclass__init__default__checked__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.op = op
            self.checked = checked

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'op',
                'checked',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"op={self.op!r}, "
                f"checked={self.checked!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='89d20be721ce6da8c120cac179e0818c20225875',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('unboxed', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntBitCount'),
        ('paal.hir.ir.ops', 'IntBitLength'),
    ),
)
def _process_dataclass__89d20be721ce6da8c120cac179e0818c20225875():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__unboxed__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            unboxed=__paal_dataclass__init__default__unboxed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.unboxed = unboxed

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'unboxed',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"unboxed={self.unboxed!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dd592640d4a126f4a0bc70dd7e043c18f636b596',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('cond', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('cls_l', True, True, None, True, True, None, False, None), "
            "'instance', 'value', False), (('cls_r', True, True, None, True, True, None, False, None), 'instance', 'val"
            "ue', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,)"
            ", (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntCompareObj'),
    ),
)
def _process_dataclass__dd592640d4a126f4a0bc70dd7e043c18f636b596():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__cls_l__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__cls_r__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            cond,
            cls_l=__paal_dataclass__init__default__cls_l__,
            cls_r=__paal_dataclass__init__default__cls_r__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cond = cond
            self.cls_l = cls_l
            self.cls_r = cls_r

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'cond',
                'cls_l',
                'cls_r',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"cond={self.cond!r}, "
                f"cls_l={self.cls_l!r}, "
                f"cls_r={self.cls_r!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='77d57d71b9b8a3cc683f0f48c747ab5169c9edc6',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('exact', True, True, None, True, True, None,"
            " False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntToFloat'),
    ),
)
def _process_dataclass__77d57d71b9b8a3cc683f0f48c747ab5169c9edc6():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__exact__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            exact=__paal_dataclass__init__default__exact__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.exact = exact

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'exact',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"exact={self.exact!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ad2748dd4eef27a7e6d0c80b3bc5dacbc198821d',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('cached', True, True, None, True, True, None, False, None)"
            ", 'instance', 'value', False), (('abc_cached', True, True, None, True, True, None, False, None), 'instance"
            "', 'value', False), (('exact_types', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), ("
            "False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IsInstance'),
    ),
)
def _process_dataclass__ad2748dd4eef27a7e6d0c80b3bc5dacbc198821d():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__abc_cached__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__cached__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__exact_types__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            cached=__paal_dataclass__init__default__cached__,
            abc_cached=__paal_dataclass__init__default__abc_cached__,
            exact_types=__paal_dataclass__init__default__exact_types__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.cached = cached
            self.abc_cached = abc_cached
            self.exact_types = exact_types

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'cached',
                'abc_cached',
                'exact_types',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"cached={self.cached!r}, "
                f"abc_cached={self.abc_cached!r}, "
                f"exact_types={self.exact_types!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dbe5a9cd5361b49caa7e31b94fd7b30cfc12fe54',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('cached', True, True, None, True, True, None"
            ", False, None), 'instance', 'value', False), (('abc_cached', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'value', False), (('exact_types', True, True, None, True, True, None, False, None), 'inst"
            "ance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), ("
            "), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IsInstanceKnown'),
    ),
)
def _process_dataclass__dbe5a9cd5361b49caa7e31b94fd7b30cfc12fe54():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__abc_cached__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__cached__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__exact_types__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            cached=__paal_dataclass__init__default__cached__,
            abc_cached=__paal_dataclass__init__default__abc_cached__,
            exact_types=__paal_dataclass__init__default__exact_types__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cached = cached
            self.abc_cached = abc_cached
            self.exact_types = exact_types

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'cached',
                'abc_cached',
                'exact_types',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"cached={self.cached!r}, "
                f"abc_cached={self.abc_cached!r}, "
                f"exact_types={self.exact_types!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='746c65d22091fe2e14202f1e0e8d6af643d63c07',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('borrowed', True, True, None, True, True, None, False, None),"
            " 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, Fal"
            "se), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Item'),
    ),
)
def _process_dataclass__746c65d22091fe2e14202f1e0e8d6af643d63c07():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__borrowed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__kind__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            kind=__paal_dataclass__init__default__kind__,
            borrowed=__paal_dataclass__init__default__borrowed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind
            self.borrowed = borrowed

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'kind',
                'borrowed',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"kind={self.kind!r}, "
                f"borrowed={self.borrowed!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5f39b1c47f9729e922947df41ca5493af22b3849',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('names', True, True, None, True, True, None, False, None),"
            " 'instance', 'missing', False), (('pops', True, True, None, True, True, None, False, None), 'instance', 'm"
            "issing', False), (('gives_up', True, True, None, True, True, None, False, None), 'instance', 'value', Fals"
            "e), (('observed', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), "
            "((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Leaf'),
    ),
)
def _process_dataclass__5f39b1c47f9729e922947df41ca5493af22b3849():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__gives_up__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            names,
            pops,
            gives_up=__paal_dataclass__init__default__gives_up__,
            observed=__paal_dataclass__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.names = names
            self.pops = pops
            self.gives_up = gives_up
            self.observed = observed

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'names',
                'pops',
                'gives_up',
                'observed',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"names={self.names!r}, "
                f"pops={self.pops!r}, "
                f"gives_up={self.gives_up!r}, "
                f"observed={self.observed!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3359ba426c788937707cd1891e61c73928319ce6',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Length'),
        ('paal.hir.ir.ops', 'Ord'),
        ('paal.hir.ir.ops', 'Truth'),
        ('paal.hir.ir.ops', 'VirtualEnumIter'),
    ),
)
def _process_dataclass__3359ba426c788937707cd1891e61c73928319ce6():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__kind__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            kind=__paal_dataclass__init__default__kind__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'kind',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"kind={self.kind!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a835648683f757e9a07d8cfcaae51132a1c64d7b',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True, None"
            ", False, None), 'instance', 'missing', False), (('valid_offset', True, True, None, True, True, None, False"
            ", None), 'instance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), 'insta"
            "nce', 'value', False), (('managed_dict', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('has_default', True, True, None, True, True, None, False, None), 'instance', 'value', Fals"
            "e), (('default', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('landing"
            "', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('cold_attr', True, Tru"
            "e, None, True, True, None, False, None), 'instance', 'value', False), (('cold_instr', True, True, None, Tr"
            "ue, True, None, False, None), 'instance', 'value', False), (('cold_method_form', True, True, None, True, T"
            "rue, None, False, None), 'instance', 'value', False), (('cold_next_offset', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False), (('keys_version', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('cls', True, True, None, True, True, None, False, None), 'instan"
            "ce', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (),"
            " (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadField'),
    ),
)
def _process_dataclass__a835648683f757e9a07d8cfcaae51132a1c64d7b():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__attr__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__cls__ = __paal_dataclass__spec__.fields[24].default
        __paal_dataclass__init__default__cold_attr__ = __paal_dataclass__spec__.fields[19].default
        __paal_dataclass__init__default__cold_instr__ = __paal_dataclass__spec__.fields[20].default
        __paal_dataclass__init__default__cold_method_form__ = __paal_dataclass__spec__.fields[21].default
        __paal_dataclass__init__default__cold_next_offset__ = __paal_dataclass__spec__.fields[22].default
        __paal_dataclass__init__default__default__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__has_default__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__keys_version__ = __paal_dataclass__spec__.fields[23].default
        __paal_dataclass__init__default__landing__ = __paal_dataclass__spec__.fields[18].default
        __paal_dataclass__init__default__managed_dict__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            offset,
            valid_offset,
            attr=__paal_dataclass__init__default__attr__,
            managed_dict=__paal_dataclass__init__default__managed_dict__,
            has_default=__paal_dataclass__init__default__has_default__,
            default=__paal_dataclass__init__default__default__,
            landing=__paal_dataclass__init__default__landing__,
            cold_attr=__paal_dataclass__init__default__cold_attr__,
            cold_instr=__paal_dataclass__init__default__cold_instr__,
            cold_method_form=__paal_dataclass__init__default__cold_method_form__,
            cold_next_offset=__paal_dataclass__init__default__cold_next_offset__,
            keys_version=__paal_dataclass__init__default__keys_version__,
            cls=__paal_dataclass__init__default__cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset
            self.valid_offset = valid_offset
            self.attr = attr
            self.managed_dict = managed_dict
            self.has_default = has_default
            self.default = default
            self.landing = landing
            self.cold_attr = cold_attr
            self.cold_instr = cold_instr
            self.cold_method_form = cold_method_form
            self.cold_next_offset = cold_next_offset
            self.keys_version = keys_version
            self.cls = cls

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'offset',
                'valid_offset',
                'attr',
                'managed_dict',
                'has_default',
                'default',
                'landing',
                'cold_attr',
                'cold_instr',
                'cold_method_form',
                'cold_next_offset',
                'keys_version',
                'cls',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"offset={self.offset!r}, "
                f"valid_offset={self.valid_offset!r}, "
                f"attr={self.attr!r}, "
                f"managed_dict={self.managed_dict!r}, "
                f"has_default={self.has_default!r}, "
                f"default={self.default!r}, "
                f"landing={self.landing!r}, "
                f"cold_attr={self.cold_attr!r}, "
                f"cold_instr={self.cold_instr!r}, "
                f"cold_method_form={self.cold_method_form!r}, "
                f"cold_next_offset={self.cold_next_offset!r}, "
                f"keys_version={self.keys_version!r}, "
                f"cls={self.cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5e118bd0dc0a79efe0813589767b53800973caa1',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('attr', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('getter_addr', True, True, None, True, True, None, False, N"
            "one), 'instance', 'missing', False), (('closure_addr', True, True, None, True, True, None, False, None), '"
            "instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, Fal"
            "se), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadGetSet'),
    ),
)
def _process_dataclass__5e118bd0dc0a79efe0813589767b53800973caa1():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            attr,
            getter_addr,
            closure_addr,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.attr = attr
            self.getter_addr = getter_addr
            self.closure_addr = closure_addr

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'attr',
                'getter_addr',
                'closure_addr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"attr={self.attr!r}, "
                f"getter_addr={self.getter_addr!r}, "
                f"closure_addr={self.closure_addr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='504dcb319393624055b6892d96ccba80f405feb0',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('index', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadLocal'),
        ('paal.hir.ir.ops', 'MaterializeLocal'),
        ('paal.hir.ir.ops', 'StoreLocal'),
        ('paal.hir.ir.ops', 'SwapLocal'),
        ('paal.hir.ir.ops', 'UnpackItem'),
    ),
)
def _process_dataclass__504dcb319393624055b6892d96ccba80f405feb0():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            index,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.index = index

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'index',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"index={self.index!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2fbf67d7e430f98aef8a2758a69e4cf49ea6bccb',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True, None"
            ", False, None), 'instance', 'missing', False), (('kind', True, True, None, True, True, None, False, None),"
            " 'instance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), 'instance', 'v"
            "alue', False), (('cls', True, True, None, True, True, None, False, None), 'instance', 'value', False)), Fa"
            "lse), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadMember'),
    ),
)
def _process_dataclass__2fbf67d7e430f98aef8a2758a69e4cf49ea6bccb():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__attr__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__cls__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            offset,
            kind,
            attr=__paal_dataclass__init__default__attr__,
            cls=__paal_dataclass__init__default__cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset
            self.kind = kind
            self.attr = attr
            self.cls = cls

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'offset',
                'kind',
                'attr',
                'cls',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"offset={self.offset!r}, "
                f"kind={self.kind!r}, "
                f"attr={self.attr!r}, "
                f"cls={self.cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e58c1593dab9f5e1c2b96e5b25a9c93aa617f4f8',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('depth', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('non_null', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, "
            "False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadStack'),
    ),
)
def _process_dataclass__e58c1593dab9f5e1c2b96e5b25a9c93aa617f4f8():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__non_null__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            depth,
            non_null=__paal_dataclass__init__default__non_null__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.depth = depth
            self.non_null = non_null

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'depth',
                'non_null',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"depth={self.depth!r}, "
                f"non_null={self.non_null!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f3d26cc3c879ff3e36eba5f3ecf598227a61d698',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('index', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('borrowed', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, "
            "False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadTupleItem'),
        ('paal.hir.ir.ops', 'TupleItem'),
    ),
)
def _process_dataclass__f3d26cc3c879ff3e36eba5f3ecf598227a61d698():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__borrowed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            index,
            borrowed=__paal_dataclass__init__default__borrowed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.index = index
            self.borrowed = borrowed

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'index',
                'borrowed',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"index={self.index!r}, "
                f"borrowed={self.borrowed!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2a423e1212565db3b337e0972637bd6cd76b2a20',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('qualname', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadTypeName'),
    ),
)
def _process_dataclass__2a423e1212565db3b337e0972637bd6cd76b2a20():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__qualname__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            qualname=__paal_dataclass__init__default__qualname__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.qualname = qualname

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'qualname',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"qualname={self.qualname!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a0b19aad32f64136a36ffc6cc2f8de7bbee663d1',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('func', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False)), False), ((False,), (), ('none', False), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'MakeBoundMethod'),
    ),
)
def _process_dataclass__a0b19aad32f64136a36ffc6cc2f8de7bbee663d1():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            func,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.func = func

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'func',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"func={self.func!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='136a59911db27aee278491629cfd4bd76cbf2859',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('shim', True, True, None, True, True, None, False, None), "
            "'instance', 'missing', False), (('gives_up', True, True, None, True, True, None, False, None), 'instance',"
            " 'value', False), (('observed', True, True, None, True, True, None, False, None), 'instance', 'value', Fal"
            "se)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'MakeContainer'),
    ),
)
def _process_dataclass__136a59911db27aee278491629cfd4bd76cbf2859():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__gives_up__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            shim,
            gives_up=__paal_dataclass__init__default__gives_up__,
            observed=__paal_dataclass__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.shim = shim
            self.gives_up = gives_up
            self.observed = observed

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'shim',
                'gives_up',
                'observed',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"shim={self.shim!r}, "
                f"gives_up={self.gives_up!r}, "
                f"observed={self.observed!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='244157c90e326faa41e674c4f14b03025071a803',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('func', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('state_addr', True, True, None, True, True, None, False, None"
            "), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, F"
            "alse), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'MakeGen1'),
    ),
)
def _process_dataclass__244157c90e326faa41e674c4f14b03025071a803():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__func__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__state_addr__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            func=__paal_dataclass__init__default__func__,
            state_addr=__paal_dataclass__init__default__state_addr__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.func = func
            self.state_addr = state_addr

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'func',
                'state_addr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"func={self.func!r}, "
                f"state_addr={self.state_addr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c19ba49c5203851aa522ddfc6cb186e7eedc0edd',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('mode', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('negate', True, True, None, True, True, None, False, None), '"
            "instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False"
            "), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'PolyEq'),
    ),
)
def _process_dataclass__c19ba49c5203851aa522ddfc6cb186e7eedc0edd():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__mode__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__negate__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            mode=__paal_dataclass__init__default__mode__,
            negate=__paal_dataclass__init__default__negate__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.mode = mode
            self.negate = negate

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'mode',
                'negate',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"mode={self.mode!r}, "
                f"negate={self.negate!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ac87e2f9c0f383948ff5890d1d9ba4a0d147b949',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('global_name', True, True, None, True, True,"
            " None, False, None), 'instance', 'missing', False), (('globals', True, True, None, True, True, None, False"
            ", None), 'instance', 'missing', False), (('builtins', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'missing', False), (('own', True, True, None, True, True, None, False, None), 'instance', 'value"
            "', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), "
            "(False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ReadGlobal'),
    ),
)
def _process_dataclass__ac87e2f9c0f383948ff5890d1d9ba4a0d147b949():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__own__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            global_name,
            globals,
            builtins,
            own=__paal_dataclass__init__default__own__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.global_name = global_name
            self.globals = globals
            self.builtins = builtins
            self.own = own

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'global_name',
                'globals',
                'builtins',
                'own',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"global_name={self.global_name!r}, "
                f"globals={self.globals!r}, "
                f"builtins={self.builtins!r}, "
                f"own={self.own!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='520e9bb59d1061822574f794a9d2675fe3fe3799',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('at', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, None),"
            " 'instance', 'value', False), (('quiet', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,"
            "), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Release'),
    ),
)
def _process_dataclass__520e9bb59d1061822574f794a9d2675fe3fe3799():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__quiet__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            at,
            observed=__paal_dataclass__init__default__observed__,
            quiet=__paal_dataclass__init__default__quiet__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.at = at
            self.observed = observed
            self.quiet = quiet

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'at',
                'observed',
                'quiet',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"at={self.at!r}, "
                f"observed={self.observed!r}, "
                f"quiet={self.quiet!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4977e94c7eeebcc9f2b1434ed951fbd7472b7100',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('depth', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, "
            "False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Resumed'),
    ),
)
def _process_dataclass__4977e94c7eeebcc9f2b1434ed951fbd7472b7100():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__observed__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            depth,
            observed=__paal_dataclass__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.depth = depth
            self.observed = observed

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'depth',
                'observed',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"depth={self.depth!r}, "
                f"observed={self.observed!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c52203e67d3e2965b36e56155c7f91c71740e5ad',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('key_type', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'SetAdd'),
        ('paal.hir.ir.ops', 'SetDiscard'),
    ),
)
def _process_dataclass__c52203e67d3e2965b36e56155c7f91c71740e5ad():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__key_type__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            key_type=__paal_dataclass__init__default__key_type__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.key_type = key_type

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'key_type',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"key_type={self.key_type!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3b4cb01b64258f3eafcfb407b123fc49e450830f',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('oparg', True, True, None, True, True, None,"
            " False, None), 'instance', 'value', False), (('owned', True, True, None, True, True, None, False, None), '"
            "instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False"
            "), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'SetFuncAttr'),
    ),
)
def _process_dataclass__3b4cb01b64258f3eafcfb407b123fc49e450830f():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__oparg__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__owned__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            oparg=__paal_dataclass__init__default__oparg__,
            owned=__paal_dataclass__init__default__owned__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.oparg = oparg
            self.owned = owned

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'oparg',
                'owned',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"oparg={self.oparg!r}, "
                f"owned={self.owned!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a63169b66a8c8f8537977f31a7f23cb6ad352322',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('fmt', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'value', False), (('val_fits', True, True, None, True, True, None, False, None), "
            "'instance', 'value', False), (('check_type', True, True, None, True, True, None, False, None), 'instance',"
            " 'value', False), (('cache_slot', True, True, None, True, True, None, False, None), 'instance', 'value', F"
            "alse), (('field_off', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('ow"
            "ner_cls', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,"
            "), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StoreArrayInt'),
    ),
)
def _process_dataclass__a63169b66a8c8f8537977f31a7f23cb6ad352322():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__cache_slot__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__check_type__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__field_off__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__fmt__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__owner_cls__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__val_fits__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            fmt=__paal_dataclass__init__default__fmt__,
            val_fits=__paal_dataclass__init__default__val_fits__,
            check_type=__paal_dataclass__init__default__check_type__,
            cache_slot=__paal_dataclass__init__default__cache_slot__,
            field_off=__paal_dataclass__init__default__field_off__,
            owner_cls=__paal_dataclass__init__default__owner_cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.fmt = fmt
            self.val_fits = val_fits
            self.check_type = check_type
            self.cache_slot = cache_slot
            self.field_off = field_off
            self.owner_cls = owner_cls

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'fmt',
                'val_fits',
                'check_type',
                'cache_slot',
                'field_off',
                'owner_cls',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"fmt={self.fmt!r}, "
                f"val_fits={self.val_fits!r}, "
                f"check_type={self.check_type!r}, "
                f"cache_slot={self.cache_slot!r}, "
                f"field_off={self.field_off!r}, "
                f"owner_cls={self.owner_cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='96cc6c851a81520e9126a07d4630e6076caee0d0',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('owned', True, True, None, True, True, None,"
            " False, None), 'instance', 'value', False), (('key_type', True, True, None, True, True, None, False, None)"
            ", 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, Fa"
            "lse), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StoreDictItem'),
    ),
)
def _process_dataclass__96cc6c851a81520e9126a07d4630e6076caee0d0():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__key_type__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__owned__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            owned=__paal_dataclass__init__default__owned__,
            key_type=__paal_dataclass__init__default__key_type__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.owned = owned
            self.key_type = key_type

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'owned',
                'key_type',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"owned={self.owned!r}, "
                f"key_type={self.key_type!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f2974d05031240b1898d536ae2ba79c2b0106153',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, None,"
            " False, None), 'instance', 'missing', False), (('version', True, True, None, True, True, None, False, None"
            "), 'instance', 'missing', False), (('offset', True, True, None, True, True, None, False, None), 'instance'"
            ", 'missing', False), (('attr', True, True, None, True, True, None, False, None), 'instance', 'value', Fals"
            "e), (('cls', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('slot', True"
            ", True, None, True, True, None, False, None), 'instance', 'value', False), (('keeps', True, True, None, Tr"
            "ue, True, None, False, None), 'instance', 'value', False), (('fresh', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('owned', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'value', False), (('consumed', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,"
            "), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StoreField'),
    ),
)
def _process_dataclass__f2974d05031240b1898d536ae2ba79c2b0106153():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__attr__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__cls__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__consumed__ = __paal_dataclass__spec__.fields[21].default
        __paal_dataclass__init__default__fresh__ = __paal_dataclass__spec__.fields[19].default
        __paal_dataclass__init__default__keeps__ = __paal_dataclass__spec__.fields[18].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__owned__ = __paal_dataclass__spec__.fields[20].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__slot__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            instr,
            version,
            offset,
            attr=__paal_dataclass__init__default__attr__,
            cls=__paal_dataclass__init__default__cls__,
            slot=__paal_dataclass__init__default__slot__,
            keeps=__paal_dataclass__init__default__keeps__,
            fresh=__paal_dataclass__init__default__fresh__,
            owned=__paal_dataclass__init__default__owned__,
            consumed=__paal_dataclass__init__default__consumed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.version = version
            self.offset = offset
            self.attr = attr
            self.cls = cls
            self.slot = slot
            self.keeps = keeps
            self.fresh = fresh
            self.owned = owned
            self.consumed = consumed

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'instr',
                'version',
                'offset',
                'attr',
                'cls',
                'slot',
                'keeps',
                'fresh',
                'owned',
                'consumed',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"instr={self.instr!r}, "
                f"version={self.version!r}, "
                f"offset={self.offset!r}, "
                f"attr={self.attr!r}, "
                f"cls={self.cls!r}, "
                f"slot={self.slot!r}, "
                f"keeps={self.keeps!r}, "
                f"fresh={self.fresh!r}, "
                f"owned={self.owned!r}, "
                f"consumed={self.consumed!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2e252dcc35b7e47034b4953a70d04ce8c1ba9f90',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True, None"
            ", False, None), 'instance', 'missing', False), (('kind', True, True, None, True, True, None, False, None),"
            " 'instance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), 'instance', 'v"
            "alue', False), (('checked', True, True, None, True, True, None, False, None), 'instance', 'value', False),"
            " (('cls', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('via_object_set"
            "attr', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), "
            "(), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StoreMember'),
    ),
)
def _process_dataclass__2e252dcc35b7e47034b4953a70d04ce8c1ba9f90():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__attr__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__checked__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__cls__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__via_object_setattr__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            offset,
            kind,
            attr=__paal_dataclass__init__default__attr__,
            checked=__paal_dataclass__init__default__checked__,
            cls=__paal_dataclass__init__default__cls__,
            via_object_setattr=__paal_dataclass__init__default__via_object_setattr__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset
            self.kind = kind
            self.attr = attr
            self.checked = checked
            self.cls = cls
            self.via_object_setattr = via_object_setattr

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'offset',
                'kind',
                'attr',
                'checked',
                'cls',
                'via_object_setattr',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"offset={self.offset!r}, "
                f"kind={self.kind!r}, "
                f"attr={self.attr!r}, "
                f"checked={self.checked!r}, "
                f"cls={self.cls!r}, "
                f"via_object_setattr={self.via_object_setattr!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7f63ff8c58691ee6af19f768761135316eabeb25',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('size', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('exact', True, True, None, True, True, None, False, None), "
            "'instance', 'value', False), (('non_neg', True, True, None, True, True, None, False, None), 'instance', 'v"
            "alue', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False"
            ",), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StructCheckOffset'),
    ),
)
def _process_dataclass__7f63ff8c58691ee6af19f768761135316eabeb25():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__exact__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__non_neg__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            size,
            exact=__paal_dataclass__init__default__exact__,
            non_neg=__paal_dataclass__init__default__non_neg__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.size = size
            self.exact = exact
            self.non_neg = non_neg

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'size',
                'exact',
                'non_neg',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"size={self.size!r}, "
                f"exact={self.exact!r}, "
                f"non_neg={self.non_neg!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e01c26faa8359594c71cd33fe647e95a309af2bb',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('plan', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('checked_mask', True, True, None, True, True, None, False, "
            "None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StructPack'),
    ),
)
def _process_dataclass__e01c26faa8359594c71cd33fe647e95a309af2bb():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__checked_mask__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            plan,
            checked_mask=__paal_dataclass__init__default__checked_mask__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.plan = plan
            self.checked_mask = checked_mask

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'plan',
                'checked_mask',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"plan={self.plan!r}, "
                f"checked_mask={self.checked_mask!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='919c5ffde6cefe232d3416c4ee3df55e669716fc',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('plan', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('checked_mask', True, True, None, True, True, None, False, "
            "None), 'instance', 'value', False), (('non_neg', True, True, None, True, True, None, False, None), 'instan"
            "ce', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (),"
            " (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StructPackInto'),
    ),
)
def _process_dataclass__919c5ffde6cefe232d3416c4ee3df55e669716fc():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__checked_mask__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__non_neg__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            plan,
            checked_mask=__paal_dataclass__init__default__checked_mask__,
            non_neg=__paal_dataclass__init__default__non_neg__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.plan = plan
            self.checked_mask = checked_mask
            self.non_neg = non_neg

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'plan',
                'checked_mask',
                'non_neg',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"plan={self.plan!r}, "
                f"checked_mask={self.checked_mask!r}, "
                f"non_neg={self.non_neg!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='aaefa9c587d8dcc50436517c5e14f618a1b2e9bf',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('total_size', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', False), (('offset', True, True, None, True, True, None, False, "
            "None), 'instance', 'missing', False), (('kind', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'missing', False), (('big_endian', True, True, None, True, True, None, False, None), 'instance', 'valu"
            "e', False), (('exact', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('n"
            "on_neg', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,)"
            ", (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StructUnpackByteArray'),
    ),
)
def _process_dataclass__aaefa9c587d8dcc50436517c5e14f618a1b2e9bf():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__big_endian__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__exact__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__default__non_neg__ = __paal_dataclass__spec__.fields[17].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            total_size,
            offset,
            kind,
            big_endian=__paal_dataclass__init__default__big_endian__,
            exact=__paal_dataclass__init__default__exact__,
            non_neg=__paal_dataclass__init__default__non_neg__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.total_size = total_size
            self.offset = offset
            self.kind = kind
            self.big_endian = big_endian
            self.exact = exact
            self.non_neg = non_neg

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'total_size',
                'offset',
                'kind',
                'big_endian',
                'exact',
                'non_neg',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"total_size={self.total_size!r}, "
                f"offset={self.offset!r}, "
                f"kind={self.kind!r}, "
                f"big_endian={self.big_endian!r}, "
                f"exact={self.exact!r}, "
                f"non_neg={self.non_neg!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6fda829b976cc829ae3ecf099d04244823ca82ba',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True, None"
            ", False, None), 'instance', 'missing', False), (('kind', True, True, None, True, True, None, False, None),"
            " 'instance', 'missing', False), (('big_endian', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), "
            "(False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StructUnpackBytes'),
    ),
)
def _process_dataclass__6fda829b976cc829ae3ecf099d04244823ca82ba():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__big_endian__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            offset,
            kind,
            big_endian=__paal_dataclass__init__default__big_endian__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset
            self.kind = kind
            self.big_endian = big_endian

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'offset',
                'kind',
                'big_endian',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"offset={self.offset!r}, "
                f"kind={self.kind!r}, "
                f"big_endian={self.big_endian!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0bf503dcdb350bdea80572b979bfd5f839bcc9f5',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('op', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'missing', False), (('left_n', True, True, None, True, True, None, False, None), '"
            "instance', 'value', False), (('right_n', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,"
            "), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'TupleCompare'),
    ),
)
def _process_dataclass__0bf503dcdb350bdea80572b979bfd5f839bcc9f5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__left_n__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__right_n__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            op,
            left_n=__paal_dataclass__init__default__left_n__,
            right_n=__paal_dataclass__init__default__right_n__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.op = op
            self.left_n = left_n
            self.right_n = right_n

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'op',
                'left_n',
                'right_n',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"op={self.op!r}, "
                f"left_n={self.left_n!r}, "
                f"right_n={self.right_n!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a9e3de8b03bde8516039d7b295a6318fd8038797',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('kinds', True, True, None, True, True, None,"
            " False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'TupleSplice'),
    ),
)
def _process_dataclass__a9e3de8b03bde8516039d7b295a6318fd8038797():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__kinds__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            kinds=__paal_dataclass__init__default__kinds__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kinds = kinds

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'kinds',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"kinds={self.kinds!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d9ada87299d1022a3f1a09425bfa2b836ea2cc6f',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('maybe_null', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), "
            "((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'UnboxFloat'),
        ('paal.hir.ir.ops', 'UnboxInt'),
    ),
)
def _process_dataclass__d9ada87299d1022a3f1a09425bfa2b836ea2cc6f():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__maybe_null__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            maybe_null=__paal_dataclass__init__default__maybe_null__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.maybe_null = maybe_null

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'maybe_null',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"maybe_null={self.maybe_null!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b4b854b1e14192d8a69e9d570bf802db0b662537',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('cls', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), ()"
            ", False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'UnboxIntIndex'),
    ),
)
def _process_dataclass__b4b854b1e14192d8a69e9d570bf802db0b662537():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__cls__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            cls=__paal_dataclass__init__default__cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cls = cls

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'cls',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"cls={self.cls!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b01296a132da4ee5f34962ead9915e3c57e7a660',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('obj_owned', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ("
            "(), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualBoundMethod'),
    ),
)
def _process_dataclass__b01296a132da4ee5f34962ead9915e3c57e7a660():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__obj_owned__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            obj_owned=__paal_dataclass__init__default__obj_owned__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.obj_owned = obj_owned

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'obj_owned',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"obj_owned={self.obj_owned!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1f93cca2e197b14b9e2d3370be675097f1b06e3a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('nullable', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualDict'),
        ('paal.hir.ir.ops', 'VirtualList'),
    ),
)
def _process_dataclass__1f93cca2e197b14b9e2d3370be675097f1b06e3a():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__nullable__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            nullable=__paal_dataclass__init__default__nullable__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.nullable = nullable

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'nullable',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"nullable={self.nullable!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f79529068e4c1e27f52a8d7ccb16d158b1df883a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('mode', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('frozen', True, True, None, True, True, None, False, None), '"
            "instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False"
            "), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualDictIter'),
    ),
)
def _process_dataclass__f79529068e4c1e27f52a8d7ccb16d158b1df883a():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__frozen__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__mode__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            mode=__paal_dataclass__init__default__mode__,
            frozen=__paal_dataclass__init__default__frozen__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.mode = mode
            self.frozen = frozen

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'mode',
                'frozen',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"mode={self.mode!r}, "
                f"frozen={self.frozen!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fc398423121e05d7cb00dd388c0a583bf5f8e1e0',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('ctor', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('alloc_stores', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'value', False), (('owned_mask', True, True, None, True, True, None, False, None), 'insta"
            "nce', 'value', False), (('nullable', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False)), False), ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), ("
            "False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualRecord'),
    ),
)
def _process_dataclass__fc398423121e05d7cb00dd388c0a583bf5f8e1e0():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__alloc_stores__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__ctor__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__nullable__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__owned_mask__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            ctor=__paal_dataclass__init__default__ctor__,
            alloc_stores=__paal_dataclass__init__default__alloc_stores__,
            owned_mask=__paal_dataclass__init__default__owned_mask__,
            nullable=__paal_dataclass__init__default__nullable__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.ctor = ctor
            self.alloc_stores = alloc_stores
            self.owned_mask = owned_mask
            self.nullable = nullable

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'ctor',
                'alloc_stores',
                'owned_mask',
                'nullable',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"ctor={self.ctor!r}, "
                f"alloc_stores={self.alloc_stores!r}, "
                f"owned_mask={self.owned_mask!r}, "
                f"nullable={self.nullable!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3fe9a8cd581852433eac79ef44776af736e5a374',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('reverse', True, True, None, True, True, None, False, None), "
            "'instance', 'value', False), (('sliced', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('none_mask', True, True, None, True, True, None, False, None), 'instance', 'value', False)"
            ", (('unboxed_int', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False),"
            " ((False,), (), ('none', False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualSeqIter'),
    ),
)
def _process_dataclass__3fe9a8cd581852433eac79ef44776af736e5a374():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__kind__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__none_mask__ = __paal_dataclass__spec__.fields[15].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__reverse__ = __paal_dataclass__spec__.fields[13].default
        __paal_dataclass__init__default__sliced__ = __paal_dataclass__spec__.fields[14].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__default__unboxed_int__ = __paal_dataclass__spec__.fields[16].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            kind=__paal_dataclass__init__default__kind__,
            reverse=__paal_dataclass__init__default__reverse__,
            sliced=__paal_dataclass__init__default__sliced__,
            none_mask=__paal_dataclass__init__default__none_mask__,
            unboxed_int=__paal_dataclass__init__default__unboxed_int__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind
            self.reverse = reverse
            self.sliced = sliced
            self.none_mask = none_mask
            self.unboxed_int = unboxed_int

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'kind',
                'reverse',
                'sliced',
                'none_mask',
                'unboxed_int',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"kind={self.kind!r}, "
                f"reverse={self.reverse!r}, "
                f"sliced={self.sliced!r}, "
                f"none_mask={self.none_mask!r}, "
                f"unboxed_int={self.unboxed_int!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='94bc1d03bac9cae178808a9250a6e4c3db4c8d29',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('frozen', True, True, None, True, True, None"
            ", False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualSetIter'),
    ),
)
def _process_dataclass__94bc1d03bac9cae178808a9250a6e4c3db4c8d29():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__frozen__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            frozen=__paal_dataclass__init__default__frozen__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.frozen = frozen

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'frozen',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"frozen={self.frozen!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8359b2c8bd2419474eb1354671ce7a4e0c1a6bc8',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, True"
            ", True, None, False, None), 'instance', 'factory', False), (('state', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('ARG_REPS', True, True, None, True, False, None, False, None)"
            ", 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class_var'"
            ", 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value', Fal"
            "se), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('SCRA"
            "TCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', True, Tr"
            "ue, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None, Tru"
            "e, False, None, False, None), 'class_var', 'value', False), (('reverse', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', False)), False), ((False,), (), ('none', False), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualTupleIter'),
    ),
)
def _process_dataclass__8359b2c8bd2419474eb1354671ce7a4e0c1a6bc8():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__reverse__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__state__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__args__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            args=__paal_dataclass__HAS_DEFAULT_FACTORY__,
            state=__paal_dataclass__init__default__state__,
            reverse=__paal_dataclass__init__default__reverse__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __paal_dataclass__init__factory__args__() if args is __paal_dataclass__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.reverse = reverse

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'args',
                'state',
                'reverse',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"args={self.args!r}, "
                f"state={self.state!r}, "
                f"reverse={self.reverse!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d209368cb58d18fe81e85349a7e02eca3d435743',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, True, 'auto', False, False, False"
            ", False, False), ((('func', True, True, None, True, False, None, False, None), 'instance', 'missing', Fals"
            "e), (('instr', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('locals"
            "', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('stack', True, True"
            ", None, True, False, None, False, None), 'instance', 'missing', False), (('resumed', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'missing', False), (('done', True, True, None, True, False, None"
            ", False, None), 'instance', 'value', False), (('window', True, True, None, True, False, 'i32', False, None"
            "), 'instance', 'value', False), (('quiet', True, True, None, True, False, None, False, None), 'instance', "
            "'value', False), (('parent', True, True, None, True, False, None, False, None), 'instance', 'value', False"
            "), (('next_offset', True, True, None, True, False, 'i32', False, None), 'instance', 'value', False), (('pu"
            "sh_null', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('ctor_inst', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False), (('discard_result', True, T"
            "rue, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', F"
            "alse), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.states', 'CalleeFrame'),
    ),
)
def _process_dataclass__d209368cb58d18fe81e85349a7e02eca3d435743():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__ctor_inst__ = __paal_dataclass__spec__.fields[11].default
        __paal_dataclass__init__default__discard_result__ = __paal_dataclass__spec__.fields[12].default
        __paal_dataclass__init__default__done__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__next_offset__ = __paal_dataclass__spec__.fields[9].default
        __paal_dataclass__init__default__parent__ = __paal_dataclass__spec__.fields[8].default
        __paal_dataclass__init__default__push_null__ = __paal_dataclass__spec__.fields[10].default
        __paal_dataclass__init__default__quiet__ = __paal_dataclass__spec__.fields[7].default
        __paal_dataclass__init__default__window__ = __paal_dataclass__spec__.fields[6].default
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
                    self.instr == other.instr and
                    self.locals == other.locals and
                    self.stack == other.stack and
                    self.resumed == other.resumed and
                    self.done == other.done and
                    self.window == other.window and
                    self.quiet == other.quiet and
                    self.parent == other.parent and
                    self.next_offset == other.next_offset and
                    self.push_null == other.push_null and
                    self.ctor_inst == other.ctor_inst and
                    self.discard_result == other.discard_result
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('func', 'instr', 'locals', 'stack', 'resumed', 'done', 'window', 'quiet', 'parent', 'next_offset', 'push_null', 'ctor_inst', 'discard_result'))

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
                self.instr,
                self.locals,
                self.stack,
                self.resumed,
                self.done,
                self.window,
                self.quiet,
                self.parent,
                self.next_offset,
                self.push_null,
                self.ctor_inst,
                self.discard_result,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func,
            instr,
            locals,
            stack,
            resumed,
            done=__paal_dataclass__init__default__done__,
            window=__paal_dataclass__init__default__window__,
            quiet=__paal_dataclass__init__default__quiet__,
            parent=__paal_dataclass__init__default__parent__,
            next_offset=__paal_dataclass__init__default__next_offset__,
            push_null=__paal_dataclass__init__default__push_null__,
            ctor_inst=__paal_dataclass__init__default__ctor_inst__,
            discard_result=__paal_dataclass__init__default__discard_result__,
        ):
            __paal_dataclass__object_setattr__(self, 'func', func)
            __paal_dataclass__object_setattr__(self, 'instr', instr)
            __paal_dataclass__object_setattr__(self, 'locals', locals)
            __paal_dataclass__object_setattr__(self, 'stack', stack)
            __paal_dataclass__object_setattr__(self, 'resumed', resumed)
            __paal_dataclass__object_setattr__(self, 'done', done)
            __paal_dataclass__object_setattr__(self, 'window', window)
            __paal_dataclass__object_setattr__(self, 'quiet', quiet)
            __paal_dataclass__object_setattr__(self, 'parent', parent)
            __paal_dataclass__object_setattr__(self, 'next_offset', next_offset)
            __paal_dataclass__object_setattr__(self, 'push_null', push_null)
            __paal_dataclass__object_setattr__(self, 'ctor_inst', ctor_inst)
            __paal_dataclass__object_setattr__(self, 'discard_result', discard_result)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'func',
                'instr',
                'locals',
                'stack',
                'resumed',
                'done',
                'window',
                'quiet',
                'parent',
                'next_offset',
                'push_null',
                'ctor_inst',
                'discard_result',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"func={self.func!r}, "
                f"instr={self.instr!r}, "
                f"locals={self.locals!r}, "
                f"stack={self.stack!r}, "
                f"resumed={self.resumed!r}, "
                f"done={self.done!r}, "
                f"window={self.window!r}, "
                f"quiet={self.quiet!r}, "
                f"parent={self.parent!r}, "
                f"next_offset={self.next_offset!r}, "
                f"push_null={self.push_null!r}, "
                f"ctor_inst={self.ctor_inst!r}, "
                f"discard_result={self.discard_result!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='db5b750b65000becf5e799ff99090d8a3dbb7fb1',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, True, None, False, False, False, "
            "False, False), ((('instr', True, True, None, True, False, None, False, None), 'instance', 'missing', False"
            "), (('stack', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('pending',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False), (('live', True, True, Non"
            "e, True, False, None, False, None), 'instance', 'value', False), (('drops', True, True, None, True, False,"
            " None, False, None), 'instance', 'value', False), (('callee', True, True, None, True, False, None, False, "
            "None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (False, False), ((), (), False"
            ", False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.states', 'FrameState'),
    ),
)
def _process_dataclass__db5b750b65000becf5e799ff99090d8a3dbb7fb1():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__callee__ = __paal_dataclass__spec__.fields[5].default
        __paal_dataclass__init__default__drops__ = __paal_dataclass__spec__.fields[4].default
        __paal_dataclass__init__default__live__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__pending__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__stack__ = __paal_dataclass__spec__.fields[1].default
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
                    self.instr == other.instr and
                    self.stack == other.stack and
                    self.pending == other.pending and
                    self.live == other.live and
                    self.drops == other.drops and
                    self.callee == other.callee
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('instr', 'stack', 'pending', 'live', 'drops', 'callee'))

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
                self.instr,
                self.stack,
                self.pending,
                self.live,
                self.drops,
                self.callee,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            instr,
            stack=__paal_dataclass__init__default__stack__,
            pending=__paal_dataclass__init__default__pending__,
            live=__paal_dataclass__init__default__live__,
            drops=__paal_dataclass__init__default__drops__,
            callee=__paal_dataclass__init__default__callee__,
        ):
            __paal_dataclass__object_setattr__(self, 'instr', instr)
            __paal_dataclass__object_setattr__(self, 'stack', stack)
            __paal_dataclass__object_setattr__(self, 'pending', pending)
            __paal_dataclass__object_setattr__(self, 'live', live)
            __paal_dataclass__object_setattr__(self, 'drops', drops)
            __paal_dataclass__object_setattr__(self, 'callee', callee)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'instr',
                'stack',
                'pending',
                'live',
                'drops',
                'callee',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"instr={self.instr!r}, "
                f"stack={self.stack!r}, "
                f"pending={self.pending!r}, "
                f"live={self.live!r}, "
                f"drops={self.drops!r}, "
                f"callee={self.callee!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f7a110db372663ab89af99f139a92ec0c5b267b6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, True, 'auto', False, False, False"
            ", False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('owned', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('local',"
            " True, True, None, True, False, None, False, None), 'instance', 'value', False), (('dup', True, True, None"
            ", True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add', False), (F"
            "alse, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.states', 'StackEntry'),
    ),
)
def _process_dataclass__f7a110db372663ab89af99f139a92ec0c5b267b6():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__dup__ = __paal_dataclass__spec__.fields[3].default
        __paal_dataclass__init__default__local__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__owned__ = __paal_dataclass__spec__.fields[1].default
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
                    self.owned == other.owned and
                    self.local == other.local and
                    self.dup == other.dup
                )
            return NotImplemented

        __paal_dataclass__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __paal_dataclass__frozen_field_names__ = frozenset(('value', 'owned', 'local', 'dup'))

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
                self.owned,
                self.local,
                self.dup,
            ))

        __paal_dataclass__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            owned=__paal_dataclass__init__default__owned__,
            local=__paal_dataclass__init__default__local__,
            dup=__paal_dataclass__init__default__dup__,
        ):
            __paal_dataclass__object_setattr__(self, 'value', value)
            __paal_dataclass__object_setattr__(self, 'owned', owned)
            __paal_dataclass__object_setattr__(self, 'local', local)
            __paal_dataclass__object_setattr__(self, 'dup', dup)

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'value',
                'owned',
                'local',
                'dup',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"value={self.value!r}, "
                f"owned={self.owned!r}, "
                f"local={self.local!r}, "
                f"dup={self.dup!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4a6e150ea3c4fea5e8ad41d6d5ba825070a00ed5',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, None, False, False, False,"
            " False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True, "
            "True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('incoming', True, True, None, "
            "True, True, None, False, None), 'instance', 'factory', False)), False), ((False,), (), ('none', False), (F"
            "alse, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.values', 'Phi'),
    ),
)
def _process_dataclass__4a6e150ea3c4fea5e8ad41d6d5ba825070a00ed5():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__init__factory__incoming__ = __paal_dataclass__spec__.fields[3].default_factory
        __paal_dataclass__HAS_DEFAULT_FACTORY__ = __paal_dataclass__globals__['__paal_dataclass__HAS_DEFAULT_FACTORY__']
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
            incoming=__paal_dataclass__HAS_DEFAULT_FACTORY__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.incoming = __paal_dataclass__init__factory__incoming__() if incoming is __paal_dataclass__HAS_DEFAULT_FACTORY__ else incoming

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
                'incoming',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}, "
                f"incoming={self.incoming!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='852f2213ab849fc21157447163f1f7af5da22677',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, False, True, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False)), False), ((False,), (), ('none'"
            ", False), (False, False), ((), (), False, False), (), (False,), (False,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.values', 'Value'),
    ),
)
def _process_dataclass__852f2213ab849fc21157447163f1f7af5da22677():
    def _process_dataclass(
        __class__,
        __paal_dataclass__spec__,
        __paal_dataclass__ctx__,
        __paal_dataclass__globals__,
    ):
        __paal_dataclass__init__default__number__ = __paal_dataclass__spec__.fields[2].default
        __paal_dataclass__init__default__rep__ = __paal_dataclass__spec__.fields[0].default
        __paal_dataclass__init__default__type__ = __paal_dataclass__spec__.fields[1].default
        __paal_dataclass__recursive_repr__ = __paal_dataclass__globals__['__paal_dataclass__recursive_repr__']
        __paal_dataclass__set_cls_attr__ = __paal_dataclass__globals__['__paal_dataclass__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__paal_dataclass__init__default__rep__,
            type=__paal_dataclass__init__default__type__,
            number=__paal_dataclass__init__default__number__,
        ):
            self.rep = rep
            self.type = type
            self.number = number

        __paal_dataclass__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'rep',
                'type',
                'number',
            ),
            return_type=None,
        )

        @__paal_dataclass__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}"
                ")"
            )

        __paal_dataclass__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
