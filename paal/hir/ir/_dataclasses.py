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
    installer_sha1='8a466d44bd54d58b7af732820d11cb05b6479ec6',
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
def _process_dataclass__8a466d44bd54d58b7af732820d11cb05b6479ec6():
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
            annotation_fields=('number', 'note', 'phis', 'ops', 'term', 'preds', 'loop'),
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
    installer_sha1='56c612f407aa31b9ef83e217c13afe8732d7144c',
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
def _process_dataclass__56c612f407aa31b9ef83e217c13afe8732d7144c():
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
            annotation_fields=('cond', 'then', 'orelse'),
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
    installer_sha1='3c313af5caaf4cf2d6b6782bfba7b7544c75ebb9',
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
def _process_dataclass__3c313af5caaf4cf2d6b6782bfba7b7544c75ebb9():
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
            annotation_fields=('start', 'start_offset', 'resumes', 'handlers', 'landings'),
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
    installer_sha1='38a4c4a6a2307bc73527d8b58a73c05964592e5a',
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
def _process_dataclass__38a4c4a6a2307bc73527d8b58a73c05964592e5a():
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
            annotation_fields=('instr', 'state', 'exhausted', 'body', 'exhausted_at', 'body_at', 'kind'),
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
    installer_sha1='e9fa0d82d19c5b712eaf7bbb20765a50702b0a15',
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
def _process_dataclass__e9fa0d82d19c5b712eaf7bbb20765a50702b0a15():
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
            annotation_fields=('decoded', 'nlocalsplus', 'entry', 'argcount', 'blocks', 'next_value', 'pins', 'synth_tuples', 'observed', 'despecialized', 'never_called', 'held_back', 'spliced', '_all_blocks', '_all_phis', 'arena'),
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
    installer_sha1='abefb1cf1e977aa09bfd8d97ce2edd48741cc32f',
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
def _process_dataclass__abefb1cf1e977aa09bfd8d97ce2edd48741cc32f():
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
            annotation_fields=('target',),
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
    installer_sha1='b5c6ea085ee9619ccd20a025626bfdb38acf59e0',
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
def _process_dataclass__b5c6ea085ee9619ccd20a025626bfdb38acf59e0():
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
            annotation_fields=('state',),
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
    installer_sha1='c7bd88d18ceaae64c15885a93a43d3ed09c85eb9',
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
def _process_dataclass__c7bd88d18ceaae64c15885a93a43d3ed09c85eb9():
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
            annotation_fields=('instr', 'state'),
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
    installer_sha1='2d9b9f133cbeabb84efe7ff94931bfde2997252c',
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
def _process_dataclass__2d9b9f133cbeabb84efe7ff94931bfde2997252c():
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
            annotation_fields=('value', 'owned'),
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
    installer_sha1='c1d1b22dbd4584c95d41e818ae87b056fc8bfd11',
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
def _process_dataclass__c1d1b22dbd4584c95d41e818ae87b056fc8bfd11():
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
            annotation_fields=('instr', 'state', 'finished', 'yielded'),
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
    installer_sha1='3f728bedefdcfca0fd865375642e602038db97f5',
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
def _process_dataclass__3f728bedefdcfca0fd865375642e602038db97f5():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'addr'),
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
    installer_sha1='de714c4aed80d5ddd88de3c8e91c55921e622944',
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
def _process_dataclass__de714c4aed80d5ddd88de3c8e91c55921e622944():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'cls', 'instr', 'version'),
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
    installer_sha1='32d8e0be9e4b8ba74832af2226fc090bb4360176',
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
def _process_dataclass__32d8e0be9e4b8ba74832af2226fc090bb4360176():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'val_fits'),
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
    installer_sha1='3a510792a5002f08bc103d9b200ed9836f2fb8ef',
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
def _process_dataclass__3a510792a5002f08bc103d9b200ed9836f2fb8ef():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'typecode', 'fmt', 'lock_slot', 'check_type'),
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
    installer_sha1='7726965dc7b4c1927a167e150c78b19f70e5fa37',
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
def _process_dataclass__7726965dc7b4c1927a167e150c78b19f70e5fa37():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'owner_classes', 'specs'),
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
    installer_sha1='80eaabdf2658425c5bd90e4451d23d46014170df',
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
def _process_dataclass__80eaabdf2658425c5bd90e4451d23d46014170df():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'lo', 'count'),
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
    installer_sha1='d5698781de2cb107ccbb5a5ba0f067088c25a6ff',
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
def _process_dataclass__d5698781de2cb107ccbb5a5ba0f067088c25a6ff():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'check_type', 'cache_slot', 'field_off', 'owner_cls'),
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
    installer_sha1='7b38368b1ed361774247275ffb1d62afde9a258a',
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
def _process_dataclass__7b38368b1ed361774247275ffb1d62afde9a258a():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'fmt', 'check_type', 'cache_slot', 'field_off', 'owner_cls'),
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
    installer_sha1='ee25dbf82e767bbcc95ece4ce8daa76d9049de5a',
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
def _process_dataclass__ee25dbf82e767bbcc95ece4ce8daa76d9049de5a():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state'),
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
    installer_sha1='8fd2f93ee52486272b694b69afe418c960d7cf81',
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
def _process_dataclass__8fd2f93ee52486272b694b69afe418c960d7cf81():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'slot'),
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
    installer_sha1='5112e3ccff812a83a7a19685a45ff6d991198ab2',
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
def _process_dataclass__5112e3ccff812a83a7a19685a45ff6d991198ab2():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'deopt_on_pending'),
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
    installer_sha1='751967e7b913564159db4d742f0e743b69a11005',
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
def _process_dataclass__751967e7b913564159db4d742f0e743b69a11005():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'right'),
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
    installer_sha1='e3ef88898a77d541f4f7ccf91474d023eba2759f',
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
def _process_dataclass__e3ef88898a77d541f4f7ccf91474d023eba2759f():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'op'),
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
    installer_sha1='a8a88ceedba16971e345bae7662723d16d051b86',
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
def _process_dataclass__a8a88ceedba16971e345bae7662723d16d051b86():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'owned'),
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
    installer_sha1='46267e311d7b447b5f3f864f6367d74828e241c3',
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
def _process_dataclass__46267e311d7b447b5f3f864f6367d74828e241c3():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'none_mask'),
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
    installer_sha1='f3387d6234428e52f733da89cb079ce37f1577c0',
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
def _process_dataclass__f3387d6234428e52f733da89cb079ce37f1577c0():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'negate'),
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
    installer_sha1='1fe7f8502cc6900c2802e16c06b85cac4dcfbbe2',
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
def _process_dataclass__1fe7f8502cc6900c2802e16c06b85cac4dcfbbe2():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'big_endian', 'none_mask'),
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
    installer_sha1='02f08505ac237ae751d8bc5796b6fbc483a7aa17',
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
def _process_dataclass__02f08505ac237ae751d8bc5796b6fbc483a7aa17():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'big_endian'),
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
    installer_sha1='1e6bb6fa6015c2e754691ea10f4b7d3608e9038f',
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
def _process_dataclass__1e6bb6fa6015c2e754691ea10f4b7d3608e9038f():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'observed', 'kw', 'vectorcall'),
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
    installer_sha1='d99c8c59774cf571be9d9216518a06e037125eba',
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
def _process_dataclass__d99c8c59774cf571be9d9216518a06e037125eba():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'observed', 'kw', 'vectorcall', 'window_size', 'state_addr', 'ctor', 'unboxed_sig'),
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
    installer_sha1='184680a75b83590b423666e1e4afdc9fa3275a6f',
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
def _process_dataclass__184680a75b83590b423666e1e4afdc9fa3275a6f():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'observed', 'kw', 'vectorcall', 'kind', 'func_addr', 'sure'),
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
    installer_sha1='cec08ca0d53542fa7b2c39152db39f38b87f642e',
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
def _process_dataclass__cec08ca0d53542fa7b2c39152db39f38b87f642e():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'observed', 'kw', 'vectorcall', 'method', 'target', 'pure', 'mutates', 'll_helper', 'arg_guards', 'bound_descr', 'bound_ml'),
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
    installer_sha1='2dc4393e577b08d61819e1d5abba409086dba0cb',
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
def _process_dataclass__2dc4393e577b08d61819e1d5abba409086dba0cb():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'observed', 'kw', 'vectorcall', 'virtual', 'bound'),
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
    installer_sha1='90e4f10362ab3a64d9585cdad4e01a3ffdfcac0d',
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
def _process_dataclass__90e4f10362ab3a64d9585cdad4e01a3ffdfcac0d():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'func_addr', 'state_addr', 'observed'),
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
    installer_sha1='d2a96afb14f0ef104cd41fc3421d9a642fcec36d',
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
def _process_dataclass__d2a96afb14f0ef104cd41fc3421d9a642fcec36d():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'observed', 'kw', 'vectorcall', 'code_addr', 'state_addr', 'exact', 'has_self', 'is_function', 'self_known', 'is_generator', 'await_coro', 'unboxed_sig'),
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
    installer_sha1='a69d3409f4cf8fc489eb18de0d77f941750a096a',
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
def _process_dataclass__a69d3409f4cf8fc489eb18de0d77f941750a096a():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'observed', 'kw', 'vectorcall', 'wrapper', 'key_cls'),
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
    installer_sha1='600cb8f073905c7e0e3943882c9493cfe1f75094',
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
def _process_dataclass__600cb8f073905c7e0e3943882c9493cfe1f75094():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'owned', 'window_size', 'observed'),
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
    installer_sha1='ad6fb45fac17cc4bb6c9bfcfc065c0b0439c9723',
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
def _process_dataclass__ad6fb45fac17cc4bb6c9bfcfc065c0b0439c9723():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'observed', 'kw', 'vectorcall', 'ctor', 'cell', 'pure'),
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
    installer_sha1='de6f393307921c7b3ce337f38d8cc1a8af0e22bc',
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
def _process_dataclass__de6f393307921c7b3ce337f38d8cc1a8af0e22bc():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr'),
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
    installer_sha1='63d6d71589104b5fc2ff97561fe78b3f9df7281c',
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
def _process_dataclass__63d6d71589104b5fc2ff97561fe78b3f9df7281c():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'op', 'as_bool', 'gives_up', 'observed', 'identity_side'),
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
    installer_sha1='6a300f4ba68d9a6c1ea2949a26fb963606825926',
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
def _process_dataclass__6a300f4ba68d9a6c1ea2949a26fb963606825926():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'obj'),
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
    installer_sha1='2f28fb83c9419d3018fda6068eeefe550aefa4d7',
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
def _process_dataclass__2f28fb83c9419d3018fda6068eeefe550aefa4d7():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'value'),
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
    installer_sha1='6c7c3b45881277354d2ebebd4631a646cebb2bc1',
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
def _process_dataclass__6c7c3b45881277354d2ebebd4631a646cebb2bc1():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'kind', 'negate', 'key_type'),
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
    installer_sha1='12b8ee2c1986cca69e94d8c0e762b6efbd91e086',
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
def _process_dataclass__12b8ee2c1986cca69e94d8c0e762b6efbd91e086():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'negate', 'frozen'),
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
    installer_sha1='aab7c0614f7d543f6f33c23dbc1eeb0cd6d8b724',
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
def _process_dataclass__aab7c0614f7d543f6f33c23dbc1eeb0cd6d8b724():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'count', 'base'),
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
    installer_sha1='aea3839ef99e9d8fa83e582630c39d15b57c9210',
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
def _process_dataclass__aea3839ef99e9d8fa83e582630c39d15b57c9210():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'attr', 'offset', 'valid_offset', 'landing', 'consumed', 'via_object_delattr'),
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
    installer_sha1='f3242e06993ec130dae285fef686c6ade2cb6977',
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
def _process_dataclass__f3242e06993ec130dae285fef686c6ade2cb6977():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'key_type', 'frozen'),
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
    installer_sha1='864717bdf61bb79b08916270f0be73fe50347f27',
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
def _process_dataclass__864717bdf61bb79b08916270f0be73fe50347f27():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'landing', 'key_type', 'frozen'),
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
    installer_sha1='a921cc1f481ed2912eb1c9ae3ac12f6d1b5eca7c',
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
def _process_dataclass__a921cc1f481ed2912eb1c9ae3ac12f6d1b5eca7c():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'mode', 'frozen', 'negate', 'k0_cls', 'k1_cls'),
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
    installer_sha1='45e05f14916fddb0fa59b361a05ef8c872bf72c1',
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
def _process_dataclass__45e05f14916fddb0fa59b361a05ef8c872bf72c1():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'has_default', 'key_type'),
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
    installer_sha1='c326f74b37a0bbe09239f87baef2c299ae8acd04',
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
def _process_dataclass__c326f74b37a0bbe09239f87baef2c299ae8acd04():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'cond'),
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
    installer_sha1='1f23704392f4e06de69043b553d18731fa32f28e',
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
def _process_dataclass__1f23704392f4e06de69043b553d18731fa32f28e():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'kind'),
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
    installer_sha1='f35d6ad7913a6790fb3d9d0bc2f509528cfb8a52',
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
def _process_dataclass__f35d6ad7913a6790fb3d9d0bc2f509528cfb8a52():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'func'),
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
    installer_sha1='cb6b2d7021b75080a3073f19ab8538fa5eaf42c2',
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
def _process_dataclass__cb6b2d7021b75080a3073f19ab8538fa5eaf42c2():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'cell', 'obj'),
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
    installer_sha1='24a4441ff64173e8e3dc0b4ae55fbc3934db8c1b',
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
def _process_dataclass__24a4441ff64173e8e3dc0b4ae55fbc3934db8c1b():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'version'),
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
    installer_sha1='018215d09cb9360f1b5c044c58def4393e1283b1',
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
def _process_dataclass__018215d09cb9360f1b5c044c58def4393e1283b1():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'offset', 'valid_offset', 'obj'),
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
    installer_sha1='94f2d4221afbcd2781cc522b2d5ac7c127deb1a1',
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
def _process_dataclass__94f2d4221afbcd2781cc522b2d5ac7c127deb1a1():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'func', 'version', 'code', 'defaults', 'kwdefaults', 'own'),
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
    installer_sha1='6853aa7dafbef20f13e2576a835762fd0a152988',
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
def _process_dataclass__6853aa7dafbef20f13e2576a835762fd0a152988():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'global_name', 'obj', 'globals', 'builtins', 'own'),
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
    installer_sha1='06e66d320b1ad37d913df1b984abb75cbb9fa881',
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
def _process_dataclass__06e66d320b1ad37d913df1b984abb75cbb9fa881():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'offset'),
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
    installer_sha1='d6cc8165aeb3d6d9713b953faf03e9e190b0d721',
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
def _process_dataclass__d6cc8165aeb3d6d9713b953faf03e9e190b0d721():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'size'),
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
    installer_sha1='f5f25965aa02586b66ec57fd7458d6e9813e2180',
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
def _process_dataclass__f5f25965aa02586b66ec57fd7458d6e9813e2180():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'cls', 'version'),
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
    installer_sha1='c8ab4fcc1043dd45f8bf45004622fc555ca4c968',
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
def _process_dataclass__c8ab4fcc1043dd45f8bf45004622fc555ca4c968():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'cls', 'keys_version', 'valid_offset', 'attr', 'managed_dict'),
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
    installer_sha1='85fd0015537b0e922aea6a0702fe01c1fc56c530',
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
def _process_dataclass__85fd0015537b0e922aea6a0702fe01c1fc56c530():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'base', 'attr', 'kind', 'offset', 'member_kind', 'method_func', 'versions', 'mask', 'extra_checks'),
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
    installer_sha1='2b6f0c4dd3f05894c9572cf14ee34e51b944c693',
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
def _process_dataclass__2b6f0c4dd3f05894c9572cf14ee34e51b944c693():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'checked'),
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
    installer_sha1='6fdf6ab6baa409c4c8cbc6128db9dfcdf9adbb1c',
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
def _process_dataclass__6fdf6ab6baa409c4c8cbc6128db9dfcdf9adbb1c():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'op', 'checked'),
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
    installer_sha1='678a208013a3b4d065748e216dcb26cd72c2396e',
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
def _process_dataclass__678a208013a3b4d065748e216dcb26cd72c2396e():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'unboxed'),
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
    installer_sha1='2af023b1ef9a3476482ba5c2efdaee9ec251e317',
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
def _process_dataclass__2af023b1ef9a3476482ba5c2efdaee9ec251e317():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'cond', 'cls_l', 'cls_r'),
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
    installer_sha1='3d9b65597bb8287ada549a20a0539f189df50e26',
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
def _process_dataclass__3d9b65597bb8287ada549a20a0539f189df50e26():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'exact'),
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
    installer_sha1='ee4d82089d5922612bb538e0be105642ce6ca29b',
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
def _process_dataclass__ee4d82089d5922612bb538e0be105642ce6ca29b():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'cached', 'abc_cached', 'exact_types'),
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
    installer_sha1='fb1a1abda84283ff5c58ab42be61d546a838a2f9',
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
def _process_dataclass__fb1a1abda84283ff5c58ab42be61d546a838a2f9():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'cached', 'abc_cached', 'exact_types'),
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
    installer_sha1='cb032a9a244e68f74fe38ced9572bd135bdff6c7',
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
def _process_dataclass__cb032a9a244e68f74fe38ced9572bd135bdff6c7():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'kind', 'borrowed'),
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
    installer_sha1='259919f2be29e7d20dbb482c0c1a8cf80b6affbe',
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
def _process_dataclass__259919f2be29e7d20dbb482c0c1a8cf80b6affbe():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'names', 'pops', 'gives_up', 'observed'),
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
    installer_sha1='22275d135731057476c0b120fd580105d4bb4de4',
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
def _process_dataclass__22275d135731057476c0b120fd580105d4bb4de4():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'kind'),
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
    installer_sha1='d3bdaef1f89a8b0e9d648dfbb303a8d1f03bc5a5',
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
def _process_dataclass__d3bdaef1f89a8b0e9d648dfbb303a8d1f03bc5a5():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'offset', 'valid_offset', 'attr', 'managed_dict', 'has_default', 'default', 'landing', 'cold_attr', 'cold_instr', 'cold_method_form', 'cold_next_offset', 'keys_version', 'cls'),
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
    installer_sha1='e91b0cfe0c3e9be761ab30ab9bb7216f20fa58d1',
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
def _process_dataclass__e91b0cfe0c3e9be761ab30ab9bb7216f20fa58d1():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'attr', 'getter_addr', 'closure_addr'),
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
    installer_sha1='f0bfd4b3b46927b8c35e9ce4ad8db4883d069435',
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
def _process_dataclass__f0bfd4b3b46927b8c35e9ce4ad8db4883d069435():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'index'),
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
    installer_sha1='face8b34fb455c79cf0cf42d264f12703de36d57',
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
def _process_dataclass__face8b34fb455c79cf0cf42d264f12703de36d57():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'offset', 'kind', 'attr', 'cls'),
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
    installer_sha1='a235415bd92396d121e6293fc1135e2713264018',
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
def _process_dataclass__a235415bd92396d121e6293fc1135e2713264018():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'depth', 'non_null'),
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
    installer_sha1='48bca6b06c9523933f7e763e1355589e619448cd',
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
def _process_dataclass__48bca6b06c9523933f7e763e1355589e619448cd():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'index', 'borrowed'),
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
    installer_sha1='ee4c814fb97d7f92ffdfab4721faa54caaf5c081',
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
def _process_dataclass__ee4c814fb97d7f92ffdfab4721faa54caaf5c081():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'qualname'),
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
    installer_sha1='a3ba42581434e3ac99c4e4b530e841dfb9316105',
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
def _process_dataclass__a3ba42581434e3ac99c4e4b530e841dfb9316105():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'func'),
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
    installer_sha1='154571e4fcc3586cc29181d863d72e360c481bb2',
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
def _process_dataclass__154571e4fcc3586cc29181d863d72e360c481bb2():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'shim', 'gives_up', 'observed'),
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
    installer_sha1='c94aaa61fc3759b77a318ecea0ac486f13be8151',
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
def _process_dataclass__c94aaa61fc3759b77a318ecea0ac486f13be8151():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'func', 'state_addr'),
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
    installer_sha1='329e2fc8534fd8ae9c2ad03a2a127589f4bc6a11',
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
def _process_dataclass__329e2fc8534fd8ae9c2ad03a2a127589f4bc6a11():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'mode', 'negate'),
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
    installer_sha1='a03abc7e90b4ea4677be0a0a9f800613779fef4d',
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
def _process_dataclass__a03abc7e90b4ea4677be0a0a9f800613779fef4d():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'global_name', 'globals', 'builtins', 'own'),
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
    installer_sha1='1fcd6cbe0421fb4781652c486d43488943f8c9a8',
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
def _process_dataclass__1fcd6cbe0421fb4781652c486d43488943f8c9a8():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'at', 'observed', 'quiet'),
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
    installer_sha1='6057ac66dc32dfafe0d293fb8ea34deec66599f5',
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
def _process_dataclass__6057ac66dc32dfafe0d293fb8ea34deec66599f5():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'depth', 'observed'),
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
    installer_sha1='5da25da37f5b1277cae572b2af9187d42df8729e',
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
def _process_dataclass__5da25da37f5b1277cae572b2af9187d42df8729e():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'key_type'),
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
    installer_sha1='4bd585dbd7e01c0ff22d623fba9f90469d051437',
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
def _process_dataclass__4bd585dbd7e01c0ff22d623fba9f90469d051437():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'oparg', 'owned'),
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
    installer_sha1='b381193e398e7dc89bb7aa7c519ccf3f41ad02fb',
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
def _process_dataclass__b381193e398e7dc89bb7aa7c519ccf3f41ad02fb():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'fmt', 'val_fits', 'check_type', 'cache_slot', 'field_off', 'owner_cls'),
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
    installer_sha1='42c9066e820c3d260e0aae9f0c319b161723ea10',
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
def _process_dataclass__42c9066e820c3d260e0aae9f0c319b161723ea10():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'owned', 'key_type'),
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
    installer_sha1='0cc3dc03227853a12db7c14c98083856c9fca9b5',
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
def _process_dataclass__0cc3dc03227853a12db7c14c98083856c9fca9b5():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'instr', 'version', 'offset', 'attr', 'cls', 'slot', 'keeps', 'fresh', 'owned', 'consumed'),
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
    installer_sha1='a1a0f075015fcd39e0a91cce4eb42055c9d92649',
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
def _process_dataclass__a1a0f075015fcd39e0a91cce4eb42055c9d92649():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'offset', 'kind', 'attr', 'checked', 'cls', 'via_object_setattr'),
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
    installer_sha1='604a6410c306a60c9321be7782530248df154c52',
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
def _process_dataclass__604a6410c306a60c9321be7782530248df154c52():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'size', 'exact', 'non_neg'),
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
    installer_sha1='d50c1ec3913cfe0d01405507918c42243740d4cf',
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
def _process_dataclass__d50c1ec3913cfe0d01405507918c42243740d4cf():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'plan', 'checked_mask'),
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
    installer_sha1='96a56965c3b1c6484b8051a05ef01d3d1dbfbf9a',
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
def _process_dataclass__96a56965c3b1c6484b8051a05ef01d3d1dbfbf9a():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'plan', 'checked_mask', 'non_neg'),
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
    installer_sha1='03f0b3092a05d1f2139f17e51243d23e4f08c8c9',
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
def _process_dataclass__03f0b3092a05d1f2139f17e51243d23e4f08c8c9():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'total_size', 'offset', 'kind', 'big_endian', 'exact', 'non_neg'),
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
    installer_sha1='9b5d374a4f5217736d1c35d5cff78985261557bf',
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
def _process_dataclass__9b5d374a4f5217736d1c35d5cff78985261557bf():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'offset', 'kind', 'big_endian'),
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
    installer_sha1='7ce74fcf130d76346ab7baf1b0a5867ac3d295ee',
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
def _process_dataclass__7ce74fcf130d76346ab7baf1b0a5867ac3d295ee():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'op', 'left_n', 'right_n'),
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
    installer_sha1='3a207a15a383e5c280f0cd6de3fa16d07a965b1d',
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
def _process_dataclass__3a207a15a383e5c280f0cd6de3fa16d07a965b1d():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'kinds'),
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
    installer_sha1='df7147086cbdb08c44ca729f5c6077f1d8b0372a',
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
def _process_dataclass__df7147086cbdb08c44ca729f5c6077f1d8b0372a():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'maybe_null'),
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
    installer_sha1='a397e09044d253c2831639fbf32f793e09e5eee7',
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
def _process_dataclass__a397e09044d253c2831639fbf32f793e09e5eee7():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'cls'),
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
    installer_sha1='59bae1145cbf1da9382371de0bd5c3182fe2a775',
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
def _process_dataclass__59bae1145cbf1da9382371de0bd5c3182fe2a775():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'obj_owned'),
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
    installer_sha1='33a6aaa834151982ccbe8e30cec0945eafb215c3',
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
def _process_dataclass__33a6aaa834151982ccbe8e30cec0945eafb215c3():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'nullable'),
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
    installer_sha1='6325911e8696daaa4a0227320dea2d9cb01012d6',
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
def _process_dataclass__6325911e8696daaa4a0227320dea2d9cb01012d6():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'mode', 'frozen'),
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
    installer_sha1='a7f9b103216509d1863ac11521920a46e88b3cf9',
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
def _process_dataclass__a7f9b103216509d1863ac11521920a46e88b3cf9():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'ctor', 'alloc_stores', 'owned_mask', 'nullable'),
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
    installer_sha1='33fe7a0eb35cdce1ae394b5fc77be0206f592755',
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
def _process_dataclass__33fe7a0eb35cdce1ae394b5fc77be0206f592755():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'kind', 'reverse', 'sliced', 'none_mask', 'unboxed_int'),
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
    installer_sha1='b271a447d64b3d2358a049151fa6cb98eba5586a',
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
def _process_dataclass__b271a447d64b3d2358a049151fa6cb98eba5586a():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'frozen'),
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
    installer_sha1='9ecce62913d91e7faf9a2b671300531dcdb8de34',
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
def _process_dataclass__9ecce62913d91e7faf9a2b671300531dcdb8de34():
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
            annotation_fields=('rep', 'type', 'number', 'args', 'state', 'reverse'),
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
    installer_sha1='2bcbd5f3209592b81b7fb56e3c22685b491fa87d',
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
def _process_dataclass__2bcbd5f3209592b81b7fb56e3c22685b491fa87d():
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
            annotation_fields=('func', 'instr', 'locals', 'stack', 'resumed', 'done', 'window', 'quiet', 'parent', 'next_offset', 'push_null', 'ctor_inst', 'discard_result'),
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
    installer_sha1='54efc66ca788cac2be36b73d493214c06cbb2c67',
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
def _process_dataclass__54efc66ca788cac2be36b73d493214c06cbb2c67():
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
            annotation_fields=('instr', 'stack', 'pending', 'live', 'drops', 'callee'),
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
    installer_sha1='eba7142ad6a4e95ac4e667e63fcc69785d6c8779',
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
def _process_dataclass__eba7142ad6a4e95ac4e667e63fcc69785d6c8779():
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
            annotation_fields=('value', 'owned', 'local', 'dup'),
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
    installer_sha1='6449b13bee8a203b14cfa9cba87d8a373b33f89e',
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
def _process_dataclass__6449b13bee8a203b14cfa9cba87d8a373b33f89e():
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
            annotation_fields=('rep', 'type', 'number', 'incoming'),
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
    installer_sha1='a9cef7b8f4aae0334c96229e6ae2e15743ce6e2b',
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
def _process_dataclass__a9cef7b8f4aae0334c96229e6ae2e15743ce6e2b():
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
            annotation_fields=('rep', 'type', 'number'),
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
