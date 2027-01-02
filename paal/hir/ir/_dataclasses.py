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
    installer_sha1='3b2fbf85ca21534d148e8e6a2161812b798ced51',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, 'auto', False, False, False, Fal"
            "se, False, False), ((('number', True, True, None, True, True, 'i32', False, None), 'instance', 'missing', "
            "False), (('note', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('phis',"
            " True, True, None, True, True, None, False, None), 'instance', 'factory', 'short'), (('ops', True, True, N"
            "one, True, True, None, False, None), 'instance', 'factory', 'short'), (('term', True, True, None, True, Tr"
            "ue, None, False, None), 'instance', 'value', 'short'), (('preds', True, True, None, True, True, None, Fals"
            "e, None), 'instance', 'factory', 'short'), (('loop', True, True, None, True, True, None, False, None), 'in"
            "stance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), ("
            "False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Block'),
    ),
)
def _process_dataclass__3b2fbf85ca21534d148e8e6a2161812b798ced51():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__loop__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__note__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__term__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__factory__ops__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__phis__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__init__factory__preds__ = __dc_gen__spec__.fields[5].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            number,
            note=__dc_gen__init__default__note__,
            phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            ops=__dc_gen__HAS_DEFAULT_FACTORY__,
            term=__dc_gen__init__default__term__,
            preds=__dc_gen__HAS_DEFAULT_FACTORY__,
            loop=__dc_gen__init__default__loop__,
        ):
            self.number = number
            self.note = note
            self.phis = __dc_gen__init__factory__phis__() if phis is __dc_gen__HAS_DEFAULT_FACTORY__ else phis
            self.ops = __dc_gen__init__factory__ops__() if ops is __dc_gen__HAS_DEFAULT_FACTORY__ else ops
            self.term = term
            self.preds = __dc_gen__init__factory__preds__() if preds is __dc_gen__HAS_DEFAULT_FACTORY__ else preds
            self.loop = loop

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"number={self.number!r}")
            parts.append(f"note={self.note!r}")
            if (s := __dc_gen__short_repr__(self.phis)) is not None:
                parts.append(f"phis={s}")
            if (s := __dc_gen__short_repr__(self.ops)) is not None:
                parts.append(f"ops={s}")
            if (s := __dc_gen__short_repr__(self.term)) is not None:
                parts.append(f"term={s}")
            if (s := __dc_gen__short_repr__(self.preds)) is not None:
                parts.append(f"preds={s}")
            parts.append(f"loop={self.loop!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7a6d16095968d5dc2fb0d137c59f45731cd2ca45',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('cond', True, True, None, True, True, None, False, None), 'instance', 'missing', 'shor"
            "t'), (('then', True, True, None, True, True, None, False, None), 'instance', 'missing', 'short'), (('orels"
            "e', True, True, None, True, True, None, False, None), 'instance', 'missing', 'short')), False), ((False,),"
            " (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Branch'),
    ),
)
def _process_dataclass__7a6d16095968d5dc2fb0d137c59f45731cd2ca45():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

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

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.cond)) is not None:
                parts.append(f"cond={s}")
            if (s := __dc_gen__short_repr__(self.then)) is not None:
                parts.append(f"then={s}")
            if (s := __dc_gen__short_repr__(self.orelse)) is not None:
                parts.append(f"orelse={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f33fec1cbae16fe9cfd680d58a35ea6e54bacbee',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, False, False, False, False"
            ", False, False), ((('start', True, True, None, True, True, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('start_offset', True, True, None, True, True, 'i32', False, None), 'instance', 'missing', False), "
            "(('resumes', True, True, None, True, True, None, False, None), 'instance', 'factory', 'short'), (('handler"
            "s', True, True, None, True, True, None, False, None), 'instance', 'factory', 'short'), (('landings', True,"
            " True, None, True, True, None, False, None), 'instance', 'factory', 'short')), False), ((False,), (), ('no"
            "ne',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Dispatch'),
    ),
)
def _process_dataclass__f33fec1cbae16fe9cfd680d58a35ea6e54bacbee():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__factory__handlers__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__init__factory__landings__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__resumes__ = __dc_gen__spec__.fields[2].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            start,
            start_offset,
            resumes=__dc_gen__HAS_DEFAULT_FACTORY__,
            handlers=__dc_gen__HAS_DEFAULT_FACTORY__,
            landings=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.start = start
            self.start_offset = start_offset
            self.resumes = __dc_gen__init__factory__resumes__() if resumes is __dc_gen__HAS_DEFAULT_FACTORY__ else resumes
            self.handlers = __dc_gen__init__factory__handlers__() if handlers is __dc_gen__HAS_DEFAULT_FACTORY__ else handlers
            self.landings = __dc_gen__init__factory__landings__() if landings is __dc_gen__HAS_DEFAULT_FACTORY__ else landings

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.start)) is not None:
                parts.append(f"start={s}")
            parts.append(f"start_offset={self.start_offset!r}")
            if (s := __dc_gen__short_repr__(self.resumes)) is not None:
                parts.append(f"resumes={s}")
            if (s := __dc_gen__short_repr__(self.handlers)) is not None:
                parts.append(f"handlers={s}")
            if (s := __dc_gen__short_repr__(self.landings)) is not None:
                parts.append(f"landings={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='46a7d365a7642de6c0b514ebfb5fc00f1978bf4d',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('instr', True, True, None, True, True, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('state', True, True, None, True, True, None, False, None), 'instance', 'missing', 'short'), (('exh"
            "austed', True, True, None, True, True, None, False, None), 'instance', 'missing', 'short'), (('body', True"
            ", True, None, True, True, None, False, None), 'instance', 'missing', 'short'), (('exhausted_at', True, Tru"
            "e, None, True, True, None, False, None), 'instance', 'missing', 'short'), (('body_at', True, True, None, T"
            "rue, True, None, False, None), 'instance', 'missing', 'short'), (('kind', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', 'or_none'), (('viter', True, True, None, True, True, None, False, N"
            "one), 'instance', 'value', 'or_none')), False), ((False,), (), ('none',), (False, False), ((), (), False, "
            "False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'ForIter'),
    ),
)
def _process_dataclass__46a7d365a7642de6c0b514ebfb5fc00f1978bf4d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__kind__ = __dc_gen__spec__.fields[6].default
        __dc_gen__init__default__viter__ = __dc_gen__spec__.fields[7].default
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            instr,
            state,
            exhausted,
            body,
            exhausted_at,
            body_at,
            kind=__dc_gen__init__default__kind__,
            viter=__dc_gen__init__default__viter__,
        ):
            self.instr = instr
            self.state = state
            self.exhausted = exhausted
            self.body = body
            self.exhausted_at = exhausted_at
            self.body_at = body_at
            self.kind = kind
            self.viter = viter

        __dc_gen__set_cls_attr__(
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
                'viter',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.exhausted)) is not None:
                parts.append(f"exhausted={s}")
            if (s := __dc_gen__short_repr__(self.body)) is not None:
                parts.append(f"body={s}")
            if (s := __dc_gen__short_repr__(self.exhausted_at)) is not None:
                parts.append(f"exhausted_at={s}")
            if (s := __dc_gen__short_repr__(self.body_at)) is not None:
                parts.append(f"body_at={s}")
            if (v := self.kind) is not None:
                parts.append(f"kind={v!r}")
            if (v := self.viter) is not None:
                parts.append(f"viter={v!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='636de073cb937cb42902a65b39319dded6c3a147',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, False, None, False, False, False, Fals"
            "e, False, False), ((('decoded', True, True, None, True, True, None, False, None), 'instance', 'missing', '"
            "short'), (('nlocalsplus', True, True, None, True, True, None, False, None), 'instance', 'missing', False),"
            " (('entry', True, True, None, True, True, None, False, None), 'instance', 'missing', 'short'), (('argcount"
            "', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('blocks', True, True, "
            "None, True, True, None, False, None), 'instance', 'factory', 'short'), (('next_value', True, True, None, T"
            "rue, True, None, False, None), 'instance', 'value', False), (('pins', True, True, None, True, True, None, "
            "False, None), 'instance', 'factory', 'short'), (('synth_tuples', True, True, None, True, True, None, False"
            ", None), 'instance', 'factory', 'short'), (('observed', True, True, None, True, True, None, False, None), "
            "'instance', 'value', False), (('despecialized', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', 'short'), (('never_called', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', 'short'), (('never_profiled', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " 'short'), (('held_back', True, True, None, True, True, None, False, None), 'instance', 'value', False), ("
            "('spliced', True, True, None, True, True, None, False, None), 'instance', 'factory', 'short'), (('spliced_"
            "records', True, True, None, True, True, None, False, None), 'instance', 'factory', 'short'), (('retracted_"
            "spliced', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('_all_blocks'"
            ", True, False, None, False, True, None, False, None), 'instance', 'factory', False), (('_all_phis', True, "
            "False, None, False, True, None, False, None), 'instance', 'factory', False), (('class_assumptions', True, "
            "True, None, True, True, None, False, None), 'instance', 'factory', 'short'), (('relocating', True, True, N"
            "one, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (Fals"
            "e, True), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Graph'),
    ),
)
def _process_dataclass__636de073cb937cb42902a65b39319dded6c3a147():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__argcount__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__despecialized__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__held_back__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__never_called__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__never_profiled__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__next_value__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__relocating__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__retracted_spliced__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory___all_blocks__ = __dc_gen__spec__.fields[16].default_factory
        __dc_gen__init__factory___all_phis__ = __dc_gen__spec__.fields[17].default_factory
        __dc_gen__init__factory__blocks__ = __dc_gen__spec__.fields[4].default_factory
        __dc_gen__init__factory__class_assumptions__ = __dc_gen__spec__.fields[18].default_factory
        __dc_gen__init__factory__pins__ = __dc_gen__spec__.fields[6].default_factory
        __dc_gen__init__factory__spliced__ = __dc_gen__spec__.fields[13].default_factory
        __dc_gen__init__factory__spliced_records__ = __dc_gen__spec__.fields[14].default_factory
        __dc_gen__init__factory__synth_tuples__ = __dc_gen__spec__.fields[7].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            decoded,
            nlocalsplus,
            entry,
            argcount=__dc_gen__init__default__argcount__,
            blocks=__dc_gen__HAS_DEFAULT_FACTORY__,
            next_value=__dc_gen__init__default__next_value__,
            pins=__dc_gen__HAS_DEFAULT_FACTORY__,
            synth_tuples=__dc_gen__HAS_DEFAULT_FACTORY__,
            observed=__dc_gen__init__default__observed__,
            despecialized=__dc_gen__init__default__despecialized__,
            never_called=__dc_gen__init__default__never_called__,
            never_profiled=__dc_gen__init__default__never_profiled__,
            held_back=__dc_gen__init__default__held_back__,
            spliced=__dc_gen__HAS_DEFAULT_FACTORY__,
            spliced_records=__dc_gen__HAS_DEFAULT_FACTORY__,
            retracted_spliced=__dc_gen__init__default__retracted_spliced__,
            _all_blocks=__dc_gen__HAS_DEFAULT_FACTORY__,
            _all_phis=__dc_gen__HAS_DEFAULT_FACTORY__,
            class_assumptions=__dc_gen__HAS_DEFAULT_FACTORY__,
            relocating=__dc_gen__init__default__relocating__,
        ):
            self.decoded = decoded
            self.nlocalsplus = nlocalsplus
            self.entry = entry
            self.argcount = argcount
            self.blocks = __dc_gen__init__factory__blocks__() if blocks is __dc_gen__HAS_DEFAULT_FACTORY__ else blocks
            self.next_value = next_value
            self.pins = __dc_gen__init__factory__pins__() if pins is __dc_gen__HAS_DEFAULT_FACTORY__ else pins
            self.synth_tuples = __dc_gen__init__factory__synth_tuples__() if synth_tuples is __dc_gen__HAS_DEFAULT_FACTORY__ else synth_tuples
            self.observed = observed
            self.despecialized = despecialized
            self.never_called = never_called
            self.never_profiled = never_profiled
            self.held_back = held_back
            self.spliced = __dc_gen__init__factory__spliced__() if spliced is __dc_gen__HAS_DEFAULT_FACTORY__ else spliced
            self.spliced_records = __dc_gen__init__factory__spliced_records__() if spliced_records is __dc_gen__HAS_DEFAULT_FACTORY__ else spliced_records
            self.retracted_spliced = retracted_spliced
            self._all_blocks = __dc_gen__init__factory___all_blocks__() if _all_blocks is __dc_gen__HAS_DEFAULT_FACTORY__ else _all_blocks
            self._all_phis = __dc_gen__init__factory___all_phis__() if _all_phis is __dc_gen__HAS_DEFAULT_FACTORY__ else _all_phis
            self.class_assumptions = __dc_gen__init__factory__class_assumptions__() if class_assumptions is __dc_gen__HAS_DEFAULT_FACTORY__ else class_assumptions
            self.relocating = relocating
            self.__post_init__()

        __dc_gen__set_cls_attr__(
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
                'never_profiled',
                'held_back',
                'spliced',
                'spliced_records',
                'retracted_spliced',
                '_all_blocks',
                '_all_phis',
                'class_assumptions',
                'relocating',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.decoded)) is not None:
                parts.append(f"decoded={s}")
            parts.append(f"nlocalsplus={self.nlocalsplus!r}")
            if (s := __dc_gen__short_repr__(self.entry)) is not None:
                parts.append(f"entry={s}")
            parts.append(f"argcount={self.argcount!r}")
            if (s := __dc_gen__short_repr__(self.blocks)) is not None:
                parts.append(f"blocks={s}")
            parts.append(f"next_value={self.next_value!r}")
            if (s := __dc_gen__short_repr__(self.pins)) is not None:
                parts.append(f"pins={s}")
            if (s := __dc_gen__short_repr__(self.synth_tuples)) is not None:
                parts.append(f"synth_tuples={s}")
            parts.append(f"observed={self.observed!r}")
            if (s := __dc_gen__short_repr__(self.despecialized)) is not None:
                parts.append(f"despecialized={s}")
            if (s := __dc_gen__short_repr__(self.never_called)) is not None:
                parts.append(f"never_called={s}")
            if (s := __dc_gen__short_repr__(self.never_profiled)) is not None:
                parts.append(f"never_profiled={s}")
            parts.append(f"held_back={self.held_back!r}")
            if (s := __dc_gen__short_repr__(self.spliced)) is not None:
                parts.append(f"spliced={s}")
            if (s := __dc_gen__short_repr__(self.spliced_records)) is not None:
                parts.append(f"spliced_records={s}")
            if (s := __dc_gen__short_repr__(self.retracted_spliced)) is not None:
                parts.append(f"retracted_spliced={s}")
            if (s := __dc_gen__short_repr__(self.class_assumptions)) is not None:
                parts.append(f"class_assumptions={s}")
            parts.append(f"relocating={self.relocating!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='772b239a63d6741aa0616f5d49b5e474982b9624',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('target', True, True, None, True, True, None, False, None), 'instance', 'missing', 'sh"
            "ort'),), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,),"
            " (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Jump'),
    ),
)
def _process_dataclass__772b239a63d6741aa0616f5d49b5e474982b9624():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            target,
        ):
            self.target = target

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.target)) is not None:
                parts.append(f"target={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='602d93ee1e3f51cf9ce5fdac30a59b7a708c5f5a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('state', True, True, None, True, True, None, False, None), 'instance', 'missing', 'sho"
            "rt'),), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), "
            "(None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Leave'),
    ),
)
def _process_dataclass__602d93ee1e3f51cf9ce5fdac30a59b7a708c5f5a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            state,
        ):
            self.state = state

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9167ec0de2b283831a32783f9eed0ce35cb3ec96',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('instr', True, True, None, True, True, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('state', True, True, None, True, True, None, False, None), 'instance', 'missing', 'short')), False"
            "), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Raise'),
        ('paal.hir.ir.graphs', 'Yield'),
    ),
)
def _process_dataclass__9167ec0de2b283831a32783f9eed0ce35cb3ec96():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            instr,
            state,
        ):
            self.instr = instr
            self.state = state

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7a10d3c045092d567e6d0c9e69c6a6cb5ff59955',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('block', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short')), False"
            "), ((False,), (), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None"
            ",)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'ResumePoint'),
    ),
)
def _process_dataclass__7a10d3c045092d567e6d0c9e69c6a6cb5ff59955():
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
                    self.offset == other.offset and
                    self.block == other.block
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('offset', 'block'))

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
                self.block,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            block,
        ):
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'block', block)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'offset',
                'block',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"offset={self.offset!r}")
            if (s := __dc_gen__short_repr__(self.block)) is not None:
                parts.append(f"block={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4ab7d2a920191cb17e75824515290aadceeea1b6',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, 'auto', False, False, False, Fal"
            "se, False, False), ((('value', True, True, None, True, True, None, False, None), 'instance', 'missing', 's"
            "hort'), (('owned', True, True, None, True, True, None, False, None), 'instance', 'missing', False)), False"
            "), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (Non"
            "e,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Return'),
    ),
)
def _process_dataclass__4ab7d2a920191cb17e75824515290aadceeea1b6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            value,
            owned,
        ):
            self.value = value
            self.owned = owned

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.value)) is not None:
                parts.append(f"value={s}")
            parts.append(f"owned={self.owned!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1fa3f698d8bdec11b463e3e10bca3bfeb6f7f6c0',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('instr', True, True, None, True, True, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('state', True, True, None, True, True, None, False, None), 'instance', 'missing', 'short'), (('fin"
            "ished', True, True, None, True, True, None, False, None), 'instance', 'missing', 'short'), (('yielded', Tr"
            "ue, True, None, True, True, None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ("
            "'none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Send'),
    ),
)
def _process_dataclass__1fa3f698d8bdec11b463e3e10bca3bfeb6f7f6c0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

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

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.finished)) is not None:
                parts.append(f"finished={s}")
            if (s := __dc_gen__short_repr__(self.yielded)) is not None:
                parts.append(f"yielded={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='33ef1f5e2dccc01f942eec92ef4b24fcbb0934f7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('offset', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('loop_depth', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('"
            "cond_depth', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('has_virt"
            "ual_arg', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('pea_saved_o"
            "ps', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('lifted_ops', Tru"
            "e, True, None, True, False, None, False, None), 'instance', 'missing', False), (('lifted_blocks', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('add',)"
            ", (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'SplicedSiteRecord'),
    ),
)
def _process_dataclass__33ef1f5e2dccc01f942eec92ef4b24fcbb0934f7():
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
                    self.loop_depth == other.loop_depth and
                    self.cond_depth == other.cond_depth and
                    self.has_virtual_arg == other.has_virtual_arg and
                    self.pea_saved_ops == other.pea_saved_ops and
                    self.lifted_ops == other.lifted_ops and
                    self.lifted_blocks == other.lifted_blocks
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('offset', 'loop_depth', 'cond_depth', 'has_virtual_arg', 'pea_saved_ops', 'lifted_ops', 'lifted_blocks'))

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
                self.loop_depth,
                self.cond_depth,
                self.has_virtual_arg,
                self.pea_saved_ops,
                self.lifted_ops,
                self.lifted_blocks,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            offset,
            loop_depth,
            cond_depth,
            has_virtual_arg,
            pea_saved_ops,
            lifted_ops,
            lifted_blocks,
        ):
            __dc_gen__object_setattr__(self, 'offset', offset)
            __dc_gen__object_setattr__(self, 'loop_depth', loop_depth)
            __dc_gen__object_setattr__(self, 'cond_depth', cond_depth)
            __dc_gen__object_setattr__(self, 'has_virtual_arg', has_virtual_arg)
            __dc_gen__object_setattr__(self, 'pea_saved_ops', pea_saved_ops)
            __dc_gen__object_setattr__(self, 'lifted_ops', lifted_ops)
            __dc_gen__object_setattr__(self, 'lifted_blocks', lifted_blocks)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'offset',
                'loop_depth',
                'cond_depth',
                'has_virtual_arg',
                'pea_saved_ops',
                'lifted_ops',
                'lifted_blocks',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"offset={self.offset!r}, "
                f"loop_depth={self.loop_depth!r}, "
                f"cond_depth={self.cond_depth!r}, "
                f"has_virtual_arg={self.has_virtual_arg!r}, "
                f"pea_saved_ops={self.pea_saved_ops!r}, "
                f"lifted_ops={self.lifted_ops!r}, "
                f"lifted_blocks={self.lifted_blocks!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='63ff663fb57933f538264fa0f14d295037d15bc2',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), (), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,"
            "), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.graphs', 'Term'),
    ),
)
def _process_dataclass__63ff663fb57933f538264fa0f14d295037d15bc2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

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
    installer_sha1='7e6576cce1e0f8cc0c08546e3ce223c5d9b103d6',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('addr', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'AbcToken'),
    ),
)
def _process_dataclass__7e6576cce1e0f8cc0c08546e3ce223c5d9b103d6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            addr,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.addr = addr

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"addr={self.addr!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c11b2531e2949f1c53eeebd885449c427a6c9f99',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('cls', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'missing', False), (('instr', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'missing', 'short'), (('version', True, True, None, True, True, None, False, None), 'insta"
            "nce', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (Fal"
            "se,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'AllocInstance'),
    ),
)
def _process_dataclass__c11b2531e2949f1c53eeebd885449c427a6c9f99():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__version__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            cls,
            instr,
            version=__dc_gen__init__default__version__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cls = cls
            self.instr = instr
            self.version = version

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"cls={self.cls!r}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"version={self.version!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2b2dc3c680e78e3aedd560c40d62d9396174d05c',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('val_fits', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayAppendInt'),
    ),
)
def _process_dataclass__2b2dc3c680e78e3aedd560c40d62d9396174d05c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__val_fits__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            val_fits=__dc_gen__init__default__val_fits__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.val_fits = val_fits

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"val_fits={self.val_fits!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='de33c95cfc2b6b3d64db5b0d52c104cfae759c74',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('typecode', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'missing', False), (('fmt', True, True, None, True, True, None, False, "
            "None), 'instance', 'value', False), (('lock_slot', True, True, None, True, True, None, False, None), 'inst"
            "ance', 'value', False), (('check_type', True, True, None, True, True, None, False, None), 'instance', 'val"
            "ue', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (Fal"
            "se,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayBuf'),
    ),
)
def _process_dataclass__de33c95cfc2b6b3d64db5b0d52c104cfae759c74():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__check_type__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__fmt__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__lock_slot__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            typecode,
            fmt=__dc_gen__init__default__fmt__,
            lock_slot=__dc_gen__init__default__lock_slot__,
            check_type=__dc_gen__init__default__check_type__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.typecode = typecode
            self.fmt = fmt
            self.lock_slot = lock_slot
            self.check_type = check_type

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"typecode={self.typecode!r}")
            parts.append(f"fmt={self.fmt!r}")
            parts.append(f"lock_slot={self.lock_slot!r}")
            parts.append(f"check_type={self.check_type!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a88654850de2d9ec682b7ca63c587d5abd6f88ef',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('owner_classes', True, True, None, True"
            ", True, None, False, None), 'instance', 'missing', False), (('specs', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), (), F"
            "alse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayCacheLoad'),
    ),
)
def _process_dataclass__a88654850de2d9ec682b7ca63c587d5abd6f88ef():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            owner_classes,
            specs,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.owner_classes = owner_classes
            self.specs = specs

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"owner_classes={self.owner_classes!r}")
            parts.append(f"specs={self.specs!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8bbf3eeb53bbc4869888774ef2bb376d7ddf5669',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('lo', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'missing', False), (('count', True, True, None, True, True, None, False, None"
            "), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False"
            "), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayCacheSuspend'),
    ),
)
def _process_dataclass__8bbf3eeb53bbc4869888774ef2bb376d7ddf5669():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            lo,
            count,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.lo = lo
            self.count = count

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"lo={self.lo!r}")
            parts.append(f"count={self.count!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='553caad0c09357edb90627090702882f518f6fdb',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('check_type', True, True, None, True, T"
            "rue, None, False, None), 'instance', 'value', False), (('cache_slot', True, True, None, True, True, None, "
            "False, None), 'instance', 'value', False), (('field_off', True, True, None, True, True, None, False, None)"
            ", 'instance', 'value', False), (('owner_cls', True, True, None, True, True, None, False, None), 'instance'"
            ", 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,)"
            ", (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayDoubleItem'),
        ('paal.hir.ir.ops', 'StoreArrayDouble'),
    ),
)
def _process_dataclass__553caad0c09357edb90627090702882f518f6fdb():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cache_slot__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__check_type__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__field_off__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__owner_cls__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            check_type=__dc_gen__init__default__check_type__,
            cache_slot=__dc_gen__init__default__cache_slot__,
            field_off=__dc_gen__init__default__field_off__,
            owner_cls=__dc_gen__init__default__owner_cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.check_type = check_type
            self.cache_slot = cache_slot
            self.field_off = field_off
            self.owner_cls = owner_cls

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"check_type={self.check_type!r}")
            parts.append(f"cache_slot={self.cache_slot!r}")
            parts.append(f"field_off={self.field_off!r}")
            parts.append(f"owner_cls={self.owner_cls!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='19ffaec779d0aaece1cf5fd6ae4762bf66b0eeba',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('fmt', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', False), (('check_type', True, True, None, True, True, None, False, "
            "None), 'instance', 'value', False), (('cache_slot', True, True, None, True, True, None, False, None), 'ins"
            "tance', 'value', False), (('field_off', True, True, None, True, True, None, False, None), 'instance', 'val"
            "ue', False), (('owner_cls', True, True, None, True, True, None, False, None), 'instance', 'value', False))"
            ", False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayIntItem'),
    ),
)
def _process_dataclass__19ffaec779d0aaece1cf5fd6ae4762bf66b0eeba():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cache_slot__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__check_type__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__field_off__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__fmt__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__owner_cls__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            fmt=__dc_gen__init__default__fmt__,
            check_type=__dc_gen__init__default__check_type__,
            cache_slot=__dc_gen__init__default__cache_slot__,
            field_off=__dc_gen__init__default__field_off__,
            owner_cls=__dc_gen__init__default__owner_cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.fmt = fmt
            self.check_type = check_type
            self.cache_slot = cache_slot
            self.field_off = field_off
            self.owner_cls = owner_cls

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"fmt={self.fmt!r}")
            parts.append(f"check_type={self.check_type!r}")
            parts.append(f"cache_slot={self.cache_slot!r}")
            parts.append(f"field_off={self.field_off!r}")
            parts.append(f"owner_cls={self.owner_cls!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e67a0ac32f128c7a12441b775f57a2b48efc1713',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False)), False), ((False,), (), ('none',), (False"
            ", False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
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
        ('paal.hir.ir.ops', 'ByteArrayExtendZero'),
        ('paal.hir.ir.ops', 'ByteArrayNew'),
        ('paal.hir.ir.ops', 'BytesConcat'),
        ('paal.hir.ir.ops', 'BytesNew'),
        ('paal.hir.ir.ops', 'Chr'),
        ('paal.hir.ir.ops', 'Close'),
        ('paal.hir.ir.ops', 'DictIterVal'),
        ('paal.hir.ir.ops', 'Dup'),
        ('paal.hir.ir.ops', 'EnumIdx'),
        ('paal.hir.ir.ops', 'FloatAbs'),
        ('paal.hir.ir.ops', 'FloatIterVal'),
        ('paal.hir.ir.ops', 'FloatNeg'),
        ('paal.hir.ir.ops', 'FloatSqrt'),
        ('paal.hir.ir.ops', 'FloatToInt'),
        ('paal.hir.ir.ops', 'GuardEmptyDict'),
        ('paal.hir.ir.ops', 'GuardListOrTuple'),
        ('paal.hir.ir.ops', 'GuardNoFrameObject'),
        ('paal.hir.ir.ops', 'GuardNonNull'),
        ('paal.hir.ir.ops', 'IntListLen'),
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
        ('paal.hir.ir.ops', 'MakeFunction'),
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
        ('paal.hir.ir.ops', 'VirtualFunc'),
        ('paal.hir.ir.ops', 'VirtualRangeIter'),
        ('paal.hir.ir.ops', 'VirtualTuple'),
        ('paal.hir.ir.ops', 'WeakrefGet'),
    ),
)
def _process_dataclass__e67a0ac32f128c7a12441b775f57a2b48efc1713():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ff52b010d7dd815281972e1e45c833385af45377',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('slot', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ArrayUnlock'),
    ),
)
def _process_dataclass__ff52b010d7dd815281972e1e45c833385af45377():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            slot,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.slot = slot

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"slot={self.slot!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='00ba9e98bf7f26f787304a732e719e3fe8861b68',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('deopt_on_pending', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), ()"
            ", False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BackEdge'),
    ),
)
def _process_dataclass__00ba9e98bf7f26f787304a732e719e3fe8861b68():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__deopt_on_pending__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            deopt_on_pending=__dc_gen__init__default__deopt_on_pending__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.deopt_on_pending = deopt_on_pending

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"deopt_on_pending={self.deopt_on_pending!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8a60cc10ed878d2255e4aa3fff29e5ccb90e2771',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('right', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BisectInt'),
    ),
)
def _process_dataclass__8a60cc10ed878d2255e4aa3fff29e5ccb90e2771():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__right__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            right=__dc_gen__init__default__right__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.right = right

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"right={self.right!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4cfc6075156ba9360d7a8bd8410e5e4feae8a893',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('op', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), ()"
            ", False, False), (), (False,), (False,), (None,), (None,)))"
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
def _process_dataclass__4cfc6075156ba9360d7a8bd8410e5e4feae8a893():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            op,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.op = op

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"op={self.op!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0b59f9e7c84e22adf9fe7a07e276ea60d959b963',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('owned', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,), (None,)))"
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
def _process_dataclass__0b59f9e7c84e22adf9fe7a07e276ea60d959b963():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__owned__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            owned=__dc_gen__init__default__owned__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.owned = owned

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"owned={self.owned!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='fa2ea59460db51c63a4e989d227589fc481ec36a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('slot', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('alt_slot', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', False), (('is_float', True, True, None, True, True, None, False, None), 'inst"
            "ance', 'value', False), (('repeat', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,)"
            ", (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BuildIntList'),
    ),
)
def _process_dataclass__fa2ea59460db51c63a4e989d227589fc481ec36a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__alt_slot__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__is_float__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__repeat__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            slot,
            alt_slot=__dc_gen__init__default__alt_slot__,
            is_float=__dc_gen__init__default__is_float__,
            repeat=__dc_gen__init__default__repeat__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.slot = slot
            self.alt_slot = alt_slot
            self.is_float = is_float
            self.repeat = repeat

        __dc_gen__set_cls_attr__(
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
                'alt_slot',
                'is_float',
                'repeat',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"slot={self.slot!r}")
            parts.append(f"alt_slot={self.alt_slot!r}")
            parts.append(f"is_float={self.is_float!r}")
            parts.append(f"repeat={self.repeat!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cb47f249f7ee7cbd01c13b63ba424848f1d4a103',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('landing', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('none',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ByteArrayItem'),
    ),
)
def _process_dataclass__cb47f249f7ee7cbd01c13b63ba424848f1d4a103():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__landing__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            landing=__dc_gen__init__default__landing__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.landing = landing

        __dc_gen__set_cls_attr__(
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
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.landing)) is not None:
                parts.append(f"landing={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e5eb3ed18bf58bbacfd71eaf9d0ecde8c1e15d1d',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('none_mask', True, True, None, True, Tr"
            "ue, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,), (None,)))"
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
def _process_dataclass__e5eb3ed18bf58bbacfd71eaf9d0ecde8c1e15d1d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__none_mask__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            none_mask=__dc_gen__init__default__none_mask__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.none_mask = none_mask

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"none_mask={self.none_mask!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9949331af694107553269fa6058604224a99507a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('negate', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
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
def _process_dataclass__9949331af694107553269fa6058604224a99507a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__negate__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            negate=__dc_gen__init__default__negate__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.negate = negate

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"negate={self.negate!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b753741a49251a0c2568ed3b2210e68e00213788',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('checked', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', False), (('non_neg', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', False), (('landing', True, True, None, True, True, None, False, None), 'insta"
            "nce', 'value', 'short')), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (F"
            "alse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BytesItem'),
    ),
)
def _process_dataclass__b753741a49251a0c2568ed3b2210e68e00213788():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__checked__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__landing__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__non_neg__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            checked=__dc_gen__init__default__checked__,
            non_neg=__dc_gen__init__default__non_neg__,
            landing=__dc_gen__init__default__landing__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.checked = checked
            self.non_neg = non_neg
            self.landing = landing

        __dc_gen__set_cls_attr__(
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
                'non_neg',
                'landing',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"checked={self.checked!r}")
            parts.append(f"non_neg={self.non_neg!r}")
            if (s := __dc_gen__short_repr__(self.landing)) is not None:
                parts.append(f"landing={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a2e18eba6c4752af3f35ca626035af0b41460d6e',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('big_endian', True, True, None, True, T"
            "rue, None, False, None), 'instance', 'value', False), (('none_mask', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BytesSliceToInt'),
    ),
)
def _process_dataclass__a2e18eba6c4752af3f35ca626035af0b41460d6e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__big_endian__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__none_mask__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            big_endian=__dc_gen__init__default__big_endian__,
            none_mask=__dc_gen__init__default__none_mask__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.big_endian = big_endian
            self.none_mask = none_mask

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"big_endian={self.big_endian!r}")
            parts.append(f"none_mask={self.none_mask!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='58e610f32b509368dce84f65a8bacbac63e134aa',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('big_endian', True, True, None, True, T"
            "rue, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ("
            "(), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'BytesToInt'),
    ),
)
def _process_dataclass__58e610f32b509368dce84f65a8bacbac63e134aa():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__big_endian__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            big_endian=__dc_gen__init__default__big_endian__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.big_endian = big_endian

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"big_endian={self.big_endian!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3ad9e96839ceff828d8861f5055a4a0e887b2b2f',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('observed', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('python_call', True, True, None, True, True, None, False, None), 'instance', 'value', False)),"
            " False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,)"
            ", (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Call'),
    ),
)
def _process_dataclass__3ad9e96839ceff828d8861f5055a4a0e887b2b2f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__kw__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__python_call__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__vectorcall__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            observed=__dc_gen__init__default__observed__,
            kw=__dc_gen__init__default__kw__,
            vectorcall=__dc_gen__init__default__vectorcall__,
            python_call=__dc_gen__init__default__python_call__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.python_call = python_call

        __dc_gen__set_cls_attr__(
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
                'python_call',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"observed={self.observed!r}")
            parts.append(f"kw={self.kw!r}")
            parts.append(f"vectorcall={self.vectorcall!r}")
            parts.append(f"python_call={self.python_call!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='933f4a02b9556b1044e862669d9940f97e39359b',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('observed', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('python_call', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('window_size', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('state"
            "_addr', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('ctor', True, T"
            "rue, None, True, True, None, False, None), 'instance', 'value', False), (('is_generator', True, True, None"
            ", True, True, None, False, None), 'instance', 'value', False), (('unboxed_sig', True, True, None, True, Tr"
            "ue, None, False, None), 'instance', 'value', False), (('ret_ub_sig', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'value', False), (('ret_shape', True, True, None, True, True, None, False, None),"
            " 'instance', 'value', 'short')), False), ((False,), (), ('none',), (False, False), ((), (), False, False),"
            " (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallBound'),
    ),
)
def _process_dataclass__933f4a02b9556b1044e862669d9940f97e39359b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ctor__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__is_generator__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__kw__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__python_call__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__ret_shape__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__ret_ub_sig__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__unboxed_sig__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__vectorcall__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            observed=__dc_gen__init__default__observed__,
            kw=__dc_gen__init__default__kw__,
            vectorcall=__dc_gen__init__default__vectorcall__,
            python_call=__dc_gen__init__default__python_call__,
            window_size,
            state_addr,
            ctor=__dc_gen__init__default__ctor__,
            is_generator=__dc_gen__init__default__is_generator__,
            unboxed_sig=__dc_gen__init__default__unboxed_sig__,
            ret_ub_sig=__dc_gen__init__default__ret_ub_sig__,
            ret_shape=__dc_gen__init__default__ret_shape__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.python_call = python_call
            self.window_size = window_size
            self.state_addr = state_addr
            self.ctor = ctor
            self.is_generator = is_generator
            self.unboxed_sig = unboxed_sig
            self.ret_ub_sig = ret_ub_sig
            self.ret_shape = ret_shape

        __dc_gen__set_cls_attr__(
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
                'python_call',
                'window_size',
                'state_addr',
                'ctor',
                'is_generator',
                'unboxed_sig',
                'ret_ub_sig',
                'ret_shape',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"observed={self.observed!r}")
            parts.append(f"kw={self.kw!r}")
            parts.append(f"vectorcall={self.vectorcall!r}")
            parts.append(f"python_call={self.python_call!r}")
            parts.append(f"window_size={self.window_size!r}")
            parts.append(f"state_addr={self.state_addr!r}")
            parts.append(f"ctor={self.ctor!r}")
            parts.append(f"is_generator={self.is_generator!r}")
            parts.append(f"unboxed_sig={self.unboxed_sig!r}")
            parts.append(f"ret_ub_sig={self.ret_ub_sig!r}")
            if (s := __dc_gen__short_repr__(self.ret_shape)) is not None:
                parts.append(f"ret_shape={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dfddc9283f702811015361dda28a970e11f79123',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('observed', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('python_call', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('kind', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('func_addr', "
            "True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('sure', True, True, Non"
            "e, True, True, None, False, None), 'instance', 'value', False), (('landing', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('none',), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallBuiltin'),
    ),
)
def _process_dataclass__dfddc9283f702811015361dda28a970e11f79123():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__kw__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__landing__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__python_call__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__sure__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__vectorcall__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            observed=__dc_gen__init__default__observed__,
            kw=__dc_gen__init__default__kw__,
            vectorcall=__dc_gen__init__default__vectorcall__,
            python_call=__dc_gen__init__default__python_call__,
            kind,
            func_addr,
            sure=__dc_gen__init__default__sure__,
            landing=__dc_gen__init__default__landing__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.python_call = python_call
            self.kind = kind
            self.func_addr = func_addr
            self.sure = sure
            self.landing = landing

        __dc_gen__set_cls_attr__(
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
                'python_call',
                'kind',
                'func_addr',
                'sure',
                'landing',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"observed={self.observed!r}")
            parts.append(f"kw={self.kw!r}")
            parts.append(f"vectorcall={self.vectorcall!r}")
            parts.append(f"python_call={self.python_call!r}")
            parts.append(f"kind={self.kind!r}")
            parts.append(f"func_addr={self.func_addr!r}")
            parts.append(f"sure={self.sure!r}")
            if (s := __dc_gen__short_repr__(self.landing)) is not None:
                parts.append(f"landing={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='650bb794d17d4e6d475912df1e7b09ce521c1aff',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('observed', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('python_call', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('method', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('target', T"
            "rue, True, None, True, True, None, False, None), 'instance', 'value', False), (('pure', True, True, None, "
            "True, True, None, False, None), 'instance', 'value', False), (('mutates', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', False), (('ll_helper', True, True, None, True, True, None, False, N"
            "one), 'instance', 'value', 'or_none'), (('arg_guards', True, True, None, True, True, None, False, None), '"
            "instance', 'value', False), (('bound_descr', True, True, None, True, True, None, False, None), 'instance',"
            " 'value', 'short'), (('bound_ml', True, True, None, True, True, None, False, None), 'instance', 'value', F"
            "alse), (('landing', True, True, None, True, True, None, False, None), 'instance', 'value', 'short')), Fals"
            "e), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (No"
            "ne,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallC'),
    ),
)
def _process_dataclass__650bb794d17d4e6d475912df1e7b09ce521c1aff():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__arg_guards__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__bound_descr__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__bound_ml__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default__kw__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__landing__ = __dc_gen__spec__.fields[25].default
        __dc_gen__init__default__ll_helper__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__mutates__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__pure__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__python_call__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__target__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__vectorcall__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            observed=__dc_gen__init__default__observed__,
            kw=__dc_gen__init__default__kw__,
            vectorcall=__dc_gen__init__default__vectorcall__,
            python_call=__dc_gen__init__default__python_call__,
            method,
            target=__dc_gen__init__default__target__,
            pure=__dc_gen__init__default__pure__,
            mutates=__dc_gen__init__default__mutates__,
            ll_helper=__dc_gen__init__default__ll_helper__,
            arg_guards=__dc_gen__init__default__arg_guards__,
            bound_descr=__dc_gen__init__default__bound_descr__,
            bound_ml=__dc_gen__init__default__bound_ml__,
            landing=__dc_gen__init__default__landing__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.python_call = python_call
            self.method = method
            self.target = target
            self.pure = pure
            self.mutates = mutates
            self.ll_helper = ll_helper
            self.arg_guards = arg_guards
            self.bound_descr = bound_descr
            self.bound_ml = bound_ml
            self.landing = landing

        __dc_gen__set_cls_attr__(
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
                'python_call',
                'method',
                'target',
                'pure',
                'mutates',
                'll_helper',
                'arg_guards',
                'bound_descr',
                'bound_ml',
                'landing',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"observed={self.observed!r}")
            parts.append(f"kw={self.kw!r}")
            parts.append(f"vectorcall={self.vectorcall!r}")
            parts.append(f"python_call={self.python_call!r}")
            parts.append(f"method={self.method!r}")
            parts.append(f"target={self.target!r}")
            parts.append(f"pure={self.pure!r}")
            parts.append(f"mutates={self.mutates!r}")
            if (v := self.ll_helper) is not None:
                parts.append(f"ll_helper={v!r}")
            parts.append(f"arg_guards={self.arg_guards!r}")
            if (s := __dc_gen__short_repr__(self.bound_descr)) is not None:
                parts.append(f"bound_descr={s}")
            parts.append(f"bound_ml={self.bound_ml!r}")
            if (s := __dc_gen__short_repr__(self.landing)) is not None:
                parts.append(f"landing={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1f4f1924374ded3234c508e738b4bf0547077894',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('observed', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('python_call', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('virtual', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('bound', Tru"
            "e, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none"
            "',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallEx'),
    ),
)
def _process_dataclass__1f4f1924374ded3234c508e738b4bf0547077894():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__bound__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__kw__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__python_call__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__vectorcall__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__virtual__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            observed=__dc_gen__init__default__observed__,
            kw=__dc_gen__init__default__kw__,
            vectorcall=__dc_gen__init__default__vectorcall__,
            python_call=__dc_gen__init__default__python_call__,
            virtual=__dc_gen__init__default__virtual__,
            bound=__dc_gen__init__default__bound__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.python_call = python_call
            self.virtual = virtual
            self.bound = bound

        __dc_gen__set_cls_attr__(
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
                'python_call',
                'virtual',
                'bound',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"observed={self.observed!r}")
            parts.append(f"kw={self.kw!r}")
            parts.append(f"vectorcall={self.vectorcall!r}")
            parts.append(f"python_call={self.python_call!r}")
            parts.append(f"virtual={self.virtual!r}")
            parts.append(f"bound={self.bound!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='bbc6548122e886368729251874d38aaeeb23f774',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('func_addr', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'missing', False), (('state_addr', True, True, None, True, True, None, False, None"
            "), 'instance', 'missing', False), (('code_addr', True, True, None, True, True, None, False, None), 'instan"
            "ce', 'value', False), (('window', True, True, None, True, True, None, False, None), 'instance', 'value', F"
            "alse), (('result_kind', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('"
            "getattr_hook', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('getattr_a"
            "ddr', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('observed', True, T"
            "rue, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',),"
            " (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallGetter'),
    ),
)
def _process_dataclass__bbc6548122e886368729251874d38aaeeb23f774():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__code_addr__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__getattr_addr__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__getattr_hook__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__result_kind__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__window__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            func_addr,
            state_addr,
            code_addr=__dc_gen__init__default__code_addr__,
            window=__dc_gen__init__default__window__,
            result_kind=__dc_gen__init__default__result_kind__,
            getattr_hook=__dc_gen__init__default__getattr_hook__,
            getattr_addr=__dc_gen__init__default__getattr_addr__,
            observed=__dc_gen__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.func_addr = func_addr
            self.state_addr = state_addr
            self.code_addr = code_addr
            self.window = window
            self.result_kind = result_kind
            self.getattr_hook = getattr_hook
            self.getattr_addr = getattr_addr
            self.observed = observed

        __dc_gen__set_cls_attr__(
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
                'code_addr',
                'window',
                'result_kind',
                'getattr_hook',
                'getattr_addr',
                'observed',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"func_addr={self.func_addr!r}")
            parts.append(f"state_addr={self.state_addr!r}")
            parts.append(f"code_addr={self.code_addr!r}")
            parts.append(f"window={self.window!r}")
            parts.append(f"result_kind={self.result_kind!r}")
            parts.append(f"getattr_hook={self.getattr_hook!r}")
            parts.append(f"getattr_addr={self.getattr_addr!r}")
            parts.append(f"observed={self.observed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='deae7a942e67eb9630c0cdea899f0f77b10b7cb1',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('observed', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('python_call', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('code_addr', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('state_a"
            "ddr', True, True, None, True, True, None, False, None), 'instance', 'missing', False), (('exact', True, Tr"
            "ue, None, True, True, None, False, None), 'instance', 'missing', False), (('has_self', True, True, None, T"
            "rue, True, None, False, None), 'instance', 'value', False), (('is_function', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', False), (('self_known', True, True, None, True, True, None, Fals"
            "e, None), 'instance', 'value', False), (('is_generator', True, True, None, True, True, None, False, None),"
            " 'instance', 'value', False), (('await_coro', True, True, None, True, True, None, False, None), 'instance'"
            ", 'value', False), (('unboxed_sig', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False), (('ret_ub_sig', True, True, None, True, True, None, False, None), 'instance', 'value', False), (("
            "'ret_shape', True, True, None, True, True, None, False, None), 'instance', 'value', 'short')), False), ((F"
            "alse,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallKnown'),
    ),
)
def _process_dataclass__deae7a942e67eb9630c0cdea899f0f77b10b7cb1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__await_coro__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default__has_self__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__is_function__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__is_generator__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__kw__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__python_call__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__ret_shape__ = __dc_gen__spec__.fields[27].default
        __dc_gen__init__default__ret_ub_sig__ = __dc_gen__spec__.fields[26].default
        __dc_gen__init__default__self_known__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__unboxed_sig__ = __dc_gen__spec__.fields[25].default
        __dc_gen__init__default__vectorcall__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            observed=__dc_gen__init__default__observed__,
            kw=__dc_gen__init__default__kw__,
            vectorcall=__dc_gen__init__default__vectorcall__,
            python_call=__dc_gen__init__default__python_call__,
            code_addr,
            state_addr,
            exact,
            has_self=__dc_gen__init__default__has_self__,
            is_function=__dc_gen__init__default__is_function__,
            self_known=__dc_gen__init__default__self_known__,
            is_generator=__dc_gen__init__default__is_generator__,
            await_coro=__dc_gen__init__default__await_coro__,
            unboxed_sig=__dc_gen__init__default__unboxed_sig__,
            ret_ub_sig=__dc_gen__init__default__ret_ub_sig__,
            ret_shape=__dc_gen__init__default__ret_shape__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.python_call = python_call
            self.code_addr = code_addr
            self.state_addr = state_addr
            self.exact = exact
            self.has_self = has_self
            self.is_function = is_function
            self.self_known = self_known
            self.is_generator = is_generator
            self.await_coro = await_coro
            self.unboxed_sig = unboxed_sig
            self.ret_ub_sig = ret_ub_sig
            self.ret_shape = ret_shape

        __dc_gen__set_cls_attr__(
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
                'python_call',
                'code_addr',
                'state_addr',
                'exact',
                'has_self',
                'is_function',
                'self_known',
                'is_generator',
                'await_coro',
                'unboxed_sig',
                'ret_ub_sig',
                'ret_shape',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"observed={self.observed!r}")
            parts.append(f"kw={self.kw!r}")
            parts.append(f"vectorcall={self.vectorcall!r}")
            parts.append(f"python_call={self.python_call!r}")
            parts.append(f"code_addr={self.code_addr!r}")
            parts.append(f"state_addr={self.state_addr!r}")
            parts.append(f"exact={self.exact!r}")
            parts.append(f"has_self={self.has_self!r}")
            parts.append(f"is_function={self.is_function!r}")
            parts.append(f"self_known={self.self_known!r}")
            parts.append(f"is_generator={self.is_generator!r}")
            parts.append(f"await_coro={self.await_coro!r}")
            parts.append(f"unboxed_sig={self.unboxed_sig!r}")
            parts.append(f"ret_ub_sig={self.ret_ub_sig!r}")
            if (s := __dc_gen__short_repr__(self.ret_shape)) is not None:
                parts.append(f"ret_shape={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5d70892444ca2a6d595dc0ec5fee5100dfb52022',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('observed', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('python_call', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('wrapper', True, True, None, True, True, None, False, None), 'instance', 'missing', 'short'), (('key_cls"
            "', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((False,), (), "
            "('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallLruCache'),
    ),
)
def _process_dataclass__5d70892444ca2a6d595dc0ec5fee5100dfb52022():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__key_cls__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__kw__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__python_call__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__vectorcall__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            observed=__dc_gen__init__default__observed__,
            kw=__dc_gen__init__default__kw__,
            vectorcall=__dc_gen__init__default__vectorcall__,
            python_call=__dc_gen__init__default__python_call__,
            wrapper,
            key_cls=__dc_gen__init__default__key_cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.python_call = python_call
            self.wrapper = wrapper
            self.key_cls = key_cls

        __dc_gen__set_cls_attr__(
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
                'python_call',
                'wrapper',
                'key_cls',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"observed={self.observed!r}")
            parts.append(f"kw={self.kw!r}")
            parts.append(f"vectorcall={self.vectorcall!r}")
            parts.append(f"python_call={self.python_call!r}")
            if (s := __dc_gen__short_repr__(self.wrapper)) is not None:
                parts.append(f"wrapper={s}")
            parts.append(f"key_cls={self.key_cls!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a7796b7a510fc85ccfe7029a0fa950ad280218e9',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('owned', True, True, None, True, True, None, False,"
            " None), 'instance', 'missing', False), (('window_size', True, True, None, True, True, None, False, None), "
            "'instance', 'value', False), (('observed', True, True, None, True, True, None, False, None), 'instance', '"
            "value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), ("
            "False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallMapCtor'),
    ),
)
def _process_dataclass__a7796b7a510fc85ccfe7029a0fa950ad280218e9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__window_size__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            owned,
            window_size=__dc_gen__init__default__window_size__,
            observed=__dc_gen__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.owned = owned
            self.window_size = window_size
            self.observed = observed

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"owned={self.owned!r}")
            parts.append(f"window_size={self.window_size!r}")
            parts.append(f"observed={self.observed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b47fac58024bd6cc841a8b261fa630b6065420b5',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('observed', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('kw', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('vectorcall', True, True, None, True, True, None, False, None), 'instance', 'value'"
            ", False), (('python_call', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('ctor', True, True, None, True, True, None, False, None), 'instance', 'missing', 'short'), (('cell', Tru"
            "e, True, None, True, True, None, False, None), 'instance', 'missing', False), (('pure', True, True, None, "
            "True, True, None, False, None), 'instance', 'value', False), (('unchecked', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CallRecord'),
    ),
)
def _process_dataclass__b47fac58024bd6cc841a8b261fa630b6065420b5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__kw__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__pure__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__python_call__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__unchecked__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__vectorcall__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            observed=__dc_gen__init__default__observed__,
            kw=__dc_gen__init__default__kw__,
            vectorcall=__dc_gen__init__default__vectorcall__,
            python_call=__dc_gen__init__default__python_call__,
            ctor,
            cell,
            pure=__dc_gen__init__default__pure__,
            unchecked=__dc_gen__init__default__unchecked__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.observed = observed
            self.kw = kw
            self.vectorcall = vectorcall
            self.python_call = python_call
            self.ctor = ctor
            self.cell = cell
            self.pure = pure
            self.unchecked = unchecked

        __dc_gen__set_cls_attr__(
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
                'python_call',
                'ctor',
                'cell',
                'pure',
                'unchecked',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"observed={self.observed!r}")
            parts.append(f"kw={self.kw!r}")
            parts.append(f"vectorcall={self.vectorcall!r}")
            parts.append(f"python_call={self.python_call!r}")
            if (s := __dc_gen__short_repr__(self.ctor)) is not None:
                parts.append(f"ctor={s}")
            parts.append(f"cell={self.cell!r}")
            parts.append(f"pure={self.pure!r}")
            parts.append(f"unchecked={self.unchecked!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cbadb6fce025a2c97b8b5333189ea8a666d1fba9',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('none',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CheckBreaker'),
        ('paal.hir.ir.ops', 'IsSubclass'),
        ('paal.hir.ir.ops', 'WeakrefNew'),
    ),
)
def _process_dataclass__cbadb6fce025a2c97b8b5333189ea8a666d1fba9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7d42dcfac116b2939d754876af142dd2e7391e03',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('op', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'missing', False), (('as_bool', True, True, None, True, True, None, False, None), 'instan"
            "ce', 'value', False), (('gives_up', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False), (('observed', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('i"
            "dentity_side', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Compare'),
    ),
)
def _process_dataclass__7d42dcfac116b2939d754876af142dd2e7391e03():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__as_bool__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__gives_up__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__identity_side__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            op,
            as_bool=__dc_gen__init__default__as_bool__,
            gives_up=__dc_gen__init__default__gives_up__,
            observed=__dc_gen__init__default__observed__,
            identity_side=__dc_gen__init__default__identity_side__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.op = op
            self.as_bool = as_bool
            self.gives_up = gives_up
            self.observed = observed
            self.identity_side = identity_side

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"op={self.op!r}")
            parts.append(f"as_bool={self.as_bool!r}")
            parts.append(f"gives_up={self.gives_up!r}")
            parts.append(f"observed={self.observed!r}")
            parts.append(f"identity_side={self.identity_side!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e9570889e224537af934c43f75d066e046c860d8',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('obj', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('none',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Const'),
        ('paal.hir.ir.ops', 'GuardIs'),
    ),
)
def _process_dataclass__e9570889e224537af934c43f75d066e046c860d8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            obj,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.obj = obj

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.obj)) is not None:
                parts.append(f"obj={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='389484708a67e095626ff300dddef0beb77edec7',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('value', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ConstBool'),
        ('paal.hir.ir.ops', 'ConstInt'),
    ),
)
def _process_dataclass__389484708a67e095626ff300dddef0beb77edec7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            value,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.value = value

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"value={self.value!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f54ff565b3700328ed54449c84e1bd4aa2d2265f',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('obj', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ConstFloat'),
    ),
)
def _process_dataclass__f54ff565b3700328ed54449c84e1bd4aa2d2265f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            obj,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.obj = obj

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"obj={self.obj!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1d1d51416e6c53c6605510fdf1de54d1bf36d406',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', False), (('negate', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('key_type', True, True, None, True, True, None, False, None), 'instance"
            "', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,"
            "), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Contains'),
    ),
)
def _process_dataclass__1d1d51416e6c53c6605510fdf1de54d1bf36d406():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__key_type__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__kind__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__negate__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            kind=__dc_gen__init__default__kind__,
            negate=__dc_gen__init__default__negate__,
            key_type=__dc_gen__init__default__key_type__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind
            self.negate = negate
            self.key_type = key_type

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"kind={self.kind!r}")
            parts.append(f"negate={self.negate!r}")
            parts.append(f"key_type={self.key_type!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='929d6be2f07d7074a3b0e365aa8370329caa64b0',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('negate', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', False), (('frozen', True, True, None, True, True, None, False, N"
            "one), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, Fals"
            "e), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ContainsDictInt'),
        ('paal.hir.ir.ops', 'ContainsSetInt'),
    ),
)
def _process_dataclass__929d6be2f07d7074a3b0e365aa8370329caa64b0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__frozen__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__negate__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            negate=__dc_gen__init__default__negate__,
            frozen=__dc_gen__init__default__frozen__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.negate = negate
            self.frozen = frozen

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"negate={self.negate!r}")
            parts.append(f"frozen={self.frozen!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5e16a2ef0a9513030ffa5726f4662a9b0c7b6562',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('count', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', False), (('base', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, Fal"
            "se), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'CopyFreeVars'),
    ),
)
def _process_dataclass__5e16a2ef0a9513030ffa5726f4662a9b0c7b6562():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            count,
            base,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.count = count
            self.base = base

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"count={self.count!r}")
            parts.append(f"base={self.base!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='3f6706506513c432688e4fada14c1ac321bdaa4d',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('attr', True, True, None, True, True, None, False, "
            "None), 'instance', 'missing', False), (('offset', True, True, None, True, True, None, False, None), 'insta"
            "nce', 'missing', False), (('valid_offset', True, True, None, True, True, None, False, None), 'instance', '"
            "missing', False), (('landing', True, True, None, True, True, None, False, None), 'instance', 'value', 'sho"
            "rt'), (('consumed', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('via_"
            "object_delattr', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ("
            "(False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'DeleteField'),
    ),
)
def _process_dataclass__3f6706506513c432688e4fada14c1ac321bdaa4d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__consumed__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__landing__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__via_object_delattr__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            attr,
            offset,
            valid_offset,
            landing=__dc_gen__init__default__landing__,
            consumed=__dc_gen__init__default__consumed__,
            via_object_delattr=__dc_gen__init__default__via_object_delattr__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.attr = attr
            self.offset = offset
            self.valid_offset = valid_offset
            self.landing = landing
            self.consumed = consumed
            self.via_object_delattr = via_object_delattr

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"attr={self.attr!r}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"valid_offset={self.valid_offset!r}")
            if (s := __dc_gen__short_repr__(self.landing)) is not None:
                parts.append(f"landing={s}")
            parts.append(f"consumed={self.consumed!r}")
            parts.append(f"via_object_delattr={self.via_object_delattr!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='74d32ed9a55c80542a1585f52c45da12c2d0f37c',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('key_type', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'value', False), (('frozen', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, Fa"
            "lse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'DictGet'),
    ),
)
def _process_dataclass__74d32ed9a55c80542a1585f52c45da12c2d0f37c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__frozen__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__key_type__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            key_type=__dc_gen__init__default__key_type__,
            frozen=__dc_gen__init__default__frozen__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.key_type = key_type
            self.frozen = frozen

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"key_type={self.key_type!r}")
            parts.append(f"frozen={self.frozen!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='26bfe6149fc7a668fc1e710a42b90ddbcd95ecd4',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('landing', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', 'short'), (('key_type', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'value', False), (('frozen', True, True, None, True, True, None, False, None), 'ins"
            "tance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (F"
            "alse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'DictItem'),
    ),
)
def _process_dataclass__26bfe6149fc7a668fc1e710a42b90ddbcd95ecd4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__frozen__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__key_type__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__landing__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            landing=__dc_gen__init__default__landing__,
            key_type=__dc_gen__init__default__key_type__,
            frozen=__dc_gen__init__default__frozen__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.landing = landing
            self.key_type = key_type
            self.frozen = frozen

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.landing)) is not None:
                parts.append(f"landing={s}")
            parts.append(f"key_type={self.key_type!r}")
            parts.append(f"frozen={self.frozen!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='cc981e0484633020a0317d2488564266e56a6e38',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('mode', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('frozen', True, True, None, True, True, None, False, N"
            "one), 'instance', 'value', False), (('negate', True, True, None, True, True, None, False, None), 'instance"
            "', 'value', False), (('k0_cls', True, True, None, True, True, None, False, None), 'instance', 'value', Fal"
            "se), (('k1_cls', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ("
            "(False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,))"
            ")"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'DictLookupTuple2'),
    ),
)
def _process_dataclass__cc981e0484633020a0317d2488564266e56a6e38():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__frozen__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__k0_cls__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__k1_cls__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__negate__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            mode,
            frozen=__dc_gen__init__default__frozen__,
            negate=__dc_gen__init__default__negate__,
            k0_cls=__dc_gen__init__default__k0_cls__,
            k1_cls=__dc_gen__init__default__k1_cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.mode = mode
            self.frozen = frozen
            self.negate = negate
            self.k0_cls = k0_cls
            self.k1_cls = k1_cls

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"mode={self.mode!r}")
            parts.append(f"frozen={self.frozen!r}")
            parts.append(f"negate={self.negate!r}")
            parts.append(f"k0_cls={self.k0_cls!r}")
            parts.append(f"k1_cls={self.k1_cls!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b3de4f2b115931f99150f195ff060ab456f61731',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('has_default', True, True, None, True, "
            "True, None, False, None), 'instance', 'value', False), (('key_type', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'DictPop'),
    ),
)
def _process_dataclass__b3de4f2b115931f99150f195ff060ab456f61731():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__has_default__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__key_type__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            has_default=__dc_gen__init__default__has_default__,
            key_type=__dc_gen__init__default__key_type__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.has_default = has_default
            self.key_type = key_type

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"has_default={self.has_default!r}")
            parts.append(f"key_type={self.key_type!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a35a8c618fe297b9c94c624ec3b74b947a04c55a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('index', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ExtractOut'),
        ('paal.hir.ir.ops', 'LoadLocal'),
        ('paal.hir.ir.ops', 'MaterializeLocal'),
        ('paal.hir.ir.ops', 'StoreLocal'),
        ('paal.hir.ir.ops', 'SwapLocal'),
        ('paal.hir.ir.ops', 'UnpackItem'),
    ),
)
def _process_dataclass__a35a8c618fe297b9c94c624ec3b74b947a04c55a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            index,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.index = index

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"index={self.index!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6e949bdeee44f52cba629a5958f63d7cb17ebe88',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('cond', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'FloatCompare'),
        ('paal.hir.ir.ops', 'IntCompare'),
        ('paal.hir.ir.ops', 'SetCompare'),
    ),
)
def _process_dataclass__6e949bdeee44f52cba629a5958f63d7cb17ebe88():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            cond,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cond = cond

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"cond={self.cond!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='13a40e92b370fae1f82ac8ca45f4f1824fddb1e8',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('frameless_ok', True, True, None, True, True, None,"
            " False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), Fa"
            "lse, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Generic'),
    ),
)
def _process_dataclass__13a40e92b370fae1f82ac8ca45f4f1824fddb1e8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__frameless_ok__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            frameless_ok=__dc_gen__init__default__frameless_ok__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.frameless_ok = frameless_ok

        __dc_gen__set_cls_attr__(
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
                'frameless_ok',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"frameless_ok={self.frameless_ok!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='425d07065d5bc099800bd4435a8141cd7814a610',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('attr', True, True, None, True, True, None, False, "
            "None), 'instance', 'missing', False), (('window_size', True, True, None, True, True, None, False, None), '"
            "instance', 'missing', False), (('next_offset', True, True, None, True, True, None, False, None), 'instance"
            "', 'missing', False), (('observed', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,)"
            ", (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GetAttrDefault'),
    ),
)
def _process_dataclass__425d07065d5bc099800bd4435a8141cd7814a610():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            attr,
            window_size,
            next_offset,
            observed=__dc_gen__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.attr = attr
            self.window_size = window_size
            self.next_offset = next_offset
            self.observed = observed

        __dc_gen__set_cls_attr__(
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
                'window_size',
                'next_offset',
                'observed',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"attr={self.attr!r}")
            parts.append(f"window_size={self.window_size!r}")
            parts.append(f"next_offset={self.next_offset!r}")
            parts.append(f"observed={self.observed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b4572fc1c913c5938e8250a3f863f1a510829ef7',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GetIter'),
    ),
)
def _process_dataclass__b4572fc1c913c5938e8250a3f863f1a510829ef7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            kind,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"kind={self.kind!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='270a635a04d9b1b15dcdf835467c0bd1fce5f117',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('func', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardCFunction'),
    ),
)
def _process_dataclass__270a635a04d9b1b15dcdf835467c0bd1fce5f117():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__func__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            func=__dc_gen__init__default__func__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.func = func

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.func)) is not None:
                parts.append(f"func={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='311595dae66667c80164aaaf89ae9c4061adfa02',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('cell', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', 'short'), (('obj', True, True, None, True, True, None, False, None"
            "), 'instance', 'value', 'short')), False), ((False,), (), ('none',), (False, False), ((), (), False, False"
            "), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardCell'),
    ),
)
def _process_dataclass__311595dae66667c80164aaaf89ae9c4061adfa02():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cell__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__obj__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            cell=__dc_gen__init__default__cell__,
            obj=__dc_gen__init__default__obj__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cell = cell
            self.obj = obj

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.cell)) is not None:
                parts.append(f"cell={s}")
            if (s := __dc_gen__short_repr__(self.obj)) is not None:
                parts.append(f"obj={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ba00359a6102a972d637a39e2f1a125a5d0ccf80',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('version', True, True, None, True, True"
            ", None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardClassVersion'),
    ),
)
def _process_dataclass__ba00359a6102a972d637a39e2f1a125a5d0ccf80():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            version,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.version = version

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"version={self.version!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f7f6a33e2c2ed20f78f717875b4d323aaccc596f',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True,"
            " None, False, None), 'instance', 'missing', False), (('valid_offset', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('obj', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'value', 'short')), False), ((False,), (), ('none',), (False, False), ((), (), False, False), ()"
            ", (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardFieldIs'),
    ),
)
def _process_dataclass__f7f6a33e2c2ed20f78f717875b4d323aaccc596f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__obj__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            offset,
            valid_offset,
            obj=__dc_gen__init__default__obj__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset
            self.valid_offset = valid_offset
            self.obj = obj

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"valid_offset={self.valid_offset!r}")
            if (s := __dc_gen__short_repr__(self.obj)) is not None:
                parts.append(f"obj={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='46d3b6a93087c20d38bb76dff48d368a8dac75e4',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('func', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', 'short'), (('version', True, True, None, True, True, None, False"
            ", None), 'instance', 'missing', False), (('code', True, True, None, True, True, None, False, None), 'insta"
            "nce', 'missing', 'short'), (('defaults', True, True, None, True, True, None, False, None), 'instance', 'mi"
            "ssing', 'short'), (('kwdefaults', True, True, None, True, True, None, False, None), 'instance', 'value', '"
            "short'), (('own', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), "
            "((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)"
            "))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardFunction'),
    ),
)
def _process_dataclass__46d3b6a93087c20d38bb76dff48d368a8dac75e4():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__kwdefaults__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__own__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            func,
            version,
            code,
            defaults,
            kwdefaults=__dc_gen__init__default__kwdefaults__,
            own=__dc_gen__init__default__own__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.func = func
            self.version = version
            self.code = code
            self.defaults = defaults
            self.kwdefaults = kwdefaults
            self.own = own

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.func)) is not None:
                parts.append(f"func={s}")
            parts.append(f"version={self.version!r}")
            if (s := __dc_gen__short_repr__(self.code)) is not None:
                parts.append(f"code={s}")
            if (s := __dc_gen__short_repr__(self.defaults)) is not None:
                parts.append(f"defaults={s}")
            if (s := __dc_gen__short_repr__(self.kwdefaults)) is not None:
                parts.append(f"kwdefaults={s}")
            parts.append(f"own={self.own!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='afb0e523fdcf733a249e138680cf53503b88057a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('global_name', True, True, None, True, "
            "True, None, False, None), 'instance', 'missing', False), (('obj', True, True, None, True, True, None, Fals"
            "e, None), 'instance', 'missing', 'short'), (('globals', True, True, None, True, True, None, False, None), "
            "'instance', 'missing', 'short'), (('builtins', True, True, None, True, True, None, False, None), 'instance"
            "', 'missing', 'short'), (('own', True, True, None, True, True, None, False, None), 'instance', 'value', Fa"
            "lse)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), ("
            "None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardGlobal'),
    ),
)
def _process_dataclass__afb0e523fdcf733a249e138680cf53503b88057a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__own__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            global_name,
            obj,
            globals,
            builtins,
            own=__dc_gen__init__default__own__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.global_name = global_name
            self.obj = obj
            self.globals = globals
            self.builtins = builtins
            self.own = own

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"global_name={self.global_name!r}")
            if (s := __dc_gen__short_repr__(self.obj)) is not None:
                parts.append(f"obj={s}")
            if (s := __dc_gen__short_repr__(self.globals)) is not None:
                parts.append(f"globals={s}")
            if (s := __dc_gen__short_repr__(self.builtins)) is not None:
                parts.append(f"builtins={s}")
            parts.append(f"own={self.own!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='861333e3447749287db4f2f68cf02717ac94e4b5',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardNoDict'),
    ),
)
def _process_dataclass__861333e3447749287db4f2f68cf02717ac94e4b5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__offset__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            offset=__dc_gen__init__default__offset__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"offset={self.offset!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='934f6268ccaf8971ee219e35d98cb6ee57fbbcfe',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('size', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardTupleLen'),
        ('paal.hir.ir.ops', 'IntListCheckLen'),
        ('paal.hir.ir.ops', 'UnpackList'),
    ),
)
def _process_dataclass__934f6268ccaf8971ee219e35d98cb6ee57fbbcfe():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            size,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.size = size

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"size={self.size!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2305aa1dcfdd4e639f42e9370b888812f84a3cba',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('cls', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'missing', False), (('version', True, True, None, True, True, None, False, N"
            "one), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, Fa"
            "lse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardType'),
        ('paal.hir.ir.ops', 'IsTypeVersion'),
    ),
)
def _process_dataclass__2305aa1dcfdd4e639f42e9370b888812f84a3cba():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            cls,
            version,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cls = cls
            self.version = version

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"cls={self.cls!r}")
            parts.append(f"version={self.version!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='f818fba2dc6c5ccccbde945d7d7353adb6a04bac',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('cls', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'missing', False), (('keys_version', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'missing', False), (('valid_offset', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), 'instance',"
            " 'value', False), (('managed_dict', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,)"
            ", (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardUnshadowed'),
    ),
)
def _process_dataclass__f818fba2dc6c5ccccbde945d7d7353adb6a04bac():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attr__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__managed_dict__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            cls,
            keys_version,
            valid_offset,
            attr=__dc_gen__init__default__attr__,
            managed_dict=__dc_gen__init__default__managed_dict__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cls = cls
            self.keys_version = keys_version
            self.valid_offset = valid_offset
            self.attr = attr
            self.managed_dict = managed_dict

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"cls={self.cls!r}")
            parts.append(f"keys_version={self.keys_version!r}")
            parts.append(f"valid_offset={self.valid_offset!r}")
            parts.append(f"attr={self.attr!r}")
            parts.append(f"managed_dict={self.managed_dict!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d59ba4662c2c2476489df46d6a1b710a1329c1cd',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('base', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('attr', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'missing', False), (('kind', True, True, None, True, True, None, False, None), 'instance',"
            " 'missing', False), (('offset', True, True, None, True, True, None, False, None), 'instance', 'value', Fal"
            "se), (('member_kind', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('me"
            "thod_func', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('versions',"
            " True, True, None, True, True, None, False, None), 'instance', 'value', False), (('mask', True, True, None"
            ", True, True, None, False, None), 'instance', 'value', False), (('extra_checks', True, True, None, True, T"
            "rue, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ("
            "(), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'GuardVersionSet'),
    ),
)
def _process_dataclass__d59ba4662c2c2476489df46d6a1b710a1329c1cd():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__extra_checks__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__mask__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__member_kind__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__method_func__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__offset__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__versions__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            base,
            attr,
            kind,
            offset=__dc_gen__init__default__offset__,
            member_kind=__dc_gen__init__default__member_kind__,
            method_func=__dc_gen__init__default__method_func__,
            versions=__dc_gen__init__default__versions__,
            mask=__dc_gen__init__default__mask__,
            extra_checks=__dc_gen__init__default__extra_checks__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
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

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"base={self.base!r}")
            parts.append(f"attr={self.attr!r}")
            parts.append(f"kind={self.kind!r}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"member_kind={self.member_kind!r}")
            if (s := __dc_gen__short_repr__(self.method_func)) is not None:
                parts.append(f"method_func={s}")
            parts.append(f"versions={self.versions!r}")
            parts.append(f"mask={self.mask!r}")
            parts.append(f"extra_checks={self.extra_checks!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='eac9c8fd96f5396e7a8cc4770a5eed9a1b61abae',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('checked', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntAbs'),
    ),
)
def _process_dataclass__eac9c8fd96f5396e7a8cc4770a5eed9a1b61abae():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__checked__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            checked=__dc_gen__init__default__checked__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.checked = checked

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"checked={self.checked!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='54ace0f844350c6f05892f61fe6634a16331b8b9',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('op', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'missing', False), (('checked', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'value', False), (('wrapping', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('u32_shift', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False), (('u32_wrap', True, True, None, True, True, None, False, None), 'instance', 'value', False)), Fal"
            "se), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (N"
            "one,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntBinary'),
    ),
)
def _process_dataclass__54ace0f844350c6f05892f61fe6634a16331b8b9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__checked__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__u32_shift__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__u32_wrap__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__wrapping__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            op,
            checked=__dc_gen__init__default__checked__,
            wrapping=__dc_gen__init__default__wrapping__,
            u32_shift=__dc_gen__init__default__u32_shift__,
            u32_wrap=__dc_gen__init__default__u32_wrap__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.op = op
            self.checked = checked
            self.wrapping = wrapping
            self.u32_shift = u32_shift
            self.u32_wrap = u32_wrap

        __dc_gen__set_cls_attr__(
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
                'wrapping',
                'u32_shift',
                'u32_wrap',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"op={self.op!r}")
            parts.append(f"checked={self.checked!r}")
            parts.append(f"wrapping={self.wrapping!r}")
            parts.append(f"u32_shift={self.u32_shift!r}")
            parts.append(f"u32_wrap={self.u32_wrap!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='58ef7877962ba8d108f7494df2fa88e0396a93a6',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('unboxed', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntBitCount'),
        ('paal.hir.ir.ops', 'IntBitLength'),
    ),
)
def _process_dataclass__58ef7877962ba8d108f7494df2fa88e0396a93a6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__unboxed__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            unboxed=__dc_gen__init__default__unboxed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.unboxed = unboxed

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"unboxed={self.unboxed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a85a6c892246b296427a03b1667631189d7370e5',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('cond', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('cls_l', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'value', False), (('cls_r', True, True, None, True, True, None, False, None), 'instance',"
            " 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,),"
            " (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntCompareObj'),
    ),
)
def _process_dataclass__a85a6c892246b296427a03b1667631189d7370e5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cls_l__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__cls_r__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            cond,
            cls_l=__dc_gen__init__default__cls_l__,
            cls_r=__dc_gen__init__default__cls_r__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cond = cond
            self.cls_l = cls_l
            self.cls_r = cls_r

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"cond={self.cond!r}")
            parts.append(f"cls_l={self.cls_l!r}")
            parts.append(f"cls_r={self.cls_r!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7f28aeb1b5049e1b9f86d84c493739f63ca9eede',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('is_float', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntListAppend'),
        ('paal.hir.ir.ops', 'IntListPop'),
    ),
)
def _process_dataclass__7f28aeb1b5049e1b9f86d84c493739f63ca9eede():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__is_float__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            is_float=__dc_gen__init__default__is_float__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.is_float = is_float

        __dc_gen__set_cls_attr__(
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
                'is_float',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"is_float={self.is_float!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='64a949b2667013bdbe8baf53edf3b9df58d8b7d2',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('checked', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', False), (('non_neg', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', False), (('is_float', True, True, None, True, True, None, False, None), 'inst"
            "ance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (Fa"
            "lse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntListItem'),
        ('paal.hir.ir.ops', 'IntListStore'),
    ),
)
def _process_dataclass__64a949b2667013bdbe8baf53edf3b9df58d8b7d2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__checked__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__is_float__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__non_neg__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            checked=__dc_gen__init__default__checked__,
            non_neg=__dc_gen__init__default__non_neg__,
            is_float=__dc_gen__init__default__is_float__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.checked = checked
            self.non_neg = non_neg
            self.is_float = is_float

        __dc_gen__set_cls_attr__(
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
                'non_neg',
                'is_float',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"checked={self.checked!r}")
            parts.append(f"non_neg={self.non_neg!r}")
            parts.append(f"is_float={self.is_float!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d5d14c5f7b62a73119c57a74c0a4597319c5a2db',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('is_float', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, Fa"
            "lse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntListReduce'),
    ),
)
def _process_dataclass__d5d14c5f7b62a73119c57a74c0a4597319c5a2db():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__is_float__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            kind,
            is_float=__dc_gen__init__default__is_float__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind
            self.is_float = is_float

        __dc_gen__set_cls_attr__(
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
                'is_float',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"kind={self.kind!r}")
            parts.append(f"is_float={self.is_float!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a0f1c272c8a18a7ab9cd7f0f06abe8941e6bd4a1',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('mask', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntMask'),
    ),
)
def _process_dataclass__a0f1c272c8a18a7ab9cd7f0f06abe8941e6bd4a1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            mask,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.mask = mask

        __dc_gen__set_cls_attr__(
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
                'mask',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"mask={self.mask!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5f5ea46ff2e6b890c120d7ca99d1e2ce70006d62',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('exact', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntToFloat'),
    ),
)
def _process_dataclass__5f5ea46ff2e6b890c120d7ca99d1e2ce70006d62():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__exact__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            exact=__dc_gen__init__default__exact__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.exact = exact

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"exact={self.exact!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a03e02a6372498cf3c062eb867bd316db517a567',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('mode', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('steps', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'missing', False), (('always_wide', True, True, None, True, True, None, False, None), 'in"
            "stance', 'value', False), (('can_leave', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (Fa"
            "lse,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IntWideChain'),
    ),
)
def _process_dataclass__a03e02a6372498cf3c062eb867bd316db517a567():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__always_wide__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__can_leave__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            mode,
            steps,
            always_wide=__dc_gen__init__default__always_wide__,
            can_leave=__dc_gen__init__default__can_leave__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.mode = mode
            self.steps = steps
            self.always_wide = always_wide
            self.can_leave = can_leave

        __dc_gen__set_cls_attr__(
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
                'steps',
                'always_wide',
                'can_leave',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"mode={self.mode!r}")
            parts.append(f"steps={self.steps!r}")
            parts.append(f"always_wide={self.always_wide!r}")
            parts.append(f"can_leave={self.can_leave!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='862ce510e17519a456a738c9347390b97e0031ca',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('cached', True, True, None, True, True, None, False"
            ", None), 'instance', 'value', False), (('abc_cached', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'value', False), (('exact_types', True, True, None, True, True, None, False, None), 'instance', "
            "'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), "
            "(False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IsInstance'),
    ),
)
def _process_dataclass__862ce510e17519a456a738c9347390b97e0031ca():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__abc_cached__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__cached__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__exact_types__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            cached=__dc_gen__init__default__cached__,
            abc_cached=__dc_gen__init__default__abc_cached__,
            exact_types=__dc_gen__init__default__exact_types__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.cached = cached
            self.abc_cached = abc_cached
            self.exact_types = exact_types

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"cached={self.cached!r}")
            parts.append(f"abc_cached={self.abc_cached!r}")
            parts.append(f"exact_types={self.exact_types!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c5bc4c289796b7005814d6d8e738cd98421247b2',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('cached', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', False), (('abc_cached', True, True, None, True, True, None, Fals"
            "e, None), 'instance', 'value', False), (('exact_types', True, True, None, True, True, None, False, None), "
            "'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), ()"
            ", (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'IsInstanceKnown'),
    ),
)
def _process_dataclass__c5bc4c289796b7005814d6d8e738cd98421247b2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__abc_cached__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__cached__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__exact_types__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            cached=__dc_gen__init__default__cached__,
            abc_cached=__dc_gen__init__default__abc_cached__,
            exact_types=__dc_gen__init__default__exact_types__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cached = cached
            self.abc_cached = abc_cached
            self.exact_types = exact_types

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"cached={self.cached!r}")
            parts.append(f"abc_cached={self.abc_cached!r}")
            parts.append(f"exact_types={self.exact_types!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e15e3cb32991e577cef7e834572e3754b292df8b',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', False), (('borrowed', True, True, None, True, True, None, False, N"
            "one), 'instance', 'value', False), (('non_neg', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('landing', True, True, None, True, True, None, False, None), 'instance', 'value', '"
            "short')), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,)"
            ", (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Item'),
    ),
)
def _process_dataclass__e15e3cb32991e577cef7e834572e3754b292df8b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__borrowed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__kind__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__landing__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__non_neg__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            kind=__dc_gen__init__default__kind__,
            borrowed=__dc_gen__init__default__borrowed__,
            non_neg=__dc_gen__init__default__non_neg__,
            landing=__dc_gen__init__default__landing__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind
            self.borrowed = borrowed
            self.non_neg = non_neg
            self.landing = landing

        __dc_gen__set_cls_attr__(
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
                'non_neg',
                'landing',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"kind={self.kind!r}")
            parts.append(f"borrowed={self.borrowed!r}")
            parts.append(f"non_neg={self.non_neg!r}")
            if (s := __dc_gen__short_repr__(self.landing)) is not None:
                parts.append(f"landing={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ee697dcabf4b20289d689c896cd5c4bb5ccdcc9d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('entry', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('level', True, True, None, True, False, None, False, None), 'instance', 'missing', False), (('last"
            "i', True, True, None, True, False, None, False, None), 'instance', 'missing', 'or_none'), (('exc_value', T"
            "rue, True, None, True, False, None, False, None), 'instance', 'value', False), (('exc_needs_int', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), "
            "(False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Landing'),
    ),
)
def _process_dataclass__ee697dcabf4b20289d689c896cd5c4bb5ccdcc9d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__exc_needs_int__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__exc_value__ = __dc_gen__spec__.fields[3].default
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
                    self.entry == other.entry and
                    self.level == other.level and
                    self.lasti == other.lasti and
                    self.exc_value == other.exc_value and
                    self.exc_needs_int == other.exc_needs_int
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('entry', 'level', 'lasti', 'exc_value', 'exc_needs_int'))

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
                self.entry,
                self.level,
                self.lasti,
                self.exc_value,
                self.exc_needs_int,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            entry,
            level,
            lasti,
            exc_value=__dc_gen__init__default__exc_value__,
            exc_needs_int=__dc_gen__init__default__exc_needs_int__,
        ):
            __dc_gen__object_setattr__(self, 'entry', entry)
            __dc_gen__object_setattr__(self, 'level', level)
            __dc_gen__object_setattr__(self, 'lasti', lasti)
            __dc_gen__object_setattr__(self, 'exc_value', exc_value)
            __dc_gen__object_setattr__(self, 'exc_needs_int', exc_needs_int)

        __dc_gen__set_cls_attr__(
            __class__,
            '__init__',
            __init__,
            'skip',
            set_qualname=True,
            annotation_fields=(
                'entry',
                'level',
                'lasti',
                'exc_value',
                'exc_needs_int',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.entry)) is not None:
                parts.append(f"entry={s}")
            parts.append(f"level={self.level!r}")
            if (v := self.lasti) is not None:
                parts.append(f"lasti={v!r}")
            parts.append(f"exc_value={self.exc_value!r}")
            parts.append(f"exc_needs_int={self.exc_needs_int!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b0066c6312a60378402ebae99f92cb1dd1a03ae8',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('names', True, True, None, True, True, None, False,"
            " None), 'instance', 'missing', False), (('pops', True, True, None, True, True, None, False, None), 'instan"
            "ce', 'missing', False), (('gives_up', True, True, None, True, True, None, False, None), 'instance', 'value"
            "', False), (('observed', True, True, None, True, True, None, False, None), 'instance', 'value', False)), F"
            "alse), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), "
            "(None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Leaf'),
    ),
)
def _process_dataclass__b0066c6312a60378402ebae99f92cb1dd1a03ae8():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__gives_up__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            names,
            pops,
            gives_up=__dc_gen__init__default__gives_up__,
            observed=__dc_gen__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.names = names
            self.pops = pops
            self.gives_up = gives_up
            self.observed = observed

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"names={self.names!r}")
            parts.append(f"pops={self.pops!r}")
            parts.append(f"gives_up={self.gives_up!r}")
            parts.append(f"observed={self.observed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9b5ceea9401b17f28f90c9bb12cb8dd56a13a6aa',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), ()"
            ", False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Length'),
        ('paal.hir.ir.ops', 'Ord'),
        ('paal.hir.ir.ops', 'Truth'),
        ('paal.hir.ir.ops', 'VirtualEnumIter'),
    ),
)
def _process_dataclass__9b5ceea9401b17f28f90c9bb12cb8dd56a13a6aa():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__kind__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            kind=__dc_gen__init__default__kind__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"kind={self.kind!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='45147a61664575a86319507d58a5941e07a230d5',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True,"
            " None, False, None), 'instance', 'missing', False), (('valid_offset', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), '"
            "instance', 'value', False), (('managed_dict', True, True, None, True, True, None, False, None), 'instance'"
            ", 'value', False), (('has_default', True, True, None, True, True, None, False, None), 'instance', 'value',"
            " False), (('default', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('"
            "landing', True, True, None, True, True, None, False, None), 'instance', 'value', 'short'), (('cold_attr', "
            "True, True, None, True, True, None, False, None), 'instance', 'value', False), (('cold_instr', True, True,"
            " None, True, True, None, False, None), 'instance', 'value', 'short'), (('cold_method_form', True, True, No"
            "ne, True, True, None, False, None), 'instance', 'value', False), (('cold_next_offset', True, True, None, T"
            "rue, True, None, False, None), 'instance', 'value', False), (('keys_version', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', False), (('cls', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False)"
            ", (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadField'),
    ),
)
def _process_dataclass__45147a61664575a86319507d58a5941e07a230d5():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attr__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[24].default
        __dc_gen__init__default__cold_attr__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__cold_instr__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__cold_method_form__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__cold_next_offset__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__default__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__has_default__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__keys_version__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__landing__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__managed_dict__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            offset,
            valid_offset,
            attr=__dc_gen__init__default__attr__,
            managed_dict=__dc_gen__init__default__managed_dict__,
            has_default=__dc_gen__init__default__has_default__,
            default=__dc_gen__init__default__default__,
            landing=__dc_gen__init__default__landing__,
            cold_attr=__dc_gen__init__default__cold_attr__,
            cold_instr=__dc_gen__init__default__cold_instr__,
            cold_method_form=__dc_gen__init__default__cold_method_form__,
            cold_next_offset=__dc_gen__init__default__cold_next_offset__,
            keys_version=__dc_gen__init__default__keys_version__,
            cls=__dc_gen__init__default__cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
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

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"valid_offset={self.valid_offset!r}")
            parts.append(f"attr={self.attr!r}")
            parts.append(f"managed_dict={self.managed_dict!r}")
            parts.append(f"has_default={self.has_default!r}")
            if (s := __dc_gen__short_repr__(self.default)) is not None:
                parts.append(f"default={s}")
            if (s := __dc_gen__short_repr__(self.landing)) is not None:
                parts.append(f"landing={s}")
            parts.append(f"cold_attr={self.cold_attr!r}")
            if (s := __dc_gen__short_repr__(self.cold_instr)) is not None:
                parts.append(f"cold_instr={s}")
            parts.append(f"cold_method_form={self.cold_method_form!r}")
            parts.append(f"cold_next_offset={self.cold_next_offset!r}")
            parts.append(f"keys_version={self.keys_version!r}")
            parts.append(f"cls={self.cls!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9dc6bc3c7c26fc17af9acb4aac5cc3078ff7e359',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('attr', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('getter_addr', True, True, None, True, True, None, Fal"
            "se, None), 'instance', 'missing', False), (('closure_addr', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, Fals"
            "e), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadGetSet'),
    ),
)
def _process_dataclass__9dc6bc3c7c26fc17af9acb4aac5cc3078ff7e359():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            attr,
            getter_addr,
            closure_addr,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.attr = attr
            self.getter_addr = getter_addr
            self.closure_addr = closure_addr

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"attr={self.attr!r}")
            parts.append(f"getter_addr={self.getter_addr!r}")
            parts.append(f"closure_addr={self.closure_addr!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8da124db30f1fb717a9aab695a56a94218011a98',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True,"
            " None, False, None), 'instance', 'missing', False), (('kind', True, True, None, True, True, None, False, N"
            "one), 'instance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), 'instance"
            "', 'value', False), (('cls', True, True, None, True, True, None, False, None), 'instance', 'value', False)"
            "), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None"
            ",), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadMember'),
    ),
)
def _process_dataclass__8da124db30f1fb717a9aab695a56a94218011a98():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attr__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            offset,
            kind,
            attr=__dc_gen__init__default__attr__,
            cls=__dc_gen__init__default__cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset
            self.kind = kind
            self.attr = attr
            self.cls = cls

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"kind={self.kind!r}")
            parts.append(f"attr={self.attr!r}")
            parts.append(f"cls={self.cls!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='b993d12feaeeea8a5f4cba59ea1324ebff509c2b',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('depth', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', False), (('non_null', True, True, None, True, True, None, False"
            ", None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, F"
            "alse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadStack'),
    ),
)
def _process_dataclass__b993d12feaeeea8a5f4cba59ea1324ebff509c2b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__non_null__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            depth,
            non_null=__dc_gen__init__default__non_null__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.depth = depth
            self.non_null = non_null

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"depth={self.depth!r}")
            parts.append(f"non_null={self.non_null!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='0bf34c708bf0576c098d77529c4fedd089bc901f',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('index', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', False), (('borrowed', True, True, None, True, True, None, False"
            ", None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, F"
            "alse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadTupleItem'),
        ('paal.hir.ir.ops', 'TupleItem'),
    ),
)
def _process_dataclass__0bf34c708bf0576c098d77529c4fedd089bc901f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__borrowed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            index,
            borrowed=__dc_gen__init__default__borrowed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.index = index
            self.borrowed = borrowed

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"index={self.index!r}")
            parts.append(f"borrowed={self.borrowed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a6406dd83d1192be68f1de4fab453ac448c7cc5c',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('qualname', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'LoadTypeName'),
    ),
)
def _process_dataclass__a6406dd83d1192be68f1de4fab453ac448c7cc5c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__qualname__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            qualname=__dc_gen__init__default__qualname__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.qualname = qualname

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"qualname={self.qualname!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='be53f9db5dd8b0e32807b8686555aeb8f1297694',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('func', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', 'short')), False), ((False,), (), ('none',), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'MakeBoundMethod'),
    ),
)
def _process_dataclass__be53f9db5dd8b0e32807b8686555aeb8f1297694():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            func,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.func = func

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.func)) is not None:
                parts.append(f"func={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c11d27829737aea604713cdc77329615f85b3dc1',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('shim', True, True, None, True, True, None, False, "
            "None), 'instance', 'missing', False), (('gives_up', True, True, None, True, True, None, False, None), 'ins"
            "tance', 'value', False), (('observed', True, True, None, True, True, None, False, None), 'instance', 'valu"
            "e', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (Fals"
            "e,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'MakeContainer'),
    ),
)
def _process_dataclass__c11d27829737aea604713cdc77329615f85b3dc1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__gives_up__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            shim,
            gives_up=__dc_gen__init__default__gives_up__,
            observed=__dc_gen__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.shim = shim
            self.gives_up = gives_up
            self.observed = observed

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"shim={self.shim!r}")
            parts.append(f"gives_up={self.gives_up!r}")
            parts.append(f"observed={self.observed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9a49faeebd6bc85bb246c4de954b55eecef16233',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('func', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', 'short'), (('state_addr', True, True, None, True, True, None, Fals"
            "e, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, "
            "False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'MakeGen1'),
    ),
)
def _process_dataclass__9a49faeebd6bc85bb246c4de954b55eecef16233():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__func__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__state_addr__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            func=__dc_gen__init__default__func__,
            state_addr=__dc_gen__init__default__state_addr__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.func = func
            self.state_addr = state_addr

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.func)) is not None:
                parts.append(f"func={s}")
            parts.append(f"state_addr={self.state_addr!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a612cc6a87b0bfadc4450777b684b18e49007427',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('window_size', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', False), (('next_offset', True, True, None, True, True, None, False, N"
            "one), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False, None), 'inst"
            "ance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (Fa"
            "lse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ObjectGetAttr'),
    ),
)
def _process_dataclass__a612cc6a87b0bfadc4450777b684b18e49007427():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            window_size,
            next_offset,
            observed=__dc_gen__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.instr = instr
            self.window_size = window_size
            self.next_offset = next_offset
            self.observed = observed

        __dc_gen__set_cls_attr__(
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
                'window_size',
                'next_offset',
                'observed',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"window_size={self.window_size!r}")
            parts.append(f"next_offset={self.next_offset!r}")
            parts.append(f"observed={self.observed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ba21a2bc51fdc05031726995c7f4df43cbdf3a0d',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('slot', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('check_no_dict', True, True, None, True, True, None, F"
            "alse, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), Fals"
            "e, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ObjectLock'),
    ),
)
def _process_dataclass__ba21a2bc51fdc05031726995c7f4df43cbdf3a0d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__check_no_dict__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            slot,
            check_no_dict=__dc_gen__init__default__check_no_dict__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.slot = slot
            self.check_no_dict = check_no_dict

        __dc_gen__set_cls_attr__(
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
                'check_no_dict',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"slot={self.slot!r}")
            parts.append(f"check_no_dict={self.check_no_dict!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6f7900957dfc489f96fbaa92d515e1dc3eacf014',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('mode', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', False), (('negate', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False)"
            ", (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'PolyEq'),
    ),
)
def _process_dataclass__6f7900957dfc489f96fbaa92d515e1dc3eacf014():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__mode__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__negate__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            mode=__dc_gen__init__default__mode__,
            negate=__dc_gen__init__default__negate__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.mode = mode
            self.negate = negate

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"mode={self.mode!r}")
            parts.append(f"negate={self.negate!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='009d11382572bb2d14d3a3cfeeae25ee7963eac2',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('next_offset', True, True, None, True, "
            "True, None, False, None), 'instance', 'missing', False)), False), ((False,), (), ('none',), (False, False)"
            ", ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'PopExcept'),
    ),
)
def _process_dataclass__009d11382572bb2d14d3a3cfeeae25ee7963eac2():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            next_offset,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.next_offset = next_offset

        __dc_gen__set_cls_attr__(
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
                'next_offset',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"next_offset={self.next_offset!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='29d1056c29c1f3534b31d298b5ae804ce032405b',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('global_name', True, True, None, True, "
            "True, None, False, None), 'instance', 'missing', False), (('globals', True, True, None, True, True, None, "
            "False, None), 'instance', 'missing', 'short'), (('builtins', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'missing', 'short'), (('own', True, True, None, True, True, None, False, None), 'instance"
            "', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,"
            "), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ReadGlobal'),
    ),
)
def _process_dataclass__29d1056c29c1f3534b31d298b5ae804ce032405b():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__own__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            global_name,
            globals,
            builtins,
            own=__dc_gen__init__default__own__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.global_name = global_name
            self.globals = globals
            self.builtins = builtins
            self.own = own

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"global_name={self.global_name!r}")
            if (s := __dc_gen__short_repr__(self.globals)) is not None:
                parts.append(f"globals={s}")
            if (s := __dc_gen__short_repr__(self.builtins)) is not None:
                parts.append(f"builtins={s}")
            parts.append(f"own={self.own!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='ff843a7fc76065a873c5ae6fa7b18c052a628eeb',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('at', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'missing', 'short'), (('observed', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', False), (('quiet', True, True, None, True, True, None, False, None), 'instanc"
            "e', 'value', False), (('check_frame', True, True, None, True, True, None, False, None), 'instance', 'value"
            "', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False"
            ",), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Release'),
    ),
)
def _process_dataclass__ff843a7fc76065a873c5ae6fa7b18c052a628eeb():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__check_frame__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__quiet__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            at,
            observed=__dc_gen__init__default__observed__,
            quiet=__dc_gen__init__default__quiet__,
            check_frame=__dc_gen__init__default__check_frame__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.at = at
            self.observed = observed
            self.quiet = quiet
            self.check_frame = check_frame

        __dc_gen__set_cls_attr__(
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
                'check_frame',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.at)) is not None:
                parts.append(f"at={s}")
            parts.append(f"observed={self.observed!r}")
            parts.append(f"quiet={self.quiet!r}")
            parts.append(f"check_frame={self.check_frame!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a2fd9ffda4172912e2e363bccdbd180c2cbe9c05',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('depth', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', False), (('observed', True, True, None, True, True, None, False"
            ", None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, F"
            "alse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'Resumed'),
    ),
)
def _process_dataclass__a2fd9ffda4172912e2e363bccdbd180c2cbe9c05():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__observed__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            depth,
            observed=__dc_gen__init__default__observed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.depth = depth
            self.observed = observed

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"depth={self.depth!r}")
            parts.append(f"observed={self.observed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6cdbc499cb3bc4795fb744d79e48c7397e092f2e',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('key_type', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'SetAdd'),
        ('paal.hir.ir.ops', 'SetDiscard'),
    ),
)
def _process_dataclass__6cdbc499cb3bc4795fb744d79e48c7397e092f2e():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__key_type__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            key_type=__dc_gen__init__default__key_type__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.key_type = key_type

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"key_type={self.key_type!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8586737c5610538598b80a8325ac29ea7b863984',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('oparg', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False), (('owned', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False)"
            ", (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'SetFuncAttr'),
    ),
)
def _process_dataclass__8586737c5610538598b80a8325ac29ea7b863984():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__oparg__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__owned__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            oparg=__dc_gen__init__default__oparg__,
            owned=__dc_gen__init__default__owned__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.oparg = oparg
            self.owned = owned

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"oparg={self.oparg!r}")
            parts.append(f"owned={self.owned!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='30701cb95e60edd327cb254daadd240870891b5c',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('fmt', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', False), (('val_fits', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'value', False), (('check_type', True, True, None, True, True, None, False, None), 'insta"
            "nce', 'value', False), (('cache_slot', True, True, None, True, True, None, False, None), 'instance', 'valu"
            "e', False), (('field_off', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('owner_cls', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((F"
            "alse,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StoreArrayInt'),
    ),
)
def _process_dataclass__30701cb95e60edd327cb254daadd240870891b5c():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cache_slot__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__check_type__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__field_off__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__fmt__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__owner_cls__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__val_fits__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            fmt=__dc_gen__init__default__fmt__,
            val_fits=__dc_gen__init__default__val_fits__,
            check_type=__dc_gen__init__default__check_type__,
            cache_slot=__dc_gen__init__default__cache_slot__,
            field_off=__dc_gen__init__default__field_off__,
            owner_cls=__dc_gen__init__default__owner_cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.fmt = fmt
            self.val_fits = val_fits
            self.check_type = check_type
            self.cache_slot = cache_slot
            self.field_off = field_off
            self.owner_cls = owner_cls

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"fmt={self.fmt!r}")
            parts.append(f"val_fits={self.val_fits!r}")
            parts.append(f"check_type={self.check_type!r}")
            parts.append(f"cache_slot={self.cache_slot!r}")
            parts.append(f"field_off={self.field_off!r}")
            parts.append(f"owner_cls={self.owner_cls!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1231a85dd18cd05f4a6e0dd672812f9031db6fdd',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('owned', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False), (('key_type', True, True, None, True, True, None, False, "
            "None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, Fal"
            "se), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StoreDictItem'),
    ),
)
def _process_dataclass__1231a85dd18cd05f4a6e0dd672812f9031db6fdd():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__key_type__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__owned__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            owned=__dc_gen__init__default__owned__,
            key_type=__dc_gen__init__default__key_type__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.owned = owned
            self.key_type = key_type

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"owned={self.owned!r}")
            parts.append(f"key_type={self.key_type!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='70cca26fcfb880ad9a9aa5d90d7b6115a686f33f',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('instr', True, True, None, True, True, "
            "None, False, None), 'instance', 'missing', 'short'), (('version', True, True, None, True, True, None, Fals"
            "e, None), 'instance', 'missing', False), (('offset', True, True, None, True, True, None, False, None), 'in"
            "stance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), 'instance', 'value"
            "', False), (('cls', True, True, None, True, True, None, False, None), 'instance', 'value', 'or_none'), (('"
            "slot', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('keeps', True, Tru"
            "e, None, True, True, None, False, None), 'instance', 'value', False), (('fresh', True, True, None, True, T"
            "rue, None, False, None), 'instance', 'value', False), (('owned', True, True, None, True, True, None, False"
            ", None), 'instance', 'value', False), (('locked', True, True, None, True, True, None, False, None), 'insta"
            "nce', 'value', False), (('trylock_only', True, True, None, True, True, None, False, None), 'instance', 'va"
            "lue', False), (('consumed', True, True, None, True, True, None, False, None), 'instance', 'value', False))"
            ", False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,"
            "), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StoreField'),
    ),
)
def _process_dataclass__70cca26fcfb880ad9a9aa5d90d7b6115a686f33f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attr__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__consumed__ = __dc_gen__spec__.fields[23].default
        __dc_gen__init__default__fresh__ = __dc_gen__spec__.fields[19].default
        __dc_gen__init__default__keeps__ = __dc_gen__spec__.fields[18].default
        __dc_gen__init__default__locked__ = __dc_gen__spec__.fields[21].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__owned__ = __dc_gen__spec__.fields[20].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__slot__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__trylock_only__ = __dc_gen__spec__.fields[22].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            instr,
            version,
            offset,
            attr=__dc_gen__init__default__attr__,
            cls=__dc_gen__init__default__cls__,
            slot=__dc_gen__init__default__slot__,
            keeps=__dc_gen__init__default__keeps__,
            fresh=__dc_gen__init__default__fresh__,
            owned=__dc_gen__init__default__owned__,
            locked=__dc_gen__init__default__locked__,
            trylock_only=__dc_gen__init__default__trylock_only__,
            consumed=__dc_gen__init__default__consumed__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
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
            self.locked = locked
            self.trylock_only = trylock_only
            self.consumed = consumed

        __dc_gen__set_cls_attr__(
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
                'locked',
                'trylock_only',
                'consumed',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            parts.append(f"version={self.version!r}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"attr={self.attr!r}")
            if (v := self.cls) is not None:
                parts.append(f"cls={v!r}")
            parts.append(f"slot={self.slot!r}")
            parts.append(f"keeps={self.keeps!r}")
            parts.append(f"fresh={self.fresh!r}")
            parts.append(f"owned={self.owned!r}")
            parts.append(f"locked={self.locked!r}")
            parts.append(f"trylock_only={self.trylock_only!r}")
            parts.append(f"consumed={self.consumed!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='5c8962bd0169a3dc01d2b3050da030826abd10a6',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True,"
            " None, False, None), 'instance', 'missing', False), (('kind', True, True, None, True, True, None, False, N"
            "one), 'instance', 'missing', False), (('attr', True, True, None, True, True, None, False, None), 'instance"
            "', 'value', False), (('checked', True, True, None, True, True, None, False, None), 'instance', 'value', Fa"
            "lse), (('cls', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('via_objec"
            "t_setattr', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((Fals"
            "e,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StoreMember'),
    ),
)
def _process_dataclass__5c8962bd0169a3dc01d2b3050da030826abd10a6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__attr__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__checked__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__via_object_setattr__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            offset,
            kind,
            attr=__dc_gen__init__default__attr__,
            checked=__dc_gen__init__default__checked__,
            cls=__dc_gen__init__default__cls__,
            via_object_setattr=__dc_gen__init__default__via_object_setattr__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset
            self.kind = kind
            self.attr = attr
            self.checked = checked
            self.cls = cls
            self.via_object_setattr = via_object_setattr

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"kind={self.kind!r}")
            parts.append(f"attr={self.attr!r}")
            parts.append(f"checked={self.checked!r}")
            parts.append(f"cls={self.cls!r}")
            parts.append(f"via_object_setattr={self.via_object_setattr!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='d3ec670e2a4cb0b282c77018cffefe62b25fce0f',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('size', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('exact', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'value', False), (('non_neg', True, True, None, True, True, None, False, None), 'instance"
            "', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,"
            "), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StructCheckOffset'),
    ),
)
def _process_dataclass__d3ec670e2a4cb0b282c77018cffefe62b25fce0f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__exact__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__non_neg__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            size,
            exact=__dc_gen__init__default__exact__,
            non_neg=__dc_gen__init__default__non_neg__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.size = size
            self.exact = exact
            self.non_neg = non_neg

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"size={self.size!r}")
            parts.append(f"exact={self.exact!r}")
            parts.append(f"non_neg={self.non_neg!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='4768731534c25031254c9efe94da9367e483f0a0',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('plan', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('checked_mask', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False"
            ", False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StructPack'),
    ),
)
def _process_dataclass__4768731534c25031254c9efe94da9367e483f0a0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__checked_mask__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            plan,
            checked_mask=__dc_gen__init__default__checked_mask__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.plan = plan
            self.checked_mask = checked_mask

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"plan={self.plan!r}")
            parts.append(f"checked_mask={self.checked_mask!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='de9f579bf72055b9019c9a1e36f745e9c24c43b7',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('plan', True, True, None, True, True, N"
            "one, False, None), 'instance', 'missing', False), (('checked_mask', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'value', False), (('non_neg', True, True, None, True, True, None, False, None), 'i"
            "nstance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), "
            "(False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StructPackInto'),
    ),
)
def _process_dataclass__de9f579bf72055b9019c9a1e36f745e9c24c43b7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__checked_mask__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__non_neg__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            plan,
            checked_mask=__dc_gen__init__default__checked_mask__,
            non_neg=__dc_gen__init__default__non_neg__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.plan = plan
            self.checked_mask = checked_mask
            self.non_neg = non_neg

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"plan={self.plan!r}")
            parts.append(f"checked_mask={self.checked_mask!r}")
            parts.append(f"non_neg={self.non_neg!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1a66d3ef8ff88dd931ad9217ef7582e91b765709',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('total_size', True, True, None, True, T"
            "rue, None, False, None), 'instance', 'missing', False), (('offset', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'missing', False), (('kind', True, True, None, True, True, None, False, None), 'in"
            "stance', 'missing', False), (('big_endian', True, True, None, True, True, None, False, None), 'instance', "
            "'value', False), (('exact', True, True, None, True, True, None, False, None), 'instance', 'value', False),"
            " (('non_neg', True, True, None, True, True, None, False, None), 'instance', 'value', False)), False), ((Fa"
            "lse,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StructUnpackByteArray'),
    ),
)
def _process_dataclass__1a66d3ef8ff88dd931ad9217ef7582e91b765709():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__big_endian__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__exact__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__default__non_neg__ = __dc_gen__spec__.fields[17].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            total_size,
            offset,
            kind,
            big_endian=__dc_gen__init__default__big_endian__,
            exact=__dc_gen__init__default__exact__,
            non_neg=__dc_gen__init__default__non_neg__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.total_size = total_size
            self.offset = offset
            self.kind = kind
            self.big_endian = big_endian
            self.exact = exact
            self.non_neg = non_neg

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"total_size={self.total_size!r}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"kind={self.kind!r}")
            parts.append(f"big_endian={self.big_endian!r}")
            parts.append(f"exact={self.exact!r}")
            parts.append(f"non_neg={self.non_neg!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7eef1e5fbfce3892ee47af98aba319541337eef9',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('offset', True, True, None, True, True,"
            " None, False, None), 'instance', 'missing', False), (('kind', True, True, None, True, True, None, False, N"
            "one), 'instance', 'missing', False), (('big_endian', True, True, None, True, True, None, False, None), 'in"
            "stance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), ("
            "False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'StructUnpackBytes'),
    ),
)
def _process_dataclass__7eef1e5fbfce3892ee47af98aba319541337eef9():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__big_endian__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            offset,
            kind,
            big_endian=__dc_gen__init__default__big_endian__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.offset = offset
            self.kind = kind
            self.big_endian = big_endian

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"offset={self.offset!r}")
            parts.append(f"kind={self.kind!r}")
            parts.append(f"big_endian={self.big_endian!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8e37a1e08bf8307647b71a7126574f790d26d2dd',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('op', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'missing', False), (('left_n', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False), (('right_n', True, True, None, True, True, None, False, None), 'instance'"
            ", 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,)"
            ", (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'TupleCompare'),
    ),
)
def _process_dataclass__8e37a1e08bf8307647b71a7126574f790d26d2dd():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__left_n__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__right_n__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            op,
            left_n=__dc_gen__init__default__left_n__,
            right_n=__dc_gen__init__default__right_n__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.op = op
            self.left_n = left_n
            self.right_n = right_n

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"op={self.op!r}")
            parts.append(f"left_n={self.left_n!r}")
            parts.append(f"right_n={self.right_n!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8ea26dde849cd259bc76ad2841d9f91b7ff60668',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('checked', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', False), (('non_neg', True, True, None, True, True, None, False,"
            " None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, Fa"
            "lse), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'TupleFloatItem'),
        ('paal.hir.ir.ops', 'TupleIntItem'),
    ),
)
def _process_dataclass__8ea26dde849cd259bc76ad2841d9f91b7ff60668():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__checked__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__non_neg__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            checked=__dc_gen__init__default__checked__,
            non_neg=__dc_gen__init__default__non_neg__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.checked = checked
            self.non_neg = non_neg

        __dc_gen__set_cls_attr__(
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
                'non_neg',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"checked={self.checked!r}")
            parts.append(f"non_neg={self.non_neg!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='9508c24f4897c8685de9f99705bc7d461071c278',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('kinds', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'TupleSplice'),
    ),
)
def _process_dataclass__9508c24f4897c8685de9f99705bc7d461071c278():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__kinds__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            kinds=__dc_gen__init__default__kinds__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kinds = kinds

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"kinds={self.kinds!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a695a7eb5319a5fde90c595f62fb86e132d7de27',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('maybe_null', True, True, None, True, T"
            "rue, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ("
            "(), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'UnboxFloat'),
        ('paal.hir.ir.ops', 'UnboxInt'),
    ),
)
def _process_dataclass__a695a7eb5319a5fde90c595f62fb86e132d7de27():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__maybe_null__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            maybe_null=__dc_gen__init__default__maybe_null__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.maybe_null = maybe_null

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"maybe_null={self.maybe_null!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='faa61101bbee3d1c6b99ffdc0448bb375215536f',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('cls', True, True, None, True, True, No"
            "ne, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (),"
            " False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'UnboxIntIndex'),
    ),
)
def _process_dataclass__faa61101bbee3d1c6b99ffdc0448bb375215536f():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__cls__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            cls=__dc_gen__init__default__cls__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.cls = cls

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"cls={self.cls!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='79ece28adb6c19c5dc4a02f62a7b31dbcd13bedf',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('obj_owned', True, True, None, True, Tr"
            "ue, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), (("
            "), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualBoundMethod'),
    ),
)
def _process_dataclass__79ece28adb6c19c5dc4a02f62a7b31dbcd13bedf():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__obj_owned__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            obj_owned=__dc_gen__init__default__obj_owned__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.obj_owned = obj_owned

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"obj_owned={self.obj_owned!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='2c0f709b144f9de4b15b9f9fb10ce309cdba69f1',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('nullable', True, True, None, True, Tru"
            "e, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), (()"
            ", (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualDict'),
        ('paal.hir.ir.ops', 'VirtualList'),
    ),
)
def _process_dataclass__2c0f709b144f9de4b15b9f9fb10ce309cdba69f1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__nullable__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            nullable=__dc_gen__init__default__nullable__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.nullable = nullable

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"nullable={self.nullable!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1ffe2e4551288c0b68f1a70755970da68bbd4335',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('mode', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', False), (('frozen', True, True, None, True, True, None, False, Non"
            "e), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False)"
            ", (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualDictIter'),
    ),
)
def _process_dataclass__1ffe2e4551288c0b68f1a70755970da68bbd4335():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__frozen__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__mode__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            mode=__dc_gen__init__default__mode__,
            frozen=__dc_gen__init__default__frozen__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.mode = mode
            self.frozen = frozen

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"mode={self.mode!r}")
            parts.append(f"frozen={self.frozen!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='8e0a00257ea49d063294ac593b0eca4904b9ffb0',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('ctor', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', 'short'), (('alloc_stores', True, True, None, True, True, None, Fa"
            "lse, None), 'instance', 'value', False), (('owned_mask', True, True, None, True, True, None, False, None),"
            " 'instance', 'value', False), (('nullable', True, True, None, True, True, None, False, None), 'instance', "
            "'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), "
            "(False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualRecord'),
    ),
)
def _process_dataclass__8e0a00257ea49d063294ac593b0eca4904b9ffb0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__alloc_stores__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__ctor__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__nullable__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__owned_mask__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            ctor=__dc_gen__init__default__ctor__,
            alloc_stores=__dc_gen__init__default__alloc_stores__,
            owned_mask=__dc_gen__init__default__owned_mask__,
            nullable=__dc_gen__init__default__nullable__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.ctor = ctor
            self.alloc_stores = alloc_stores
            self.owned_mask = owned_mask
            self.nullable = nullable

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            if (s := __dc_gen__short_repr__(self.ctor)) is not None:
                parts.append(f"ctor={s}")
            parts.append(f"alloc_stores={self.alloc_stores!r}")
            parts.append(f"owned_mask={self.owned_mask!r}")
            parts.append(f"nullable={self.nullable!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='dd19c600803029733a96a7ee72a3e512a9e16d81',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('kind', True, True, None, True, True, N"
            "one, False, None), 'instance', 'value', False), (('reverse', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'value', False), (('sliced', True, True, None, True, True, None, False, None), 'instance'"
            ", 'value', False), (('none_mask', True, True, None, True, True, None, False, None), 'instance', 'value', F"
            "alse), (('unboxed_int', True, True, None, True, True, None, False, None), 'instance', 'value', False)), Fa"
            "lse), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), ("
            "None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualSeqIter'),
    ),
)
def _process_dataclass__dd19c600803029733a96a7ee72a3e512a9e16d81():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__kind__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__none_mask__ = __dc_gen__spec__.fields[15].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__reverse__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__sliced__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__unboxed_int__ = __dc_gen__spec__.fields[16].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            kind=__dc_gen__init__default__kind__,
            reverse=__dc_gen__init__default__reverse__,
            sliced=__dc_gen__init__default__sliced__,
            none_mask=__dc_gen__init__default__none_mask__,
            unboxed_int=__dc_gen__init__default__unboxed_int__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kind = kind
            self.reverse = reverse
            self.sliced = sliced
            self.none_mask = none_mask
            self.unboxed_int = unboxed_int

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"kind={self.kind!r}")
            parts.append(f"reverse={self.reverse!r}")
            parts.append(f"sliced={self.sliced!r}")
            parts.append(f"none_mask={self.none_mask!r}")
            parts.append(f"unboxed_int={self.unboxed_int!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='e431a4265e39e928cf5dd066bbb77d37d39b2a83',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('frozen', True, True, None, True, True,"
            " None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), "
            "(), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualSetIter'),
    ),
)
def _process_dataclass__e431a4265e39e928cf5dd066bbb77d37d39b2a83():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__frozen__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            frozen=__dc_gen__init__default__frozen__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.frozen = frozen

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"frozen={self.frozen!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='877aeb8844d4fccd5ca62486d0b9bb674f6e0ac1',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('reverse', True, True, None, True, True"
            ", None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((),"
            " (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualTupleIter'),
    ),
)
def _process_dataclass__877aeb8844d4fccd5ca62486d0b9bb674f6e0ac1():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__reverse__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            reverse=__dc_gen__init__default__reverse__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.reverse = reverse

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"reverse={self.reverse!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='1a40d5e420fed0fb9a18a305d0e8b0d837b767c6',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('kinds', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False), (('strict', True, True, None, True, True, None, False, No"
            "ne), 'instance', 'value', False), (('unboxed_reps', True, True, None, True, True, None, False, None), 'ins"
            "tance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), (), False, False), (), (F"
            "alse,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'VirtualZipIter'),
    ),
)
def _process_dataclass__1a40d5e420fed0fb9a18a305d0e8b0d837b767c6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__kinds__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__strict__ = __dc_gen__spec__.fields[13].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__default__unboxed_reps__ = __dc_gen__spec__.fields[14].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            kinds=__dc_gen__init__default__kinds__,
            strict=__dc_gen__init__default__strict__,
            unboxed_reps=__dc_gen__init__default__unboxed_reps__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.kinds = kinds
            self.strict = strict
            self.unboxed_reps = unboxed_reps

        __dc_gen__set_cls_attr__(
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
                'strict',
                'unboxed_reps',
            ),
            return_type=None,
        )

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"kinds={self.kinds!r}")
            parts.append(f"strict={self.strict!r}")
            parts.append(f"unboxed_reps={self.unboxed_reps!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='a2a8b44d4c4cf48cb8db8a92454f303df92f57a0',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('args', True, True, None, Tru"
            "e, True, None, False, None), 'instance', 'factory', 'short'), (('state', True, True, None, True, True, Non"
            "e, False, None), 'instance', 'value', 'short'), (('ARG_REPS', True, True, None, True, False, None, False, "
            "None), 'class_var', 'value', False), (('LEAVES', True, True, None, True, False, None, False, None), 'class"
            "_var', 'value', False), (('MEETS', True, True, None, True, False, None, False, None), 'class_var', 'value'"
            ", False), (('MEETS_W', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (("
            "'SCRATCH', True, True, None, True, False, None, False, None), 'class_var', 'value', False), (('OP_ID', Tru"
            "e, True, None, True, False, None, False, None), 'class_var', 'value', False), (('TRAITS', True, True, None"
            ", True, False, None, False, None), 'class_var', 'value', False), (('index', True, True, None, True, True, "
            "None, False, None), 'instance', 'value', False)), False), ((False,), (), ('none',), (False, False), ((), ("
            "), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.ops', 'ZipVal'),
    ),
)
def _process_dataclass__a2a8b44d4c4cf48cb8db8a92454f303df92f57a0():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__index__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__state__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__args__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            args=__dc_gen__HAS_DEFAULT_FACTORY__,
            state=__dc_gen__init__default__state__,
            index=__dc_gen__init__default__index__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.args = __dc_gen__init__factory__args__() if args is __dc_gen__HAS_DEFAULT_FACTORY__ else args
            self.state = state
            self.index = index

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.args)) is not None:
                parts.append(f"args={s}")
            if (s := __dc_gen__short_repr__(self.state)) is not None:
                parts.append(f"state={s}")
            parts.append(f"index={self.index!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='6524652e221ae7a57826497b8169a1bd23388c6d',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('func', True, True, None, True, False, None, False, None), 'instance', 'missing', Fal"
            "se), (('instr', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('loc"
            "als', True, True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('stack', True,"
            " True, None, True, False, None, False, None), 'instance', 'missing', 'short'), (('resumed', True, True, No"
            "ne, True, False, None, False, None), 'instance', 'missing', 'short'), (('done', True, True, None, True, Fa"
            "lse, None, False, None), 'instance', 'value', False), (('window', True, True, None, True, False, 'i32', Fa"
            "lse, None), 'instance', 'value', False), (('quiet', True, True, None, True, False, None, False, None), 'in"
            "stance', 'value', False), (('parent', True, True, None, True, False, None, False, None), 'instance', 'valu"
            "e', 'short'), (('next_offset', True, True, None, True, False, 'i32', False, None), 'instance', 'value', Fa"
            "lse), (('push_null', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('ct"
            "or_inst', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('discard_res"
            "ult', True, True, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), "
            "(), ('add',), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.states', 'CalleeFrame'),
    ),
)
def _process_dataclass__6524652e221ae7a57826497b8169a1bd23388c6d():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__ctor_inst__ = __dc_gen__spec__.fields[11].default
        __dc_gen__init__default__discard_result__ = __dc_gen__spec__.fields[12].default
        __dc_gen__init__default__done__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__next_offset__ = __dc_gen__spec__.fields[9].default
        __dc_gen__init__default__parent__ = __dc_gen__spec__.fields[8].default
        __dc_gen__init__default__push_null__ = __dc_gen__spec__.fields[10].default
        __dc_gen__init__default__quiet__ = __dc_gen__spec__.fields[7].default
        __dc_gen__init__default__window__ = __dc_gen__spec__.fields[6].default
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

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('func', 'instr', 'locals', 'stack', 'resumed', 'done', 'window', 'quiet', 'parent', 'next_offset', 'push_null', 'ctor_inst', 'discard_result'))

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

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            func,
            instr,
            locals,
            stack,
            resumed,
            done=__dc_gen__init__default__done__,
            window=__dc_gen__init__default__window__,
            quiet=__dc_gen__init__default__quiet__,
            parent=__dc_gen__init__default__parent__,
            next_offset=__dc_gen__init__default__next_offset__,
            push_null=__dc_gen__init__default__push_null__,
            ctor_inst=__dc_gen__init__default__ctor_inst__,
            discard_result=__dc_gen__init__default__discard_result__,
        ):
            __dc_gen__object_setattr__(self, 'func', func)
            __dc_gen__object_setattr__(self, 'instr', instr)
            __dc_gen__object_setattr__(self, 'locals', locals)
            __dc_gen__object_setattr__(self, 'stack', stack)
            __dc_gen__object_setattr__(self, 'resumed', resumed)
            __dc_gen__object_setattr__(self, 'done', done)
            __dc_gen__object_setattr__(self, 'window', window)
            __dc_gen__object_setattr__(self, 'quiet', quiet)
            __dc_gen__object_setattr__(self, 'parent', parent)
            __dc_gen__object_setattr__(self, 'next_offset', next_offset)
            __dc_gen__object_setattr__(self, 'push_null', push_null)
            __dc_gen__object_setattr__(self, 'ctor_inst', ctor_inst)
            __dc_gen__object_setattr__(self, 'discard_result', discard_result)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"func={self.func!r}")
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            if (s := __dc_gen__short_repr__(self.locals)) is not None:
                parts.append(f"locals={s}")
            if (s := __dc_gen__short_repr__(self.stack)) is not None:
                parts.append(f"stack={s}")
            if (s := __dc_gen__short_repr__(self.resumed)) is not None:
                parts.append(f"resumed={s}")
            parts.append(f"done={self.done!r}")
            parts.append(f"window={self.window!r}")
            parts.append(f"quiet={self.quiet!r}")
            if (s := __dc_gen__short_repr__(self.parent)) is not None:
                parts.append(f"parent={s}")
            parts.append(f"next_offset={self.next_offset!r}")
            parts.append(f"push_null={self.push_null!r}")
            if (s := __dc_gen__short_repr__(self.ctor_inst)) is not None:
                parts.append(f"ctor_inst={s}")
            parts.append(f"discard_result={self.discard_result!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='c6d88d7633124afe1917e56e0c257600878a1aa6',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, None, False, False, False, False,"
            " False, False), ((('instr', True, True, None, True, False, None, False, None), 'instance', 'missing', 'sho"
            "rt'), (('stack', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('pend"
            "ing', True, True, None, True, False, None, False, None), 'instance', 'value', 'short'), (('live', True, Tr"
            "ue, None, True, False, None, False, None), 'instance', 'value', 'short'), (('drops', True, True, None, Tru"
            "e, False, None, False, None), 'instance', 'value', 'short'), (('callee', True, True, None, True, False, No"
            "ne, False, None), 'instance', 'value', 'short')), False), ((False,), (), ('add',), (False, False), ((), ()"
            ", False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.states', 'FrameState'),
    ),
)
def _process_dataclass__c6d88d7633124afe1917e56e0c257600878a1aa6():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__callee__ = __dc_gen__spec__.fields[5].default
        __dc_gen__init__default__drops__ = __dc_gen__spec__.fields[4].default
        __dc_gen__init__default__live__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__pending__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__stack__ = __dc_gen__spec__.fields[1].default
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
                    self.instr == other.instr and
                    self.stack == other.stack and
                    self.pending == other.pending and
                    self.live == other.live and
                    self.drops == other.drops and
                    self.callee == other.callee
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('instr', 'stack', 'pending', 'live', 'drops', 'callee'))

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
                self.instr,
                self.stack,
                self.pending,
                self.live,
                self.drops,
                self.callee,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            instr,
            stack=__dc_gen__init__default__stack__,
            pending=__dc_gen__init__default__pending__,
            live=__dc_gen__init__default__live__,
            drops=__dc_gen__init__default__drops__,
            callee=__dc_gen__init__default__callee__,
        ):
            __dc_gen__object_setattr__(self, 'instr', instr)
            __dc_gen__object_setattr__(self, 'stack', stack)
            __dc_gen__object_setattr__(self, 'pending', pending)
            __dc_gen__object_setattr__(self, 'live', live)
            __dc_gen__object_setattr__(self, 'drops', drops)
            __dc_gen__object_setattr__(self, 'callee', callee)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.instr)) is not None:
                parts.append(f"instr={s}")
            if (s := __dc_gen__short_repr__(self.stack)) is not None:
                parts.append(f"stack={s}")
            if (s := __dc_gen__short_repr__(self.pending)) is not None:
                parts.append(f"pending={s}")
            if (s := __dc_gen__short_repr__(self.live)) is not None:
                parts.append(f"live={s}")
            if (s := __dc_gen__short_repr__(self.drops)) is not None:
                parts.append(f"drops={s}")
            if (s := __dc_gen__short_repr__(self.callee)) is not None:
                parts.append(f"callee={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='516cdcbcc937663dba241dd3dcea8b9d8b39a4c7',
    spec_keys=(
        (
            "(((True, True, True, False, False, True, True, False, True, False, True, 'auto', False, False, False, Fals"
            "e, False, False), ((('value', True, True, None, True, False, None, False, None), 'instance', 'missing', 's"
            "hort'), (('owned', True, True, None, True, False, None, False, None), 'instance', 'value', False), (('loca"
            "l', True, True, None, True, False, None, False, None), 'instance', 'value', 'or_none'), (('dup', True, Tru"
            "e, None, True, False, None, False, None), 'instance', 'value', False)), False), ((False,), (), ('add',), ("
            "False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.states', 'StackEntry'),
    ),
)
def _process_dataclass__516cdcbcc937663dba241dd3dcea8b9d8b39a4c7():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__dup__ = __dc_gen__spec__.fields[3].default
        __dc_gen__init__default__local__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__owned__ = __dc_gen__spec__.fields[1].default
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
                    self.value == other.value and
                    self.owned == other.owned and
                    self.local == other.local and
                    self.dup == other.dup
                )
            return NotImplemented

        __dc_gen__set_cls_attr__(__class__, '__eq__', __eq__, 'skip', set_qualname=True)

        __dc_gen__frozen_field_names__ = frozenset(('value', 'owned', 'local', 'dup'))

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
                self.owned,
                self.local,
                self.dup,
            ))

        __dc_gen__set_cls_attr__(__class__, '__hash__', __hash__, 'replace', set_qualname=True)

        def __init__(
            self,
            value,
            owned=__dc_gen__init__default__owned__,
            local=__dc_gen__init__default__local__,
            dup=__dc_gen__init__default__dup__,
        ):
            __dc_gen__object_setattr__(self, 'value', value)
            __dc_gen__object_setattr__(self, 'owned', owned)
            __dc_gen__object_setattr__(self, 'local', local)
            __dc_gen__object_setattr__(self, 'dup', dup)

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            if (s := __dc_gen__short_repr__(self.value)) is not None:
                parts.append(f"value={s}")
            parts.append(f"owned={self.owned!r}")
            if (v := self.local) is not None:
                parts.append(f"local={v!r}")
            parts.append(f"dup={self.dup!r}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='7447a3e842ae09d657046e9e5b4ff7adcaace4ad',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, None, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False), (('incoming', True, True, None,"
            " True, True, None, False, None), 'instance', 'factory', 'short')), False), ((False,), (), ('none',), (Fals"
            "e, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.values', 'Phi'),
    ),
)
def _process_dataclass__7447a3e842ae09d657046e9e5b4ff7adcaace4ad():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__init__factory__incoming__ = __dc_gen__spec__.fields[3].default_factory
        __dc_gen__HAS_DEFAULT_FACTORY__ = __dc_gen__globals__['__dc_gen__HAS_DEFAULT_FACTORY__']
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']
        __dc_gen__short_repr__ = __dc_gen__globals__['__dc_gen__short_repr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
            incoming=__dc_gen__HAS_DEFAULT_FACTORY__,
        ):
            self.rep = rep
            self.type = type
            self.number = number
            self.incoming = __dc_gen__init__factory__incoming__() if incoming is __dc_gen__HAS_DEFAULT_FACTORY__ else incoming

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            parts = []
            parts.append(f"rep={self.rep!r}")
            parts.append(f"type={self.type!r}")
            parts.append(f"number={self.number!r}")
            if (s := __dc_gen__short_repr__(self.incoming)) is not None:
                parts.append(f"incoming={s}")
            return (
                f"{self.__class__.__qualname__}("
                f"{', '.join(parts)}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass


@_register(
    installer_sha1='34efbd3847ee95d9fa4c6b134ec0ba2918b7526a',
    spec_keys=(
        (
            "(((True, True, False, False, False, False, True, True, True, False, True, True, False, False, False, False"
            ", False, False), ((('rep', True, True, None, True, True, None, False, None), 'instance', 'value', False), "
            "(('type', True, True, None, True, True, None, False, None), 'instance', 'value', False), (('number', True,"
            " True, None, True, True, 'i32', False, None), 'instance', 'value', False)), False), ((False,), (), ('none'"
            ",), (False, False), ((), (), False, False), (), (False,), (False,), (None,), (None,)))"
        ),
    ),
    cls_names=(
        ('paal.hir.ir.values', 'Value'),
    ),
)
def _process_dataclass__34efbd3847ee95d9fa4c6b134ec0ba2918b7526a():
    def _process_dataclass(
        __class__,
        __dc_gen__spec__,
        __dc_gen__ctx__,
        __dc_gen__globals__,
    ):
        __dc_gen__init__default__number__ = __dc_gen__spec__.fields[2].default
        __dc_gen__init__default__rep__ = __dc_gen__spec__.fields[0].default
        __dc_gen__init__default__type__ = __dc_gen__spec__.fields[1].default
        __dc_gen__recursive_repr__ = __dc_gen__globals__['__dc_gen__recursive_repr__']
        __dc_gen__set_cls_attr__ = __dc_gen__globals__['__dc_gen__set_cls_attr__']

        def __init__(
            self,
            *,
            rep=__dc_gen__init__default__rep__,
            type=__dc_gen__init__default__type__,
            number=__dc_gen__init__default__number__,
        ):
            self.rep = rep
            self.type = type
            self.number = number

        __dc_gen__set_cls_attr__(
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

        @__dc_gen__recursive_repr__()
        def __repr__(self):
            return (
                f"{self.__class__.__qualname__}("
                f"rep={self.rep!r}, "
                f"type={self.type!r}, "
                f"number={self.number!r}"
                ")"
            )

        __dc_gen__set_cls_attr__(__class__, '__repr__', __repr__, 'skip', set_qualname=True)

    return _process_dataclass
